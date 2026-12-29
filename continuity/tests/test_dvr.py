import hashlib,sys,unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dvr_receiver import DvrTrio,resolve_history
from continuity import Source,parse
from test_continuity import part,media,list_of

class History(unittest.TestCase):
    def test_programme_clock(self):
        p=parse('#EXTM3U\n#EXT-X-PROGRAM-DATE-TIME:2026-12-28T09:16:00.290Z\n#EXTINF:5,\na.ts\n#EXT-X-CUE-OUT:15\n#EXTINF:5,\nb.ts','https://example.org/')
        self.assertEqual(p.parts[1].utc-p.parts[0].utc,5)
        self.assertTrue(p.parts[1].ad_cue)
        self.assertFalse(p.parts[0].ad_cue)
    def test_expired(self):
        with patch('dvr_receiver.Source.read',return_value=list_of(6,10)):
            self.assertEqual(resolve_history(Source('x'),5,{}),[])
    def test_mismatch(self):
        with patch('dvr_receiver.Source.read',return_value=list_of(0,10)),patch('dvr_receiver.fetch',return_value=media(8)):
            with self.assertRaises(ValueError):resolve_history(Source('x'),5,{8:(6,'bad')})
            with self.assertRaises(ValueError):resolve_history(Source('x'),5,{})
            self.assertEqual(len(resolve_history(Source('x'),5,{8:(6,hashlib.sha256(b'8').hexdigest())})),10)
    def test_guard(self):
        a=DvrTrio(None,0,'test',SimpleNamespace(routes={}))
        a.guard_ads=True
        a.store.target=12
        a.local(list_of(0,5))
        a.cues.update([1,2])
        for i in range(5):a.accept(part(i),media(i),False)
        self.assertEqual(a.release(),b'0')
        a.store.commit()
        self.assertIsNone(a.release())
        self.assertFalse(a.confirm_ad(2))
        self.assertTrue(a.confirm_ad(1))
        self.assertEqual(a.release(),b'1')
        a.store.commit()
        self.assertIsNone(a.release())
        self.assertEqual(a.store.cursor,2)
        self.assertTrue(a.confirm_ad(2))
        self.assertEqual(a.release(),b'2')
