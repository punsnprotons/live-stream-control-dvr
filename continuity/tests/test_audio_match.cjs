const assert=require('node:assert/strict');
const {compare}=require('./audio_match.cjs');
let seed=9;
const ref=Float64Array.from({length:3000*28},()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296-.5));
for(const shift of [0,-1,3]){
 const out=new Float64Array(24*3000);
 out.set(ref.subarray(0,12*3000));
 out.set(ref.subarray((12-shift)*3000,(24-shift)*3000),12*3000);
 const stats=compare(out,ref,12,-8,8);
 assert.equal(stats.repeat_seconds,shift);
 assert.equal(stats.low.length,shift<0?10:0);
}
const silent=ref.slice();
silent.fill(0,36000,36300);
const stats=compare(silent,ref,12,-8,8);
assert.equal(stats.silence_10ms_bins,10);
assert.equal(stats.low.length,1);
console.log('Audio matcher detected a one-second skip, three-second repeat, 100 ms silence and clean control')
