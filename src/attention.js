// Compute a read-only projection from this project's replayed work, never from the wiki.
function analyzeAttention(p,today,extract,ref){
 if(!p.name||!p.tasks.length)return
 const normalize=s=>s.normalize('NFKC').trim().toLowerCase()
 const scoped=(x,s)=>Number(!!x.demo)+'|'+normalize(s)
 const {taskTopic:topic,calendarDay:valid}=typeof module!=='undefined'?require('./ontology'):{taskTopic,calendarDay}
 const graph=new Map(), open=new Map(), closed=new Set(), moves=new Map(), progress=new Map()
 const sourceLines=new Map()
 function original({x,v}){
  // Index the source opened by trace() once, even for a long list of edges.
  // Only a unique whole line can rule out a clipped qualifier or date.
  if(!sourceLines.has(x)){
   const text=x.organised?.raw??x.sourceRaw??(x.title+'\n'+x.body)
   const lines=new Map()
   let longest=0
   if(typeof text==='string')for(const match of text.matchAll(/[^\n]+/g)){
    const line=match[0].trim()
    // trace() uses indexOf. Only a longer preceding line could contain an
    // earlier partial match. Equal whole lines are ambiguous in either case.
    if(line)lines.set(line,!lines.has(line)&&(line.length>=longest||
      text.indexOf(line)===match.index+match[0].indexOf(line)))
    longest=Math.max(longest,line.length)
   }
   sourceLines.set(x,lines)
  }
  return sourceLines.get(x).get(v.trim())===true
 }
 for(const x of p.notes){
  for(const o of extract(x).items)if(o.k==='todo'&&o.done)closed.add(scoped(x,topic(o,x.day)))
  for(const line of (x.title+'\n'+x.body).split(/\r?\n/)){
   const m=line.trim().match(/^(关系|關係|relation|依赖|依賴|depends on)\s*[:：](.+)$/i)
   if(!m)continue
   const parts=m[2].split('|').map(s=>s.trim())
   const name=parts.shift()
   if(/^(关系|關係|relation)$/i.test(m[1])&&!/^(依赖|依賴|depends ?on)$/i.test(parts.shift()))continue
   const [base,from,end]=parts, start=from||x.day
   if(!name||!base||name.length>160||base.length>160||parts.length>3||
      !valid(start)||start>today||(end&&(!valid(end)||end<=today))||!original({x,v:line}))continue
   const key=scoped(x,base), next=scoped(x,name)
   if(!graph.has(key))graph.set(key,new Map())
   if(!graph.get(key).has(next))graph.get(key).set(next,{name,source:ref(x,line.trim())})
  }
 }
 for(const task of p.tasks){
  const k=scoped(task.x,topic(task,task.x.day))
  open.set(k,open.has(k)?null:task)
 }
 for(const e of p.events){
  const demo=!!e.source.x.demo
  if((e.status==='manual'&&e.type==='checked')||
     (e.status==='applied'&&['started','resumed','completed','accepted','received','resolved'].includes(e.type))){
   if(!progress.has(demo))progress.set(demo,e)
  }
  if(e.status==='applied'&&e.type==='rescheduled'&&e.before&&e.when>e.before){
   if(!moves.has(e.workId))moves.set(e.workId,[])
   moves.get(e.workId).push(e)
  }
 }
 const oldest=new Map()
 for(const task of p.tasks){
  const demo=!!task.x.demo, prior=oldest.get(demo)
  if(!prior||task.x.day<prior.x.day||(task.x.day===prior.x.day&&task.workId<prior.workId))oldest.set(demo,task)
  const root=scoped(task.x,topic(task,task.x.day))
  const info=task.insight={paths:[],prerequisites:[],slips:task.when?(moves.get(task.workId)||[]):[]}
  if(open.get(root)!==task)continue
  // Follow reverse edges breadth first. Keep one shortest proof per downstream name.
  const queue=[{key:root,edges:[]}],seen=new Set([root])
  for(const {key,edges} of queue){
   for(const [next,edge] of graph.get(key)||[]){
    const downstream=open.get(next)
    if(seen.has(next)||downstream===null||(!downstream&&closed.has(next)))continue
    if(edges.length>=4||info.paths.length>=32){info.limited=true;break}
    seen.add(next)
    const path={key:next,name:edge.name,edges:[...edges,edge.source]}
    info.paths.push(path)
    queue.push(path)
    if(task.when&&downstream?.when&&downstream.when<task.when&&
       (!info.inversion||downstream.when<info.inversion.when)){
     const {x,v,n,when,update}=downstream
     info.inversion={...ref(x,v,n),when,update}
    }
   }
  }
 }
 // Only a direct edge between two unambiguous open tasks can explain an
 // existing reminder. Keep source spans, never pointers to other insights.
 function unique(key){
  const task=open.get(key)
  return task&&!closed.has(key)&&!(task.start>today)&&original(task)?task:null
 }
 for(const [key,edges] of graph){
  const prior=unique(key)
  if(!prior)continue
  for(const [next,{source}] of edges){
   const target=unique(next)
   if(!target||key===next)continue
   const info=target.insight
   if(info.prerequisites.length>=3)info.morePrerequisites=true
   else info.prerequisites.push({relation:source,task:{...ref(prior.x,prior.v,prior.n),origin:prior.origin}})
  }
 }
 for(const [demo,task] of oldest){
  const event=progress.get(demo), day=event?.day||event?.source.x.day
  const recent=day&&day>=task.x.day
  const since=recent?day:task.x.day
  const days=(Date.parse(today)-Date.parse(since))/86400000
  if(days>=14){
   const evidence=recent?event.source:ref(task.x,task.v,task.n)
   task.insight.idle={days,since,evidence}
   if(!demo||!p.idle)p.idle=task.insight.idle
  }
 }
}

