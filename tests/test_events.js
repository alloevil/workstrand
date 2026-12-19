const assert=require('node:assert/strict')
const d=require('../src/ontology')
const {workMemory}=require('../src/memory')
const day='2026-12-07'
const row=(i,body,extra={})=>({day:d.relativeDay(day,i),time:'10:00',title:'',body,id:String(i),p:'Pilot',taskMode:'legacy',...extra})
function read(rows,offset=2){
 const date=d.relativeDay(day,offset)
 return workMemory(rows,date,{...d,status:()=> 'pending'})
}
const a=row(0,'#Pilot 明天提交审图报告。风险：样本不足。')
const b=row(1,'审图报告改为下周三提交。')
const c=row(2,'样本不足的问题已解决。审图报告已提交。')
const all=[c,b,a]
const original=JSON.stringify(all)
const project=(rows,n)=>read(rows,n).projects.get('Pilot')
const task=(rows,n)=>project(rows,n).tasks[0]
assert.equal(task(all,0).when,'2026-12-08')
assert.equal(task(all,1).when,'2026-12-16')
assert.equal(project(all,1).events[0].before,'2026-12-08')
assert.equal(project(all,1).risks.length,1)
assert.equal(project(all).risks.length,0)
assert.equal(project(all).tasks.length,0)
assert.equal(read(all).active.length,0)
assert.equal(task([a,b]).when,'2026-12-16')
assert.equal(task([a,{...b,ignoredEvents:['审图报告改为下周三提交']}]).when,'2026-12-08')
assert.equal(task([a,d.revise(b,{...b,body:'未延期'})]).when,'2026-12-08')
assert.equal(original,JSON.stringify(all))
assert.equal(d.extract(a).items[0].done,false)
const idx=d.createIndex()
assert.equal(idx(all,c.day).tasks.length,0)
assert.equal(idx([a,b],c.day).tasks[0].when,'2026-12-16')
assert.equal(idx([a],c.day).tasks[0].when,'2026-12-08')
assert.equal(task([a,row(1,'审图报告已取消。'),row(2,'审图报告重新开启。')]).when,'')
assert.equal(task([a,{...c,p:'Other'}])?.when,'2026-12-08')
assert.equal(task([a,{...c,wiki:true}]).when,'2026-12-08')
assert.equal(task([a,{...c,demo:true}])?.when,'2026-12-08')
assert.equal(task([a,{...c,parent:'missing'}]).when,'2026-12-08')
assert.equal(task([a,row(1,'审图报告已复核。')]).when,'2026-12-08')
assert.equal(task([a,row(1,'审图报告改为2026-02-30提交。')]).when,'2026-12-08')
assert.equal(task([a,row(1,'如果条件满足，审图报告已提交。')]).when,'2026-12-08')
assert.equal(project([a,{...c,day:a.day}]).tasks.length,1)
assert.equal(project([{...a,closed:['#Pilot 明天提交审图报告']},row(1,'审图报告重新开启。')]).tasks.length,0)
assert.equal(task([a,{...c,corrections:[{text:'审图报告已提交',kind:''}]}]).when,'2026-12-08')
const conditional=row(0,'如果评审通过，明天通知供应商。')
assert.equal(read([conditional]).active.length,0)
assert.equal(project([conditional]).events[0].status,'waiting')
assert.equal(task([row(0,'本周五之前把样本整理好。')]).when,'2026-12-11')
const multiple=row(0,'明天提交审图报告。明天复核审图报告。')
assert.equal(project([multiple,row(1,'审图报告已完成。')]).tasks.length,2)
assert.equal(project([multiple,c]).tasks.length,1)
assert.equal(task([multiple,c]).v,'明天复核审图报告')
const start=row(0,'#Pilot 明天提交智能审图方案。')
const delay=row(1,'#Pilot 由于样本不足，方案延期至周五。')
const finish=row(2,'#Pilot 样本已经补齐，方案提前提交了。')
const sequence=[start,delay,finish]
const candidate=project(sequence)
assert.deepEqual(candidate.events.map(e=>e.status),['ambiguous','applied','ambiguous'])
assert.equal(candidate.risks.length,0)
assert.equal(candidate.tasks.length,1)
for(const e of candidate.events.filter(e=>e.options)){
 const t=e.options[0]
 e.source.x.eventLinks=[{id:t.x.id,version:t.version,offset:t.offset,length:t.length,text:e.source.v}]
}
assert.equal(task(sequence,1).when,'2026-12-11')
assert.equal(project(sequence).tasks.length,0)
assert.equal(project(sequence).events[0].daysEarly,2)
assert.equal(project([{...start,versions:[{}]},delay,finish]).events[0].status,'stale')
const english=[row(0,'We will submit the report tomorrow. Risk: Shortage.'),row(1,'The report was moved to Friday.'),row(2,'Shortage resolved. The report was submitted.')]
assert.equal(task(english,1).when,'2026-12-11')
assert.equal(read(english).active.length,0)
console.log('Event replay, manual links, scoped updates, corrections, edits and deletion passed')

