"""Accelerated, step-paced integration test. No connection to YouTube."""
import concurrent.futures as cf
import hashlib,json,os,secrets,sys,time,threading,subprocess
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from link_pair import Source,Peer,exchange,write_all
from trio_receiver import Partners
from dvr_receiver import DvrTrio
root=Path(os.environ['LAB'])
cuts=[(324,524),(556,568),(580,872)]
top=3
lost=[0]*3
damage=set()
def blocked():return any(a<=top<b for a,b in cuts)
class Origin(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        _,ch,name=self.path.split('/')
        edge=top
        if blocked():
            lost[int(ch)]+=1
            self.send_error(503)
            return
        if name.endswith('.m3u8'):
            # The fixture's reselected playlist exposes 32 minutes of history.
            # Initial/ordinary polls expose only the newest 30 seconds.
            fresh=name=='fresh.m3u8'
            low=max(0,edge-(319 if fresh else 4))
            text=f'#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXT-X-MEDIA-SEQUENCE:{low}\n'
            for i in range(low,edge+1):
                if i in (125,440,790):text+='#EXT-X-DATERANGE:CLASS="CUEPOINT-AD",ID="warn"\n'
                text+=f'#EXTINF:6,\n{i:05d}.ts\n'
            if edge==899:text+='#EXT-X-ENDLIST\n'
            body=text.encode()
        else:
            i=int(name[:-3])
            if not edge-319<=i<=edge:
                self.send_error(410)
                return
            body=(root/'media'/name).read_bytes()
            if i in (370,671) and (ch,i) not in damage:
                damage.add((ch,i))
                body=body[:-113]
        self.send_response(200)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
def decode(dest):
    return subprocess.Popen(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-f','mpegts','-i','pipe:0','-map','0:a:0','-f','s16le',str(dest)],stdin=subprocess.PIPE)
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
ref=root/'reference.pcm'
clean=decode(ref)
original=[]
with clean.stdin:
    for i in range(900):
        b=(root/'media'/f'{i:05d}.ts').read_bytes()
        original.append(hashlib.sha256(b).digest())
        write_all(clean.stdin,b)
assert clean.wait()==0
print('reference',ref.stat().st_size,flush=True)
server=ThreadingHTTPServer(('127.0.0.1',0),Origin)
threading.Thread(target=server.serve_forever,daemon=True).start()
key=secrets.token_hex(16)
nodes=[]
for i in range(3):
    base=f'http://127.0.0.1:{server.server_port}/{i}/'
    source=Source(base+'fresh.m3u8')
    source.direct=base+'rolling.m3u8'
    nodes.append(DvrTrio(source,0,'speech',None,period=.042))
servers=[exchange(0,key,n) for n in nodes]
for i,n in enumerate(nodes):n.peer=Partners({str(j):Peer(s.server_port,key) for j,s in enumerate(servers) if i!=j})
stop=threading.Event()
cue=threading.Event()
cue.set()
start=time.monotonic()
initial=[0]*3
sent=[0]*3
holds=[0]*3
result=root/'recovered.pcm'
decoder=decode(result)
def write(i,body):
    if not sent[i]:initial[i]=nodes[i].store.ready()[0]
    while top!=899 and sent[i]+299>top:
        if stop.wait(.006):raise RuntimeError('Stopped')
    assert original[sent[i]]==hashlib.sha256(body).digest()
    if i==0:write_all(decoder.stdin,body)
    sent[i]+=1
def watch(i,state):
    if state['phase']=='Hold':holds[i]+=1
with cf.ThreadPoolExecutor(3) as pool:
    tasks=[pool.submit(n.run,lambda data,i=i:write(i,data),cue,lambda s,i=i:watch(i,s),stop,700) for i,n in enumerate(nodes)]
    try:
        while True:
            until=time.monotonic()+120
            if blocked():
                # Move the event clock four segments per step even though all reads fail.
                time.sleep(.085)
            else:
                while any(n.store.ready()[1]<=top for n in nodes):
                    for job in tasks:
                        if job.done():job.result()
                    if time.monotonic()>until:raise RuntimeError(top,[n.status() for n in nodes])
                    time.sleep(.009)
            if top%100==99 or any(top in (a-1,b-1,b+3) for a,b in cuts):
                print(top+1,round(time.monotonic()-start,2),sent,[n.probes for n in nodes],[len(n.restored) for n in nodes],flush=True)
            if top==899:break
            top+=4
        for task in tasks:task.result(timeout=90)
    finally:
        stop.set()
        decoder.stdin.close()
        exitcode=decoder.wait(timeout=30)
        for s in servers+[server]:s.shutdown();s.server_close()
report=dict(test='Synthetic speech, 3 receivers on one Mac, all paths HTTP 503 together. Step-paced, waits for recovery between batches. Fixture explicitly provides 32 minutes of history after reselection. No YouTube or real-time guarantee.',cuts_seconds=[6*(b-a) for a,b in cuts],initial=initial,sent=sent,holds=holds,http_503=lost,truncated=len(damage),history_reads=[n.probes for n in nodes],history_accepted=[len(n.restored) for n in nodes],peer_copies=[len(n.repaired) for n in nodes],cue_metadata=[len(n.cues) for n in nodes],pcm_bytes=result.stat().st_size,reference=digest(ref),recovered=digest(result),ffmpeg=exitcode)
Path(sys.argv[1]).write_text(json.dumps(report,indent=2))
print(report)
assert all(lost) and all(n.probes for n in nodes) and sent==[900]*3 and min(initial)>=1800
assert exitcode==0 and report['reference']==report['recovered']
