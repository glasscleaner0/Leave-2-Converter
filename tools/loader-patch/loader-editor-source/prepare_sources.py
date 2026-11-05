from pathlib import Path
import zipfile,hashlib,stat
root=Path(__file__).resolve().parent
source=root.parent/'leave2-xex-source.zip'
assert hashlib.sha256(source.read_bytes()).hexdigest()=='5a305b6ddde9c045b842c63d1170899cb333a15bb6578e07c0772106dd8cf401','Source archive changed'
destination=root/'leave2-xex'
assert not destination.exists(),'Preserve existing source folder'
with zipfile.ZipFile(source)as z:
    entries=z.infolist();assert len(entries)<10000 and sum(i.file_size for i in entries)<128*1024*1024
    prefix='leave2-xex-0.1.0/'
    for info in entries:
        assert info.filename.startswith(prefix)
        rel=Path(info.filename[len(prefix):])
        assert not rel.is_absolute()and '..'not in rel.parts and ':'not in str(rel)
        assert not stat.S_ISLNK(info.external_attr>>16)
        target=(destination/rel).resolve();assert target.is_relative_to(destination.resolve())
        if info.is_dir():target.mkdir(parents=True,exist_ok=True)
        else:
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb')as f:f.write(z.read(info))
print('Matching GPL source prepared. Build with cargo build --release --offline --locked')
