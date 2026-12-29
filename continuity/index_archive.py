"""Origin helper. Add integrity metadata to a growing, retained local HLS test feed."""
import argparse
import hashlib
from pathlib import Path
import re
import time

from continuity import parse


def index(root,event,cache):
    source=(root/'index.m3u8').read_text(encoding='utf-8-sig')
    data=parse(source,'')
    if not re.fullmatch('[A-Za-z0-9_-]{1,80}',event) or data.parts[0].number!=0:
        raise ValueError('Require unique event ID and a full playlist starting at zero')
    if len(cache)>len(data.parts):
        raise ValueError('Archive shrank')
    lines=['#EXTM3U','#EXT-X-VERSION:3','#FC-EVENT:'+event,'#EXT-X-TARGETDURATION:20',
           '#EXT-X-MEDIA-SEQUENCE:0']
    for p in data.parts:
        if not re.fullmatch('[0-9]+[.]ts',p.url):
            raise ValueError('Use numbered .ts segments')
        f=root/p.url
        stamp=(p.url,p.seconds,f.stat().st_size,f.stat().st_mtime_ns)
        if p.number in cache and cache[p.number][0]!=stamp:
            raise ValueError('Immutable archive changed')
        if p.number not in cache:
            cache[p.number]=stamp,hashlib.sha256(f.read_bytes()).hexdigest()
        lines.extend([f'#EXTINF:{p.seconds:.6f},','#FC-SHA256:'+cache[p.number][1],p.url])
    if data.complete:
        lines.append('#EXT-X-ENDLIST')
    tmp=root/'protected.m3u8.tmp'
    tmp.write_text('\n'.join(lines)+'\n',encoding='ascii')
    tmp.replace(root/'protected.m3u8')
    return data.complete


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('event')
    ap.add_argument('--watch',action='store_true')
    args=ap.parse_args()
    cache={}
    while True:
        if index(args.folder,args.event,cache) or not args.watch:
            break
        time.sleep(2)
