"""Two independent YouTube readers. Volatile, loopback-only exchange over a trusted tunnel."""
import argparse
import concurrent.futures as cf
import getpass
import hashlib
import hmac
import json
import re
import secrets
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs,urlsplit
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler

from continuity import (MAX_PART,MiB,Media,Part,Playlist,Reserve,Source,fetch,inspect,
                        player,serve,write_all)


def video_key(link):
    url=urlsplit(link)
    if url.scheme!='https' or url.hostname not in ('www.youtube.com','youtube.com','youtu.be','m.youtube.com'):
        raise ValueError('Use a YouTube watch link')
    if url.hostname=='youtu.be':
        key=url.path.strip('/')
    elif url.path=='/watch':
        key=parse_qs(url.query).get('v',[''])[0]
    elif url.path.startswith('/live/'):
        key=url.path[6:].strip('/')
    else:
        key=''
    if not re.fullmatch('[a-zA-Z0-9_-]{11}',key):
        raise ValueError('Direct live video ID required')
    return key


def identity(link,quality):
    return hashlib.sha256((video_key(link)+'/'+quality).encode()).hexdigest()


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


class Peer:
    def __init__(self,port,secret):
        self.port=port
        self.secret=secret
        self.http=build_opener(ProxyHandler({}),LocalOnly())

    def read(self,path,limit):
        req=Request(f'http://127.0.0.1:{self.port}/{path}',headers={'Authorization':'Bearer '+self.secret})
        with self.http.open(req,timeout=4) as response:
            body=response.read(limit+1)
            if not 0<len(body)<=limit:
                raise ValueError('Bad peer response')
            return body

    def index(self):
        return json.loads(self.read('inventory',2*MiB))

    def fetch(self,part):
        return inspect(part,self.read('part/'+str(part.number),MAX_PART))


