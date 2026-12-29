"""Concurrent wall-clock outage trials. No media files. Independent live reference is read-only."""
import concurrent.futures as cf
import hashlib
import json
import secrets
import subprocess as sp
import sys
import threading
import time
import weakref
import zlib
import socket
import http.client
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import Source, Reserve, Playlist, fetch, serve, write_all
from link_pair import exchange, Peer, video_key, identity
from trio_receiver import Partners
from dvr_receiver import DvrTrio
from handoff import Programme
from native_output import NativeOutput
from youtube_dvr import prime

URL='https://www.youtube.com/watch?v=-PWMxjBgr0k'
RATE=44100
SOLO = '--exhaust-only' in sys.argv[3:]
EXHAUST = SOLO or '--exhaust' in sys.argv[3:]
# Outage minutes -> startup reserve minutes. All three groups run in parallel.
CASES={17:15,25:22,35:30} if EXHAUST else {}
if SOLO:
    selection = sys.argv[sys.argv.index('--exhaust-only')+1:]
    if not selection or selection[0] not in ('15','22','30'):
        raise SystemExit('Use --exhaust-only 15, 22 or 30')
    CASES = {k:v for k,v in CASES.items() if v == int(selection[0])}
NATIVE=EXHAUST or '--native29' in sys.argv[3:]
DURATIONS=tuple(CASES) if EXHAUST else (29,) if NATIVE or '--retry29' in sys.argv[3:] else (5,10,20,29)
GATE=max(CASES.values(),default=30)*12
CLOCK=time.monotonic
stop=threading.Event()
cache=weakref.WeakValueDictionary()
lock=threading.Lock()


def digest(b):
    return hashlib.sha256(b).hexdigest()


def canonical(m):
    # Only coalesce immutable objects AFTER separate fetches & validation.
    key=digest(m.body)
    with lock:
        cached=cache.get(key)
        if cached is None:
            cache[key]=m
            return m
        if cached!=m:raise ValueError('Media conflict')
        return cached


class Reader(Source):
    def __init__(self,gate):
        super().__init__(URL,'1080p',True)
        self.gate=gate
        self.last=None
        self.blocked=0
        self.initial_contact=None
        self.sealed=None

    def read(self):
        if self.gate.is_set():
            self.blocked+=1
            raise OSError('All routes offline')
        if self.initial_contact is None:self.initial_contact=CLOCK()
        if self.sealed is not None:return self.sealed
        listing=super().read()
        if self.last is not None and listing.parts[-1].number>=self.last:
            # Limit network use once the post-outage comparison is safely queued.
            parts=[p for p in listing.parts if p.number<=self.last]
            if not parts:
                raise ValueError('Trial end passed before the final playlist was observed')
            # The simulated end must remain immutable while earlier DVR gaps fill.
            self.sealed=Playlist(parts,True,listing.event)
            return self.sealed
        return listing


class Node(DvrTrio):
    def accept(self,p,media,remote):
        super().accept(p,canonical(media),remote)


class Audio:
    """Decode real AAC continuously. Save hashes of consecutive one-second stereo PCM blocks."""
    def __init__(self,fmt,paced):
        self.hashes=[]
        self.checksums=[]
        self.started=None
        self.last=None
        self.delays=[]
        cmd=['ffmpeg','-nostdin','-loglevel','error','-probesize','512000','-analyzeduration','500000']
        if paced:cmd+=['-re']
        cmd+=['-f',fmt,'-i','pipe:0','-map','0:a:0','-vn','-ar',str(RATE),'-ac','2','-f','s16le','pipe:1']
        self.proc=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE)
        self.thread=threading.Thread(target=self.receive,daemon=True)
        self.thread.start()

    def receive(self):
        while True:
            b=self.proc.stdout.read(4*RATE)
            if len(b)<4*RATE:return
            t=CLOCK()
            if self.started is None:self.started=t
            if self.last and t-self.last>1.6:
                self.delays.append((len(self.hashes),round(t-self.last,3)))
            self.last=t
            self.hashes.append(digest(b))
            if NATIVE:
                self.checksums.extend(f'{zlib.adler32(b[i:i+17640],0):08X}' for i in range(0,len(b),17640))

    def write(self,b):
        write_all(self.proc.stdin,b)

    def close(self):
        try:self.proc.stdin.close()
        except OSError:pass
        try:self.proc.wait(timeout=3)
        except sp.TimeoutExpired:self.proc.kill();self.proc.wait()


class Tap:
    def __init__(self,audio,downstream):
        self.audio=audio
        self.downstream=downstream

    def write(self,b):
        self.audio.write(b)
        if self.downstream is not None:return self.downstream.write(b)
        return len(b)


