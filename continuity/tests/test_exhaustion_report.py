"""Negative controls for evidence from the three muted outage trials."""
import unittest
from exhaustion_report import verify


class Evidence(unittest.TestCase):
    def setUp(self):
        # 5 min reserve, 6 min offline, 15 s before first verified new audio.
        stamps = list(range(7200))
        hashes = {str(n):str(n) for n in range(144)}
        self.ref = dict(first=0, failed=None, segments=hashes, pcm=stamps[:720],
                        live=[[i,10+(i-60)*5] for i in range(60,144)], checksums=stamps)
        self.data = dict(minutes=6, target=300, first=0, boundary=60, screen=False, failed=None,
                         first_request=[360]*3, blocked=[120]*3, restored_at=360, reference_start=10,
                         available_at_return=0, available_at_first_fix=0, first_recovered=364,
                         all_contiguous=398, mute_log=[[0,True]], underruns=1, video_frames=21600,
                         recovered=[list(range(60,130))]*3, peer_hashes=[hashes.copy() for _ in range(3)],
                         sent=[[i,str(i),5*i,5*i+5,5*i,5*i+5,5*i+75*(i>=60)] for i in range(144)],
                         events=[dict(event='monitor closed',t=12,before=dict(muted=True,seconds=11))],
                         observations=[dict(ready=[0],held=True,offline=True,pos=300,
                                            native_status=dict(paused=True,remaining=0)),
                                       dict(ready=[60],held=False,offline=False,pos=350,
                                            native_status=dict(paused=False,remaining=60))],
                         pcm=stamps[:720],pcm_delays=[],native=[[4410,i,i/10+75*(i>=3000)] for i in stamps])

    def test_forced_pause_only(self):
        result=verify(self.data,self.ref,5,6)
        self.assertTrue(result['timing_pass'])
        self.assertEqual(result['pause_s'],75)

    def test_wrong_pause_flag_reported_even_if_audio_matches(self):
        self.data['observations'][0]['native_status'].update(paused=False,remaining=.2)
        result=verify(self.data,self.ref,5,6)
        self.assertFalse(result['countdown_pass'])
        self.assertEqual(result['mismatched_blocks'],0)

    def test_extra_stall_flagged_separately(self):
        for frame in self.data['native'][4567:]:
            frame[2]+=1
        result=verify(self.data,self.ref,5,6)
        self.assertFalse(result['timing_pass'])
        self.assertEqual(result['additional_timing_flags'],[4566])

    def test_dropped_or_duplicated_audio_after_resume(self):
        for value in (2999,3001):
            self.data['native'][3000][1]=value
            with self.assertRaisesRegex(ValueError,'Pre-mute'):
                verify(self.data,self.ref,5,6)

    def test_early_reconnect_unmute_and_incomplete_evidence(self):
        for change in (dict(first_request=[359,360,360]),dict(mute_log=[[0,True],[101,False]]),
                       dict(underruns=0,observations=self.data['observations'][1:]),
                       dict(native=self.data['native'][:-1]),dict(blocked=[200,0,200])):
            with self.assertRaises(ValueError):
                verify(dict(self.data,**change),self.ref,5,6)
