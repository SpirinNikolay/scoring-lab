"""Prepare the local instance only after the previous server has stopped."""
import socket
from settings import DATA
from vault import History,cipher

def prepare():
    path=DATA/'runs.json'
    if path.exists() and path.read_bytes().startswith(b'{'):
        db=History(path)
        old=db.read()
        db.write(old)
        if db.read()!=old:
            raise ValueError('History verification failed')
    cipher()

if __name__=='__main__':
    with socket.socket() as sock:
        try:
            sock.bind(('127.0.0.1',8000))
        except OSError:
            raise SystemExit('Port 8000 is busy. Close the previous server window first.')
    prepare()
