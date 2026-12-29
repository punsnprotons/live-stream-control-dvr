"""Step-paced 90 minute programme. Each fake origin only serves the current 30 seconds."""
import concurrent.futures as cf
import hashlib,json,os,secrets,sys,time,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from link_pair import Pair,Peer,Source,exchange,player,write_all

root=Path(os.environ['LAB'])
cuts=[(340,540),(580,780)]
top=3
corrupt=set()
def down(channel):
    lo,hi=cuts[channel]
    return lo<=top<hi
class Rolling(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        _,channel,item=self.path.split('/')
        channel=int(channel)
        end=top
        low=max(0,end-4)
        if down(channel):
            self.send_error(503)
            return
        if item=='index.m3u8':
            text=f'#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXT-X-MEDIA-SEQUENCE:{low}\n'
            text+=''.join(f'#EXTINF:6.0,\n{i:05d}.ts\n' for i in range(low,end+1))
            if end==899:text+='#EXT-X-ENDLIST\n'
            body=text.encode()
        else:
            n=int(item[:-3])
            if not low<=n<=end:
                self.send_error(410)
                return
            body=(root/'media'/f'{n:05d}.ts').read_bytes()
            if (channel,n) in [(0,236),(1,801)]:
                body=body[:-37]
                corrupt.add(n)
        self.send_response(200)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
server=ThreadingHTTPServer(('127.0.0.1',0),Rolling)
threading.Thread(target=server.serve_forever,daemon=True).start()
nodes=[Pair(Source(f'http://127.0.0.1:{server.server_port}/{i}/index.m3u8'),0,'test',None,period=.032) for i in range(2)]
key=secrets.token_hex(16)
servers=[exchange(0,key,n) for n in nodes]
for i,n in enumerate(nodes):n.peer=Peer(servers[1-i].server_port,key)
output=root/'paired.raw'
proc=player(['--no-video','--ao=pcm','--ao-pcm-waveheader=no','--audio-format=s16','--ao-pcm-file='+str(output)])
orders=[[],[]]
initial=[0,0]
holds=[0,0]
stop=threading.Event()
def sink(i,data):
    n=nodes[i]
    if not orders[i]:initial[i]=n.store.ready()[0]
    while top<899 and n.store.cursor+299>top:
        if stop.wait(.003):raise RuntimeError('stopped')
    assert n.store.cursor==len(orders[i])
    orders[i].append(hashlib.sha256(data).hexdigest())
    if i==0:write_all(proc.stdin,data)
def watch(i,state):
    if state['phase']=='Hold':holds[i]+=1
cue=threading.Event()
cue.set()  # exercise automatic refusal of an early start
begin=time.monotonic()
with cf.ThreadPoolExecutor(2) as pool:
    tasks=[pool.submit(n.run,lambda data,i=i:sink(i,data),cue,lambda state,i=i:watch(i,state),stop,600) for i,n in enumerate(nodes)]
    try:
        while True:
            until=time.monotonic()+10
            while any(n.store.cursor<=top and n.store.ready()[1]<=top for n in nodes):
                for t in tasks:
                    if t.done():t.result()
                if time.monotonic()>until:raise RuntimeError(top,[n.status() for n in nodes])
                time.sleep(.008)
            if top%100==99:print(top+1,round(time.monotonic()-begin,1),[len(n.repaired) for n in nodes],initial,flush=True)
            if top==899:break
            top+=4
        for t in tasks:t.result(timeout=75)
    finally:
        stop.set()
        proc.stdin.close()
        code=proc.wait(timeout=30)
        for s in servers+[server]:s.shutdown();s.server_close()
expected=sha(root/'reference.raw')
actual=sha(output)
report=dict(mode='Step-paced. Each 4-segment batch waits for both buffers. No source archive.',programme_seconds=5400,cut_ranges_end_exclusive=cuts,initial_seconds=initial,holds=holds,corrupt=sorted(corrupt),elapsed=round(time.monotonic()-begin,1),mpv_exit=code,pcm_bytes=output.stat().st_size,reference=expected,received=actual,matched=expected==actual,ordered_identical=orders[0]==orders[1],readers=[dict(sent=len(orders[i]),repairs=len(n.repaired),during_loss=len(set(n.repaired)&set(range(*cuts[i]))),state=n.status()) for i,n in enumerate(nodes)])
Path(sys.argv[1]).write_text(json.dumps(report,indent=2))
print(report)
assert code==0 and actual==expected and orders[0]==orders[1] and holds==[0,0] and len(orders[0])==900
assert all(a>=1800 for a in initial) and all(r['during_loss']==200 for r in report['readers']) and corrupt=={236,801}
