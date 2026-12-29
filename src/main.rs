mod flight;
mod diagnostics;
use diagnostics::Diagnostics;
use flight::{Recorder, Stall, epoch, field};
use serde::Deserialize;
use serde_json::{json, Value};
use std::{
    collections::VecDeque,
    env, fs,
    io::{self, BufRead, BufReader, Read, Write},
    os::unix::{fs::DirBuilderExt, net::UnixStream},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{atomic::{AtomicBool, Ordering}, Arc, Mutex},
    thread,
    time::{Duration, Instant},
};
use tiny_http::{Header, Method, Request, Response, Server, StatusCode};

const ADDRESS: &str = "127.0.0.1:8765";
const PAGE: &str = include_str!("dashboard.html");
type Shared = Arc<Mutex<State>>;

#[derive(Clone, Debug, Deserialize)]
struct Settings {
    url: String,
    quality: String,
    buffer: u32,
    threads: u32,
    #[serde(default = "default_recovery")]
    recovery: u32, // 0 retains the original threshold
    fullscreen: bool,
    #[serde(default)]
    screen: String,
}

fn default_recovery()->u32 {10}

struct State {
    generation: u64,
    stream: Option<Child>,
    player: Option<Child>,
    socket: Option<PathBuf>,
    settings: Option<Settings>,
    stream_status: String,
    player_status: String,
    telemetry: Value,
    network: Value,
    last_route: String,
    missing: u64,
    warnings: u64,
    events: VecDeque<Value>,
    recorder: Recorder,
    session: u64,
    started: Option<Instant>,
    elapsed: f64,
    stall: Stall,
    history: VecDeque<Value>,
    last_sync: Instant,
    low_level: u8,
    recovery_state: String,
    diagnostics: Diagnostics,
    last_gap: Option<f64>,
    last_outage: Option<f64>,
}
impl State {
    fn new(recorder: Recorder) -> Self {
        Self {
            generation: 0, stream: None, player: None, socket: None,
            settings: None, stream_status: "Idle".into(), player_status: "Idle".into(),
            telemetry: Value::Null, network: Value::Null, last_route: String::new(),
            missing: 0, warnings: 0, events: VecDeque::new(),
            recorder, session: 0, started: None, elapsed: 0.0, stall: Stall::default(),
            history: VecDeque::new(), last_sync: Instant::now(), low_level: 0,
            recovery_state:"Idle".into(), diagnostics:Diagnostics::default(), last_gap:None,last_outage:None,
        }
    }
    fn event(&mut self, kind: &str, message: &str) {
        let stamp = epoch();
        let event=json!({"time":stamp,"session":self.session,"kind":kind,"message":redact(message)});
        self.recorder.event(&event);
        self.events.push_back(event);
        while self.events.len() > 500 { self.events.pop_front(); }
    }
    fn uptime(&self)->f64 {self.started.map(|t|t.elapsed().as_secs_f64()).unwrap_or(self.elapsed)}
    fn finish_session(&mut self) {
        if self.started.is_some() {
            self.elapsed=self.uptime();
            if let Some(message)=self.stall.finish_observed("session ended") {self.event("warning",&message);}
            self.started=None;
            self.low_level=0;
            self.event("info",&format!("Session summary: {:.1}s elapsed, {} reported missing segments, {} suspected stalls, {:.1}s observed stall duration",
                self.elapsed,self.missing,self.stall.count,self.stall.total(self.elapsed)));
            self.event("info",&format!("Diagnostics summary: {} timestamp jumps; peak absolute A/V deviation {:?}s; latest measured A/V recovery {:?}s; peak active-route probe {:?}ms; observed advancing interval percentage {:?}",
                self.diagnostics.jumps,self.diagnostics.av_peak,self.diagnostics.av_last_recovery,self.diagnostics.peak_latency,self.diagnostics.availability()));
            self.recorder.sync();
        }
    }
    fn correlation(&self, elapsed:f64)->String {
        let gap=self.last_gap.map(|t|format!("{:.1}s ago",elapsed-t)).unwrap_or("none observed in session".into());
        let outage=self.last_outage.map(|t|format!("{:.1}s ago",elapsed-t)).unwrap_or("none observed in session".into());
        format!("Last reported gap: {gap}; last observed no-IPv4-route transition: {outage}. Temporal correlation only.")
    }
    fn record(&mut self, v:Value) {
        let elapsed=self.uptime();
        if let Some(message)=self.stall.observe(elapsed,&v) {
            let began=self.stall.active();
            self.event("warning",&message);
            if began {let context=self.correlation(elapsed);self.event("info",&context);}
        }
        let events=self.diagnostics.observe(elapsed,&v,self.stall.has_played());
        for (kind,message) in events {
            self.event(kind,&message);
            if kind=="jump" {let context=self.correlation(elapsed);self.event("info",&context);}
        }
        let cache=v["demuxer-cache-duration"].as_f64();
        // Only warn for depletion after playback has been observed, not the initial fill.
        let seen=self.stall.has_played();
        let low=if seen && self.player_status!="Paused" && self.player_status!="End of input" {
            cache.map(|c|if c<30.0 {2} else if c<60.0 {1} else {0}).unwrap_or(self.low_level)
        } else {0};
        if low!=self.low_level && cache.is_some() {
            if low>0 {self.event("warning",&format!("{} buffer: {:.1}s",if low==2 {"Critical"}else{"Low"},cache.unwrap()));}
            else if self.low_level>0 {self.event("info","Buffer recovered above warning threshold");}
            self.low_level=low;
        }
        let stamp=epoch();
        self.history.push_back(json!({"time":stamp,"cache":cache,"player":self.player_status,"route":self.last_route,"stall":self.stall.active(),"missing":self.missing}));
        while self.history.len()>650 {self.history.pop_front();}
        let values=vec![stamp.to_string(),self.session.to_string(),format!("{elapsed:.3}"),self.player_status.clone(),self.stream_status.clone(),
            field(&v["demuxer-cache-duration"]),field(&v["time-pos"]),field(&v["cache-speed"]),field(&v["decoder-frame-drop-count"]),field(&v["frame-drop-count"]),
            field(&v["avsync"]),field(&v["width"]),field(&v["height"]),field(&v["estimated-vf-fps"]),self.missing.to_string(),self.stall.count.to_string(),
            format!("{:.3}",self.stall.total(elapsed)),self.stall.active().to_string(),self.last_route.clone(),self.network["links"].to_string(),
            self.recovery_state.clone(),field(&v["cache-pause-wait"]),self.diagnostics.jumps.to_string(),field(&json!(self.diagnostics.last_jump)),
            field(&json!(self.diagnostics.av_peak)),self.diagnostics.av_active().to_string(),field(&json!(self.diagnostics.av_last_recovery)),
            field(&json!(self.diagnostics.peak_latency)),field(&json!(self.diagnostics.availability())),field(&json!(self.last_gap)),
            field(&json!(self.last_outage)),field(&v["seeking"]),field(&v["pause"]),field(&v["paused-for-cache"]),field(&v["eof-reached"])];
        self.recorder.sample(&values);
        if self.last_sync.elapsed()>=Duration::from_secs(30) {self.recorder.sync();self.last_sync=Instant::now();}
        self.telemetry=v;
    }
    fn snapshot(&self) -> Value {
        json!({
            "stream":self.stream_status, "player":self.player_status,
            "active":self.player.is_some() || self.stream.is_some(),
            "telemetry":self.telemetry, "network":self.network, "missing":self.missing,
            "warnings":self.warnings, "events":self.events,
            "session":self.session, "uptime":self.uptime(), "history":self.history,
            "stall_count":self.stall.count, "stall_seconds":self.stall.total(self.uptime()),
            "stall_active":self.stall.active(), "low_level":self.low_level,
            "recording":self.recorder.info(),
            "recovery":self.settings.as_ref().map(|s|s.recovery), "recovery_state":self.recovery_state,
            "jumps":self.diagnostics.jumps,"last_jump":self.diagnostics.last_jump,"av_peak":self.diagnostics.av_peak,
            "av_active":self.diagnostics.av_active(),"av_recovery":self.diagnostics.av_last_recovery,
            "peak_latency":self.diagnostics.peak_latency,"availability":self.diagnostics.availability(),
            "last_gap":self.last_gap,"last_outage":self.last_outage,
            "target":self.settings.as_ref().map(|s|s.buffer),
            "quality":self.settings.as_ref().map(|s|s.quality.clone()),
        })
    }
}
fn redact(s: &str) -> String {
    // Signed video URLs can include IPs and credentials. Never expose them in logs.
    s.split_whitespace().map(|w| {
        if w.contains("https://") || w.contains("http://") || w.contains("googlevideo.com/") {
            "[URL redacted]".to_owned()
        } else { w.to_owned() }
    }).collect::<Vec<_>>().join(" ").chars().take(500).collect()
}
fn gap_count(s: &str) -> Option<u64> {
    s.split("Sequence gap of ").nth(1)?.split_whitespace().next()?.parse().ok()
}
fn valid(s: &Settings) -> bool {
    let url = &s.url;
    (url.starts_with("https://www.youtube.com/") || url.starts_with("https://youtube.com/") || url.starts_with("https://youtu.be/"))
        && url.len() <= 2048 && !url.chars().any(|c| c.is_control() || c.is_whitespace())
        && ["720p","720p60","1080p","1080p60","best"].contains(&s.quality.as_str())
        && [0,5,10].contains(&s.recovery) && (60..=300).contains(&s.buffer) && (1..=10).contains(&s.threads)
        && s.screen.len()<=64 && s.screen.chars().all(|c|c.is_ascii_alphanumeric() || "-_. ".contains(c))
}
fn streamlink() -> PathBuf {
    let candidate = env::var_os("HOME").map(|h| PathBuf::from(h).join(".local/bin/streamlink"));
    candidate.filter(|p| p.is_file()).unwrap_or_else(|| PathBuf::from("streamlink"))
}
fn terminate(child: &mut Option<Child>) {
    if let Some(mut ch) = child.take() { let _ = ch.kill(); let _ = ch.wait(); }
}
fn stop(s: &mut State) {
    s.finish_session();
    s.generation += 1;
    terminate(&mut s.stream);
    terminate(&mut s.player);
    if let Some(path) = s.socket.take() { let _ = fs::remove_file(path); }
    s.player_status = "Idle".into();
    s.stream_status = "Idle".into();
    s.telemetry = Value::Null;
    s.recovery_state="Idle".into();
    s.event("info","Session stopped by operator");
}
fn read_log<R: Read + Send + 'static>(reader: R, shared: Shared, generation: u64, source: &'static str) {
    thread::spawn(move || {
        for line in BufReader::new(reader).lines().map_while(Result::ok) {
            let mut state = shared.lock().unwrap();
            if state.generation != generation { break; }
            let gap = if source == "Streamlink" { gap_count(&line) } else { None };
            if let Some(n) = gap { state.missing = state.missing.saturating_add(n); state.last_gap=Some(state.uptime()); }
            let low = line.to_ascii_lowercase();
            let warning = gap.is_some() || low.contains("[warning]") || low.contains("[error]") || low.contains("error:") || low.contains("failed");
            if warning { state.warnings += 1; }
            state.event(if warning {"warning"} else {"info"}, &format!("{source}: {line}"));
        }
    });
}
fn start(shared: &Shared, settings: Settings, dir: &Path) -> Result<(), String> {
    if !valid(&settings) { return Err("Invalid URL, resolution, buffer or thread count.".into()); }
    let mut s = shared.lock().unwrap();
    if s.stream.is_some() || s.player.is_some() { return Err("Stop the current session first.".into()); }
    s.generation += 1;
    let gen = s.generation;
    let socket = dir.join(format!("mpv-{gen}.sock"));
    let mut sl = Command::new(streamlink())
        .args(["--stdout","--loglevel","info","--stream-segment-threads",&settings.threads.to_string(),
        "--stream-timeout","600","--stream-segment-attempts","20","--stream-segment-timeout","15",
        "--hls-playlist-reload-attempts","30","--stream-segmented-queue-deadline","0",
        &settings.url,&settings.quality])
        .stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped())
        .spawn().map_err(|e|format!("Unable to start Streamlink: {e}"))?;
    let pipe = sl.stdout.take().expect("piped stdout");
    let mut mp = Command::new("mpv");
    mp.args(["--cache=yes","--cache-on-disk=no","--demuxer-max-bytes=1024MiB","--demuxer-max-back-bytes=0",
        "--cache-pause=yes","--cache-pause-initial=yes","--keep-open=yes","--force-window=yes",
        "--no-terminal","--title=Live Stream Output"])
        .arg(format!("--cache-secs={}",settings.buffer+30))
        .arg(format!("--cache-pause-wait={}",settings.buffer))
        .arg(format!("--input-ipc-server={}",socket.display()));
    if settings.fullscreen {
        mp.arg("--fullscreen");
        if !settings.screen.trim().is_empty() {mp.arg(format!("--fs-screen-name={}",settings.screen.trim()));}
    }
    let result = mp.arg("-").stdin(Stdio::from(pipe)).stdout(Stdio::null()).stderr(Stdio::piped()).spawn();
    let mut player = match result {
        Ok(p)=>p, Err(e)=>{let _=sl.kill();let _=sl.wait();return Err(format!("Unable to start MPV: {e}"));}
    };
    let sl_log=sl.stderr.take(); let mp_log=player.stderr.take();
    s.stream=Some(sl); s.player=Some(player); s.socket=Some(socket); s.settings=Some(settings.clone());
    s.session+=1;s.started=Some(Instant::now());s.elapsed=0.0;s.history.clear();s.stall=Stall::default();s.low_level=0;
    s.recovery_state=(if settings.recovery==0 {"Legacy (initial threshold retained)"} else {"Waiting for initial playback"}).into();
    s.diagnostics=Diagnostics::default(); s.last_gap=None;s.last_outage=None;
    s.missing=0;s.warnings=0;s.telemetry=Value::Null;s.stream_status="Running".into();s.player_status="Starting".into();
    s.event("info",&format!("Session started: {}, {} seconds, {} threads, recovery {}s (0 = legacy)",settings.quality,settings.buffer,settings.threads,settings.recovery));
    drop(s);
    if let Some(log)=sl_log {read_log(log,shared.clone(),gen,"Streamlink");}
    if let Some(log)=mp_log {read_log(log,shared.clone(),gen,"MPV");}
    Ok(())
}
fn query_mpv(path: &Path) -> io::Result<Value> {
    // A private Unix domain socket only; no arbitrary HTTP IPC command API.
    let mut sock=UnixStream::connect(path)?;
    sock.set_read_timeout(Some(Duration::from_millis(450)))?;
    sock.set_write_timeout(Some(Duration::from_millis(450)))?;
    let props=["demuxer-cache-duration","paused-for-cache","pause","frame-drop-count","decoder-frame-drop-count",
        "avsync","width","height","estimated-vf-fps","time-pos","eof-reached","cache-speed","seeking","display-names","cache-pause-wait","speed"];
    for (i,p) in props.iter().enumerate() {
        writeln!(sock,"{}",json!({"command":["get_property",p],"request_id":i+1}))?;
    }
    let mut out=serde_json::Map::new();
    let mut reader=BufReader::new(sock);
    let mut received=0;
    while received<props.len() {
        let mut line=String::new();
        match reader.read_line(&mut line) { Ok(0)|Err(_)=>break, Ok(_)=>{} }
        if let Ok(v)=serde_json::from_str::<Value>(&line) {
            if let Some(id)=v["request_id"].as_u64() {
                if id>0 && id<=props.len() as u64 {
                    let key=props[id as usize-1];
                    if !out.contains_key(key) {
                        out.insert(key.into(),v.get("data").cloned().unwrap_or(Value::Null));
                        received+=1;
                    }
                }
            }
        }
    }
    if received==0 {return Err(io::Error::new(io::ErrorKind::TimedOut,"No IPC response"));}
    Ok(Value::Object(out))
}
// Runtime threshold change only after observed playback. Never force play or seek.
fn set_recovery(path:&Path,seconds:u32)->io::Result<f64> {
    let socket=UnixStream::connect(path)?;
    socket.set_read_timeout(Some(Duration::from_millis(450)))?;
    socket.set_write_timeout(Some(Duration::from_millis(450)))?;
    let mut reader=BufReader::new(socket);
    let commands=[json!({"command":["set_property","cache-pause-wait",seconds],"request_id":91}),
        json!({"command":["get_property","cache-pause-wait"],"request_id":92})];
    let deadline=Instant::now()+Duration::from_secs(2);
    for (idx,command) in commands.iter().enumerate() {
        writeln!(reader.get_mut(),"{}",command)?;
        loop {
            if Instant::now()>=deadline {return Err(io::Error::new(io::ErrorKind::TimedOut,"Recovery IPC deadline"));}
            let mut line=String::new();
            if reader.read_line(&mut line)?==0 {return Err(io::Error::new(io::ErrorKind::UnexpectedEof,"MPV closed IPC"));}
            if let Ok(v)=serde_json::from_str::<Value>(&line) {
                if v["request_id"].as_u64()!=Some(91+idx as u64) {continue;}
                if v["error"]!="success" {return Err(io::Error::new(io::ErrorKind::Other,format!("MPV rejected threshold command: {}",v["error"])));}
                if idx==1 {
                    let actual=v["data"].as_f64().ok_or_else(||io::Error::new(io::ErrorKind::InvalidData,"No numeric threshold readback"))?;
                    if (actual-seconds as f64).abs()>0.01 {return Err(io::Error::new(io::ErrorKind::InvalidData,format!("MPV reports {actual}s, expected {seconds}s")));}
                    return Ok(actual);
                }
                break;
            }
        }
    }
    Err(io::Error::new(io::ErrorKind::Other,"No verified threshold"))
}
fn output(program:&str,args:&[&str])->String {
    Command::new(program).args(args).output().ok().filter(|o|o.status.success()).map(|o|String::from_utf8_lossy(&o.stdout).trim().to_owned()).unwrap_or_default()
}
fn network() -> Value {
    let route=output("ip",&["-4","route","get","1.1.1.1"]);
    let active=route.split_whitespace().skip_while(|w|*w!="dev").nth(1).unwrap_or("").to_owned();
    let rows=output("nmcli",&["-t","-f","DEVICE,TYPE,STATE","device","status"]);
    let mut links=Vec::new();
    for line in rows.lines() {
        let parts:Vec<_>=line.split(':').collect();
        if parts.len()<3 || !["ethernet","wifi"].contains(&parts[1]) {continue;}
        let name=parts[0];
        let connected=parts[2].starts_with("connected");
        // Read-only interface-bound ICMP probe. Not a bandwidth or YouTube health test.
        let probe=if connected {output("ping",&["-4","-I",name,"-c","1","-W","1","1.1.1.1"])} else {String::new()};
        let latency=probe.split("time=").nth(1).and_then(|p|p.split_whitespace().next()).and_then(|n|n.parse::<f64>().ok());
        links.push(json!({"name":name,"kind":parts[1],"state":parts[2],"active":name==active,"latency":latency}));
    }
    json!({"route":route,"active":active,"links":links})
}
fn poll_processes(s:&mut State) {
    if let Some(exit)=s.stream.as_mut().and_then(|c|c.try_wait().ok().flatten()) {
        s.stream.take();s.stream_status=format!("Ended ({exit})");
        s.event("warning","Streamlink ended. MPV may still have buffered video.");
    }
    if let Some(exit)=s.player.as_mut().and_then(|c|c.try_wait().ok().flatten()) {
        s.player.take();s.player_status=format!("Ended ({exit})");s.telemetry=Value::Null;
        if s.stream.is_some() {terminate(&mut s.stream);s.stream_status="Stopped after MPV exit".into();}
        if let Some(path)=s.socket.take(){let _=fs::remove_file(path);}
        s.event("warning","MPV exited.");
        s.finish_session();
    }
}
fn monitors(shared: Shared, quitting: Arc<AtomicBool>) {
    let p=shared.clone();let q=quitting.clone();
    thread::spawn(move||while !q.load(Ordering::Relaxed) {
        let (gen,path)= {let mut s=p.lock().unwrap();poll_processes(&mut s);(s.generation,s.socket.clone())};
        if let Some(path)=path {
            let value=query_mpv(&path);
            let mut s=p.lock().unwrap();
            if s.generation==gen && s.player.is_some() {
                match value {
                    Ok(v)=>{
                        let status=if v["eof-reached"]==true {"End of input"} else if v["paused-for-cache"]==true {"Buffering"} else if v["pause"]==true {"Paused"} else if v["time-pos"].is_number() {"Playing"} else {"Starting"};
                        if s.player_status!=status {s.event("info",&format!("MPV state: {status}"));s.player_status=status.into();}
                        if s.recovery_state=="Verified" {
                            let desired=s.settings.as_ref().map(|c|c.recovery).unwrap_or(0) as f64;
                            if let Some(actual)=v["cache-pause-wait"].as_f64() {
                                if (actual-desired).abs()>0.01 {
                                    s.recovery_state="Unverified — MPV threshold changed".into();
                                    s.event("warning",&format!("MPV now reports {actual}s recovery threshold (expected {desired}s)"));
                                }
                            }
                        }
                        s.record(v);
                        if status=="Playing" && s.stall.has_played() && s.recovery_state=="Waiting for initial playback" {
                            let seconds=s.settings.as_ref().map(|c|c.recovery).unwrap_or(0);
                            if seconds>0 {
                                match set_recovery(&path,seconds) {
                                    Ok(actual)=>{s.recovery_state="Verified".into();s.telemetry["cache-pause-wait"]=json!(actual);
                                        s.event("info",&format!("Initial playback observed; recovery threshold set and read back as {actual}s"));}
                                    Err(e)=>{s.recovery_state="Unverified — check observed MPV value".into();
                                        s.event("warning",&format!("Recovery threshold could not be verified: {e}. No forced resume; use legacy mode if needed."));}
                                }
                            }
                        }
                    }
                    Err(_) => {if s.player_status!="Awaiting telemetry" {s.event("warning","MPV telemetry unavailable");s.player_status="Awaiting telemetry".into();}s.record(Value::Null);}
                }
            }
        }
        thread::sleep(Duration::from_secs(1));
    });
    thread::spawn(move||while !quitting.load(Ordering::Relaxed) {
        let net=network();let active=net["active"].as_str().unwrap_or("").to_owned();
        let mut s=shared.lock().unwrap();
        if active!=s.last_route {
            let name=if active.is_empty() {"No IPv4 route"} else {active.as_str()};
            s.event("network",&format!("IPv4 route: {name}"));
            if active.is_empty() && s.started.is_some(){s.last_outage=Some(s.uptime());}
            s.last_route=active;
        }
        if s.started.is_some() {s.diagnostics.latency(&net);}
        s.network=net; drop(s);
        thread::sleep(Duration::from_secs(3));
    });
}
fn header(name:&str,value:&str)->Header {Header::from_bytes(name.as_bytes(),value.as_bytes()).unwrap()}
fn respond(req:Request,code:u16,mime:&str,body:String) {
    let resp=Response::from_string(body).with_status_code(StatusCode(code))
        .with_header(header("Content-Type",mime)).with_header(header("Cache-Control","no-store"))
        .with_header(header("X-Content-Type-Options","nosniff"))
        .with_header(header("X-Frame-Options","DENY"))
        .with_header(header("Referrer-Policy","no-referrer"))
        .with_header(header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"));
    let _=req.respond(resp);
}
fn handle(mut req:Request,shared:&Shared,dir:&Path,token:&str) {
    let host=req.headers().iter().find(|h|h.field.equiv("Host")).map(|h|h.value.as_str()).unwrap_or("");
    if host!=ADDRESS {respond(req,403,"text/plain","Invalid Host".into());return;}
    let route=req.url().to_owned();let method=req.method().clone();
    if method==Method::Get && route=="/" {
        respond(req,200,"text/html; charset=utf-8",PAGE.replace("__LOCAL_TOKEN__",token));return;
    }
    let authorized=req.headers().iter().any(|h|h.field.equiv("X-Local-Token") && h.value.as_str()==token);
    if !authorized {respond(req,403,"application/json",json!({"error":"Local session token required"}).to_string());return;}
    // Exports read only this controller run's known files, never a user-supplied path.
    if method==Method::Get && (route=="/api/export/events" || route=="/api/export/csv") {
        let path={let mut s=shared.lock().unwrap();s.recorder.sync();if route.ends_with("csv"){s.recorder.csv_path.clone()}else{s.recorder.events_path.clone()}};
        match fs::File::open(&path).and_then(|f|{let mut data=String::new();f.take(32*1024*1024+1).read_to_string(&mut data)?;Ok(data)}) {
            Ok(data) if data.len()<=32*1024*1024 => respond(req,200,"text/plain; charset=utf-8",data),
            Ok(_)=>respond(req,413,"text/plain","Export exceeds 32 MiB. Open the file directly from the displayed local path.".into()),
            Err(e)=>respond(req,500,"text/plain",format!("Cannot read recording: {e}")),
        }
        return;
    }
    let (status,value)=match (method,route.as_str()) {
        (Method::Get,"/api/status")=>(200,shared.lock().unwrap().snapshot()),
        (Method::Post,"/api/start")=>{
            let mut body=String::new();
            if req.as_reader().take(8193).read_to_string(&mut body).is_err() || body.len()>8192 {(400,json!({"error":"Invalid request"}))}
            else {
                match serde_json::from_str::<Settings>(&body) {
                    Ok(settings)=>match start(shared,settings,dir){Ok(())=>(200,json!({"ok":true})),Err(e)=>(400,json!({"error":e}))},
                    Err(_)=>(400,json!({"error":"Invalid settings"})),
                }
            }
        }
        (Method::Post,"/api/incident")=>{
            let mut body=String::new();
            if req.as_reader().take(2049).read_to_string(&mut body).is_err() || body.len()>2048 {(400,json!({"error":"Invalid incident"}))}
            else {
                let note=serde_json::from_str::<Value>(&body).ok().and_then(|v|v["note"].as_str().map(str::to_owned));
                match note {
                    Some(note) if !note.trim().is_empty() && note.chars().count()<=200 => {
                        let mut s=shared.lock().unwrap();
                        if s.started.is_none(){(400,json!({"error":"No active playback session"}))}
                        else {
                            let message=format!("Operator incident: {} | position={}s, buffer={}s, route={}",note.trim(),field(&s.telemetry["time-pos"]),field(&s.telemetry["demuxer-cache-duration"]),s.last_route);
                            s.event("incident",&message);s.recorder.sync();(200,json!({"ok":true}))
                        }
                    },
                    _=>(400,json!({"error":"Write a note of 1–200 characters"}))
                }
            }
        }
        (Method::Post,"/api/stop")=>{stop(&mut shared.lock().unwrap());(200,json!({"ok":true}))}
        _=>(404,json!({"error":"Not found"})),
    };
    respond(req,status,"application/json",value.to_string());
}
fn random_token()->io::Result<String>{
    let mut bytes=[0u8;24];fs::File::open("/dev/urandom")?.read_exact(&mut bytes)?;
    Ok(bytes.iter().map(|b|format!("{b:02x}")).collect())
}
fn main()->Result<(),Box<dyn std::error::Error+Send+Sync>> {
    // Explicit opt-in. Replace this process so Ctrl+C and the player lifetime
    // stay with the portable receiver. The original controller stays unchanged.
    if env::args().nth(1).as_deref() == Some("--dvr") {
        use std::os::unix::process::CommandExt;
        let entry = Path::new(env!("CARGO_MANIFEST_DIR")).join("continuity/link_pair.py");
        if !entry.is_file() {
            return Err("Run the DVR build in its original checkout with continuity/ present".into());
        }
        let error = Command::new("python3").arg(entry)
            .args(["--trio","--dvr"]).args(env::args_os().skip(2)).exec();
        return Err(error.into());
    }
    let token=random_token()?;
    let dir=env::temp_dir().join(format!("lsc-{}-{}",std::process::id(),&token[..8]));
    let server=Server::http(ADDRESS)?;
    fs::DirBuilder::new().mode(0o700).create(&dir)?;
    let recorder=Recorder::new(&token[..12])?;
    println!("Persistent telemetry: {}",recorder.csv_path.display());
    let shared=Arc::new(Mutex::new(State::new(recorder)));
    let quitting=Arc::new(AtomicBool::new(false));let q=quitting.clone();
    ctrlc::set_handler(move||{q.store(true,Ordering::Relaxed);})?;
    monitors(shared.clone(),quitting.clone());
    println!("Live Stream Control Centre: http://{ADDRESS}/");
    println!("Press Ctrl+C to stop both managed playback processes and exit.");
    while !quitting.load(Ordering::Relaxed) {
        match server.recv_timeout(Duration::from_millis(250)) {
            Ok(Some(req))=>handle(req,&shared,&dir,&token), Ok(None)=>{}, Err(e)=>{eprintln!("{e}");break;}
        }
    }
    {let mut s=shared.lock().unwrap();stop(&mut s);s.recorder.sync();}let _=fs::remove_dir_all(dir);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn gaps() {assert_eq!(gap_count("Sequence gap of 9 segments at position 123"),Some(9));assert_eq!(gap_count("ordinary"),None);}
    #[test] fn urls_redacted() {assert!(!redact("Failed https://x.googlevideo.com/path?token=secret").contains("secret"));}
    #[test] fn recovery_ipc_verified_and_mismatch() {
        use std::os::unix::net::UnixListener;
        for (returned,expected) in [(10.0,true),(300.0,false)] {
            let path=env::temp_dir().join(format!("lsc-{}-{}.sock",std::process::id(),&random_token().unwrap()[..16]));
            let server=UnixListener::bind(&path).unwrap();
            let worker=thread::spawn(move||{
                let (socket,_)=server.accept().unwrap();
                let mut reader=BufReader::new(socket);
                for id in [91,92] {
                    let mut line=String::new();reader.read_line(&mut line).unwrap();
                    let cmd:Value=serde_json::from_str(&line).unwrap();
                    assert_eq!(cmd["request_id"],json!(id));
                    if id==91 {assert_eq!(cmd["command"],json!(["set_property","cache-pause-wait",10]));}
                    else {assert_eq!(cmd["command"],json!(["get_property","cache-pause-wait"]));}
                    writeln!(reader.get_mut(),"{}",json!({"request_id":id,"error":"success","data":returned})).unwrap();
                }
            });
            assert_eq!(set_recovery(&path,10).is_ok(),expected);
            worker.join().unwrap();
            fs::remove_file(path).unwrap();
        }
    }
    #[test] fn settings_validation() {
        let mut s=Settings{url:"https://www.youtube.com/watch?v=example".into(),quality:"1080p".into(),buffer:300,threads:4,recovery:10,fullscreen:false,screen:String::new()};
        assert!(valid(&s));s.threads=0;assert!(!valid(&s));s.threads=4;s.url="https://example.org/".into();assert!(!valid(&s));
    }
}
