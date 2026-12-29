"""Portable receiver for authorised, muxed H.264/AAC MPEG-TS HLS. Standard library only."""
import argparse
from datetime import datetime
import concurrent.futures as futures
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen

MAX_PART = 32 << 20
MiB = 1 << 20


@dataclass(frozen=True)
class Part:
    number: int
    seconds: float
    url: str
    digest: str = ''
    utc: float | None = None
    ad_cue: bool = False


@dataclass(frozen=True)
class Playlist:
    parts: list
    complete: bool
    event: str


def parse(text, base):
    """Reject formats that cannot be checked rather than silently skipping tags."""
    if not text.lstrip().startswith('#EXTM3U'):
        raise ValueError('Expected HLS')
    number, duration, event, digest = 0, None, '', ''
    parts, ended = [], False
    utc, cue = None, False
    for line in map(str.strip, text.splitlines()):
        if not line:
            continue
        if line.startswith('#EXT-X-MEDIA-SEQUENCE:'):
            if parts:
                raise ValueError('Sequence reset')
            number = int(line.split(':', 1)[1])
        elif line.startswith('#EXTINF:'):
            if duration is not None:
                raise ValueError('Missing segment URI')
            duration = float(line.split(':', 1)[1].split(',')[0])
        elif line.startswith('#EXT-X-PROGRAM-DATE-TIME:'):
            stamp=datetime.fromisoformat(line.split(':',1)[1].replace('Z','+00:00'))
            if stamp.tzinfo is None:
                raise ValueError('Missing programme timezone')
            utc=stamp.timestamp()
        elif line.startswith(('#EXT-X-CUE-OUT', '#EXT-X-CUEPOINT:')) or (
                line.startswith('#EXT-X-DATERANGE:') and ('CUEPOINT-AD' in line or 'SCTE35-OUT=' in line)):
            cue=True
        elif line.startswith('#FC-EVENT:'):
            event = line[10:]
            if not re.fullmatch('[a-zA-Z0-9_-]{1,80}', event):
                raise ValueError('Invalid event')
        elif line.startswith('#FC-SHA256:'):
            digest = line[11:]
            if not re.fullmatch('[0-9a-f]{64}', digest):
                raise ValueError('Invalid digest')
        elif line == '#EXT-X-ENDLIST':
            ended = True
        elif line == '#EXT-X-DISCONTINUITY' or line.startswith((
                '#EXT-X-KEY:', '#EXT-X-BYTERANGE:', '#EXT-X-MAP:', '#EXT-X-STREAM-INF:',
                '#EXT-X-GAP', '#EXT-X-SKIP:', '#EXT-X-PART:', '#EXT-X-I-FRAMES-ONLY')):
            raise ValueError('Unsupported playlist boundary or format')
        elif not line.startswith('#'):
            if ended or number < 0 or not duration or not 0 < duration <= 20:
                raise ValueError('Invalid part')
            if event and not digest:
                raise ValueError('No integrity data')
            parts.append(Part(number, duration, urljoin(base, line), digest, utc, cue))
            cue=False
            if utc is not None:utc+=duration
            number += 1
            duration, digest = None, ''
    if not parts or duration is not None or digest:
        raise ValueError('Incomplete playlist')
    return Playlist(parts, ended, event)


def get(url, limit=MAX_PART):
    u = urlsplit(url)
    if u.scheme != 'https' and not (u.scheme == 'http' and u.hostname in ('localhost','127.0.0.1','::1')):
        raise ValueError('Use HTTPS or loopback')
    with urlopen(url, timeout=7) as r:
        data = r.read(limit + 1)
        if len(data) > limit or not data or (r.headers.get('Content-Length') and
                                            int(r.headers['Content-Length']) != len(data)):
            raise ValueError('Bad response length')
        return data, r.geturl()


def media_command(tool):
    app = os.environ.get('LSC_MEDIA')
    if not app:
        return [tool]
    if tool == 'streamlink':
        return [sys.executable, '-m', 'streamlink']
    return [str(Path(app) / (tool + ('.exe' if sys.platform == 'win32' else '')))]


