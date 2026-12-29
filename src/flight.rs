//! Diagnostic counters and append-only local records. No network or playback mutation.
use serde_json::{json, Value};
use std::{env, fs::{self, File, OpenOptions}, io::{self, Write}, os::unix::fs::{DirBuilderExt, OpenOptionsExt}, path::PathBuf, time::{SystemTime, UNIX_EPOCH}};

pub fn epoch() -> u64 { SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs() }

#[derive(Default, Debug)]
pub struct Stall {
    seen_progress: bool,
    last: Option<(f64, f64)>, // monotonic seconds, playback position
    still_since: Option<f64>,
    active_since: Option<f64>,
    pub count: u64,
    total: f64,
}
impl Stall {
    // Only intervals with valid MPV telemetry are counted. Explicit pause, seeking,
    // EOF, startup and gaps in polling are not classified as playback stalls.
    pub fn observe(&mut self, now: f64, v: &Value) -> Option<String> {
        let pos = v["time-pos"].as_f64();
        let buffering = v["paused-for-cache"] == true;
        let excluded = pos.is_none() || v["pause"].as_bool().is_none()
            || v["eof-reached"] == true || v["pause"] == true || v["seeking"] == true;
        let previous = self.last;
        self.last = if excluded {None} else {pos.map(|p|(now,p))};
        if excluded || previous.map(|(t,_)| now-t>3.5).unwrap_or(true) {
            self.still_since=None;
            return self.finish(now.min(previous.map(|(t,_)|t).unwrap_or(now)), "observation ended");
        }
        let (last_time,last_pos)=previous.unwrap();
        let moved=(pos.unwrap()-last_pos).abs()>0.05;
        if moved && !buffering {
            self.seen_progress=true;
            self.still_since=None;
            return self.finish(now,"playback position resumed");
        }
        if !self.seen_progress {return None;}
        let since=*self.still_since.get_or_insert(last_time);
        if now-since>=3.0 && self.active_since.is_none() {
            self.active_since=Some(since); self.count+=1;
            return Some(if buffering {"Playback stall suspected: rebuffering after playback began".into()}
              else {"Playback stall suspected: playback position unchanged for at least 3 seconds".into()});
        }
        None
    }
    pub fn finish(&mut self,now:f64,reason:&str)->Option<String>{
        self.still_since=None;
        self.active_since.take().map(|since| {
            let duration=(now-since).max(0.0);self.total+=duration;
            format!("Playback stall observation ended ({reason}); estimated {duration:.1}s")
        })
    }
    // Closing the session or losing telemetry must not extend a measured stall
    // into an interval where no playback observations were available.
    pub fn finish_observed(&mut self, reason:&str)->Option<String> {
        let end=self.last.map(|(t,_)|t).unwrap_or(0.0);
        self.finish(end,reason)
    }
    pub fn has_played(&self)->bool {self.seen_progress}
    pub fn active(&self)->bool {self.active_since.is_some()}
    pub fn total(&self,now:f64)->f64 {self.total+self.active_since.map(|t|(now-t).max(0.0)).unwrap_or(0.0)}
}

