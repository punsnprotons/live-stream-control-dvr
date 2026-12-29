"""Negative controls for the one-second PCM checks and ordered video checks."""
import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from long_report import audit


class Report(unittest.TestCase):
    def setUp(self):
        pcm=list(range(2160))
        parts={str(i):str(i) for i in range(432)}
        self.ref=dict(first=0,failed=None,segments=parts,pcm=pcm)
        self.data=dict(first=0,boundary=360,failed=None,minutes=5,restored_at=300,
                       available_at_return=1500,first_recovered=306,available_at_first_fix=1494,
                       all_contiguous=319,first_request=[300,300,300],blocked=[150]*3,events=[],
                       observations=[dict(ready=[1500]*3,held=False)],screen=False,pcm_delays=[],
                       pcm=pcm.copy(),sent=[[i,str(i),i*5,i*5+5,i*5,i*5+5,i*5] for i in range(432)],
                       recovered=[list(range(360,416))]*3,peer_hashes=[parts.copy() for _ in range(3)])

    def test_clean(self):
        a=audit(self.data,self.ref)
        self.assertEqual((a['verified_s'],a['pcm_mismatch_seconds'],a['ts_mismatches']),(2160,[],[]))

    def test_repeat_and_skip(self):
        self.data['pcm'][1801]=self.data['pcm'][1800]
        self.data['pcm'][1905]=self.data['pcm'][1906]
        self.assertEqual(audit(self.data,self.ref)['pcm_mismatch_seconds'],[1801,1905])

    def test_short_or_early(self):
        self.data['first_request'][0]=299.9
        with self.assertRaises(ValueError):audit(self.data,self.ref)
        self.data['first_request'][0]=300
        self.data['pcm'].pop()
        with self.assertRaises(ValueError):audit(self.data,self.ref)

    def test_bad_peer_and_output(self):
        self.data['peer_hashes'][2]['365']='other'
        self.data['sent'][385][1]='other'
        a=audit(self.data,self.ref)
        self.assertEqual(a['unmatched_peer_segments'],[365])
        self.assertEqual(a['ts_mismatches'],[385])
        self.data['sent'][386][0]=385
        with self.assertRaises(ValueError):audit(self.data,self.ref)
