//! Measurements, not content verification. Consecutive valid samples only.
use serde_json::Value;

#[derive(Default)]
pub struct Diagnostics {
    last: Option<(f64, f64, bool)>,
    pub jumps: u64,
    pub last_jump: Option<f64>,
    pub av_peak: Option<f64>,
    av_since: Option<f64>,
    pub av_last_recovery: Option<f64>,
    pub peak_latency: Option<f64>,
    pub observed: f64,
    pub advancing: f64,
}
impl Diagnostics {
    pub fn av_active(&self)->bool { self.av_since.is_some() }
    pub fn availability(&self)->Option<f64> {
        (self.observed>0.0).then(||100.0*self.advancing/self.observed)
    }
    pub fn observe(&mut self, now:f64, v:&Value, started:bool)->Vec<(&'static str,String)> {
        let mut events=Vec::new();
        let buffering=v["paused-for-cache"]==true;
        let eligible=started && v["pause"]==false && v["seeking"]==false
            && v["eof-reached"]==false && v["paused-for-cache"].is_boolean();
        let current=if eligible {v["time-pos"].as_f64().map(|p|(now,p,buffering))} else {None};
        if let (Some((t,p,was_buffering)),Some((_,pos,is_buffering)))=(self.last,current) {
            let dt=now-t;
            if dt>0.0 && dt<=3.5 {
                let delta=pos-p;
                let speed=v["speed"].as_f64().unwrap_or(1.0).max(1.0);
                let jump=delta>dt*speed+3.0 || delta< -1.0;
                self.observed+=dt;
                if !was_buffering && !is_buffering && !jump && delta>0.05 {self.advancing+=dt;}
                if jump {
                    self.jumps+=1; self.last_jump=Some(delta);
                    events.push(("jump",format!("Unexpected playback timestamp jump: {p:.3}s to {pos:.3}s ({delta:+.3}s in {dt:.3}s); discontinuity suspected")));
                }
            }
        }
        let gap=self.last.map(|(t,_,_)|now-t>3.5).unwrap_or(false);
        self.last=current;
        // Buffering itself is not an A/V sync measurement. Unknown observations
        // close tracking without claiming recovery.
        let av=if eligible && !buffering {v["avsync"].as_f64().map(f64::abs)} else {None};
        if gap || av.is_none() {
            if self.av_since.take().is_some() {events.push(("warning","A/V deviation tracking interrupted; recovery not verified".into()));}
        }
        if let Some(a)=av {
            self.av_peak=Some(self.av_peak.map_or(a,|p|p.max(a)));
            if a>=0.25 && self.av_since.is_none() {
                self.av_since=Some(now);
                events.push(("warning",format!("A/V sync deviation: {a:.3}s absolute")));
            } else if a<=0.10 {
                if let Some(t)=self.av_since.take() {
                    let d=(now-t).max(0.0);self.av_last_recovery=Some(d);
                    events.push(("info",format!("A/V sync returned within 100ms after about {d:.1}s")));
                }
            }
        }
        events
    }
    pub fn latency(&mut self,net:&Value) {
        // Peak of successful active-interface ICMP probes, not YouTube latency.
        if let Some(links)=net["links"].as_array() {
            for l in links {
                if l["active"]==true {
                    if let Some(n)=l["latency"].as_f64() {self.peak_latency=Some(self.peak_latency.map_or(n,|p|p.max(n)));}
                }
            }
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    fn v(pos:f64,cache:bool,av:f64)->Value {json!({"time-pos":pos,"paused-for-cache":cache,"pause":false,"seeking":false,"eof-reached":false,"avsync":av,"speed":1.0})}
    #[test] fn reproduces_timestamp_gap_and_av_recovery(){
        let mut d=Diagnostics::default();
        d.observe(0.0,&v(384.166667,false,0.0),true);
        let e=d.observe(1.0,&v(405.0,true,0.0),true);
        assert_eq!(d.jumps,1);assert_eq!(e[0].0,"jump");
        d.observe(2.0,&v(405.0,true,0.0),true);
        d.observe(3.0,&v(405.333,false,-4.858),true);
        assert!(d.av_active());assert_eq!(d.av_peak,Some(4.858));
        d.observe(4.0,&v(406.0,false,0.05),true);
        assert!(!d.av_active());assert_eq!(d.av_last_recovery,Some(1.0));
    }
    #[test] fn pause_seek_and_telemetry_gap_are_excluded(){
        let mut d=Diagnostics::default();
        d.observe(0.0,&v(0.0,false,0.0),true);
        let mut seek=v(40.0,false,0.0);seek["seeking"]=true.into();
        d.observe(1.0,&seek,true);
        d.observe(2.0,&v(41.0,false,0.0),true);
        d.observe(10.0,&v(100.0,false,0.0),true);
        assert_eq!(d.jumps,0);assert_eq!(d.availability(),None);
        d.observe(11.0,&v(101.0,false,0.0),true);
        assert_eq!(d.availability(),Some(100.0));
    }
}