class Output(Programme):
    def __init__(self,n,cue,screen):
        super().__init__(n,cue)
        self.screen=screen
        self.audio=Audio('mp4',not screen)
        self.records=[]

    def log(self,name,**values):
        self.records.append(dict(t=round(CLOCK()-self.started,3),event=name,**values))

    def stream(self,req):
        old=req.wfile
        headers=req.end_headers
        def start_body():
            headers()
            req.wfile=Tap(self.audio,old)
        req.end_headers=start_body
        try:super().stream(req)
        finally:
            req.wfile=old
            req.end_headers=headers

    def connect_sink(self):
        # Supply exactly the same MP4 muxer with a dedicated real-time decoder.
        self.armed=True
        self.viewer='decoder'
        req=SimpleNamespace(wfile=None,headers={'X-Viewer':self.viewer},send_response=lambda n:None,
                            end_headers=lambda:None,send_header=lambda *args:None)
        threading.Thread(target=self.stream,args=(req,),daemon=True).start()

    def update(self,state):
        if not self.screen:
            self.played=len(self.audio.hashes)
            self.last_seen=CLOCK()
        super().update(state)


class NativeTest(NativeOutput):
    def __init__(self,n,cue):
        super().__init__(n,cue,self.observe_audio,muted=EXHAUST or '--muted' in sys.argv[3:])
        self.audio=Audio('mpegts',False)
        self.records=[]
        self.frames=[]

    def observe_audio(self,count,checksum,now):
        self.frames.append((count,checksum,round(now-self.started,5)))

    def write(self,b):
        super().write(b)
        self.audio.write(b)


