"""Feed one native audio/video clock. The HTTP monitor has no transport role."""
from pathlib import Path
import sys
import subprocess
import threading
import time

from continuity import write_all, window_flags


class NativeOutput:
    def __init__(self, node, cue, observe=None, *, muted=False, monitor_key=None):
        self.muted = muted
        self.monitor_key = monitor_key
        self.mute_log = []
        self.node = node
        self.cue = cue
        self.observe = observe
        self.proc = None
        self.closed = False
        self.samples = 0
        self.underruns = 0
        self.awaiting_refill = False
        self.starved = False
        self.phase = 'waiting'
        self.error = ''
        self.last_progress = None
        self.video_frames = 0
        self.first_pts = None
        self.position = None

    def playhead(self, now):
        sample=self.position
        if self.first_pts is None or not sample or self.starved or self.closed:
            return None
        stamp,elapsed,bias=sample
        age=now-stamp
        if 0<=age<=.22:
            return self.first_pts+elapsed+age,bias

    @property
    def expected_peers(self):
        # The rehearsal harness attaches peers after creating the output.
        peers = getattr(getattr(self.node, 'peer', None), 'peers', None)
        return 1 if peers is not None and len(peers)==1 else 2

    @property
    def played(self):
        return self.samples / 44100

    def prepare(self):
        # A desktop operator can position the hall window before the first word.
        # The receiver still cannot feed any media until start() sets the cue.
        cmd = [sys.executable, '-u', str(Path(__file__).with_name('native_player.py'))]
        if self.monitor_key:
            cmd.extend(['--view', self.monitor_key])
        if self.muted:
            cmd.append('--muted')
        options = {}
        if self.monitor_key and self.monitor_key.startswith('fd:'):
            options['pass_fds'] = (int(self.monitor_key[3:]),)
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     creationflags=window_flags(), **options)
        self.reader = threading.Thread(target=self.read_stats, daemon=True)
        self.reader.start()
        self.phase = 'prepared'
        self.last_progress = time.monotonic()

    def start(self):
        if self.proc is None:
            self.prepare()
        self.phase = 'starting'
        self.last_progress = time.monotonic()
        self.cue.set()

    def read_stats(self):
        for line in self.proc.stdout:
            if line.strip() == b'UNDERRUN':
                self.underruns += 1
                self.starved = self.awaiting_refill = True
                self.phase = 'waiting for audio'
            elif line.startswith(b'MUTED '):
                self.muted = line.split()[1] == b'1'
                self.mute_log.append((self.played, self.muted))
            elif line.startswith(b'CLOCK '):
                self.position=tuple(map(float,line.split()[1:]))
            elif line.startswith(b'PCM '):
                _, size, value, video = line.split()
                self.video_frames = int(video)
                count = int(size)
                self.samples += count
                self.last_progress = time.monotonic()
                self.starved = self.awaiting_refill = False
                self.phase = 'playing'
                if self.observe:
                    self.observe(count, value.decode(), self.last_progress)

    def check(self):
        if self.closed or self.proc.poll() is not None:
            self.error = 'Native player closed'
        elif time.monotonic() - self.last_progress > 15 and self.node.store.sent > self.played + 3:
            self.error = 'Native decoder stalled'
        if self.error:
            raise BrokenPipeError(self.error)

    def update(self, state):
        if self.proc is not None:
            self.check()
        if self.proc is None or self.phase == 'prepared':
            if (state['phase'] == 'Ready for cue' and state['reserve'] >= self.node.store.target
                    and state.get('local') and not state.get('issue')
                    and (getattr(self.node,'independent',False) or
                         (state.get('aligned') and len(state.get('matched_peers', [])) == self.expected_peers))):
                self.start()
        # Include media already in the pipe but exclude everything beyond the first gap.
        played = self.played
        ahead = max(0, state['reserve'] + self.node.store.sent - played)
        if self.starved:
            ahead = 0
        state['native_output'] = dict(phase=self.phase, seconds=round(played, 2),
                                      remaining=round(ahead, 2), paused=self.starved,
                                      frames=self.video_frames, underruns=self.underruns, muted=self.muted)

    def write(self, body):
        if self.first_pts is None and self.monitor_key:
            store=self.node.store
            first=getattr(store,'media',{}).get(getattr(store,'cursor',None))
            if first is not None:
                self.first_pts=first.audio_in
        while self.node.store.sent - self.played >= 15:
            self.check()
            time.sleep(.05)
        self.check()
        # The first write after a dry queue starts a fresh decoder timeout.
        # Further writes cannot indefinitely mask a real stall.
        if self.awaiting_refill:
            self.last_progress = time.monotonic()
            self.awaiting_refill = False
        write_all(self.proc.stdin, body)

    def drain(self):
        if self.proc:
            self.proc.stdin.close()
            if self.proc.wait(timeout=45):
                raise BrokenPipeError('Native player failed while draining')

    def close(self):
        self.closed = True
        if self.proc:
            if self.monitor_key and self.proc.poll() is None:
                try:
                    self.proc.wait(timeout=.8)
                except subprocess.TimeoutExpired:
                    pass
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait()
            self.reader.join(timeout=2)
            self.proc.stdout.close()
            try:
                self.proc.stdin.close()
            except OSError:
                pass
