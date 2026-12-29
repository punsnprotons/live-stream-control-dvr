"""Fetch pinned static binaries for the local desktop builds only."""
import hashlib
from pathlib import Path
import shutil
import sys
import urllib.request

HASHES = {
    'ffmpeg-darwin-arm64':'a90e3db6a3fd35f6074b013f948b1aa45b31c6375489d39e572bea3f18336584',
    'ffprobe-darwin-arm64':'bb2db6f5d8cef919da12fbf592119a987202a8c060a886f3cab091f9cab90b64',
    'ffmpeg-win32-x64':'04e1307997530f9cf2fe35cba2ca7e8875ca91da02f89d6c7243df819c94ad00',
    'ffprobe-win32-x64':'3a7e2dc003dc2cd1472827e4c7c4f056ae1ae0ae7c5bbc580c99b49827351ba4',
}
def fetch(root):
    root.mkdir(exist_ok=True, parents=True)
    for name, digest in HASHES.items():
        f = root/name
        if not f.exists() or hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            url = 'https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/' + name
            with urllib.request.urlopen(url,timeout=75) as response, f.open('wb') as output:
                shutil.copyfileobj(response,output)
        if hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            raise ValueError('Incorrect media binary '+name)
        f.chmod(0o755)
        print('verified',name,flush=True)
if __name__=='__main__':
    fetch(Path(sys.argv[1]))
