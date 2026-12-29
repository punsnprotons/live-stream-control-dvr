import hashlib,json,sys,unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from continuity import Playlist,Part,Source
from youtube_dvr import earlier,repair,check_dvr
from test_continuity import media

def live(i):
    return Part(i,5,f'https://r.test.googlevideo.com/video/sq/{i}/dur/5',utc=1000+5*i)

class Exact(unittest.TestCase):
    def setUp(self):
        self.listing=Playlist([live(i) for i in range(750,756)],False,'')
        self.source=Source('https://youtu.be/abcdefghijk','1080p',True)

    def test_full_window(self):
        self.assertEqual(earlier(self.listing,396),[live(i) for i in range(396,750)])
        with self.assertRaises(ValueError):earlier(self.listing,1)

    def test_bad_clock_identity_and_address(self):
        for update in (dict(seconds=6),dict(utc=None),dict(utc=4756),dict(url='http://example.com/'),
                       dict(number=752),dict(digest='bad')):
            items=self.listing.parts.copy()
            items[1]=replace(items[1],**update)
            with self.assertRaises(ValueError):earlier(Playlist(items,False,''),745)
        with self.assertRaises(ValueError):earlier(replace(self.listing,complete=True),745)

    def test_disabled_or_different_broadcast(self):
        details=dict(videoId='abcdefghijk',isLive=True,isLiveDvrEnabled=True)
        for change in (dict(isLive=False),dict(isLiveDvrEnabled=False),dict(videoId='xxxxxxxxxxx'),{}):
            doc=dict(videoDetails=dict(details,**change),playabilityStatus=dict(status='OK'))
            with patch('continuity.get',return_value=(('ytInitialPlayerResponse = '+json.dumps(doc)).encode(),'')):
                if change:
                    with self.assertRaises(ValueError):check_dvr(self.source)
                else:check_dvr(self.source)

    def test_verified_join_only(self):
        digest=hashlib.sha256(media(739).body).hexdigest()
        with patch('youtube_dvr.check_dvr'),patch('youtube_dvr.Source.read',return_value=self.listing),patch('youtube_dvr.fetch',return_value=media(739)):
            self.assertEqual(repair(self.source,740,{739:(5,digest)},4700),[live(i) for i in range(740,750)])
            for w,t in [({},4700),({739:(5,digest)},4701),({739:(5,'other')},4700)]:
                with self.assertRaises(ValueError):repair(self.source,740,w,t)
