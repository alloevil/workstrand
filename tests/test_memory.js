const assert=require('node:assert/strict')
const domain=require('../src/ontology')
const {workMemory}=require('../src/memory')
const day='2026-12-07'
const row=(id,body,extra={})=>({id,p:'Pilot',day,time:'10:00',title:'',body,...extra})
const run=(rows,date=day)=>workMemory(rows,date,{...domain,status:(x,q)=>x.states?.[q]||'pending'})
const types=rows=>run(rows).active.map(x=>x.type)
const {matchProject,extract,dueDate}=domain
const text='今天和设计部讨论了 AI+CAD，暂时放弃工艺生成，优先推进智能审图，下周约示例科技交流。'
assert.equal(matchProject(text,[]),'AI+CAD')
assert.equal(matchProject('Atlas and Pilot', ['Atlas','Pilot']),'')
assert.equal(matchProject('AtlasMap', ['Atlas']),'')
assert.equal(matchProject('#Atlas Pilot',['Pilot']),'Atlas')
const facts=extract(row('a',text))
assert.deepEqual(facts.items.map(o=>o.k),['decision','decision','todo'])
assert.deepEqual(facts.organizations,['设计部','示例科技'])
assert.equal(dueDate('截止2028年2月29日',day),'2028-02-29')
assert.equal(dueDate('截止2027年2月29日',day),'')
const note=row('m','Ship blue then call Pat',{knowledge:{decision:['Ship blue'],todo:['call Pat','fiction']}})
assert.deepEqual(extract(note).items.map(o=>o.v),['Ship blue','call Pat'])
assert.equal(extract({...note,knowledge:{decision:['Ship blue'],todo:['Ship blue then']}}).items.length,0)
assert.equal(extract({...note,knowledge:null,closed:['call Pat']}).items[0].done,true)
assert.equal(extract({...note,corrections:[{text:'call Pat',kind:''}]}).items.length,1)
const a=row('a','We prioritized speed.',{day:'2026-12-04'})
const b=row('b','We prioritized reliability.')
assert.deepEqual(types([a,b]),['priority'])
assert.deepEqual(types([a,{...b,p:'Other'}]),[])
assert.deepEqual(types([a,{...b,states:{[b.body]:'confirmed'}}]),[])
assert.deepEqual(types([a,{...b,states:{[b.body]:'stale'}}]),['stale'])
const task=row('t','We will send the draft tomorrow.',{day:'2026-12-04',parent:'a'})
assert.deepEqual(types([{...a,states:{[a.body]:'withdrawn'}},task]),['review'])
assert.deepEqual(types([task]),['overdue'])
assert.deepEqual(types([{...task,closed:[task.body]}]),[])
const held={...task,reminders:[{id:run([task]).top[0].id,until:'2026-12-08'}]}
assert.equal(run([held]).hidden.length,1)
assert.equal(run([{...task,ratings:[{id:run([task]).top[0].id,day,useful:false}]}]).top[0].useful,false)
assert.deepEqual(types([held]),[])
assert.equal(run([held],'2026-12-08').top.length,1)
assert.deepEqual(types([{...held,versions:[task]}]),['overdue'])
assert.deepEqual(types([row('w','下周联系样本组',{day:'2026-12-06'})]),['week'])
assert.deepEqual(types([row('w','下周联系样本组')]),[])
assert.deepEqual(types([row('u','TODO: Check',{day:'2026-11-30'})]),['quiet'])
assert.deepEqual(types([row('x','风险：缺样本',{day:'2026-12-08'}),row('y','风险：缺人',{wiki:true})]),[])
assert.deepEqual(types([row('o','Owner: A | 2026-12-01 | 2026-12-07\nOwner: B')]),[])
assert.deepEqual(types([row('o','Owner: A | 2026-12-01 | 2026-12-08\nOwner: B')]),['owner'])
assert.deepEqual(types([row('o','Owner: A | 2026-02-30\nOwner: B')]),[])
const many=run(Array.from({length:7},(_,i)=>({...task,id:String(i),p:i===6?'Other':'Pilot'})))
assert.equal(many.top.length,4)
assert.equal(new Set(many.top.slice(0,2).map(a=>a.source.x.p)).size,2)
console.log('Memory, evidence and attention checks passed')

