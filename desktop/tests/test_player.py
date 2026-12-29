"""Exercise the real native child with generated media and no physical output."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'continuity'))
from continuity import media_command
from native_output import NativeOutput
from video_link import FULL, MUTE, SHOW, VideoLink


class PlayerTests(unittest.TestCase):
    @unittest.skipUnless(os.name=='posix','POSIX fallback only')
    def test_exhausted_shared_memory(self):
        ffmpeg=media_command('ffmpeg')[0]
        if not shutil.which(ffmpeg):
            self.skipTest('Requires ffmpeg')
        data=subprocess.check_output([
            ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=320x180:rate=25',
            '-f','lavfi','-i','sine=frequency=440:sample_rate=44100','-t','4',
            '-c:v','mpeg2video','-c:a','aac','-f','mpegts','pipe:1'])
        with patch('video_link.QSharedMemory') as mem:
            mem.return_value.create.return_value=False
            link=VideoLink()
        self.assertTrue(link.key.startswith('fd:'))
        cue=threading.Event()
        output=NativeOutput(SimpleNamespace(store=SimpleNamespace(sent=0)),cue,monitor_key=link.key)
        try:
            with patch.dict(os.environ,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy',PYTHONDONTWRITEBYTECODE='1'):
                output.prepare()
            self.assertFalse(cue.is_set())
            link.command(SHOW)
            link.command(FULL)
            link.command(MUTE)
            deadline=time.monotonic()+8
            while not output.muted and time.monotonic()<deadline:
                output.check()
                time.sleep(.02)
            self.assertTrue(output.muted)
            self.assertFalse(cue.is_set())
            link.command(FULL)
            link.command(MUTE)
            output.start()
            output.write(data)
            output.drain()
            output.reader.join(2)
            self.assertFalse(output.muted)
            self.assertGreater(output.played,3.9)
            self.assertGreater(output.video_frames,50)
            self.assertIsNotNone(link.frame())
            self.assertEqual(output.underruns,0)
        finally:
            link.data[3]=1
            output.close()
