// Run the shipped storage functions against an independent bounded trash model.
const assert=require('node:assert/strict')
const fs=require('node:fs'),vm=require('node:vm')
const src=fs.readFileSync('tests/test_browser_writes.js','utf8').split('async function verify')[0]
const openTab=vm.runInThisContext('(require=>{'+src+';return openTab})')(require)
let seed=Number(process.env.WS_SEED||8613)>>>0
const random=n=>((seed=(Math.imul(1664525,seed)+1013904223)>>>8)%n)
async function run(){
 const store=new Map(),counts=Array(8).fill(0),original=seed
 let live=[],trash=[],backup=[],tab=openTab(store,'zh'),serial=0
 const start=performance.now(),times=[]
 for(let step=0;step<10000;step++){
  const t=performance.now()
  let op=random(1000)%8
  if(!live.length)op=0
  if(live.length>40)op=2
  const i=random(live.length||1)
  counts[op]++
  if(op===0){
   const id='id'+serial++
   live.unshift({id,p:'Pilot',title:id,body:'合成 🧪'+step,day:'2026-12-14',time:'10:00'})
   assert.ok(await tab.save(live))
  }else if(op===1){
   live[i]={...live[i],body:'Edited '+step}
   assert.ok(await tab.save(live))
  }else if(op===2){
   const [removed]=live.splice(i,1)
   trash=[removed,...trash.filter(x=>x.id!==removed.id)].slice(0,30)
   await tab.removeItem(removed.id)
  }else if(op===3){
   const k=trash.findIndex(x=>!live.some(y=>y.id===x.id))
   if(k>=0){
    const [note]=trash.splice(k,1)
    live.unshift(note)
    assert.ok(await tab.save(live,null,note.id))
   }
  }else if(op===4){
   backup=JSON.parse(tab.backupText(live))
   assert.deepEqual(backup.map(x=>x.id),live.map(x=>x.id))
  }else if(op===5&&backup.length){
   await tab.restore({files:[{text:async()=>JSON.stringify(backup)}]})
   live=structuredClone(backup)
  }else if(op===6){
   tab=openTab(store,'zh')
  }else{
   await tab.restore({files:[{text:async()=>'[{"bad":'}]})
  }
  const saved=JSON.parse(store.get('sagdesk1'))
  const view=items=>items.map(({id,body})=>[id,body])
  assert.deepEqual(view(saved.rows||saved),view(live),'notes at '+step)
  assert.deepEqual(view((saved.trash||[]).map(t=>t.note)),view(trash),'trash at '+step)
  times.push(performance.now()-t)
 }
 assert.ok(counts.every(n=>n>100),JSON.stringify(counts))
 times.sort((a,b)=>a-b)
 console.log({seed:original,counts,ms:performance.now()-start,p95:times[9499],rss:process.memoryUsage().rss})
}
run().catch(e=>{console.error(e);process.exitCode=1})
