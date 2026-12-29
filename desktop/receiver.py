"""Desktop session coordinator. Receiver and SDL playback stay independent of the UI."""
import concurrent.futures
import json
from pathlib import Path
import re
import secrets
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'continuity'))
from continuity import Source, inspect
from dvr_receiver import DvrTrio
from link_pair import identity, video_key
from mesh import Mesh, encode
from native_output import NativeOutput
from venue import VenueFallback
from trio_receiver import Partners


class Partner:
    def __init__(self, mesh, role, session):
        self.mesh, self.role, self.session = mesh, role, session

    def index(self):
        return json.loads(self.mesh.request(self.role,'inventory',session=self.session))

    def fetch(self, part):
        data=self.mesh.request(self.role,'part',session=self.session,number=part.number)
        return inspect(part,data)


def canonical(link):
    return 'https://www.youtube.com/watch?v='+video_key(link.strip())


def valid(config):
    return (isinstance(config,dict) and set(config)=={'session','video','quality','target','first'}
            and isinstance(config['session'],str) and re.fullmatch('[0-9a-f]{32}',config['session'])
            and isinstance(config['video'],str) and re.fullmatch('[a-zA-Z0-9_-]{11}',config['video'])
            and config['quality'] in ('720p','1080p')
            and type(config['target'])==int and config['target'] in range(300,1801,60)
            and type(config['first'])==int and 0<=config['first']<2**53)


class LocalOnly:
    """No discovery, device credentials, ports or background peer worker."""
    role='A'
    hosting=True
    ip=None
    me='local'
    error=''

    def __init__(self):
        self.roster={'A':self.me}
        self.directory={}

    def close(self):
        pass


