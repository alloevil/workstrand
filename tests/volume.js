const assert=require('node:assert/strict')
const d=require('../src/ontology')
const {workMemory}=require('../src/memory')
const notes=[]
for(let i=0;i<100;i++){
 const p='Project'+i
 for(let n=0;n<100;n++){
  const doc='验收报告'+Math.floor(n/3)
  const body=['明天提交'+doc,doc+'延期至后天',doc+'已提交'][n%3]
  notes.push({taskMode:'legacy',p,id:p+'-'+n,day:d.relativeDay('2025-01-01',Math.floor(n*364/99)),title:'',body,time:'12:00'})
 }
}
const before=JSON.stringify(notes)
const started=performance.now()
for(let i=0;i<3;i++){
 const v=workMemory(notes,'2025-12-31',{...d,status:()=> 'pending'})
 assert.equal(v.projects.size,100)
 for(const [key,p] of v.projects){
  assert.equal(p.tasks.length,1)
  assert.equal(p.events.filter(e=>e.status==='applied').length,66)
  assert.ok(p.events.every(e=>e.target?.x.p===key&&e.source.x.p===key))
 }
 assert.equal(JSON.stringify(notes),before)
 console.log({round:i,elapsedMs:performance.now()-started,heap:process.memoryUsage().heapUsed})
}
