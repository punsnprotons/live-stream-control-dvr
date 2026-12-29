"""Audible comparator for CNA. Open only after the switched run is finished."""
import json,sys,time,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
trial=json.loads(Path(sys.argv[1]).read_text())
events=trial['events']
dvr=[e for e in events if e['event']=='dvr']
# Public CNA currently carries five-second segments. Sequence time is only
# a coarse locator. Test evidence requires actual audio correlation.
exact=trial.get('video')=='-PWMxjBgr0k' and 'boundary' in trial
target=trial['boundary']*5-60 if exact else int(dvr[0]['yt']-45)
length=195 if exact else 146
stop=threading.Event()
page="""<!doctype html><html><head><meta charset=utf-8><title>Reference • uninterrupted DVR</title>
<style>body{background:#071829;color:#eef5ff;font:18px system-ui}iframe{width:92vw;height:72vh;border:0}button{padding:12px}</style></head><body>
<h2>CNA · independent replay</h2><div id="player"></div><button id="start" disabled>Play reference with sound</button><span id="clock"></span>
<script>
const play=document.getElementById('start'), pos=document.getElementById('clock');let p,going=false;const target=POINT;
window.onYouTubeIframeAPIReady=()=>{p=new YT.Player('player',{videoId:'-PWMxjBgr0k',playerVars:{playsinline:1,controls:1,origin:location.origin,start:target},events:{onReady:e=>{play.disabled=false}}})};
play.onclick=()=>{p.unMute();p.seekTo(target,true);p.playVideo();going=true;play.disabled=true};
setInterval(()=>{if(!going)return;const t=p.getCurrentTime();pos.textContent=' Target '+target+' · Player '+t.toFixed(2)+' · '+(p.isMuted()?'muted':'sound')+' · '+p.getPlayerState();
if(t>target+SPAN&&t<target+SPAN+10){p.pauseVideo();going=false}},250);
</script><script src="https://www.youtube.com/iframe_api"></script></body></html>""".replace('POINT',str(target)).replace('SPAN',str(length))
class Ref(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/' or self.headers.get('Host')!='127.0.0.1:18789':
            self.send_error(404);return
        self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(page.encode())
    def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',18789),Ref)
server.timeout=1
print('Reference player',target,flush=True)
end=time.time()+320
while time.time()<end and not Path(sys.argv[1]+'.done').exists():server.handle_request()
server.server_close()