pub struct Recorder {
    pub events_path: PathBuf,
    pub csv_path: PathBuf,
    events: File,
    csv: File,
    pub error: Option<String>,
}
impl Recorder {
    pub fn new(tag:&str)->io::Result<Self> {
        let root=env::var_os("XDG_STATE_HOME").filter(|p|!p.is_empty()).map(PathBuf::from)
            .or_else(||env::var_os("HOME").map(|p|PathBuf::from(p).join(".local/state")))
            .ok_or_else(||io::Error::new(io::ErrorKind::NotFound,"No local state directory"))?
            .join("live-stream-control").join("sessions");
        fs::DirBuilder::new().recursive(true).mode(0o700).create(&root)?;
        let prefix=format!("{}-{}",epoch(),tag);
        let events_path=root.join(format!("{prefix}-events.jsonl"));
        let csv_path=root.join(format!("{prefix}-telemetry.csv"));
        let open=|p:&PathBuf| OpenOptions::new().write(true).create_new(true).mode(0o600).open(p);
        let events=open(&events_path)?;
        let mut csv=open(&csv_path)?;
        csv.write_all(b"unix_time_utc,session,elapsed_s,player,downloader,cache_s,position_s,cache_speed_Bps,decoder_drops,output_drops,avsync_s,width,height,fps,missing_segments,stall_count,stall_total_s,stall_active,active_ipv4_interface,links_json,recovery_state,mpv_recovery_threshold_s,timestamp_jumps,last_jump_s,av_peak_abs_s,av_deviation_active,av_last_recovery_s,peak_active_rtt_ms,observed_advancing_pct,last_gap_elapsed_s,last_outage_elapsed_s,seeking,manual_pause,paused_for_cache,eof_reached\n")?;
        Ok(Self{events_path,csv_path,events,csv,error:None})
    }
    pub fn event(&mut self,v:&Value) {
        if let Err(e)=writeln!(self.events,"{}",v) {self.error=Some(format!("Event recording failed: {e}"));}
    }
    pub fn sample(&mut self,values:&[String]) {
        if let Err(e)=writeln!(self.csv,"{}",values.iter().map(|s|csv_field(s)).collect::<Vec<_>>().join(",")) {
            self.error=Some(format!("Telemetry recording failed: {e}"));
        }
    }
    pub fn sync(&mut self) {
        if let Err(e)=self.events.sync_data().and_then(|_|self.csv.sync_data()) {
            self.error=Some(format!("Recording sync failed: {e}"));
        }
    }
    pub fn info(&self)->Value {
        json!({"events":self.events_path.to_string_lossy(),"csv":self.csv_path.to_string_lossy(),"error":self.error})
    }
}
pub fn csv_field(s:&str)->String {format!("\"{}\"",s.replace('"',"\"\""))}
pub fn field(v:&Value)->String {
    match v {Value::Null=>String::new(),Value::String(s)=>s.clone(),_=>v.to_string()}
}

#[cfg(test)]
mod tests {
    use super::*;
    fn p(n:f64)->Value {json!({"time-pos":n,"pause":false,"paused-for-cache":false,"eof-reached":false,"seeking":false})}
    #[test] fn initial_buffer_and_manual_pause_excluded() {
        let mut s=Stall::default();
        let mut v=p(0.0);v["paused-for-cache"]=true.into();
        for t in 0..10 {assert!(s.observe(t as f64,&v).is_none());}
        assert_eq!(s.count,0);
        s.observe(10.0,&p(1.0));s.observe(11.0,&p(2.0));
        v=p(2.0);v["pause"]=true.into();for t in 12..20{s.observe(t as f64,&v);}
        assert_eq!(s.count,0);
    }
    #[test] fn stalled_position_detected_once_and_recovery_counted() {
        let mut s=Stall::default();
        s.observe(0.0,&p(0.0));s.observe(1.0,&p(1.0));
        for t in 2..=6{s.observe(t as f64,&p(1.0));}
        assert!(s.active());assert_eq!(s.count,1);
        s.observe(7.0,&p(2.0));assert!(!s.active());assert_eq!(s.total(7.0),6.0);
    }
    #[test] fn unknown_telemetry_closes_without_overcounting() {
        let mut s=Stall::default();s.observe(0.0,&p(0.0));s.observe(1.0,&p(1.0));
        for t in 2..=4{s.observe(t as f64,&p(1.0));}
        assert!(s.active());s.observe(15.0,&Value::Null);assert!(!s.active());assert_eq!(s.total(15.0),3.0);
    }
    #[test] fn csv_quotes() {assert_eq!(csv_field("a,b\"c"),"\"a,b\"\"c\"");}
}
