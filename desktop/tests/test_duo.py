from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from receiver import Room
from mesh import comparison
from test_room import unused_ports,wait_for
from venue import VenueFallback,command
from native_output import NativeOutput


class DuoTests(unittest.TestCase):
    def test_pair_reopens_and_never_silently_shrinks(self):
        with tempfile.TemporaryDirectory() as root:
            for idx in range(2):
                ports=unused_ports(2)
                rooms=[Room(Path(root)/role,'127.0.0.1',8,port=port,
                       targets=[('127.0.0.1',p) for p in ports]) for role,port in zip('AB',ports)]
                a,b=rooms
                try:
                    if not idx:
                        a.mesh.hosting=True
                        wait_for(lambda:all(r.mesh.proposed() for r in rooms))
                        self.assertEqual(comparison(a.mesh.proposed()),comparison(b.mesh.proposed()))
                        for r in rooms:r.mesh.pair(r.mesh.proposed())
                    wait_for(lambda:all(len(r.peers)==1 for r in rooms))
                    self.assertEqual([a.mesh.role,b.mesh.role],['A','B'])
                    with patch.object(a,'launch') as launch:
                        a.start('https://youtu.be/abcdefghijk',silent=True)
                        self.assertTrue(a.start_silent)
                        launch.assert_called_once()
                    with patch.object(b,'launch') as begin:
                        b.start('https://youtu.be/abcdefghijk')
                        begin.assert_called_once()
                        self.assertTrue(b.start_silent)
                    b.close()
                    wait_for(lambda:not a.peers)
                    self.assertEqual(set(a.mesh.roster),set('AB'))
                    with patch.object(a,'launch') as begin:
                        a.start('https://youtu.be/abcdefghijk',silent=True)
                        begin.assert_called_once()
                finally:
                    for r in rooms:r.close()

    def test_legacy_cli_requires_full_reserve_and_matching_peer(self):
        node=SimpleNamespace(peer=SimpleNamespace(peers={'B':None}),store=SimpleNamespace(target=300,sent=0))
        output=NativeOutput(node,threading.Event(),muted=True)
        state=dict(phase='Ready for cue',reserve=300,matched_peers=['B'],aligned=True,local=True,issue='')
        with patch.object(output,'start') as begin:
            for change in [dict(reserve=299),dict(matched_peers=[]),dict(issue='gap'),dict(aligned=False)]:
                output.update(dict(state,**change))
            begin.assert_not_called()
            output.update(state)
            begin.assert_called_once()

    def test_profile_is_a_single_argument(self):
        self.assertEqual(command('My Hall','en1','darwin'),['/usr/sbin/networksetup','-setairportnetwork','en1','My Hall'])
        self.assertEqual(command('My Hall','Wi-Fi 2','win32')[1:],
                         ['wlan','connect','name=My Hall','interface=Wi-Fi 2'])
        for name in ('','-bad','bad\nname'):
            with self.assertRaises(ValueError):command(name,'en0','darwin')
        with self.assertRaises(ValueError):command('hall','invalid','darwin')

    def test_recovery_retry_and_cooldown(self):
        now=[0]
        join=Mock(side_effect=[OSError(),False,True])
        v=VenueFallback('room','en0',connect=join,clock=lambda:now[0])
        for t,good,number,want in [(0,True,0,0),(5,False,0,0),(16,True,1,0),(24,False,1,0),
                                   (36,False,1,1),(80,False,1,1),(81,False,1,2),(83,True,2,2),
                                   (103,True,2,2),(115,True,2,3),(116,True,3,3)]:
            now[0]=t
            v.check(good,number)
            self.assertEqual(join.call_count,want)
        self.assertIn('recovered',v.notice)

    def test_waiting_for_scheduled_feed_does_not_switch(self):
        join=Mock()
        watcher=VenueFallback('venue','en1',connect=join,clock=Mock(side_effect=[0,1,90,180]))
        watcher.watch(SimpleNamespace(node=None),Mock(wait=Mock(side_effect=[False,False,False,True])))
        join.assert_not_called()

    def test_rapid_drops(self):
        now=[0]
        join=Mock(return_value=True)
        v=VenueFallback('venue','en1',connect=join,clock=lambda:now[0])
        for i in range(2000):
            now[0]=i*20
            v.check(False,i)
            now[0]+=i%16
            v.check(False,i)
            v.check(True,i+1)
        self.assertEqual(join.call_count,500)

    def test_backup_requires_explicit_stop_for_its_own_session(self):
        # Real discovery and status exchange. Stand in only for the running player.
        with tempfile.TemporaryDirectory() as root:
            ports=unused_ports(2)
            a,b=[Room(Path(root)/role,'127.0.0.1',8,port=port,
                      targets=[('127.0.0.1',p) for p in ports]) for role,port in zip('AB',ports)]
            try:
                a.mesh.hosting=True
                wait_for(lambda:a.mesh.proposed() and b.mesh.proposed())
                for r in (a,b):
                    r.mesh.pair(r.mesh.proposed())
                wait_for(lambda:'A' in b.peers)
                cancel=b.job=threading.Event()
                b.current='f'*32
                b.config={'session':b.current}
                with patch.object(b,'status_of',return_value=None):
                    wait_for(lambda:not b.peers)
                    self.assertFalse(cancel.is_set())
                a.finished='e'*32
                wait_for(lambda:b.peers.get('A',{}).get('ended')==a.finished)
                self.assertFalse(cancel.is_set())
                a.finished=b.current
                wait_for(cancel.is_set)
            finally:
                b.close()
                a.close()

    def test_driver_issues_only_local_profile_requests(self):
        from venue import join
        import subprocess
        with patch('venue.command',return_value=['test-adapter','Test Hall']) as build, \
             patch('venue.subprocess.run') as invoke:
            invoke.return_value.returncode=0
            self.assertTrue(join('Test Hall','en0'))
            build.assert_called_once_with('Test Hall','en0')
            self.assertEqual(invoke.call_args.args[0],['test-adapter','Test Hall'])
            self.assertEqual(invoke.call_args.kwargs['stdin'],subprocess.DEVNULL)
            self.assertFalse(invoke.call_args.kwargs.get('shell',False))
            invoke.return_value.returncode=2
            self.assertFalse(join('Test Hall','en0'))
            invoke.side_effect=subprocess.TimeoutExpired('test-adapter',12)
            v=VenueFallback('Test Hall','en0',clock=Mock(side_effect=[0,0,12,24]))
            v.check(False,-1)
            v.check(False,-1)
            self.assertIn('failed',v.notice)
            self.assertEqual(v.retry,69)
