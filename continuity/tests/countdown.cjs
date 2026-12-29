/* Exercise the actual dashboard renderer without a network or player. */
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict')
const html=fs.readFileSync(path.join(__dirname,'..','desk.html'),'utf8')
const script=html.split('<script>')[1].split('async function poll()')[0]
const elements={}
for (const [,name] of html.matchAll(/id="([a-zA-Z]+)"/g)) elements[name]={style:{}}
elements.bar.getContext=()=>({fillRect(){},clearRect(){}})
const {render}=vm.runInNewContext(script+'\n;({render})',{document:{
  getElementById:id=>elements[id],createElement:()=>({style:{}})
}})
const player={phase:'waiting',seconds:0,muted:true,remaining:800,paused:false}
const base={phase:'Filling',reserve:800,target:1320,issue:'',sent:0,
  dvr:{exact_mode:true},native_output:player,first:0,last:500,ranges:[],next:0,boundary:160}
render(base)
assert.equal(elements.target.textContent,'22:00')
assert.equal(elements.clock.textContent,'13:20')
assert.match(elements.message.textContent,/22:00/)
Object.assign(base,{phase:'Hold',reserve:0,sent:1320,issue:'Local feed offline'})
Object.assign(player,{remaining:9.9,seconds:1310.1})
render(base)
assert.equal(elements.clock.textContent,'00:09')
assert.equal(elements.phase.textContent,'Playing reserve')
Object.assign(player,{remaining:0,paused:true})
render(base)
assert.equal(elements.clock.textContent,'00:00')
assert.equal(elements.phase.textContent,'Paused')
assert.match(elements.message.textContent,/automatically/)
Object.assign(base,{phase:'Feeding player',reserve:15,issue:'',sent:1330})
Object.assign(player,{remaining:22,paused:false,seconds:1323})
render(base)
assert.equal(elements.clock.textContent,'00:22')
assert.equal(elements.phase.textContent,'Playing')
assert.match(elements.message.textContent,/Under one minute/)
render({...base,phase:'Filling',native_output:null,dvr:null,target:1800,reserve:456,sent:0})
assert.equal(elements.clock.textContent,'07:36')
assert.equal(elements.target.textContent,'30:00')
console.log('5 countdown scenarios passed')
