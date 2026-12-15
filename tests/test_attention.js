const assert=require('node:assert/strict')
const domain=require('../src/ontology')
const {workMemory,projectAnswer}=require('../src/memory')
const now='2026-12-14'
const note=(id,body,day=now,extra={})=>({id,body,day,title:'',time:'09:00',p:'Pilot',taskMode:'legacy',...extra})
const read=(rows,date=now)=>workMemory(rows,date,{...domain,status:()=> 'pending'})
const project=(rows,date=now)=>read(rows,date).projects.get('Pilot')
const old=Array.from({length:4},(_,i)=>note('old'+i,'待办：明天检查归档'+i,'2026-12-07'))
const report=note('report','待办：今天提交验收报告')
const vendor=note('vendor','示例科技承诺周五提供复核报告','2026-12-07')
const queue=[...old,report,vendor]
const first=read(queue)
assert.ok(first.top.some(a=>a.type==='today'))
assert.ok(first.top.some(a=>a.type==='chase'))
assert.deepEqual(first.top,first.active.slice(0,4))
assert.deepEqual(read(queue.slice().reverse()).top.map(a=>a.id),first.top.map(a=>a.id))
const due=first.top.find(a=>a.type==='today')
assert.ok(due.reasons.includes('today'))
const hidden={...report,reminders:[{id:due.id,until:'2026-12-15'}]}
assert.ok(!read([...old,hidden]).active.some(a=>a.type==='today'))
const alert=read(old).top[0]
const demoted={...alert.source.x,ratings:[{day:now,id:alert.id,useful:false}]}
const rated=read([demoted,...old.filter(x=>x.id!==demoted.id)])
assert.notEqual(rated.top[0].id,alert.id)
assert.equal(rated.active.length,4)
assert.ok(rated.active.find(a=>a.id===alert.id).score<alert.score)

// Directed dependency paths, dated edges and schedule inversions.
const upstream=note('up','示例科技承诺2026-12-21提供图纸')
const chain=note('chain','依赖：验证 | 图纸\n依赖：评审 | 验证\n依赖：上线 | 评审 | 2026-12-01 | 2026-12-14')
const review=note('review','待办：2026-12-18 评审')
const signals=read([upstream,chain,review])
const pressure=signals.top.find(a=>a.source.x===upstream)
assert.equal(pressure?.type,'schedule')
assert.deepEqual(pressure.insight.paths.map(p=>p.name),['验证','评审'])
assert.equal(pressure.insight.paths[1].edges[0].x,chain)
assert.equal(pressure.insight.inversion.x,review)
assert.equal(projectAnswer(project([upstream,chain,review]),now,'attention','验证')[0].source.x.id,'up')
for(const extra of [{p:'Elsewhere'},{demo:true},{wiki:true},{day:'2026-12-15'}]){
 assert.equal(read([upstream,{...chain,...extra},review]).active.length,0)
}
for(const body of ['依赖：评审 | 图纸 | 2026-02-30','依赖：评审 | 图纸 | 2026-12-15','依赖：图纸 | 评审']){
 assert.equal(read([upstream,{...chain,body},review]).active.length,0)
}
assert.equal(read([upstream,chain,{...review,closed:[review.body]}]).active.length,0)
assert.equal(read([upstream,chain,review,{...upstream,id:'other'}]).active.length,0)
const cycle=note('cycle','依赖：图纸 | 评审\n依赖：评审 | 验证')
assert.equal(read([upstream,chain,review,cycle]).active[0].insight.paths.length,2)
const english=read([note('x','Acme promised to send drawings by 2026-12-20.'),
 note('y','Depends on: Release | Drawings'),note('z','TODO: 2026-12-16 Release')])
assert.equal(english.top[0].type,'schedule')

// Count only applied, later deadlines. Scope by work item and respect cooldowns.
const promise=note('first','示例科技承诺2026-12-16提供图纸','2026-12-09')
const shift=(id,deadline,day)=>note(id,'图纸改到'+deadline,day)
const moved=[promise,shift('one','2026-12-18','2026-12-10'),shift('two','2026-12-21','2026-12-11')]
assert.equal(read(moved).top[0].insight.slips.length,2)
assert.equal(read(moved,'2026-12-10').active.length,0)
assert.equal(read([...moved,note('follow','已催办示例科技的图纸')]).active.length,0)
assert.equal(read([...moved,note('received','已收到示例科技的图纸')]).top[0].type,'inspect')
assert.equal(read([...moved.slice(0,2),shift('same','2026-12-18',now)]).active.length,0)
assert.equal(read([...moved.slice(0,2),{...moved[2],ignoredEvents:[moved[2].body]}]).active.length,0)

const waiting=note('early','等待设计部提供样本','2026-11-30')
const unrelated=note('social','今天开了例会')
assert.equal(project([waiting,unrelated]).idle.days,14)
assert.equal(read([waiting,unrelated]).active.length,1)
assert.equal(read([waiting,unrelated]).top[0].insight.idle.days,14)
assert.ok(!project([waiting],'2026-12-13').idle)
assert.ok(!project([{...waiting,closed:[waiting.body]}]).idle)
assert.ok(!project([waiting,note('received','已收到设计部的样本')]).idle)
assert.ok(!project([waiting,note('done','明天提交图纸','2026-12-10'),note('finished','图纸已提交')]).idle)
const quiet=read([note('due','待办：2027-01-15 试运行','2026-11-10')])
assert.equal(quiet.active[0].type,'stalled')
console.log('Daily ranking, feedback, dependency paths, repeated slips and project inactivity passed')

