const {extract,dueDate}=require('../src/ontology')
const assert=require('node:assert/strict')
const fs=require('node:fs'),vm=require('node:vm')
const script=fs.readFileSync('src/language.js','utf8')
for(const [raw,expected] of [['zh-Hant-HK','zh-TW'],['zh-CN','zh'],['zh_TW','zh-TW'],['ja-JP','ja'],['ko','ko'],['de-DE','de'],['es-ES','es'],['fr-CA','fr'],['pt','en']]){
 const context={navigator:{language:raw},localStorage:{getItem:()=>null},document:{documentElement:{dataset:{}}},matchMedia:()=>({matches:false}),catalogs:{}}
 vm.runInNewContext(script,context)
 assert.equal(context.WSLocale.selected,expected)
}
for(const lang of ['zh-TW','ja','ko','de','fr','es']){
 const dict=JSON.parse(fs.readFileSync('locales/'+lang+'.json','utf8'))
 const x=extract({title:dict['Decision: Compress images first.'],body:dict['TODO: Retest Friday.']})
 assert.deepEqual(x.items.map(x=>x.k),['decision','todo'])
 assert.equal(dueDate(x.items[1].v,'2026-12-14'),'2026-12-18',lang)
}
for(const [title,k] of [['Task: Retest tomorrow.','todo'],['决定：处理 blocker','decision'],['Decision: Review risk tomorrow','decision'],['风险：task: missing','risk'],['依赖：Task | Decision',undefined]]){
 assert.equal(extract({title,body:''}).items[0]?.k,k)
}
console.log('Locale selection, sample tasks, relative dates and label priority OK')
