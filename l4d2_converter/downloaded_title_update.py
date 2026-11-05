"""Build update/Loader outputs from a verified external TU; no bundled TU data."""
from pathlib import Path
from contextlib import contextmanager
import hashlib,json,os,shutil,struct,subprocess,tempfile,zipfile,zlib
from .loader_patcher import safe,load,digest,STATE,MAX_FILE
from .archive import XboxZip,aligned_zip,safe_name
from .formats import unpack_source
from .unity_title_update import obtain_title_update,verify_package,PACKAGE_NAME

def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open('rb')as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def inspect(patcher,game):
    root=patcher.root(game);changed=[];backup=0
    for name in (STATE+'/operation.lock',STATE+'/clean-restore-recovery.json'):
        if safe(root,name).exists():raise ValueError('An unfinished patch/restore needs recovery; preserve its backups.')
    addons=safe(root,'left4dead2/addons')
    if addons.exists()and not addons.is_dir():raise ValueError('Expected an addons directory')
    for entry in patcher.manifest['files']:
        path=safe(root,entry['path']);value=None
        if path.exists():
            if not path.is_file()or path.stat().st_size>MAX_FILE:raise ValueError('Invalid patch target: '+entry['path'])
            value=file_hash(path)
        if value==entry['target_sha256']:continue
        allowed={entry.get('original_sha256'),entry.get('updated_sha256')}-{None}
        if value not in allowed and not(value is None and entry.get('allow_absent')):
            raise ValueError('Unknown or modified patch target: '+entry['path']+'. Use a supported clean copy; no files changed.')
        changed.append(entry['path']);backup+=path.stat().st_size if path.exists()else 0
    for archive in ('left4dead2/zip0.360.zip','left4dead2/zip1.360.zip'):
        if not safe(root,archive).is_file():raise ValueError('Use the supported .360.zip extracted game layout: '+archive)
    return {'status':'ready'if changed else'already-installed','game':str(root),'changed_files':changed,'backup_bytes':backup,
            'patch_id':patcher.manifest['patch_id'],'title_update_source':'verified external download/cache; no bundled fallback'}

def update_assets(path,expected):
    """Read the measured Source XZP3 preload layout, verifying every decoded CRC."""
    if path.stat().st_size>16*1024*1024:raise ValueError('Update archive exceeds limit')
    with zipfile.ZipFile(path)as z:
        infos=z.infolist()
        if len(infos)>4096 or len({i.filename.lower()for i in infos})!=len(infos):raise ValueError('Invalid update archive directory')
        info=z.getinfo('__preload_section.pre')
        if info.file_size>32*1024*1024:raise ValueError('Preload section exceeds limit')
        pre=z.read(info)
        if len(pre)<16:raise ValueError('Truncated update preload')
        version,total,num,alignment=struct.unpack_from('>4I',pre)
        if version!=3 or total!=len(infos)or num>4096:raise ValueError('Unsupported update preload layout')
        start=16+num*8+total*2
        if start>len(pre):raise ValueError('Truncated update preload tables')
        members={};used=0
        for i,item in enumerate(infos):
            if item.filename=='__preload_section.pre':continue
            name=safe_name(item.filename)
            if name not in expected or item.file_size>8*1024*1024:raise ValueError('Unexpected update resource: '+name)
            index=struct.unpack_from('>H',pre,16+num*8+i*2)[0]
            if index==65535:data=z.read(item)
            else:
                if index>=num:raise ValueError('Invalid update preload index')
                size,offset=struct.unpack_from('>II',pre,16+index*8)
                if start+offset+size>len(pre):raise ValueError('Update preload range exceeds file')
                chunk=pre[start+offset:start+offset+size]
                if chunk[:4]==b'LZMA'and(len(chunk)<17 or struct.unpack_from('<I',chunk,4)[0]!=item.file_size):raise ValueError('Preload decoded size differs from member bound')
                data=unpack_source(chunk)
            used+=len(data)
            if used>64*1024*1024:raise ValueError('Decoded update resource budget exceeded')
            if len(data)!=item.file_size or zlib.crc32(data)&0xffffffff!=item.CRC or digest(data)!=expected[name]:
                raise ValueError('Update resource verification failed: '+name)
            members[name]=data
        if set(members)!=set(expected):raise ValueError('Update resource set is incomplete')
        return members

