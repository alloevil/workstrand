// A revision-independent identifier for an exact work item within a source.
// It is not used for access control or as a substitute for checking evidence.
function workId(x,kind,quote){
 let hash=14695981039346656037n
 for(const c of quote)hash=BigInt.asUintN(64,(hash^BigInt(c.codePointAt(0)))*1099511628211n)
 return x.id+':'+kind+':'+hash.toString(16).padStart(16,'0')
}
function checkedAt(x,day){
 const closed=new Set(x.closed||[])
 for(const check of [...(x.checks||[])].reverse()){
  if(check.day>day){
   if(check.done)closed.delete(check.quote)
   else closed.add(check.quote)
  }
 }
 return closed
}
// Keep model results bound to source evidence. A button click is a distinct human action.
function taskActions(x,dueDate){
 const changes=x.taskAction?[x.taskAction]:(x.knowledge?.taskUpdates??[])
 const kinds=x.taskAction?['followed','received','accepted','rejected','resumed']:['completed','cancelled','reopened','rescheduled']
 if(!Array.isArray(changes)||changes.length>80)return []
 const seen=new Set()
 for(const c of changes){
  if(!c||!kinds.includes(c.action)||typeof c.workId!=='string'||seen.has(c.workId)||!Number.isSafeInteger(c.version)
   ||typeof c.quote!=='string'||!c.quote.trim()||!(x.title+'\n'+x.body).includes(c.quote))return []
  if(c.action==='rescheduled'&&(typeof c.when!=='string'||!c.when||dueDate(c.when,x.day)!==c.when))return []
  seen.add(c.workId)
 }
 return changes
}
// The historical grammar is retained for pre-upgrade records and the fictional demo.
function makeEventEngine(spec){
 const compile=s=>new RegExp(s.replaceAll('<date>',spec.date).replaceAll('<verb>',spec.verb)
  .replaceAll('<past>',Object.keys(spec.past).join('|')),'i')
 const rules=spec.rules.map(([kind,pattern,order])=>[kind,compile(pattern),order.split('-')])
 const aliasPattern=compile(spec.alias), contextDate=compile(spec.contextDate)
 const flows=spec.flow.map(([mode,pattern,order])=>[mode,compile(pattern),order.split('-')])
 function flow(text){
  if(text.length>240||conditional.test(text)||qualifier(text)||/[？?]$/.test(text))return
  const plain=text.replace(/^#[^\s，,。]+\s+/,'').replace(/[。.！!]+$/,'').trim()
  for(const [mode,pattern,keys] of flows){
   const m=pattern.exec(plain)
   if(!m)continue
   const value=Object.fromEntries(keys.map((k,i)=>[k,m[i+1].trim()]))
   if(Object.values(value).some(v=>!v))return
   if(value.actor&&/^(我|我们|他们|她们|对方|i|we|they)$/i.test(value.actor))return
   return {mode,...value}
  }
 }
 const receiptCorrection=compile(spec.receiptCorrection)
 const corrections=[spec.correction,spec.retraction].map(compile)
 const caveat=compile(spec.caveat)
 const deliveryGuard=compile(spec.deliveryGuard)
 function deliveryEvent(x){
  const m=x.organised,e=m?.event
  if(x.captureMode!=='semantic'||!x.p||x.wiki||x.taskAction||e?.type!=='delivery')return
  const {raw,evidence}=m,{span,stage}=e
  if(typeof raw!=='string'||raw.trim()!==(x.title+'\n'+x.body).trim()||
     typeof evidence!=='string'||!evidence.trim()||!Array.isArray(span)||span.length!==2||!span.every(Number.isSafeInteger))return
  const [a,b]=span,q=raw.trim().replace(/[。.！!]+$/,'').trim()
  if(a<0||a>=b||b>raw.length||raw.slice(a,b)!==evidence||!q||deliveryGuard.test(q)||guard.test(q)||
     caveat.test(q)||conditional.test(q)||qualifier(q)||x.corrections?.length||x.decisions?.length)return
  if(['promised','requested'].includes(stage)){
   if(flow(q)?.mode===(stage==='promised'?'promise':'waiting'))return q
  }else if(['received','accepted','rejected'].includes(stage)){
   const change=parse(q)
   if(change?.type===stage&&change.verb?.startsWith('@'))return q
  }
 }
 function correction(text){
  const receipt=receiptCorrection.exec(clean(text))
  if(receipt)return {type:'rejected',object:(receipt[1]||receipt[2]).trim(),verb:''}
  for(const pattern of corrections){
   const match=pattern.exec(clean(text))
   if(match)return {type:'corrected',...subject(match[1],match[2])}
  }
 }
 const conditional=compile(spec.conditional), guard=compile(spec.guard)
 const changeCue=compile(spec.changeCue), followup=compile(spec.followup), cause=compile(spec.cause)
 const qualifiers=Object.entries(spec.qualification).map(([kind,re])=>[kind,compile(re)])
 const qualifier=text=>qualifiers.find(([,re])=>re.test(text))?.[0]
 // Keep an attribution intact. Split only a sequence of supported statements.
 function qualification(text,heading){
  if(!heading&&correction(text))return
  if(!heading&&rules.some(([kind,re])=>['returned','missing'].includes(kind)&&re.test(clean(text)))&&!qualifier(text)&&!guard.test(text)&&!conditional.test(text))return
  if(conditional.test(text))return
  if(!changeCue.test(text)&&!flow(text)&&!contextDate.test(clean(text)))return
  const reason=qualifier(text)||heading
  if(reason)return reason
  if(guard.test(text))return 'context'
  if(parse(text)?.type==='received'||flow(text))return
  const chunks=text.split(/[，,]/).map(v=>v.trim())
  if(chunks.length>1&&!chunks.every((part,i)=>
   (i===0?cause.test(part):followup.test(part))||parse(part)))return 'context'
 }
 const prefix=compile(spec.prefix), lead=compile(spec.lead), article=compile(spec.article)
 const before=compile('^<date>(?:之前|前)?\\s*'), after=compile('\\s+(?:(?:by|on) )?<date>$')
 const action=compile('^(<verb>)(?![a-z])\\s*(?:的)?(.{2,80})$')
 const clean=s=>s.trim().toLowerCase().replace(/[。.！!]+$/,'').replace(prefix,'').trim()
 function subject(text,verb='',risk=false){
  let object=clean(text)
  if(!risk){
   object=object.replace(lead,'').replace(before,'').replace(after,'').trim()
   if(['completed','完成'].includes(verb))verb=''
   const m=action.exec(object)
   if(m&&!verb){verb=m[1];object=m[2]}
   object=object.replace(article,'').trim()
   verb=spec.past[verb]||verb
   if(['completed','完成'].includes(verb))verb=''
  }
  return {object,verb}
 }
 function parse(text){
  if(!text||/[?？]$/.test(text))return
  if(text.length>240)return
  if(conditional.test(text))return {type:'conditional'}
  const corrected=correction(text)
  if(corrected)return corrected
  if(guard.test(text))return
  const normalized=clean(text)
  const implicit=contextDate.exec(normalized)
  if(implicit)return {type:'rescheduled',object:'',date:implicit[1]}
  for(const [type,re,order] of rules){
   const match=re.exec(normalized)
   if(!match)continue
   const {object,date,verb,shortage,actor}=Object.fromEntries(order.map((k,i)=>[k,match[i+1]]))
   if(actor)return {type,object:object.trim(),verb:'@'+actor.trim(),date}
   if(type==='rescheduled'&&!verb)return {type,...subject(object),literal:object.trim().replace(/^the /,''),date}
   if(type==='missing')return {type,object:object.trim(),verb:''}
   if(type==='resumed')return {type,object:object.trim(),verb:'@resume'}
   return {type,...subject(shortage?shortage+'不足':object,verb,type==='resolved'||type==='supplied'),date}
  }
 }
 // Validate imported and model-generated proposals again at replay time.
 const dateToken=compile('^<date>$')
 function proposal(x,c,dueDate){
  if(!c||!x.p||x.wiki||typeof c.quote!=='string'||typeof c.mode!=='string')return
  const keys=spec.frames[c.mode],q=c.quote,record=x.title+'\n'+x.body
  if(!Array.isArray(keys)||Object.keys(c).length!==keys.length+2||!q||q.length>240||
     !record.split(/\r?\n/).includes(q)||record.indexOf(q)!==record.lastIndexOf(q)||
     q!==q.trim()||/[。！？?;；]|[.]\s/.test(q.replace(/[。.！!]+$/,''))||
     qualifier(record)||caveat.test(record)||conditional.test(record)||guard.test(record)||
     parse(q)||flow(q)||x.corrections?.some(r=>r.text===q)||x.decisions?.some(r=>r.quote===q))return
  const spans=[]
  for(const key of keys){
   const v=c[key]
   if(typeof v!=='string'||v!==v.trim()||!q.includes(v)||v.length<(key==='actor'?1:2)||
     v.length>(key==='actor'?35:60)||/[|，,。!?！？]/.test(v))return
   if(key==='actor'&&/^(我|我们|他们|对方|i|we|they)$/i.test(v))return
   if(key==='date'&&(!dateToken.test(v)||!dueDate(v,x.day)))return
   const start=q.indexOf(v),end=start+v.length
   if(spans.some(([a,b])=>start<b&&a<end))return
   spans.push([start,end])
  }
  return c
 }
 function confirmed(x,q,dueDate){
  const r=x.interpretation
  if(!r||r.accepted!==true||r.project!==x.p||r.version!==1+(x.versions?.length||0)||r.day!==x.day)return
  const value=proposal(x,r.candidate,dueDate)
  if(value&&value.quote===q){
   const {quote,...fields}=value
   return fields
  }
 }
 // An index of original task/risk subjects prevents broad substring matches.
 function replay(rows,day,capture,dueDate){
  const revives=type=>['reopened','corrected','returned'].includes(type)
  const index=new Map(), suffix=new Map(), events=[], facts=new WeakMap()
  const targets=new Map()
  const key=(x,risk,object)=>JSON.stringify([x.p,!!x.demo,risk,object])
  const names=new Map(), deliveries=new Map()
  const actorKey=(x,verb)=>{
   if(!verb?.startsWith('@')||verb==='@resume')return verb
   const labels=names.get(key(x,false,verb))
   if(!labels)return verb
   return labels.size===1?[...labels][0]:null
  }
  const instant=x=>x.day+'T'+(x.time||'00:00')+'|'+(x.createdAt||'')
  const notes=rows.filter(x=>!x.wiki&&x.day<=day).sort((a,b)=>instant(a).localeCompare(instant(b))||a.id.localeCompare(b.id))
  function ref(x,v,n=-1){
   // A manual link stores a span, never a copy of a different note's text.
   const text=x.title+'\n'+x.body
   return {x,v,n,version:1+(x.versions?.length||0),offset:[...text.slice(0,text.indexOf(v))].length,length:[...v].length}
  }
  // Resolve a timestamp against its starting state. IDs cannot decide between
  // two different outcomes for the same target, even when one is a reopen.
  const pending=[], contenders=new Map(), dependencies=new Map()
  function flush(){
   for(const group of contenders.values()){
    if(new Set(group.map(u=>[u.type,u.when].join('|'))).size>1){
     for(const {event} of group){event.status='conflict';delete event.options}
    }
   }
   for(const {event,source,target,manual,when,type,x,item} of pending){
    // Do not silently reverse an acceptance or a return without a new receipt.
    if((item.state==='accepted'&&type==='rejected')||(item.state==='rejected'&&type==='accepted')){
     item.disputed=true
     event.status='conflict'
     continue
    }
    if(event.status==='conflict')continue
    if(item.flow?.actor&&!manual){
     const inspecting=item.state==='received'
     const decision=['accepted','rejected'].includes(type)
     if(type!=='cancelled'&&inspecting!==decision){event.status='conflict';continue}
    }
    if(manual||item.done!==revives(type)||(['corrected','returned'].includes(type)&&item.state!=='completed')){
     event.status=revives(type)&&manual||item.done&&['completed','cancelled'].includes(type)&&item.state&&item.state!==type?'conflict':'blocked'
     continue
    }
    event.status='applied'
    delete item.disputed
    // An empty override deliberately clears the original deadline.
    if(type==='reopened'||type==='returned')item.when=''
    if(when){
     event.before=item.when??dueDate(item.v,target.x.day)
     item.when=event.when=when
    }
    if(type==='completed'){
     const deadline=item.when??dueDate(item.v,target.x.day)
     if(deadline)event.daysEarly=(Date.parse(deadline)-Date.parse(x.day))/86400000
    }
    if(['received','rejected'].includes(type)){
     item.when=''
     delete item.followed
    }
    if(type==='rescheduled'){
     delete item.followed
     if(item.flow?.actor)item.flow={...item.flow,mode:'promise',date:when}
    }
    if(['received','rejected'].includes(type))delete item.flow.date
    item.done=!['rescheduled','followed','resumed','received','rejected','started'].includes(type)&&!revives(type)
    if(item.done||type==='resumed'||revives(type)){delete item.flow;delete item.ready}
    if(type==='followed')item.followed=x.day
    item.state=type
    item.update=source
   }
   pending.length=0
   contenders.clear()
  }
  for(let i=0;i<notes.length;){
   const start=i, stamp=instant(notes[i])
   while(i<notes.length&&stamp===instant(notes[i]))i++
   const batch=notes.slice(start,i)
   for(const x of batch){
    const raw=capture(x)
    const closed=checkedAt(x,day)
    // A later explicit promise for the same open delivery can revise its date.
    // Keep simultaneous, manually checked and ambiguous occurrences separate.
    const updates=[...raw.updates]
    const delivery=deliveryEvent(x)
    const retained=raw.items.filter(o=>{
     if(!x.p||o.k!=='todo'||closed.has(o.v)||x.ignoredEvents?.includes(o.v)||
        (o.v!==delivery&&(!(x.demo||x.taskMode==='legacy')||o.origin!=='rule')))return true
     const next=flow(o.v)
     if(next?.mode!=='promise'||!dueDate(next.date,x.day))return true
     const object=next.topic.toLowerCase(), verb='@'+next.actor.toLowerCase()
     const who=actorKey(x,verb)
     if(!who)return true
     const matches=(index.get(key(x,false,object))||[]).filter(c=>(c.source.x.demo||c.source.x.taskMode==='legacy'||c.grounded)&&actorKey(x,c.verb)===who&&c.item.flow?.actor&&
      !c.item.done&&c.item.state!=='received'&&(!x.parent||x.parent===c.source.x.id))
     if(matches.length!==1||instant(matches[0].source.x)===stamp)return true
     updates.push({v:o.v,update:{type:'rescheduled',object,verb,date:next.date}})
     return false
    })
    const items=retained.map(o=>['todo','risk','decision'].includes(o.k)?
     {...o,workId:workId(x,o.k,o.v),done:o.k==='todo'&&closed.has(o.v)}:{...o})
    facts.set(x,{...raw,items,updates})
    for(const [n,o] of items.entries()){
     if(!['todo','risk'].includes(o.k)||!x.p)continue
     const risk=o.k==='risk', track=!risk&&(flow(o.v)||confirmed(x,o.v,dueDate))
     const {object,verb}=track?{object:track.topic.toLowerCase(),verb:track.actor?'@'+track.actor.toLowerCase():'@resume'}:subject(o.v,'',risk)
     if(track){
      o.flow=track
      if(track.date)o.when=dueDate(track.date,x.day)
     }
     const manual=o.done||(!risk&&x.checks?.some(c=>c.quote===o.v&&c.day<=day))
     const entry={source:ref(x,o.v,n),item:o,verb,manual,object,grounded:delivery===o.v}
     if(!risk)targets.set(o.workId,entry)
     if(object.length<2)continue
     const k=key(x,risk,object)
     if(!index.has(k))index.set(k,[])
     index.get(k).push(entry)
     if(track?.actor){
      const group=key(x,false,'')
      if(!deliveries.has(group))deliveries.set(group,[])
      deliveries.get(group).push(entry)
     }
     if(track?.dependency){
      const need=key(x,true,track.dependency.toLowerCase())
      if(!dependencies.has(need))dependencies.set(need,[])
      dependencies.get(need).push(entry)
     }
     const short=key(x,risk,object.slice(-2))
     if(!suffix.has(short))suffix.set(short,[])
     suffix.get(short).push(entry)
    }
   }
   for(const x of batch){
    const raw=facts.get(x)
    for(const {workId,quote:v,action:type,version,when:date} of taskActions(x,dueDate)){
     const when=type==='rescheduled'?date:''
     const match=targets.get(workId)
     if(!match||!x.p||x.ignoredEvents?.includes(v))continue
     const {source:target,item,manual}=match, prior=target.x
     if(prior.p!==x.p||!!prior.demo!==!!x.demo||instant(prior)>=instant(x)||version!==target.version
       ||(x.parent&&x.parent!==prior.id)||item.state==='accepted'||!!item.flow!==!!x.taskAction)continue
     const source=ref(x,v),event={type,source,target,workId,status:'unmatched',origin:x.taskAction?'user':'model'}
     events.push(event)
     if(!contenders.has(item))contenders.set(item,[])
     contenders.get(item).push({event,type,when})
     pending.push({event,source,target,manual,when,type,x,item})
    }
    for(const {v,update} of raw.updates){
     let {object,verb}=update
     const {type,date,literal}=update, source=ref(x,v)
     if(literal&&literal!==object&&(index.get(key(x,false,literal))||[]).some(c=>c.item.flow?.actor)){
      object=literal
      verb=''
     }
     const event={type,source,status:'unmatched'}
     if(update.reason)event.reason=update.reason
     events.push(event)
     if(x.ignoredEvents?.includes(v)){event.status='ignored';continue}
     if(type==='conditional'||type==='unverified'){event.status='waiting';continue}
     const when=date?dueDate(date,x.day):''
     if(date&&!when){event.status='invalid';continue}
     const risk=type==='resolved'
     const implicit=type==='rescheduled'&&!object
     const who=actorKey(x,verb)
     if(who===null){event.status='conflict';continue}
     const grounded=deliveryEvent(x)===v
     const eligible=c=>(risk||['supplied','missing'].includes(type)||c.source.x.demo||c.source.x.taskMode==='legacy'||grounded&&c.grounded)
      &&(!grounded||c.object===object)
      &&(!x.parent||x.parent===c.source.x.id)&&(!verb||who===actorKey(x,c.verb))
      &&(type!=='started'||!c.item.flow)
      &&(type!=='resumed'||c.item.flow?.dependency)
      &&(!['followed','received','accepted','rejected'].includes(type)||c.item.flow?.actor
        ||type==='rejected'&&verb?.startsWith('@')&&c.object===object&&c.item.state==='accepted')
      &&(!c.item.flow?.actor||type!=='completed')
     // Availability is only a hint, even if an open risk has the same name.
     if(risk||type==='supplied'||type==='missing'){
      const candidates=dependencies.get(key(x,true,object.replace(/不足$/,'')))||[]
      for(const c of candidates){
       if(c.item.done||!c.item.flow?.dependency||instant(c.source.x)===instant(x)||!eligible(c))continue
       if(type==='missing')delete c.item.ready
       else c.item.ready=source
       event.status='suggested'
      }
      if(type==='supplied'||type==='missing')continue
     }
     const binding=x.eventLinks?.find(b=>b.text===v)
     let choices=(index.get(key(x,risk,object))||[]).filter(eligible)
     if(!choices.length||binding){
      choices=(suffix.get(key(x,risk,object.slice(-2)))||[]).filter(c=>eligible(c)&&c.object.endsWith(object))
     }
     // A pronoun never selects an item by recency. Only a reviewed span may apply it.
     if(implicit)choices=(deliveries.get(key(x,false,''))||[]).filter(c=>eligible(c)&&!c.item.done&&
       c.item.flow?.actor&&c.item.state!=='received'&&instant(c.source.x)!==stamp)
     if(binding){
      event.explicit=true
      choices=choices.filter(({source:s})=>s.x.id===binding.id&&s.version===binding.version&&s.offset===binding.offset&&s.length===binding.length)
      if(!choices.length){event.status='stale';continue}
     }
     // Reserve all possible targets before filtering on current state. Otherwise
     // a simultaneous reopen can silently pick an older completed occurrence.
     for(const c of choices){
      if((binding||c.object===object)&&instant(c.source.x)!==instant(x)){
       if(!contenders.has(c.item))contenders.set(c.item,[])
       contenders.get(c.item).push({event,type,when})
      }
     }
     // A completed instance must not block the next occurrence of the same task.
     // Explicit links never fall through to another candidate.
     if(!binding&&choices.length>1){
      const active=choices.filter(c=>!c.manual&&c.item.done===revives(type))
      if(active.length)choices=active
     }
     if(!choices.length)continue
     const {source:target,item,manual}=choices[0]
     if(choices.length!==1||instant(target.x)===instant(x)||(!binding&&choices[0].object!==object)){
      event.status='ambiguous'
      event.options=choices.filter(c=>instant(c.source.x)!==instant(x)&&!c.manual&&c.item.done===revives(type)).slice(0,8).map(c=>c.source)
      continue
     }
     event.target=target
     event.workId=item.workId
     pending.push({event,source,target,manual,when,type,x,item})
    }
   }
   flush()
   // Exact declarations apply from the next timestamp, in this project only.
   for(const x of batch){
    if(!x.p)continue
    for(const line of (x.title+'\n'+x.body).split(/\r?\n/)){
     const m=aliasPattern.exec(line.trim().toLowerCase())
     if(!m||!m[1].trim()||!m[2].trim())continue
     const id=key(x,false,'@'+m[1].trim())
     if(!names.has(id))names.set(id,new Set())
     names.get(id).add('@'+m[2].trim())
    }
   }
  }
  // A confirmed condition creates an independent task. Match the exact
  // source span and version, never infer satisfaction from a similar note.
  const activations=new Map()
  for(const x of notes){
   const a=x.activation
   if(!a||!x.parent||!x.p||x.versions?.length)continue
   const items=facts.get(x).items
   if(items.length!==1||items[0].k!=='todo'||items[0].v!==x.title)continue
   const id=JSON.stringify([x.parent,x.p,!!x.demo,a.version,a.offset,a.length])
   if(!activations.has(id))activations.set(id,[])
   activations.get(id).push(ref(x,x.title,0))
  }
  for(const e of events){
   if(e.type!=='conditional'||e.status!=='waiting')continue
   const {x,version,offset,length}=e.source
   const matches=activations.get(JSON.stringify([x.id,x.p,!!x.demo,version,offset,length]))
   if(matches?.length===1&&matches[0].x.day>=x.day){
    e.status='activated'
    e.target=matches[0]
   }else if(matches?.length>1)e.status='conflict'
  }
  return {events,extract:x=>facts.get(x)||capture(x)}
 }
 return {proposal,confirmed,flow,deliveryEvent,conditional,qualifier,qualification,parse,replay,caveat,correction}
}
if(typeof module!=='undefined')module.exports={makeEventEngine,workId,checkedAt}
