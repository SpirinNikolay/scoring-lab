import os
from cryptography.fernet import Fernet
from tinydb.storages import Storage
import json, tempfile
from pathlib import Path
from settings import DATA
from threading import RLock
mutex=RLock()

def cipher():
    path=DATA/'vault.key'
    if not path.exists():
        with path.open('xb') as f:
            f.write(Fernet.generate_key())
    return Fernet(path.read_bytes())

def atomic(path,raw):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(raw)
    os.replace(f.name,path)

class History(Storage):
    def __init__(self,path):
        self.path=Path(path)
    def read(self):
        if not self.path.exists():
            return None
        raw=self.path.read_bytes()
        if raw.startswith(b'{'):
            return json.loads(raw)
        return json.loads(cipher().decrypt(raw))
    def write(self,data):
        atomic(self.path,cipher().encrypt(json.dumps(data,ensure_ascii=False).encode()))
