"""Opt-in, muted live audit of two real Room instances with simulated uplink loss."""
import os
os.environ.update(SDL_AUDIODRIVER='dummy', DVR_HIDDEN_TEST='1', QT_QPA_PLATFORM='offscreen')
import argparse
import concurrent.futures as cf
import hashlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import time
from unittest.mock import patch
import zlib

import receiver
from continuity import Source, fetch, media_command
from mesh import comparison
from native_output import NativeOutput
from venue import VenueFallback
from youtube_dvr import prime
import subprocess


def wait(test, timeout=15):
    deadline=time.monotonic()+timeout
    while not test():
        if time.monotonic()>deadline:
            raise TimeoutError('Rehearsal deadline')
        time.sleep(.1)


def reference(url, first, seconds):
    # No media or transport shared with the receivers. Re-read published history
    # independently, joining PCM across segment boundaries in one decoder.
    s=Source(url,'1080p',True)
    listing=s.read()
    entries=prime(s,listing,first).parts if listing.parts[0].number>first else listing.parts
    parts=[p for p in entries if p.number>=first][:seconds//5+2]
    if len(parts)<seconds//5+2 or any(p.number!=first+i or p.seconds!=5 for i,p in enumerate(parts)):
        raise ValueError('Incomplete reference')
    with cf.ThreadPoolExecutor(4) as pool:
        def read(p):
            for i in range(3):
                try:return fetch(p).body
                except Exception:
                    if i==2:raise
        data=list(pool.map(read,parts))
    audio=subprocess.run([*media_command('ffmpeg'),'-nostdin','-loglevel','error','-f','mpegts',
        '-i','pipe:0','-map','0:a:0','-vn','-ar','44100','-ac','2','-f','s16le','pipe:1'],
        input=b''.join(data),capture_output=True,check=True).stdout
    if len(audio)<seconds*176400:raise ValueError('Short reference audio')
    return ([hashlib.sha256(b).hexdigest() for b in data],
            [f'{zlib.adler32(audio[i:i+17640],0):08X}' for i in range(0,seconds*176400,17640)])


def run(url,dest,prefill=False,exhaust=False):
    prefill=prefill or exhaust
    seconds=365 if exhaust else (585 if prefill else 360)
    rooms=[]
    records={}
    actions=[]
    clock=time.monotonic
    def elapsed():return clock()-start
    def phase():return elapsed() if not prefill else (clock()-playing[0] if playing else 0)
    playing=[]
    class Feed(Source):
        def __init__(self,*args):
            super().__init__(*args)
            # Only A can start until it has a first playlist.
            self.role='AB'[len(records)]
            self.entry=records[self.role]=dict(frames=[],sent=[],blocked=0)
            self.seed=prefill
        def read(self):
            t=phase()
            # The first two blackouts lift only after the venue request.
            short_cuts=((45<=t<87 and self.role=='A' and not any(a[0]=='A' for a in actions)) or
                (95<=t<137 and self.role=='B' and not any(a[0]=='B' for a in actions)) or
                155<=t<240 or 260<=t<264 or 273<=t<277)
            if (10<=t<335 if exhaust else short_cuts):
                self.entry['blocked']+=1
                raise OSError('Test input offline')
            listing=super().read()
            if self.seed:
                beginning=(rooms[0].config['first'] if self.role=='B' else listing.parts[-1].number-59)
                listing=prime(self,listing,beginning)
                self.seed=False
            return listing
    class Output(NativeOutput):
        def __init__(self,node,*args,**kwargs):
            rec=node.source.entry
            super().__init__(node,*args,observe=lambda n,h,t:rec['frames'].append((n,h,t)),**kwargs)
            assert self.muted
            rec['out']=self
        def write(self,data):
            self.node.source.entry['sent'].append(hashlib.sha256(data).hexdigest())
            super().write(data)
    def fallback(profile,interface):
        def request(*args):
            actions.append((profile,round(phase(),2)))
            if exhaust:return phase()>=335
            return phase()<155 or phase()>=240
        return VenueFallback(profile,interface,connect=request)
    with tempfile.TemporaryDirectory() as home, patch.object(receiver,'Source',Feed), patch.object(receiver,'NativeOutput',Output), patch.object(receiver,'VenueFallback',fallback):
        sockets=[socket.socket() for _ in 'AB']
        for s in sockets:s.bind(('127.0.0.1',0))
        targets=[s.getsockname() for s in sockets]
        for s in sockets:s.close()
        try:
            for role,(ip,port) in zip('AB',targets):
                r=receiver.Room(Path(home)/role,ip,8,port=port,targets=targets)
                r.venue=(role,'simulated')
                rooms.append(r)
            a,b=rooms
            a.mesh.hosting=True
            wait(lambda:all(r.mesh.proposed() for r in rooms))
            assert len({comparison(r.mesh.proposed()) for r in rooms})==1
            for r in rooms:r.mesh.pair(r.mesh.proposed())
            wait(lambda:all(len(r.peers)==1 for r in rooms))
            start=clock()
            a.start(url,5,'1080p',silent=True)
            wait(lambda: all(r.node for r in rooms),55)
            assert a.config==b.config
            first=a.config['first']
            next_log=0
            with cf.ThreadPoolExecutor(1) as pool:
                ref=None
                while True:
                    if any(r.job is None for r in rooms):raise RuntimeError([r.notice for r in rooms])
                    t=elapsed()
                    if not playing and all(r['frames'] for r in records.values()):
                        playing.append(clock())
                        print('Playback started',round(t,1),flush=True)
                    if t>=next_log:
                        print(round(t),[(r.state.get('phase'),round(r.node.store.ready()[0]),len(r.node.repaired),len(r.node.restored),len(records[r.mesh.role]['frames'])) for r in rooms],actions,flush=True)
                        next_log=t+15
                    if t>(150 if exhaust else (330 if prefill else 385)) and ref is None:ref=pool.submit(reference,url,first,seconds)
                    if all(len(r['frames'])>=seconds*10 for r in records.values()):break
                    if t>800:raise TimeoutError('Both players did not finish')
                    time.sleep(.2)
                segments,pcm=ref.result()
                # The reference includes two extra segments for AAC decoder lookahead.
                # The real-time pipe applies backpressure. Wait until the players
                # actually receive BOTH extras before comparing all the bytes.
                wait(lambda:all(len(rec['sent'])>=len(segments) for rec in records.values()),30)
            report={'blackout_seconds':325 if exhaust else 85,'prefilled':prefill,'video':a.config['video'],'muted':True,'simulated_networks':True,'seconds':seconds,'requests':actions,'receivers':{}}
            for room in rooms:
                role=room.mesh.role
                rec=records[role]
                frames=rec['frames'][:seconds*10]
                out=rec['out']
                trial=dict(blocks=len(frames), mismatches=sum(n!=4410 or h!=want for (n,h,t),want in zip(frames,pcm)),
                           reference_segments=len(segments), offered_segments=len(rec['sent']),
                           mismatch_indexes=[j for j,(got,want) in enumerate(zip(rec['sent'],segments)) if got!=want],
                           segments_match=rec['sent'][:len(segments)]==segments, blocked=rec['blocked'],
                           peer_repairs=len(room.node.repaired),dvr_repairs=len(room.node.restored),
                           muted=out.muted,underruns=out.underruns,video_frames=out.video_frames,
                           max_interval=round(max(b[2]-a[2] for a,b in zip(frames,frames[1:])),4),
                           timing_flags=sum(b[2]-a[2]>.5 for a,b in zip(frames,frames[1:])))
                report['receivers'][role]=trial
            print(json.dumps(report),flush=True)
            dest.write_text(json.dumps(report,indent=2))
            for row in report['receivers'].values():
                assert row['blocks']==len(pcm) and not row['mismatches'] and row['segments_match'] and row['muted']
                assert row['blocked'] and row['video_frames']
                if exhaust:
                    assert row['underruns'] and row['dvr_repairs']
                else:
                    assert not row['underruns']
            if exhaust:
                assert all(any(r==role and 10<t<335 for r,t in actions) for role in 'AB')
            else:
                assert any(r=='A' and 45<t<87 for r,t in actions) and any(r=='B' and 95<t<137 for r,t in actions)
            assert sum(v['dvr_repairs'] for v in report['receivers'].values())>0
        finally:
            for room in rooms:room.close()
            wait(lambda:all(r.job is None for r in rooms),30)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('url')
    cli.add_argument('report',type=Path)
    cli.add_argument('--prefill',action='store_true',help='Seed five minutes from live DVR and cut after playback starts')
    cli.add_argument('--exhaust',action='store_true',help='Cut all simulated inputs for 325 seconds against five minutes of reserve')
    args=cli.parse_args()
    run(args.url,args.report,args.prefill,args.exhaust)
