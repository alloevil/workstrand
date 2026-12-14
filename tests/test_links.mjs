import assert from 'node:assert/strict'
import {clips,linkPairs,ref} from '../src/links.ts'
import ontology from '../src/ontology.js'
const note=(id,p,body)=>({id,p,body,day:'2026-12-10',title:id})
const a=note('a','FAQ','风险：训练集的标注规则不一致')
const b=note('b','Samples','风险：样本标签口径不统一')
const c=note('c','Samples','Risk: Sample labels follow different standards.')
const scan=rows=>clips(rows,ontology.extract,(x,q)=>x.decisions?.find(r=>r.quote===q)?.state||'pending')
const links=(rows,extra)=>linkPairs(rows,scan(rows),extra)
const pair=links([b,a])[0]
assert.equal(pair.shared.length,3)
assert.equal(pair.left.id,'a')
assert.equal(links([a,c]).length,1)
for(const other of [{...b,p:a.p},{...b,body:a.body},{...b,wiki:true},{...b,body:'风险：样本标签口径不统一，已解决'},{...b,body:'风险：数据集不足'},{...b,body:'经验：样本标签口径不统一'},{...b,body:'风险：样本标签口径不统一'+'x'.repeat(240)}]){
 assert.equal(links([a,other]).length,0)
}
for(const state of ['withdrawn','stale'])assert.equal(links([a,{...b,decisions:[{quote:b.body,state}]}]).length,0)
const event={action:'accepted',at:new Date().toISOString(),refs:[ref(pair.left),ref(pair.right)],reason:'same rule',model:false}
const reviewed={...a,linkReviews:[event]}
assert.equal(links([reviewed,b])[0].history.at(-1).action,'accepted')
for(const changed of [{...b,versions:[b]},{...b,p:'Other'},{...b,body:b.body+'了'}]){
 assert.equal(links([reviewed,changed])[0].history.length,0)
}
const reopened={...a,linkReviews:[event,{...event,action:'pending'},{...event,action:'dismissed'}]}
assert.equal(links([reopened,b])[0].history.length,3)
assert.equal(links([reopened,b])[0].history.at(-1).action,'dismissed')
const m=note('m','Other','风险：多轮复查标准未对齐')
const extra=[scan([a,m]).map(ref)]
assert.equal(links([a,m]).length,0)
assert.equal(links([a,m],extra)[0].model,true)
assert.equal(links([a,{...m,versions:[m]}],extra).length,0)
assert.equal(links([{...a,linkReviews:[{...event,refs:extra[0],model:true}]},m])[0].history.length,1)
const many=Array.from({length:250},(_,i)=>note('n'+i,'p'+i,a.body+i))
assert.equal(links(many).length,100)
console.log('Offline matching, cross-language pairs, exclusions, review history, model pairs and stale links OK')

const {comparison}=await import('../src/links.ts')
const poolOf=n=>Array.from({length:n},(_,i)=>({kind:'risk',id:i}))
const windows=comparison(poolOf(55),poolOf(60))
assert.equal(windows.length,9)
assert.equal(windows.reduce((s,w)=>s+(w.length-20)*20,0),55*60)
assert.equal(comparison(poolOf(11),[{kind:'insight'}]).length,0)
