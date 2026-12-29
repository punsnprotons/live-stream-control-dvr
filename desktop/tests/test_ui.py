import os,sys,tempfile,unittest
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import QApplication,Window

class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_disconnected(self):
        with tempfile.TemporaryDirectory() as path:
            w=Window(Path(path),interfaces=lambda:{})
            self.assertFalse(w.start.isEnabled())
            self.assertTrue(w.join.isChecked())
            w.host.click()
            self.assertTrue(w.host.isChecked())
            w.link.setText('https://youtu.be/abcdefghijk')
            self.assertFalse(w.start.isEnabled())
            self.assertFalse(w.pair.isEnabled())
            self.assertIn('Ethernet',w.tip.text())
            w.close()

    def test_multiple_interfaces_require_choice(self):
        w=Window(None,interfaces=lambda:{'169.254.0.8':(16,'Cable 1'),'169.254.0.9':(16,'Cable 2')})
        self.assertIsNone(w.room)
        self.assertEqual(w.adapter.count(),3)
        w.close()

    def test_sound_follows_selected_role(self):
        w=Window(None,interfaces=lambda:{})
        self.addCleanup(w.close)
        self.assertEqual(w.sound.text(),'Muted')
        self.assertFalse(w.sound.isEnabled())
        w.host.click()
        self.assertEqual(w.sound.text(),'Sound on')
        self.assertTrue(w.sound.isEnabled())
        self.assertFalse(w.silent)
        self.assertEqual(w.start.text(),'Start playback')
        w.sound.click()
        self.assertTrue(w.silent)
        self.assertEqual(w.sound.text(),'Unmute')
        w.sound.click()
        self.assertFalse(w.silent)
        w.join.click()
        self.assertEqual(w.sound.text(),'Muted')

    def test_view_controls_and_frame(self):
        from app import VideoLink, MUTE, SHOW, FULL, WIDTH, HEIGHT
        from av import VideoFrame
        parent=VideoLink()
        parent.command(SHOW)
        child=VideoLink(parent.key)
        self.assertEqual(child.changes(),[SHOW])
        self.assertEqual(child.changes(),[])
        parent.command(FULL)
        parent.command(MUTE)
        self.assertEqual(child.changes(),[MUTE,FULL])
        parent.command(MUTE)
        parent.command(MUTE)
        self.assertEqual(child.changes(),[])
        self.assertIsNone(parent.frame())
        child.publish(VideoFrame(320,180,'yuv420p'))
        self.assertEqual(len(parent.frame()),WIDTH*HEIGHT*3)
        self.assertIsNone(parent.frame())
        parent.clear()
        self.assertIsNone(parent.frame())
        self.assertFalse(child.data[3])
