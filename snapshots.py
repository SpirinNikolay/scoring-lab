"""Encrypted block snapshots. Restores never overwrite the live instance."""
import zlib,hashlib,json,sqlite3,tempfile,uuid,shutil,re
from datetime import datetime
from pathlib import Path
from django.db import connection
from settings import DATA
from vault import cipher,atomic,History

def sha(buf):
    return hashlib.sha256(buf).hexdigest()

def folder():
    path=DATA/'backups'
    path.mkdir(exist_ok=True)
    return path

def listing():
    return [p.stem for p in sorted(folder().glob('*.bak'),key=lambda p:p.stat().st_mtime_ns,reverse=True)]

def read(name):
    if not re.fullmatch(r'[0-9]{8}-[0-9]{6}-[0-9a-f]{8}',name):
        raise ValueError
    return json.loads(zlib.decompress(cipher().decrypt((folder()/(name+'.bak')).read_bytes())))

def materialize(name):
    chain=[]
    while name:
        item=read(name)
        chain.append(item)
        name=item['base']
    result={}
    for item in reversed(chain):
        for file in ('app.sqlite3','runs.json'):
            spec=item[file]
            buf=bytearray(result.get(file,b''))
            for idx,hexdata in spec['changes'].items():
                offset=int(idx)*4096
                buf[offset:offset+4096]=bytes.fromhex(hexdata)
            result[file]=bytes(buf[:spec['size']])
            if sha(result[file])!=spec['sha']:
                raise ValueError
    return result

def create(incremental):
    base=listing()[0] if incremental else None
    prior=materialize(base) if base else {}
    item={'base':base}
    connection.ensure_connection()
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        path=Path(tmp)/'copy.db'
        dest=sqlite3.connect(path)
        try:
            connection.connection.backup(dest)
        finally:
            dest.close()
        contents={'app.sqlite3':path.read_bytes(),'runs.json':(DATA/'runs.json').read_bytes() if (DATA/'runs.json').exists() else cipher().encrypt(b'{}')}
    for file,raw in contents.items():
        old=prior.get(file,b'')
        changes={i//4096:raw[i:i+4096].hex() for i in range(0,len(raw),4096) if raw[i:i+4096]!=old[i:i+4096]}
        item[file]=dict(size=len(raw),sha=sha(raw),changes=changes)
    name=datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:8]
    import zlib
    payload=json.dumps(item).encode()
    atomic(folder()/(name+'.bak'),cipher().encrypt(zlib.compress(payload)))
    materialize(name)
    return name

def restore(name):
    files=materialize(name)
    dest=Path(tempfile.mkdtemp(prefix='restore-',dir=DATA))
    try:
        for file,raw in files.items():
            (dest/file).write_bytes(raw)
        shutil.copyfile(DATA/'vault.key',dest/'vault.key')
        db=sqlite3.connect(dest/'app.sqlite3')
        try:
            if db.execute('pragma integrity_check').fetchone()[0]!='ok':
                raise ValueError
            for row,checksum in db.execute('select records,digest from catalog_sample'):
                if sha(cipher().decrypt(json.loads(row).encode()))!=checksum:
                    raise ValueError
            count=db.execute('select count(*) from catalog_sample').fetchone()[0]
            db.execute('delete from django_session')
            db.commit()
        finally:
            db.close()
        runs=History(dest/'runs.json').read() or {}
        return f'{dest.name} · наборов {count}, экспериментов {len(runs.get("_default",{}))}'
    except Exception:
        shutil.rmtree(dest)
        raise


