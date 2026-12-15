// Run after python build.py. Tests pure domain functions in both languages.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict')
const {makeEventEngine}=require('../src/events')
const html=fs.readFileSync('dist/index.html','utf8')
for(const lang of ['en','zh']){
 const code=html.split('id="'+lang+'-app">')[1].split('</script>')[0]
 const source=fs.readFileSync('src/ontology.js','utf8')
 const ctx={makeEventEngine,workstrandCapture:require('../backend/capture.json')}
 vm.runInNewContext(source,ctx)
 let note={id:'n1',title:'评审 @甲',body:'决定先试验。TODO: Call @EditorA. Risk: Delay.',p:'P'}
 const info=ctx.extract(note)
 assert.deepEqual([...info.items.map(v=>v.k)],['decision','todo','risk'])
 assert.equal(info.people.length,2)
 const updated=ctx.revise(note,{...note,title:'评审 @甲 内容组'})
 assert.equal(updated.versions[0].title,note.title)
 updated.corrections=[{text:info.items[0].v,kind:'insight'}]
 const graph=ctx.graph([updated,{...note,id:'n2',parent:'n1'}])
 assert.ok(graph.relations.some(r=>r.type==='follows'&&r.to==='n1'))
 const memory=graph.objects.find(x=>x.type==='Memory')
 assert.equal(memory.origin,'user')
 assert.equal(memory.kind,'insight')
 for(const fact of graph.objects.filter(o=>o.type==='Memory')){
   const ev=graph.objects.find(o=>o.id===fact.id+':quote')
   const event=graph.objects.find(o=>o.id===ev.note)
   assert.equal(event.text.slice(ev.start,ev.end),fact.text)
   assert.equal(event.version,ev.version)
 }
 console.log(lang,'OK')
}

// Test the period calculations, markup and report boundaries without a browser.
for (const lang of ['zh','en']){
 const code=html.split('id="'+lang+'-app">')[1].split('</script>')[0]
 const dates=code.split('\n').filter(l=>l.startsWith('const date=')||l.startsWith('const dayObj=')||l.startsWith('const word=')).join('\n')
 const app=code.slice(code.indexOf('// Period navigation'),code.indexOf('// Read-only projections'))
 const rows=[
  {day:'2024-01-31',p:'A',title:'exclude'},
  {day:'2024-02-04',p:'A',title:'alpha'},
  {day:'2024-02-29',p:'B',title:'beta'},
  {day:'2024-03-01',p:'B',title:'exclude'}]
 const ctx={modelButton:()=>"",location:{},english:lang==='en',uiLocale:lang==='en'?'en-US':'zh-CN',day:'2024-02-29',
  logs:()=>rows.map((x,i)=>({...x,id:String(i),body:'',time:'10:00'})),projects:()=>['A','B'],extract:()=>({items:[]}),tag:()=>'',demo:()=>'',chips:()=>'',color:()=>'blue',esc:x=>x,i:x=>x,B:(s,f,c)=>'<button class="'+c+'">'+s+'</button>',
  center:{},rail:{},heading:{},local:false,practice:false,periodWork:require('../src/ontology').periodWork,pendingTasks:()=>[],nameOf:x=>x,
  remember(){},recall(){},modal:{close(){}},nav(){},run:(q,list,txt)=>{ctx.report=txt}}
 vm.createContext(ctx)
 vm.runInContext(dates+'\n'+app,ctx)
 const check=(d,m,a,b)=>assert.deepEqual(Array.from(ctx.bounds(d,m)),[a,b])
 check('2024-02-12','month','2024-02-01','2024-02-29')
 check('2023-02-12','month','2023-02-01','2023-02-28')
 check('2027-01-03','week','2026-12-28','2027-01-03')
 check('2026-03-09','week','2026-03-09','2026-03-15')
 assert.equal(ctx.monthShift('2024-01-31',1),'2024-02-29')
 assert.equal(ctx.monthShift('2025-01-31',-1),'2024-12-31')
 ctx.goPeriod('month')
 ctx.summarizePeriod()
 assert.equal(ctx.periodRows().length,2)
 assert.match(ctx.report,/alpha/);assert.match(ctx.report,/beta/);assert.doesNotMatch(ctx.report,/exclude/)
 vm.runInContext("periodProject='A'",ctx);ctx.summarizePeriod();assert.doesNotMatch(ctx.report,/beta/)
 vm.runInContext("periodProject=''",ctx);ctx.goPeriod('week')
 assert.deepEqual(Array.from(ctx.bounds(ctx.day,'week')),['2024-02-26','2024-03-03'])
 ctx.selectRange('2024-02-04','2024-02-29');assert.equal(ctx.periodRows().length,2)
 ctx.turnPeriod(1);assert.equal(ctx.day,'2024-03-01')
 console.log(lang,'period tests OK')
}

// Exercise the actual first-entry example embedded in each generated language.
for (const lang of ['zh','en']) {
 const script=html.split('id="'+lang+'-app">')[1].split('</script>')[0]
 const fill=script.slice(script.indexOf('function fillExample()'),script.indexOf('function follow(id)'))
 const guess=script.slice(script.indexOf('function guess(t)'),script.indexOf('function pendingTasks'))
 const ctx={makeEventEngine,workstrandCapture:require('../backend/capture.json'),draft:'',project:'',linked:'',projects:()=>[],word:(zh,en)=>lang==='zh'?zh:en,
  $:()=>({focus(){},dispatchEvent(){}}),remember(){},syncDay(){},Event:class {}}
 vm.runInNewContext(fs.readFileSync('src/ontology.js','utf8')+'\n'+guess+fill,ctx)
 ctx.fillExample()
 assert.equal(ctx.guess(ctx.draft),lang==='zh'?'网站改版':'Redesign')
 const [title,...lines]=ctx.draft.split('\n')
 assert.deepEqual([...ctx.extract({title,body:lines.join('\n')}).items.map(o=>o.k)],['decision','todo'])
 ctx.draft='draft in progress'
 ctx.fillExample()
 assert.equal(ctx.draft,'draft in progress')
}
