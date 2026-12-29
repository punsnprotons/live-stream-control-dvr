import sys,unittest
from pathlib import Path
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from link_pair import Pair,Peer,exchange,identity
from test_continuity import part,media,list_of,drain

def sample(start,stop,tag='sample'):
    n=Pair(None,0,tag,None)
    n.local(list_of(start,stop))
    for i in range(start,stop):n.accept(part(i),media(i),False)
    return n

class PairTests(unittest.TestCase):
    def test_url(self):
        self.assertEqual(identity('https://youtu.be/12345678901','1080p'),
                         identity('https://youtube.com/watch?v=12345678901&t=3','1080p'))
        with self.assertRaises(ValueError):identity('https://example.com/watch?v=12345678901','1080p')
    def test_wrong_event(self):
        a=sample(0,3)
        a.sync(sample(0,3,'other').inventory())
        self.assertTrue(a.conflict)
        self.assertFalse(a.aligned)
    def test_wrong_opening(self):
        a=sample(0,3)
        a.sync(dict(a.inventory(),first=1))
        self.assertTrue(a.conflict)
    def test_unmatched(self):
        a=sample(0,5)
        a.sync(sample(4,9).inventory())
        self.assertFalse(a.aligned)
        self.assertFalse(a.remote)
    def test_different_bytes(self):
        a,b=sample(0,5),sample(0,5)
        b.hashes[4]='b'*64
        a.sync(b.inventory())
        self.assertTrue(a.conflict)
    def test_uncorroborated_copy_is_not_relayed(self):
        a,b=sample(0,5),sample(0,6)
        a.sync(b.inventory())
        a.accept(a.remote[5],media(5),True)
        self.assertEqual(a.store.ready()[0],36)
        self.assertNotIn(5,{i for i,_,_ in a.inventory()['items']})
    def test_common_outage(self):
        a,b=sample(0,310),sample(0,310)
        for n in a,b:
            n.local(list_of(315,322))
            for i in range(315,322):n.accept(part(i),media(i),False)
        a.sync(b.inventory())
        self.assertEqual(drain(a.store),list(range(310)))
        self.assertTrue(a.store.held)
        self.assertEqual(a.store.cursor,310)
        self.assertEqual(a.store.ready()[0],0)
        self.assertIn('310',a.status()['issue'])
    def test_stale_origin(self):
        a=sample(0,6)
        a.local(list_of(0,4,True))
        self.assertIsNone(a.store.end)
    def test_wait_for_end(self):
        a=sample(0,300)
        a.wait_for_end=True
        self.assertFalse(a.end_gate())
        self.assertEqual(a.status()['phase'],'Waiting for full feed')
        a.local(list_of(297,302,True))
        a.accept(part(301),media(301),False)
        self.assertFalse(a.end_gate())
        a.accept(part(300),media(300),False)
        self.assertTrue(a.end_gate())
        self.assertEqual(a.status()['phase'],'Ready for cue')
        a.local(list_of(298,303))
        self.assertTrue(a.conflict)
    def test_secret(self):
        a=sample(0,4)
        server=exchange(0,'a'*32,a)
        try:
            with self.assertRaises(HTTPError) as cm:Peer(server.server_port,'z'*32).index()
            self.assertEqual(cm.exception.code,403)
            self.assertEqual(Peer(server.server_port,'a'*32).index()['first'],0)
        finally:server.shutdown();server.server_close()
