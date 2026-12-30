"""Single-clock local player. Only muted standby silence can be paced."""
from collections import deque
import ctypes as ct
import os
import queue
import subprocess
import sys
import threading
import time
import zlib
from types import SimpleNamespace

import av
from continuity import media_command, window_flags
import sdl2 as s

RATE = 44100
BPS = RATE * 4
BLOCK = BPS // 10


def checked(value):
    if value is None or (isinstance(value, int) and value < 0):
        raise RuntimeError(s.SDL_GetError().decode(errors='replace'))
    return value


def decode(pipe, items):
    try:
        with av.open(pipe, format='nut') as container:
            video = container.streams.video[0]
            video.codec_context.thread_count = 4
            video.codec_context.thread_type = 'AUTO'
            for packet in container.demux():
                if packet.stream.type == 'audio':
                    if packet.size:
                        items.put(('audio', float(packet.pts * packet.time_base), bytes(packet)))
                else:
                    for frame in packet.decode():
                        items.put(('video', float(frame.pts * frame.time_base), frame))
        items.put(('end', None, None))
    except Exception as exc:
        items.put(('error', None, exc))


def mute_status(window, muted):
    label = b'MUTED  |  M for sound' if muted else b'Audio on  |  M to mute'
    s.SDL_SetWindowTitle(window, b'Live Stream Control  |  ' + label + b'  |  F fullscreen')
    print('MUTED', int(muted), flush=True)


def device_audio(pcm, muted):
    # Only the output gain changes. Never discard a packet or change the clock.
    return bytes(len(pcm)) if muted else pcm


class DeviceClock:
    """Convert the SDL queue length back to source PCM bytes, even across rate changes."""
    def __init__(self):
        self.ranges=deque()
        self.device=self.source=0

    def push(self, source, device):
        self.ranges.append((self.device,self.source,device,source))
        self.device+=device
        self.source+=source

    def position(self, queued):
        played=self.device-queued
        while self.ranges:
            start,source,size,length=self.ranges[0]
            if played<start+size:
                return source+(played-start)*length//size
            self.ranges.popleft()
        return self.source


def paced_audio(data, muted, trim):
    if not muted or not trim:
        return device_audio(data,muted)
    # Only vary silence going to the dummy/muted output. Keep source samples
    # intact for verification and never stretch or truncate audible speech.
    return bytes(4*max(1,round(len(data)/4*1000/(1000+trim))))