class Trial:
    def __init__(self,minutes,port):
        self.minutes=minutes
        self.target=CASES.get(minutes,30)*60
        self.gate=threading.Event()
        self.gate.set()
        self.cue=threading.Event()
        self.nodes=[Node(Reader(self.gate),0,identity(URL,'1080p'),None,period=2) for _ in range(3)]
        self.a=self.nodes[0]
        for n in self.nodes:
            n.exact_dvr=True
            n.video_id=video_key(URL)
        self.screen=not NATIVE and minutes==max(DURATIONS) and '--retry29' not in sys.argv[3:]
        self.servers=[]
        if NATIVE:
            self.out=NativeTest(self.a,self.cue)
            self.monitor=serve(port,self.a)
            self.servers.append(self.monitor)
        else:
            self.out=self.a.programme=Output(self.a,self.cue,self.screen)
        if self.screen:self.servers.append(serve(port,self.a))
        elif not NATIVE:self.out.connect_sink()
        self.sent=[]
        self.up=self.first_fix=self.all_fixed=None
        self.fail=None
        self.snapshots=[]
        self.end_at=self.target+minutes*60+65
        self.result=None
        self.finished=False
        self.local_stop=threading.Event()

    def seed(self,roll,first):
        key=secrets.token_hex(16)
        self.boundary=first+GATE
        self.first=first=self.boundary-self.target//5
        self.last=self.boundary+self.minutes*12+19
        peers=[exchange(0,key,n) for n in self.nodes]
        self.servers.extend(peers)
        for j,n in enumerate(self.nodes):
            n.peer=Partners({str(i):Peer(x.server_port,key) for i,x in enumerate(peers) if i!=j})
            n.source.last=self.last
            n.store=Reserve(first,target=self.target)
            n.local(Playlist([roll[j][i][0] for i in range(first,self.boundary)],False,''))
            for i in range(first,self.boundary):
                n.accept(*roll[j][i],False)
            if n.store.ready()!=(self.target,self.boundary):raise ValueError('Non-contiguous prefill')
        for j,n in enumerate(self.nodes):
            n.sync({str(i):k.inventory() for i,k in enumerate(self.nodes) if i!=j})
            if n.conflict or len(n.matched)!=2:raise ValueError('Incomplete three-way match')

    def writer(self,b):
        n=self.a
        i=n.store.cursor
        if i!=self.first+len(self.sent) or digest(b)!=n.hashes[i]:raise ValueError('Write sequence mismatch')
        m=n.store.media[i]
        self.out.write(b)
        self.sent.append([i,n.hashes[i],m.audio_in,m.audio_out,m.video_in,m.video_out,round(CLOCK()-self.start,3)])

    def begin(self,pool,t0):
        self.start=t0
        self.out.started=t0
        self.out.update(self.a.status())
        if not self.cue.is_set():raise ValueError('Output gate did not open')
        self.work=[pool.submit(self.a.run,self.writer,self.cue,self.out.update,self.local_stop)]
        self.work+=[pool.submit(n.run,None,threading.Event(),lambda s:None,self.local_stop) for n in self.nodes[1:]]

    def tick(self,t):
        if self.finished:return
        if NATIVE and self.monitor and t>=12:
            port=self.monitor.server_port
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
            conn.request('GET','/status')
            snapshot=json.loads(conn.getresponse().read())
            conn.close()
            if snapshot['native_output']['seconds']<=0:raise RuntimeError('No native audio')
            self.monitor.shutdown()
            self.monitor.server_close()
            self.servers.remove(self.monitor)
            self.monitor=None
            with socket.socket() as sock:
                if sock.connect_ex(('127.0.0.1',port))==0:raise RuntimeError('Monitor still reachable')
            self.out.records.append(dict(event='monitor closed',t=round(CLOCK()-self.start,3),before=snapshot['native_output']))
            print('MONITOR OFF',self.out.records[-1],flush=True)
        if self.up is None and t>=self.minutes*60:
            self.return_reserve=round(max(0,self.target-self.out.played),3)
            self.up=round(t,3)
            self.gate.clear()
        for w in self.work:
            if w.done():w.result()
        if t>35 and not self.out.audio.hashes:raise RuntimeError('No decoded audio')
        if self.out.phase=='hold' or self.out.error:raise RuntimeError('Player on hold '+self.out.error)
        if self.up is not None:
            if self.first_fix is None and self.boundary in self.a.hashes:
                self.first_fix=round(t,3)
                self.fix_reserve=round(max(0,self.target-self.out.played),3)
            if self.all_fixed is None and min(n.store.ready()[1] for n in self.nodes)>self.boundary+12*self.minutes+1:
                self.all_fixed=round(t,3)
        if min(self.out.played,len(self.out.audio.hashes))>=self.end_at:
            self.finished=True
        if t>self.end_at+max(0,self.minutes*60-self.target)+155:raise TimeoutError('Output deadline exceeded')

    def status(self,t):
        o=self.out
        return dict(native_status=self.a.last_state.get('native_output'),video_frames=getattr(o,'video_frames',None),underruns=getattr(o,'underruns',None),t=round(t,2),pos=round(o.played,2),pcm_s=len(o.audio.hashes),
                    ready=[n.store.ready()[0] for n in self.nodes],
                    offline=self.gate.is_set(),held=self.a.store.held,
                    faults=[n.store.faults for n in self.nodes],
                    recovered=[len(n.restored) for n in self.nodes],
                    blocked=[n.source.blocked for n in self.nodes],
                    count=len(self.sent),error=self.fail)

    def finish(self,dest):
        self.local_stop.set()
        self.finished=True
        self.out.close()
        for w in getattr(self,'work',[]):
            try:w.result(timeout=3)
            except Exception:pass
        self.out.audio.close()
        for server in self.servers:server.shutdown();server.server_close()
        self.result=dict(minutes=self.minutes,target=self.target,first=self.first,boundary=self.boundary,screen=self.screen,
            restored_at=self.up,available_at_return=getattr(self,'return_reserve',None),
            first_recovered=self.first_fix,available_at_first_fix=getattr(self,'fix_reserve',None),
            all_contiguous=self.all_fixed,failed=self.fail,events=self.out.records,
            sent=self.sent,observations=self.snapshots,reference_start=self.start,
            pcm=self.out.audio.hashes,pcm_delays=self.out.audio.delays,
            peer_hashes=[n.hashes for n in self.nodes],recovered=[sorted(n.restored) for n in self.nodes],
            blocked=[n.source.blocked for n in self.nodes],
            first_request=[round(n.source.initial_contact-self.start,3) if n.source.initial_contact else None for n in self.nodes])
        if NATIVE:
            self.result.update(native=self.out.frames,video_frames=self.out.video_frames,
                               underruns=self.out.underruns,mute_log=self.out.mute_log)
        (dest/f'{self.minutes}m.json').write_text(json.dumps(self.result))
        for n in self.nodes:
            n.store.media.clear()


