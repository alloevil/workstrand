// Local replay. Print counts only, even when a private input fails validation.
import {readFileSync} from 'node:fs'
import {extract, replayEvents, matchProject, relativeDay, dueDate} from '../src/ontology.js'
import {workMemory} from '../src/memory.js'
const kinds=['decision','todo','risk']
function evaluate({known,entries}){
 if(!Array.isArray(known)||!known.every(p=>typeof p==='string')||!Array.isArray(entries)||!entries.length)throw Error()
 const rows=[], counts={}, days=new Set()
 let sources=0, exact=0, assigned=0
 function score(kind, actual, wanted){
  const m=counts[kind]??={tp:0,fp:0,fn:0}
  for(const q of actual)wanted.includes(q)?m.tp++:m.fp++
  for(const q of wanted)if(!actual.includes(q))m.fn++
 }
 for(const [i,e] of entries.entries()){
  const {day,text,project,changeFrom}=e
  if(typeof project!=='string'||!text.trim()||relativeDay(day,0)!==day||
     (i&&day<rows.at(-1).day)||(changeFrom&&!days.has(changeFrom)))throw Error()
  days.add(day)
  const p=matchProject(text,known)
  if(p===project)assigned++
  if(p&&!known.includes(p))known.push(p)
  const [title,...body]=text.split('\n')
  const x={id:String(i),p,day,title,body:body.join('\n'),time:e.time||'12:00'}
  const {items}=extract(x)
  for(const k of kinds){
   const gold=e[k]??[]
   if(!Array.isArray(gold)||new Set(gold).size!==gold.length||!gold.every(q=>typeof q==='string'&&q&&text.includes(q)))throw Error()
   score(k,items.filter(o=>o.k===k).map(o=>o.v),gold)
  }
  rows.push(x)
  const memory=workMemory(rows,day,{extract,relativeDay,dueDate,status:()=> 'pending'})
  const changes=memory.active.filter(a=>a.type==='priority'&&a.source.x===x)
  score('change',changes.map(a=>a.related.x.day),changeFrom?[changeFrom]:[])
  for(const {v} of items){sources++;if(text.includes(v))exact++}
 }
 const ratio=(a,b)=>b?+(a/b).toFixed(4):null
 for(const m of Object.values(counts)){
  const {tp,fp,fn}=m
  Object.assign(m,{precision:ratio(tp,tp+fp),recall:ratio(tp,tp+fn),f1:ratio(2*tp,2*tp+fp+fn)})
 }
 return {entries:rows.length,days:days.size,project:{assigned,accuracy:ratio(assigned,rows.length)},sources:{exact,total:sources},...counts}
}
// Backups contain today's state, so do not infer past decisions or views from them.
function snapshot(rows,end){
 if(!Array.isArray(rows)||relativeDay(end,0)!==end)throw Error()
 const start=relativeDay(end,-29)
 const eligible=rows.filter(x=>!x.demo&&!x.wiki&&x.day<=end)
 const recent=eligible.filter(x=>x.day>=start)
 const votes=eligible.flatMap(x=>x.ratings||[]).filter(v=>v.day>=start&&v.day<=end&&typeof v.useful==='boolean')
 const helpful=votes.filter(v=>v.useful).length
 const view=replayEvents(eligible,end)
 const facts=recent.flatMap(x=>view.extract(x).items)
 return {start,end,entries:recent.length,activeDays:new Set(recent.map(x=>x.day)).size,
  assigned:recent.filter(x=>x.p).length,corrections:recent.reduce((n,x)=>n+(x.corrections||[]).length,0),
  decisions:facts.filter(v=>v.k==='decision').length,openTasks:facts.filter(v=>v.k==='todo'&&!v.done).length,
  votes:votes.length,helpful,usefulness:votes.length?+(helpful/votes.length).toFixed(4):null}
}
try{
 if(process.argv[2]==='--snapshot'){
  console.log(JSON.stringify(snapshot(JSON.parse(readFileSync(process.argv[3],'utf8')),process.argv[4]),null,2))
 }else{
 const report=evaluate(JSON.parse(readFileSync(process.argv[2]||new URL('../examples/work-month.json',import.meta.url),'utf8')))
 console.log(JSON.stringify(report,null,2))
 if(!process.argv[2]&&(report.days!==30||report.sources.exact!==report.sources.total||report.project.accuracy<.95||
    report.todo.f1<.90||report.decision.f1<.90||report.change.f1<.85))process.exitCode=1
 }
}catch{
 console.error('Cannot replay this file. Check dates, project names and verbatim labels.')
 process.exitCode=2
}
