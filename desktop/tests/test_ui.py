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