function orderAttention(alerts){
 const urgency={today:30,conflict:30,review:30,overdue:27,chase:22,inspect:22,resume:22,
  tomorrow:18,expect:18,schedule:18,stalled:8}
 for(const a of alerts){
  const info=a.insight=a.source.insight
  const reasons=a.reasons=[a.type]
  let score=urgency[a.type]??[30,21,18,12,8][a.rank]
  if(info?.paths.length){score+=Math.min(25,10+5*(info.paths.length-1));reasons.push('impact')}
  if(a.source.flow?.actor){score+=15;reasons.push('delivery')}
  if(info?.inversion)reasons.push('inversion')
  if(info?.slips.length>=2)reasons.push('slips')
  if(info?.inversion||info?.slips.length>=2||a.type==='blocked'||a.type==='resume')score+=15
  if(info?.idle){score+=5;reasons.push('idle')}
  if(typeof a.useful==='boolean')reasons.push(a.useful?'helpful':'unhelpful')
  a.score=score+(a.useful===true?10:a.useful===false?0:5)
 }
 alerts.sort((a,b)=>b.score-a.score||a.when.localeCompare(b.when)||b.source.x.day.localeCompare(a.source.x.day)||a.id.localeCompare(b.id))
 const seen=new Set(),leading=[],rest=[]
 for(const a of alerts){
  const k=JSON.stringify([a.score,a.source.x.p])
  if(seen.has(k))rest.push(a)
  else leading.push(a)
  seen.add(k)
 }
 const sorted=leading.concat(rest).sort((a,b)=>b.score-a.score)
 // Protect today's deadline, a delivery needing action and a conflict in the four-card view.
 const chosen=new Set()
 for(const types of [['today'],['chase','inspect'],['conflict']]){
  const candidate=sorted.find(a=>types.includes(a.type))
  if(candidate)chosen.add(candidate)
 }
 for(const a of sorted)if(chosen.size<4)chosen.add(a)
 return sorted.filter(a=>chosen.has(a)).concat(sorted.filter(a=>!chosen.has(a)))
}
if(typeof module!=='undefined')module.exports={analyzeAttention,orderAttention}
