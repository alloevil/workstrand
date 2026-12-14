// Rebuild from live, scoped notes. No reminder or summary can overwrite a source.
function workMemory(rows, today, domain) {
 const attention=typeof module!=='undefined'?require('./attention'):{analyzeAttention,orderAttention}
 const fingerprint=typeof module!=='undefined'?require('./events').workId:workId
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
  // A snooze must survive tomorrow → today → overdue for the same deadline.
  // Event review links retain their precise span. For task reminders a change
  // to another line of the evidence note must not reset snoozes or feedback.
  const saved=id=>source.x.reminders?.some(r=>r.id===id)||source.x.ratings?.some(r=>r.id===id)
  const identity=kind=>{
   const previous=JSON.stringify([kind,key(source),related&&key(related),when])
   if(!source.workId||saved(previous))return previous
   const make=proof=>JSON.stringify([kind,source.x.p,source.workId,proof,when])
   if(!related)return make(null)
   const stable=make([fingerprint(related.x,'evidence',related.v),related.x.day])
   if(saved(stable)||(!source.x.reminders?.length&&!source.x.ratings?.length))return stable
   // Older builds stored [note, version, offset, length]. Only reuse a
   // saved choice if the exact evidence is still present in that revision.
   const {x,v}=related
   for(let i=version(x);i>=1;i--){
    const entry=i===version(x)?x:x.versions[i-1]
    if(!entry||entry.p!==x.p||entry.day!==x.day)break
    const offset=(entry.title+'\n'+entry.body).indexOf(v)
    if(offset<0)break
    const legacy=make([x.id,i,offset,v.length])
    if(saved(legacy))return legacy
   }
   return stable
  }
  const advance=type==='schedule'||type==='stalled'
  const delivery=type==='expect'||(advance&&source.flow?.actor)
  const due=['today','tomorrow','overdue'].includes(type)||(advance&&when&&!delivery)
  const old=due&&['overdue','today'].map(identity).find(saved)
  const id=old||identity(due?'overdue':delivery?'chase':type)
  const event=source.x.reminders?.find(v=>v.id===id)
  const until=event?.until||''
  const useful=source.x.ratings?.find(v=>v.id===id&&(!v.day||v.day<=today))?.useful
  const item={id,type,rank,source,related,when,until,useful}
  const scheduledOnly=type==='conditional'||(type==='risk'&&source.x.day<relativeDay(today,-6))
  if(!scheduledOnly||until)alerts.push(item)
  return item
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
   const source={...ref(x,o.v,n),origin:o.origin,workId:o.workId},state=status(x,o.v)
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
    p.tasks.push({...source,when,start,update:o.update,phase:o.state,flow:o.flow,ready:o.ready,followed:o.followed})
   }
   if(o.k==='risk'&&!o.done&&state!=='withdrawn')p.risks.push(source)
  })
 }
 for(const event of view.events)projects.get(event.source.x.p).events.push(event)
 for(const p of projects.values()){
  p.events.reverse()
  for(const x of p.notes){
   const items=extract(x).items
   for(const c of x.checks||[]){
    const n=items.findIndex(o=>o.k==='todo'&&o.v===c.quote)
    if(n<0||c.day>today)continue
    p.events.push({source:ref(x,c.quote,n),type:c.done?'checked':'unchecked',status:'manual',workId:items[n].workId,day:c.day,at:c.at})
   }
  }
  p.events.sort((a,b)=>(b.day||b.source.x.day).localeCompare(a.day||a.source.x.day)||(b.at||'').localeCompare(a.at||''))
  p.review=[]
  p.reviewAlerts=new Map()
  for(const event of p.events){
   const {source,target,type,status}=event
   if(!['conflict','ambiguous','stale','invalid','waiting'].includes(status)&&!(event.status==='unmatched'&&event.type==='rescheduled'))continue
   p.review.push(event)
   // Conditions are opt-in. An unresolved condition is never an overdue task.
   const kind=status==='waiting'?type:status==='stale'?'staleLink':status
   const a=add(kind,status==='conflict'?0:status==='waiting'?3:1,source,target)
   a.event=event
   p.reviewAlerts.set(event,a)
  }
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
  attention.analyzeAttention(p,today,extract,ref)
  function checkSchedule(task){
   const info=task.insight
   if(info?.inversion||info?.slips.length>=2)add('schedule',2,task,task.update,task.when)
   else if(info?.idle)add('stalled',4,task,task.update,task.when)
  }
  const old=new Map(p.changes.filter(r=>r.state==='withdrawn').map(r=>[r.x.id,r]))
  for(const task of p.tasks){
   const prior=old.get(task.x.parent)
   if(prior){add('review',0,task,prior);continue}
   const touched=task.update?.x.day||task.x.day
   if(task.flow?.mode==='blocked'){
    add(task.ready?'resume':'blocked',task.ready?1:3,task,task.ready||task.update)
    continue
   }
   if(task.flow?.actor){
    if(task.phase==='received'){add('inspect',1,task,task.update);continue}
    if(task.phase==='rejected'){add('chase',1,task,task.update);continue}
    if(task.followed&&task.followed>relativeDay(today,-3))continue
    const late=task.when?task.when<=today:touched<=relativeDay(today,task.followed?-3:-7)
    if(late||task.when===relativeDay(today,1))add(late?'chase':'expect',late?1:3,task,task.update,task.when)
    else checkSchedule(task)
    continue
   }
   if(task.when&&task.when<=today)add(task.when===today?'today':'overdue',task.when===today?2:0,task,task.update,task.when)
   else if(task.when&&task.when===relativeDay(today,1))add('tomorrow',3,task,task.update,task.when)
   else if(task.start&&today>=task.start)add('week',3,task,null,task.start)
   else if(p.name&&!task.when&&!task.start&&touched<=relativeDay(today,-7))add('quiet',4,task,task.update,touched)
   else checkSchedule(task)
  }
  for(const risk of p.risks)add('risk',3,risk)
 }
 for(const a of alerts)(a.until==='dismissed'||a.until>today?hidden:active).push(a)
 const ordered=attention.orderAttention(active)
 for(const p of projects.values())p.attention=[]
 for(const a of ordered)projects.get(a.source.x.p).attention.push(a)
 const brief={inspection:0,waiting:0,blocked:0,ready:0,changes:[]}
 const yesterday=relativeDay(today,-1)
 for(const p of projects.values()){
  for(const task of p.tasks){
   if(task.phase==='received')brief.inspection++
   else if(task.flow?.actor)brief.waiting++
   if(task.flow?.dependency)brief[task.ready?'ready':'blocked']++
  }
  for(const event of p.events){
   if(!['manual','applied','activated'].includes(event.status))continue
   const day=event.day||(event.status==='activated'?event.target:event.source).x.day
   if(day>=yesterday)brief.changes.push({day,event})
  }
 }
 brief.changes.sort((a,b)=>b.day.localeCompare(a.day))
 return {projects,active:ordered,hidden,top:ordered.slice(0,4),brief}
}

