"""Try a fresh, independently resolved playlist. Optional exact mode checks the public YouTube DVR sequence."""
import time
import hashlib
from continuity import Source,fetch
from trio_receiver import Trio


def resolve_history(source, head, witnesses):
    # No guessed sequence URLs. Same video and quality, fresh selection.
    fresh=Source(source.url,source.quality,source.youtube).read()
    if fresh.event or not fresh.parts[0].number <= head <= fresh.parts[-1].number:
        return []
    overlaps=[p for p in fresh.parts if p.number in witnesses]
    if not overlaps:
        raise ValueError('No timeline witness')
    p=overlaps[-1]
    seconds,digest=witnesses[p.number]
    if abs(seconds-p.seconds)>.001 or hashlib.sha256(fetch(p).body).hexdigest()!=digest:
        raise ValueError('Different rendition')
    return fresh.parts


class DvrTrio(Trio):
    video_id=None
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.floor=None
        self.bounds={}
        self.cues=set()
        self.guard_ads=False
        self.reviewed=set()
        self.query=None
        self.probes=0
        self.history=set()
        self.restored=set()
        self.next_lookup=0
        self.gap=None
        self.result='Watching'
        self.gap_utc=None
        self.rewind=False
        self.lookup=resolve_history
        self.exact_dvr=False

    def local(self,listing):
        super().local(listing)
        if self.latest_local!=listing.parts[-1].number:return
        self.floor=listing.parts[0].number
        end=time.time()
        for p in reversed(listing.parts):
            if p.ad_cue:
                with self.lock:self.cues.add(p.number)
            self.bounds.setdefault(p.number+1,(p.utc+p.seconds if p.utc is not None else end,p.utc is not None))
            end-=p.seconds

    def accept(self,p,media,remote):
        super().accept(p,media,remote)
        if not self.conflict and not remote and p.number in self.history:
            self.restored.add(p.number)

    def schedule(self,pool,now):
        s=self.store
        _,head=s.ready()
        if self.query and self.query.done():
            try:
                parts=self.query.result()
            except Exception:
                parts=[]
                self.result='History unavailable or mismatched'
            else:
                self.result='History received' if parts else 'Outside live playlist'
            self.query=None
            self.next_lookup=now+max(10,self.period*10)
            for p in parts:
                i=p.number
                if not head<=i<=s.known or i in s.media:continue
                if i in s.plan and abs(s.plan[i].seconds-p.seconds)>.001:
                    self.conflict='History timing mismatch'
                    return
                if p.ad_cue:
                    with self.lock:self.cues.add(i)
                if i<self.floor or i in s.failed:
                    if p.utc is not None:self.bounds.setdefault(i+1,(p.utc+p.seconds,True))
                    s.plan[i]=self.direct[i]=p
                    self.history.add(i)
                    self.backoff.pop((i,False),None)
        gap=(self.floor is not None and head<self.floor and head<=s.known
             and head not in s.media and head not in self.remote)
        if not gap:
            if self.gap is not None and head>self.gap:self.result='Boundary advanced'
            self.gap=None
            self.rewind=False
            self.gap_utc=None
        else:
            if self.gap is None or head<self.gap:
                self.gap=head
                when,exact=self.bounds.get(head,(None,False))
                # A receiver that missed the opening cannot infer its start from the live edge.
                self.gap_utc=when
                self.exact=exact
                self.next_lookup=0
            self.rewind=self.available and not self.exact_dvr
            needs_copy=head not in self.direct or head in s.failed
            if self.available and self.query is None and now>=self.next_lookup and needs_copy:
                witnesses={n:(s.plan[n].seconds,h) for n,h in self.hashes.items()}
                if witnesses:
                    self.result='Checking advertised history'
                    self.probes+=1
                    if self.exact_dvr and self.exact and not self.guard_ads:
                        from youtube_dvr import repair
                        self.result='Checking DVR against last intact segment'
                        self.query=pool.submit(repair,self.source,head,witnesses,self.gap_utc)
                    else:
                        self.query=pool.submit(self.lookup,self.source,head,witnesses)
        super().schedule(pool,now)

    def inventory(self):
        listing=super().inventory()
        with self.lock:listing['ad_cues']=[i for i in self.cues if i in self.store.media]
        return listing

    def sync(self,group):
        super().sync(group)
        if self.conflict:return
        with self.lock:
            for name in self.matched & group.keys():
                self.cues.update(i for i in group[name].get('ad_cues',[]) if i>=self.store.cursor)

    def pending_ad(self):
        return min((i for i in self.cues-self.reviewed if i>=self.store.cursor),default=None)

    def confirm_ad(self,number):
        with self.lock:
            if not self.guard_ads or number!=self.pending_ad() or number not in self.store.media:return False
            self.reviewed.add(number)
            return True

    def release(self):
        if hasattr(self,'programme') and self.programme.frozen:return None
        if self.guard_ads and self.store.cursor==self.pending_ad():return None
        return super().release()

    def status(self):
        status=super().status()
        pending=self.pending_ad()
        if self.guard_ads and pending==self.store.cursor:
            status['issue']='Ad cue '+str(pending)+' blocked for review. No automatic skip.'
            status['phase']='Ad review'
        status['dvr']=dict(exact_mode=self.exact_dvr,guard=self.guard_ads,pending=pending,gap=self.gap,utc=self.gap_utc,armed=self.rewind,
                           timed=getattr(self,'exact',False),lookups=self.probes,
                           retrieved=len(self.restored),cues=len(self.cues),message=self.result)
        return status
