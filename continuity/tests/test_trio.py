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
