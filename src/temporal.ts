// Closed-open intervals. The input must be a single transaction-time snapshot.
type Ref={id:string,version:number,title:string,day:string,body:string}
type Row=Omit<Ref,'version'>&{p:string,wiki?:boolean,versions?:unknown[],decisions?:{state:string,version:number,quote:string,support?:Ref,against?:Ref}[]}
type Identity={key:string,label:string,stale?:boolean,event?:{reason:string,at:string,batch:string}}
type Proof={binding?:Identity,id:string,version:number,title:string,day:string,quote:string}
export type Edge={multi?:boolean,predicate?:string,personKey?:string,p:string,subject:string,kind:string,value:string,start:string,end:string,proof:Proof[],conflict:boolean}
const iso=(s:string)=>/^\d{4}-\d\d-\d\d$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s
const version=(x:Row)=>(x.versions?.length||0)+1
export function infer(rows:Row[],day:string,project:string,resolve?:(x:Row,n:string)=>Identity){
 if(!iso(day))throw Error('Invalid date')
 const pool=new Map(rows.map(x=>[x.id,x]))
 const active:Edge[]=[]
 let invalid=0,blocked=0,stale=0,cycles=0
 const changed=(ref?:Ref)=>{
  if(!ref)return false
  const x=pool.get(ref.id)
  return !x||version(x)!==ref.version||x.title!==ref.title||x.day!==ref.day||x.body!==ref.body
 }
 for(const x of rows){
  if(x.wiki||!x.p||(project!=='*'&&x.p!==project))continue
  const reviews=new Map((x.decisions||[]).map(r=>[r.quote,r]))
  const omit=[...reviews.values()].filter(r=>r.state==='withdrawn'||r.version!==version(x)||r.state==='confirmed'&&(changed(r.support)||changed(r.against)))
  for(const quote of (x.title+'\n'+x.body).split(/\r?\n/)){
   const m=quote.match(/^\s*(负责人|owner|阶段|phase|归属|team|上级部门|parent team|关系|relation|规则|rule|多值关系|多值规则|multi relation|multi rule)\s*[:：](.*)$/i)
   if(!m)continue
   if(omit.some(r=>r.quote&&(quote.includes(r.quote)||r.quote.includes(quote.trim())))){blocked++;continue}
   const multi=/^(多值|multi )/i.test(m[1])
   const kind=/(关系|relation)$/i.test(m[1])?'relation':/(规则|rule)$/i.test(m[1])?'rule':/^(负责人|owner)$/i.test(m[1])?'owner':/^(阶段|phase)$/i.test(m[1])?'phase':/^(归属|team)$/i.test(m[1])?'team':'parent'
   const fields=m[2].split('|').map(v=>v.trim())
   const custom=kind==='relation'||kind==='rule'
   let subject=kind==='team'||kind==='parent'||custom?fields.shift():x.p
   const predicate=custom?fields.shift():undefined
   let [value,from,end='']=fields
   const start=from||x.day
   if(!subject||!value||custom&&(!predicate||predicate.length>100||subject.length>100)||value.length>100||fields.length>3||!iso(start)||end&&(!iso(end)||end<=start)){invalid++;continue}
   if(day<start||end&&day>=end)continue
   const raw=kind==='team'?subject:kind==='owner'?value:''
   const binding=raw&&resolve?resolve(x,raw):undefined
   if(binding?.stale){stale++;continue}
   if(binding&&kind==='team')subject=binding.label
   if(binding&&kind==='owner')value=binding.label
   active.push({p:x.p,subject,kind,predicate,multi,value,start,end,personKey:binding?.key,conflict:false,proof:[{id:x.id,version:version(x),title:x.title,day:x.day,quote,binding}]})
  }
 }
 const key=(a:Edge)=>JSON.stringify([a.p,a.kind,a.kind==='team'?a.personKey||a.subject:a.subject,a.predicate])
 const groups=new Map<string,Set<string>>(),modes=new Map<string,Set<boolean>>()
 for(const a of active){
  const k=key(a),group=groups.get(k)||new Set<string>()
  if(!modes.has(k))modes.set(k,new Set())
  modes.get(k)!.add(!!a.multi)
  group.add(a.kind==='owner'?a.personKey||a.value:a.value);groups.set(k,group)
 }
 for(const a of active)a.conflict=modes.get(key(a))!.size>1||groups.get(key(a))!.size>1&&!(a.kind==='relation'&&a.multi)
 const derived:Edge[]=[]
 const seen=new Set<string>()
 const edges=new Map(active.filter(a=>!a.conflict).map(a=>[key(a),a]))
 function combine(a:Edge,b:Edge,kind:string):Edge{
  return {...a,kind,value:b.value,start:a.start>b.start?a.start:b.start,
   end:[a.end,b.end].filter(Boolean).sort()[0]||'',proof:[...a.proof,...b.proof]}
 }
 for(const a of active){
  if(a.conflict||a.kind!=='owner'||seen.has(a.p))continue
  seen.add(a.p)
  const team=edges.get(JSON.stringify([a.p,'team',a.personKey||a.value,null]))
  if(!team)continue
  const direct=combine(a,team,'department')
  derived.push(direct)
  const chain:Edge[]=[]
  const visited=new Set([direct.value])
  let last=direct
  while(true){
   const parent=edges.get(JSON.stringify([a.p,'parent',last.value,null]))
   if(!parent)break
   if(visited.has(parent.value)||chain.length>=12){cycles++;chain.length=0;break}
   visited.add(parent.value)
   last=combine(last,parent,'ancestor')
   chain.push(last)
  }
  derived.push(...chain)
 }
 // Semi-naive closure: only join new facts. If a late conflict is found, invalidate
 // that slot, then rebuild without its descendants. The blocked set only grows.
 const slot=(e:Edge)=>JSON.stringify([e.p,e.subject,e.predicate])
 const full=(e:Edge)=>JSON.stringify([e.p,e.subject,e.predicate,e.value])
 const rules=[...edges.values()].filter(e=>e.kind==='rule')
 const stated=active.filter(e=>e.kind==='relation')
 const banned=new Set(stated.filter(e=>e.conflict).map(slot))
 const original=banned.size
 const initial=new Set(stated.map(full))
 let limited=false,joins=0,rounds=0
 const consequences=new Map<string,Edge>()
 while(rules.length){
  const pool=new Map<string,Edge>(),mode=new Map<string,boolean>(),values=new Map<string,string>()
  let delta:Edge[]=[],restart=false
  for(const e of stated){
   if(banned.has(slot(e))||pool.has(full(e)))continue
   pool.set(full(e),e);delta.push(e);values.set(slot(e),e.value);mode.set(slot(e),!!e.multi)
  }
  while(delta.length&&!restart&&!limited){
   if(++rounds>128){limited=true;break}
   const byVerb=new Map<string,Edge[]>(),byName=new Map<string,Edge[]>()
   const current=new Set(delta)
   for(const e of pool.values()){
    for(const [map,key] of [[byVerb,JSON.stringify([e.p,e.predicate])],[byName,JSON.stringify([e.p,e.subject,e.predicate])]] as const){
     if(!map.has(key))map.set(key,[])
     map.get(key)!.push(e)
    }
   }
   delta=[]
   outer:for(const rule of rules){
    for(const left of byVerb.get(JSON.stringify([rule.p,rule.subject]))||[]){
     if(++joins>50000){limited=true;break outer}
     for(const right of byName.get(JSON.stringify([rule.p,left.value,rule.predicate]))||[]){
      if(++joins>50000){limited=true;break outer}
      if(!current.has(left)&&!current.has(right))continue
      const e=combine(left,right,'inference')
      e.predicate=rule.value;e.multi=rule.multi
      const k=slot(e)
      if(banned.has(k))continue
      if(mode.has(k)&&(mode.get(k)!==!!e.multi||!e.multi&&values.get(k)!==e.value)){
       banned.add(k);restart=true;break outer
      }
      if(pool.has(full(e)))continue
      e.start=e.start>rule.start?e.start:rule.start
      e.end=[e.end,rule.end].filter(Boolean).sort()[0]||''
      e.proof=[...new Map([...e.proof,...rule.proof].map(r=>[JSON.stringify([r.id,r.version,r.quote]),r])).values()]
      if(e.proof.length>96||pool.size>12000){limited=true;break outer}
      pool.set(full(e),e);values.set(k,e.value);mode.set(k,!!e.multi);delta.push(e)
     }
    }
   }
  }
  if(limited)break
  if(restart)continue
  for(const [k,v] of pool)if(!initial.has(k))consequences.set(k,v)
  break
 }
 const disputed=banned.size-original
 if(!limited)derived.push(...consequences.values())

 return {active,derived,invalid,blocked,stale,cycles,limited,disputed}
}

