"""Real HTTP, full buffer, fault injection, mpv PCM comparison and whole mux digest."""
import sys, os, threading, time, json, hashlib
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import Source,Receiver,Reserve,player,write_all,serve
lab=Path(os.environ['LAB'])
root=lab/'media'
out=Path(sys.argv[1])
out.mkdir(exist_ok=True)
times=time.monotonic
requests={}
began=times()
paced='--paced' in sys.argv
opened=None
speed=30
pace=.2
after_start=[]
class Origin(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        now=times()-began
        name=self.path.split('/')[-1]
        key=self.path
        requests[key]=requests.get(key,0)+1
        primary=self.path.startswith('/r1/')
        elapsed=0 if opened is None else (times()-opened)*speed
        if now<.75 or 4<now<7 or (paced and 120<=elapsed<1320):
            self.send_error(503);return
        if name=='protected.m3u8':
            data=(root/name).read_bytes()
            if paced:
                advertised=min(900,300+int(elapsed/6))
                if advertised<900:
                    data=b'\n'.join(data.splitlines()[:5+advertised*3])+b'\n'

        elif len(name)==8 and name[:5].isdigit() and name.endswith('.ts'):
            i=int(name[:5])
            if primary and i in [0,305,899]:
                self.send_error(404);return
            if i==298 and requests[key]<=2:
                self.send_error(503);return
            if i==450 and now<30 and not paced:
                self.send_error(503);return
            data=(root/name).read_bytes()
            if primary and i==8:data=data[:len(data)//2]
            if primary and i==22:data=(root/'00021.ts').read_bytes()
            if primary and i==673:data=bytes([data[0]^1])+data[1:]
            if primary and i==820:data=b''
        else:self.send_error(404);return
        self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers()
        try:self.wfile.write(data)
        except OSError:pass
http=ThreadingHTTPServer(('127.0.0.1',0),Origin)
threading.Thread(target=http.serve_forever,daemon=True).start()
def feed(route):return Source(f'http://127.0.0.1:{http.server_port}/{route}/protected.m3u8')
s=Reserve(0,event='rehearsal90')
r=Receiver(s,feed('r1'),feed('r2'),period=.5)
desk=serve(8775,r)
cue=threading.Event()
proc=None
sent=hashlib.sha256()
gate={}
def write(data):
    global proc,opened
    if proc is None:
        gate.update(s.status())
        opened=times()
        assert s.cursor==0 and gate['reserve']>=1800
        print('First release',gate['reserve'],flush=True)
        proc=player(['--no-video','--ao=pcm','--ao-pcm-waveheader=no','--audio-format=s16',
                     '--ao-pcm-file='+str(lab/'recovered.raw')])
    if paced:
        time.sleep(max(0,opened+s.cursor*pace-times()))
    sent.update(data)
    write_all(proc.stdin,data)
def digest(f):
    with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def monitor(a):
    a['wall']=round(times()-began,2)
    a['virtual']=None if opened is None else round((times()-opened)*speed,2)
    if opened is not None:after_start.append(a)
    print(json.dumps(a),file=log,flush=True)
    if a['phase']=='Ready for cue':cue.set()
    if round(a['wall']*4)%40==0:print(a['phase'],a['next'],a['reserve'],a['issue'],flush=True)
try:
    with (out/'trace.ndjson').open('w') as log:
        r.run(write,cue,monitor,timeout=330)
    proc.stdin.close()
    assert proc.wait(timeout=30)==0
    expected=hashlib.sha256()
    for i in range(900):expected.update((root/f'{i:05d}.ts').read_bytes())
    results=dict(initial_seconds=gate['reserve'],sent_seconds=s.sent,segments=s.cursor,
                 reference_pcm=digest(lab/'reference.raw'),recovered_pcm=digest(lab/'recovered.raw'),
                 expected_ts=expected.hexdigest(),actual_ts=sent.hexdigest(),mirror_repairs=r.used_mirror,
                 retries=s.faults,manifest_errors=r.bad,elapsed=round(times()-began,2),
                 audio_bytes=(lab/'recovered.raw').stat().st_size,peak_mib=max(json.loads(x)['mib'] for x in (out/'trace.ndjson').read_text().splitlines()))
    results.update(paced=paced,speed=speed if paced else None,
                   holds=sum(a['phase']=='Hold' for a in after_start),
                   simulated_blackout_s=1200 if paced else None)
    print(results)
    (out/'proof.json').write_text(json.dumps(results,indent=2))
    assert results['reference_pcm']==results['recovered_pcm'] and results['actual_ts']==results['expected_ts']
    assert s.sent==5400 and s.cursor==900 and r.used_mirror>=7
finally:
    (out/'requests.json').write_text(json.dumps(requests,indent=2))
    if proc and proc.poll() is None:proc.terminate()
    http.shutdown();desk.shutdown()
