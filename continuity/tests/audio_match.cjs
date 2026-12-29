/* Compare two 24kHz stereo PCM16 loopback WAVs. Only derived metrics are printed. */
function mono(wav){
 const b=wav.bytes,d=new DataView(b.buffer,b.byteOffset,b.byteLength);
 let i=12,f=0;
 while(i+8<=b.length&&d.getUint32(i)!==0x64617461){
   if(d.getUint32(i)===0x666d7420)f=i+8;
   const count=d.getUint32(i+4,true);
   i+=8+count+(count%2)
 }
 if(i+8>b.length||!f||d.getUint16(f,true)!==1||d.getUint32(f+4,true)!==24000||d.getUint16(f+2,true)!==2||d.getUint16(f+14,true)!==16)throw Error('Expected 24k stereo PCM16');
 i+=8;
 const y=new Float64Array(Math.floor((b.length-i)/32));
 for(let j=0;j<y.length;j++){
   let sum=0;
   for(let k=0;k<8;k++,i+=4)sum+=d.getInt16(i,true)+d.getInt16(i+2,true);
   y[j]=sum/524288
 }
 return y
}
function db(y){return Math.round(10*Math.log10(1e-12+y.reduce((s,n)=>s+n*n,0)/y.length))}
function match(a,b,start,n,lo,hi){
 let best=-1,off=0,aa=0;
 for(let j=0;j<n;j++)aa+=a[start+j]**2;
 if(!aa)return [0,0];
 for(let k=Math.max(0,start+lo);k<=Math.min(b.length-n,start+hi);k++){
   let dot=0,bb=0;
   for(let j=0;j<n;j++){dot+=a[start+j]*b[k+j];bb+=b[k+j]**2}
   const r=dot/Math.sqrt(bb*aa);
   if(r>best){off=k-start;best=r}
 }
 return [off,Math.round(best*1000)/1000]
}
function compare(out,ref,cut,from=-10,to=40){
 // Find the reference time minus output time for a one-second clip on each side.
 const point=Math.round(cut*3000);
 const anchors=[-6,6].map(sec=>match(out,ref,point+sec*3000,3000,-out.length,ref.length));
 if(anchors.some(item=>item[1]<.65))throw Error('Unverified alignment '+JSON.stringify(anchors));
 const [pre,post]=anchors.map(item=>item[0]);
 const rows=[];
 for(let i=from*10;i<to*10;i++){
   const j=point+pre+i*300;
   if(j<0||j+300>ref.length)throw Error('Reference too short');
   const options=[pre,post].map(o=>match(ref,out,j,300,-o-90,-o+90));
   rows.push([i,db(ref.subarray(j,j+300)),...options.map(x=>x[1])])
 }
 const levels=[];
 for(let i=-50;i<50;i++)levels.push(db(out.subarray(point+30*i,point+30*i+30)));
 return {anchors,repeat_seconds:(pre-post)/3000,windows:rows.length,
   low:rows.filter(r=>Math.max(r[2],r[3])<.7),min:Math.min(...rows.map(r=>Math.max(r[2],r[3]))),
   silence_10ms_bins:levels.filter(x=>x< -55).length,levels,rows}
}
if(require.main===module){
 const fs=require('node:fs'),args=process.argv.slice(2);
 if(args.length<3)throw Error('Supply switched.wav, reference.wav, switch time in switched.wav and optional start/end relative seconds');
 const [out,ref]=args.slice(0,2).map(f=>mono({bytes:fs.readFileSync(f)}));
 console.log(JSON.stringify(compare(out,ref,...args.slice(2).map(Number))))
}
module.exports={match,compare,mono,db}
