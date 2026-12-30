from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from receiver import Room,timing,PTS_PERIOD
from native_player import DeviceClock,paced_audio
from native_output import NativeOutput
from video_link import VideoLink


class TimingTests(unittest.TestCase):
    def test_clock_maps_both_rate_directions(self):
        clock=DeviceClock()
        for n in (400,360,440):
            clock.push(400,n)
        self.assertEqual([clock.position(q) for q in (1200,800,620,440,220,0)],
                         [0,400,600,800,1000,1200])
        self.assertFalse(clock.ranges)

    def test_only_silence_can_change_length(self):
        packet=b'abcd'*4410
        for trim in (-80,0,80):
            self.assertEqual(paced_audio(packet,False,trim),packet)
            self.assertFalse(any(paced_audio(packet,True,trim)))
        self.assertLess(len(paced_audio(packet,True,80)),len(packet))
        self.assertGreater(len(paced_audio(packet,True,-80)),len(packet))

    def test_lost_heartbeat(self):
        view=VideoLink()
        child=VideoLink(view.key)
        for trim in (-80,80,0,21):
            view.set_pace(trim)
            self.assertEqual(child.pace(100),trim)
        self.assertEqual(child.pace(102),0)

    def test_compare_across_timestamp_wrap_and_delay(self):
        delta,trim=timing((PTS_PERIOD+.02,0),PTS_PERIOD-.02,.08)
        self.assertAlmostEqual(delta,0)
        self.assertEqual(trim,0)
        self.assertEqual(timing((12,0),13,.01)[1],80)
        self.assertEqual(timing((13,0),12,.01)[1],-80)
        self.assertEqual(timing((12,.1),12.1,0)[1],0)
        self.assertEqual(timing((12,0),25,0)[1],0)
        for remote,rtt in [(None,0),(1,.13),(float('nan'),0),(-1,0)]:
            self.assertEqual(timing((12,0),remote,rtt),(None,0))

    def test_stale_or_paused_playhead(self):
        o=NativeOutput(None,None)
        o.first_pts=90
        o.position=(100,10,.05)
        self.assertEqual(o.playhead(100),(100,.05))
        self.assertIsNone(o.playhead(101))
        o.starved=True
        self.assertIsNone(o.playhead(100))

    def test_only_verified_muted_backup_follows(self):
        r=Room(None)
        r.mesh.role='B'
        r.config={'session':'new'}
        r.node=SimpleNamespace(matched={'A'},conflict='')
        r.monitor=Mock()
        r.output=Mock(muted=True)
        r.output.playhead.return_value=(42.,0)
        host=dict(config=r.config,position=43.,_sent=50.)
        with patch('receiver.time.monotonic',return_value=50.02):
            r.follow_clock(host)
            r.monitor.set_pace.assert_called_with(80)
            with patch('receiver.time.monotonic',return_value=53.):
                self.assertIsNone(r.offset)
            r.output.muted=False
            r.follow_clock(host)
            r.monitor.set_pace.assert_called_with(0)
            r.output.muted=True
            for peer in [None,dict(host,config={'session':'old'}),dict(host,_sent=43.)]:
                r.follow_clock(peer)
                r.monitor.set_pace.assert_called_with(0)
                self.assertIsNone(r.offset)
            r.node.matched.clear()
            r.follow_clock(host)
            r.monitor.set_pace.assert_called_with(0)
            r.monitor.reset_mock()
            r.mesh.role='A'
            r.follow_clock(host)
            r.monitor.set_pace.assert_not_called()