def tool(patcher,name):
    row=patcher.manifest['tools'][name]
    path=(patcher.bundle.parent/'x360-convert/bin/x360-convert.exe')if name=='extract'else safe(patcher.bundle,row['path'])
    if not path.is_file()or file_hash(path)!=row['sha256']:raise ValueError('Tool integrity check failed: '+name)
    return path

def run_json(args):
    p=subprocess.run([str(v)for v in args],capture_output=True,text=True,timeout=90,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt'else 0)
    if len(p.stdout)>4*1024*1024:raise ValueError('Tool report exceeds limit')
    try:r=json.loads(p.stdout)
    except (ValueError,TypeError):raise ValueError('Executable tool did not return a valid report: '+p.stderr[:1500])
    if p.returncode or r.get('schema_version')!=1 or r.get('status')!='ok':raise ValueError('Executable tool refused: '+str(r.get('error',r))[:2000])
    return r

def resource_archive(patcher,entry,root,assets):
    path=safe(patcher.bundle,entry['resource_recipe'])
    if path.stat().st_size>8*1024*1024:raise ValueError('Resource recipe exceeds limit')
    recipes=load(path);members={};archives={};budget=0
    if len(recipes)>1024:raise ValueError('Too many Loader resource recipes')
    for name,row in recipes.items():
        safe_name(name);source=row['source'];kind=source['kind']
        if kind=='tu':data=assets[source['member']]
        elif kind=='game':
            archive=source['archive']
            if archive not in archives:archives[archive]=XboxZip(safe(root,archive))
            if archives[archive].entries[source['member']][2]>8*1024*1024:raise ValueError('Source resource exceeds limit')
            data=archives[archive].read(source['member'])
            if source['codec']=='source-lzma':data=unpack_source(data)
            elif source['codec']!='raw':raise ValueError('Unknown source codec')
        elif kind=='new-loader-resource':data=b''
        else:raise ValueError('Unknown Loader resource source')
        if kind!='new-loader-resource'and digest(data)!=source['sha256']:raise ValueError('Loader resource source changed: '+name)
        target=bytearray()
        if len(row['ops'])>100000:raise ValueError('Too many resource edits')
        for op in row['ops']:
            if set(op)=={'copy'}:
                offset,size=op['copy']
                if not isinstance(offset,int)or not isinstance(size,int)or offset<0 or size<0 or offset+size>len(data):raise ValueError('Invalid source-copy range')
                target+=data[offset:offset+size]
            elif set(op)=={'literal'}:
                if len(op['literal'])>8*1024*1024:raise ValueError('Loader literal exceeds limit')
                target+=bytes.fromhex(op['literal'])
            else:raise ValueError('Unknown resource edit')
            if len(target)>8*1024*1024:raise ValueError('Loader resource exceeds limit')
        budget+=len(target)
        if budget>32*1024*1024 or len(target)!=row['target_bytes']or digest(target)!=row['target_sha256']:raise ValueError('Loader resource reconstruction failed: '+name)
        members[name]=bytes(target)
    return aligned_zip(members)

@contextmanager
def staged_update(patcher,game,progress):
    plan=inspect(patcher,game);root=Path(plan['game'])
    home=patcher.bundle.parent.parent;cache=Path(getattr(patcher,'runtime_cache',home/'cache/title-updates'))
    download=bool(getattr(patcher,'runtime_download',True));destination=cache/PACKAGE_NAME
    if not download:
        if not destination.is_file():raise ValueError('A verified cached title update is required. Enable Xbox Unity downloading; no update data is bundled.')
        verify_package(destination);got={'path':str(destination),'cached':True}
    else:got=obtain_title_update(cache,progress)
    package=Path(got['path']);verify_package(package)
    xex,editor,extractor=tool(patcher,'patch'),tool(patcher,'loader'),tool(patcher,'extract')
    cache.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.tu-job-',dir=cache)as temp:
        stage=Path(temp);extracted=stage/'extracted'
        p=subprocess.run([str(extractor),'extract-dlc',str(package),str(extracted)],capture_output=True,text=True,timeout=90,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt'else 0)
        if p.returncode:raise ValueError('Verified update extraction failed: '+p.stderr[:1000])
        verify_package(package)
        for row in patcher.manifest['update_members']:
            member=safe(extracted,row['path'])
            if not member.is_file()or member.stat().st_size!=row['bytes']or file_hash(member)!=row['sha256']:raise ValueError('Extracted update member failed verification: '+row['path'])
        assets=update_assets(safe(extracted,'update/update.360.zip'),patcher.manifest['update_assets'])
        prepared={};module_reports=[]
        for entry in patcher.manifest['files']:
            name=entry['path'];current=safe(root,name);before=file_hash(current)if current.is_file()else None
            if before==entry['target_sha256']:continue
            progress('Preparing from verified update: '+name)
            if entry['type']=='module':
                module=stage/'modules'/name;module.parent.mkdir(parents=True,exist_ok=True)
                if before==entry.get('updated_sha256'):shutil.copyfile(current,module)
                else:
                    patch_row=next(r for r in patcher.manifest['update_members']if r.get('target')==name)
                    result=run_json([xex,'patch',current,safe(extracted,patch_row['path']),module,'--expect-base-sha256',entry['original_sha256'],'--expect-patch-sha256',patch_row['sha256']])
                    r=result['result']
                    if not all(r.get(k)is True for k in ('standalone','source_image_verified','target_image_verified')):raise ValueError('Executable update verification incomplete: '+name)
                    if file_hash(module)!=r['output_sha256']:raise ValueError('Executable report/output mismatch: '+name)
                    module_reports.append({'path':name,'tool_version':result['tool_version'],'result':r})
                if file_hash(module)!=entry['updated_sha256']:raise ValueError('Updated module differs from validated backend output: '+name)
                if entry.get('loader_recipe'):
                    edited=stage/'loader'/name;edited.parent.mkdir(parents=True,exist_ok=True)
                    result=run_json([editor,module,safe(patcher.bundle,entry['loader_recipe']),edited])
                    if result.get('image_verified')is not True or file_hash(edited)!=result['output_sha256']:raise ValueError('Loader image validation failed: '+name)
                    module=edited
                data=module.read_bytes()
            elif entry['type']=='downloaded-file':data=safe(extracted,entry['member']).read_bytes()
            elif entry['type']=='update-archive':data=aligned_zip(assets)
            elif entry['type']=='loader-archive':data=resource_archive(patcher,entry,root,assets)
            elif entry['type']=='loader-marker':data=entry['text'].encode('utf-8')
            else:raise ValueError('Unknown downloaded-update operation')
            if len(data)!=entry['target_bytes']or digest(data)!=entry['target_sha256']:raise ValueError('Final staged output failed verification: '+name)
            prepared[name]={'before':before,'data':data}
        patcher._runtime_data=prepared
        patcher._runtime_meta={'source':'verified Xbox Unity download/cache','package_sha256':file_hash(package),'cached':got['cached'],
            'tools':patcher.manifest['tools'],'modules':module_reports,'resource_members_verified':len(assets),'no_bundled_update_fallback':True,
            'publisher_signature_verified':False,'hardware_certified':False}
        try:yield
        finally:patcher._runtime_data=None

def prepare(patcher,game):
    root=patcher.root(game);data=getattr(patcher,'_runtime_data',None)
    if data is None:raise ValueError('Verified downloaded update must be staged before patching')
    ops=[]
    for name,row in data.items():
        path=safe(root,name);old=path.read_bytes()if path.is_file()else None
        if(digest(old)if old is not None else None)!=row['before']:raise ValueError('Game changed while staging update: '+name)
        ops.append({'path':name,'before_sha256':row['before'],'after_sha256':digest(row['data']),'old':old,'new':row['data']})
    return root,ops
