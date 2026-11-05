"""Non-destructive, hidden startup check used to validate release packaging."""
from pathlib import Path
import json,tkinter as tk,subprocess,sys,hashlib
from .app_paths import source_fingerprint
from .loader_patcher import LoaderPatcher

def run_check(app_class,home,report_path,test_job=None):
    report={'status':'checking','frozen':bool(getattr(sys,'frozen',False)),'home':str(home),'checks':{}}
    root=tk.Tk();root.withdraw()
    try:
        app=app_class(root);root.update_idletasks()
        checks=report['checks'];checks['gui_constructed']=True
        checks['assets_loaded']=(home/'assets/app/vanilla.png').is_file()
        checks['patch_manifest']=len(LoaderPatcher(home/'tools/loader-patch').manifest['files'])==27
        checks['source_fingerprint']=len(source_fingerprint())==64
        checks['no_personal_settings']=not any((home/n).exists() for n in ('settings.json','loader-patch-settings.json','offline-dlc-settings.json','container-settings.json'))
        exe=home/'tools/x360-convert/bin/x360-convert.exe'
        result=subprocess.run([str(exe),'--help'],capture_output=True,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW if sys.platform=='win32' else 0)
        checks['container_tool']=result.returncode==0
        import ssl
        context=ssl.create_default_context()
        checks['https_context']=context.check_hostname and context.verify_mode==ssl.CERT_REQUIRED
        checks['public_title']=root.title()=='Leave 2 Converter Vanilla v0.5.1 Public Beta'
        if test_job:
            from .core import Options,convert
            job=json.loads(Path(test_job).read_text(encoding='utf-8'));source=Path(job['options']['input'])
            before=hashlib.sha256(source.read_bytes()).hexdigest()
            result=convert(Options(**job['options']),progress=lambda _:None,metadata_prompt=lambda _:job['metadata'])
            report['conversion']={k:result.get(k) for k in ('status','error','failures','backend_sha256','converter_source_sha256')}
            checks['real_conversion']=result['status']=='converted-awaiting-console-test'
            checks['source_input_unchanged']=hashlib.sha256(source.read_bytes()).hexdigest()==before
        app.container_page.destroy()
        report['status']='passed' if all(checks.values()) else 'failed'
    except Exception as error:
        report.update(status='failed',error=str(error));raise
    finally:
        root.destroy();Path(report_path).write_text(json.dumps(report,indent=2),encoding='utf-8')
    if report['status']!='passed':raise RuntimeError('Release startup check failed')


def check_title_update(home,report_path):
    """Explicit network regression mode; never invoked by normal startup."""
    import traceback
    report={'status':'checking','frozen':bool(getattr(sys,'frozen',False)),'home':str(home),'steps':[]}
    try:
        import ssl
        report['ssl_default_paths']=ssl.get_default_verify_paths()._asdict()
        from .unity_title_update import obtain_title_update
        report['result']=obtain_title_update(home/'cache/title-updates',lambda s:report['steps'].append(s))
        report['status']='passed'
    except Exception:
        report['status']='failed';report['traceback']=traceback.format_exc()
    finally:
        Path(report_path).write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report['status']=='passed'


def check_loader_runtime(home,report_path,fixture):
    """Explicit private-fixture integration test; refuses unmarked real games."""
    import traceback
    from .loader_patcher import LoaderPatcher
    from .downloaded_title_update import file_hash
    from .unity_title_update import obtain_title_update,PACKAGE_NAME
    report={'status':'checking','frozen':bool(getattr(sys,'frozen',False)),'steps':[]}
    try:
        fixture=Path(fixture).resolve()
        assert json.loads((fixture/'LEAVE2-LOADER-TEST-FIXTURE.json').read_text())=={'purpose':'private-release-validation'}
        patcher=LoaderPatcher(home/'tools/loader-patch')
        before={r['path']:file_hash(fixture/r['path'])for r in patcher.manifest['files']if(fixture/r['path']).is_file()}
        assert not(home/'cache/title-updates'/PACKAGE_NAME).exists(),'Cold-cache test requires a new app extraction'
        result=patcher.apply(fixture,lambda s:report['steps'].append(s))
        assert result['status']=='installed' and result['title_update']['cached']is False
        for row in patcher.manifest['files']:assert file_hash(fixture/row['path'])==row['target_sha256'],row['path']
        report['targets_verified']=len(patcher.manifest['files'])
        report['downloaded_package_sha256']=result['title_update']['package_sha256']
        assert obtain_title_update(home/'cache/title-updates')['cached']is True
        report['verified_cache_reuse']=True
        patcher.restore_clean(fixture,acknowledge_mod_deletion=True)
        for name,value in before.items():assert file_hash(fixture/name)==value,name
        for row in patcher.manifest['files']:
            if row['path']not in before:assert not(fixture/row['path']).exists(),row['path']
        report['clean_restore_verified']=True
        report['status']='passed'
    except Exception:
        report['status']='failed';report['traceback']=traceback.format_exc()
    finally:Path(report_path).write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report['status']=='passed'
