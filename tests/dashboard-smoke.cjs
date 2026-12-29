// No dependencies: exercise dashboard rendering with a minimal DOM stand-in.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const html=fs.readFileSync('src/dashboard.html','utf8');
const source=html.match(/<script>([\s\S]*?)<\/script>/)[1].replace(/poll\(\);\s*$/,'');
class Element {
 constructor(){this.style={};this.children=[];this.value='300';this.textContent='';this.className='';this.scrollHeight=0;this.scrollTop=0;this.clientHeight=0;}
 addEventListener(){}
 replaceChildren(){this.children=[];}
 append(...xs){this.children.push(...xs);}
 setAttribute(){}
}
const nodes=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(x=>[x[1],new Element()]));
const document={getElementById:id=>{assert.ok(nodes[id],id);return nodes[id]},createElement:()=>new Element(),createElementNS:()=>new Element(),createTextNode:s=>s};
const ctx=vm.createContext({document,console,Date,Math});
vm.runInContext(source,ctx);
const sample={active:true,session:1,stream:'Running',player:'Playing',target:300,recovery:10,recovery_state:'Verified',telemetry:{'demuxer-cache-duration':305,'cache-pause-wait':10,width:1920,height:1080,avsync:0.01},missing:3,jumps:1,last_jump:20.83,av_peak:4.858,av_active:false,av_recovery:19.5,peak_latency:29.1,availability:95.1,last_gap:416,last_outage:376,stall_count:1,stall_seconds:18.1,uptime:765,history:[{time:1000,cache:305}],network:{links:[]},events:[{time:1000,session:1,kind:'jump',message:'timestamp jump'}]};
ctx.sample=sample;
vm.runInContext('render(sample)',ctx);
assert.match(nodes['recovery-state'].textContent,/Verified.*10.0s/);
assert.match(nodes.notice.textContent,/discontinuity/);
assert.equal(nodes['last-jump'].textContent,'20.83s');
assert.equal(nodes['av-peak'].textContent,'4.858s');
assert.equal(nodes.availability.textContent,'95.10%');
sample.recovery_state='Unverified — check observed MPV value';
vm.runInContext('render(sample)',ctx);
assert.match(nodes.notice.textContent,/not verified/);
console.log('Dashboard smoke test passed');
