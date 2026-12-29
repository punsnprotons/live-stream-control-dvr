"""Manual integration check. Run using the packaged Python from the Resources directory."""
import os, socket, sys, tempfile, time
from pathlib import Path
base=Path.cwd()
sys.path.insert(0,str(base/'app/desktop'))
os.environ.update(SDL_AUDIODRIVER='dummy',LSC_MEDIA=str(base/'media'),DVR_HIDDEN_TEST='1',QT_QPA_PLATFORM='offscreen',PYTHONDONTWRITEBYTECODE='1')
from app import QApplication,Window,Room,certifi
os.environ['SSL_CERT_FILE']=certifi.where()
app=QApplication([])
app.setStyle('Fusion')
dest=Path(sys.argv[1])
dest.mkdir(exist_ok=True,parents=True)
listeners=[socket.socket() for _ in range(3)]
for listener in listeners:
    listener.bind(('127.0.0.1',0))
ports=[listener.getsockname()[1] for listener in listeners]
for listener in listeners:
    listener.close()
windows=[]
def wait_until(test,timeout):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        app.processEvents()
        if test():
            return
        time.sleep(.05)
    raise TimeoutError('Check the last phase and local network permission')

def factory(root,ip,prefix):
    return Room(root,ip,prefix,port=ports[int(root.name)],targets=[(ip,p) for p in ports])
def save(w,name):
    w.sync()
    app.processEvents()
    w.grab().save(str(dest/(name+'.png')))
with tempfile.TemporaryDirectory() as home:
    try:
        for i in range(3):
            w=Window(Path(home)/str(i),interfaces=lambda:{'127.0.0.1':(8,'Loopback')},factory=factory)
            windows.append(w)
            w.show()
        a=windows[0]
        a.host.click()
        wait_until(lambda:all(w.pair.isEnabled() and len(w.candidate)==3 for w in windows),12)
        assert len(set(w.code.text() for w in windows))==1
        save(a,'pair')
        for w in windows:
            w.pair.click()
        wait_until(lambda:a.link.isVisible() and len(a.room.peers)==2,12)
        save(a,'empty')
        save(windows[1],'backup')
        a.link.setText('https://www.youtube.com/watch?v=-PWMxjBgr0k')
        wait_until(lambda:a.start.isEnabled(),12)
        assert all(not w.link.text() for w in windows[1:])
        save(a,'ready')
        a.delay.setValue(5)
        a.start.click()
        start=time.monotonic()
        wait_until(lambda:all(w.room.config for w in windows),75)
        assert all(w.room.config==a.room.config for w in windows)
        print('One link, all sessions matched', [w.room.mesh.role for w in windows],flush=True)
        while time.monotonic()-start<430:
            until=time.monotonic()+5
            wait_until(lambda:time.monotonic()>=until,15)
            reports=[]
            for w in windows:
                state=w.room.state
                out=state.get('native_output',{})
                reports.append([w.room.mesh.role,state.get('phase'),state.get('reserve'),len(state.get('matched_peers',[])),out.get('seconds'),out.get('muted'),state.get('issue','')[:45]])
                if not w.room.job:
                    raise RuntimeError(w.room.notice)
            print(round(time.monotonic()-start),reports,flush=True)
            if all(t[3]==2 and not t[4] for t in reports) and not (dest/'buffering.png').exists():
                assert a.showvideo.isEnabled() and a.full.isEnabled()
                assert all(w.room.state['native_output']['phase']=='prepared' for w in windows)
                save(a,'buffering')
            if all(t[4] and t[4]>=10 and t[5]==(t[0]!='A') and t[3]==2 for t in reports):
                assert all(w.monitor.image is not None for w in windows)
                save(a,'playing')
                print('PASS: A sound on via dummy device, B and C muted, three inline videos',flush=True)
                a.sound.click()
                wait_until(lambda:a.room.state['native_output']['muted'],4)
                a.sound.click()
                wait_until(lambda:not a.room.state['native_output']['muted'],4)
                print('PASS: mute and unmute from control window',flush=True)
                break
        else:
            raise TimeoutError('Missing playback')
        a.room.stop()
        wait_until(lambda:all(w.room.job is None for w in windows),18)
        print('PASS: group stop',flush=True)
    finally:
        for w in windows:
            if w.room:w.room.close()
