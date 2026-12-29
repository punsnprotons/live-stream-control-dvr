"""One local output, HTTPS YouTube fallback. Never put credentials in logs."""
import hmac
import json
import math
from pathlib import Path
import secrets
import subprocess
import threading
import time

from continuity import write_all


class Programme:
    def __init__(self,node,cue,*,rehearsal=False):
        self.node=node
        self.cue=cue
        self.rehearsal=rehearsal
        self.secret=secrets.token_hex(24)
        self.lock=threading.Lock()
        self.started=time.monotonic()
        self.armed=False
        self.proc=None
        self.events=[]
        self.viewer=None
        self.played=0.
        self.last_seen=0
        self.frozen=None
        self.flushed=False
        self.closed=False
        self.error=''
        self.connected=False
        self.finished=False
        self.phase='disarmed'

    def log(self,name,**details):
        self.events.append(dict(t=round(time.monotonic()-self.started,2),event=name,**details))
        if len(self.events)>1600:del self.events[:100]

    def snapshot(self):
        return dict(phase=self.phase,armed=self.armed,played=self.played,gap=self.frozen,flushed=self.flushed,
                    finished=self.finished,error=self.error,rehearsal=self.rehearsal)

    def handle(self,req):
        if req.headers.get('Host')!=f'127.0.0.1:{req.server.server_port}':
            req.send_error(403);return
        if req.path=='/programme' and req.command=='GET':
            page=Path(__file__).with_name('programme.html').read_text(encoding='utf8')
            if getattr(self.node,'exact_dvr',False):
                page=page.replace('__EXACT__','true').replace('The live check starts muted.', 'Exact DVR mode uses a single local player.')
                page=page.split('<script src="https://www.youtube.com/iframe_api"')[0]+'</body></html>'
            body=(page.replace('__EXACT__','false').replace('__VIDEO__',self.node.video_id).replace('__KEY__',self.secret)
                  .replace('__MUTED__',json.dumps(self.rehearsal))).encode()
            req.send_response(200)
            req.send_header('Content-Type','text/html; charset=utf-8')
            req.send_header('Content-Length',str(len(body)))
            req.send_header('Referrer-Policy','strict-origin-when-cross-origin')
            req.send_header('Cache-Control','no-store')
            req.send_header('X-Frame-Options','DENY')
            req.end_headers()
            req.wfile.write(body)
            return
        token=req.headers.get('X-Programme','')
        if not hmac.compare_digest(token.encode(),self.secret.encode()):
            req.send_error(403);return
        if req.path=='/programme/feed' and req.command=='GET':
            self.stream(req);return
        if req.path!='/programme/report' or req.command!='POST':
            req.send_error(404);return
        try:
            size=int(req.headers.get('Content-Length','0'))
            if not 1<=size<=1024:raise ValueError()
            report=json.loads(req.rfile.read(size))
            viewer=report['viewer']
            if not isinstance(viewer,str) or not 1<=len(viewer)<=64:raise ValueError()
            if report.get('state') not in ('calibrate','armed','buffer','drain','waiting','seeking','dvr','hold','ended'):
                raise ValueError()
            values={k:round(float(report.get(k,0)),3) for k in ('pos','yt','target','frames','edge','audioBytes','dropped','wall','requestAt','unmutedAt','localEndAt','boundary','muteRetry')}
            if not all(math.isfinite(v) and 0<=v<=1e10 for v in values.values()):raise ValueError()
        except (ValueError,TypeError,KeyError,OverflowError):
            req.send_error(400);return
        with self.lock:
            if self.viewer is None:self.viewer=viewer
            if viewer!=self.viewer:
                req.send_error(409);return
            phase=report['state']
            self.phase=phase
            self.last_seen=time.monotonic()
            if phase=='armed' and not self.armed:
                self.armed=True
                self.log('clock calibrated')
            if phase in ('buffer','drain') and values['pos']<=self.node.store.sent+1:
                self.played=max(self.played,values['pos'])
            self.log(phase,**values,muted=bool(report.get('muted',True)),
                     reason=str(report.get('reason',''))[:85])
        req.send_response(204);req.end_headers()

    def stream(self,req):
        with self.lock:
            if self.connected or not self.armed or req.headers.get('X-Viewer')!=self.viewer:
                req.send_error(409);return
            self.connected=True
        try:
            # A single remux preserves packet order and timestamps across all input chunks.
            proc=subprocess.Popen(['ffmpeg','-nostdin','-loglevel','error','-probesize','1500000',
                '-analyzeduration','1200000','-f','mpegts','-i','pipe:0','-map','0:v:0','-map','0:a:0',
                '-c','copy','-bsf:a','aac_adtstoasc','-movflags','frag_keyframe+delay_moov+default_base_moof',
                '-frag_duration','1000000','-f','mp4','pipe:1'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            self.proc=proc
            req.send_response(200)
            req.send_header('Content-Type','video/mp4')
            req.send_header('Cache-Control','no-store')
            req.send_header('Connection','close')
            req.end_headers()
            while not self.closed:
                block=proc.stdout.read1(131072)
                if not block:break
                req.wfile.write(block)
            if not self.closed:
                if proc.wait(timeout=8)!=0 or not (self.frozen or self.finished):
                    self.error='Unexpected end of local media'
                else:
                    self.flushed=True
                    self.log('remux flushed')
        except (OSError,subprocess.TimeoutExpired):
            if not self.closed:self.error='Local media connection lost'
        finally:
            req.close_connection=True

    def write(self,body):
        while not self.closed and not self.error and self.node.store.sent-self.played>=15:
            if time.monotonic()-self.last_seen>12:
                self.error='Programme heartbeat lost'
                break
            time.sleep(.06)
        if self.error or self.closed or self.frozen:
            raise BrokenPipeError('Local output stopped')
        write_all(self.proc.stdin,body)

    def update(self,state):
        node=self.node
        if self.error:raise RuntimeError(self.error)
        if self.armed and self.proc and not self.cue.is_set() and state['phase']=='Ready for cue' and (
                state.get('local') and state.get('aligned') and not state.get('issue') and
                len(state.get('matched_peers',[]))==2 and time.monotonic()-self.last_seen<4):
            self.log('programme started',reserve=state['reserve'])
            self.cue.set()
        d=state['dvr']
        if not self.frozen and self.proc and state['phase']=='Hold' and d['armed'] and (
                d['gap']==state['next'] and d['utc'] and d['timed'] and node.store.started):
            self.frozen=dict(number=d['gap'],utc=d['utc'],sent=state['sent'])
            self.log('boundary latched',**self.frozen)
            self.proc.stdin.close()
        if self.proc and node.store.complete and not self.finished:
            self.finished=True
            self.proc.stdin.close()
        state['programme']=self.snapshot()

    def close(self):
        self.closed=True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:self.proc.kill()
