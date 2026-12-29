"""Three independent inputs, all active. Keep both links in use even when one peer fails."""
import concurrent.futures as cf
import threading
from link_pair import Pair, Peer


class Partners:
    def __init__(self,peers):
        self.peers=peers
        self.routes={}
        self.pool=cf.ThreadPoolExecutor(max_workers=max(1,len(peers)))

    def index(self):
        jobs={k:self.pool.submit(peer.index) for k,peer in self.peers.items()}
        results={}
        for k,job in jobs.items():
            try:results[k]=job.result()
            except Exception:continue
        return results

    def fetch(self,part):
        for name in self.routes.get(part.number,()):
            try:return self.peers[name].fetch(part)
            except Exception:continue
        raise OSError('No intact peer copy')

    def close(self):
        self.pool.shutdown(wait=False,cancel_futures=True)


class Trio(Pair):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.session_first=self.store.first
        self.matched=set()
        self.online=set()

    def inventory(self):
        data=super().inventory()
        # Session identity is shared. A late receiver can have a newer
        # local cursor. Only its own verified sequence numbers are offered.
        data['first']=self.session_first
        return data

    def sync(self,group):
        self.online=set(group)
        routes={}
        combined={}
        valid=False
        for name,record in group.items():
            if record['tag']!=self.tag or record['first']!=self.session_first:
                self.conflict='Different peer identity on '+name
                return
            overlap=0
            for i,duration,digest in record['items']:
                if i in self.native:
                    if self.hashes[i]!=digest or abs(self.store.plan[i].seconds-duration)>.001:
                        self.conflict='Mismatched direct content on '+name
                        return
                    overlap+=1
            if overlap>=2:self.matched.add(name)
            if name not in self.matched:continue
            valid=True
            for i,duration,digest in record['items']:
                item=(i,duration,digest)
                if i in combined and combined[i]!=item:
                    self.conflict='Peer disagreement on '+str(i)
                    return
                combined[i]=item
                routes.setdefault(i,[]).append(name)
        self.peer.routes=routes
        self.connected=self.aligned=valid
        if valid:
            super().sync(dict(tag=self.tag,first=self.store.first,items=list(combined.values())))
        else:
            self.remote={}

    def status(self):
        state=super().status()
        n=len(self.online & self.matched)
        state['matched_peers']=sorted(self.online & self.matched)
        if not self.independent and n==1 and len(getattr(self.peer,'peers',('B','C')))==2 and not state['issue']:state['issue']='Only one of two peers matched'
        return state

    def run(self,*args,**kwargs):
        try:super().run(*args,**kwargs)
        finally:self.peer.close()
