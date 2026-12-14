// Exercise the shipped app in two independent JS contexts sharing one store.
const fs=require('node:fs')
const vm=require('node:vm')
const assert=require('node:assert/strict')
const html=fs.readFileSync('dist/index.html','utf8')
const row={id:'old',day:'2024-02-29',p:'Pilot',title:'Initial',body:'',time:'10:00'}
function openTab(storage,lang,locks){
 const code=html.split('id="'+lang+'-app">')[1].split('</script>')[0]
 const messages=[],els={}
 const ctx={
  window:new EventTarget(),localStorage:{removeItem:k=>storage.delete(k),getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},
  navigator:{locks},english:lang==='en',uiLocale:lang,location:{protocol:'file:'},
  innerWidth:1200,document:{addEventListener(){},getElementById:id=>els[id]??={},querySelector:()=>({})},
  setInterval(){},heading:{},center:{},rail:{style:{}},modal:{close(){}},
  confirm:()=>true,alert:m=>messages.push(m)
 }
 vm.runInNewContext(code.slice(0,code.lastIndexOf('init()'))+'\nrender=()=>{};data=loadBrowserRows()',ctx)
 return {...ctx,messages,dialogs:()=>{
  let form
  ctx.modal={open:true,replaceChildren(){},close(){this.open=false}}
  ctx.window.WorkstrandUI={dialog:(el,w)=>{form=w;return {unmount(){}}}}
  return ()=>form
 },editSample:async note=>{
  let form
  ctx.window.WorkstrandUI={editor:(el,w)=>{form=w}}
  ctx.modal={replaceChildren(){},showModal(){},close(){}}
  ctx.sample=note
  vm.runInNewContext('practice=true;data=[sample];edit(sample.id)',ctx)
  assert.ok(await form.commit({...note,body:'Background.\n'+note.body}))
  return vm.runInNewContext('data[0]',ctx)
 },index:()=>vm.runInNewContext('refreshIndex(); [datedRows.length,invalidDays.length]',ctx)}
}
async function verify(lang,useLock){
 const storage=new Map([['sagdesk1',JSON.stringify([row],null,2)]])
 let queue=Promise.resolve(),calls=0
 const locks=useLock?{request(name,fn){
  assert.equal(name,'workstrand.sagdesk1')
  calls++
  queue=queue.then(fn)
  return queue
 }}:undefined
 const open=()=>openTab(storage,lang,locks)
 const a=open(),b=open()
 const first={...row,id:'a'},second={...row,id:'b'}
 const saved=await Promise.all([a.save([row,first]),b.save([row,second])])
 assert.deepEqual(saved,[true,false])
 assert.equal(calls,useLock?2:0)
 const after=storage.get('sagdesk1')
 assert.deepEqual(JSON.parse(after).map(x=>x.id),['old','a'])
 assert.equal(b.messages.length,1)
 await b.removeItem('old')
 assert.equal(storage.has('workstrand.trash'),false)
 const restore=(tab,rows)=>tab.restore({files:[{text:async()=>JSON.stringify(rows)}]})
 await restore(b,[second])
 assert.equal(storage.get('sagdesk1'),after)
 for(const bad of [{day:'2026-02-30'},{day:'0000-01-01'},{day:'2026-13-01'},
   {checks:[{day:'2023-02-29',quote:'x',at:'2026-01-01',done:true}]},
   {reminders:[{id:'a',until:'2026-04-31'}]},{ratings:[{id:'a',day:'2026-02-29',useful:true}]},
   {versions:[{title:'v1',day:'2026-00-04'}]}]){
  await restore(a,[row,{...second,...bad}])
  assert.equal(storage.get('sagdesk1'),after)
  assert.match(a.messages.at(-1),/2/)
 }
 await restore(a,[{...second,reminders:[{id:'a',until:'dismissed'}]}])
 assert.equal(JSON.parse(storage.get('sagdesk1'))[0].id,'b')
 await a.removeItem('b')
 assert.deepEqual(JSON.parse(storage.get('sagdesk1')).rows,[])
 assert.equal(JSON.parse(storage.get('sagdesk1')).trash[0].note.id,'b')
}
async function legacyWorkspace(lang){
 const broken={...row,day:'2026-02-30',versions:[{...row,day:'2025-13-01'}],body:'TODO: Follow up next week. 待办：下周复核图纸。'}
 const storage=new Map([['sagdesk1',JSON.stringify([broken])]])
 const read=()=>JSON.parse(storage.get('sagdesk1'))
 const tab=openTab(storage,lang)
 const other={...row,id:'other',p:'Different'}
 assert.deepEqual([...tab.index()],[0,1])
 assert.ok(await tab.save([other,broken]))
 assert.deepEqual([...tab.index()],[1,1])
 assert.equal(read()[1].day,broken.day)
 assert.equal(await tab.save([other,{...broken,day:'2026-02-31'}]),false)
 assert.equal(await tab.save([other,broken,{...broken,id:'copy'}]),false)
 // Even an identical bad date is not grandfathered during an import.
 await tab.restore({files:[{text:async()=>JSON.stringify([broken])}]})
 assert.equal(read().length,2)
 const repaired=tab.revise(broken,{...broken,day:'2026-02-28'})
 assert.ok(await tab.save([other,repaired]))
 assert.deepEqual([...tab.index()],[2,0])
 assert.equal(read()[1].versions[0].legacyDay,'2025-13-01')
 assert.equal(read()[1].versions[1].legacyDay,broken.day)
 assert.equal(read()[1].versions[0].title,broken.title)
 assert.equal(tab.checkDays(read()),true)
 assert.equal(await tab.save([broken]),false)
}
async function followUps(lang){
 const child={...row,id:'child',parent:row.id,title:'Follow up'}
 const activated={...child,id:'activated',activation:{version:1,offset:0,length:4}}
 const storage=new Map([['sagdesk1',JSON.stringify([row,child,activated])]])
 const tab=openTab(storage,lang)
 await tab.removeItem(row.id)
 const {rows:kept,trash}=JSON.parse(storage.get('sagdesk1'))
 assert.deepEqual(kept.map(r=>r.id),[child.id,activated.id])
 assert.equal(tab.graph(kept).relations.some(r=>r.type==='follows'),false)
 assert.equal(storage.has('workstrand.trash'),false)
 assert.equal(trash.length,1)
 assert.equal(trash[0].note.id,row.id)
 assert.ok(await tab.save([trash[0].note,...kept],null,row.id))
 const restored=JSON.parse(storage.get('sagdesk1'))
 assert.equal(tab.graph(restored).relations.filter(r=>r.type==='follows').length,2)
 assert.deepEqual(restored[2].activation,activated.activation)
}
async function recovery(lang){
 const bad='2026-02-30'
 const broken={...row,checks:[{day:bad,quote:'test',at:'2026-02-28',done:true}],
  ratings:[{day:bad,id:'m',useful:false}],reminders:[{id:'m',until:bad}],
  versions:[{title:'old',day:bad,decisions:[{support:{day:bad},against:{day:bad}}]}]}
 const storage=new Map([['sagdesk1',JSON.stringify([broken])]])
 const tab=openTab(storage,lang)
 assert.throws(()=>tab.backupText([broken]))
 const issues=tab.dateIssues(broken)
 assert.equal(issues.length,6)
 assert.throws(()=>tab.correctDates(broken,[bad]))
 const fixed=tab.correctDates(broken,issues.map(()=>row.day))
 assert.equal(tab.dateIssues(fixed).length,0)
 assert.equal(fixed.checks[0].legacyDay,bad)
 assert.equal(fixed.reminders[0].legacyUntil,bad)
 assert.equal(fixed.versions[0].decisions[0].against.legacyDay,bad)
 assert.equal(broken.checks[0].day,bad)
 const backup=tab.backupText([fixed])
 await tab.restore({files:[{text:async()=>backup}]})
 assert.equal(JSON.parse(storage.get('sagdesk1'))[0].checks[0].day,row.day)
 const original={...row,day:bad}
 const restored=tab.correctDates(original,[row.day])
 assert.equal(restored.versions[0].legacyDay,bad)
 assert.equal(tab.checkDays([restored]),true)
 // A corrected backup must never replace the live workspace partway through.
 const form=tab.dialogs()
 const before=storage.get('sagdesk1')
 const incoming=[original,{...original,id:'second'}]
 await tab.restore({files:[{text:async()=>JSON.stringify(incoming)}]})
 assert.equal(form().type,'dates')
 await form().commit([row.day])
 assert.equal(form().x.id,'second')
 assert.equal(storage.get('sagdesk1'),before)
 await form().commit([row.day])
 assert.equal(JSON.parse(storage.get('sagdesk1')).length,2)
 const bin=new Map([['workstrand.trash',JSON.stringify([{note:original}])]])
 const empty=openTab(bin,lang),dialog=empty.dialogs()
 await empty.restoreNote(original)
 assert.equal(empty.browserTrash().length,1)
 await dialog().commit([row.day])
 assert.equal(empty.browserTrash().length,0)
 assert.equal(JSON.parse(bin.get('sagdesk1')).rows[0].versions[0].legacyDay,bad)
}
async function quota(lang){
 const big={...row,body:'a'.repeat(5000)}
 const storage=new Map([['sagdesk1',JSON.stringify([big])]])
 let limit=5500
 storage.set=function(k,v){
  const size=[...this].reduce((n,[id,s])=>n+(id===k?0:s.length),v.length)
  if(size>limit)throw Object.assign(Error('full'),{name:'QuotaExceededError'})
  return Map.prototype.set.call(this,k,v)
 }
 const a=openTab(storage,lang),old=storage.get('sagdesk1')
 limit=old.length
 await a.removeItem(big.id)
 assert.equal(storage.get('sagdesk1'),old)
 assert.equal(a.browserTrash().length,0)
 limit=5500
 await a.removeItem(big.id)
 const b=openTab(storage,lang)
 assert.deepEqual([...b.index()],[0,0])
 const deleted=b.browserTrash()
 assert.equal(deleted[0].note.body,big.body)
 assert.equal(await b.save([deleted[0].note],null,big.id),true)
 assert.equal(openTab(storage,lang).browserTrash().length,0)
 assert.equal(JSON.parse(storage.get('sagdesk1'))[0].body,big.body)
}
async function staleTrash(lang){
 const item={note:row,at:'2026-01-01'}
 const store=new Map([['workstrand.trash',JSON.stringify([item])]])
 const tab=openTab(store,lang)
 store.delete('workstrand.trash')
 assert.equal(await tab.save([row],null,row.id),false)
 assert.equal(store.has('sagdesk1'),false)
 const split=new Map([['workstrand.trash',JSON.stringify([item])]])
 const fresh=openTab(split,lang)
 const note={...row,id:'new'}
 const pending=fresh.save([note])
 const canLeave=()=>fresh.window.dispatchEvent(new Event('beforeunload',{cancelable:true}))
 assert.equal(canLeave(),false)
 assert.equal(await pending,true)
 assert.equal(canLeave(),true)
 assert.equal(split.has('workstrand.trash'),false)
 assert.equal(JSON.parse(split.get('sagdesk1')).trash.length,1)
 const old=openTab(split,lang)
 assert.equal(await fresh.save([row,note],null,row.id),true)
 await old.emptyTrash()
 assert.equal(openTab(split,lang).browserTrash().length,0)
 assert.equal(JSON.parse(split.get('sagdesk1')).length,2)
}
async function run(){
 for(const lang of ['en','zh']){
  await legacyWorkspace(lang)
  await followUps(lang)
  await recovery(lang)
  await quota(lang)
  await staleTrash(lang)
  // Editing a schedule in the public demo must keep it in the same event scope.
  const storage=new Map()
  const edited=await openTab(storage,lang).editSample({...row,demo:true,body:'Moved to Friday.'})
  assert.equal(edited.demo,true)
  assert.equal(storage.has('sagdesk1'),false)
 }
 for(const lang of ['en','zh'])for(const lock of [true,false])await verify(lang,lock)
 console.log('Two tabs, stale deletion, restore validation and legacy browser storage passed')
}
run().catch(e=>{console.error(e);process.exitCode=1})