// The operator supplies a definite action and deadline. Never promote the
// original conditional sentence or reuse its relative date automatically.
function conditionTask(event,text,when,today,label,extract){
 if(event.type!=='conditional'||event.status!=='waiting')return
 const {x,version,offset,length}=event.source
 const action=text.trim()
 if(/\d{4}[-/年]\d|明天|今天|后天|周[一二三四五六日天]|\b(?:today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b|下周|明早|今晚|\bnext week\b/i.test(action))return
 if(!x.p||!action||action.length>180||/[\r\n]/.test(action)||x.day>today)return
 if(!/^\d{4}-\d\d-\d\d$/.test(when)||when<today||isNaN(Date.parse(when))||
    new Date(when+'T12:00:00Z').toISOString().slice(0,10)!==when)return
 const title=label+when+' '+action
 const task={title,body:'',p:x.p,day:today,parent:x.id,wiki:false,demo:!!x.demo,activation:{version,offset,length}}
 const {items,updates}=extract(task)
 if(updates.length||items.length!==1||items[0].v!==title||items[0].k!=='todo')return
 return task
}

// Only answer predefined questions from the selected project's live projection.
// Keywords narrow quotes. They never widen the scope to a different project.
function projectAnswer(project,today,kind,filter=''){
 if(!project)return []
 const needle=filter.trim().normalize('NFKC').toLowerCase()
 const matches=s=>s.v.normalize('NFKC').toLowerCase().includes(needle)
 const result=[]
 function add(source,state,when='',related=null,before='',changed=''){
  if(matches(source)||(related&&matches(related)))result.push({source,state,when,related,before,changed})
 }
 const day=n=>new Date(Date.parse(today)+n*86400000).toISOString().slice(0,10)
 if(kind==='attention'){
  for(const a of project.attention){
   const {source,related,when,insight:i}=a
   const refs=[source,related,i?.idle?.evidence,i?.inversion,i?.inversion?.update,
    ...(i?.paths.flatMap(path=>path.edges)||[]),...(i?.slips.map(e=>e.source)||[])]
   if(refs.some(r=>r&&matches(r)))result.push({source,related,when,state:a.type,alert:a})
  }
 }else if(kind==='tasks'||kind==='week'||kind==='overdue'){
  const end=day(6)
  for(const task of project.tasks){
   if(kind==='overdue'&&(!task.when||task.when>=today))continue
   if(kind==='week'&&(!task.when||task.when<today||task.when>end))continue
   const state=!task.when?'undated':task.when<today?'overdue':task.when===today?'today':'due'
   add(task,state,task.when,task.update)
  }
  result.sort((a,b)=>(a.when||'9999').localeCompare(b.when||'9999'))
 }else if(kind==='changes'||kind==='progress'){
  const start=day(-6)
  for(const e of project.events){
   if(e.status==='manual'){
    if(kind!=='progress'||e.day>=start)add(e.source,e.type,'',null,'',e.day)
    continue
   }
   if(e.status!=='applied'&&e.status!=='activated')continue
   const activated=e.status==='activated'
   const source=activated?e.target:e.source
   if(kind==='progress'&&source.x.day<start)continue
   add(source,activated?'activated':e.type,e.when,activated?e.source:e.target,e.before)
  }
  result.sort((a,b)=>(b.changed||b.source.x.day).localeCompare(a.changed||a.source.x.day))
 }else if(kind==='waiting'||kind==='blocked'){
  for(const task of project.tasks){
   if(kind==='waiting'&&task.flow?.actor)add(task,task.phase==='received'?'inspect':task.flow.mode,task.when,task.update)
   if(kind==='blocked'&&task.flow?.dependency)add(task,task.ready?'resume':'blocked','',task.ready)
  }
 }else if(kind==='decisions'){
  for(const d of project.decisions)if(d.state==='confirmed')add(d,'confirmed')
 }else if(kind==='risks'){
  for(const r of project.risks)add(r,'risk')
 }else if(kind==='owners'){
  for(const r of project.owners)add(r,'owner')
 }else if(kind==='review'){
  for(const e of project.review)add(e.source,e.status==='waiting'?e.type:e.status,'',e.target)
 }
 return result
}
if(typeof module!=='undefined')module.exports={workMemory,projectAnswer,conditionTask}
