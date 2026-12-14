import assert from 'node:assert/strict'
import {roadmap} from '../src/progress.ts'
import {discover,events} from '../src/signals.ts'
import ontology from '../src/ontology.js'
const {extract}=ontology
const zh=roadmap(a=>a), en=roadmap((a,b)=>b)
const meta=rows=>rows.map(({id,state,page,args,newRelease})=>[id,state,page,args,newRelease])
assert.deepEqual(meta(zh),meta(en))
assert.equal(new Set(zh.map(x=>x.id)).size,26)
assert.deepEqual(['done','partial','check','next'].map(k=>zh.filter(x=>x.state===k).length),[21,1,4,0])
assert.deepEqual(zh.filter(x=>x.newRelease).map(x=>x.id),['language','impact','context','release'])
for(const x of [...zh,...en]){
 assert.ok(x.group&&x.title&&x.now&&x.detail)
 if(x.page!==undefined)assert.ok(Number.isInteger(x.page)&&x.page>=0&&x.page<=8)
}
for(const x of en)assert.doesNotMatch(x.now+x.title+x.detail,/\p{Script=Han}/u)
const status=(x,q)=>x.decisions?.filter(v=>v.quote===q).at(-1)?.state||'pending'
const risk='风险：交付延期',lesson='经验：先做验证'
const a={id:'a',p:'A',day:'2026-12-01',title:'交付',body:['厂商：示例供应商',risk,lesson].join('\n')}
const b={...a,id:'b',p:'B'}
const scan=(...rows)=>discover(rows,extract,status)
assert.deepEqual(scan(a,b).map(g=>g.kind).sort(),['insight','org','risk'])
assert.equal(scan(a,{...b,p:'A'},{...b,wiki:true},{...b,p:''}).length,0)
for(const state of ['withdrawn','stale']){
 const groups=scan(a,{...b,decisions:[{quote:risk,state}]})
 assert.deepEqual(groups.map(g=>g.kind).sort(),['insight','org'])
}
assert.equal(scan(a,{...b,body:'厂商：示例供应商技术\n风险：延期交付'}).length,0)
assert.equal(scan({...a,body:'Vendor: Acme; Risk: Missed deadline. Lesson: Check early.'},{...b,body:'Vendor: ACME; Risk: Missed deadline. Lesson: Check early.'}).length,3)
const quote='决定：先做抽检'
const old={...a,title:quote,decisions:[{quote,state:'confirmed',at:'2026-12-02T11:00:00'},{quote,state:'withdrawn',at:'2026-12-03T11:00:00',replacedBy:'b'}]}
const newer={...b,p:'A',day:'2026-12-03',title:'决定：全量验收',body:'决定：独立复核',replaces:{id:'a',quote}}
const timeline=(...rows)=>events(rows,extract,status)
const log=timeline(old,newer)
assert.deepEqual(log.map(e=>e.kind),['supersede','replace','note','confirmed','note'])
assert.equal(log.some(e=>e.missing),false)
assert.equal(log.at(-1).current,'withdrawn')
assert.equal(timeline(old)[0].missing,true)
assert.equal(timeline(newer)[0].missing,true)
assert.equal(timeline(old,{...newer,p:'B'}).filter(e=>e.missing).length,2)
assert.equal(timeline({...old,title:'记录已更改'})[0].current,'stale')
assert.equal(timeline({...old,wiki:true}).length,0)
console.log('V16 bilingual progress, cross-project signals and replacement history passed')
