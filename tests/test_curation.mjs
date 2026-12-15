import assert from 'node:assert/strict'
import {block,plan,validSection} from '../src/curation.ts'
import ontology from '../src/ontology.js'
const {extract,revise}=ontology
const source={id:'n',p:'FAQ',title:'评审',day:'2026-12-01',body:'决定：沿用样本\n待办：核对清单\n风险：数据不足'}
const decision='决定：沿用样本'
const other={...source,id:'m',p:'Samples'}
const status=(x,q)=>x.decisions?.filter(d=>d.quote===q).at(-1)?.state||'pending'
const run=(rows,lang='zh')=>plan(rows,'FAQ',lang,extract,status)
const start=run([source,other])
assert.equal(start.added.length,3)
assert.equal(start.next.entries[0].verified,false)
assert.ok(validSection(start.next))
assert.ok(!validSection({...start.next,entries:[{}]}))
assert.ok(!validSection({...start.next,lang:'??'}))
assert.match(run([source],'en').body,/Unverified/)
const doc={...source,id:'wiki',title:'Digest',wiki:true,body:'手写前言\n'+start.body+'\n个人备注',curated:start.next}
assert.equal(run([doc,source],'en').changed,false)
assert.equal(run([doc,source],'en').next.lang,'zh')
assert.equal(run([doc,source]).body,doc.body)
const updated={...source,closed:['待办：核对清单'],decisions:[{quote:decision,state:'withdrawn'}]}
const patch=run([doc,updated])
assert.equal(patch.added.length,0)
assert.deepEqual(patch.reasons,['withdrawn','completed'])
assert.equal(patch.next.entries.length,1)
assert.ok(patch.body.includes('手写前言')&&patch.body.includes('个人备注'))
assert.ok(!patch.body.includes(decision))
const saved=revise(doc,{...doc,body:patch.body,curated:patch.next})
assert.equal(saved.versions[0].body,doc.body)
assert.equal(run([updated,saved]).changed,false)
assert.equal(run([saved]).reasons[0],'missing')
const edited=revise(source,{...source,title:'新标题'})
assert.ok(run([doc,edited]).reasons.every(k=>k==='edited'))
for(const state of ['confirmed','stale']){
 const next=run([doc,{...source,decisions:[{quote:decision,state}]}])
 assert.equal(next.reasons[0],state==='confirmed'?'review':'stale')
 assert.equal(next.added.length,state==='confirmed'?1:0)
}
for(const body of ['用户手写',doc.body.replace('核对清单','手写修正'),doc.body+block(start.next)]){
 const preview=run([{...doc,body},updated])
 assert.ok(preview.conflict)
 assert.equal(preview.body,body)
}
assert.ok(run([doc,{...doc,id:'two'},source]).conflict)
assert.equal(run([source,{...doc,curated:undefined}]).doc,undefined)
console.log('Wiki plans, versioning, changed sources, hand edits and review states OK')

const earlier={...source,taskMode:'legacy',title:'Notes',body:'明天提交审图报告'}
const delay={...earlier,id:'delay',day:'2026-12-02',body:'审图报告延期至周五'}
const view=ontology.replayEvents([earlier,delay],delay.day)
const highlights=plan([earlier,delay],'FAQ','zh',view.extract,status)
assert.equal(highlights.next.entries[0].workId,view.events[0].workId)
assert.match(highlights.body,/2026-12-04/)

const paused={...earlier,body:'尺寸验证因样本不足暂停'}
const supplied={...delay,body:'样本已补齐'}
const resumed={...delay,id:'restart',day:'2026-12-03',body:'尺寸验证已恢复推进'}
const projected=(...rows)=>plan(rows,'FAQ','zh',ontology.replayEvents(rows,resumed.day).extract,status)
assert.match(projected(paused).body,/ · 受阻/)
assert.match(projected(paused,supplied).body,/ · 可核对恢复/)
assert.match(projected(paused,supplied,resumed).body,/ · 已恢复推进/)
assert.ok(validSection(projected(paused,supplied).next))