// Ninety days in ten simultaneous projects. Identical titles across projects, distinct outcomes.
const stream=[]
for(let p=0;p<10;p++){
 for(let i=0;i<90;i+=3){
  const name='试点'+p, doc='评审报告'+(i/3)
  for(const [n,text] of ['明天提交'+doc,doc+'延期至后天',doc+(p%2?'已提交':'已复核')].entries()){
   stream.push(row(i+n,text,{id:name+'-'+(i+n),p:name}))
  }
 }
}
const projected=read(stream.reverse(),89)
for(let p=0;p<10;p++){
 const project=projected.projects.get('试点'+p)
 assert.equal(project.tasks.length,p%2?0:30)
 assert.equal(project.events.filter(e=>e.status==='applied').length,p%2?60:30)
 for(const e of project.events)if(e.target)assert.equal(e.source.x.p,e.target.x.p)
}
console.log('90 days / 10 projects / 900 synthetic notes passed')

// Attribution must survive the comma split. The entire phrase needs verification.
for(const text of ['听说，审图报告已提交。','还未确认，审图报告已提交。','审图报告已提交，尚未核实。','请确认，审图报告已提交。','消息不实，审图报告已提交。']){
 const notes=[a,row(1,text)]
 const event=project(notes).events[0]
 assert.equal(event.type,'unverified')
 assert.equal(event.status,'waiting')
 assert.equal(event.source.v,text.slice(0,-1))
 assert.equal(project(notes).tasks.length,1)
}
const cycle=[row(0,'明天提交报告。'),row(1,'报告已完成。'),row(2,'明天提交报告。'),row(3,'报告已完成。')]
assert.equal(project(cycle,3).tasks.length,0)
assert.deepEqual(project(cycle,3).events.map(e=>e.target.x.id),['2','0'])
assert.equal(project([cycle[0],cycle[2],cycle[3]],3).events[0].status,'ambiguous')
const reopened=[...cycle.slice(0,2),row(2,'报告重新开启。')]
assert.equal(task(reopened).when,'')
assert.deepEqual(read(reopened).active,[])
assert.equal(d.createIndex()(reopened,reopened[2].day).tasks[0].when,'')
assert.equal(project([...reopened,row(3,'报告已完成。')],3).events[0].daysEarly,undefined)
assert.equal(task([...reopened,row(3,'报告延期至周五。')],3).when,'2026-12-11')
console.log('Attribution, repeat work and cleared due dates passed')

for(const [lead,reason] of [
 ['尚需确认','verification'],['并未证实','denied'],['同事猜测','speculative'],
 ['不知真假','verification'],['请核对','verification'],['听说','reported'],
 ['计划','planned'],['来自另一份材料','context']
]){
 const v=lead+'，审图报告已提交'
 const ev=project([a,row(1,v)]).events[0]
 assert.equal(ev.reason,reason)
 assert.equal(ev.status,'waiting')
 assert.equal(ev.source.v,v)
 assert.equal(task([a,row(1,v)]).when,'2026-12-08')
}
const closed=row(1,'审图报告已提交')
const cancelled=row(1,'审图报告已取消',{id:'2'})
for(const pair of [[closed,cancelled],[cancelled,closed],[{...closed,id:'3'},cancelled]]){
 const result=project([a,...pair])
 assert.deepEqual(result.events.map(e=>e.status),['conflict','conflict'])
 assert.equal(result.tasks.length,1)
}
assert.equal(project([a,closed,{...cancelled,ignoredEvents:[cancelled.body]}]).tasks.length,0)
assert.equal(project([a,closed,{...cancelled,p:'Other'}]).tasks.length,0)
assert.equal(project([a,{...closed,title:'未经确认'}]).tasks.length,1)
assert.equal(project([a,row(1,'样本已补齐，尚需确认')]).risks.length,1)
assert.equal(project([a,row(1,'审图报告改到明天。审图报告改到周五。')]).tasks[0].when,'2026-12-08')
assert.equal(project([a,row(1,'审图报告已提交。审图报告重新开启。')]).tasks.length,1)
assert.equal(project([a,row(1,'审图报告已提交，明天提交修订版')]).tasks[0].v,'明天提交修订版')
console.log('Qualification, conflict review and original evidence passed')
for(const id of ['a','z']){
 const duplicate=row(1,'明天提交审图报告',{id})
 assert.equal(project([a,duplicate,{...closed,id:'m'}]).tasks.length,2)
}

