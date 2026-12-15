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
async function restoreCollision(){
 const a=note('A'), b={...a,body:'new draft',versions:[a]}
 const store=new Map([['sagdesk1',JSON.stringify([b])]])
 let app=openTab(store,'en')
 assert.ok(await app.writeBrowserRows([],b))
 const deleted=store.get('sagdesk1')
 assert.ok(await app.writeBrowserRows([a]))
 assert.equal(app.browserTrash().length,1,'import must retain the deleted draft')
 const copy=app.browserTrash()[0].note
 assert.notEqual(copy.id,a.id)
 assert.equal(copy.body,b.body)
 app=openTab(store,'en')
 assert.equal(app.browserTrash()[0].note.id,copy.id)
 assert.ok(await app.writeBrowserRows([],a))
 assert.equal(app.browserTrash().length,2)
 assert.ok(await app.writeBrowserRows([a],null,a.id))
 assert.ok(await app.writeBrowserRows([a,copy],null,copy.id))
 assert.deepEqual(JSON.parse(store.get('sagdesk1')),[a,{...b,id:copy.id}])
 // A workspace written by the old client already contains the collision.
 store.set('sagdesk1',JSON.stringify({...JSON.parse(deleted),rows:[a,note(copy.id)]}))
 app=openTab(store,'en')
 const legacy=app.browserTrash()[0].note
 assert.ok(![a.id,copy.id].includes(legacy.id))
 assert.equal(legacy.body,b.body)
 // An unrelated deleted draft already owns the first recovery suffix.
 const reserved=note(copy.id)
 store.set('sagdesk1',JSON.stringify([b,reserved]))
 app=openTab(store,'en')
 assert.ok(await app.writeBrowserRows([b],reserved))
 assert.ok(await app.writeBrowserRows([],b))
 assert.ok(await app.writeBrowserRows([a]))
 const after=openTab(store,'en').browserTrash()
 assert.deepEqual(ids(after.map(t=>t.note)),['A-recovered-2',reserved.id])
 assert.equal(after[0].note.body,b.body)
 assert.equal(after[1].note.body,reserved.body)
}
async function run(){
 await restoreCollision()
 let cases=0
 for(const order of schedules())for(const A of operations)for(const B of operations){
  await play(order,{A,B})
  cases++
 }
 assert.equal(cases,180)
 console.log(cases,'two-tab schedules passed')
}
run().catch(e=>{console.error(e);process.exitCode=1})
