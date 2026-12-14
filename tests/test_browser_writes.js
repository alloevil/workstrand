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
  localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},
  navigator:{locks},english:lang==='en',uiLocale:lang,location:{protocol:'file:'},
  innerWidth:1200,document:{addEventListener(){},getElementById:id=>els[id]??={},querySelector:()=>({})},
  setInterval(){},heading:{},center:{},rail:{style:{}},modal:{close(){}},
  confirm:()=>true,alert:m=>messages.push(m)
 }
 vm.runInNewContext(code.slice(0,code.lastIndexOf('init()'))+'\nrender=()=>{};data=loadBrowserRows()',ctx)
 return {...ctx,messages}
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
 assert.equal(storage.get('sagdesk1'),'[]')
 assert.equal(JSON.parse(storage.get('workstrand.trash'))[0].note.id,'b')
}
async function run(){
 for(const lang of ['en','zh'])for(const lock of [true,false])await verify(lang,lock)
 console.log('Two tabs, stale deletion, restore validation and legacy browser storage passed')
}
run().catch(e=>{console.error(e);process.exitCode=1})