const sunday=row(-1,'明天提交审图报告。',{id:'sun'})
const monday=row(0,'审图报告延期至周五。',{id:'mon'})
const tuesday=row(1,'我把审图报告提交了。')
const wednesday=row(2,'更正，审图报告尚未提交。')
const thread=[sunday,monday,tuesday,wednesday]
const inWeek=end=>d.periodWork(thread,day,end,'Pilot','2026-12-13')
const carried=inWeek(day).tasks[0]
assert.equal(carried.carry,true)
assert.equal(carried.when,'2026-12-11')
assert.equal(inWeek(tuesday.day).tasks.length,0)
assert.equal(inWeek(wednesday.day).tasks[0].workId,carried.workId)
assert.equal(inWeek(wednesday.day).tasks[0].when,carried.when)
assert.equal(d.periodWork(thread,day,wednesday.day,'Other',wednesday.day).tasks.length,0)
const returned=project([...thread.slice(0,3),row(2,'审图报告被退回，需要重新提交。')])
assert.equal(returned.tasks.length,1)
assert.equal(returned.tasks[0].when,'')
assert.equal(returned.tasks[0].workId,carried.workId)
assert.equal(new Set(returned.events.map(e=>e.workId)).size,1)
assert.equal(task([{...sunday,title:'修订标题',versions:[{}]}]).workId,carried.workId)
assert.notEqual(task([{...sunday,id:'new'}]).workId,carried.workId)
for(const text of ['同事猜测。审图报告已提交。','审图报告已提交。以上仅为假设。','审图报告已提交。\n以上未经核实。','审图报告已提交。以上为模拟场景，非真实进度。']){
 assert.equal(project([sunday,row(0,text,{title:'工作记录'})]).tasks.length,1,text)
}
for(const text of ['审图报告已经交上去了。','我把审图报告提交了。','审图报告昨天就交了。']){
 assert.equal(project([sunday,row(0,text)]).tasks.length,0,text)
}
const check={quote:'明天提交审图报告',day:tuesday.day,at:tuesday.day+'T12:00:00Z',done:true}
const manualNote={...sunday,closed:[check.quote],checks:[check]}
assert.equal(project([manualNote],0).tasks.length,1)
assert.equal(project([manualNote],1).tasks.length,0)
assert.equal(project([manualNote],1).events[0].type,'checked')
assert.equal(d.periodWork([manualNote],day,tuesday.day,'Pilot',tuesday.day).changes.length,1)
assert.equal(project([manualNote,wednesday]).events[0].status,'conflict')
console.log('Cross-week carry, stable work IDs, retraction, return, check history and caveats passed')

// The candidate pool may exceed the per-source update cap. A malformed
// reschedule must invalidate the entire batch, matching backend.events.
{
 const {workId}=require('../src/events')
 const plans=Array.from({length:81},(_,i)=>row(0,'待办：核对图纸第'+i+'页',{id:'plan'+i,taskMode:'model'}))
 const progress=row(1,'第80页已复核。第1页改期。',{taskMode:'model'})
 const change=(i,action,quote)=>({workId:workId(plans[i],'todo',plans[i].body),version:1,action,quote})
 const done=change(80,'completed','第80页已复核')
 const move=change(1,'rescheduled','第1页改期')
 const remaining=taskUpdates=>d.createIndex()([...plans,{...progress,knowledge:{taskUpdates}}],progress.day).tasks
 const valid=remaining([done,{...move,when:'2026-12-10'}])
 assert.equal(valid.length,80)
 assert(!valid.some(t=>t.x.id===plans[80].id))
 assert.equal(valid.find(t=>t.x.id===plans[1].id).when,'2026-12-10')
 for(const when of [undefined,'','2026-02-30','tomorrow',2]){
  const bad={...move,when}
  assert.equal(remaining([done,bad]).length,81)
  assert.equal(remaining([bad,done]).length,81)
 }
}