def preflight(trials):
    origins=[Source(URL,'1080p',True) for _ in range(3)]
    roll=[{} for _ in origins]
    with cf.ThreadPoolExecutor(12) as pool:
        for cycle in range(40):
            lists=list(pool.map(lambda s:s.read(),origins))
            top=min(l.parts[-1].number for l in lists)
            first=top-GATE+1
            if cycle and all(all(i in row for i in range(first,top+1)) for row in roll):
                if NATIVE or all(r.out.proc and r.out.armed for r in trials):
                    return roll,first
                time.sleep(1)
                continue
            lists=list(pool.map(lambda x:prime(x[0],x[1],first),zip(origins,lists)))
            jobs={}
            for j,l in enumerate(lists):
                for p in l.parts:
                    if p.number<=top and p.number not in roll[j]:
                        jobs[pool.submit(fetch,p)]=(j,p)
            for task in cf.as_completed(jobs):
                j,p=jobs[task]
                try:roll[j][p.number]=(p,canonical(task.result()))
                except Exception as e:print('Retry prefill',j,p.number,type(e).__name__,flush=True)
            print('Buffered parts',list(map(len,roll)),top,flush=True)
    raise TimeoutError('Preflight did not complete')


def control(src,roll,first,last,dest,*,lead=GATE,filename="control.json"):
    """Verification only. There is no control-to-trial interface or peer link."""
    audio=Audio('mpegts',False)
    ref={}
    observations=[]
    failure=None
    try:
        for i in range(first,first+lead):
            m=roll[0][i][1]
            ref[i]=digest(m.body)
            audio.write(m.body)
        del roll
        i=first+lead
        while not stop.is_set() and i<=last:
            try:listing=src.read()
            except Exception:
                time.sleep(1)
                continue
            if listing.parts[0].number>i:raise ValueError('Verification reader lost a segment')
            for p in listing.parts:
                if p.number!=i or i>last:continue
                try:m=fetch(p)
                except Exception:break
                ref[i]=digest(m.body)
                audio.write(m.body)
                observations.append((i,round(CLOCK(),3)))
                i+=1
            time.sleep(1.4)
    except Exception as e:
        failure=type(e).__name__+' '+str(e)[:65]
    finally:
        audio.close()
        (dest/filename).write_text(json.dumps(dict(first=first,segments=ref,live=observations,
            pcm=audio.hashes,checksums=audio.checksums,failed=failure)))
    return len(ref),len(audio.hashes),failure


def run(dest,port):
    if dest.exists():raise ValueError('Use a new trial directory')
    dest.mkdir(parents=True)
    trials=[Trial(m,port+i if NATIVE else port) for i,m in enumerate(DURATIONS)]
    print('Native auto' if NATIVE else 'Arm',port,flush=True)
    pool=cf.ThreadPoolExecutor(20)
    try:
        roll,first=preflight(trials)
        for r in trials:r.seed(roll,first)
        # Different opening segments require independent AAC decoder priming.
        refs={r.minutes:pool.submit(control,Source(URL,'1080p',True),roll,r.first,r.last,dest,
                lead=r.target//5,filename=f'control-{r.minutes}m.json' if EXHAUST else 'control.json')
              for r in (trials if EXHAUST else trials[-1:])}
        del roll
        t0=CLOCK()
        print('START',time.time(),first,first+GATE,flush=True)
        for r in trials:r.begin(pool,t0)
        record=-6
        while not all(r.finished for r in trials):
            if (dest/'stop').exists():break
            t=CLOCK()-t0
            for r in trials:
                if r.finished:continue
                try:r.tick(t)
                except Exception as e:
                    r.fail=type(e).__name__+' '+str(e)[:85]
                    r.finished=True
                if t-record>=5 or r.finished:
                    r.snapshots.append(r.status(t))
                if r.finished:
                    print('END',r.minutes,t,r.fail,flush=True)
                    r.finish(dest)
            if t-record>=5:
                record=t
                latest={r.minutes:r.snapshots[-1] for r in trials}
                if all(f.done() for f in refs.values()):latest['control']=[f.result() for f in refs.values()]
                tmp=dest/'now.tmp'
                tmp.write_text(json.dumps(latest))
                tmp.replace(dest/'now.json')
                print(round(t,1),[(r.minutes,r.snapshots[-1]['pos'],r.snapshots[-1]['pcm_s'],r.snapshots[-1]['ready'][0],r.snapshots[-1]['recovered'][0],r.fail) for r in trials],flush=True)
            time.sleep(.08)
    finally:
        stop.set()
        for r in trials:
            if r.result is None and hasattr(r,'first') and hasattr(r,'start'):
                r.fail=r.fail or 'Interrupted'
                r.finish(dest)
            elif r.result is None:
                r.out.close()
                r.out.audio.close()
        pool.shutdown(wait=True,cancel_futures=True)
    if any(r.fail for r in trials) or any(f.result()[-1] for f in refs.values()):raise RuntimeError('Check individual trial reports')


if __name__=='__main__':run(Path(sys.argv[1]),int(sys.argv[2]))
