// Match the switch itself on each side, including low-level room tone.
const {mono,match,db}=require('./audio_match.cjs'),fs=require('node:fs');
const [file,reference,cut,summary]=process.argv.slice(2);
const [out,ref]=[file,reference].map(f=>mono({bytes:fs.readFileSync(f)}));
const [pre,post]=JSON.parse(fs.readFileSync(summary)).anchors.map(a=>a[0]);
const rows=[],point=Math.round(Number(cut)*3000);
for(let i=-100;i<110;i++){
 const j=point+i*30;
 const row=[i*10,db(out.subarray(j,j+30))];
 for(const off of [pre,post]){
   const [delta,r]=match(out,ref,j,30,off-4,off+4);
   row.push(db(ref.subarray(j+delta,j+delta+30)),r)
 }
 rows.push(row)
}
console.log(JSON.stringify({columns:['ms','output_dBFS','local_ref_dBFS','local_match','dvr_ref_dBFS','dvr_match'],rows}))
