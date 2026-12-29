from pathlib import Path
import sys,threading,unittest,time,json
from urllib.request import urlopen
from types import SimpleNamespace
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from handoff import Programme
from continuity import serve

class OutputTests(unittest.TestCase):
    def setUp(self):
        self.node=SimpleNamespace(store=SimpleNamespace(started=True,complete=False,sent=60))
        self.cue=threading.Event()
        self.o=Programme(self.node,self.cue,rehearsal=True)
        self.o.proc=Mock()
        self.o.armed=True
        self.o.last_seen=time.monotonic()
        self.state=dict(phase='Hold',next=42,sent=60,local=True,issue='',aligned=True,matched_peers=['B','C'],reserve=1800,
                        dvr=dict(armed=True,gap=42,utc=100,timed=True))
    def test_cue_needs_all_three(self):
        self.state['phase']='Ready for cue'
        self.o.update(dict(self.state,matched_peers=['B']))
        self.assertFalse(self.cue.is_set())
        self.o.update(self.state)
        self.assertTrue(self.cue.is_set())
    def test_advisory_before_boundary(self):
        self.o.update(dict(self.state,phase='Feeding player'))
        self.o.update(dict(self.state,next=41))
        self.assertFalse(self.o.frozen)
        self.o.proc.stdin.close.assert_not_called()
    def test_no_switch_while_disconnected_or_untimed(self):
        for key in ('armed','timed','utc'):
            self.o.update(dict(self.state,dvr=dict(self.state['dvr'],**{key:False})))
        self.assertFalse(self.o.frozen)
    def test_freeze_once(self):
        self.o.update(self.state)
        self.o.update(dict(self.state,dvr=dict(self.state['dvr'],utc=200)))
        self.o.proc.stdin.close.assert_called_once()
        self.assertEqual(self.o.frozen['utc'],100)
    def test_end_is_not_a_gap(self):
        self.node.store.complete=True
        self.o.update(dict(self.state,phase='Sent to player'))
        self.assertTrue(self.o.finished)
        self.assertFalse(self.o.frozen)
    def test_final_flush_reaches_browser(self):
        self.node.programme=self.o
        self.node.last_state={'programme':self.o.snapshot()}
        self.o.finished=self.o.flushed=True
        server=serve(0,self.node)
        try:
            with urlopen('http://127.0.0.1:'+str(server.server_port)+'/status',timeout=2) as res:
                self.assertTrue(json.load(res)['programme']['flushed'])
        finally:server.shutdown();server.server_close()
    def test_stale_viewer_cannot_start(self):
        self.o.last_seen=time.monotonic()-15
        self.o.update(dict(self.state,phase='Ready for cue'))
        self.assertFalse(self.cue.is_set())
