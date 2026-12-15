const assert=require('node:assert/strict')
const domain=require('../src/ontology')
const {workMemory}=require('../src/memory')
const day='2026-12-07'
const row=(id,body,extra={})=>({id,p:'Pilot',day,time:'10:00',title:'',body,taskMode:'legacy',...extra})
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
assert.deepEqual(types([{...held,body:held.body+'\nBackground',versions:[task]}]),[])
assert.deepEqual(types([{...held,p:'Changed',versions:[task]}]),['overdue'])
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
const child={taskMode:'legacy',...create('提交验收报告',tomorrow),id:'child',time:'11:00'}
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

// Simulated work week. Dates are local days, independent of the machine clock.
const partner=row('promise','示例科技承诺周五提供复核报告')
const receive=row('receipt','已收到示例科技的复核报告',{day:'2026-12-11'})
const blocked=row('paused','智能审图验证因图纸样本不足暂停')
const supply=row('ready','图纸样本已经补齐',{day:'2026-12-08'})
const waiting=row('wait','等待样本组反馈抽检结果')
const late='2026-12-12'
assert.equal(desk([partner]).tasks[0].flow.actor,'示例科技')
assert.equal(desk([partner]).tasks[0].when,'2026-12-11')
assert.equal(run([partner],late).active[0].type,'chase')
assert.equal(run([partner,receive],late).active[0].type,'inspect')
assert.equal(desk([partner,receive],late).events[0].type,'received')
assert.equal(desk([partner,receive],late).tasks[0].phase,'received')
for(const receipt of [{p:'Other'},{demo:true},{wiki:true},{body:'已收到其他公司的复核报告'},
                       {body:'听说，已收到示例科技的复核报告'},{body:'如果已收到示例科技的复核报告，通知项目组'}]){
 assert.equal(desk([partner,{...receive,...receipt}],late).tasks[0].phase,undefined)
}
const otherPartner=row('another','伙伴科技承诺周五提供复核报告')
assert.equal(desk([partner,otherPartner,receive],late).tasks.find(t=>t.phase!=='received').flow.actor,'伙伴科技')
assert.equal(desk([partner,{...partner,id:'again'},receive],late).events[0].status,'ambiguous')
assert.equal(run([blocked],day).active[0].type,'blocked')
const ready=run([blocked,supply],tomorrow)
assert.equal(ready.active[0].type,'resume')
assert.equal(ready.active[0].related.x.id,'ready')
assert.equal(ready.projects.get('Pilot').tasks.length,1)
for(const bad of [{day:'2026-12-01'},{p:'Elsewhere'},{body:'可能，图纸样本已补齐'},
                  {ignoredEvents:[supply.body]},{body:'复测样本已补齐'}]){
 const alerts=run([blocked,{...supply,...bad}],tomorrow).active
 assert.ok(alerts.some(a=>a.type==='blocked'))
 assert.ok(!alerts.some(a=>a.type==='resume'))
}
const finished=row('end','智能审图验证已完成',{day:'2026-12-09'})
assert.equal(run([blocked,supply,finished],late).active.length,0)
const fresh=row('unrelated','今天开了例会',{day:'2026-12-14'})
assert.equal(run([waiting,fresh],'2026-12-14').active[0].type,'chase')
assert.equal(run([row('silent','待办：复查验收清单'),fresh],'2026-12-14').active[0].type,'quiet')
assert.equal(desk([row('en','Acme promised to send the checklist by Friday.')]).tasks[0].flow.actor,'Acme')
assert.equal(desk([row('en','Acme promised to send the checklist by Friday.'),row('got','Received the checklist from Acme.',{day:tomorrow})],tomorrow).tasks[0].phase,'received')
console.log('Commitments, receipts, scoped dependency signals and inactive work passed')
const followed=row('followed','已催办示例科技的复核报告',{day:late})
assert.equal(run([partner,followed],'2026-12-14').active.length,0)
assert.equal(run([partner,followed],'2026-12-15').active[0].type,'chase')
assert.equal(run([partner,followed],late).brief.waiting,1)
const resumed=row('resumed','智能审图验证已恢复推进',{day:'2026-12-09'})
assert.equal(run([blocked,supply,resumed],late).active.length,0)
assert.equal(desk([blocked,supply,resumed],late).tasks[0].phase,'resumed')
assert.equal(ready.brief.ready,1)
assert.equal(ready.brief.blocked,0)
assert.equal(run([blocked,supply,resumed],resumed.day).brief.changes[0].event.type,'resumed')
assert.equal(question([blocked,supply],'blocked','样本',tomorrow)[0].state,'resume')
assert.equal(question([partner],'waiting','示例',tomorrow)[0].state,'promise')
const crossing=require('../src/ontology').periodWork([blocked,supply,resumed],tomorrow,tomorrow,'Pilot',late)
assert.equal(crossing.tasks[0].ready.x.id,supply.id)
assert.ok(crossing.tasks[0].carry)
const dependency=row('needed','Dimension validation is blocked by missing annotation samples.')
const available=row('arrived','Annotation samples are ready.',{day:tomorrow})
const riskOfSameName=row('hazard','Risk: Annotation samples.')
const checkSupply=desk([riskOfSameName,dependency,available],tomorrow)
assert.equal(checkSupply.risks.length,1)
assert.equal(checkSupply.tasks[0].ready.x.id,available.id)
assert.equal(checkSupply.events[0].status,'suggested')

