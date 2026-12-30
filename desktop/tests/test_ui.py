import os,sys,tempfile,unittest
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import QApplication,Window
from types import SimpleNamespace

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

    def test_minimal_setup_and_playback(self):
        w=Window(None,interfaces=lambda:{})
        self.addCleanup(w.close)
        self.addCleanup(setattr,w,'room',None)
        w.show()
        self.assertFalse(w.link.isVisible())
        self.assertFalse(w.monitor.isVisible())
        self.assertTrue(w.roles.isVisible())
        ip='169.254.1.10'
        mesh=SimpleNamespace(roster=dict(A='this',B='two',C='three'),ip=ip,
                             role='A',hosting=True,me='this',error='',directory={})
        w.options={ip:(16,'Ethernet')}
        r=w.room=SimpleNamespace(job=None,mesh=mesh,state={},notice='',start_silent=False,
                                 peers={key:dict(running=False) for key in 'BC'})
        w.sync()
        self.assertTrue(w.link.isVisible())
        self.assertFalse(w.roles.isVisible())
        self.assertFalse(w.start.isEnabled())
        self.assertEqual(w.delay.value(),30)
        w.minus.click()
        self.assertEqual(w.delay.value(),29)
        w.initialSound.click()
        self.assertTrue(w.silent)
        self.assertIn('muted',w.subtitle.text())
        w.initialSound.click()
        self.assertFalse(w.silent)
        w.link.setText('https://youtu.be/abcdefghijk')
        self.assertTrue(w.start.isEnabled())
        w.network.click()
        self.assertTrue(w.details.isVisible())
        w.done.click()
        self.assertFalse(w.details.isVisible())
        r.job=True
        r.config=dict(target=1740,quality='1080p')
        r.state=dict(native_output=dict(seconds=0,remaining=120,muted=False))
        w.sync()
        self.assertFalse(w.link.isVisible())
        self.assertFalse(w.optionsRow.isVisible())
        self.assertTrue(w.controls.isVisible())
        self.assertTrue(w.showvideo.isEnabled())
        self.assertEqual(w.remaining.text(),'27:00')
        self.assertFalse(w.adapter.isEnabled())
        for peer in r.peers.values():
            peer.update(running=True,reserve=1730,muted=True)
        r.state['native_output'].update(seconds=14,remaining=1740)
        w.sync()
        self.assertTrue(w.monitor.isVisible())
        self.assertFalse(w.page.isVisible())
        self.assertFalse(w.status.isVisible())
        self.assertEqual(w.sound.shortcut().toString(),'M')
        self.assertEqual(w.full.shortcut().toString(),'F')
        import time
        member=mesh.roster.pop('C')
        peer=r.peers.pop('C')
        r.peers['B'].update(offset=-1.2,_sent=time.monotonic())
        w.sync()
        self.assertIn('B 1.20 s behind',w.heading.text())
        r.peers['B']['offset']=.02
        w.sync()
        self.assertIn('within 0.05 s',w.heading.text())
        r.peers['B']['_sent']-=5
        w.sync()
        self.assertIn('Timing unavailable',w.heading.text())
        mesh.roster['C']=member
        r.peers['C']=peer
        r.peers['B']['running']=False
        w.sync()
        self.assertTrue(w.status.isVisible())
        self.assertIn('B',w.status.text())
        del r.peers['B']
        w.sync()
        self.assertEqual(w.network.text(),'2 of 3 connected')
        self.assertIn('Ethernet',w.status.text())
        self.assertTrue(w.monitor.isVisible())

    def test_backup_waits_for_host_without_showing_link(self):
        w=Window(None,interfaces=lambda:{})
        self.addCleanup(w.close)
        self.addCleanup(setattr,w,'room',None)
        ip='169.254.1.12'
        mesh=SimpleNamespace(roster=dict(A='one',B='two',C='this'),ip=ip,
                             role='C',hosting=False,me='this',error='',directory={})
        w.options={ip:(16,'Ethernet')}
        w.room=SimpleNamespace(job=None,mesh=mesh,state={},notice='',start_silent=False,
                               peers={key:dict(running=False) for key in 'AB'})
        w.show()
        w.sync()
        self.assertEqual(w.art.roles[1],'C')
        self.assertFalse(w.link.isVisible())
        self.assertFalse(w.start.isVisible())
        self.assertEqual(w.title.text(),'Waiting for the host')

    def test_wifi_backup_is_local_and_optional(self):
        from unittest.mock import patch
        w=Window(None,interfaces=lambda:{})
        self.addCleanup(w.close)
        self.assertIsNone(w.savedVenue)
        if sys.platform=='darwin':
            for i in range(1,w.wifi.count()):
                self.assertRegex(w.wifi.itemData(i),r'^en[0-9]+$')
        w.connections()
        w.wifi.addItem("Wi-Fi","en0")
        w.wifi.setCurrentIndex(w.wifi.count()-1)
        self.assertTrue(w.venue.isEnabled())
        w.venue.setText('Event hall')
        with patch('app.command') as validate:
            w.done.click()
            validate.assert_called_once_with('Event hall','en0')
        self.assertEqual(w.savedVenue,('Event hall','en0'))
        w.connections()
        w.wifi.setCurrentIndex(0)
        w.done.click()
        self.assertIsNone(w.savedVenue)

    def test_solo_with_no_ethernet_and_switch_back(self):
        w=Window(None,interfaces=lambda:{})
        self.addCleanup(w.close)
        w.show()
        w.mode.click()
        self.assertTrue(w.room.solo)
        self.assertFalse(w.reset.isVisible())
        self.assertTrue(w.link.isVisible())
        self.assertEqual(w.network.text(),'Single laptop')
        w.link.setText('https://youtu.be/abcdefghijk')
        w.scan()
        self.assertTrue(w.start.isEnabled())
        self.assertFalse(w.status.isVisible())
        w.mode.click()
        self.assertIsNone(w.room)
        self.assertTrue(w.roles.isVisible())