def exchange(port,secret,node):
    if len(secret)<32 or not secret.isascii() or not secret.isalnum():
        raise ValueError('Use a new 32-character pairing code')
    class HTTP(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_GET(self):
            host=self.headers.get('Host')
            auth=self.headers.get('Authorization','')
            if host!=f'127.0.0.1:{self.server.server_port}' or not hmac.compare_digest(
                    auth.encode(),('Bearer '+secret).encode()):
                self.send_error(403)
                return
            match=re.fullmatch('/part/([0-9]{1,14})',self.path)
            if self.path=='/inventory':
                body=json.dumps(node.inventory()).encode()
            elif match:
                with node.lock:
                    block=node.store.media.get(int(match.group(1)))
                body=block.body if block else None
            else:
                body=None
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            try:self.wfile.write(body)
            except OSError:pass
    server=ThreadingHTTPServer(('127.0.0.1',port),HTTP)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server


class Pair:
    # Keep explicit cue / legacy CLI behaviour unless the desktop opts in.
    independent=False
    def __init__(self,source,first,tag,peer,budget=4096*MiB,period=2,wait_for_end=False,target=1800):
        self.source,self.tag,self.peer,self.period=source,tag,peer,period
        self.store=Reserve(first,budget=budget,target=target)
        self.wait_for_end=wait_for_end
        self.lock=threading.Lock()
        self.direct={}
        self.hashes={}
        self.native=set()
        self.remote={}
        self.repaired=[]
        self.pending={}
        self.backoff={}
        self.sent_at={}
        self.conflict=''
        self.connected=False
        self.aligned=False
        self.available=False
        self.errors=0
        self.last_state={}
        self.edge=-1
        self.latest_local=-1
        self.skip_until=0
        self.fail_streak=0
        self.grace=max(.1,2*period)

    def inventory(self):
        with self.lock:
            s=self.store
            # Send no signed URLs or video ID. Only independently received bytes count for alignment.
            return dict(tag=self.tag,first=s.first,items=[
                (i,s.plan[i].seconds,self.hashes[i]) for i in self.native if i in s.media])

    def local(self,listing):
        s=self.store
        if listing.event:
            raise ValueError('Unexpected event manifest')
        if listing.parts[-1].number < self.latest_local:
            return  # stale origin refresh cannot rewind the receiver
        self.latest_local=listing.parts[-1].number
        self.available=True
        for p in listing.parts:
            if p.number<s.cursor:
                continue
            if p.number in s.plan and abs(p.seconds-s.plan[p.number].seconds)>.001:
                self.conflict='Source duration changed'
                return
            self.direct[p.number]=p
            self.sent_at.setdefault(p.number,time.monotonic())
            s.plan[p.number]=p
        if s.end is not None and self.latest_local>s.end:
            self.conflict='Source advanced after end marker'
            return
        if self.latest_local>s.known:
            s.known=self.latest_local
            s.last_change=time.monotonic()
        if listing.complete and self.latest_local==s.known:
            s.end=s.known

    def sync(self,other):
        if other['tag']!=self.tag or other['first']!=self.store.first:
            self.connected=False
            self.remote={}
            self.aligned=False
            self.conflict='Different stream or first segment'
            return
        self.connected=True
        parts={n:Part(n,dt,'',digest) for n,dt,digest in other['items']}
        overlap=self.native & parts.keys()
        s=self.store
        for i in overlap:
            if self.hashes[i]!=parts[i].digest or abs(s.plan[i].seconds-parts[i].seconds)>.001:
                self.conflict='Readers disagree on segment '+str(i)
                return
        if len(overlap)>=2:
            self.aligned=True
        if not self.aligned:
            return
        self.remote=parts
        for i,p in parts.items():
            if i<s.cursor:continue
            if i in self.hashes and self.hashes[i]!=p.digest:
                self.conflict='Peer content changed'
                return
            if i in s.plan and abs(s.plan[i].seconds-p.seconds)>.001:
                self.conflict='Peer timing mismatch'
                return
            s.plan.setdefault(i,Part(i,p.seconds,''))
            if i>s.known:
                if s.end is not None:
                    self.conflict='Conflicting stream end'
                    return
                s.known=i
                s.last_change=time.monotonic()

    def accept(self,p,media,remote):
        s=self.store
        digest=hashlib.sha256(media.body).hexdigest()
        if p.number in self.remote and digest!=self.remote[p.number].digest:
            self.conflict='Inconsistent segment '+str(p.number)
            return
        with self.lock:
            s.put(p,media)
            self.hashes[p.number]=digest
            if remote:
                self.repaired.append(p.number)
            else:
                self.native.add(p.number)

    def schedule(self,pool,now):
        s=self.store
        _,head=s.ready()
        remote_count=sum(remote for _,_,remote in self.pending.values())
        local_count=len(self.pending)-remote_count
        if remote_count>=2 and local_count>=4:return
        for i in range(head,min(s.known+1,head+1800)):
            if i in s.media or i in self.pending or i not in s.plan:continue
            if s.budget-s.total < (len(self.pending)+(1 if i==head else 2))*MAX_PART:
                if i==head and not self.pending:s.error='Memory limit reached'
                break
            use_peer=(self.connected and self.aligned and i in self.remote and
                      (i in s.failed or not self.available or
                       (i not in self.direct and i<=self.latest_local) or
                       (i not in self.direct and now-self.sent_at.setdefault(i,now)>self.grace)))
            if use_peer and remote_count<2 and now>=self.backoff.get((i,True),0):
                p=self.remote[i]
                self.pending[i]=(pool.submit(self.peer.fetch,p),p,True)
                remote_count+=1
            elif (i in self.direct and local_count<4 and self.available and now>=self.skip_until
                  and now>=self.backoff.get((i,False),0)):
                p=self.direct[i]
                self.pending[i]=(pool.submit(fetch,p),p,False)
                local_count+=1
            if remote_count>=2 and local_count>=4:break

    def release(self):
        return self.store.release()

    def end_gate(self):
        s=self.store
        return not self.wait_for_end or (s.end is not None and s.ready()[1]==s.end+1)

    def status(self):
        s=self.store
        a=s.status()
        if a['phase']=='Ready for cue' and not self.end_gate():
            a['phase']='Waiting for full feed'
        issue=self.conflict or a['issue']
        if not issue and not self.available:issue='Local feed offline'
        if not self.independent and not issue and not self.connected:issue='Peer unavailable'
        if not self.independent and not issue and not self.aligned:issue='Waiting for two matching segments'
        return dict(a,issue=issue,mirror=len(self.repaired),peer=self.connected,aligned=self.aligned,
                    local=self.available,native=len(self.native),source_errors=self.errors)

    def run(self,writer,cue,notify,stop,timeout=None):
        s=self.store
        origin=partner=writing=None
        due=peer_due=report=0
        start=time.monotonic()
        pool=cf.ThreadPoolExecutor(max_workers=8)
        sink=cf.ThreadPoolExecutor(max_workers=1)
        try:
            while not stop.is_set() and not s.complete:
                now=time.monotonic()
                if timeout is not None and now-start>timeout:raise TimeoutError('Trial timed out')
                if origin and origin.done():
                    try:listing=origin.result()
                    except Exception:
                        self.available=False
                        self.errors+=1
                    else:self.local(listing)
                    origin=None
                    due=now+self.period
                if not origin and now>=due and (s.end is None or not self.end_gate() or s.ready()[1]<=s.end):
                    origin=pool.submit(self.source.read)
                if partner and partner.done():
                    try:other=partner.result()
                    except Exception:self.connected=False
                    else:self.sync(other)
                    partner=None
                    peer_due=now+self.period
                if not partner and now>=peer_due:
                    partner=pool.submit(self.peer.index)
                for i,(future,p,remote) in list(self.pending.items()):
                    if not future.done():continue
                    del self.pending[i]
                    try:media=future.result()
                    except Exception:
                        s.faults+=1
                        s.failed[i]='waiting for an intact copy'
                        self.backoff[i,remote]=now+self.period*2
                        if not remote:
                            self.fail_streak+=1
                            if self.fail_streak>=4:self.skip_until=now+2*self.period
                    else:
                        if not remote:self.fail_streak=0
                        self.accept(p,media,remote)
                if writing and writing.done():
                    writing.result()
                    with self.lock:s.commit()
                    writing=None
                if self.conflict:
                    self.last_state=self.status()
                    notify(self.last_state)
                    raise ValueError(self.conflict)
                if not writing and not s.complete and (s.started or cue.is_set() and (self.independent or self.aligned) and self.end_gate()):
                    body=self.release()
                    if body is not None:writing=sink.submit(writer,body)
                self.schedule(pool,now)
                if now>=report or s.complete:
                    self.last_state=self.status()
                    notify(self.last_state)
                    report=now+min(.25,self.period)
                time.sleep(min(.025,self.period/5))
        finally:
            pool.shutdown(wait=False,cancel_futures=True)
            sink.shutdown(wait=False,cancel_futures=True)


def main():
    parser=argparse.ArgumentParser(description='Paired YouTube receivers • rehearsal only')
    parser.add_argument('side',choices=['A','B','C'])
    parser.add_argument('--auto-handoff',action='store_true',help='Automatic native SDL output with exact DVR repair')
    parser.add_argument('--buffer-minutes', type=int, choices=range(5,31), metavar='5..30',
                        help='Native startup reserve in whole minutes (default 30). Use the same value on A, B and C.')
    parser.add_argument('--muted',action='store_true',help='Start native output muted. Press M in the player to toggle sound.')
    parser.add_argument('--browser-output',action='store_true',help='Legacy output requiring an active browser tab')
    parser.add_argument('--exact-dvr',action='store_true',help='Repair verified YouTube segments in place. No approximate browser seek.')
    parser.add_argument('--approximate-seek',action='store_true',help='Legacy iframe fallback. May repeat or skip speech.')
    parser.add_argument('--guard-ads',action='store_true',help='Hold marked segments for manual review. Requires --dvr')
    parser.add_argument('--dvr',action='store_true',help='Enable gap repair and the off-air YouTube cue page in trio mode')
    parser.add_argument('--trio',action='store_true',help='Require three active receivers with independent uplinks')
    parser.add_argument('--quality',choices=['720p','1080p'],default='1080p')
    parser.add_argument('--wait-for-end',action='store_true',help='Require continuous media through an explicit end marker before GO')
    parser.add_argument('--monitor',type=int,default=8766)
    parser.add_argument('--ram-mib',type=int,default=4096)
    args=parser.parse_args()
    if args.browser_output and not args.auto_handoff:
        parser.error('--browser-output requires --auto-handoff')
    native=args.auto_handoff and not (args.browser_output or args.approximate_seek)
    if args.buffer_minutes is not None and not native:
        parser.error('--buffer-minutes requires native --auto-handoff')
    target=(args.buffer_minutes or 30)*60
    if args.muted and not native:
        parser.error('--muted requires native --auto-handoff')
    if args.approximate_seek and (not args.auto_handoff or args.exact_dvr):
        parser.error('--approximate-seek requires --auto-handoff without --exact-dvr')
    if args.auto_handoff and not args.approximate_seek:
        args.exact_dvr=True
    if args.exact_dvr and (not args.dvr or args.guard_ads):
        parser.error('--exact-dvr requires --dvr and cannot infer historic ad markers')
    if args.guard_ads and not args.dvr:parser.error('--guard-ads requires --dvr')
    if args.dvr and not args.trio:parser.error('--dvr requires --trio')
    if args.auto_handoff and (not args.dvr or args.guard_ads or args.wait_for_end):
        parser.error('--auto-handoff requires --trio --dvr and is separate from manual cue review and wait-for-end')
    if native:
        from importlib.util import find_spec
        if not find_spec('sdl2') or not find_spec('av'):
            raise SystemExit('Install the packages in continuity/requirements-native.txt')
    output_cmd='ffmpeg' if args.auto_handoff else 'mpv'
    for cmd in ('streamlink','ffprobe',output_cmd):
        if not shutil.which(cmd):raise SystemExit('Missing '+cmd)
    if args.ram_mib<256:raise SystemExit('Insufficient RAM allowance')
    url=getpass.getpass('YouTube video link (hidden) ').strip()
    tag=identity(url,args.quality)
    if target!=1800:tag+=f"-reserve-{target}"
    source=Source(url,args.quality,True)
    if args.side=='C' and not args.trio:parser.error('C requires --trio')
    primary=args.side=='A'
    if primary:
        port=8781
        key=secrets.token_hex(16)
        print('Enter this private one-time pairing code on the other receivers',key,flush=True)
    else:
        port=8782 if args.side=='B' else 8783
        key=getpass.getpass('Pairing code from A ').strip()
        first=int(input('First sequence number printed by A '))
        if first<0:raise ValueError('Invalid sequence')
    print('Waiting for the live playlist. Press Ctrl+C to stop.')
    while True:
        try:initial=source.read()
        except Exception:
            print('No compatible live playlist yet. Verify link, quality and access.')
            time.sleep(4)
        else:break
    if primary:
        first=initial.parts[0].number
        print('First sequence number for other receivers',first,flush=True)
    if args.trio:
        from trio_receiver import Partners, Trio
        partner=Partners({label:Peer(num,key) for label,num in zip('ABC',(8781,8782,8783)) if num!=port})
        cls=Trio
        if args.dvr:
            from dvr_receiver import DvrTrio
            cls=DvrTrio
    else:
        partner=Peer(8782 if primary else 8781,key)
        cls=Pair
    node=cls(source,first,tag,partner,budget=args.ram_mib*MiB,wait_for_end=args.wait_for_end,target=target)
    if args.dvr:
        node.video_id=video_key(url)
        node.guard_ads=args.guard_ads
        node.exact_dvr=args.exact_dvr
        if args.guard_ads:print('Ad guard enabled. After preview, type RELEASE and the displayed segment number to play that marked part in order.')
        if not args.auto_handoff and not args.exact_dvr:print(f'Open the OFF-AIR preview on one computer at http://127.0.0.1:{args.monitor}/dvr')
    node.local(initial)
    server=exchange(port,key,node)
    if native:
        from native_output import NativeOutput
        cue=threading.Event()
        stop=threading.Event()
        output=NativeOutput(node,cue,muted=args.muted)
        monitor=None
        try:
            if args.monitor:
                try:monitor=serve(args.monitor,node)
                except OSError:print('Optional monitor unavailable. Playback remains enabled.')
                else:print(f'Read-only status at http://127.0.0.1:{monitor.server_port}/')
            print(f'SDL starts automatically after {target//60} continuous minutes and two matched peers.')
            print('Press M in the player to toggle sound. F toggles fullscreen.')
            print('Only A should feed the hall. Ads may play. Keep this terminal open.')
            node.run(output.write,cue,output.update,stop)
            output.drain()
        finally:
            stop.set()
            output.close()
            for service in (server,monitor):
                if service:
                    service.shutdown()
                    service.server_close()
        return
    if args.auto_handoff:
        from handoff import Programme
        cue=threading.Event()
        stop=threading.Event()
        output=node.programme=Programme(node,cue)
        monitor=serve(args.monitor,node)
        print(f'Arm one output at http://127.0.0.1:{args.monitor}/programme')
        print('Exact DVR mode. Missing media holds playback at the gap.' if args.exact_dvr else
              'Approximate DVR mode. Speech can repeat or skip.')
        print('Check the sound output before the show. Ads may be present.')
        try:
            node.run(output.write,cue,output.update,stop)
            if output.finished:
                while time.monotonic()-output.last_seen<8 and not output.error:
                    if output.events and output.events[-1]['event']=='ended':break
                    time.sleep(.25)
        finally:
            stop.set()
            output.close()
            for service in (server,monitor):
                service.shutdown()
                service.server_close()
        return
    monitor=serve(args.monitor,node)
    print(f'Monitor at http://127.0.0.1:{args.monitor}/')
    print('When all are ready, type GO on each terminal on the same cue.')
    cue=threading.Event()
    stop=threading.Event()
    proc=None
    def operator():
        for command in sys.stdin:
            release=re.fullmatch(r'RELEASE ([0-9]{1,14})',command.strip())
            if args.guard_ads and release:
                if not node.confirm_ad(int(release.group(1))):print('No matching pending ad cue')
                continue
            if command.strip()!='GO' or cue.is_set():continue
            state=node.last_state
            if (state.get('phase')=='Ready for cue' and state.get('peer') and
                    state.get('aligned') and state.get('local') and not state.get('issue')):
                cue.set()
                if not args.guard_ads:return
                continue
            print('Cue declined. Check reserve, feed, partner and warnings.')
    def write(data):
        nonlocal proc
        if proc is None:proc=player()
        write_all(proc.stdin,data)
    def check(state):
        if proc and proc.poll() is not None and not node.store.complete:
            raise BrokenPipeError('Player closed')
    threading.Thread(target=operator,daemon=True).start()
    try:
        node.run(write,cue,check,stop)
        if proc:
            proc.stdin.close()
            if proc.wait():raise BrokenPipeError('Player stopped')
            print('End of input. Confirm final words at the hall.')
    finally:
        stop.set()
        for service in (server,monitor):
            service.shutdown()
            service.server_close()
        if proc and proc.poll() is None:proc.terminate()


if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('Stopped. RAM reserve discarded.')
    except Exception as exc:
        # URLs and playlist credentials must never appear in logs.
        print('STOP •',type(exc).__name__,'• Check playback, monitor, link and peer setup.',file=sys.stderr)
        sys.exit(1)