// A schedule warning and its later deadline are the same reminder.
const later='2026-12-23'
const scheduled=read(moved).top[0]
const snoozed=[{...promise,reminders:[{id:scheduled.id,until:later}]},...moved.slice(1)]
for(const date of [now,'2026-12-20','2026-12-21','2026-12-22']){
 assert.equal(read(snoozed,date).hidden[0].id,scheduled.id)
 assert.equal(read(snoozed,date).active.length,0)
}
assert.equal(read(snoozed,later).active[0].type,'chase')
const depth=note('depth','关系：验证 | dependsOn | 图纸\n依赖：评审 | 验证\n依赖：试产 | 评审\n依赖：核对 | 试产\n依赖：交货 | 核对')
const bounded=read([upstream,depth,review]).top[0].insight
assert.equal(bounded.paths.length,4)
assert.equal(bounded.limited,true)
const duplicates=read([upstream,depth,review,{...review,id:'again'}])
assert.equal(duplicates.active.length,0)
assert.equal(read([upstream,chain,review,{...chain,id:'again'}]).top[0].insight.paths.length,2)
const crowded=Array.from({length:6},(_,i)=>note('supplier'+i,'供应商'+i+'承诺周五提供样本'+i,'2026-12-07'))
const protectedDay=read([...queue,...crowded])
assert.ok(protectedDay.active.filter(a=>a.type==='chase').length>4)
assert.ok(protectedDay.top.some(a=>a.type==='today'))

// Dependency names must use the same date tokens as the task list.
for(const label of ['2026-12-18 评审','2026年12月18日 评审','本周五 评审','周五 评审',
 '评审 2026-12-18','2026/12/18 评审','评审2026年12月18日','星期五评审']){
 const task=note('review','待办：'+label)
 const rows=[upstream,note('depends','依赖：评审 | 图纸'),task]
 const warning=read(rows).top[0]
 assert.equal(warning?.insight.inversion?.when,'2026-12-18',label)
 assert.equal(warning.insight.inversion.x,task)
 assert.equal(warning.insight.inversion.v,task.body)
 assert.equal(read([...rows,{...task,id:'other'}]).active.length,0)
 assert.equal(read([...rows.slice(0,2),{...task,closed:[task.body]}]).active.length,0)
 assert.equal(read([...rows.slice(0,2),{...task,p:'Other'}]).active.length,0)
}
for(const label of ['Friday Release','Release this Friday','Release 2026/12/18']){
 const rows=[note('x','Acme promised to send drawings by 2026-12-20.'),
  note('y','Depends on: Release | Drawings'),note('z','TODO: '+label)]
 assert.equal(read(rows).top[0]?.insight.inversion?.when,'2026-12-18',label)
}
assert.equal(domain.taskTopic({v:'待办：评审2026-12-18记录'},now),'评审2026-12-18记录')
assert.equal(domain.taskTopic({v:'待办：2026-02-30 评审'},now),'2026-02-30 评审')
assert.equal(domain.taskTopic({v:'待办：2026年12月18日 评审',flow:{topic:'评审原文'}},now),'评审原文')
console.log('Date variants and conservative dependency matching passed')

// Evidence revisions must not wake a reminder unless its meaning changes.
const last=moved[2]
// Pre-upgrade revisions retain their old reminder history. New edits leave legacy mode.
const edit=domain.revise(last,{...last,body:'补充背景。\n'+last.body})
assert.equal(edit.taskMode,'model')
const annotated={...edit,taskMode:'legacy'}
const changed={...domain.revise(annotated,{...annotated,body:'图纸改到2026-12-22'}),taskMode:'legacy'}
const legacyId=JSON.stringify(['chase',promise.p,scheduled.source.workId,
 [last.id,1,1,last.body.length],scheduled.when])
for(const id of [scheduled.id,legacyId]){
 const held={...promise,reminders:[{id,until:later}],ratings:[{id,day:now,useful:false}]}
 const revised=[held,moved[1],annotated]
 assert.equal(read(revised).active.length,0)
 assert.equal(read(revised).hidden[0].id,id)
 assert.equal(read(revised,later).top[0].useful,false)
 assert.equal(read([{...held,reminders:[{id,until:'dismissed'}]},moved[1],annotated],later).active.length,0)
 const rescheduled=read([held,moved[1],changed]).top[0]
 assert.equal(rescheduled.when,'2026-12-22')
 assert.notEqual(rescheduled.id,id)
 assert.equal(rescheduled.useful,undefined)
}
const strayReceipt=note('receipt','已收到示例科技的图纸',now,{parent:'missing'})
assert.equal(read([promise,strayReceipt]).brief.inspection,0)
assert.equal(read([{...promise,id:'missing'},strayReceipt]).brief.inspection,1)
console.log('Reminder continuity and restored follow-up targeting passed')

for(const title of ['本周五 评审','2026年12月18日 评审','2026/12/18 评审','评审 2026-12-18','2026-12-18 评审','周五 评审']){
 const entries=[upstream,chain,note('review','待办：'+title)]
 assert.equal(read(entries).top[0]?.type,'schedule',title)
 assert.equal(read([...entries,note('cancel','评审已取消',now,{time:'11:00'})]).active.length,0,title)
}