class Room:
    def __init__(self, root, ip=None, prefix=None, **network):
        self.lock=threading.RLock()
        self.peers={}
        self.venue=None
        self.fallback=None
        self.monitor=None
        self.start_silent=False
        self.node=self.config=self.job=None
        self.state={}
        self.notice=''
        self.ignored=None
        self.finished=None
        self.closed=threading.Event()
        self.solo=ip is None
        self.late=False
        self.mesh=LocalOnly() if self.solo else Mesh(root,ip,prefix,self.respond,**network)
        if not self.solo:
            self.worker=threading.Thread(target=self.follow,daemon=True)
            self.worker.start()

    def respond(self, request):
        with self.lock:
            if request.get('action')=='status':
                return encode(dict(role=self.mesh.role, config=self.config if self.mesh.role=='A' else None,
                                   ended=self.finished, late=self.late, phase=self.state.get('phase') or self.notice or 'Online',
                                   reserve=self.state.get('native_output',{}).get('remaining',0),
                                   muted=self.state.get('native_output',{}).get('muted',self.mesh.role!='A' or self.start_silent),
                                   running=self.job is not None))
            node=self.node
            if node is None or not self.config or request.get('session')!=self.config['session']:
                return None
        if request['action']=='inventory':
            return encode(node.inventory())
        if request['action']=='part' and type(request.get('number'))==int:
            with node.lock:
                m=node.store.media.get(request['number'])
                return m.body if m else None

    def status_of(self,role):
        try:
            status=json.loads(self.mesh.request(role,'status'))
            if isinstance(status,dict) and status.get('role')==role:
                return status
        except (OSError, ValueError, EOFError, KeyError):
            pass
        return None

    def follow(self):
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            while not self.closed.wait(.8):
                roster=self.mesh.roster
                if not roster:
                    self.peers={}
                    continue
                roles=[r for r in roster if r!=self.mesh.role]
                peers={r:v for r,v in zip(roles,pool.map(self.status_of,roles)) if v}
                with self.lock:
                    if self.closed.is_set() or roster!=self.mesh.roster:
                        continue
                    self.peers=peers
                    # A missing host never stops a running backup. Only an explicit
                    # stop of this session or a local user action can discard it.
                    host=peers.get('A')
                    if host:
                        config=host.get('config')
                        if self.config and host.get('ended')==self.config['session']:
                            self.stop()
                        if valid(config) and self.job is None and config['session']!=self.ignored:
                            self.launch(config.copy())

    def start(self, link, minutes=30, quality='1080p', *, silent=False):
        with self.lock:
            if not self.mesh.role:
                raise ValueError('Choose single laptop or complete pairing first.')
            if self.job:
                raise ValueError('End playback on this laptop first.')
            try:
                key=video_key(canonical(link))
            except ValueError:
                raise ValueError('Paste a direct YouTube watch or live link.') from None
            config=dict(session=secrets.token_hex(16),video=key,quality=quality,target=minutes*60,first=0)
            if not valid(config):
                raise ValueError('Check the resolution and delay.')
            self.start_silent=silent or self.mesh.role!='A'
            self.launch(config,local_start=True)

    def launch(self,config,*,local_start=False):
        self.late=False
        if self.monitor:
            self.monitor.clear()
        self.notice='Waiting for live video'
        self.state={}
        cancel=self.job=threading.Event()
        self.fallback=VenueFallback(*self.venue) if self.venue else None
        if self.fallback:
            threading.Thread(target=self.fallback.watch,args=(self,cancel),daemon=True).start()
        self.current=config['session']
        self.ignored=None
        self.finished=None
        threading.Thread(target=self.run,args=(config,cancel,local_start),daemon=True).start()

    def run(self,config,cancel,local_start):
        output=partners=None
        reason='Playback complete'
        try:
            url=canonical('https://youtu.be/'+config['video'])
            quality=config['quality']
            source=Source(url,quality,True)
            while not cancel.is_set():
                try:
                    listing=source.read()
                    if listing.complete:
                        raise ValueError('Already ended')
                    break
                except Exception:
                    self.notice='Waiting for a compatible live stream. Check the link and internet.'
                    cancel.wait(4)
            if cancel.is_set():
                return
            role=self.mesh.role
            if local_start:
                config['first']=listing.parts[0].number
            # A late backup cannot depend on A to supply an expired opening.
            # Keep its own cursor and flag the offset for AV alignment.
            self.late=config['first']<listing.parts[0].number
            first=max(config['first'],listing.parts[0].number)
            share=role=='A' or not local_start
            partners=Partners({r:Partner(self.mesh,r,config['session'])
                               for r in self.mesh.roster if share and r!=role})
            node=DvrTrio(source,first,identity(url,quality)+config['session'],
                         partners,target=config['target'],period=1)
            node.session_first=config['first']
            node.independent=True
            node.exact_dvr=True
            node.video_id=config['video']
            node.local(listing)
            cue=threading.Event()
            output=NativeOutput(node,cue,muted=role!='A' or self.start_silent,monitor_key=self.monitor.key if self.monitor else None)
            with self.lock:
                if cancel.is_set():
                    return
                self.node=node
                self.config=config
                self.notice='Filling reserve'

            if self.monitor:
                output.prepare()

            def update(state):
                output.update(state)
                self.state=state
            node.run(output.write,cue,update,cancel)
            if not cancel.is_set():
                output.drain()
        except BrokenPipeError:
            reason='Player closed or stalled. Check the backup before restarting.'
        except Exception as exc:
            reason='Receiver stopped ('+type(exc).__name__+'). Check peers and input.'
        finally:
            stopped=cancel.is_set()
            cancel.set()
            if output:
                if self.monitor:
                    self.monitor.data[3]=1
                output.close()
            if partners:
                partners.close()
            with self.lock:
                self.ignored=config['session']
                self.node=self.config=self.job=None
                self.state={}
                self.notice='Stopped' if stopped else reason

    def stop(self):
        with self.lock:
            if self.job:
                if self.monitor:
                    self.monitor.data[3]=1
                self.finished=self.current
                self.notice='Stopping…'
                self.job.set()
                self.config=None

    def close(self):
        self.closed.set()
        self.stop()
        self.mesh.close()