// A reminder can cross an urgency boundary without losing its user-chosen date.
const {conditionTask,projectAnswer}=require('../src/memory')
const tomorrow='2026-12-08',later='2026-12-10'
const plan=row('plan','明天提交验收报告')
const reminder=run([plan]).active[0]
assert.equal(reminder.type,'tomorrow')
const postponed={...plan,reminders:[{id:reminder.id,until:later}]}
for(const d of [day,tomorrow,'2026-12-09']){
 assert.equal(run([postponed],d).active.length,0)
 assert.equal(run([postponed],d).hidden[0].until,later)
}
assert.equal(run([postponed],later).active[0].type,'overdue')
const change=row('delay','验收报告延期至周三',{time:'11:00'})
assert.equal(run([postponed,change],tomorrow).top[0].when,'2026-12-09')
const pending=row('rumor','同事猜测，验收报告已提交')
assert.deepEqual(types([pending]),['unverified'])
assert.deepEqual(types([{...pending,ignoredEvents:[pending.body]}]),[])
const clash=[row('x','验收报告已提交',{time:'11:00'}),row('y','验收报告已取消',{time:'11:00'})]
assert.deepEqual(types([plan,...clash]),['conflict','conflict','tomorrow'])
assert.deepEqual(types([plan,clash[0]]),[])
const gate=row('g','如果公差补齐，明天提交验收报告',{title:'📐 评审'})
const desk=(rows,d=day)=>run(rows,d).projects.get('Pilot')
const question=(rows,q,keyword='',d=day)=>projectAnswer(desk(rows,d),d,q,keyword)
const initial=desk([gate]),event=initial.events[0]
assert.equal(event.source.offset,5)
assert.equal(event.status,'waiting')
assert.deepEqual(types([gate]),[])
const alert=initial.reviewAlerts.get(event)
const scheduled={...gate,reminders:[{id:alert.id,until:tomorrow}]}
assert.equal(run([scheduled]).hidden.length,1)
assert.equal(run([scheduled],tomorrow).active[0].type,'conditional')
const create=(action,deadline)=>conditionTask(event,action,deadline,day,'待办：',extract)
for(const action of ['','明天提交报告','如果通过，提交报告','提交报告\n报告已完成','提交报告。风险：缺页']){
 assert.equal(create(action,tomorrow),undefined,action)
}
for(const deadline of ['','2026-12-01','2027-02-29','not a date'])assert.equal(create('提交验收报告',deadline),undefined)
const child={...create('提交验收报告',tomorrow),id:'child',time:'11:00'}
assert.equal(child.parent,gate.id)
assert.equal(child.title,'待办：2026-12-08 提交验收报告')
assert.equal(desk([child,scheduled]).events[0].status,'activated')
assert.deepEqual(types([child,scheduled]),['tomorrow'])
assert.equal(question([child,gate],'review').length,0)
assert.equal(question([child,gate],'week')[0].when,tomorrow)
assert.equal(question([child,gate],'changes')[0].related.x.id,'g')
assert.equal(desk([child,gate,row('finish','验收报告已提交',{time:'12:00'})]).tasks.length,0)
for(const other of [{p:'Other'},{versions:[{}]},{demo:true},{wiki:true},{day:tomorrow},{parent:'missing'}]){
 assert.equal(desk([{...child,...other},gate]).events[0].status,'waiting')
}
assert.equal(desk([child,{...gate,versions:[{}]}]).events[0].status,'waiting')
assert.equal(desk([gate,child,{...child,id:'other'}]).events[0].status,'conflict')
const rows=[plan,change,row('away','TODO: private note',{p:'Other'}),row('wiki','TODO: private note',{wiki:true}),
 row('future','TODO: private note',{day:tomorrow}),row('ok','决定：抽查',{states:{'决定：抽查':'confirmed'}}),
 row('maybe','决定：全检'),row('old','决定：重做',{states:{'决定：重做':'stale'}}),
 row('owner','Owner: Jules | 2026-12-07 | 2026-12-08'),row('r','风险：缺页')]
assert.equal(question(rows,'tasks','private').length,0)
assert.equal(question(rows,'decisions').length,1)
assert.equal(question(rows,'decisions')[0].source.x.id,'ok')
assert.equal(question(rows,'changes','报告')[0].before,tomorrow)
assert.equal(question(rows,'tasks')[0].related.x.id,'delay')
assert.equal(question(rows,'progress').length,1)
assert.equal(question(rows,'progress','','2026-12-14').length,0)
assert.equal(question(rows,'owners','JULES').length,1)
assert.equal(question(rows,'owners','',tomorrow).length,0)
assert.equal(question(rows,'risks').length,1)
assert.equal(question(rows,'overdue','',later).length,1)
assert.equal(question(rows,'unknown').length,0)
assert.deepEqual(extract(row('p','We postponed automatic dimensioning, we prioritized drawing review.')).items.map(i=>i.k),['decision','decision'])
console.log('Review queue, deferred reminders, condition activation and project questions passed')