// Stage three: one evidence trail, explicit acceptance and a reversible return.
const laterPromise=row('later','示例科技承诺下周二提供复核报告',{day:tomorrow})
const extended=desk([partner,laterPromise],late)
assert.equal(extended.tasks.length,1)
assert.equal(extended.tasks[0].when,'2026-12-15')
assert.equal(extended.tasks[0].workId,desk([partner]).tasks[0].workId)
assert.equal(extended.events[0].before,'2026-12-11')
assert.equal(desk([partner,{...laterPromise,ignoredEvents:[laterPromise.body]}],late).tasks.length,2)
assert.equal(desk([partner,otherPartner,laterPromise],late).tasks.length,2)
for(const body of ['复核报告延期至下周二','示例科技的复核报告改到下周二']){
 assert.equal(desk([partner,{...laterPromise,body}],late).tasks[0].when,'2026-12-15')
}
const accept=row('ok','已验收通过示例科技的复核报告',{day:late})
const reject=row('reject','已退回示例科技的复核报告',{day:late})
assert.equal(desk([partner,accept],late).tasks.length,1)
assert.equal(desk([partner,receive,accept],late).tasks.length,0)
assert.equal(desk([partner,receive,reject],late).tasks[0].phase,'rejected')
assert.equal(run([partner,receive,reject],late).active[0].type,'chase')
assert.equal(desk([partner,receive,{...reject,body:'更正，收到的是旧版，复核报告还没收到'}],late).tasks[0].phase,'rejected')
assert.equal(desk([partner,{...receive,body:receive.body+'。后来发现是旧版。'}],late).tasks[0].phase,undefined)
assert.equal(desk([partner,receive,accept,reject],late).tasks[0].phase,'received')
const previous=row('prev','待办：2026-12-16 提交复核报告',{day:'2026-12-11'})
const period=domain.periodWork([previous],'2026-12-14','2026-12-20','Pilot','2026-12-14')
assert.equal(period.tasks[0].when,'2026-12-16')
assert.ok(period.tasks[0].carry)
const missing=row('missing','更正，图纸样本仍不足',{day:late})
assert.equal(run([blocked,supply,missing],late).brief.ready,0)
assert.equal(run([blocked,supply,missing],late).brief.blocked,1)
assert.equal(desk([plan,row('start','验收报告已开始推进',{day:tomorrow})],late).tasks[0].phase,'started')

// Colloquial and contextual language must remain local to one live project.
const informal=row('talk','示例科技说周五前会把复核报告发我。')
assert.equal(desk([informal]).tasks[0].flow.mode,'promise')
assert.equal(desk([informal]).tasks[0].when,'2026-12-11')
assert.equal(desk([row('ask','等示例科技回一下复核报告。')]).tasks[0].flow.actor,'示例科技')
assert.equal(desk([row('stall','设计部那边还在等图纸，所以尺寸验证先放一放。')]).tasks[0].flow.dependency,'图纸')
const short=row('short','别名：小示 = 示例科技',{day:'2026-12-06'})
const reply={...receive,body:'复核报告收到了，小示今天发的。'}
assert.equal(desk([short,informal,reply],late).tasks[0].phase,'received')
for(const a of [{...short,p:'Other'},{...short,day:late},{...short,demo:true},{...short,wiki:true}]){
 assert.notEqual(desk([a,informal,reply],late).tasks[0].phase,'received')
}
const collision={...short,id:'other',body:'别名：小示 = 伙伴科技'}
assert.notEqual(desk([short,collision,informal,reply],late).tasks[0].phase,'received')
const implied=row('pronoun','他们改到下周二了',{day:tomorrow})
const prompt=desk([partner,implied],late)
assert.equal(prompt.tasks[0].when,'2026-12-11')
assert.equal(prompt.events[0].status,'ambiguous')
assert.equal(prompt.events[0].options.length,1)
const link=prompt.events[0].options[0]
const confirmed={...implied,eventLinks:[{id:partner.id,text:implied.body,version:link.version,offset:link.offset,length:link.length}]}
assert.equal(desk([partner,confirmed],late).tasks[0].when,'2026-12-15')
assert.equal(desk([{...partner,versions:[{}]},confirmed],late).events[0].status,'stale')
assert.equal(desk([partner,otherPartner,implied],late).events[0].options.length,2)
for(const body of ['如果示例科技说周五前会把复核报告发我','听说示例科技说周五前会把复核报告发我','示例科技可能周五发我复核报告','示例科技说周五前会把复核报告发我？']){
 assert.ok(!desk([{...informal,body}]).tasks.some(t=>t.flow))
}
const phrase='清单交由蓝鲸周五捎来'
const frame={quote:phrase,mode:'promise',actor:'蓝鲸',topic:'清单',date:'周五'}
const inferred=row('model',phrase,{knowledge:{candidate:frame}})
const review={version:1,accepted:true,project:'Pilot',day,candidate:frame}
assert.equal(desk([inferred]).tasks.length,0)
assert.deepEqual(extract(inferred).candidate,frame)
assert.equal(desk([{...inferred,interpretation:review}]).tasks[0].when,'2026-12-11')
for(const change of [{version:2},{accepted:false},{project:'Other'},{candidate:{...frame,actor:'别家'}},{candidate:{...frame,mode:'completed'}}]){
 assert.equal(desk([{...inferred,interpretation:{...review,...change}}]).tasks.length,0)
}
console.log('Colloquial statements, scoped aliases, explicit context links and reviewed model suggestions passed')

require('./test_attention')
