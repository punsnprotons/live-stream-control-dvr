import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_pair import sample
from test_continuity import part,media,list_of
from trio_receiver import Trio,Partners
from types import SimpleNamespace
from unittest.mock import Mock

class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.a=Trio(None,0,'sample',SimpleNamespace(routes={}))
        self.a.local(list_of(0,4))
        for i in range(4):self.a.accept(part(i),media(i),False)
        self.b=sample(0,6)
        self.c=sample(0,8)

    def test_wifi_only(self):
        self.a.sync({'C':self.c.inventory()})
        self.assertIn(7,self.a.remote)
        self.assertEqual(self.a.peer.routes[7],['C'])
        self.assertIn('one of two',self.a.status()['issue'])

    def test_each_peer_needs_overlap(self):
        c=sample(3,10)
        self.a.sync({'B':self.b.inventory(),'C':c.inventory()})
        self.assertNotIn(8,self.a.remote)
        self.assertEqual(self.a.matched,{'B'})

    def test_bad_copy(self):
        self.c.hashes[5]='0'*64
        self.a.sync({'B':self.b.inventory(),'C':self.c.inventory()})
        self.assertTrue(self.a.conflict)

    def test_lan_loss_and_restore(self):
        self.a.sync({'B':self.b.inventory(),'C':self.c.inventory()})
        self.a.sync({})
        self.assertFalse(self.a.connected)
        self.assertEqual(self.a.peer.routes,{})
        self.a.sync({'C':self.c.inventory()})
        self.assertEqual(self.a.peer.routes[5],['C'])
        self.assertFalse(self.a.conflict)

    def test_retry_alternative(self):
        b,c=Mock(),Mock()
        b.fetch.side_effect=OSError()
        c.fetch.return_value=media(5)
        partners=Partners({'B':b,'C':c})
        try:
            partners.routes={5:['B','C']}
            self.assertEqual(partners.fetch(part(5)),media(5))
            c.fetch.assert_called_once()
        finally:partners.close()

    def test_late_joiner_shares_only_after_matching_on_current_media(self):
        late=Trio(None,2,'sample',SimpleNamespace(routes={}))
        late.session_first=0
        late.independent=True
        late.local(list_of(2,5))
        late.accept(part(2),media(2),False)
        self.a.sync({'B':late.inventory()})
        self.assertFalse(self.a.connected)
        late.accept(part(3),media(3),False)
        late.accept(part(4),media(4),False)
        self.a.sync({'B':late.inventory()})
        self.assertEqual(self.a.peer.routes[4],['B'])
        late.sync({'A':self.a.inventory()})
        self.assertTrue(late.aligned)
        self.assertEqual(late.store.cursor,2)
        late.session_first=1
        self.a.sync({'B':late.inventory()})
        self.assertTrue(self.a.conflict)
