import hashlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mesh import Mesh, comparison
from receiver import Room, Partner, canonical, valid

def wait_for(check, timeout=8):
    end=time.monotonic()+timeout
    while not check():
        if time.monotonic()>end:
            raise AssertionError('Timed out waiting for peers')
        time.sleep(.04)


def unused_ports(n):
    sockets=[socket.socket() for _ in range(n)]
    try:
        for s in sockets:
            s.bind(('127.0.0.1',0))
        return [s.getsockname()[1] for s in sockets]
    finally:
        for s in sockets:
            s.close()


class Rooms(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.rooms=[]
        self.addCleanup(self.close)
        self.open()

    def open(self):
        ports=unused_ports(3)
        for i,port in enumerate(ports):
            self.rooms.append(Room(Path(self.home.name)/str(i),'127.0.0.1',8,port=port,
                                   targets=[('127.0.0.1',p) for p in ports]))
        self.a,self.b,self.c=self.rooms

    def close(self):
        for r in self.rooms:
            r.close()
        self.rooms.clear()

    def confirm(self):
        self.a.mesh.hosting=True
        wait_for(lambda:all(len(r.mesh.proposed())==3 for r in self.rooms))
        self.assertEqual(len({comparison(r.mesh.proposed()) for r in self.rooms}),1)
        for r in self.rooms:
            r.mesh.pair(r.mesh.proposed())
        wait_for(lambda:all(len(r.peers)==2 for r in self.rooms))

    def test_reopen_with_new_ports_without_user_action(self):
        self.confirm()
        roles=[r.mesh.role for r in self.rooms]
        self.assertEqual(set(roles),set('ABC'))
        self.close()
        self.open()
        wait_for(lambda:all(len(r.peers)==2 for r in self.rooms))
        self.assertEqual([r.mesh.role for r in self.rooms],roles)
        self.a.mesh.forget()
        wait_for(lambda:all(len(r.peers)<2 for r in self.rooms))
        self.assertIsNone(self.a.mesh.role)
        self.assertFalse(self.a.mesh.settings.exists())

    def test_two_hosts_and_no_unconfirmed_access(self):
        self.a.mesh.hosting=self.b.mesh.hosting=True
        wait_for(lambda:len(self.c.mesh.directory)==2 and all(v[3] for v in self.c.mesh.directory.values()))
        self.assertFalse(self.c.mesh.proposed())
        with self.assertRaises(OSError):
            self.c.mesh.request('A','status')
        with self.assertRaises(ValueError):
            self.a.start('https://youtu.be/abcdefghijk')

    def test_control_and_media_authentication(self):
        self.confirm()
        content=b'payload'
        self.a.node=SimpleNamespace(lock=threading.Lock(),
            inventory=lambda:dict(first=7,items=[]),
            store=SimpleNamespace(media={7:SimpleNamespace(body=content)}))
        self.a.config={'session':'current'}
        p=Partner(self.b.mesh,'A','current')
        self.assertEqual(p.index()['first'],7)
        with patch('receiver.inspect',side_effect=lambda part,body:body):
            self.assertEqual(p.fetch(SimpleNamespace(number=7)),content)
        with self.assertRaises((EOFError, OSError)):
            self.b.mesh.request('A','part',number=7,session='stale')
        with tempfile.TemporaryDirectory() as home:
            other=Mesh(home,'127.0.0.1',8,lambda _:None,port=unused_ports(1)[0],targets=[('127.0.0.1',self.a.mesh.port)])
            try:
                other.observe(self.a.mesh.beacon(),'127.0.0.1')
                other.roster={'A':self.a.mesh.me,'B':other.me,'C':self.c.mesh.me}
                with self.assertRaises((EOFError,OSError)):
                    other.request('A','status')
            finally:
                other.close()

    def test_session_identity_and_input(self):
        self.assertEqual(canonical('https://youtu.be/abcdefghijk?tracking=private'),
                         'https://www.youtube.com/watch?v=abcdefghijk')
        with self.assertRaises(ValueError):
            canonical('http://localhost/private')
        c=dict(session='a'*32,video='abcdefghijk',target=300,quality='720p',first=0)
        self.assertTrue(valid(c))
        for change in (dict(target=299),dict(first=-1),dict(video='http://localhost'),
                       dict(quality='auto'),dict(url='other')):
            self.assertFalse(valid(dict(c,**change)))
        self.assertNotIn(b'youtu',self.a.mesh.beacon())
        self.assertNotIn(b'PRIVATE KEY',self.a.mesh.beacon())
