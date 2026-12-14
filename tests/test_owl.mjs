import assert from 'node:assert/strict'
import {snapshotFacts} from '../src/owl.ts'
import {infer} from '../src/temporal.ts'
const rows=[
 '多值关系：校对台 | 类型 | 编辑工具 | 2026-12-08',
 'Multi relation: 编辑工具 | subclass | 软件',
 '多值关系：软件 | 互斥 | 设备',
 '关系：校对台 | 维护方 | 编辑组 | 2026-12-01 | 2026-12-08',
 '规则：使用 | 维护方 | 支持团队'
].map((body,i)=>({id:'example-'+i,day:'2026-12-01',p:'FAQ',title:'Example',body}))
rows.push({...rows[0],p:'Other',id:'unrelated'})
const snapshot=day=>snapshotFacts(infer(rows,'2026-12-'+day,'FAQ').active)
const at=snapshot('08')
assert.deepEqual(at.map(x=>x.fact[0]).sort(),['chain','disjoint','sub','type'])
assert.deepEqual(snapshot('07').map(x=>x.fact[0]).sort(),['chain','disjoint','sub','triple'])
assert.equal(at.find(x=>x.fact[0]==='type').proof[0].id,'example-0')
assert.deepEqual(snapshotFacts([{conflict:true,kind:'relation'}]),[])
console.log('Dated OWL inputs, project scope and sources OK')
