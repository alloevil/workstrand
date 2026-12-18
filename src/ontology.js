// Identity decisions belong to a source revision, not to the literal spelling of a name.
function validIdentityLog(events){
 const id=v=>typeof v==='string'&&/^[a-zA-Z0-9-]{1,120}$/.test(v)
 return Array.isArray(events)&&events.every(e=>e&&id(e.batch)&&id(e.person)&&(!e.undo||id(e.undo))&&
  [e.project,e.name,e.label,e.at,e.reason].every(s=>typeof s==='string')&&e.name.trim()&&e.label.trim()&&e.label.length<=80&&
  e.reason.trim()&&e.reason.length<=400&&Number.isFinite(Date.parse(e.at))&&
  Number.isSafeInteger(e.version)&&e.version>0&&Number.isSafeInteger(e.total)&&e.total>0)
}
function resolvePerson(x,raw){
 const name=raw.trim().replace(/^@/,'')
 const events=(x.identityLog||[]).filter(e=>e.name===name)
 const cancelled=new Set(events.map(e=>e.undo).filter(Boolean))
 const current=events.filter(e=>!e.undo&&!cancelled.has(e.batch)).at(-1)
 const stale=current&&(current.project!==x.p||current.version!==(x.versions?.length||0)+1)
 const label=(!stale&&current?.label)||x.aliases?.find(a=>a.name===name)?.as||name
 const person=(!stale&&current?.person)||''
 const key=JSON.stringify([x.p,person?'id':stale?'stale':'raw',person||label,stale?x.id:''])
 return {name,key,label,person,stale:!!stale,event:current}
}
function identityHistory(rows){
 const groups=new Map(),undone=new Set(),byId=new Map(rows.map(x=>[x.id,x]))
 for(const x of rows)for(const e of x.identityLog||[]){
  if(e.undo)undone.add(e.undo)
  if(!groups.has(e.batch))groups.set(e.batch,{...e,entries:[]})
  groups.get(e.batch).entries.push({id:x.id,title:x.title,name:e.name,version:e.version})
 }
 return [...groups.values()].reverse().sort((a,b)=>b.at.localeCompare(a.at)).map(g=>({...g,undone:undone.has(g.batch),
  canUndo:!g.undo&&!undone.has(g.batch)&&g.total===g.entries.length&&g.entries.every(v=>{
   const x=byId.get(v.id)
   const r=x&&resolvePerson(x,v.name)
   return r&&!r.stale&&r.event?.batch===g.batch
  })}))
}
function identityUpdate(rows,action,batch,at){
 const {project,label,person,reason,selection,undo}=action
 const original=undo&&identityHistory(rows).find(g=>g.batch===undo&&g.canUndo)
 if(undo&&!original)throw Error('Outdated operation')
 const list=original?original.entries:selection
 if(!Array.isArray(list)||!list.length||!reason.trim())throw Error('Invalid selection')
 const unique=new Set()
 const changes=new Map(),pool=new Map(rows.map(x=>[x.id,x]))
 for(const {id,name} of list){
  const x=pool.get(id),key=JSON.stringify([id,name])
  if(!x||x.wiki||x.p!==project||unique.has(key)||(!undo&&!extract(x).originals.includes(name)))throw Error('Stale source')
  unique.add(key)
  const event={batch,project,name,at,reason:reason.trim(),version:(x.versions?.length||0)+1,total:list.length,
   label:original?original.label:label.trim(),person:original?original.person:person,...(undo?{undo}:{})}
  if(!validIdentityLog([event]))throw Error('Invalid event')
  if(!changes.has(x))changes.set(x,[])
  changes.get(x).push(event)
 }
 return rows.map(x=>changes.has(x)?{...x,identityLog:[...(x.identityLog||[]),...changes.get(x)]}:x)
}
const cache=new WeakMap()
const capturePolicy=globalThis.workstrandCapture||require('../backend/capture.json')
const captureRegex=spec=>Object.fromEntries(Object.entries(spec).map(([k,v])=>[k,new RegExp(v,'i')]))
const capturePatterns=captureRegex(Object.fromEntries(Object.entries(capturePolicy).filter(([,v])=>typeof v==='string')))
const captureLabels=captureRegex(capturePolicy.labels),captureSignals=captureRegex(capturePolicy.signals)
const captureKind=(patterns,text)=>Object.keys(patterns).find(k=>patterns[k].test(text))||''
function explicitProject(text){
 const tags=[...text.matchAll(/(?:^|\s)#([^\s，。；：,;:]+)/gu)].map(m=>m[1])
 const named=[...text.matchAll(/^(?:项目名称|项目名|项目|project)\s*[:：]\s*([^，,。\n；;]{1,60})/gim)].map(m=>m[1].trim())
 const projects=new Set([...tags,...named])
 return projects.size===1?[...projects][0]:''
}
function validJournalEvent(m){
 const e=m.event
 if(e===undefined)return true
 const anchored=(span,q)=>Array.isArray(span)&&span.length===2&&span.every(Number.isInteger)&&
  span[0]>=0&&span[0]<span[1]&&span[1]<=m.raw.length&&m.raw.slice(...span)===q
 return !!e&&typeof e.type==='string'&&typeof e.stage==='string'&&/^[a-z]{1,32}$/.test(e.type)&&/^[a-z]{1,32}$/.test(e.stage)&&
  (m.evidence?anchored(e.span,m.evidence):e.span===undefined&&e.type==='note')&&
  Array.isArray(e.fields)&&e.fields.length===Object.keys(m.fields).length&&new Set(e.fields.map(f=>f?.name)).size===e.fields.length&&
  e.fields.every(f=>f&&typeof f.name==='string'&&Object.hasOwn(m.fields,f.name)&&typeof f.value==='string'&&f.value.length<=500&&anchored(f.span,m.fields[f.name]))&&
  Array.isArray(e.facts)&&e.facts.length===m.facts.length&&e.facts.every((span,i)=>anchored(span,m.facts[i].quote))
}
function validOrganisation(x){
 const m=x.organised
 const exact=v=>typeof v==='string'&&m.raw.includes(v)
 return typeof m.raw==='string'&&m.raw.length<=14000&&(m.raw===x.title+'\n'+x.body||
  m.raw.trim().split('\n')[0]===x.title&&m.raw.trim().slice(x.title.length).trim()===x.body)&&
  typeof m.template==='string'&&m.template.length<=48&&exact(m.evidence)&&
  m.fields&&typeof m.fields==='object'&&!Array.isArray(m.fields)&&Object.keys(m.fields).length<=8&&Object.values(m.fields).every(exact)&&
  Array.isArray(m.facts)&&m.facts.length<=12&&m.facts.every(f=>f&&Object.hasOwn(captureLabels,f.kind)&&exact(f.quote))&&
  Array.isArray(m.sources)&&m.sources.every(s=>s&&typeof s.project==='string'&&typeof s.day==='string')&&
  typeof m.batch==='string'&&Number.isInteger(m.index)&&Number.isInteger(m.count)&&m.index>=0&&m.index<m.count&&m.count<=12&&validJournalEvent(m)
}
function matchProject(text,known){
 const tag=text.match(/(?:^|\s)#([^\s，。；：,;:]+)/u)?.[1]
 if(tag)return tag
 const inline=text.match(/(?:项目名称|项目名|^项目|^project)\s*[:：]\s*([^，,。\n；;]{1,60})/im)?.[1]?.trim()
 if(inline)return inline
 const candidates=new Set(text.match(/\b[A-Za-z][A-Za-z0-9]+(?:\+[A-Za-z][A-Za-z0-9]+)+\b/g)||[])
 const lower=text.toLowerCase()
 for(const p of known){
  if(!p||p==='*')continue
  const key=p.toLowerCase()
  let i=-1
  while((i=lower.indexOf(key,i+1))!==-1){
   if(/^[a-z0-9]/.test(key)&&/[a-z0-9]/.test(lower[i-1]||''))continue
   if(/[a-z0-9]$/.test(key)&&/[a-z0-9]/.test(lower[i+p.length]||''))continue
   candidates.add(p);break
  }
 }
 const names=[...candidates].filter(p=>![...candidates].some(q=>p.length<q.length&&q.toLowerCase().includes(p.toLowerCase())))
 if(new Set(names.map(p=>p.toLowerCase())).size!==1)return ''
 return known.find(p=>p.toLowerCase()===names[0].toLowerCase())||names[0]
}
const engine=(typeof module!=='undefined'?require('./events').makeEventEngine:makeEventEngine)(capturePolicy.events)
const replayEvents=(rows,day)=>engine.replay(rows,day,capture,dueDate)
let eventView
function extract(x){return eventView?eventView.extract(x):capture(x)}
function capture(x){
 if(cache.has(x))return cache.get(x)
 let t=x.title+'\n'+x.body, ai=x.knowledge
 let people=[...new Set([...(t.match(/(?:^|\s|[，：、])@[\p{L}\p{N}_·-]+/gu)||[]).map(v=>v.split('@')[1]),...(Array.isArray(ai?.people)?ai.people.filter(v=>typeof v==='string'):[])])]
 const parts=[],items=[],updates=[],seen=new Set()
 const corrections=new Map((x.corrections||[]).map(c=>[c.text,c.kind]))
 const reviewed=new Set((x.decisions||[]).map(r=>r.quote))
 const closed=new Set(x.closed||[])
 const locked=v=>corrections.has(v)||reviewed.has(v)||closed.has(v)
 const model=Object.keys(captureLabels).flatMap(k=>(Array.isArray(ai?.[k])?ai[k].slice(0,20):[])
   .filter(q=>typeof q==='string'&&q.trim().length>=2).map(q=>[q.trim(),k]))
 if(x.captureMode==='semantic'){
  // New journal entries only use explicit markup, corrections and grounded model spans.
  const facts=new Map()
  function put(q,k,origin){
   if(q&&t.includes(q))facts.set(q,{v:q,k,origin,done:k==='todo'&&closed.has(q)})
  }
  // Background extraction must not resurrect facts removed in the saved preview.
  if(!x.organised)for(const [q,k] of model)put(q,k,'model')
  const delivery=engine.deliveryEvent(x)
  for(const f of x.organised?.facts||[])if(!delivery||f.kind!=='todo')put(f.quote,f.kind,'model')
  if(delivery){
   if(engine.flow(delivery))put(delivery,'todo','model')
   else updates.push({v:delivery,update:engine.parse(delivery),delivery:true})
  }
  for(const raw of t.split(/\r?\n/)){
   const q=raw.trim(),k=captureKind(captureLabels,q)
   if(k&&q.split(/[:：]/).slice(1).join('').trim())put(q,k,'user')
   if(engine.confirmed(x,q,dueDate))put(q,'todo','user')
   if(q)parts.push(q)
  }
  for(const q of reviewed)put(q,'decision','user')
  for(const [q,k] of corrections)put(q,k,'user')
  const values=[...facts.values()]
  items.push(...values.filter(f=>f.k&&!values.some(o=>o!==f&&(o.v.includes(f.v)||f.v.includes(o.v))&&
    (o.origin==='user'&&f.origin==='model'||o.origin===f.origin&&o.v.length>f.v.length))))
 }else{
 const r=capturePatterns
 const saved=[...new Set([...corrections.keys(),...reviewed,...closed])]
 const heading=engine.qualifier(x.title)
 const context=engine.caveat.test(t)?'context':t.split(r.sentence).map(s=>s.trim()).filter(s=>s&&!engine.correction(s)&&!engine.parse(s)).map(engine.qualifier).find(Boolean)
 function consume(v,reason){
  if(!v||seen.has(v))return
  seen.add(v);parts.push(v)
  let k='',origin='rule'
  const update=!locked(v)&&!r.relation.test(v)&&(reason?{type:'unverified',reason}:engine.parse(v))
  if(corrections.has(v)){k=corrections.get(v);origin='user'}
  else if(update){
   updates.push({v,update})
   return
  }
  else if(engine.confirmed(x,v,dueDate)){k='todo';origin='user'}
  else if(!locked(v)&&engine.flow(v))k='todo'
  else if(r.exclude.test(v))return
  else if(reviewed.has(v)||closed.has(v)){k=reviewed.has(v)?'decision':'todo';origin='user'}
  else if(!r.relation.test(v)){
   k=captureKind(captureLabels,v)||captureKind(captureSignals,v)
   if(!k){
    // Keep exact source spans. A competing or overlapping suggestion is ambiguous.
    const spans=new Map(saved.filter(q=>q&&v.includes(q)).map(q=>[q,'user']))
    for(const [q,kind] of model){
     if(!v.includes(q)||locked(q))continue
     spans.set(q,spans.has(q)&&spans.get(q)!==kind?'':kind)
    }
    const overlap=(q,s)=>v.indexOf(q)<v.indexOf(s)+s.length&&v.indexOf(s)<v.indexOf(q)+q.length
    for(const [q,kind] of spans){
     if(!kind||(q!==v&&seen.has(q)))continue
     if(kind==='user'){consume(q);continue}
     if([...spans.keys()].some(s=>q!==s&&overlap(q,s)))continue
     if(q!==v){seen.add(q);parts.push(q)}
     items.push({k:kind,v:q,origin:'model',done:false})
    }
   }
  }
  if(k)items.push({k,v,origin,done:k==='todo'&&closed.has(v)})
 }
 for(const [line,raw] of t.split(/\r?\n/).entries()){
  if(r.relation.test(raw.trim())){consume(raw.trim());continue}
  for(const part of raw.split(r.sentence)){
   const s=part.trim()
   const reason=engine.qualification(s,context||(line&&heading))
   if(locked(s)||engine.confirmed(x,s,dueDate)||reason||engine.correction(s)||engine.parse(s)?.type==='returned'||engine.conditional.test(s)||captureKind(captureLabels,s)||/[?？]$/.test(s))consume(s,reason)
   else for(const unit of s.split(r.clause))consume(unit.trim())
  }
 }
 }
 const names=x.captureMode==='semantic'?[]:[...t.matchAll(/(?:机构|厂商|公司|组织|vendor|company|org)\s*[:：]\s*([^，。；;,\n]{1,60})/gi)].map(m=>m[1].trim())
 if(x.captureMode!=='semantic')for(const m of t.matchAll(/(?:联系|约见|约|与|和|对接)\s*([\u4e00-\u9fff]{2,10}?(?:科技|软件|公司|研究院|事业部|部门|中心|部))(?=交流|沟通|对接|联系|讨论|开会|进行|评审|确认|安排|达成|[，。；\s]|$)/g))names.push(m[1])
 const organizations=[...new Set([...names,...(Array.isArray(ai?.organizations)?ai.organizations:[]).filter(v=>typeof v==='string'&&v&&t.includes(v))])]
 for(const line of t.split(/\r?\n/)){
  const m=line.match(/^\s*(负责人|owner|归属|team)\s*[:：]\s*@?([^|]+?)(?:\s*\||$)/i)
  if(m&&m[2].trim()&&m[2].length<=80)people.push(m[2].trim())
 }
 const originals=[...new Set(people.filter(v=>v&&t.includes(v)).map(v=>v.trim().replace(/^@/,'')))]
 const identities=[...new Map(originals.map(n=>resolvePerson(x,n)).map(v=>[v.key,v])).values()]
 people=identities.map(a=>a.label)
 const suggestion=engine.proposal(x,x.knowledge?.candidate,dueDate)
 const candidate=suggestion&&!items.some(o=>suggestion.quote.includes(o.v)&&o.origin!=='user')?suggestion:undefined
 const visible=x.demo||x.taskMode==='legacy'?updates:updates.filter(u=>u.delivery||['conditional','unverified','resolved','supplied','missing'].includes(u.update.type))
 let info={candidate,people,identities,originals,organizations,items,parts,updates:visible,summary:ai?.summary||x.title}
 cache.set(x,info);return info
}
// A matching substring alone is insufficient: a new negation can reverse a task.
function journalRevision(x,title,body){
 const m=x.organised,changed=title!==x.title||body!==x.body
 const raw=changed?title+(body?'\n'+body:''):m?.raw??x.sourceRaw??(title+(body?'\n'+body:''))
 const original=m?.raw??x.sourceRaw??(x.title+'\n'+x.body)
 const sentences=text=>text.split(/(?<=[。！？!?；;\n])|(?<=\.)\s+/u).map(s=>s.trim()).filter(Boolean)
 const current=new Set(sentences(raw)),prior=sentences(original)
 // Extra lines can leave multi-sentence and multiline excerpts intact.
 const appended=raw.startsWith(original.trim()+'\n')
 const keep=q=>!changed||!!q&&raw.includes(q)&&(appended||prior.some(s=>s.includes(q)&&current.has(s)))
 const facts=(m?.facts||[]).filter(f=>keep(f.quote))
 const fields=Object.fromEntries(Object.entries(m?.fields||{}).filter(([,v])=>keep(v)))
 const evidence=keep(m?.evidence)?m?.evidence||'':''
 const anchored=!!(evidence||facts.length||Object.keys(fields).length||!changed||current.has(prior[0]))
 return {raw,changed,keep,facts,fields,evidence,anchored}
}
function revise(x,next){
 if(JSON.stringify(x.organised)===JSON.stringify(next.organised)&&JSON.stringify(x.images||[])===JSON.stringify(next.images||[])&&!['title','body','p','day','link'].some(k=>(x[k]||'')!==(next[k]||'')))return x
 const {versions=[],...snapshot}=x
 // Preserve the original legacy spelling for audit without treating it as
 // a calendar date when this repaired note is backed up and restored.
 function archiveDay(v){
  if(v.day===undefined||calendarDay(v.day))return v
  const {day,...entry}=v
  return {...entry,legacyDay:day}
 }
 return {...next,taskMode:'model',taskAction:undefined,interpretation:undefined,eventLinks:[],ignoredEvents:[],knowledge:null,versions:[...versions.map(archiveDay),{...archiveDay(snapshot),archivedAt:new Date().toISOString()}]}
}
function graph(rows){
 const objects=new Map(),relations=[]
 const node=(id,type,fields)=>{objects.set(id,{id,type,...fields});return id}
 const link=(from,type,to)=>relations.push({from,type,to})
 const ids=new Set(rows.map(x=>x.id))
 for(const x of rows){
  const version=(x.versions?.length||0)+1,text=x.title+'\n'+x.body
  const id=node(x.id,x.wiki?'Document':'Event',{date:x.day,time:x.time,text,version})
  if(x.p)link(id,'belongsTo',node('project:'+x.p,'Project',{name:x.p}))
  if(ids.has(x.link))link(id,'references',x.link)
  if(ids.has(x.parent))link(id,'follows',x.parent)
  if(x.wiki)continue
  for(const [j,r] of (x.decisions||[]).entries()){
   const review=node(id+':review:'+j,'DecisionReview',{...r,note:id})
   link(review,'reviews',id)
   for(const kind of ['support','against'])if(r[kind]&&ids.has(r[kind].id))link(review,kind,r[kind].id)
   if(r.replacedBy&&ids.has(r.replacedBy))link(r.replacedBy,'supersedes',review)
  }
  const info=extract(x)
  for(const a of info.identities)link(id,'mentions',node('person:'+a.key,'Person',{name:a.label,project:x.p,personId:a.person,stale:a.stale}))
  for(const [j,event] of (x.identityLog||[]).entries()){
   const key=node(id+':identity:'+j,'IdentityReview',{...event,note:id})
   link(key,'reviews',id)
  }
  for(const name of info.organizations)link(id,'mentions',node('org:'+name,'Organization',{name}))
  for(const fact of info.items){
    const start=text.indexOf(fact.v),key=id+':'+version+':'+start
    node(key,'Memory',{kind:fact.k,text:fact.v,origin:fact.origin,done:fact.done})
    link(key,'supportedBy',node(key+':quote','Evidence',{note:id,version,start,end:start+fact.v.length}))
    link(key+':quote','in',id)
  }
 }
 return {schema:'workstrand/1',objects:[...objects.values()],relations}
}

// Dates in free text are resolved against the event, not the viewing date.
function relativeDay(base,n){
 const d=new Date(base+'T12:00:00Z')
 d.setUTCDate(d.getUTCDate()+n)
 return d.toISOString().slice(0,10)
}
function calendarDay(value){
 return typeof value==='string'&&/^\d{4}-\d\d-\d\d$/.test(value)&&!value.startsWith('0000')&&
  Number.isFinite(Date.parse(value))&&relativeDay(value,0)===value
}
// Keep the matched text alongside the resolved day so dependency names and
// deadlines use the same grammar. No date is removed from the source note.
function deadlineMention(t,base){
 const explicit=t.match(/(?:^|[^\d])((\d{4})[-/](\d{1,2})[-/](\d{1,2})|(\d{4})年(\d{1,2})月(\d{1,2})日?)(?!\d)/)
 if(explicit){
  const [y,m,d]=explicit.slice(explicit[2]?2:5,explicit[2]?5:8)
  const when=y+'-'+m.padStart(2,'0')+'-'+d.padStart(2,'0')
  return calendarDay(when)?{when,token:explicit[1]}:null
 }
 if(!calendarDay(base))return null
 const relative=(token,n)=>({when:relativeDay(base,n),token})
 const later=t.match(/后天|後天|明後日|모레|übermorgen|après-demain|pasado mañana|day after tomorrow/i)
 if(later)return relative(later[0],2)
 const tomorrow=t.match(/明天|明日(?!曜)|내일|\b(?:morgen|demain|mañana|tomorrow)\b/i)
 if(tomorrow)return relative(tomorrow[0],1)
 const current=t.match(/今天|今日|오늘|\b(?:heute|aujourd[’']hui|hoy|today)\b/i)
 if(current)return {token:current[0],when:base}
 const w=t.match(/(下|本|这|這)?(?:周|週|星期)([一二三四五六日天])|\b(next |this )?(mon|tue|wed|thu|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?\b/i)
 const dow=(new Date(base+'T12:00:00Z').getUTCDay()+6)%7
 if(!w){
  const week=['月曜日|월요일|montag|lundi|lunes','火曜日|화요일|dienstag|mardi|martes','水曜日|수요일|mittwoch|mercredi|miércoles','木曜日|목요일|donnerstag|jeudi|jueves','金曜日|금요일|freitag|vendredi|viernes','土曜日|토요일|samstag|samedi|sábado','日曜日|일요일|sonntag|dimanche|domingo']
  const lower=t.toLowerCase()
  for(const [i,names] of week.entries()){
   const token=names.split('|').find(v=>lower.includes(v))
   if(token)return relative(t.slice(lower.indexOf(token),lower.indexOf(token)+token.length),(i-dow+7)%7)
  }
  return null
 }
 const target=w[2]?Math.min(6,'一二三四五六日天'.indexOf(w[2])):['mon','tue','wed','thu','fri','sat','sun'].indexOf(w[4].toLowerCase())
 const prefix=(w[1]||w[3]||'').trim().toLowerCase()
 return relative(w[0],target-dow+((prefix==='下'||prefix==='next'||(!prefix&&target<dow))?7:0))
}
function dueDate(t,base){
 return deadlineMention(t,base)?.when||''
}
function taskTopic(item,day){
 if(item.flow?.topic)return item.flow.topic
 const name=item.v.replace(/^(?:待办|待辦|todo|task)\s*[:：]\s*/i,'').replace(/[.。]$/,'').trim()
 const token=deadlineMention(name,day)?.token
 if(!token)return name
 // Only trim dates at the boundaries. Preserve dates embedded in a title.
 if(name.startsWith(token))return name.slice(token.length).trim()||name
 if(name.endsWith(token))return name.slice(0,-token.length).trim()||name
 return name
}
function identity(v){return v.normalize('NFKC').toLowerCase().replace(/[\s。.!！]+$/g,'').replace(/\s+/g,' ').trim()}
function analyzeEvent(f){
 const meetings=f.parts.filter(v=>/开会|会议|评审会|周会|例会|约见|meeting|sync with|standup/i.test(v)&&!/(已取消|取消会议|cancelled|canceled)/i.test(v))
 const measures=[]
 for(const v of f.parts){
  const m=v.match(/([\p{L}\d _-]{1,30})\s*[:：=]\s*(\d+(?:\.\d+)?)\s*(%|％|ms|秒|分钟|天|GB|万|元)?/iu)
  if(m&&!/^(待办|决定|决策|风险|todo|task|meeting|会议)$/i.test(m[1].trim())&&!/^\d+$/.test(m[1].trim())){
   measures.push({name:m[1].trim(),value:m[2]+(m[3]||'').replace('％','%'),unit:(m[3]||'').replace('％','%'),v})
  }
 }
 return {meetings,measures}
}
function createIndex(){
 const memo=new Map()
 return function index(rows,now,view=replayEvents(rows,now)){
  const pages=new Map(),tasks=[],meetings=[],stale=[],changes=[],seen=new Set()
  const list=rows.filter(x=>!x.wiki&&x.day<=now).sort((a,b)=>(b.day+b.time).localeCompare(a.day+a.time))
  function pageFor(type,name,person){
   const key=type+':'+(person?.key||name)
   if(!pages.has(key))pages.set(key,{key,type,name,person,notes:[],facts:new Map(),metrics:new Map()})
   return pages.get(key)
  }
  for(const x of list){
   seen.add(x.id)
   const f=view.extract(x)
   const sig=JSON.stringify([x.title,x.body,x.closed,x.knowledge,x.aliases,x.corrections,x.p,x.identityLog,x.decisions,x.versions?.length])
   if(memo.get(x.id)?.sig!==sig)memo.set(x.id,{sig,...analyzeEvent(f)})
   const {meetings:ms,measures}=memo.get(x.id)
   const project=pageFor('project',x.p)
   const groups=[project,...f.identities.map(a=>pageFor('person',a.label,a)),...f.organizations.map(n=>pageFor('org',n))]
   for(const g of groups)g.notes.push(x)
   for(const v of ms){
    const when=dueDate(v,x.day)||x.day
    if(when>=now&&when<=relativeDay(now,7))meetings.push({x,v,when})
   }
   for(const o of measures){
    const key=identity(o.name)+'|'+o.unit
    if(!project.metrics.has(key))project.metrics.set(key,[])
    project.metrics.get(key).push({...o,x})
   }
   f.items.forEach((o,n)=>{
    if(o.k==='todo'&&!o.done)tasks.push({...o,x,n,when:o.when??dueDate(o.v,x.day)})
    for(const g of groups){
     const id=JSON.stringify([x.p,o.k,identity(o.v),o.k==='todo'?x.id:''])
     if(!g.facts.has(id))g.facts.set(id,{...o,refs:[]})
     g.facts.get(id).refs.push({x,n})
    }
   })
  }
  for(const id of memo.keys())if(!seen.has(id))memo.delete(id)
  for(const p of pages.values()){
   p.facts=[...p.facts.values()]
   if(p.type!=='project')continue
   const last=p.notes.find(x=>x.day<=now)
   if(p.name&&last&&last.day<=relativeDay(now,-7)&&p.facts.some(o=>o.k==='todo'&&!o.done))stale.push(p)
   for(const chain of p.metrics.values()){
    const prev=chain.find(o=>o.value!==chain[0].value)
    if(prev)changes.push({project:p,current:chain[0],prev})
   }
  }
  return {pages:[...pages.values()],tasks:tasks.sort((a,b)=>(a.when||'z').localeCompare(b.when||'z')),meetings:meetings.sort((a,b)=>a.when.localeCompare(b.when)),stale,changes}
 }
}
// Reconstruct from eligible prior entries, then filter the changes shown.
// The original notes remain available locally but are never added to a model request.
function periodWork(rows,start,end,project,today){
 const cutoff=end<today?end:today
 const pool=rows.filter(x=>!x.wiki&&x.day<=cutoff&&(!project||x.p===project))
 const view=replayEvents(pool,cutoff),tasks=[],changes=[]
 const touched=new Set()
 for(const e of view.events){
  if(e.source.x.day>=start&&e.status==='applied'&&e.workId)touched.add(e.workId)
 }
 for(const x of pool){
  for(const [n,o] of view.extract(x).items.entries()){
   if(o.k!=='todo')continue
   for(const c of x.checks||[]){
    if(c.quote!==o.v||c.day<start||c.day>cutoff)continue
    changes.push({...c,x,workId:o.workId})
    touched.add(o.workId)
   }
   const when=o.when??dueDate(o.v,x.day)
   const due=!!when&&when>=start&&when<=end
   if(!o.done&&(due||x.day>=start||touched.has(o.workId)||o.ready?.x.day>=start)){
    tasks.push({...o,x,n,when,carry:x.day<start,due})
   }
  }
 }
 return {...view,tasks,changes}
}
if(typeof module!=='undefined')module.exports={taskTopic,calendarDay,periodWork,replayEvents,relativeDay,matchProject,validIdentityLog,identityUpdate,identityHistory,resolvePerson,createIndex,extract,graph,dueDate,revise}
