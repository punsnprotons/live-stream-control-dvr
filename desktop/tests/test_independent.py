import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from receiver import Room
from native_output import NativeOutput
from trio_receiver import Partners
from dvr_receiver import DvrTrio


class IndependentTests(unittest.TestCase):
    def test_no_network_created_in_single_mode(self):
        with patch('receiver.Mesh') as network:
            room=Room(None)
            try:
                self.assertTrue(room.solo)
                network.assert_not_called()
                with patch.object(room,'launch') as play:
                    for minutes in range(5,31):
                        room.start('https://youtu.be/abcdefghijk',minutes,silent=True)
                        self.assertEqual(play.call_args.args[0]['target'],minutes*60)
                        self.assertTrue(play.call_args.kwargs['local_start'])
                    for invalid in (4,31):
                        with self.assertRaises(ValueError):
                            room.start('https://youtu.be/abcdefghijk',invalid)
                    self.assertEqual(play.call_count,26)
            finally:room.close()

    def test_local_buffer_is_required_even_without_peers(self):
        for count in range(3):
            partners=Partners({role:None for role in 'BC'[:count]})
            self.addCleanup(partners.close)
            node=DvrTrio(None,0,'tag',partners,target=300)
            node.independent=True
            node.available=True
            self.assertFalse(node.status()['issue'])
            out=NativeOutput(node,threading.Event(),muted=True)
            state=dict(node.status(),phase='Ready for cue',reserve=300)
            with patch.object(out,'start') as begin:
                for incomplete in (dict(reserve=299),dict(local=False),dict(issue='gap'),dict(phase='Filling')):
                    out.update(dict(state,**incomplete))
                begin.assert_not_called()
                out.update(state)
                begin.assert_called_once()

    def test_manual_backups_start_muted_with_no_host(self):
        for roles in ('AB','ABC'):
            for role in roles:
                room=Room(None)
                self.addCleanup(room.close)
                room.mesh.role=role
                room.mesh.roster=dict(zip(roles,roles))
                with patch.object(room,'launch') as launch:
                    room.start('https://youtu.be/abcdefghijk')
                    self.assertEqual(room.start_silent,role!='A')
                    launch.assert_called_once()

    def test_cannot_replace_running_session(self):
        room=Room(None)
        self.addCleanup(room.close)
        room.job=threading.Event()
        room.current='test'
        with self.assertRaises(ValueError):room.start('https://youtu.be/abcdefghijk')
        self.assertFalse(room.job.is_set())
