// Rebuild from live, scoped notes. No reminder or summary can overwrite a source.
function workMemory(rows, today, domain) {
 const {dueDate,relativeDay,status}=domain
 const view=domain.view||(typeof module!=='undefined'?require('./ontology').replayEvents:replayEvents)(rows,today)
 const {extract}=view
 const projects=new Map(), alerts=[], active=[], hidden=[]
 const notes=rows.filter(x=>!x.wiki&&x.day<=today).sort((a,b)=>(b.day+b.time).localeCompare(a.day+a.time))
 const version=x=>1+(x.versions?.length||0)
 const ref=(x,v,n=-1)=>({x,v,n,version:version(x)})
 // Do not duplicate the text of a different (possibly later deleted) note.
 const key=r=>[r.x.id,r.version,(r.x.title+'\n'+r.x.body).indexOf(r.v),r.v.length]
 function add(type,rank,source,related=null,when=''){
  const id=JSON.stringify([type,key(source),related&&key(related),when])
  const event=source.x.reminders?.find(v=>v.id===id)
  const until=event?.until||''
  const useful=source.x.ratings?.find(v=>v.id===id)?.useful
  const item={id,type,rank,source,related,when,until,useful}
  alerts.push(item)
 }
 for(const x of notes){
  if(!projects.has(x.p))projects.set(x.p,{name:x.p,notes:[],events:[],decisions:[],tasks:[],risks:[],changes:[],people:new Set(),organizations:new Set(),owners:[],priorities:[]})
  const p=projects.get(x.p), info=extract(x)
  p.notes.push(x)
  for(const person of info.people)p.people.add(person)
  for(const org of info.organizations)p.organizations.add(org)
  for(const text of (x.title+'\n'+x.body).split(/\r?\n/)){
   const match=text.trim().match(/^(?:负责人|負責人|owner)\s*[:：]\s*([^|]+?)(?:\s*\|\s*(\d{4}-\d\d-\d\d))?(?:\s*\|\s*(\d{4}-\d\d-\d\d))?\s*$/i)
   if(match&&match.slice(2).every(d=>!d||(!isNaN(Date.parse(d))&&relativeDay(d,0)===d))&&(!match[2]||match[2]<=today)&&(!match[3]||match[3]>today)&&match[1].trim()){
    p.owners.push({...ref(x,text.trim()),name:match[1].trim()})
   }
  }
  info.items.forEach((o,n)=>{
   const source={...ref(x,o.v,n),origin:o.origin},state=status(x,o.v)
   if(o.k==='decision'){
    const decision={...source,state}
    if(state==='withdrawn'||state==='stale'){
     p.changes.push(decision)
     if(state==='stale')add('stale',1,source)
     return
    }
    p.decisions.push(decision)
    const focus=o.v.match(/(?:优先推进|优先处理|优先做|prioriti[sz](?:e|ed|ing)\s+)([^，,。.!？?]{1,80})/i)
    if(focus&&focus[1].trim())p.priorities.push({...decision,name:focus[1].trim().toLowerCase()})
   }
   if(o.k==='todo'&&!o.done){
    const when=o.when??dueDate(o.v,x.day)
    const nextWeek=o.when===undefined&&!when&&/下周|下週|\bnext week\b/i.test(o.v)
    const start=nextWeek?relativeDay(x.day,7-(new Date(x.day+'T12:00:00Z').getUTCDay()+6)%7):''
    p.tasks.push({...source,when,start,update:o.update})
   }
   if(o.k==='risk'&&!o.done&&state!=='withdrawn')p.risks.push(source)
  })
 }
 for(const event of view.events)projects.get(event.source.x.p).events.push(event)
 for(const p of projects.values()){
  p.events.reverse()
  const latest=p.notes[0]
  const excerpt=x=>[x.title,x.body].filter(Boolean).join('\n').slice(0,240)
  p.latest=ref(latest,excerpt(latest))
  const first=p.notes.at(-1)
  p.first=ref(first,excerpt(first))
  if(p.name){
   for(const [list,type] of [[p.owners,'owner'],[p.priorities,'priority']]){
    const split=list.findIndex(r=>r.name!==list[0].name)
    if(split<1)continue
    // Repeating the same priority should not reopen a dismissed comparison.
    if(type==='priority'&&list.slice(0,split).some(r=>r.state==='confirmed'))continue
    add(type,1,list[type==='priority'?split-1:0],list[split])
   }
  }
  const old=new Map(p.changes.filter(r=>r.state==='withdrawn').map(r=>[r.x.id,r]))
  for(const task of p.tasks){
   const prior=old.get(task.x.parent)
   if(prior){add('review',0,task,prior);continue}
   if(task.when&&task.when<=today)add(task.when===today?'today':'overdue',task.when===today?2:0,task,task.update,task.when)
   else if(task.start&&today>=task.start)add('week',3,task,null,task.start)
   else if(p.name&&!task.when&&!task.start&&latest.day<=relativeDay(today,-7))add('quiet',4,task,null,latest.day)
  }
  for(const risk of p.risks)if(risk.x.day>=relativeDay(today,-6))add('risk',3,risk)
 }
 alerts.sort((a,b)=>a.rank-b.rank||a.when.localeCompare(b.when)||b.source.x.day.localeCompare(a.source.x.day)||a.id.localeCompare(b.id))
 for(const a of alerts)(a.until==='dismissed'||a.until>today?hidden:active).push(a)
 // Reserve a slot for each project before repeating a project at the same urgency.
 const seen=new Set(), primary=[], rest=[]
 for(const a of active){
  const k=JSON.stringify([a.rank,a.source.x.p])
  ;(seen.has(k)?rest:primary).push(a)
  seen.add(k)
 }
 const ordered=primary.concat(rest).sort((a,b)=>a.rank-b.rank)
 return {projects,active:ordered,hidden,top:ordered.slice(0,4)}
}
if(typeof module!=='undefined')module.exports={workMemory}
