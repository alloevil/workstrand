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
function extract(x){
 if(cache.has(x))return cache.get(x)
 let t=x.title+'\n'+x.body, ai=x.knowledge
 let people=[...new Set([...(t.match(/(?:^|\s|[，：、])@[\p{L}\p{N}_·-]+/gu)||[]).map(v=>v.split('@')[1]),...(ai?.people||[])])]
 let items=[]
 function put(k,v,origin='rule'){
  v=v.trim()
  if(!v||items.some(y=>y.k===k&&y.v===v))return
  items.push({k,v,origin,done:k==='todo'&&(x.closed||[]).includes(v)})
 }
 const parts=[...new Set(t.split(/[\n。！；;]|(?<=[.!?])\s+/).map(s=>s.trim()).filter(Boolean))]
 for(let s of parts){
  const user=x.corrections?.find(c=>c.text===s)
  if(user){if(user.kind)put(user.kind,s,'user');continue}
  if(/尚未决定|未确定|无需|不需要|是否|[？?]$/.test(s))continue
  if(/^(?:[-*]\s*)?\[x\]|^(?:已完成|已解决)/i.test(s))continue
  if(/^(?:not decided|no decision|no action|completed|done)\b/i.test(s))continue
  const explicit=s.match(/^(?:[-*]\s*)?([^:：]{1,32}?)\s*[:：]/u)?.[1]?.toLowerCase()
  if(explicit){
   const tags={
    decision:['决定','決定','决策','決策','结论','結論','decision','결정','entscheidung','décision','decisión'],
    todo:['待办','待辦','任务','任務','todo','to-do','task','action item','タスク','할 일','aufgabe','à faire','tarea'],
    risk:['风险','風險','阻塞','问题','問題','risk','リスク','위험','risiko','risque','riesgo'],
    insight:['经验','經驗','lesson','insight','教訓','교훈','erkenntnis','leçon','lección']
   }
   const key=Object.keys(tags).find(k=>tags[k].includes(explicit))
   if(key){put(key,s);continue}
   if(['depends on','依赖','依賴','关系','關係','relation','owner','负责人','負責人','phase','阶段','階段'].includes(explicit))continue
  }
  const enKind=/\b(?:to[- ]?do|task:|action item|next step|follow up|promised to|due by|we need to)\b/i.test(s)?'todo':/\b(?:risk|blocked|blocker|delay)\b/i.test(s)?'risk':/\b(?:decision|decided|agreed to|we chose)\b/i.test(s)?'decision':/\b(?:lesson|insight|learned|root cause)\b/i.test(s)?'insight':''
  if(enKind){put(enKind,s);continue}
  let k=/^(决定|决策|结论)[:：]/.test(s)?'decision':/^(风险|阻塞|问题)[:：]/.test(s)?'risk':/待办|TODO|承诺|答应|截止|下一步|跟进|计划|需要|明天|下周|^\s*[-*]?\s*\[ \]/i.test(s)?'todo':/风险|阻塞|卡点|未解决|延期|问题[:：]|瓶颈/.test(s)?'risk':/决定|决策|敲定|确定|达成一致|结论|最终采用|确认采用|明确采用|定为|同意采用/.test(s)?'decision':/经验|教训|复盘|注意事项|解决方案|根因|心得|踩坑/.test(s)?'insight':''
  if(k)put(k,s)
 }
 if(ai)for(let k of ['decision','todo','risk','insight'])for(let v of ai[k]||[]){
  let s=parts.find(s=>v&&s.includes(v))
  if(s&&!items.some(o=>o.v===s)&&!x.corrections?.some(c=>c.text===s))put(k,s,'model')
 }
 const names=[...t.matchAll(/(?:机构|厂商|公司|组织|vendor|company|org)\s*[:：]\s*([^，。；;,\n]{1,60})/gi)].map(m=>m[1].trim())
 const organizations=[...new Set([...names,...(Array.isArray(ai?.organizations)?ai.organizations:[]).filter(v=>typeof v==='string'&&v&&t.includes(v))])]
 for(const line of t.split(/\r?\n/)){
  const m=line.match(/^\s*(负责人|owner|归属|team)\s*[:：]\s*@?([^|]+?)(?:\s*\||$)/i)
  if(m&&m[2].trim()&&m[2].length<=80)people.push(m[2].trim())
 }
 const originals=[...new Set(people.filter(v=>v&&t.includes(v)).map(v=>v.trim().replace(/^@/,'')))]
 const identities=[...new Map(originals.map(n=>resolvePerson(x,n)).map(v=>[v.key,v])).values()]
 people=identities.map(a=>a.label)
 let info={people,identities,originals,organizations,items,parts,summary:ai?.summary||x.title}
 cache.set(x,info);return info
}
function revise(x,next){
 if(JSON.stringify(x.images||[])===JSON.stringify(next.images||[])&&!['title','body','p','day','link'].some(k=>(x[k]||'')!==(next[k]||'')))return x
 const {versions=[],...snapshot}=x
 return {...next,knowledge:null,versions:[...versions,{...snapshot,archivedAt:new Date().toISOString()}]}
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
function dueDate(t,base){
 const explicit=t.match(/\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})|(\d{4})年(\d{1,2})月(\d{1,2})日?/)
 if(explicit){
  const [y,m,d]=explicit.slice(explicit[1]?1:4,explicit[1]?4:7)
  const s=y+'-'+m.padStart(2,'0')+'-'+d.padStart(2,'0')
  return !isNaN(Date.parse(s))&&relativeDay(s,0)===s?s:''
 }
 if(/后天|後天|明後日|모레|übermorgen|après-demain|pasado mañana|day after tomorrow/i.test(t))return relativeDay(base,2)
 if(/明天|明日(?!曜)|내일|\b(?:morgen|demain|mañana|tomorrow)\b/i.test(t))return relativeDay(base,1)
 if(/今天|今日|오늘|\b(?:heute|aujourd[’']hui|hoy|today)\b/i.test(t))return base
 const w=t.match(/(下|本|这|這)?(?:周|週|星期)([一二三四五六日天])|\b(next |this )?(mon|tue|wed|thu|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?\b/i)
 if(!w){
  const week=['月曜日|월요일|montag|lundi|lunes','火曜日|화요일|dienstag|mardi|martes','水曜日|수요일|mittwoch|mercredi|miércoles','木曜日|목요일|donnerstag|jeudi|jueves','金曜日|금요일|freitag|vendredi|viernes','土曜日|토요일|samstag|samedi|sábado','日曜日|일요일|sonntag|dimanche|domingo']
  const i=week.findIndex(names=>names.split('|').some(v=>t.toLowerCase().includes(v)))
  return i<0?'':relativeDay(base,(i-(new Date(base+'T12:00:00Z').getUTCDay()+6)%7+7)%7)
 }
 const dow=(new Date(base+'T12:00:00Z').getUTCDay()+6)%7
 const target=w[2]?Math.min(6,'一二三四五六日天'.indexOf(w[2])):['mon','tue','wed','thu','fri','sat','sun'].indexOf(w[4].toLowerCase())
 const prefix=(w[1]||w[3]||'').trim().toLowerCase()
 return relativeDay(base,target-dow+((prefix==='下'||prefix==='next'||(!prefix&&target<dow))?7:0))
}
function identity(v){return v.normalize('NFKC').toLowerCase().replace(/[\s。.!！]+$/g,'').replace(/\s+/g,' ').trim()}
function analyzeEvent(x){
 const f=extract(x)
 const meetings=f.parts.filter(v=>/开会|会议|评审会|周会|例会|约见|meeting|sync with|standup/i.test(v)&&!/(已取消|取消会议|cancelled|canceled)/i.test(v))
 const measures=[]
 for(const v of f.parts){
  const m=v.match(/([\p{L}\d _-]{1,30})\s*[:：=]\s*(\d+(?:\.\d+)?)\s*(%|％|ms|秒|分钟|天|GB|万|元)?/iu)
  if(m&&!/^(待办|决定|决策|风险|todo|task|meeting|会议)$/i.test(m[1].trim())&&!/^\d+$/.test(m[1].trim())){
   measures.push({name:m[1].trim(),value:m[2]+(m[3]||'').replace('％','%'),unit:(m[3]||'').replace('％','%'),v})
  }
 }
 return {f,meetings,measures}
}
function createIndex(){
 const memo=new Map()
 return function index(rows,now){
  const pages=new Map(),tasks=[],meetings=[],stale=[],changes=[],seen=new Set()
  const list=rows.filter(x=>!x.wiki).sort((a,b)=>(b.day+b.time).localeCompare(a.day+a.time))
  function pageFor(type,name,person){
   const key=type+':'+(person?.key||name)
   if(!pages.has(key))pages.set(key,{key,type,name,person,notes:[],facts:new Map(),metrics:new Map()})
   return pages.get(key)
  }
  for(const x of list){
   seen.add(x.id)
   const sig=JSON.stringify([x.title,x.body,x.closed,x.knowledge,x.aliases,x.corrections,x.p,x.identityLog,x.versions?.length])
   if(memo.get(x.id)?.sig!==sig)memo.set(x.id,{sig,...analyzeEvent(x)})
   const {f,meetings:ms,measures}=memo.get(x.id)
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
    if(o.k==='todo'&&!o.done)tasks.push({...o,x,n,when:dueDate(o.v,x.day)})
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
if(typeof module!=='undefined')module.exports={validIdentityLog,identityUpdate,identityHistory,resolvePerson,createIndex,extract,graph,dueDate,revise}