// Compare conclusions under one shared knowledge snapshot. Same statement with a
// different source version is a provenance change, not an additional fact.
export function changes(before:ReturnType<typeof infer>,after:ReturnType<typeof infer>){
 const map=(result:ReturnType<typeof infer>)=>{
  const index=new Map<string,{edge:Edge,proofs:Set<string>}>()
  for(const e of [...result.active,...result.derived]){
   const k=JSON.stringify([e.p,e.kind,e.subject,e.predicate,e.value,e.personKey,e.conflict])
   if(!index.has(k))index.set(k,{edge:e,proofs:new Set()})
   index.get(k)!.proofs.add(JSON.stringify(e.proof.map(a=>[a.id,a.version,a.quote])))
  }
  return index
 }
 const old=map(before),next=map(after)
 const removed=[...old].filter(([k])=>!next.has(k)).map(([,v])=>v.edge)
 const added=[...next].filter(([k])=>!old.has(k)).map(([,v])=>v.edge)
 const updated=[...next].flatMap(([k,v])=>{
  const prev=old.get(k)
  return prev&&(prev.proofs.size!==v.proofs.size||[...prev.proofs].some(x=>!v.proofs.has(x)))?[{prior:prev.edge,current:v.edge}]:[]
 })
 return {removed,added,updated}
}

