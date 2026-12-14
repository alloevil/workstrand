// Warm up before measuring retained heap. Keep the input and result size fixed.
const assert=require('node:assert/strict')
const {workMemory}=require('../src/memory')
const d=require('../src/ontology')
const samples=[],latencies=[]
const rows=Array.from({length:365},(_,i)=>({p:'Pilot',id:'n'+i,time:'10:00',
 day:d.relativeDay('2025-01-01',i),title:'',body:'待办：明天提交报告'+i}))
const rounds=Number(process.env.WS_ROUNDS||120)
assert.ok(global.gc && Number.isInteger(rounds) && rounds>=100,'Use node --expose-gc')
for(let i=1;i<=rounds;i++){
 const start=performance.now()
 const v=workMemory(rows,'2025-12-31',{...d,status:()=> 'pending'})
 assert.equal(v.projects.get('Pilot').tasks.length,365)
 latencies.push(performance.now()-start)
 if(i%20===0){
  global.gc()
  samples.push(process.memoryUsage().heapUsed)
 }
}
function p95(a){return a.sort((x,y)=>x-y)[Math.floor(.95*a.length)]}
const baseline=p95(latencies.slice(20,60)),end=p95(latencies.slice(-40))
console.log({rounds,heapBytes:samples,p95ms:[baseline,end]})
assert.ok(samples.at(-1)-samples[1]<32*1024*1024,'Retained heap grew by 32 MiB or more')
assert.ok(end<Math.max(250,baseline*5),'Sustained latency regression')
