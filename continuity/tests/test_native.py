import io
import sys
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from continuity import Reserve, Part, Media, Playlist
from native_output import NativeOutput
from native_report import compare_frames


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.node = SimpleNamespace(store=Reserve(0))
        self.cue = threading.Event()
        self.output = NativeOutput(self.node, self.cue)
        self.state = dict(phase='Ready for cue', reserve=1800, matched_peers=['B','C'],
                          aligned=True, local=True, issue='')

    def test_gate(self):
        with patch.object(self.output, 'start') as start:
            for change in (dict(local=False), dict(matched_peers=['B']), dict(issue='gap'),
                           dict(reserve=1799.99), dict(phase='Hold'), dict(aligned=False)):
                self.output.update(dict(self.state, **change))
            start.assert_not_called()
            self.output.update(self.state)
            start.assert_called_once()

    def test_desktop_preparation_cannot_bypass_buffer_or_relaunch(self):
        player = Mock(stdin=io.BytesIO(), stdout=io.BytesIO(b'MUTED 0\n'))
        player.poll.return_value = None
        output = NativeOutput(self.node, self.cue, monitor_key='test-view')
        with patch('native_output.subprocess.Popen', return_value=player) as launch:
            output.prepare()
            output.reader.join(1)
            self.assertEqual(launch.call_args.args[0][-2:], ['--view','test-view'])
            self.assertNotIn('--muted', launch.call_args.args[0])
            for change in (dict(reserve=1799), dict(matched_peers=['B']), dict(issue='gap')):
                output.update(dict(self.state, **change))
                self.assertFalse(self.cue.is_set())
            output.update(self.state)
            self.assertTrue(self.cue.is_set())
            self.assertEqual(launch.call_count,1)
            output.close()

    def test_no_browser_or_recue(self):
        player = Mock(stdin=io.BytesIO(), stdout=io.BytesIO(
            b'PCM 4410 12345678 1\nUNDERRUN\n'))
        player.poll.return_value = None
        with patch('native_output.subprocess.Popen', return_value=player) as launch:
            self.output.update(self.state)
            self.assertTrue(self.cue.is_set())
            self.output.reader.join(1)
            self.output.write(b'one')
            self.output.update(dict(self.state, local=False, matched_peers=[]))
            self.output.write(b'two')
            self.assertEqual(player.stdin.getvalue(), b'onetwo')
            self.assertEqual((self.output.video_frames,self.output.played),(1,.1))
            self.output.update(self.state)
            player.poll.return_value = 1
            with self.assertRaises(BrokenPipeError):
                self.output.update(self.state)
            self.assertEqual(launch.call_count,1)
            self.assertTrue(launch.call_args.args[0][-1].endswith('native_player.py'))
            self.assertEqual(self.output.underruns,1)
            self.output.close()

    def test_watchdog(self):
        self.output.proc=Mock()
        self.output.proc.poll.return_value=None
        self.output.last_progress=time.monotonic()-20
        self.output.check()  # no input
        self.node.store.sent=10
        with self.assertRaises(BrokenPipeError):
            self.output.check()

    def test_counter_wrap(self):
        parts = [Part(i,5,str(i)) for i in (1298022,1298023)]
        a = Media(b'a',95383.309578,95388.301855,95383.314844,95388.314844,(1920,1080))
        b = Media(b'b',-55.415822,-50.400322,-55.402844,-50.402845,(1920,1080))
        for change in ({},dict(audio_in=b.audio_in+.005),dict(audio_in=b.audio_in-.005),
                       dict(video_in=b.video_in+.03),dict(audio_in=0),dict(resolution=(1280,720))):
            reserve=Reserve(parts[0].number,target=10)
            reserve.update(Playlist(parts,False,''))
            reserve.put(parts[0],a)
            reserve.put(parts[1],replace(b,**change))
            self.assertEqual(reserve.release(), None if change else b'a')

    def test_native_evidence(self):
        ref=list(range(10))
        frames=[(4410,i,i/10) for i in ref]
        self.assertEqual(compare_frames(frames,ref,1)['mismatches'],[])
        with self.assertRaises(ValueError):
            compare_frames(frames[:-1],ref,1)
        frames[3]=(4410,2,.3)
        frames[5]=(4410,6,.5)
        frames[8]=(4409,8,.8)
        self.assertEqual(compare_frames(frames,ref,1)['mismatches'],[3,5,8])
        frames[9]=(4410,9,1.4)
        self.assertEqual(compare_frames(frames,ref,1)['intervals_over_half_second'],[8])

    def test_mute_status_and_no_recue(self):
        data=b'MUTED 1\nPCM 4410 A1B2C3D4 3\nMUTED 0\nPCM 4410 55555555 6\n'
        player=Mock(stdin=io.BytesIO(),stdout=io.BytesIO(data))
        player.poll.return_value=None
        output=NativeOutput(self.node,self.cue,muted=True)
        with patch('native_output.subprocess.Popen',return_value=player) as launch:
            output.update(self.state)
            output.reader.join(1)
            self.assertIn('--muted',launch.call_args.args[0])
            self.assertEqual(output.mute_log,[(0,True),(.1,False)])
            self.assertEqual(output.played,.2)
            self.assertFalse(output.muted)
            output.close()

    def test_m_key_changes_only_gain(self):
        import ctypes as ct
        import queue
        import zlib
        from contextlib import redirect_stdout
        try:
            import native_player as player
        except ImportError:
            self.skipTest('Native dependencies unavailable')
        items=queue.Queue()
        pcm=b'\x11\x22\x33\x44'*4410
        for i in range(32):
            items.put(('audio',i/10,pcm))
        items.put(('end',None,None))
        audio=[]
        def key(event):
            if len(audio)>=24 and not key.pressed:
                key.pressed=True
                e=ct.cast(event,ct.POINTER(player.s.SDL_Event)).contents
                e.type=player.s.SDL_KEYDOWN
                e.key.keysym.sym=player.s.SDLK_m
                e.key.repeat=0
                return 1
            return 0
        key.pressed=False
        def send(dev,buf,length):
            audio.append(buf)
            return 0
        deadline=time.monotonic()+2
        def expired():return time.monotonic()>deadline
        def queued(device):
            return len(audio)*len(pcm) if not key.pressed and not expired() else 0
        # Fake hardware clock advances in discrete steps. No sound is played.
        with patch.object(player.s,'SDL_PollEvent',key), patch.object(player.s,'SDL_QueueAudio',send), \
             patch.object(player.s,'SDL_SetWindowTitle'), patch.object(player.s,'SDL_PauseAudioDevice'), \
             patch.object(player.s,'SDL_GetQueuedAudioSize',queued), redirect_stdout(io.StringIO()) as report:
            player.play(items,1,None,None,True)
        self.assertEqual(audio,[bytes(len(pcm))]*24+[pcm]*8)
        self.assertEqual(report.getvalue().count(f'{zlib.adler32(pcm,0):08X}'),32)