// Partition cache. Cross-project supporting records are inputs to the dependent
// project but are never admitted as facts in that project's scope.
export function createTemporalIndex(){
 type Result=ReturnType<typeof infer>
 const cache=new Map<string,{signature:string,result:Result}>()
 let resolver:unknown
 function query(rows:Row[],day:string,project:string,resolve?:(x:Row,n:string)=>Identity){
  if(!iso(day))throw Error('Invalid date')
  if(resolve!==resolver){cache.clear();resolver=resolve}
  const projects=new Map<string,Row[]>(),index=new Map(rows.map(x=>[x.id,x]))
  const out:Result={active:[],derived:[],invalid:0,blocked:0,stale:0,cycles:0,limited:false,disputed:0}
  const recomputed:string[]=[]
  for(const x of rows){
   if(x.wiki||!x.p||project!=='*'&&x.p!==project)continue
   if(!projects.has(x.p))projects.set(x.p,[])
   projects.get(x.p)!.push(x)
  }
  for(const [p,items] of projects){
   const inputs=new Map(items.map(x=>[x.id,x]))
   for(const x of items)for(const d of x.decisions||[])for(const r of [d.support,d.against]){
    if(r&&index.has(r.id))inputs.set(r.id,index.get(r.id)!)
   }
   const chunk=[...inputs.values()]
   const signature=JSON.stringify(chunk.map((x:any)=>[x.id,x.p,x.wiki,x.title,x.body,x.day,version(x),x.decisions,x.identityLog,x.aliases]))
   const key=JSON.stringify([p,day])
   let hit=cache.get(key)
   if(!hit||hit.signature!==signature){
    hit={signature,result:infer(chunk,day,p,resolve)}
    recomputed.push(p)
   }
   cache.delete(key)
   if(signature.length<=250000)cache.set(key,hit)
   if(cache.size>48)cache.delete(cache.keys().next().value!)
   const result=hit.result
   for(const k of ['invalid','blocked','stale','cycles','disputed'] as const)out[k]+=result[k]
   out.limited ||= result.limited
   out.active.push(...result.active);out.derived.push(...result.derived)
  }
  return {...out,recomputed}
 }
 return {query,clear:()=>cache.clear()}
}
