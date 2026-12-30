"""Opt-in muted live timing drill. Inject startup skew only in the harness."""
import concurrent.futures as cf
import hashlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from pair_rehearsal import NativeOutput, Source, comparison, prime, receiver, reference, wait
from video_link import VideoLink


def run(url, dest, skew=1.2):
    rooms=[]
    logs={}
    ready=threading.Barrier(2,timeout=75)

    class Feed(Source):
        def read(self):
            listing=super().read()
            if not hasattr(self,'first'):
                self.first=rooms[0].config['first'] if rooms[0].config else listing.parts[-1].number-59
                listing=prime(self,listing,self.first)
            return listing

    class Output(NativeOutput):
        def __init__(self,node,*args,**kwargs):
            self.role='AB'[len(logs)]
            self.log=logs[self.role]=dict(pcm=[],sent=[],out=self)
            super().__init__(node,*args,observe=lambda *p:self.log['pcm'].append(p),**kwargs)
            assert self.muted and self.monitor_key

        def start(self):
            ready.wait()
            if self.role==('B' if skew>0 else 'A'):
                time.sleep(abs(skew))
            super().start()

        def write(self,data):
            self.log['sent'].append(hashlib.sha256(data).hexdigest())
            super().write(data)

    with tempfile.TemporaryDirectory() as home, patch.object(receiver,'Source',Feed), patch.object(receiver,'NativeOutput',Output):
        sockets=[socket.socket() for _ in 'AB']
        for sock in sockets:sock.bind(('127.0.0.1',0))
        targets=[sock.getsockname() for sock in sockets]
        for sock in sockets:sock.close()
        try:
            for role,(ip,port) in zip('AB',targets):
                room=receiver.Room(Path(home)/role,ip,8,port=port,targets=targets)
                rooms.append(room)
                room.monitor=VideoLink()
            a,b=rooms
            a.mesh.hosting=True
            wait(lambda:a.mesh.proposed() and b.mesh.proposed())
            assert comparison(a.mesh.proposed())==comparison(b.mesh.proposed())
            for room in rooms:room.mesh.pair(room.mesh.proposed())
            a.start(url,5,silent=True)
            wait(lambda:len(logs)==2 and all(r['pcm'] for r in logs.values()),110)
            assert a.config==b.config and a.node.source.first==b.node.source.first
            def lag(i):
                return round((logs['B']['pcm'][i][2]-logs['A']['pcm'][i][2])*1000,1)
            print('Initial B delay (ms)',lag(0),flush=True)
            with cf.ThreadPoolExecutor(1) as pool:
                ref=pool.submit(reference,url,a.config['first'],60)
                samples=[]
                for sec in range(5,46,5):
                    wait(lambda:all(len(r['pcm'])>=sec*10 for r in logs.values()),15)
                    samples.append([sec,lag(sec*10-1),b.offset])
                    print('Seconds, B delay (ms), app B minus A (s)',samples[-1],flush=True)
                assert b.offset is not None
                a.mesh.close()
                a.closed.set()
                a.job.set()
                wait(lambda: not b.peers and a.job is None,15)
                wait(lambda:len(logs['B']['pcm'])>=600 and len(logs['B']['sent'])>=14,25)
                assert b.job and b.offset is None
                segments,pcm=ref.result()
            report=dict(one_mac=True,buffer_prefill_s=300,injected_delay_s=skew,initial_ms=lag(0),
                        final_ms=lag(449),last_10s_peak_ms=max(abs(lag(i)) for i in range(350,450)),
                        backup_continued=True,samples=samples)
            for name,n in [('A',450),('B',600)]:
                log=logs[name]
                frames=log['pcm'][:n]
                report[name]=dict(blocks=len(frames),muted=log['out'].muted,
                    mismatches=sum(size!=4410 or h!=v for (size,h,_),v in zip(frames,pcm)),
                    segment_match=log['sent'][:n//50]==segments[:n//50],underruns=log['out'].underruns)
            dest.write_text(json.dumps(report,indent=2))
            print(report,flush=True)
            assert abs(report['initial_ms'])>=900 and report['last_10s_peak_ms']<100
            for name in 'AB':
                r=report[name]
                assert r['segment_match'] and r['muted'] and not r['mismatches'] and not r['underruns']
        finally:
            for r in rooms:r.close()
            wait(lambda:all(r.job is None for r in rooms),30)


if __name__=='__main__':
    run(sys.argv[1],Path(sys.argv[2]),float(sys.argv[3]))
