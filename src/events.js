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
// Compile the shared grammar once. Events are derived from exact quotes, never from summaries.
function makeEventEngine(spec){
 const compile=s=>new RegExp(s.replaceAll('<date>',spec.date).replaceAll('<verb>',spec.verb)
  .replaceAll('<past>',Object.keys(spec.past).join('|')),'i')
 const rules=spec.rules.map(([kind,pattern,order])=>[kind,compile(pattern),order.split('-')])
 const flows=spec.flow.map(([mode,pattern,order])=>[mode,compile(pattern),order.split('-')])
 function flow(text){
  if(text.length>240||conditional.test(text)||qualifier(text)||/[？?]$/.test(text))return
  const plain=text.replace(/^#[^\s，,。]+\s+/,'').replace(/[。.！!]+$/,'').trim()
  for(const [mode,pattern,keys] of flows){
   const m=pattern.exec(plain)
   if(!m)continue
   const value=Object.fromEntries(keys.map((k,i)=>[k,m[i+1].trim()]))
   if(Object.values(value).some(v=>!v))return
   if(value.actor&&/^(我|我们|i|we)$/i.test(value.actor))return
   return {mode,...value}
  }
 }
 const receiptCorrection=compile(spec.receiptCorrection)
 const corrections=[spec.correction,spec.retraction].map(compile)
 const caveat=compile(spec.caveat)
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
  if(!changeCue.test(text)||conditional.test(text))return
  const reason=qualifier(text)||heading
  if(reason)return reason
  if(guard.test(text))return 'context'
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
  for(const [type,re,order] of rules){
   const match=re.exec(normalized)
   if(!match)continue
   const {object,date,verb,shortage,actor}=Object.fromEntries(order.map((k,i)=>[k,match[i+1]]))
   if(actor)return {type,object:object.trim(),verb:'@'+actor.trim(),date}
   if(type==='rescheduled'&&!verb)return {type,...subject(object),literal:object.trim(),date}
   if(type==='missing')return {type,object:object.trim(),verb:''}
   if(type==='resumed')return {type,object:object.trim(),verb:'@resume'}
   return {type,...subject(shortage?shortage+'不足':object,verb,type==='resolved'||type==='supplied'),date}
  }
 }
 // An index of original task/risk subjects prevents broad substring matches.
 function replay(rows,day,capture,dueDate){
  const revives=type=>['reopened','corrected','returned'].includes(type)
  const index=new Map(), suffix=new Map(), events=[], facts=new WeakMap()
  const key=(x,risk,object)=>JSON.stringify([x.p,!!x.demo,risk,object])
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
    const retained=raw.items.filter(o=>{
     if(!x.p||o.k!=='todo'||closed.has(o.v)||x.ignoredEvents?.includes(o.v)||o.origin!=='rule')return true
     const next=flow(o.v)
     if(next?.mode!=='promise'||!dueDate(next.date,x.day))return true
     const object=next.topic.toLowerCase(), verb='@'+next.actor.toLowerCase()
     const matches=(index.get(key(x,false,object))||[]).filter(c=>c.verb===verb&&c.item.flow?.actor&&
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
     const risk=o.k==='risk', track=!risk&&flow(o.v)
     const {object,verb}=track?{object:track.topic.toLowerCase(),verb:track.actor?'@'+track.actor.toLowerCase():'@resume'}:subject(o.v,'',risk)
     if(track){
      o.flow=track
      if(track.date)o.when=dueDate(track.date,x.day)
     }
     if(object.length<2)continue
     const k=key(x,risk,object)
     if(!index.has(k))index.set(k,[])
     const entry={source:ref(x,o.v,n),item:o,verb,manual:o.done,object}
     index.get(k).push(entry)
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
     const eligible=c=>(!x.parent||x.parent===c.source.x.id)&&(!verb||verb===c.verb)
      &&(type!=='started'||!c.item.flow)
      &&(type!=='resumed'||c.item.flow?.dependency)
      &&(!['followed','received','accepted','rejected'].includes(type)||c.item.flow?.actor)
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
 return {flow,conditional,qualifier,qualification,parse,replay,caveat,correction}
}
if(typeof module!=='undefined')module.exports={makeEventEngine,workId,checkedAt}