def pump(items, device, state):
    """Feed the device and clock on a worker. Window activity cannot gate sound."""
    partial = bytearray()
    pending = deque()
    submitted = 0
    clock=DeviceClock()
    view=getattr(state,'view',None)
    previous=last_report=0
    origin = None
    running = ended = False
    try:
        while not state.stop:
            queued = s.SDL_GetQueuedAudioSize(device)
            drained = running and not queued and not ended
            if drained:
                s.SDL_PauseAudioDevice(device, 1)
                running = False
            if not ended and queued < 2 * BPS:
                for _ in range(12):
                    try:
                        kind, stamp, data = items.get_nowait()
                    except queue.Empty:
                        break
                    if kind == 'error':
                        raise data
                    if kind == 'end':
                        ended = True
                        if partial:
                            pending.append((submitted, len(partial)//4, zlib.adler32(partial, 0)))
                        break
                    if kind == 'video':
                        state.frames.append((stamp, data))
                        continue
                    if origin is None:
                        origin = stamp
                    if len(data) % 4:
                        raise ValueError('Incomplete stereo sample')
                    trim=view.pace(time.monotonic()) if view else 0
                    packet=paced_audio(data,state.muted,trim)
                    checked(s.SDL_QueueAudio(device,packet,len(packet)))
                    clock.push(len(data),len(packet))
                    submitted += len(data)
                    partial.extend(data)
                    while len(partial) >= BLOCK:
                        checksum = zlib.adler32(partial[:BLOCK], 0)
                        del partial[:BLOCK]
                        pending.append((submitted-len(partial), BLOCK//4, checksum))
            queued = s.SDL_GetQueuedAudioSize(device)
            if not running and (queued >= BPS or ended):
                if origin is None:
                    raise RuntimeError('No audio')
                s.SDL_PauseAudioDevice(device, 0)
                running = True
            consumed = clock.position(queued)
            if running:
                state.clock = origin + consumed/BPS
                if view and consumed>previous and time.monotonic()-last_report>=.045:
                    last_report=time.monotonic()
                    previous=consumed
                    # Difference between remaining source and device durations.
                    bias=(submitted-consumed-queued)/BPS
                    print(f'CLOCK {last_report} {consumed/BPS} {bias}',flush=True)
            while pending and pending[0][0] <= consumed:
                _, count, checksum = pending.popleft()
                print(f'PCM {count} {checksum:08X} {state.shown}', flush=True)
            # Report the final consumed PCM block before the empty queue.
            # Otherwise that trailing block looks like a false restart.
            if drained:
                print('UNDERRUN', flush=True)
            if ended and not queued:
                time.sleep(.15)
                return
            time.sleep(.006)
    except Exception as exc:
        state.error = exc
    finally:
        state.done = True


def play(items, device, renderer, window, muted, view=None):
    mute_status(window, muted)
    # Limit video memory even if the compositor suspends the window.
    state = SimpleNamespace(stop=False, done=False, muted=muted, error=None, view=view,
                            clock=None, shown=0, frames=deque(maxlen=140))
    thread = threading.Thread(target=pump, args=(items, device, state))
    thread.start()
    texture = None
    event = s.SDL_Event()
    preview_at = 0
    def fullscreen():
        full = s.SDL_GetWindowFlags(window) & s.SDL_WINDOW_FULLSCREEN
        s.SDL_SetWindowFullscreen(window, 0 if full else s.SDL_WINDOW_FULLSCREEN_DESKTOP)
    def toggle_mute():
        state.muted = not state.muted
        mute_status(window, state.muted)

    try:
        while not state.done or state.frames:
            if state.error:
                raise state.error
            if view:
                from video_link import MUTE, SHOW, FULL
                for action in view.changes():
                    if action == MUTE:
                        toggle_mute()
                    elif action in (SHOW,FULL):
                        s.SDL_ShowWindow(window)
                        s.SDL_RestoreWindow(window)
                        s.SDL_RaiseWindow(window)
                        if action == FULL:
                            fullscreen()
            while s.SDL_PollEvent(ct.byref(event)):
                if event.type == s.SDL_QUIT:
                    if not view:
                        raise RuntimeError('Native window closed')
                    # SIGTERM also arrives as SDL_QUIT. Explicit shutdown uses the view flag.
                    s.SDL_SetWindowFullscreen(window, 0)
                    s.SDL_HideWindow(window)
                if event.type == s.SDL_KEYDOWN and not event.key.repeat:
                    if event.key.keysym.sym == s.SDLK_m:
                        toggle_mute()
                    elif event.key.keysym.sym == s.SDLK_f:
                        fullscreen()
                    elif event.key.keysym.sym == s.SDLK_ESCAPE:
                        s.SDL_SetWindowFullscreen(window, 0)
            if view and view.data[3]:
                return
            if (state.frames and state.clock is not None
                    and (state.frames[0][0] <= state.clock or state.done)):
                stamp, frame = state.frames.popleft()
                if frame.format.name != 'yuv420p':
                    frame = frame.reformat(format='yuv420p')
                if not texture:
                    texture = s.SDL_CreateTexture(renderer, s.SDL_PIXELFORMAT_IYUV,
                                                  s.SDL_TEXTUREACCESS_STREAMING, frame.width, frame.height)
                    if not texture:
                        raise RuntimeError('Video texture unavailable')
                    checked(s.SDL_RenderSetLogicalSize(renderer, frame.width, frame.height))
                planes = []
                for p in frame.planes:
                    planes.extend((ct.cast(p.buffer_ptr, ct.POINTER(ct.c_uint8)), p.line_size))
                checked(s.SDL_UpdateYUVTexture(texture, None, *planes))
                checked(s.SDL_RenderClear(renderer))
                checked(s.SDL_RenderCopy(renderer, texture, None, None))
                s.SDL_RenderPresent(renderer)
                state.shown += 1
                if view and time.monotonic() >= preview_at:
                    preview_at=time.monotonic()+.029
                    try:
                        view.publish(frame)
                    except Exception:
                        # Preserve the native output even if preview conversion fails.
                        view.data[5]=1
            time.sleep(.003)
        if state.error:
            raise state.error
    finally:
        state.stop = True
        thread.join()


def main():
    checked(s.SDL_Init(s.SDL_INIT_VIDEO | s.SDL_INIT_AUDIO))
    device = 0
    source = None
    try:
        view=None
        if '--view' in sys.argv:
            from video_link import VideoLink
            view=VideoLink(sys.argv[sys.argv.index('--view')+1])
        flags = s.SDL_WINDOW_RESIZABLE
        if view:
            flags |= s.SDL_WINDOW_HIDDEN
        if '--muted' in sys.argv[1:] and os.environ.get('DVR_HIDDEN_TEST') == '1':
            flags |= s.SDL_WINDOW_HIDDEN
        window = s.SDL_CreateWindow(b'FC | Native programme', s.SDL_WINDOWPOS_CENTERED,
                                     s.SDL_WINDOWPOS_CENTERED, 960, 540, flags)
        renderer = s.SDL_CreateRenderer(window, -1, 0) if window else None
        if not renderer:
            raise RuntimeError('Native video output unavailable')
        if view:
            s.SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255)
            s.SDL_RenderClear(renderer)
            s.SDL_RenderPresent(renderer)
        spec = s.SDL_AudioSpec(RATE, s.AUDIO_S16LSB, 2, 1024)
        device = s.SDL_OpenAudioDevice(None, 0, ct.byref(spec), None, 0)
        if not device:
            raise RuntimeError('Native sound output unavailable')
        # Decode once into interleaved PCM and H.264. Audio device consumption
        # controls presentation even when the window is obscured or unfocused.
        source = subprocess.Popen([*media_command('ffmpeg'),'-nostdin','-loglevel','error','-probesize','512000',
            '-analyzeduration','500000','-f','mpegts','-i','pipe:0','-map','0:v:0','-map','0:a:0',
            '-c:v','copy','-c:a','pcm_s16le','-ar',str(RATE),'-ac','2','-f','nut','pipe:1'],
            stdin=sys.stdin.buffer, stdout=subprocess.PIPE, creationflags=window_flags())
        items = queue.Queue(maxsize=48)
        threading.Thread(target=decode,args=(source.stdout,items),daemon=True).start()
        play(items, device, renderer, window, '--muted' in sys.argv[1:],view)
        if view and view.data[3]:
            return
        if source.wait(timeout=5):
            raise RuntimeError('Input decoder failed')
    finally:
        if source and source.poll() is None:
            source.kill()
            source.wait()
        if device:
            s.SDL_CloseAudioDevice(device)
        s.SDL_Quit()


if __name__ == '__main__':
    main()