def window_flags():
    return getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def select(url, quality):
    proc = subprocess.run([*media_command('streamlink'), '--no-config', '--stream-url', url, quality],
                          capture_output=True, timeout=20, creationflags=window_flags())
    if proc.returncode or not proc.stdout.startswith(b'https://'):
        raise ValueError('No direct HLS feed for requested quality')
    return proc.stdout.decode().strip()


def playlist(url):
    raw, final = get(url, 4*MiB)
    return parse(raw.decode('utf-8-sig'), final)


@dataclass(frozen=True)
class Media:
    body: bytes
    audio_in: float
    audio_out: float
    video_in: float
    video_out: float
    resolution: tuple


def inspect(part, body):
    if not body or len(body) % 188 or body[::188] != b'G' * (len(body)//188):
        raise ValueError('Damaged transport')
    if part.digest and hashlib.sha256(body).hexdigest() != part.digest:
        raise ValueError('Wrong hash')
    p = subprocess.run([*media_command('ffprobe'),'-v','error','-protocol_whitelist','pipe','-f','mpegts',
                        '-show_entries','packet=codec_type,pts_time,duration_time:stream=codec_name,width,height',
                        '-of','json','-i','pipe:0'], input=body, capture_output=True, timeout=12, creationflags=window_flags())
    if p.returncode or p.stderr:
        raise ValueError('Unreadable packets')
    info = json.loads(p.stdout)
    if sorted(s['codec_name'] for s in info['streams']) != ['aac','h264']:
        raise ValueError('Require H264 and AAC')
    video = next(s for s in info['streams'] if s['codec_name']=='h264')
    def span(kind):
        stream = sorted((float(x['pts_time']),float(x['duration_time']))
                        for x in info['packets'] if x['codec_type']==kind)
        if not stream:
            raise ValueError('Missing track')
        start = end = stream[0][0]
        for pts, dt in stream:
            if not (0 < dt < .2 and abs(pts-end) <= (.004 if kind=='audio' else .020)):
                raise ValueError('Internal timestamp gap')
            end = pts + dt
        if abs(end-start-part.seconds) > (.15 if kind=='audio' else .09):
            raise ValueError('Short track')
        return start,end
    ai,ao = span('audio')
    vi,vo = span('video')
    if max(abs(ai-vi),abs(ao-vo)) > .15:
        raise ValueError('Track offset')
    return Media(body,ai,ao,vi,vo,(video['width'],video['height']))


def fetch(part):
    return inspect(part, get(part.url)[0])


# MPEG-TS uses a 33-bit presentation clock at 90 kHz. Probing separate
# segments can change from large positive to negative PTS just before wrap.
PTS_PERIOD = (1 << 33) / 90000


def join_errors(audio_end, video_end, audio_start, video_start):
    shift = 0
    if (min(audio_end, video_end) > PTS_PERIOD - 90
            and max(audio_end, video_end) < PTS_PERIOD + 1
            and -90 < min(audio_start, video_start) and max(audio_start, video_start) < 1):
        shift = PTS_PERIOD
    return abs(audio_start + shift - audio_end), abs(video_start + shift - video_end)


class Reserve:
    """One writer owns this state. Later segments can never advance the release cursor."""
    def __init__(self, first, target=1800, budget=4096*MiB, event=''):
        self.first = self.cursor = first
        self.target, self.budget, self.event = target, budget, event
        self.plan, self.media, self.failed = {}, {}, {}
        self.known = first-1
        self.total = self.sent = self.faults = 0
        self.end = self.last = None
        self.started = self.held = False
        self.error = ''
        self.last_change = time.monotonic()

    def update(self, listing):
        if listing.event != self.event:
            raise ValueError('Different event')
        top = listing.parts[-1].number
        if top < self.known or (self.end is not None and top != self.end):
            raise ValueError('Timeline reset')
        for part in listing.parts:
            old = self.plan.get(part.number)
            if old and (part.digest != old.digest or abs(part.seconds-old.seconds) > .001):
                raise ValueError('Source revision')
        for part in listing.parts:
            if part.number >= self.cursor:
                self.plan[part.number] = part
        if top > self.known:
            self.last_change = time.monotonic()
        self.known = top
        if listing.complete:
            self.end = top

    def put(self, part, media):
        i = part.number
        if i < self.cursor or i in self.media:
            return
        if self.total + len(media.body) > self.budget:
            raise MemoryError('Reserve full')
        self.media[i] = media
        self.total += len(media.body)
        self.failed.pop(i,None)

    def ready(self):
        end, seconds, previous = self.cursor, 0, self.last
        while end in self.media:
            m = self.media[end]
            if previous:
                audio, video = join_errors(previous.audio_out, previous.video_out,
                                           m.audio_in, m.video_in)
                if audio > .004 or video > .020 or m.resolution != previous.resolution:
                    break
            previous = m
            seconds += self.plan[end].seconds
            end += 1
        return seconds,end

    def release(self):
        secs, boundary = self.ready()
        if not self.started:
            if secs + .0001 < self.target:
                return None
            self.started = True
        if self.cursor == boundary:
            self.held = True
            return None
        if self.held and secs < 12 and (self.end is None or boundary <= self.end):
            return None
        self.held = False
        return self.media[self.cursor].body

    def commit(self):
        # Advance only after the entire segment has been accepted by the pipe.
        m = self.media.pop(self.cursor)
        self.total -= len(m.body)
        self.sent += self.plan[self.cursor].seconds
        self.cursor += 1
        self.last = m

    @property
    def complete(self):
        return self.end is not None and self.cursor == self.end+1

    def status(self):
        seconds, boundary = self.ready()
        stalled = time.monotonic()-self.last_change>15 and self.end is None
        broken = boundary <= self.known and (boundary not in self.plan or
                 boundary in self.failed or boundary in self.media)
        message = self.error or ('Source stopped advancing' if stalled else '')
        if broken:
            message = 'Check segment '+str(boundary)+' • '+self.failed.get(boundary,
                      'timestamp mismatch' if boundary in self.media else 'outside playlist')
        state = ('Sent to player' if self.complete else 'Hold' if self.held else
                 'Feeding player' if self.started else 'Ready for cue' if seconds>=self.target else 'Filling')
        return dict(phase=state, reserve=round(seconds,2), target=self.target, sent=round(self.sent,2),
                    next=self.cursor, first=self.first, last=self.known, boundary=boundary,
                    issue=message, checked=len(self.media), retries=self.faults,
                    mib=round(self.total/MiB), ranges=intervals(sorted(self.media)))


def intervals(numbers):
    out=[]
    for n in numbers:
        if out and n==out[-1][1]+1:
            out[-1][1]=n
        else:
            out.append([n,n])
    return out


class Source:
    def __init__(self, url, quality='1080p', youtube=False):
        self.url, self.youtube, self.quality = url, youtube, quality
        self.direct = None if youtube else url
        self.resolved = 0

    def read(self):
        if self.youtube and (not self.direct or time.monotonic()-self.resolved>900):
            self.direct = select(self.url,self.quality)
            self.resolved = time.monotonic()
        try:
            return playlist(self.direct)
        except Exception:
            if self.youtube:
                self.direct = None
            raise


class Receiver:
    """Non-blocking manifest refresh, parallel validation, single ordered output."""
    def __init__(self, store, source, mirror=None, period=2, workers=4):
        self.store, self.source, self.mirror = store, source, mirror
        self.period, self.workers = period, workers
        self.retry = {}
        self.alternate = {}
        self.used_mirror = 0
        self.pending = {}
        self.last_state = {}
        self.cooldown = 0
        self.consecutive = 0
        self.bad = 0

    def request(self, part):
        try:
            return fetch(part), False
        except Exception:
            alt = self.alternate.get(part.number)
            if not part.digest or not alt or part.digest != alt.digest:
                raise
            return fetch(alt), True

    def refresh(self):
        listing = None
        try:
            listing = self.source.read()
        except Exception:
            if self.mirror is None:
                raise
        backup = None
        if self.mirror:
            try:
                backup = self.mirror.read()
            except Exception:
                if listing is None:
                    raise
        return listing, backup

    def ingest(self, primary, backup):
        s = self.store
        if backup:
            if not s.event or backup.event != s.event:
                raise ValueError('Mirror requires matching event')
            self.alternate = {p.number:p for p in backup.parts}
        if primary and (not backup or primary.parts[-1].number>=s.known):
            s.update(primary)
        if backup and backup.parts[-1].number >= s.known:
            # Preserve primary URLs where present. Only identical hashes can fill gaps.
            if primary:
                main = {p.number:p for p in primary.parts}
                for p in backup.parts:
                    if p.number in main and main[p.number].digest != p.digest:
                        raise ValueError('Mirrors disagree')
                backup = Playlist([main.get(p.number,p) for p in backup.parts],
                                  backup.complete,backup.event)
            s.update(backup)

    def run(self, writer, cue, notify, timeout=None):
        s = self.store
        start = time.monotonic()
        reading = writing = None
        due = announced = 0
        pool = futures.ThreadPoolExecutor(max_workers=self.workers+1)
        output = futures.ThreadPoolExecutor(max_workers=1)
        try:
            while not s.complete:
                now = time.monotonic()
                if timeout and now-start > timeout:
                    raise TimeoutError('Rehearsal limit reached')
                if reading and reading.done():
                    try:
                        a,b = reading.result()
                    except Exception:
                        s.error = 'Source unavailable • retrying'
                        self.bad += 1
                    else:
                        self.ingest(a,b)
                        s.error = '' if a else 'Using archive mirror'
                    reading = None
                    due = now + self.period
                if not reading and now>=due and (s.end is None or s.failed or len(s.plan)<s.end-s.first+1):
                    reading = pool.submit(self.refresh)
                for i in list(self.pending):
                    task,part = self.pending[i]
                    if not task.done():
                        continue
                    del self.pending[i]
                    try:
                        m,alt = task.result()
                    except Exception as e:
                        s.faults += 1
                        self.consecutive += 1
                        if self.consecutive >= self.workers:
                            self.cooldown = now + min(5, self.period*min(3,self.consecutive//self.workers))
                        s.failed[i] = 'integrity check failed' if isinstance(e,ValueError) else 'fetch failed'
                        self.retry[i] = now + self.period
                    else:
                        self.consecutive = 0
                        s.put(part,m)
                        self.used_mirror += int(alt)
                        self.retry.pop(i,None)
                if writing and writing.done():
                    writing.result()
                    s.commit()
                    writing = None
                if not writing and not s.complete and (s.started or cue.is_set()):
                    data = s.release()
                    if data is not None:
                        writing = output.submit(writer,data)
                if now>=self.cooldown and len(self.pending)<self.workers and not s.complete:
                    seconds,head=s.ready()
                    for i in range(head,min(s.known+1,head+1200)):
                        if len(self.pending)>=self.workers:
                            break
                        if i in s.media or i in self.pending or i not in s.plan or self.retry.get(i,0)>now:
                            continue
                        free = s.budget-s.total-len(self.pending)*MAX_PART
                        if free < MAX_PART*(1 if i==head else 2):
                            if i==head and not self.pending:
                                s.error='Memory limit • waiting for space'
                            break
                        part = s.plan[i]
                        self.pending[i]=(pool.submit(self.request,part),part)
                if now>=announced or s.complete:
                    self.last_state = dict(s.status(),source_errors=self.bad,mirror=self.used_mirror)
                    notify(self.last_state)
                    announced=now+.25
                active = list(x[0] for x in self.pending.values())
                if writing:
                    active.append(writing)
                if active:
                    futures.wait(active, timeout=.05,return_when=futures.FIRST_COMPLETED)
                else:
                    time.sleep(.04)
        finally:
            pool.shutdown(wait=False,cancel_futures=True)
            output.shutdown(wait=False,cancel_futures=True)


def player(extras=()):
    return subprocess.Popen(['mpv','--no-config','--cache=no','--demuxer-readahead-secs=1',
                             '--no-terminal','--no-resume-playback','--title=FC rehearsal',
                             *extras,'-'],stdin=subprocess.PIPE)


def write_all(pipe, data):
    if pipe.write(data)!=len(data):
        raise BrokenPipeError('Incomplete player write')
    pipe.flush()


def serve(port, receiver):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_POST(self):
            if hasattr(receiver,'programme'):
                receiver.programme.handle(self)
            else:self.send_error(404)
        def do_GET(self):
            if self.path.startswith('/programme') and hasattr(receiver,'programme'):
                receiver.programme.handle(self)
                return
            if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
                self.send_error(403)
                return
            if self.path=='/':
                body=Path(__file__).with_name('desk.html').read_bytes()
                typ='text/html'
            elif (self.path=='/dvr' and getattr(receiver,'video_id',None)
                  and not getattr(receiver,'exact_dvr',False) and not hasattr(receiver,'programme')):
                page=Path(__file__).with_name('dvr.html').read_text(encoding='utf-8')
                body=page.replace('__VIDEO_ID__',receiver.video_id).encode()
                typ='text/html'
            elif self.path=='/status':
                snapshot=receiver.last_state
                # The last remux flush can finish after the receiver exits its input loop.
                if hasattr(receiver,'programme'):
                    snapshot=dict(snapshot,programme=receiver.programme.snapshot())
                body=json.dumps(snapshot).encode()
                typ='application/json'
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type',typ+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server


def main():
    import getpass
    parser=argparse.ArgumentParser(description='FC receiver • manual cue • RAM only')
    parser.add_argument('--youtube',action='store_true')
    parser.add_argument('--event',help='Expected authorised archive identifier')
    parser.add_argument('--mirror',action='store_true')
    parser.add_argument('--first',type=int,help='Confirmed first segment number')
    parser.add_argument('--quality',choices=['1080p','720p'],default='1080p')
    parser.add_argument('--port',type=int,default=8775)
    parser.add_argument('--memory-mib',type=int,default=4096)
    args=parser.parse_args()
    for tool in ['ffprobe','mpv']+(['streamlink'] if args.youtube else []):
        if not shutil.which(tool):
            parser.error('Missing on PATH: '+tool)
    if args.mirror and not args.event:
        parser.error('Mirroring needs an identified checksummed archive')
    if args.youtube and args.event:
        parser.error('Use either an archive or YouTube')
    if args.memory_mib<256:
        parser.error('Reserve limit too small')
    url=getpass.getpass('Authorised source URL (hidden) > ').strip()
    source=Source(url,args.quality,args.youtube)
    mirror=Source(getpass.getpass('Matching archive mirror URL (hidden) > ').strip()) if args.mirror else None
    if args.first is None:
        if args.event:
            first=0
        else:
            listing=source.read()
            first=listing.parts[0].number
            print('Earliest available segment',first,'• confirm the opening separately.')
            if input('Type EARLIEST to accept this unverified starting point > ')!='EARLIEST':
                return
    else:
        first=args.first
    if first<0:
        parser.error('Negative sequence number')
    store=Reserve(first,budget=args.memory_mib*MiB,event=args.event or '')
    receiver=Receiver(store,source,mirror)
    server=serve(args.port,receiver)
    print(f'Operator monitor   http://127.0.0.1:{args.port}/')
    cue=threading.Event()
    def operator():
        while True:
            if input('Type GO only after Ready for cue > ').strip()=='GO' and receiver.last_state.get('phase')=='Ready for cue':
                cue.set()
                return
            print('Still waiting for a full verified run of segments and your cue.')
    threading.Thread(target=operator,daemon=True).start()
    proc=None
    def write(data):
        nonlocal proc
        if proc is None:
            proc=player()
        write_all(proc.stdin,data)
    def monitor(state):
        if proc and proc.poll() is not None and not store.complete:
            raise BrokenPipeError('Player closed')
    try:
        receiver.run(write,cue,monitor)
        if proc:
            proc.stdin.close()
            if proc.wait()!=0:
                raise BrokenPipeError('Player stopped')
            print('End of input. Check the last cue before clearing the hall.')
    finally:
        server.shutdown()
        if proc and proc.poll() is None:
            proc.terminate()


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Stopped. Volatile buffer discarded.')
    except Exception as exc:
        print('HOLD •',type(exc).__name__,'• check source, format, player and opening before restarting.')
        sys.exit(1)
