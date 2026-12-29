import io
import sys
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from continuity import Reserve
from link_pair import main
from native_output import NativeOutput
from test_continuity import drain, fill, list_of


class ExhaustionTests(unittest.TestCase):
    def test_all_targets_hold_and_recover_in_sequence(self):
        for minutes in range(5,31):
            with self.subTest(minutes=minutes):
                count=minutes*10
                reserve=Reserve(0,target=minutes*60)
                reserve.update(list_of(0,count+12))
                fill(reserve,range(count-1))
                self.assertIsNone(reserve.release())
                fill(reserve,[count-1])
                sequence=drain(reserve)
                for missing in (count,count+4,count+8):
                    self.assertTrue(reserve.held)
                    self.assertEqual(reserve.cursor,missing)
                    # Duplicates, old copies and later data cannot bridge the first gap.
                    fill(reserve,[missing+3,missing+2,missing+3,missing-1])
                    self.assertIsNone(reserve.release())
                    fill(reserve,[missing])
                    self.assertIsNone(reserve.release())  # only six contiguous seconds
                    fill(reserve,[missing+1])
                    sequence.extend(drain(reserve))
                self.assertEqual(sequence,list(range(count+12)))

    def test_countdown_and_native_gate(self):
        for minutes in range(5,31):
            s=Reserve(0,target=minutes*60)
            out=NativeOutput(SimpleNamespace(store=s),threading.Event(),muted=True)
            state=dict(phase='Ready for cue',local=True,aligned=True,issue='',matched_peers=['B','C'])
            with patch.object(out,'start') as start:
                out.update(dict(state,reserve=s.target-.01))
                start.assert_not_called()
                out.update(dict(state,reserve=s.target))
                start.assert_called_once()
            s.sent=60
            out.samples=44100*46
            state.update(phase='Feeding player',reserve=72)
            out.update(state)
            self.assertEqual(state['native_output']['remaining'],86)
            state.update(phase='Hold',reserve=0)
            out.update(state)
            self.assertEqual(state['native_output']['remaining'],14)
            out.starved=True
            out.update(state)
            self.assertEqual(state['native_output']['remaining'],0)
            self.assertTrue(state['native_output']['paused'])

    def test_last_drained_block_cannot_clear_pause(self):
        import queue
        try:
            import native_player as player
        except ImportError:
            self.skipTest('Native dependencies unavailable')
        items=queue.Queue()
        items.put(('audio',0,bytes(player.BPS)))
        state=SimpleNamespace(done=False,stop=False,muted=True,shown=0,error=None)
        lines=io.StringIO()
        # Consume one second in a single hardware callback, then hold.
        def finish(_):
            if 'UNDERRUN' in lines.getvalue():
                state.stop=True
        with patch.object(player.s,'SDL_GetQueuedAudioSize',side_effect=[0,player.BPS,0,0]), \
             patch.object(player.s,'SDL_PauseAudioDevice'), patch.object(player.s,'SDL_QueueAudio',return_value=0), \
             patch.object(player.time,'sleep',finish), redirect_stdout(lines):
            player.pump(items,1,state)
        self.assertIsNone(state.error)
        self.assertEqual(lines.getvalue().count('PCM '),10)
        self.assertEqual(lines.getvalue().splitlines()[-1],'UNDERRUN')

    def test_long_hold_restarts_once_without_masking_decoder_stall(self):
        s=Reserve(0)
        out=NativeOutput(SimpleNamespace(store=s),threading.Event(),muted=True)
        out.proc=Mock(stdin=io.BytesIO(),stdout=io.BytesIO(b'UNDERRUN\n'))
        out.proc.poll.return_value=None
        out.last_progress=100
        s.sent=900
        out.samples=44100*899
        out.read_stats()
        with patch('native_output.time.monotonic',return_value=450):
            out.write(b'next')
            s.sent+=5
            out.check()
            self.assertTrue(out.starved)
        with patch('native_output.time.monotonic',return_value=460):
            out.write(b'more')
        with patch('native_output.time.monotonic',return_value=466):
            with self.assertRaises(BrokenPipeError):
                out.check()
            out.proc.stdout=io.BytesIO(b'PCM 4410 12345678 101\n')
            out.read_stats()
            self.assertFalse(out.starved)

    def test_rehearsal_end_does_not_advance_during_backfill(self):
        from long_outages import Reader
        reader = Reader(threading.Event())
        reader.last = 5
        with patch('long_outages.Source.read',side_effect=[list_of(3,8),list_of(9,13)]) as read:
            final = reader.read()
            self.assertTrue(final.complete)
            self.assertEqual(final.parts[-1].number,5)
            self.assertIs(reader.read(),final)
            read.assert_called_once()
            reader.gate.set()
            with self.assertRaises(OSError):
                reader.read()

    def test_reject_bad_targets_before_connecting(self):
        for args in (['--buffer-minutes','22'], ['--buffer-minutes','4','--auto-handoff'],
                     ['--buffer-minutes','31','--auto-handoff'],
                     ['--buffer-minutes','15','--auto-handoff','--browser-output']):
            with patch.object(sys,'argv',['link_pair.py','A','--trio','--dvr',*args]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as err:
                    main()
                self.assertEqual(err.exception.code,2)
