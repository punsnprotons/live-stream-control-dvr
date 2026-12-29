"""Opt-in two-player live rehearsal. Delay B, lose one input, then remove A."""
import json
import concurrent.futures as cf
import hashlib
from pathlib import Path
import socket
import sys
import tempfile
import time
from unittest.mock import patch
from pair_rehearsal import (receiver, NativeOutput, Source, comparison, prime,
                            reference, wait)


def run(url,dest):
    results=[]
    tick=time.monotonic
    class Feed(Source):
        def __init__(self,*args):
            super().__init__(*args)
            self.audit=dict(pcm=[],offered=[],drops=0)
            results.append(self.audit)
            self.backup=len(results)==2
            self.fresh=True

        def read(self):
            if self.backup and self.audit['pcm']:
                t=tick()-self.audit['pcm'][0][2]
                if 10<t<31 or 58<t<121:
                    self.audit['drops']+=1
                    raise OSError('Simulated backup internet loss')
            data=super().read()
            if self.fresh:
                self.fresh=False
                self.audit['first']=data.parts[-1].number-59
                data=prime(self,data,self.audit['first'])
            return data

    class Output(NativeOutput):
        def __init__(self,node,*args,**kw):
            log=node.source.audit
            super().__init__(node,*args,observe=lambda n,h,t:log['pcm'].append((n,h,t)),**kw)
            assert self.muted
            log['output']=self

        def write(self,body):
            self.node.source.audit['offered'].append(hashlib.sha256(body).hexdigest())
            super().write(body)

    with tempfile.TemporaryDirectory() as home, patch.object(receiver,'Source',Feed), patch.object(receiver,'NativeOutput',Output):
        socks=[socket.socket() for _ in 'AB']
        for s in socks:s.bind(('127.0.0.1',0))
        targets=[s.getsockname() for s in socks]
        for s in socks:s.close()
        a,b=[receiver.Room(Path(home)/role,ip,8,port=port,targets=targets)
             for role,(ip,port) in zip('AB',targets)]
        try:
            a.mesh.hosting=True
            wait(lambda:a.mesh.proposed() and b.mesh.proposed())
            assert comparison(a.mesh.proposed())==comparison(b.mesh.proposed())
            for r in [a,b]:r.mesh.pair(r.mesh.proposed())
            with patch.object(b,'status_of',return_value=None):
                a.start(url,5,silent=True)
                wait(lambda:results and results[0]['pcm'],75)
                assert b.job is None
                time.sleep(10)
            wait(lambda:len(results)==2 and results[1]['pcm'],90)
            assert b.late and a.config==b.config
            start=results[1]['pcm'][0][2]
            wait(lambda:b.node.aligned)
            print('Late join and overlap verified',flush=True)
            with cf.ThreadPoolExecutor(1) as pool:
                refs=[pool.submit(reference,url,r['first'],n) for r,n in zip(results,[45,155])]
                wait(lambda:tick()-start>45,55)
                assert b.node.repaired
                # Drop the host without sending the normal end-of-session command.
                a.mesh.close()
                a.closed.set()
                a.job.set()
                wait(lambda:a.job is None and not b.peers,20)
                print('Host gone. Backup still playing.',flush=True)
                wait(lambda:len(results[1]['pcm'])>=1550 and len(results[1]['offered'])>=33,160)
                assert b.job and b.node.restored
                report={'simulated_host_loss':True,'one_mac':True,'muted':True,
                        'later_start_segments':results[1]['first']-results[0]['first'],
                        'backup_peer_repairs':len(b.node.repaired),'backup_dvr_repairs':len(b.node.restored)}
                for name,rec,future in zip('AB',results,refs):
                    digests,pcm=future.result()
                    frames=rec['pcm'][:len(pcm)]
                    assert len(frames)==len(pcm)
                    report[name]=dict(blocks=len(pcm),mismatches=sum(n!=4410 or h!=want for (n,h,_),want in zip(frames,pcm)),
                                      segments=len(digests),segments_match=rec['offered'][:len(digests)]==digests,
                                      underruns=rec['output'].underruns,muted=rec['output'].muted)
                print(report,flush=True)
                dest.write_text(json.dumps(report,indent=2))
                for row in (report['A'],report['B']):
                    assert row['segments_match'] and row['muted'] and not row['mismatches'] and not row['underruns']
        finally:
            a.close()
            b.close()
            wait(lambda:a.job is None and b.job is None,30)


if __name__=='__main__':
    run(sys.argv[1],Path(sys.argv[2]))
