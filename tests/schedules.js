// Enumerate orderings of two tabs opening, requesting a lock, then committing.
// Reopen the packaged app at every durable write boundary, including the gap
// between replacing sagdesk1 and removing legacy trash.
const assert=require('node:assert/strict')
const {openTab}=require('./browser_context')

function* schedules(a=3,b=3,path=''){
 if(!a&&!b)yield path
 if(a)yield* schedules(a-1,b,path+'A')
 if(b)yield* schedules(a,b-1,path+'B')
}
const note=id=>({id,title:id,p:'Pilot',day:'2026-12-14',time:'10:00',body:'initial'})
const operations=['edit','remove','recover']
const ids=rows=>Array.from(rows,r=>r.id)
function check(store,model){
 const app=openTab(store,'zh')
 const saved=JSON.parse(store.get('sagdesk1'))
 assert.deepEqual(saved.rows||saved,model.live)
 assert.deepEqual(ids(app.browserTrash().map(t=>t.note)),ids(model.trash))
}
async function play(order,actions){
 const initial={live:[note('A'),note('B')],trash:[note('a'),note('b')]}
 let model=initial
 const store=new Map([
  ['sagdesk1',JSON.stringify(model.live)],
  ['workstrand.trash',JSON.stringify(model.trash.map(note=>({note,at:'2026-12-14T00:00:00Z'})))]
 ])
 const cuts=[]
 store.set=(k,v)=>{ Map.prototype.set.call(store,k,v); cuts.push(new Map(store)) }
 store.delete=k=>{ Map.prototype.delete.call(store,k); cuts.push(new Map(store)) }
 const tabs={}
 for(const id of order){
  if(!tabs[id]){
   const tab=tabs[id]={base:model}
   tab.app=openTab(store,'zh',{request(name,fn){
    assert.equal(name,'workstrand.sagdesk1')
    return new Promise(resolve=>{tab.commit=()=>resolve(fn())})
   }})
   continue
  }
  const tab=tabs[id]
  if(!tab.pending){
   let {live,trash}=tab.base
   let removed=null,restored=null
   if(actions[id]==='remove'){
    removed=live.find(x=>x.id===id)
    live=live.filter(x=>x!==removed)
    trash=[removed,...trash]
   }else if(actions[id]==='recover'){
    restored=id.toLowerCase()
    live=[trash.find(x=>x.id===restored),...live]
    trash=trash.filter(x=>x.id!==restored)
   }else{
    live=live.map(x=>x.id===id?{...x,body:'edited'}:x)
   }
   tab.next={live,trash}
   tab.pending=tab.app.writeBrowserRows(structuredClone(live),removed,restored)
   assert.equal(cuts.length,0)
  }else{
   const valid=model===tab.base
   tab.commit()
   assert.equal(await tab.pending,valid,order)
   assert.equal(cuts.length,valid?(model===initial?2:1):0)
   if(valid)model=tab.next
   for(const cut of cuts.splice(0))check(cut,model)
   check(store,model)
  }
 }
}
async function run(){
 let cases=0
 for(const order of schedules())for(const A of operations)for(const B of operations){
  await play(order,{A,B})
  cases++
 }
 assert.equal(cases,180)
 console.log(cases,'two-tab schedules passed')
}
run().catch(e=>{console.error(e);process.exitCode=1})
