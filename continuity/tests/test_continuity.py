import unittest, sys, random
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import Reserve,Part,Media,Playlist,Receiver,parse,inspect

def part(i):
    return Part(i,6,str(i))
def media(i):
    return Media(str(i).encode(),6*i,6*i+6,6*i,6*i+6,(1920,1080))
def list_of(first,n,done=False):
    return Playlist([part(i) for i in range(first,n)],done,'')
def fill(s,ids):
    for i in ids:s.put(part(i),media(i))
def drain(s):
    numbers=[]
    while not s.complete:
        body=s.release()
        if body is None:break
        numbers.append(int(body))
        s.commit()
    return numbers

def outage(seconds,history=900,rate=2):
    # Simulated clock. One segment per 6 s. Recover at the specified multiple of live.
    s=Reserve(0)
    s.update(list_of(0,300))
    fill(s,range(300))
    written=[]
    deficit=0
    for tick in range(1800):
        if tick*6>=seconds:
            top=min(900,300+tick)
            lo=max(0,top-history)
            if top>s.known+1:s.update(list_of(lo,top,top==900))
            for i in range(max(s.cursor,lo),top):
                if i not in s.media:
                    fill(s,range(i,min(top,i+rate)))
                    break
        data=s.release()
        if data is None:
            deficit+=6
        else:
            written.append(int(data));s.commit()
            if s.complete:break
    assert written==list(range(len(written)))
    return len(written),deficit

class Tests(unittest.TestCase):
    def test_gate(self):
        s=Reserve(0);s.update(list_of(0,900))
        fill(s,range(299));self.assertIsNone(s.release())
        fill(s,[299]);self.assertEqual(s.release(),b'0')
    def test_gap_first_word(self):
        s=Reserve(0);s.update(list_of(1,900))
        fill(s,range(1,900));self.assertIsNone(s.release())
    def test_out_of_order_duplicate(self):
        s=Reserve(0);s.update(list_of(0,900,True))
        ids=list(range(900))*2;random.Random(17).shuffle(ids);fill(s,ids)
        self.assertEqual(drain(s),list(range(900)))
        self.assertEqual(s.total,0)
    def test_missing_middle(self):
        s=Reserve(0);s.update(list_of(0,900,True))
        fill(s,range(450));fill(s,range(451,900))
        self.assertEqual(drain(s),list(range(450)))
        self.assertTrue(s.held)
        fill(s,[450]);self.assertEqual(drain(s),list(range(450,900)))
    def test_missing_final_word(self):
        s=Reserve(0);s.update(list_of(0,900,True));fill(s,range(899))
        self.assertEqual(len(drain(s)),899);self.assertFalse(s.complete)
        fill(s,[899]);self.assertEqual(drain(s),[899]);self.assertTrue(s.complete)
    def test_cannot_start_early_at_eof(self):
        s=Reserve(0);s.update(list_of(0,20,True));fill(s,range(20))
        self.assertIsNone(s.release())
    def test_audio_timestamp_jump(self):
        s=Reserve(0);s.update(list_of(0,301));fill(s,range(300))
        s.put(part(300),Media(b'300',1800.1,1806,1800,1806,(1920,1080)))
        self.assertEqual(len(drain(s)),300);self.assertIn('timestamp',s.status()['issue'])
    def test_memory(self):
        s=Reserve(0,budget=1);fill(s,[0])
        with self.assertRaises(MemoryError):fill(s,[1])
    def test_playlist_reset(self):
        s=Reserve(0);s.update(list_of(0,5))
        with self.assertRaises(ValueError):s.update(list_of(0,2))
    def test_unsupported_boundary(self):
        for tag in ['#EXT-X-DISCONTINUITY','#EXT-X-GAP','#EXT-X-MAP:URI="bad"','#EXT-X-KEY:METHOD=AES-128']:
            with self.assertRaises(ValueError):parse('#EXTM3U\n'+tag+'\n#EXTINF:6,\n0.ts','')
    def test_corruption(self):
        for body in [b'',b'wrong',b'G'*188]:
            with self.assertRaises(ValueError):inspect(Part(0,6,'','0'*64),body)
    def test_mirror_identity(self):
        r=Receiver(Reserve(0,event='abc'),None)
        with self.assertRaises(ValueError):r.ingest(None,Playlist([part(0)],True,'different'))
    def test_mirror_conflict(self):
        r=Receiver(Reserve(0,event='abc'),None)
        with self.assertRaises(ValueError):
            r.ingest(Playlist([Part(0,6,'','0'*64)],True,'abc'),Playlist([Part(0,6,'','1'*64)],True,'abc'))
    def test_short_and_long_outages(self):
        for seconds in [6,42,102,300,1200,1794,1800,1812,2100,3600]:
            count,hold=outage(seconds)
            self.assertEqual(count,900)
            self.assertEqual(hold,max(0,seconds-1800))
    def test_expired_window(self):
        self.assertEqual(outage(1200,5)[0],300)
    def test_fuzz(self):
        for seed in range(100):
            s=Reserve(0,target=12)
            s.update(list_of(0,90,True));rng=random.Random(seed)
            shuffled=list(range(90))*2;rng.shuffle(shuffled);written=[]
            for i in shuffled:
                fill(s,[i]);written.extend(drain(s))
            self.assertEqual(written,list(range(90)))
if __name__=='__main__':unittest.main()
