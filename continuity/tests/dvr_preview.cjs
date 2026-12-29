// Unit-test the shipped preview logic with a mock clock and player.
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert/strict');
const html=fs.readFileSync(path.join(__dirname,'..','dvr.html'),'utf8');
const code=html.split('<script>')[1].split('</script>')[0].split('async function poll()')[0];
function preview(){
 const elements={},calls=[];
 const s={now:10000,pos:4000,edge:7600,state:1,mono:0};
 const player={getCurrentTime:()=>s.pos,getDuration:()=>s.edge,getPlayerState:()=>s.state,
 mute:()=>calls.push('mute'),playVideo:()=>calls.push('play'),pauseVideo:()=>calls.push('pause'),seekTo:n=>calls.push(n)};
 const live={dvr:{armed:false,gap:null,timed:true,message:'test',retrieved:0}};
 const ctx=vm.createContext({document:{getElementById:k=>elements[k]??={}},window:{},performance:{now:()=>s.mono*1000},Date:{now:()=>s.now*1000},live,player});
 vm.runInContext(code+'\nyt=player;ready=true;data=live;',ctx);
 const tick=(dt=0)=>{s.pos+=dt;s.now+=dt;s.mono+=dt;vm.runInContext('tick()',ctx)};
 tick();tick(2.5);
 Object.assign(live.dvr,{armed:true,gap:480,utc:9920});
 return {calls,s,elements,tick,live,ctx}
}
{
 const {calls,s,tick,elements}=preview();
 tick();assert.deepEqual(calls,['mute',3905]); // duration is deliberately one hour wrong
 s.pos=3904;tick();tick(1);tick(1);s.state=2;tick();
 assert.equal(calls.at(-1),'pause');
 assert.match(elements.headline.textContent,/verify the phrase/);
 s.pos=4090;tick();assert.match(elements.headline.textContent,/cue moved/);
}
for(const fault of ['no-utc','future','before-opening','disconnected','clock-change','blocked','offline']){
 const {calls,s,tick,live,ctx}=preview();
 if(fault==='no-utc')live.dvr.utc=null;
 if(fault==='future')live.dvr.utc=s.now+200;
 if(fault==='before-opening')live.dvr.utc=100;
 if(fault==='disconnected')live.dvr.armed=false;
 if(fault==='clock-change')s.now+=40;
 if(fault==='blocked')s.state=3;
 if(fault==='offline')vm.runInContext('data=null',ctx);
 tick();assert.deepEqual(calls,[],fault)
}
for(const fault of ['stale','clamped','ad-or-buffering']){
 const {calls,s,tick,elements}=preview();tick();
 if(fault==='stale')s.pos=3905;
 if(fault==='ad-or-buffering')s.state=3;
 for(let i=0;i<50;i++){s.now++;s.mono++;tick()}
 assert.match(elements.headline.textContent,/Hold/);assert.ok(!calls.includes('pause'))
}
console.log('11 preview scenarios passed including bad duration, clock jumps, blocked playback and timeout')
