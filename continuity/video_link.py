"""One local preview frame and three control buttons, shared only with our SDL child."""
import mmap
import os
from secrets import token_hex
import tempfile
from PySide6.QtCore import QSharedMemory

WIDTH, HEIGHT = 768, 432
SIZE = WIDTH*HEIGHT*3
OFFSET = 64
MUTE, SHOW, FULL = 0, 1, 2


class VideoLink:
    def __init__(self, key=None):
        self.key=key or ('lsc'+token_hex(12))
        if self.key.startswith('fd:'):
            self.data=mmap.mmap(int(self.key[3:]), OFFSET+SIZE)
        else:
            self.memory=QSharedMemory(self.key)
            connected=self.memory.attach() if key else self.memory.create(OFFSET+SIZE)
            if connected:
                # On Windows a mapped view can be rounded up to a whole page.
                if self.memory.size()<OFFSET+SIZE:
                    raise ValueError('Wrong monitor size')
                self.data=self.memory.data()[:OFFSET+SIZE]
            elif os.name=='posix' and not key:
                # macOS has a small system-wide System V shared memory quota.
                # This private, unlinked file survives only for the two processes.
                with tempfile.TemporaryFile() as tmp:
                    tmp.truncate(OFFSET+SIZE)
                    self.data=mmap.mmap(tmp.fileno(), OFFSET+SIZE)
                    self.fd=os.dup(tmp.fileno())
                from weakref import finalize
                finalize(self, os.close, self.fd)
                self.key='fd:'+str(self.fd)
            else:
                raise OSError(self.memory.errorString())
        if not key:
            self.clear()
        self.commands=bytes(3)
        self.last=None
        self.pulse=0
        self.deadline=0.

    def set_pace(self, permille):
        """Signed speed trim for queued silence. The child expires lost updates."""
        self.data[16]=max(-80,min(80,permille)) & 255
        self.data[17]=(self.data[17]+1)%256

    def pace(self, now):
        if self.data[17]!=self.pulse:
            self.pulse=self.data[17]
            self.deadline=now+1.8
        v=(self.data[16]+128)%256-128
        return v if now<self.deadline and abs(v)<=80 else 0

    def clear(self):
        self.data[:]=bytes(OFFSET+SIZE)
        self.last=None

    def command(self, action):
        self.data[action]=(self.data[action]+1)%256

    def changes(self):
        latest=bytes(self.data[:3])
        changed=[i for i in range(3) if (latest[i]-self.commands[i]) % 2 or (i==SHOW and latest[i]!=self.commands[i])]
        self.commands=latest
        return changed

    def publish(self, frame):
        # Never wait on the GUI. The reader ignores any frame that changes mid-copy.
        rgb=frame.reformat(width=WIDTH,height=HEIGHT,format='rgb24')
        plane=rgb.planes[0]
        pixels=memoryview(plane)
        if plane.line_size!=WIDTH*3:
            pixels=b''.join(pixels[y*plane.line_size:y*plane.line_size+WIDTH*3] for y in range(HEIGHT))
        seq=(int.from_bytes(self.data[8:16],'little')+1)%(1<<64)
        self.data[4]=1
        self.data[OFFSET:]=pixels[:SIZE]
        self.data[8:16]=seq.to_bytes(8,'little')
        self.data[4]=0

    def frame(self):
        seq=bytes(self.data[8:16])
        if self.data[4] or not any(seq) or seq==self.last:
            return None
        pixels=bytes(self.data[OFFSET:])
        if not self.data[4] and seq==bytes(self.data[8:16]):
            self.last=seq
            return pixels
