const assert=require('node:assert/strict')
const {createIndex,extract,graph,dueDate}=require('../src/ontology')
const day='2026-12-13'
assert.equal(dueDate('下周三',day),'2026-12-16')
assert.equal(dueDate('next Friday',day),'2026-12-18')
assert.equal(dueDate('今天',day),day)
assert.equal(dueDate('2026-02-29',day),'')
assert.equal(dueDate('2027-01-03',day),'2027-01-03')
const event=(id,body,dt=day)=>({id,title:'评审 @甲',body,p:'FAQ',day:dt,time:'11:11'})
const a=event('a','厂商：甲。决定先试用。准确率：75%。待办：明日验收。','2026-12-01')
const b=event('b','厂商：甲。决定先试用。准确率：90%。明天开会。')
const calc=createIndex(),first=calc([a],day)
assert.equal(first.stale.length,1)
assert.equal(first.tasks[0].when,'2026-12-02')
let k=calc([a,b],day)
assert.equal(k.stale.length,0)
assert.equal(k.changes.length,1)
assert.equal(k.changes[0].current.value,'90%')
assert.equal(k.meetings[0].when,'2026-12-14')
assert.equal(k.pages.find(p=>p.type==='org').facts.find(o=>o.k==='decision').refs.length,2)
assert.ok(graph([a]).objects.some(x=>x.type==='Organization'))
const edited={...b,aliases:[{name:'甲',as:'甲（内容）'}],body:'会议已取消。'}
k=calc([a,edited],day)
assert.equal(k.pages.filter(p=>p.type==='person').length,2)
assert.equal(k.changes.length,0)
assert.equal(k.meetings.length,0)
assert.equal(calc([edited],day).pages.filter(p=>p.type==='org').length,0)
assert.equal(calc([{...a,closed:['待办：明日验收']}],day).tasks.length,0)
assert.equal(calc([],day).pages.length,0)
console.log('Entity, date, deduplication, evidence and briefing tests passed')
const html=require('node:fs').readFileSync('dist/index.html','utf8')
for(const lang of ['en','zh']){
 const code=html.split('id="'+lang+'-app">')[1].split('</script>')[0]
 const els={}
 require('node:vm').runInNewContext(code.slice(0,code.lastIndexOf('init()'))+`
 const v1={...seed.find(x=>x.id==='review1')}
 const sentence=extract(v1).items.find(o=>o.k==='decision').v
 assert.equal(decisionStatus(v1,sentence),'pending')
 const rec={version:1,quote:sentence,at:new Date().toISOString(),state:'confirmed',reason:'test',options:'',owner:'',reviewer:''}
 const accepted=normalize([{...v1,decisions:[rec]}])[0]
 assert.equal(decisionStatus(accepted,sentence),'confirmed')
 assert.equal(decisionStatus(accepted,'other'),'pending')
 assert.equal(decisionStatus(revise(accepted,{...accepted,title:'changed'}),sentence),'stale')
 assert.equal(decisionStatus({...accepted,decisions:[rec,{...rec,state:'withdrawn'}]},sentence),'withdrawn')
 assert.equal(graph([accepted]).objects.filter(v=>v.type==='DecisionReview').length,1)
 assert.throws(()=>normalize([{...accepted,decisions:[{}]}]))
 practice=true;data=normalize(seed);refreshIndex()
 const changesForPilot=eventView.events.filter(e=>e.source.x.p==='AI+CAD'&&e.status==='applied')
 assert.equal(changesForPilot.length,5)
 const focus=workMemory(data,today,{view:eventView,dueDate,relativeDay,status:decisionStatus})
 const deliveryAlert=focus.top.find(a=>a.source.x.id==='report-start')
 assert.equal(deliveryAlert.type,'chase')
 assert.equal(deliveryAlert.insight.slips.map(e=>e.source.x.id).join(','),'vendor-promise,report-shift')
 assert.equal(deliveryAlert.insight.paths.length,2)
 assert.equal(deliveryAlert.insight.paths[1].edges.length,2)
 assert.ok(focus.top.some(a=>a.type==='today'))
 assert.ok(focus.active.some(a=>a.insight?.idle?.days===16))
 assert.equal(changesForPilot.find(e=>e.type==='completed').daysEarly,2)
 assert.ok(knowledge.meetings.length && knowledge.stale.length && knowledge.changes.length)
 topic='project:'+demoProject
 const current=knowledge.pages.find(v=>v.key===topic)
 assert.ok(current.metrics.size)
 assert.ok(knowledge.changes.some(c=>c.current.value==='90%'))
 assert.ok(knowledge.meetings.some(o=>o.x.id==='review2'))
 assert.ok(overviewText().length)
 practice=false;refreshIndex()
 assert.equal(knowledge.pages.length,0)
 assert.equal(knowledge.tasks.length,0)
 `,{assert,english:lang==='en',uiLocale:lang,location:{},innerWidth:1200,window:new EventTarget(),document:{addEventListener(){},getElementById:id=>els[id]??={},querySelector:()=>({})},setInterval(){},heading:{},center:{},rail:{style:{}}})
 console.log(lang,'Wiki + briefing OK')
}
const {webcrypto}=require('node:crypto')
const ctx={crypto:webcrypto,TextDecoder,TextEncoder,Blob}
const js=require('node:fs').readFileSync('src/bridge.js','utf8')
require('node:vm').runInNewContext(js.slice(js.indexOf('async function backupKey')),ctx)
async function checkVault(){
 const message='知识库 snapshot'
 const file=await ctx.protect(new TextEncoder().encode(message),'temporary test password')
 assert.equal(new TextDecoder().decode(await ctx.unlock(file,'temporary test password')),message)
 await assert.rejects(ctx.unlock(file,'bad password'))
 console.log('Backup roundtrip and incorrect password OK')
}
checkVault().catch(e=>{console.error(e);process.exitCode=1})

require('./test_browser_writes')
