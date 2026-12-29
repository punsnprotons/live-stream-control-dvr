/* Execute the same automatic switch logic against deterministic player clocks. */
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const script=fs.readFileSync(path.join(__dirname,'..','programme.html'),'utf8')
 .split('<script>')[1].split('async function report()')[0];
function harness(lab=false) {
 const world={now:1000,elapsed:0,pos:5000,frames:2700,playing:true,muted:true,calls:[]};
 const player={getCurrentTime:()=>world.pos,getDuration:()=>8700,isMuted:()=>world.muted,
   getPlayerState:()=>world.playing?1:3,mute:()=>world.muted=true,
   unMute:()=>{world.calls.push('sound');world.muted=false},pauseVideo:()=>{},destroy:()=>{},
   seekTo:(n)=>world.calls.push(n)};
 const elem={classList:{toggle:()=>{},add:()=>{},remove:()=>{}},replaceChildren:()=>{},append:()=>{}};
 const scene={programme:{flushed:false,gap:{number:200,utc:970,sent:90}},local:true};
 const ctx=vm.createContext({window:{},location:{origin:'http://127.0.0.1:8766'},crypto:{randomUUID:()=>''},
  performance:{now:()=>world.elapsed*1000},Date:{now:()=>world.now*1000},
  document:{getElementById:()=>elem,createElement:()=>({})},world,scene,playerMock:player});
 const run=s=>vm.runInContext(s,ctx);
 run(script.replace('__MUTED__',String(lab))+
 `\nstatus=scene;anchor={pos:5000,at:1000,m:0};state="buffer";finalPos=90;
 makePlayer=()=>{world.calls.push('create');player=playerMock;frameReady=true}`);
 function tick(dt=0){world.now+=dt;world.elapsed+=dt;run('advance()');return run('state')}
 function drain(){run('drained=true');scene.programme.flushed=true;return tick()}
 return {tick,drain,scene,world,run}
}
{
 const {world,scene,tick,drain,run}=harness();
 assert.equal(tick(),'drain');assert.deepEqual(world.calls,[]);
 scene.local=false;assert.equal(drain(),'waiting');assert.deepEqual(world.calls,[]);
 scene.local=true;assert.equal(tick(20),'seeking');assert.equal(run('target'),4964);
 tick();assert.deepEqual(world.calls,['create',4964]);world.pos=4964;tick();
 world.pos+=.9;tick(.9);assert.ok(world.muted);
 world.pos+=.9;assert.equal(tick(.9),'dvr');assert.ok(!world.muted);
 world.pos+=60;assert.equal(tick(.1),'hold');assert.ok(world.muted);
}
for(const fault of ['clock','no time','local truncated','clamp','stuck','ad or buffering','source error','predates start']){
 const {world,scene,tick,drain,run}=harness();
 if(fault==='clock')world.now+=10;
 if(fault==='no time')scene.programme.gap.utc=null;
 if(fault==='local truncated')run('finalPos=50');
 if(fault==='predates start')run('anchor.pos=1');
 if(fault==='source error')scene.programme.error='failed';
 if(fault==='stuck')world.pos=4964;
 if(fault==='ad or buffering')world.playing=false;
 drain();tick();assert.equal(tick(46),'hold',fault);assert.ok(world.muted);
 assert.ok(!world.calls.includes('sound'))
}
{
 const {world,scene,drain}=harness();scene.programme.gap=null;scene.programme.finished=true;
 assert.equal(drain(),'ended');assert.deepEqual(world.calls,[])
}

for(const lab of [false,true]){
 const {world,scene,tick,run}=harness(lab);
 scene.programme.flushed=true;
 run('video={currentTime:80,readyState:4,muted:lab,pause:()=>{}}; started=true');
 assert.equal(tick(),'seeking');assert.equal(run('target'),4958);
 world.pos=4958;tick();
 for(let n=1;n<=9;n++){
    world.pos+=1;run('video.currentTime++');tick(1);
    assert.equal(world.muted,true)
 }
 world.pos+=.95;run('video.currentTime=89.95');tick(.95);
 assert.equal(world.muted,lab);
 run('drained=true;video.currentTime=90;video.muted=true;finish()');
 assert.equal(tick(.05),'dvr');
 assert.equal(world.calls.filter(x=>x==='sound').length,lab?0:1);
 if(!lab){
   world.muted=true;tick(1);assert.equal(world.muted,false);
   world.muted=true;assert.equal(tick(.6),'hold')
 }
}
{
 const {world,scene,tick,run}=harness();
 scene.programme.flushed=true;
 run('video={currentTime:80,readyState:4,muted:false,pause:()=>{}};started=true');
 assert.equal(tick(),'seeking');
 run("rejectStandby('YouTube error')");
 assert.equal(tick(1),'drain');
 assert.equal(run('video.muted'),false);
 run('drained=true');assert.equal(tick(10),'hold');
 assert.ok(!world.calls.includes('sound'))
}
console.log('13 handoff scenarios passed')
