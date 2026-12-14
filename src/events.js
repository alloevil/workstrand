// Compile the shared grammar once. Events are derived from exact quotes, never from summaries.
function makeEventEngine(spec){
 const compile=s=>new RegExp(s.replaceAll('<date>',spec.date).replaceAll('<verb>',spec.verb)
  .replaceAll('<past>',Object.keys(spec.past).join('|')),'i')
 const rules=spec.rules.map(([kind,pattern,order])=>[kind,compile(pattern),order.split('-')])
 const conditional=compile(spec.conditional), guard=compile(spec.guard)
 const uncertainty=compile(spec.uncertain), changeCue=compile(spec.changeCue)
 const uncertain=text=>uncertainty.test(text)&&changeCue.test(text)
 const prefix=compile(spec.prefix), lead=compile(spec.lead), article=compile(spec.article)
 const before=compile('^<date>(?:之前|前)?\\s*'), after=compile('\\s+(?:(?:by|on) )?<date>$')
 const action=compile('^(<verb>)(?![a-z])\\s*(?:的)?(.{2,80})$')
 const clean=s=>s.trim().toLowerCase().replace(/[。.！!]+$/,'').replace(prefix,'').trim()
 function subject(text,verb='',risk=false){
  let object=clean(text)
  if(!risk){
   object=object.replace(lead,'').replace(before,'').replace(after,'').trim()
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
  if(uncertain(text))return {type:'unverified'}
  if(text.length>240)return
  if(conditional.test(text))return {type:'conditional'}
  if(guard.test(text))return
  const normalized=clean(text)
  for(const [type,re,order] of rules){
   const match=re.exec(normalized)
   if(!match)continue
   const {object,date,verb,shortage}=Object.fromEntries(order.map((k,i)=>[k,match[i+1]]))
   return {type,...subject(shortage?shortage+'不足':object,verb,type==='resolved'),date}
  }
 }
 // An index of original task/risk subjects prevents broad substring matches.
 function replay(rows,day,capture,dueDate){
  const index=new Map(), suffix=new Map(), events=[], facts=new WeakMap()
  const key=(x,risk,object)=>JSON.stringify([x.p,!!x.demo,risk,object])
  const instant=x=>x.day+'T'+(x.time||'00:00')+'|'+(x.createdAt||'')
  const notes=rows.filter(x=>!x.wiki&&x.day<=day).sort((a,b)=>instant(a).localeCompare(instant(b))||a.id.localeCompare(b.id))
  function ref(x,v,n=-1){
   // A manual link stores a span, never a copy of a different note's text.
   const text=x.title+'\n'+x.body
   return {x,v,n,version:1+(x.versions?.length||0),offset:[...text.slice(0,text.indexOf(v))].length,length:[...v].length}
  }
  for(const x of notes){
   const raw=capture(x)
   const items=raw.items.map(o=>({...o}))
   facts.set(x,{...raw,items})
   for(const [n,o] of items.entries()){
    if(!['todo','risk'].includes(o.k)||!x.p)continue
    const risk=o.k==='risk', {object,verb}=subject(o.v,'',risk)
    if(object.length<2)continue
    const k=key(x,risk,object)
    if(!index.has(k))index.set(k,[])
    const entry={source:ref(x,o.v,n),item:o,verb,manual:o.done,object}
    index.get(k).push(entry)
    const short=key(x,risk,object.slice(-2))
    if(!suffix.has(short))suffix.set(short,[])
    suffix.get(short).push(entry)
   }
   for(const {v,update} of raw.updates){
    const {type,object,verb,date}=update, source=ref(x,v)
    const event={type,source,status:'unmatched'}
    events.push(event)
    if(x.ignoredEvents?.includes(v)){event.status='ignored';continue}
    if(type==='conditional'||type==='unverified'){event.status='waiting';continue}
    const when=date?dueDate(date,x.day):''
    if(date&&!when){event.status='invalid';continue}
    const risk=type==='resolved'
    const eligible=c=>(!x.parent||x.parent===c.source.x.id)&&(!verb||verb===c.verb)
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
    // A completed instance must not block the next occurrence of the same task.
    // Explicit links never fall through to another candidate.
    if(!binding&&choices.length>1){
     const active=choices.filter(c=>!c.manual&&c.item.done===(type==='reopened'))
     if(active.length)choices=active
    }
    if(!choices.length)continue
    const {source:target,item,manual}=choices[0]
    if(choices.length!==1||instant(target.x)===instant(x)||(!binding&&choices[0].object!==object)){
     event.status='ambiguous'
     event.options=choices.filter(c=>instant(c.source.x)!==instant(x)&&!c.manual&&c.item.done===(type==='reopened')).slice(0,8).map(c=>c.source)
     continue
    }
    event.target=target
    if(manual||item.done!==(type==='reopened')){event.status='blocked';continue}
    event.status='applied'
    // An empty override deliberately clears the original deadline.
    if(type==='reopened')item.when=''
    if(when){
     event.before=item.when??dueDate(item.v,target.x.day)
     item.when=event.when=when
    }
    if(type==='completed'){
     const deadline=item.when??dueDate(item.v,target.x.day)
     if(deadline)event.daysEarly=(Date.parse(deadline)-Date.parse(x.day))/86400000
    }
    item.done=!['rescheduled','reopened'].includes(type)
    item.state=type
    item.update=source
   }
  }
  return {events,extract:x=>facts.get(x)||capture(x)}
 }
 return {conditional,uncertain,parse,replay}
}
if(typeof module!=='undefined')module.exports={makeEventEngine}
