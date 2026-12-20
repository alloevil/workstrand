import {Impact} from './Impact'
import {CoreFacts} from './CoreFacts'
import {Owl,Deep} from './Advanced'
import {ClaimStatus} from './Dialogs'
export {dialog} from './Dialogs'
import {Shell,Home,History,Report} from './Journal'
import {flushSync} from 'react-dom'
export {editor,notify} from './Journal'
import {ProjectBook} from './ProjectBook'
import {plan} from './curation'
export {validSection,block} from './curation'
import {clips,linkPairs,type LinkReview} from './links'
import {ProjectLinks} from './ProjectLinks'
import {discover,events} from './signals'
import {Progress} from './ProgressView'
import {infer,changes,createTemporalIndex,type Edge} from './temporal'
import React,{useEffect,useState,useRef} from 'react'
import {createRoot} from 'react-dom/client'
type Review={version:number,state:string,quote:string,at:string,reason:string,options?:string,owner?:string,replacedBy?:string}
type Note={id:string,day:string,time:string,title:string,p:string,body:string,wiki?:boolean,decisions?:Review[],replaces?:{id:string,quote:string},parent?:string,versions?:Note[]}
type Fact={k:string,v:string,done?:boolean}
type Claim={conflict?:number,variants?:Claim[],text:string,refs:{id:string,quote:string}[]}
type Candidate=Pick<Note,"id"|"p"|"day"|"title"|"body">&{sourceVersion:number,candidateSelection?:string,issues?:string[]}
type Result={delivery?:string,candidates?:Candidate[],revision:number,missing?:string[],coverage?:string,historical?:boolean,snapshotText?:Record<string,Pick<Note,"title"|"body">>,sagText?:string,sagCleanupUnconfirmed?:boolean,q:string,role:string,items:Claim[],steps:{tool:string,count:number}[],records:Note[],fallback?:boolean,runtime:string,omitted?:number,scope:string}
type Person={name:string,key:string,label:string,person:string,stale:boolean}
type Host={rows:Note[],word:(zh:string,en:string)=>string,extract:(x:Note)=>{originals:string[],identities:Person[],items:Fact[],people:string[],organizations:string[]},decisionStatus:(x:Note,q:string)=>string,decisionLabel:(v:string)=>string,thread:Result[],[key:string]:any}
const dateOf=(d:Date)=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')
const stamp=(s:string)=>new Date(s).toLocaleString()
const temporal=createTemporalIndex()
let previousScope=''
function workspace(w:Host){
 const scope=String(w.practice)+'/'+String(w.here)
 if(previousScope!==scope){temporal.clear();previousScope=scope}
 const t=w.word, rows=w.rows.slice().sort((a,b)=>(b.day+b.time).localeCompare(a.day+a.time)),logs=rows.filter(x=>!x.wiki)
 const sections=new Map<string,Note[]>()
 for(const x of rows){
  if(!sections.has(x.p))sections.set(x.p,[])
  sections.get(x.p)!.push(x)
 }
 const sectionNames=[...new Set([...logs,...rows].map(x=>x.p))]
 const summary=(p:string)=>plan((sections.get(p)||[]).filter(x=>x.wiki||x.day<=w.today),p,t('zh','en') as 'zh'|'en',w.extract,w.decisionStatus)
 const projects=[...new Set(logs.map(x=>x.p))],byId=new Map(rows.map(x=>[x.id,x]))
 const name=(p:string)=>p||t('未分类','Unassigned')
 const pick=(p:string)=>logs.filter(x=>p==='*'||x.p===p)
 const asFacts=(a:Note[])=>a.flatMap(x=>w.extract(x).items.map((o,n)=>({x,o,n,state:w.decisionStatus(x,o.v)})))
 function Project({p,set,options=projects}:{p:string,set:(x:string)=>void,options?:string[]}){
  return <select aria-label={t('项目范围','Scope')} value={p} onChange={e=>set(e.target.value)}><option value="*">{t('全部项目','All projects')}</option>{p!=='*'&&!options.includes(p)&&<option value={p} disabled>{t('此范围无该项目','Project outside scope')}</option>}{options.map(x=><option key={x} value={x}>{name(x)}</option>)}</select>
 }
 function Blank(){
  return <div className="starter"><h3>{t('从第一条记录开始','Start your journal')}</h3><p>{t('写下项目进展，或先用示例了解决策与来源。','Log progress or explore the demo workspace.')}</p><button className="primary" onClick={w.quickNote}>{t('写记录','New entry')}</button> <button onClick={w.switchWorkspace}>{t('体验示例','Try demo')}</button></div>
 }
 function Evidence({items,sources,historical,snapshot}:{snapshot?:boolean,items:Claim[],historical?:boolean,sources?:Record<string,{day:string,title:string,version:number}>}){
  return <>{items.map((a,i)=><div key={i} className="audit proof"><ClaimStatus claim={a} t={t} historical={historical}/><strong>{a.conflict&&<span className="receiptLabel pending">{t('疑似冲突','Possible conflict')} #{a.conflict}</span>} {a.text}</strong>
   {a.variants&&<details><summary>{t('同义候选 · 查看原结论','Possible equivalents · review claims')} ({a.variants.length})</summary>{a.variants.map((v,n)=><p key={n}>{v.text} · {v.refs.map(r=>'#'+r.id).join(' ')}</p>)}</details>}{a.refs.map((r,j)=><button className="cite" disabled={snapshot||!byId.has(r.id)} key={j} onClick={()=>w.source(r.id)}><small>{snapshot?'#'+r.id:sources?.[r.id]?sources[r.id].day+' · '+sources[r.id].title+' · v'+sources[r.id].version+' · #'+r.id:byId.get(r.id)?.day||'#'+r.id} {!snapshot&&byId.has(r.id)?'↗':''}</small>“{r.quote}”</button>)}</div>)}</>
 }
 function Header({title,hint,children}:{title:string,hint:string,children?:React.ReactNode}){
  return <div className="deskHead"><div className="grow"><h1>{title}</h1><div className="sub">{hint}</div></div>{children}</div>
 }
 function Topics(){
  const k=w.knowledge
  const [key,select]=useState(w.topicKey),[q,search]=useState(''),[type,filter]=useState('')
  const p=k.pages.find((v:any)=>v.key===key)||k.pages[0]
  const shown=k.pages.filter((v:any)=>(!type||type===v.type)&&w.topicName(v).toLowerCase().includes(q.toLowerCase().trim()))
  const choose=(v:any)=>{select(v.key);w.chooseTopic(v.key)}
  const title=t('知识专题','Living Wiki')
  if(!p)return <><Header title={title} hint={t('按项目、人物和机构整理记录。','Organize by project, person and organization.')}/><Blank/></>
  const latest=p.notes[0],metrics=k.changes.filter((c:any)=>c.project===p)
  const related=rows.filter(x=>x.wiki&&((p.type==='project'&&p.name&&x.p===p.name)||p.notes.some((a:any)=>a.link===x.id)))
  return <><Header title={title} hint={t('按来源自动归集，保留同一要点的多份引文。','Grouped by source, preserving repeated references.')}>
   {!w.practice&&<button className="primary" onClick={()=>w.modelDraft(true)}>{t('AI 梳理','AI synthesis')}</button>}
   <button className="line" onClick={w.snapshotTopic}>{t('回看','As of')}</button><button className="line" onClick={w.downloadTopic}>Markdown</button></Header>
   <div className="deskCols topicDesk"><div className="deskRail"><div className="card">
    <input type="search" aria-label={t('查找专题','Find a topic')} placeholder={t('查找专题','Find a topic')} value={q} onChange={e=>search(e.target.value)}/>
    <select aria-label={t('专题类型','Type')} value={type} onChange={e=>filter(e.target.value)}>{['','project','person','org'].map(v=><option key={v} value={v}>{v?w.category(v):t('全部专题','All topics')}</option>)}</select>
    <div className="topicChoices">{shown.map((v:any)=><button key={v.key} className={v===p?'full active':'full'} onClick={()=>choose(v)}><span className="grow">{w.topicName(v)}</span><small>{w.category(v.type)} · {v.notes.length}</small></button>)}{!shown.length&&<p>{t('无匹配专题','No matching topic')}</p>}</div>
   </div></div>
   <div><div className="card mutedPaper"><small>{w.category(p.type)} · {p.notes.length} {t('条来源','sources')}</small><h2>{w.topicName(p)}</h2>
    <button className="cite" onClick={()=>w.trace(latest.id)}><small>{latest.day} · {latest.knowledge?t('模型摘要','Model summary'):t('最新原文','Latest source')}</small>{latest.knowledge?.summary||latest.title}</button>
    {p.type==='project'&&<div className="bar"><button className="line" onClick={()=>w.prepare(latest.id)}>{t('准备会议','Prepare meeting')}</button>
    <button className="line" onClick={()=>w.goDesk(8,{project:p.name})}>{t('项目总览 · AI 版本','Overview · AI editions')}</button>
    <button className="line" onClick={()=>w.goDesk(6,{project:p.name,signals:true})}>{t('跨项目线索','Project signals')}</button></div>}</div>
    {metrics.map((c:any,j:number)=><div className="card" key={j}><b>{c.current.name} · {c.prev.value} → {c.current.value}</b>
    <div className="bar">{[c.prev,c.current].map((v,i)=><button className="link" key={i} onClick={()=>w.trace(v.x.id)}>{v.x.day}</button>)}<button className="line" onClick={()=>w.reviewChange(k.changes.indexOf(c))}>{w.checked(c)?t('已核对 · 撤销','Reviewed · Undo'):t('标为已核对','Mark reviewed')}</button></div></div>)}
    <div className="card"><h2>{t('知识要点','Highlights')} · {p.facts.length}</h2>
    {!p.facts.length&&<p>{t('暂无分类要点。可以从来源中校正分类。','No highlights yet. Check labels at the source.')}</p>}
    {p.facts.map((o:any,j:number)=><div className="audit" key={j}><small>{w.allKinds[o.k]} · {o.origin==='user'?t('人工校正','Reviewed'):o.origin==='model'?t('模型摘录','Model'):t('规则提取','Rule')}</small>
    {o.k==='todo'?<label className={'wikiCheck '+(o.done?'done':'')}><input type="checkbox" checked={o.done} onChange={()=>w.taskFlip(o.refs[0].x.id,o.refs[0].n)}/>{o.v}</label>:<p>{o.v}</p>}
    {o.refs.map(({x,n}:any)=><div key={x.id} className="bar"><button className="link" onClick={()=>w.trace(x.id,n)}>{x.day} · {name(x.p)}</button>{o.k==='decision'&&<button className="line" onClick={()=>w.decisionForm(x.id,n)}>{w.decisionLabel(w.decisionStatus(x,o.v))}</button>}</div>)}</div>)}</div>
    {related.length>0&&<div className="card"><h2>{t('关联文档','Related documents')}</h2>{related.map(x=><button className="cite" key={x.id} onClick={()=>w.source(x.id)}>{x.title}</button>)}</div>}
    <div className="card"><h2>{t('来源与时间线','Sources and timeline')}</h2>{p.notes.map((x:Note)=><div key={x.id} className="audit"><button className="cite" onClick={()=>w.trace(x.id)}><small>{x.day} · {name(x.p)}</small>{x.title}</button>{p.type==='person'&&<button className="line" onClick={()=>w.resolveName(x.id)}>{t('区分同名 / 合并别名','Resolve identity')}</button>}</div>)}</div>
   </div></div></>
 }

 function Signals({p,clues}:{p:string,clues:ReturnType<typeof discover>}){
  const [filter,set]=useState('')
  const all=clues.filter(g=>p==='*'||g.projects.has(p))
  const visible=all.filter(g=>!filter||filter===g.kind)
  const names:Record<string,string>={org:t('共同机构','Shared organization'),risk:t('重复风险','Repeated risk'),insight:t('相同经验','Repeated lesson')}
  return <div className="deskCols"><div><div className="bar signalFilters">{['','org','risk','insight'].map(v=><button key={v} className={filter===v?'active':''} onClick={()=>set(v)}>{names[v]||t('全部','All')} · {all.filter(a=>!v||a.kind===v).length}</button>)}</div>
   {!visible.length&&<div className="starter"><h3>{t('还没有匹配的线索','No matching signals')}</h3><p>{t('在不同项目写下相同的「厂商：示例供应商」或相同风险，保存后这里会显示两边的原文。','The same vendor tag or risk in different projects will connect both sources here.')}</p>{!w.practice&&<button className="line" onClick={w.switchWorkspace}>{t('体验示例','Try demo')}</button>}</div>}
   {visible.map(g=><article className="card" key={g.kind+g.name}>
    <small>{names[g.kind]} · {g.projects.size} {t('个项目','projects')} · {g.mentions.length} {t('条来源','sources')}</small><h2>{g.name}</h2>
    {g.mentions.map(({x,quote})=><button className="cite" key={x.id} onClick={()=>w.trace(x.id)}><small>{x.day} · {x.p} · {x.title}</small>{quote}</button>)}
    <button className="line" onClick={()=>w.draft(names[g.kind]+' · '+g.name,t('待核对的跨项目线索','Cross-project signal for review')+'\n\n'+g.mentions.map(({x,quote})=>x.day+' · '+x.p+' · #'+x.id+'\n'+quote).join('\n\n'),'')}>{t('整理成 Wiki 草稿','Draft a Wiki note')}</button>
   </article>)}</div>
   <div className="deskRail"><div className="card mutedPaper"><h2>{t('线索从哪里来','How matches work')}</h2><p>{t('本机对照不同项目中明确标注的机构、相同风险和经验。相同名称可能指不同机构，请先看原文。','Local matching compares explicit organization names, risks and lessons across projects. Verify similar names in the source.')}</p><p>{t('筛选项目后，仍会展示与它匹配的其他项目。只有你保存草稿后才会写入 Wiki。','A project filter keeps its matches in other projects visible. Only saved drafts change your Wiki.')}</p></div></div>
  </div>
 }
 function Evolution({p,setP}:{p:string,setP:(p:string)=>void}){
  const [q,search]=useState(''),[focus,choose]=useState(w.practice&&w.args.firstDecision&&w.get('trial-a')?'trial-a':''),[since,start]=useState(''),[until,end]=useState('')
  const all=events(pick(p),w.extract,w.decisionStatus)
  const chain=new Set<string>()
  if(focus){
   chain.add(focus)
   const adjacent=new Map<string,Set<string>>()
   for(const e of all)if(!e.missing&&e.kind==='supersede'&&e.review?.replacedBy){
    const left=e.x.id,right=e.review.replacedBy
    for(const [a,b] of [[left,right],[right,left]]){
     if(!adjacent.has(a))adjacent.set(a,new Set())
     adjacent.get(a)!.add(b)
    }
   }
   for(const id of chain)for(const key of adjacent.get(id)||[])chain.add(key)
  }
  const list=all.filter(e=>(!focus||chain.has(e.x.id))&&(!since||e.day>=since)&&(!until||e.day<=until)&&[e.x.title,e.x.p,e.quote,e.review?.reason,e.review?.owner,e.review?.reviewer].join(' ').toLowerCase().includes(q.trim().toLowerCase()))
  const names:Record<string,string>={note:t('原文记录','Source'),replace:t('替代决定','Replacement'),supersede:t('撤回并替代','Superseded'),confirmed:t('核对通过','Confirmed'),pending:t('转为待核对','Review requested'),withdrawn:t('已撤回','Withdrawn')}
  return <><div className="bar signalFilters"><Project p={p} set={v=>{setP(v);choose('')}}/><input type="search" value={q} placeholder={t('查决定、依据或核对人','Find decisions, reasons or reviewers')} onChange={e=>search(e.target.value)}/>
   <input aria-label={t('起始日','Start date')} type="date" value={since} onChange={e=>start(e.target.value)}/>–<input aria-label={t('结束日','End date')} type="date" value={until} onChange={e=>end(e.target.value)}/>
   <button className="line" onClick={()=>{start('');end('');search('');choose('');setP('*')}}>{t('重置','Reset')}</button></div>
   <div className="deskCols"><div>
   {focus&&<button className="active" onClick={()=>choose('')}>{t('仅看关联记录 · 取消','Related records only · Clear')}</button>}
   {!list.length&&<div className="starter">{since&&until&&since>until?t('起始日应早于或等于结束日。','Check date order.'):t('还没有符合条件的决定或核对事件。','No decision or review matches.')}</div>}
   <div className="evoList">{list.map(({x,quote,review:r,current,day,kind,missing},i)=><article className="card" key={i}>
    <div className="row wrap"><b>{day}</b><small className="grow">{name(x.p)} · v{r?.version||1+(x.versions?.length||0)}</small><span className={'receiptLabel '+(r?.state||'')}>{names[kind]}</span></div>
    <h3>{quote}</h3>
    {r&&<div className="reason">{r.reason}<small>{[stamp(r.at),r.owner,r.reviewer].filter(Boolean).join(' · ')}</small>{r.options&&<p>{t('备选','Alternatives')} · {r.options}</p>}</div>}
    {kind==='replace'&&x.replaces&&<p>{t('前序决定','Previous decision')} · {x.replaces.quote}</p>}
    {missing&&<p role="alert">{t('关联来源缺失或链接不一致。','Missing or inconsistent link.')}</p>}
    <div className="bar"><small className="grow">{t('当前','Now')} · {w.decisionLabel(current)}</small>
    {!missing&&(kind==='replace'||r?.replacedBy)&&!focus&&<button className="line" onClick={()=>{choose(x.id);start('');end('');search('')}}>{t('查看替代链','Related decisions')}</button>}
    <button className="link" onClick={()=>w.trace(x.id)}>{t('查看原文','Open source')}</button></div></article>)}</div></div>
    <div className="deskRail"><div className="card mutedPaper"><h2>{list.length} {t('条时间线事件','events')}</h2><p>{t('原文按日志日期排列，复核与撤回按操作日期排列。右上角标明事件类型，底部显示当前判断。','Notes use log dates. Reviews use action dates. Each event shows its type and the current decision status.')}</p>
    <p>{t('替代链仅沿明确关联的记录展开。要还原修改前的原文，请用「回放与恢复」。','Chains follow explicit links. Use Replay to read earlier versions.')}</p>
    <button className="line" onClick={()=>w.goDesk(7,{journal:true})}>{t('回放与恢复','Replay & restore')}</button></div></div></div></>
 }

 function Briefing(){
  const [signals,toggle]=useState(w.args.links?'links':w.args.signals?'exact':'agenda')
  const excerpts=React.useMemo(()=>clips(logs,w.extract,w.decisionStatus),[])
  const [extra,update]=useState<LinkReview['refs'][]>(w.args.extra||[])
  const pending=React.useMemo(()=>linkPairs(logs,excerpts,extra),[extra])
  const clues=React.useMemo(()=>discover(logs,w.extract,w.decisionStatus),[])
  const k=w.knowledge
  const [p,choose]=useState(w.args.project??'*')
  const ok=(x:Note)=>p==='*'||x.p===p
  const updates=React.useMemo(()=>sectionNames.map(summary).filter(a=>a.changed).sort((a,b)=>Number(!!b.doc)-Number(!!a.doc)),[])
  const tasks=k.tasks.filter((v:any)=>ok(v.x))
  const due=tasks.filter((o:any)=>o.when&&o.when<=w.today)
  const other=tasks.filter((o:any)=>!o.when||o.when>w.today)
  const meetings=k.meetings.filter((o:any)=>ok(o.x))
  const metrics=k.changes.filter((c:any)=>!w.checked(c)&&ok(c.current.x))
  const stale=k.stale.filter((g:any)=>p==='*'||g.name===p)
  const empty=<p className="sub">{t('暂无事项','Nothing scheduled')}</p>
  const block=(title:string,els:React.ReactNode[])=> <section className="card briefBlock">
   <div className="row"><h2 className="grow">{title}</h2><span className="count">{els.length}</span></div>
   {els.length?els:empty}</section>
  const row=(o:any)=><div className="audit" key={o.x.id+'-'+o.n}><div className="row wrap"><small className="grow">{name(o.x.p)} · {o.when||t('未定日期','Unscheduled')}</small>
   {o.when&&o.when<w.today&&<span className="receiptLabel pending">{t('逾期','Overdue')}</span>}
   <button className="link" onClick={()=>w.trace(o.x.id,o.n)}>{t('原文','Source')} ↗</button></div>
   <label className="wikiCheck"><input type="checkbox" onChange={()=>w.briefAction(p,'task',o.x.id,o.n)}/>{o.v}</label></div>
  return <><Header title={t('每日简报','Briefing')} hint={w.today+' · '+t('到期事项、近期会议与需要核对的变化','Due dates, upcoming meetings and changes to review')}>
   <Project p={p} set={choose}/>{w.config.plus&&<button className="line" onClick={w.reportArchive}>{t('自动报告','Reports')}</button>}<button className="primary" onClick={w.quickNote}>{t('写记录','New note')}</button></Header>
   <div className="bar signalFilters"><button className={signals==='agenda'?'active':''} onClick={()=>toggle('agenda')}>{t('今日事项','Agenda')}</button><button className={signals==='exact'?'active':''} onClick={()=>toggle('exact')}>{t('跨项目线索','Project signals')} · {clues.filter(g=>p==='*'||g.projects.has(p)).length}</button>
   <button className={signals==='links'?'active':''} onClick={()=>toggle('links')}>{t('相似问题','Related issues')} · {pending.filter(a=>p==='*'||a.left.p===p||a.right.p===p).length}</button></div>
   {signals==='links'?<ProjectLinks key={p} w={w} logs={logs} p={p} all={excerpts} pairs={pending} extra={extra} update={update}/>:signals==='exact'?<Signals p={p} clues={clues}/>:!logs.length?<Blank/>:<div className="deskCols"><div>
   {block(t('今日到期与逾期','Due and overdue'),due.map(row))}
   {block(t('未来七天内的会议','Upcoming meetings'),meetings.map((o:any,j:number)=><div className="audit" key={j}>
    <small>{o.when} · {name(o.x.p)}</small><p>{o.v}</p><div className="bar"><button className="line" onClick={()=>w.prepare(o.x.id)}>{t('准备会议','Meeting brief')}</button>
    <button className="link" onClick={()=>w.trace(o.x.id)}>{t('原文','Source')} ↗</button></div></div>))}
   {block(t('其他承诺和待办','Other commitments'),other.map(row))}
   </div><div className="deskRail">
   {block(t('Wiki 维护建议','Wiki suggestions'),updates.filter(a=>p==='*'||p===a.next.project).map(a=><button className="cite" key={a.next.project} onClick={()=>w.book(a.next.project,'maintain')}><b>{name(a.next.project)}</b><small>{a.conflict?t('手写修改，需检查','Check manual edits'):(a.doc?t('更新要点','Update highlights'):t('新建要点','Create highlights'))+' · +'+a.added.length+' / −'+a.removed.length}</small></button>))}
   {block(t('指标变化 · 待核对','Metrics to review'),metrics.map((c:any,i:number)=><div className="audit" key={i}>
    <small>{name(c.project.name)} · {c.current.name}</small><h3>{c.prev.value} → {c.current.value}</h3>
    <div className="bar">{[c.prev,c.current].map((v,j)=><button className="link" key={j} onClick={()=>w.trace(v.x.id)}>{v.x.day} ↗</button>)}</div>
    <button className="line" onClick={()=>w.briefAction(p,'metric',k.changes.indexOf(c))}>{t('标为已核对','Mark reviewed')}</button></div>))}
   {block(t('七天未更新且有待办','Quiet for 7+ days with open tasks'),stale.map((g:any)=><button className="cite" key={g.key} onClick={()=>w.openTopic(k.pages.indexOf(g))}>{name(g.name)} ↗</button>))}
   {block(t('最近项目','Recent projects'),k.pages.filter((g:any)=>g.type==='project'&&(p==='*'||p===g.name)).map((g:any)=><button className="cite" key={g.key} onClick={()=>w.openTopic(k.pages.indexOf(g))}>{name(g.name)} ↗</button>))}
   </div></div>}</>
 }

 function Documents(){
  const [term,search]=useState(''),[p,select]=useState('*')
  const docs=rows.filter(x=>x.wiki)
  const visible=docs.filter(x=>(p==='*'||p===x.p)&&(x.title+'\n'+x.body+'\n'+x.p).toLowerCase().includes(term.trim().toLowerCase()))
  const file=useRef<HTMLInputElement>(null),office=useRef<HTMLInputElement>(null)
  return <><Header title={t('Wiki 文档','Wiki documents')} hint={t('手写、导入与从 AI 草稿保存的文档。','Notes, imports and saved AI drafts.')}>
   <button className="primary" onClick={()=>w.newDocument(p)}>{t('＋ 新建文档','＋ New document')}</button></Header>
   <div className="deskCols"><div><div className="deskFilters">
   <input type="search" placeholder={t('查找标题、正文或项目','Find title, text or project')} value={term} onChange={e=>search(e.target.value)}/>
   <select aria-label={t('筛选项目','Filter by project')} value={p} onChange={e=>select(e.target.value)}><option value="*">{t('全部项目','All projects')}</option>{[...new Set(docs.map(x=>x.p))].map(x=><option key={x} value={x}>{name(x)}</option>)}</select></div>
   {visible.map(x=><article className="card" key={x.id}><div className="row wrap"><small className="grow">{name(x.p)} · {x.day}</small><button className="line" onClick={()=>w.source(x.id)}>{t('打开','Open')} ↗</button></div>
    <h2>{x.title}</h2><p className="docExcerpt">{x.body.slice(0,400)}{x.body.length>400?'…':''}</p></article>)}
   {!visible.length&&<div className="starter">{docs.length?t('没有符合条件的文档。','No matching documents.'):t('还没有文档。新建一篇，或从文件导入。','Start a document or import a file.')}</div>}</div>
   <div className="deskRail"><div className="card"><h2>{t('导入文档','Import documents')}</h2>
   <input hidden ref={file} type="file" multiple accept=".md,.txt" onChange={e=>w.importFiles(e.currentTarget)}/>
   <button className="line" onClick={()=>file.current?.click()}>Markdown / TXT</button>
   {w.config.plus&&<><input hidden ref={office} type="file" accept=".docx,.pdf,.xlsx" onChange={e=>w.importDocument(e.currentTarget)}/><button className="line" onClick={()=>office.current?.click()}>PDF / DOCX / XLSX</button></>}</div>
   <div className="card mutedPaper"><h2>{t('自动整理的项目知识','Project knowledge')}</h2><p className="sub">{t('随记录更新，查看决策、待办与经验。','Browse decisions, tasks and lessons.')}</p>
   {[...new Set(rows.map(x=>x.p))].map(x=><button className="cite" key={x} onClick={()=>w.book(x)}>{name(x)} ↗</button>)}
   <button className="line" onClick={()=>w.nav(3)}>{t('询问助手','Ask assistant')} →</button></div></div></div></>
 }
 function People({initial}:{initial:string}){
  const list=logs.flatMap(x=>w.extract(x).originals.map(raw=>({x,raw,key:JSON.stringify([x.id,raw]),r:w.resolvePerson(x,raw) as Person})))
  const names=[...new Set(list.map(a=>a.x.p))]
  const [p,setP]=useState(initial!=='*'?initial:names[0]??w.identityHistory(logs)[0]?.project??'')
  const [q,search]=useState(''),[label,rename]=useState(''),[person,target]=useState(''),[why,reason]=useState('')
  const [selected,pickRows]=useState<string[]>(()=>list.filter(a=>a.x.id===w.args.preselect&&a.r.key===w.args.personKey).map(a=>a.key))
  const [busy,wait]=useState(false),[error,fail]=useState(false),[undo,chooseUndo]=useState(''),[undoReason,explain]=useState('')
  const scope=list.filter(a=>a.x.p===p)
  const candidates=scope.filter(a=>[a.raw,a.r.label,a.x.title,a.x.body].some(v=>v.toLowerCase().includes(q.toLowerCase().trim())))
  const known=new Map(scope.filter(a=>a.r.person).map(a=>[a.r.person,a.r.label]))
  const chosen=scope.filter(a=>selected.includes(a.key))
  const result=known.get(person)||label.trim()
  const history=w.identityHistory(logs).filter((g:any)=>g.project===p)
  const draft={project:p,selection:chosen.map(a=>({id:a.x.id,name:a.raw})),label:result,person:person||'preview',reason:why.trim()||'preview'}
  const changes=chosen.length&&result?w.identityUpdate(logs,draft,'preview',new Date().toISOString()):null
  const summary=(source:Note[])=>{
   const facts=infer(source,w.today,p,w.resolvePerson)
   return [facts.active.filter(x=>x.conflict).length,facts.derived.filter(x=>x.kind==='department').map(x=>x.value).join(', ')||'—']
  }
  const before=summary(logs),after=changes&&summary(changes)
  const submit=async(revert=false)=>{
   wait(true);fail(false)
   try{
    const action=revert?{project:p,undo,reason:undoReason}:{...draft,person:person||w.uid()}
    if(!await w.savePeople(action))fail(true)
   }catch{fail(true)}finally{wait(false)}
  }
  const reset=()=>{pickRows([]);rename('');reason('');target('');chooseUndo('');explain('');fail(false)}
  if(!list.length&&!w.identityHistory(logs).length)return <div className="starter"><h2>{t('还没有人物记录','No people yet')}</h2><p>{t('在项目日志中输入 @姓名、负责人或归属，保存后在这里核对。','Add @mentions, Owner or Team lines to a project log.')}</p><button className="primary" onClick={w.newNote}>{t('写记录','New entry')}</button> {!w.practice&&<button onClick={w.switchWorkspace}>{t('体验示例','Try demo')}</button>}</div>
  return <><div className="deskFilters"><input type="search" value={q} onChange={e=>search(e.target.value)} placeholder={t('搜索姓名、别名或原文','Find name, alias or source')}/>
   <select aria-label={t('核对项目','Review project')} value={p} onChange={e=>{reset();search('');setP(e.target.value)}}>{[...new Set([p,...names,...projects])].map(v=><option key={v} value={v}>{name(v)}</option>)}</select></div>
   {w.args.notice&&w.args.project===p&&!chosen.length&&<div className="card mutedPaper" role="status">{w.args.notice==='saved'?t('已更新人物归属，原文未改动。','Identity saved. Source text unchanged.'):t('已撤销，恢复到之前的归属。','Previous assignments restored.')} <button onClick={()=>w.goDesk(7,{facts:true,project:p})}>{t('查看时态查询','View dated facts')} →</button></div>}
   {error&&<p role="alert">{t('归属未更新，请刷新后重试。','No changes saved. Refresh and try again.')}</p>}
   <div className="deskCols peopleDesk"><div>
   <div className="card"><div className="row wrap"><h2 className="grow">{t('选择同一个人的记录','Select mentions of one person')}</h2><small>{candidates.length} {t('处提及','mentions')}</small></div>
    <p className="sub">{t('只勾选有把握的来源。遇到同名人，单独勾选其中一人并新建身份。','Select only supported matches. For namesakes, choose one person’s records and create a separate identity.')}</p>
    {!candidates.length&&<p>{t('没有匹配的来源','No matching sources')}</p>}
    {candidates.map(({x,raw,key,r})=><div className={'personRow '+(selected.includes(key)?'picked':'')} key={key}>
     <label><input type="checkbox" checked={selected.includes(key)} onChange={e=>pickRows(e.target.checked?[...selected,key]:selected.filter(v=>v!==key))}/>
      <span><b>{raw}</b> {r.person&&<>→ {r.label} <small>#{r.person.slice(0,6)}</small></>}
       {r.stale&&<span className="receiptLabel pending">{t('原文已改 · 待核对','Source changed')}</span>}
       <small className="sourceLine">{x.day} · {x.title}</small>
       <span className="sourceLine">{(x.body.split('\n').find(v=>v.includes(raw))||x.title).slice(0,140)}</span></span></label>
     <button className="link" onClick={()=>w.source(x.id)}>{t('原文','Source')} ↗</button></div>)}
   </div></div>
   <div className="deskRail"><div className="card mutedPaper">
    <div className="row wrap"><h2 className="grow">{t('归属预览','Preview')} · {chosen.length}</h2>{!!chosen.length&&<button onClick={reset}>{t('清空','Clear')}</button>}</div>
    <p>{chosen.length?chosen.map(a=>a.raw).join(' / '):t('选择左侧来源后，在此确认归属。','Choose source mentions to preview.')}</p>
    <label>{t('归到哪个人','Assign to')}<select value={person} onChange={e=>target(e.target.value)}><option value="">{t('新建独立身份','New identity')}</option>{[...known].map(([k,v])=><option key={k} value={k}>{v} · {k.slice(0,6)}</option>)}</select></label>
    {!person&&<input aria-label={t('人物名称','Display name')} maxLength={80} placeholder={t('角色，如 编辑乙（内容组）','Name, e.g. EditorB (Content)')} value={label} onChange={e=>rename(e.target.value)}/>}
    {after&&<div className="audit"><b>→ {result}</b><div>{t('今日冲突陈述','Conflicting facts today')}　{before[0]} → {after[0]}</div><div>{t('负责人部门','Owner’s team')}　{before[1]} → {after[1]}</div></div>}
    <textarea rows={2} maxLength={400} value={why} onChange={e=>reason(e.target.value)} placeholder={t('核对依据，例如会议名单','Reason, e.g. meeting roster')}/>
    <button className="primary" disabled={busy||!chosen.length||!result||!why.trim()} onClick={()=>submit()}>{t('确认归属','Confirm assignment')}</button>
    <p className="sub">{t('仅应用到选中记录中的对应姓名，不自动处理新记录。','Applies to these names in selected records only. Future mentions stay separate.')}</p>
   </div><div className="card"><h2>{t('核对历史','Review history')}</h2>
    {!history.length&&<p className="sub">{t('操作记录和撤销入口会保留在这里。','Changes and undo actions appear here.')}</p>}
    {history.map((g:any)=><div key={g.batch} className="audit"><small>{stamp(g.at)}</small><p><b>{g.undo?t('撤销','Undone'):g.undone?t('已撤销','Reverted'):t('归属','Assigned')} · {g.label}</b><br/>{g.reason}</p>
     <details><summary>{t('来源','Sources')} · {g.entries.length}/{g.total}</summary>{g.entries.map((v:any,i:number)=><p key={i}>{v.name} · {v.title} · #{v.id} v{v.version}</p>)}</details>
     {g.canUndo?undo===g.batch?<><textarea rows={2} maxLength={400} placeholder={t('撤销原因','Reason to undo')} value={undoReason} onChange={e=>explain(e.target.value)}/><button className="line" disabled={busy||!undoReason.trim()} onClick={()=>submit(true)}>{t('确认撤销','Confirm undo')}</button><button onClick={()=>chooseUndo('')}>{t('取消','Cancel')}</button></>:<button className="link" onClick={()=>{chooseUndo(g.batch);explain('')}}>{t('撤销本次归属','Undo assignment')}</button>:!g.undo&&!g.undone&&<small>{t('来源已变更或有后续核对，暂不可撤销。','Changed source or newer review. Undo unavailable.')}</small>}</div>)}
   </div></div></div></>
 }

 function Timeline({initial}:{initial:string}){
  const [p,select]=useState(initial),[day,choose]=useState<string>(w.practice?'2026-12-13':w.today),[until,cut]=useState('')
  const [baseline,compare]=useState(w.practice?'2026-12-07':'')
  const [snapshot,set]=useState<any>(null),[busy,wait]=useState(false),[error,fail]=useState(false)
  const pending=useRef(0)
  const load=async()=>{
   const id=++pending.current
   set(null);fail(false);wait(true)
   try{
    const knownAt=until?new Date(until+':59.999').toISOString():''
    const snap=w.here?await w.call('journal',{view:'timeline',rev:w.rev,project:p==='*'?undefined:p,validOn:day,baseline,knownAt}):knownAt?await w.snapshot(knownAt):{rows}
    if(id!==pending.current)return
    if(snap.ok===false)throw Error()
    set({...snap,before:snap.first&&until&&new Date(until+':59.999')<new Date(snap.first)})
   }catch{if(id===pending.current)fail(true)}finally{if(id===pending.current)wait(false)}
  }
  useEffect(()=>{if(day)load();return ()=>{pending.current++}},[day,p,baseline,until,w.rev])
  const result=snapshot&&/^\d{4}-\d\d-\d\d$/.test(day)&&!snapshot.before?temporal.query(snapshot.rows.filter((x:any)=>w.practice||!x.demo),day,p,w.resolvePerson):null
  const previous=baseline&&result&&/^\d{4}-\d\d-\d\d$/.test(baseline)?temporal.query(snapshot.rows.filter((x:any)=>w.practice||!x.demo),baseline,p,w.resolvePerson):null
  const diff=previous&&result&&!previous.limited&&!result.limited?changes(previous,result):null
  const labels:Record<string,string>={owner:t('负责人','Owner'),phase:t('阶段','Phase'),team:t('归属','Team'),department:t('负责人所在部门','Owner’s team'),parent:t('上级部门','Parent team'),ancestor:t('负责人上级部门','Owner’s parent team')}
  const describe=(a:Edge)=>a.p+' · '+(a.multi?t('多值 · ','Multiple · '):'')+(a.kind==='rule'?t('规则 ','Rule ')+a.subject+' + '+a.predicate:a.predicate?a.subject+' · '+a.predicate:(['team','parent'].includes(a.kind)?a.subject+' · ':'')+labels[a.kind])+' → '+a.value+(a.conflict?t('（冲突）',' (conflict)'):'')
  const proof=(a:Edge)=>a.proof.map((r,j)=><p key={j} className="quote">#{r.id} v{r.version} · {r.quote}</p>)
  return <div className="deskCols"><div><div className="card">
   <div className="bar"><label>{t('对比基准日（可选）','Compare from (optional)')}<input type="date" value={baseline} onChange={e=>compare(e.target.value)}/></label><label>{t('事实生效日','Valid on')}<input type="date" value={day} onChange={e=>choose(e.target.value)}/></label>
   <label>{t('按何时掌握的信息看（留空为现在）','Known by (blank for now)')}<input type="datetime-local" disabled={busy} value={until} onChange={e=>{cut(e.target.value);set(null)}}/></label>
   <button className="primary" disabled={busy||!day} onClick={load}>{busy?t('读取中…','Loading…'):t('查询','Query')}</button></div>
   <div className="bar"><select aria-label={t('项目','Project')} value={p} onChange={e=>select(e.target.value)}><option value="*">{t('全部项目','All projects')}</option>{[...new Set<string>([p,...(w.here?(snapshot?.projects||[]):projects),...(snapshot?.rows||[]).map((x:Note)=>x.p)])].filter(x=>x&&x!=='*').map(x=><option key={x}>{x}</option>)}</select></div>
   {!w.here&&<p className="sub">{t('浏览器历史按现存版本估算。本地服务会校验变更链。','Browser history is approximate. The local app verifies its journal.')}</p>}
   {error&&<p role="alert">{t('回放失败或变更链不一致，已停止推理。','Replay or integrity check failed. Inference stopped.')}</p>}
   {snapshot?.before&&<p>{t('此时尚无可回放的快照。','No snapshot at this time.')}</p>}</div>
   {w.here&&day&&<CoreFacts w={w} project={p} list={snapshot?.facts||[]} invalidations={snapshot?.invalidations} previous={snapshot?.previous} error={error} knownAt={until} t={t}/>}
   {result&&<Owl key={JSON.stringify([p,day,until])} w={w} result={result} p={p} day={day} known={until}/>}
   {diff&&<div className="card"><h2>{t('两日变化','Changes')} · {baseline} → {day}</h2>
    <p className="sub">{t('按同一知悉时间比较两个日期的有效陈述和推断。消失的结论也可能是因冲突而暂停。','Both dates use the same knowledge snapshot. Conflicts can suspend prior conclusions.')}</p>
    {!diff.added.length&&!diff.removed.length&&!diff.updated.length&&<p>{t('两日没有变化。','No differences.')}</p>}
    {diff.removed.map((a,i)=><details key={i} className="audit"><summary>− {describe(a)}</summary>{proof(a)}</details>)}
    {diff.added.map((a,i)=><details key={i} className="audit"><summary>＋ {describe(a)}</summary>{proof(a)}</details>)}
    {diff.updated.map(({prior,current},i)=><details key={i} className="audit"><summary>{t('依据变化','Evidence changed')} · {describe(current)}</summary>{baseline}{proof(prior)}{day}{proof(current)}</details>)}
    </div>}
   {(result?.limited||previous?.limited)&&<p role="alert">{t('规则匹配量过大，已暂停自定义推断和日期对比。请缩小项目范围。','Rule limit reached. Custom inference and comparison paused. Narrow the project scope.')}</p>}
   {result&&<div className="card"><h2>{day} · {result.active.length} {t('条有效陈述','active statements')}</h2>
    {!result.active.length&&<p>{t('没有足够依据。请在项目日志中按示例写明关系和日期。','Insufficient evidence. Add dated statements to a project log.')}</p>}
    {[...result.derived,...result.active].map((a,i)=><details className="audit" key={JSON.stringify(a)+i}><summary>
    <span className={'receiptLabel '+(a.conflict?'pending':'')}>{a.conflict?t('冲突 · 暂停推断','Conflict · blocked'):['department','ancestor','inference'].includes(a.kind)?t('推断','Inferred'):t('记录','Stated')}</span> {describe(a)}</summary>
    <small>{a.start} → {a.end||'∞'} · {t('不含结束日','End excluded')}</small>
    {a.proof.map((r,j)=><p className="quote" key={j}>{r.day} · {r.title} · #{r.id} v{r.version}<br/>{r.quote}{r.binding?.event&&<small style={{display:'block'}}>{t('人物核对','Identity review')} · {r.binding.label} · {stamp(r.binding.event.at)} · {r.binding.event.reason}</small>}</p>)}</details>)}
    {result.disputed>0&&<p role="alert">{t('存在不同结论，已暂停自定义推断','Conflicting custom conclusions blocked')} · {result.disputed}</p>}
    {result.cycles>0&&<p role="alert">{t('部门关系循环或超过 12 层，已停止向上推断。','Cycle or depth above 12. Parent inference stopped.')}</p>}
    {result.stale>0&&<p role="alert">{result.stale} {t('条人物归属因原文变更已暂停，请重新核对。','stale assignments excluded. Review people again.')}</p>}
    <small>{t('格式异常','Invalid')} {result.invalid} · {t('失效或撤回','Excluded')} {result.blocked}</small></div>}</div>
   <div className="deskRail"><div className="card mutedPaper"><h2>{t('谁在负责？','Who was responsible?')}</h2>
   <p>{t('每行写一条。起始日默认取日志日期，结束日不包含在内。','One per line. Starts on the log date by default. End dates are exclusive.')}</p>
   <pre className="exampleLines">{t('负责人：编辑甲 | 2026-12-01 | 2026-12-08\n负责人：编辑乙 | 2026-12-08\n归属：编辑乙 | 内容组 | 2026-12-05\n上级部门：内容组 | 运营部\n阶段：试点','Owner: EditorA | 2026-12-01 | 2026-12-08\nOwner: EditorB | 2026-12-08\nTeam: EditorB | Content | 2026-12-05\nParent team: Content | Operations\nPhase: Pilot')}</pre>
   <p className="sub">{t('只在同一项目、有效期重叠且无冲突时推断负责人所在部门。请展开核对来源。','Infers the owner’s team within one project where intervals overlap without conflicts. Expand to check sources.')}</p>
   <button className="line" onClick={w.newNote}>{t('写记录','New entry')}</button></div>
   <div className="card"><h2>{t('自定义关系','Custom relations')}</h2>
   <p>{t('关系和规则可以连续推断。允许多个结果时，用「多值关系」和「多值规则」。名称须完全匹配。','Chain relations and rules within a project. Use Multi relation and Multi rule for set-valued results. Match names exactly.')}</p>
   <pre className="exampleLines">{t('关系：试点 | 使用 | 平台\n关系：平台 | 维护方 | 内容组\n规则：使用 | 维护方 | 支持团队','Relation: Pilot | uses | Portal\nRelation: Portal | maintainer | Engineering\nRule: uses | maintainer | support')}</pre>
   <p className="sub">{t('逐层取有效期交集。冲突会阻止下游推断。','Intervals intersect at each step. Conflicts block dependent inferences.')}</p></div></div></div>
 }
 function Journal(){
  const dt=new Date()
  const [date,setDate]=useState(dateOf(dt)+'T'+dt.toTimeString().slice(0,5))
  const [snap,setSnap]=useState<any>(null),[error,setError]=useState(false)
  const read=async()=>{
   setSnap(null);setError(false)
   try{setSnap(await w.snapshot(new Date(date+':59.999').toISOString()))}catch{setError(true)}
  }
  useEffect(()=>{read()},[])
  return <><div className="card"><h2>{t('按保存时间回放','Rewind by save time')}</h2><p className="sub">{w.here?t('展示截至该分钟末已保存的原文及核对意见。','Shows saved sources and reviews through the selected minute.'):t('浏览器只能根据已有版本估算。精确回放与完整性检查需使用本地服务。','Browser estimates from available revisions. Launch the local server for exact replay and verification.')}</p>
  <div className="bar"><input type="datetime-local" value={date} onChange={e=>{setDate(e.target.value);setSnap(null)}}/><button disabled={!date} className="primary" onClick={read}>{t('回放','Rewind')}</button></div>
  {error&&<p role="alert">{t('读取失败，请检查日期及服务。','Check the server and date.')}</p>}
  {snap&&<>{w.here&&<div className="audit"><b>{snap.ok?t('变更链与当前数据一致','History matches live data'):t('完整性检查失败，请核对备份','Integrity mismatch. Check backups.')}</b><p className="sub">{snap.first&&t('起始时间 ','Since ')+stamp(snap.first)} · {t('本地校验不构成身份认证','Local check only')}</p><small>{snap.head}</small></div>}
  {snap.first&&new Date(date+':59.999')<new Date(snap.first)?<p>{t('此时尚无可回放的快照。','No snapshot available yet.')}</p>:<><h3 className="recent">{snap.rows.length} {t('条历史记录','saved entries')}</h3>{snap.rows.map((x:Note)=><details key={x.id} className="audit"><summary>{x.day} · {x.title}</summary><p>{x.body}</p>{x.decisions?.map((r,i)=><p className="quote" key={i}>{stamp(r.at)} · {w.decisionLabel(r.state)} · {r.quote}<br/>{r.reason}</p>)}</details>)}</>}</>}</div>
  {snap&&<div className="card"><h2>{t('回收站','Trash')} · {snap.trash.length}</h2>{snap.trash.map(({note,at}:{note:Note,at:string})=><div key={note.id} className="audit"><small>{stamp(at)}</small><p>{note.title}</p><button className="line" onClick={()=>w.restore(note)}>{t('恢复记录','Restore')}</button></div>)}</div>}</>
 }
 function Decisions(){
  const [p,setP]=useState(w.args.project??'*'),[filter,set]=useState('all'),[q,search]=useState(''),[edit,replace]=useState(''),[next,write]=useState(''),[why,reason]=useState('')
  const facts=asFacts(pick(p)).filter(r=>r.o.k==='decision')
  const filters=['all','pending','confirmed','withdrawn','stale']
  const listed=facts.filter(r=>filter==='all'||filter===r.state).filter(({x,o})=>(x.title+x.p+o.v).toLowerCase().includes(q.trim().toLowerCase()))
  const [mode,select]=useState(w.args.impact?'impact':w.args.evolution?'evolution':w.args.people?'people':w.args.facts?'facts':w.args.journal?'history':'list')
  return <><Header title={t('决策中心','Decisions')} hint={t('沿原文追踪判断、依据和后续变化。','Trace each decision to its source and revisions.')}><div className="deskTabs"><button className={mode==='list'?'chosen':''} onClick={()=>select('list')}>{t('决策记录','Decisions')}</button><button className={mode==='evolution'?'chosen':''} onClick={()=>select('evolution')}>{t('演变时间线','Timeline')}</button><button className={mode==='impact'?'chosen':''} onClick={()=>select('impact')}>{t('影响分析','Impact')}</button><button className={mode==='facts'?'chosen':''} onClick={()=>select('facts')}>{t('时态查询','As of')}</button><button className={mode==='people'?'chosen':''} onClick={()=>select('people')}>{t('人物核对','People')}</button><button className={mode==='history'?'chosen':''} onClick={()=>select('history')}>{t('回放与恢复','Replay & restore')}</button></div></Header>
  {mode==='impact'?<Impact w={w} initial={p}/>:mode==='evolution'?<Evolution p={p} setP={setP}/>:mode==='people'?<People initial={p}/>:mode==='facts'?<Timeline initial={p}/>:mode==='history'?<Journal/>:<div className="deskCols"><div><div className="deskFilters"><input type="search" value={q} placeholder={t('搜索决策、项目或标题','Find a decision, project or title')} onChange={e=>search(e.target.value)}/><Project p={p} set={setP}/></div>
  <div className="bar">{filters.map(k=><button key={k} className={filter===k?'active':'muted'} onClick={()=>set(k)}>{k==='all'?t('全部','All'):w.decisionLabel(k)} · {k==='all'?facts.length:facts.filter(v=>v.state===k).length}</button>)}</div>
  {!logs.length?<Blank/>:!listed.length?<p className="empty">{t('没有符合条件的决策。用「决定：」记录一项决定，或从原文校正分类。','No matches. Use “Decision:” or classify a sentence in a source.')}</p>:<div className="thread">{listed.map(({x,o,n,state})=>{
   const id=x.id+'-'+n,events=x.decisions?.filter(e=>e.quote===o.v)||[],last=events.at(-1)
   return <article key={id} className={'card decisionItem '+state}><div className="row wrap"><small className="grow">{x.day} · {name(x.p)}　 v{1+(x.versions?.length||0)}</small><span className={'receiptLabel '+state}>{w.decisionLabel(state)}</span></div>
   <h3>{o.v}</h3>{x.replaces&&x.title.trim().startsWith(o.v)&&<button disabled={!byId.has(x.replaces.id)} className="cite" onClick={()=>w.source(x.replaces!.id)}>{t('前序','Previous')} · {x.replaces.quote} ↗</button>}
   {last&&<div className="reason">{last.reason}<small>{last.owner||t('决策人未记录','Decision maker unknown')} · {stamp(last.at)}</small></div>}
   {last?.replacedBy&&<button disabled={!byId.has(last.replacedBy)} className="cite" onClick={()=>w.source(last.replacedBy)}>{t('替代记录','Successor')} · {byId.get(last.replacedBy)?.title||t('来源已移除','Source removed')} ↗</button>}
   <div className="bar"><button className="line" onClick={()=>w.trace(x.id,n)}>{t('原文与依据','Evidence')} ↗</button><button className="link" onClick={()=>w.decisionForm(x.id,n)}>{t('核对','Review')}</button><button onClick={()=>w.follow(x.id)}>{t('补充后续','Follow up')}</button>
   {state!=='withdrawn'&&x.day<=w.today&&<button onClick={()=>{replace(edit===id?'':id);write('');reason('')}}>{t('替代决定','Supersede')}</button>}</div>
   {edit===id&&<div className="deskForm"><input placeholder={t('新的决定','New decision')} value={next} onChange={e=>write(e.target.value)}/><textarea placeholder={t('为什么改变原判断？','Why change the decision?')} value={why} onChange={e=>reason(e.target.value)}/><button className="primary" disabled={!next.trim()||!why.trim()} onClick={()=>w.replace(x,o,next,why)}>{t('撤回原决定并新建待核对记录','Withdraw and add for review')}</button></div>}</article>
  })}</div>}</div>
  <div className="deskRail"><div className="card mutedPaper"><h2>{t('需要你核对','Review queue')}</h2><b className="bigStat">{facts.filter(r=>['pending','stale'].includes(r.state)).length}</b><p>{t('新提取的决定与原文修改过的决定都需人工核对。','New and revised decisions need human review.')}</p><button className="primary" onClick={w.quickNote}>＋ {t('记录决定','New note')}</button></div><div className="card"><h3>{t('核对与替代','Review & revision')}</h3><p>{t('改变主意时，用「替代决定」连接前后两次判断。旧记录会保留，替代它的新决定需要单独核对。','Superseding preserves the earlier source. Review the replacement separately.')}</p><button className="link" onClick={()=>w.goDesk(3,{role:'decision',project:p})}>{t('让 Agent 查依据','Ask Agent for sources')} →</button></div></div></div>}</>
 }


 function GroupReview({item,a,slot,p,update}:{item:any,a:Claim,slot:number,p:string,update:(response:any)=>void}){
  const [reason,write]=useState(''),[pending,wait]=useState(false),[failed,fail]=useState(false)
  const history=item.reviews?.[slot]||[],last=history.at(-1)
  const action=last?.action||'reset'
  const labels:Record<string,string>={merge:t('确认同义','Equivalent'),split:t('分开保留','Keep separate'),reset:t('恢复待核对','Reset review')}
  async function submit(kind:string){
   wait(true);fail(false)
   try{
    const next=await w.reviewGroup({project:p,edition:item.id,group:slot,head:last?.seq||0,action:kind,reason:reason.trim()})
    update(next);write('')
   }catch{fail(true)}finally{wait(false)}
  }
  return <div className="audit groupReview">
   <div className="row wrap"><b className="grow">{t('跨批归组','Cross-batch group')} · {a.variants?.length}</b>
   <span className={'receiptLabel '+(action==='reset'?'pending':'confirmed')}>{action==='reset'?t('同义待核对','Check equivalence'):labels[action]}</span></div>
   <Evidence items={a.variants||[]} sources={item.sources}/>
   {last?.fromEdition&&<p className="sub">{t('沿用第 ','Carried from edition ')}#{last.fromEdition} · {t('结论、引文及来源版本一致','Matching conclusions, quotes and source versions')}</p>}
   {history.length>0&&<details><summary>{t('复核历史','Review history')} · {history.length}</summary>
    {history.map((v:any)=><p key={v.seq}><small>{stamp(v.at)} · {labels[v.action]} {v.fromEdition?' · #'+v.fromEdition+' / '+v.fromReview:''}</small><br/>{v.reason}</p>)}</details>}
   {item.editable&&<><textarea rows={2} value={reason} maxLength={400} placeholder={t('复核理由。后续版本仅在证据与结论一致时沿用。','Reason. Reused only for unchanged evidence and conclusions.')} onChange={e=>write(e.target.value)}/>
    <div className="bar">{Object.keys(labels).filter(k=>k!==action).map(k=><button className="line" key={k} disabled={pending||!reason.trim()} onClick={()=>submit(k)}>{labels[k]}</button>)}</div></>}
   {failed&&<p role="alert">{t('保存失败，可能已有新版本。请刷新核对。','Cannot save. Refresh to check for a newer edition.')}</p>}
  </div>
 }
 function editionLines(item:any):Claim[]{
  return item.items.flatMap((a:Claim,j:number)=>{
   const state=item.reviews?.[j]?.at(-1)?.action
   if(state==='split')return a.variants
   if(state==='merge')return [{text:t('〔已核对同义〕','[Equivalence checked] ')+a.text,refs:a.refs}]
   return [a]
  })
 }

 function Editions({p}:{p:string}){
  const [res,set]=useState<any>(),[i,choose]=useState(0)
  const sample=w.practice&&p===t('帮助中心','Help center')
  const refresh=()=>{set(null);w.editions(p).then(set).catch(()=>set({status:'failed',pages:[]}))}
  useEffect(()=>{if(w.here||sample)refresh()},[p])
  if(!w.here&&(!sample||!res))return null
  const item=res?.pages[i],prev=res?.pages[i+1]
  const status:Record<string,string>={stale:t('来源已经变化，请更新本项目的专题。','Sources have changed. Refresh this project’s draft.'),off:t('自动整理未开启，可在本机设置启用。','Enable automatic drafts in local settings.'),pending:t('正在整理，可稍后刷新。','Building draft. Refresh later.'),ready:t('已更新','Up to date'),failed:t('生成失败或没有有效引文。','No verified draft.')}
  return <div className="card"><div className="row wrap"><h2 className="grow">{t('AI 专题版本','AI editions')}</h2><button className="line" onClick={()=>{choose(0);refresh()}}>{t('刷新','Refresh')}</button></div>
  <p className="sub">{sample?t('虚构的归组示例。未调用模型，仅本次体验有效。','Simulated grouping. No model call. Changes last for this demo.'):res?status[res.status]:t('读取中…','Loading…')}</p>{res?.status==='failed'&&<button onClick={async()=>{await w.call('retry-wiki',{});refresh()}}>{t('重试失败的项目','Retry failed projects')}</button>}
  {res?.status==='stale'&&<button onClick={async()=>{
   try{await w.call('retry-wiki',{project:p,rev:w.rev});choose(0);refresh()}
   catch{w.tip(t('未提交更新，请刷新后重试。','Could not request an update. Reload and retry.'))}
  }}>{t('仅更新本项目','Update this project only')}</button>}
  {item&&<><select value={i} onChange={e=>choose(+e.target.value)}>{res.pages.map((r:any,n:number)=><option value={n} key={r.id}>#{r.id} · {stamp(r.at)}</option>)}</select>
  <p className={'receiptLabel '+(item.current?'confirmed':'pending')}>{item.current?t('来源一致 · 请复核结论','Sources match · verify claims'):t('历史版本，链接指向现有原文','Historical · links open current notes')}</p>
  {item.deep&&<p className="quote">{t('全量复核自','Full review of')} #{item.deep.parent} · {item.deep.pairs} {t('对','pairs')} · {item.deep.merged} {t('项归组','merged')} · {item.deep.conflicts} {t('组冲突','conflicts')} · {item.deep.oversized} {t('项超长跳过','oversized')}</p>}
  {w.model&&item.editable&&!item.deep&&<Deep key={item.id} w={w} item={item} project={p} refresh={refresh}/>}
  {prev&&<details className="audit"><summary>{t('与上一版对比','Compare previous edition')}</summary>
   {item.lineage?.edition===prev.id&&item.lineage.links.map((r:any)=><div className="audit" key={r.after}>
   <b>{r.changed?t('证据有变化，需重新核对','Evidence changed, review again'):t('同一组证据，表述变化','Same evidence, different wording')}</b> · {r.shared} {t('条共同引文','shared quotes')}
   <p>#{prev.id} · {prev.items[r.before].text}</p><p>#{item.id} · {item.items[r.after].text}</p></div>)}
   {editionLines(item).filter((a:Claim)=>!editionLines(prev).some((b:Claim)=>b.text===a.text)).map((a:Claim,n:number)=><p key={n}>＋ {a.text}</p>)}
   {editionLines(prev).filter((a:Claim)=>!editionLines(item).some((b:Claim)=>b.text===a.text)).map((a:Claim,n:number)=><p key={n}>− {a.text}</p>)}</details>}
  <p className="sub">{w.fusionLine(item.fusion)}</p>{item.items.map((a:Claim,j:number)=>a.variants&&!a.conflict?<GroupReview key={item.id+'-'+j} item={item} a={a} slot={j} p={p} update={set}/>:<Evidence key={j} items={[a]} sources={item.sources} historical={!item.current}/>)}
  <button className="line" onClick={()=>w.draft(name(p)+' · #'+item.id,editionLines(item).map((a:Claim)=>w.claimLine(a)+'\n'+a.refs.map(r=>'#'+r.id+' '+r.quote).join('\n')).join('\n\n'),p,editionLines(item).flatMap((a:Claim)=>a.refs))}>{t('另存为手写 Wiki','Copy to a Wiki document')}</button></>}</div>
 }
 function Network({notes,p}:{notes:Note[],p:string}){
  const [focus,choose]=useState('')
  const names=(x:Note)=>[...w.extract(x).identities.map(a=>'@'+a.label+(a.person?' #'+a.person.slice(0,6):a.stale?' #'+x.id.slice(0,6):'')+(p==='*'?' · '+name(x.p):'')),...w.extract(x).organizations]
  const selected=focus?notes.filter(x=>names(x).includes(focus)):notes
  const pairs=new Map<string,number>()
  for(const x of selected){
   for(const key of focus?[x.p]:names(x))pairs.set(key,(pairs.get(key)||0)+1)
  }
  const nodes=[...pairs].sort((a,b)=>b[1]-a[1]).slice(0,8)
  if(!nodes.length)return null
  const root=focus||(p==='*'?t('全部项目','All projects'):name(p))
  const short=(v:string)=>Array.from(v).length>10?Array.from(v).slice(0,9).join('')+'…':v
  const mid=nodes.length*22+6
  return <div className="card"><div className="row"><h2 className="grow">{t('人物与机构关系','People & organizations')}</h2>{focus&&<button onClick={()=>choose('')}>← {t('返回','Back')}</button>}</div>
  <p className="sub">{t('连线表示在同一条日志中提及。数字为涉及的记录数。','Links indicate mentions in the same entry. Numbers count records.')}</p>
  <svg className="ties" viewBox={'0 0 500 '+Math.max(72,mid*2)} aria-label={t('关联视图','Relationships')}>
   {nodes.map(([key,v],i)=><path key={key} stroke="var(--focus)" opacity=".32" strokeWidth={Math.min(5,1+Math.sqrt(v))} fill="none" d={'M160 '+mid+' C245 '+mid+' 238 '+(i*44+28)+' 300 '+(i*44+28)}/>)}
   <rect x="3" y={mid-22} rx="10" width="164" height="44" fill="var(--action)"/><text x="85" y={mid+5} textAnchor="middle" fill="white">{short(root)}</text>
   {nodes.map(([key,v],i)=>{
    const action=()=>focus?w.book(key):choose(key)
    return <g key={key} role="button" tabIndex={0} onKeyDown={e=>{if(e.key==='Enter')action()}} onClick={action} transform={'translate(300,'+(i*44+10)+')'}><title>{name(key)}</title><rect width="197" height="36" rx="7" fill="var(--tint)" stroke="var(--edge)"/><text x="10" y="23" fill="var(--ink)">{short(name(key))}</text><text x="180" y="23" textAnchor="end" fill="var(--focus)">{v}</text></g>
   })}
  </svg>
  {focus&&selected.slice(0,5).map(x=><button className="cite" key={x.id} onClick={()=>w.trace(x.id)}>{x.day} · {x.title}</button>)}</div>
 }

 function Overview(){
  const [p,setP]=useState(w.args.project??'*'),[year,shift]=useState(+w.today.slice(0,4))
  const all=pick(p),notes=all.filter(x=>x.day.startsWith(year+'-')),facts=asFacts(notes)
  const todo=facts.filter(r=>r.o.k==='todo'&&!r.o.done),risks=facts.filter(r=>r.o.k==='risk'&&!r.o.done)
  const count=new Map<string,number>()
  for(const x of notes)count.set(x.day,(count.get(x.day)||0)+1)
  const first=new Date(year,0,1,12),offset=(first.getDay()+6)%7
  const days=Array.from({length:371},(_,j)=>dateOf(new Date(year,0,1+j-offset,12))).filter(v=>v.startsWith(year+'-'))
  const noteIds=new Set(notes.map(x=>x.id))
  const members=w.knowledge.pages.filter((m:any)=>m.type!=='project'&&m.notes.some((x:Note)=>noteIds.has(x.id)))
  const dist=projects.map(x=>({x,n:notes.filter(y=>y.p===x).length})).filter(v=>v.n).sort((a,b)=>b.n-a.n)
  const previous=all.filter(x=>x.day.startsWith(year-1+'-')).length
  const latest=all[0]
  return <><Header title={t('项目总览','Overview')} hint={t('按记录日期查看工作分布，任务状态采用当前值。','Activity by entry date, with current task status.')}><Project p={p} set={setP}/><button className="line" onClick={()=>w.goDesk(7,{project:p})}>{t('决策中心','Decisions')} ↗</button></Header>
  {!logs.length?<Blank/>:<div className="deskCols"><div><div className="card yearPanel">
  <div className="row"><h2 className="grow">{p==='*'?t('工作足迹','Activity'):name(p)}</h2><button aria-label={t('上一年','Previous year')} onClick={()=>shift(year-1)}>‹</button><b>{year}</b><button aria-label={t('下一年','Next year')} onClick={()=>shift(year+1)}>›</button></div>
  <div className="deskStats">{[[notes.length,t('记录','Entries')],[count.size,t('活跃日','Active days')],[todo.length,t('待跟进','Open')],[facts.filter(r=>r.o.k==='decision'&&r.state==='confirmed').length,t('已确认决策','Confirmed')]].map(([n,l])=><div key={l}><b>{n}</b><small>{l}</small></div>)}</div>
  <div className="calendarScroll"><div className="annual"><div className="monthNames">{Array.from({length:12},(_,i)=><small key={i}>{new Date(year,i,1).toLocaleDateString(t('zh-CN','en-US'),{month:'short'})}</small>)}</div>
  <div className="squares">{days.map((d,j)=>{const n=count.get(d)||0;return <button key={d} title={d+' · '+n} aria-label={d+' · '+n} style={j?{}:{gridRowStart:offset+1}} data-level={Math.min(n,4)} onClick={()=>w.changeDate(d)}/>})}</div></div></div>
  <div className="bar"><small className="grow">{year-1} · {previous} {t('条记录','entries')}</small><small>{t('少','Less')}</small><div className="legend">{[0,1,2,3,4].map(j=><i data-level={j} key={j}/>)}</div><small>{t('多','More')}</small></div></div>
  {p!=='*'&&<Editions key={p} p={p}/>}
  <div className="card"><h2>{t('项目分布','Project mix')}</h2>{dist.map(({x,n})=><button className="distribution" key={x} onClick={()=>setP(x)}><span>{name(x)}</span><i><b style={{width:100*n/notes.length+'%'}}/></i><strong>{n}</strong></button>)}{!dist.length&&<p>{t('本年暂无记录','No entries this year')}</p>}</div>
  <Network notes={notes} key={JSON.stringify([p,year])} p={p}/>
  <div className="card"><h2>{t('最近进展','Recent entries')}</h2>{notes.slice(0,8).map(x=><button className="cite" key={x.id} onClick={()=>w.trace(x.id)}><small>{x.day} · {name(x.p)}</small>{x.title}</button>)}</div></div>
  <div className="deskRail"><div className="card mutedPaper"><h2>{t('项目回顾','Review')}</h2><p>{p==='*'?(w.here?t('选择具体项目可查看 AI 专题版本。','Select one project to view AI editions.'):t('选择项目可准备会议，查看进展。','Choose a project to prepare for a meeting.')):t('最近记录 ','Latest entry ')+latest?.day}</p><button className="primary" onClick={()=>w.annual(p,year)}>{t('生成年报','Annual review')} →</button>
  {p!=='*'&&latest&&<div className="bar"><button className="line" onClick={()=>w.book(p)}>{t('时间线','Timeline')}</button><button onClick={()=>w.prepare(latest.id)}>{t('准备会议','Meeting brief')}</button></div>}</div>
  <div className="card"><h3>{t('关联人物与机构','People & organizations')}</h3><div className="bar">{members.length?members.map((m:any)=><button key={m.key} className="soft" onClick={()=>w.openTopic(w.knowledge.pages.indexOf(m))}>{w.topicName(m)}</button>):'—'}</div></div>
  {[[t('未完成事项','Open tasks'),todo],[t('风险记录','Risk mentions'),risks]].map(([label,list]:any)=><div key={label} className="card"><h3>{label} · {list.length}</h3>{list.slice(0,6).map(({x,o,n}:any)=><button className="cite" key={x.id+n} onClick={()=>w.trace(x.id,n)}>{o.v}</button>)}</div>)}</div></div>}</>
 }


 function Assistant(){
  const roles:Record<string,string[]>={
   research:[t('资料检索','Research'),t('查找项目相关原文和出处','Find the project sources')],
   knowledge:[t('知识整理','Knowledge'),t('整理项目当前状态与关键事件','Summarize the project and key events')],
   decision:[t('决策核查','Decisions'),t('哪些决策已经确认？有哪些尚未核对？','Which decisions were confirmed or still need review?')],
   review:[t('工作报告','Report'),t('总结这段时间的进展、风险和下一步','Summarize progress, risks and next steps')],
   proactive:[t('主动洞察','Insights'),t('有哪些重复出现的问题和遗漏的承诺？','Identify recurring issues and missed commitments')],
   meeting:[t('会议准备','Meeting'),t('整理历史沟通结论和会上需要确认的问题','Review past discussions and questions for the meeting')],
   librarian:[t('知识检查','Quality'),t('查找重复的知识、潜在冲突和证据缺口','Find duplicates, conflicts and evidence gaps')]
  }
  const [p,setP]=useState(w.args.project??'*'),[start,from]=useState(w.args.start||''),[end,to]=useState(w.args.end||'')
  const [role,select]=useState<string>(w.args.role||w.config.agentRole||'research'),[q,type]=useState(w.args.q||''),[use,ai]=useState(!!(w.args.use??w.config.agentUse)&&w.model),[semantic,embed]=useState(false)
  const [sag,setSag]=useState(false),[share,allow]=useState(false)
  useEffect(()=>{setSag(false);allow(false)},[w.config.sagJournal,w.config.mode])
  const [validOn,valid]=useState(''),[known,asOf]=useState('')
  const past=!!validOn||!!known
  const [catalog,replaceCatalog]=useState<{key:string,projects:string[]}>()
  const range=JSON.stringify([validOn,known,start,end,w.rev])
  useEffect(()=>{
   if(!past||!w.here)return
   let cancelled=false
   async function loadProjects(){
    try{
     const result=await w.call('journal',{view:'projects',validOn,knownAt:known?new Date(known).toISOString():'',start,end,rev:w.rev})
     if(!cancelled)replaceCatalog({key:range,projects:result.projects||[]})
    }catch{if(!cancelled)replaceCatalog({key:range,projects:[]})}
   }
   const timer=setTimeout(loadProjects,150)
   return ()=>{cancelled=true;clearTimeout(timer)}
  },[range,past])
  const choices=past?(catalog?.key===range?catalog.projects:[]):projects
  const restricted=p!=='*'||!!start||!!end||past
  useEffect(()=>{if(restricted)setSag(false);if(!use||!sag||restricted)allow(false)},[restricted,use,sag])
  const [sample,check]=useState('')
  const [thread,change]=useState<Result[]>(w.thread),[busy,wait]=useState(false),[error,fail]=useState(''),[probe,showProbe]=useState('')
  const scope=JSON.stringify(past?[p,start,end,validOn,known]:[p,start,end]),alive=useRef(true)
  const update=(turns:Result[])=>{change(turns);w.rememberThread(turns)}
  async function ask(){
   const text=q.trim()||roles[role][1]
   const sagIndex=!!w.config.sagJournal&&sag&&!restricted
   if(busy)return
   if(start&&end&&start>end){fail(t('检查日期范围','Check date range'));return}
   wait(true);fail('')
   try{
    let result:any
    if(w.here){
     result=await w.call('agent',{q:text,role,project:p==='*'?null:p,start,end,rev:w.rev,lang:w.language.output('answer'),use,semantic:semantic&&!past,sag:sag&&!restricted,
       sagMode:w.config.mode,sagJournal:!!w.config.sagJournal,sagIndex,sagContext:!restricted&&share&&use&&sag,validOn,knownAt:known?new Date(known).toISOString():'',previous:thread.filter(y=>y.scope===scope).slice(-4).map(y=>y.q)})
     if(!result)throw new Error('stale revision')
    }else{
     const candidates=rows.filter(x=>(p==='*'||x.p===p)&&(!start||x.day>=start)&&(!end||x.day<=end))
     const matches=candidates.map(x=>{
      let s=x.title+'\n'+x.body
      for(const r of x.decisions||[])if(['withdrawn','stale'].includes(w.decisionStatus(x,r.quote)))s=s.replaceAll(r.quote,'…')
      const score=(text.toLowerCase().match(/[a-z0-9]+|[\u3400-\u9fff]/g)||[]).filter((k:string)=>(x.p+s).toLowerCase().includes(k)).length
      return {id:x.id,p:x.p,day:x.day,title:s.split('\n')[0],body:s.split('\n').slice(1).join('\n'),score}
     }).filter(x=>x.score||role!=='research'||p!=='*').sort((a,b)=>b.score-a.score).slice(0,12)
     result={records:matches,runtime:t('浏览器检索','Browser search'),items:[],steps:[{tool:t('文本匹配','Text matches'),count:matches.length}]}
    }
    if(alive.current){
     update([...thread,{...result,q:text,scope,role}].slice(-20));type('')
    }
   }catch{fail(sagIndex?t('请求失败，请检查 SAG 知识库是否留有临时日志索引。','Request failed. Check the SAG knowledge base for a remaining temporary journal index.'):t('请求失败，检查本地服务或刷新后重试。','Check the local service or refresh and retry.'))}
   finally{wait(false);allow(false);if(w.config.sagJournal)setSag(false)}
  }
  async function confirmCandidate(r:Result,candidate:Candidate){
   if(busy)return
   if(typeof r.revision!=='number'||!candidate.candidateSelection){fail(t('候选已过期，请刷新后重新检索。','This candidate expired. Refresh and search again.'));return}
   wait(true);fail('')
   try{
    const result=await w.call('agent',{q:r.q,role:r.role,project:candidate.p,ids:[candidate.id],rev:r.revision,
      lang:w.language.output('answer'),use:true,semantic:false,sag:false,sagContext:false,
      candidateSelection:candidate.candidateSelection,previous:[]})
    if(!result)throw new Error('stale revision')
    if(alive.current)update([...thread,{...result,q:r.q,scope,role:r.role}].slice(-20))
   }catch{fail(t('候选已变化或过期，请重新检索。','This candidate changed or expired. Search again.'))}
   finally{wait(false)}
  }
  useEffect(()=>{alive.current=true;if(w.args.send)ask();return ()=>{alive.current=false}},[])
  return <><Header title={t('Agent 助手','Agent')} hint={t('限定查询范围，逐项检查引用。助手只能读取，不会替你确认决策。','Choose a scope and verify quotes. Read-only tools cannot approve decisions.')}><button className="line" disabled={!thread.length||busy} onClick={()=>update([])}>{t('清空对话','Clear session')}</button></Header>
  <div className="deskCols"><div>
  <div className="card workQuery"><div className="bar">{Object.entries(roles).map(([k,[title]])=><button key={k} className={k===role?'active':''} onClick={()=>select(k)}>{title}</button>)}</div>
  <textarea id="q" rows={3} placeholder={roles[role][1]} value={q} maxLength={1600} onChange={e=>type(e.target.value)} onKeyDown={e=>{if(!e.nativeEvent.isComposing&&e.key==='Enter'&&!e.shiftKey){e.preventDefault();ask()}}}/>
  <div className="bar"><Project p={p} set={setP} options={choices}/><input aria-label={t('起始日','Start')} type="date" value={start} onChange={e=>from(e.target.value)}/>–<input aria-label={t('结束日','End')} type="date" value={end} onChange={e=>to(e.target.value)}/></div>
  {w.here&&<details className="audit"><summary>{t('历史回看','Time travel')}{past?' · '+[validOn,known.replace('T',' ')].filter(Boolean).join(' / '):''}</summary>
   <div className="bar"><label>{t('记录截至','Records through')} <input type="date" value={validOn} onChange={e=>valid(e.target.value)}/></label>
    <label>{t('当时已知','Known at')} <input type="datetime-local" step="1" value={known} onChange={e=>asOf(e.target.value)}/></label>
    {past&&<button className="link" onClick={()=>{if(!projects.includes(p))setP('*');valid('');asOf('')}}>{t('回到现在','Back to present')}</button>}</div>
   <small>{t('按日志日筛选。已知时间用本机时区，留空可包含后来补录的内容。回看仅使用已保存的原文及操作。','Use the log date and local clock. Leave Known at blank to include later corrections. Snapshots use saved records and actions.')}</small></details>}
  <div className="bar"><div className="grow">
   {w.model?<label><input type="checkbox" checked={use} onChange={e=>ai(e.target.checked)}/> {t('使用内网模型','Use configured model')}</label>:<small>{t('仅检索 · 模型需在本地版配置','Search only · configure a model locally')}</small>}
   {w.config.mode?.startsWith('sag-')&&<label><input type="checkbox" disabled={restricted} checked={sag&&!restricted} onChange={e=>setSag(e.target.checked)}/> SAG</label>}
   {w.config.semantic&&!past&&<label><input type="checkbox" checked={semantic} onChange={e=>embed(e.target.checked)}/> {t('向量检索','Embeddings')}</label>}</div>
  <button className="primary" onClick={ask} disabled={busy}>{busy?t('检索中…','Working…'):use?t('开始分析','Analyze'):t('检索原文','Search')} ↑</button></div>
  {use&&!past&&<p className="sub">{t('将发送问题、同范围最近四次提问和匹配记录片段。仅对检索样本分析，完整周期报告请用工作台。','Sends your question, last four same-scope questions and matched snippets. Use the work log for full period reports.')}</p>}
  {use&&past&&<p className="sub">{t('仅发送问题及历史范围内的片段。','Sends the question and historical excerpts only.')}</p>}
  {!restricted&&w.config.sagJournal&&<p className="sub">{t('勾选 SAG 后，本次问题将交给 SAG。所有项目当前可见的日志原文、项目名及日期会临时加入 SAG 桌面端共享的知识库。每次查询后会尝试移除索引并清理临时目录，中断或清理失败可能留下数据。若授权模型读取摘录，补查时可能重新建立临时索引。','Selecting SAG sends this question to SAG and temporarily indexes visible journal text, project names and dates across all projects in the knowledge base shared with SAG Desktop. Workstrand tries to remove each temporary index and folder. Interruptions or cleanup failures may leave data behind. If you share excerpts with the model, a follow-up search may rebuild the temporary index.')}
   {['ready','pending','error'].includes(w.config.sagMirror)&&t(' 已启用本机明文副本，关闭设置并重启后清除。',' Local plain-text copies are enabled. Turn off the setting and restart to remove them.')}
   {w.config.mode==='sag-deep'&&t(' 深度模式还可能调用 SAG 配置的服务。',' Deep mode may also use services configured by SAG.')}</p>}
  {restricted&&w.config.mode?.startsWith('sag-')&&<p className="sub">{t('已限定项目或日期，SAG 检索已禁用。','SAG is unavailable with a project or date filter.')}</p>}
  {sag&&!restricted&&<div className="sub">{use?<label><input type="checkbox" checked={share} onChange={e=>allow(e.target.checked)}/> {t('仅本次允许模型读取 SAG 摘录（合计最多 1500 个字符）。模型可改写问题并向 SAG 补查一次。','Share up to 1,500 characters of SAG excerpts in total for this turn. The model may rephrase the question and search SAG once more.')}</label>:t('SAG 结果单列。','SAG results appear separately.')}</div>}
  {semantic&&!past&&<p className="sub">{t('将向配置的向量服务发送问题及范围内未缓存的记录片段。','Sends your query and uncached excerpts in scope to the embedding service.')}</p>}
  {error&&<p role="alert">{error}</p>}</div>
  <div aria-live="polite">{thread.filter(r=>r.scope===scope).reverse().map((r,j)=><div key={thread.length-j} className="card"><small>{roles[r.role][0]} · {r.runtime}</small><h2>{r.q}</h2>
  <div className="bar">{r.steps.map((s,i)=><span className="origin" key={i}>{i+1} · {s.tool} · {s.count}</span>)}</div>
  {r.sagCleanupUnconfirmed&&<p role="alert">{t('未能确认临时日志索引已移除，请检查 SAG 知识库。','Could not confirm removal of the temporary journal index. Check the SAG knowledge base.')}</p>}
  {r.fallback&&r.items.length>0&&<p>{t('复核未完成，仅保留程序已核验的结论。','Review incomplete. Only independently verified claims remain.')}</p>}
  {r.delivery==='insufficient'&&<p>{t('已查阅的原文不足以回答。','The records read do not establish an answer.')}</p>}
  {r.delivery==='unread'&&<p>{t('未能读取相关证据，请核对检索范围。','No supporting records were read. Check the search scope.')}</p>}
  {r.delivery==='rejected'&&<p>{t('没有结论通过证据复核。','No claims passed evidence review.')}</p>}
  {r.delivery==='candidates'&&<p>{t('目前只有候选原文。请核对项目、对象和记录日期。','Only candidate records are available. Check the project, subject and date.')}</p>}
  {r.delivery==='empty'&&<p>{t('模型未提供结论。','The model returned no conclusion.')}</p>}
  {r.delivery==='invalid'&&<p>{t('回答格式或引用无法核验。','Answer format or references could not be verified.')}</p>}
  {!!r.missing?.length&&<p>{t('尚未回答的部分','Unanswered parts')} · {r.missing.join(' / ')}</p>}
  {r.coverage==='unknown'&&<p>{t('未能确认是否覆盖全部问题。','Question coverage could not be verified.')}</p>}
  {r.fallback&&!r.items.length&&<p>{t('Hermes 未完成回答。仅展示本地检索到的原文。','Hermes could not complete the answer. Showing local sources only.')}</p>}
  {!!r.omitted&&<p>{t('过滤了无法核对的条目 ','Unverified claims omitted ')}{r.omitted}</p>}
  {!!r.items.length&&<><Evidence items={r.items} historical={r.historical} snapshot={r.historical}/>{!r.historical&&<button className="line" onClick={()=>w.draft(r.q,r.items.map(i=>i.text+'\n'+i.refs.map(v=>'#'+v.id+' “'+v.quote+'”').join('\n')).join('\n\n'),JSON.parse(r.scope)[0]==='*'?'':JSON.parse(r.scope)[0],r.items.flatMap(i=>i.refs))}>{t('另存为 Wiki','Save to Wiki')}</button>}</>}
  {!!r.candidates?.length&&<div className="candidateRecords">{r.candidates.map(candidate=><article key={candidate.id} className="audit"><small>{name(candidate.p)} · {candidate.day}</small><h3>{candidate.title}</h3><p style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{candidate.body}</p>{!candidate.candidateSelection&&<p>{candidate.issues?candidate.issues.includes("conflict")?t('记录之间存在冲突，请核对时间线。','Records conflict. Check the timeline.'):t('当前范围内无法确认此记录，请查看来源并明确问题。','This record cannot be confirmed in this scope. Check the source and clarify the question.'):t('候选来自旧页面，请刷新后重新检索。','This candidate came from an older page. Refresh and search again.')}</p>}<button className="primary" disabled={busy||!candidate.candidateSelection} onClick={()=>confirmCandidate(r,candidate)}>{t('用此记录限定问题范围','Use this record to narrow the scope')}</button></article>)}</div>}
   {r.sagText&&<details><summary>SAG</summary><p>{r.sagText}</p></details>}
  <details open={r.historical||!r.items.length} className="audit"><summary>{t('来源','Sources')} · {r.records.length}</summary>
  {r.records.map(x=>{
    if(!r.historical&&x.id!=='external:sag')return <button key={x.id} className="cite" onClick={()=>w.source(x.id)}><small>{x.day} · {name(x.p)}</small>{x.title} {x.body.slice(0,150)}</button>
    const full=r.historical&&r.snapshotText?.[x.id]
    return <div key={x.id} className="cite" style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>
     <small>{x.day} · #{x.id} · {x.p}</small><p>{x.title}</p><p>{x.body}</p>
     {full&&<details><summary>{t('展开当时原文','Read full historical source')}</summary>
      <small>{t('上方为检索片段，展开仅供本机查看。','The excerpt is shown above. The full text stays on this device.')}</small>
      <p>{full.title}</p><p>{full.body}</p></details>}
    </div>
  })}</details></div>)}</div></div>
  <div className="deskRail"><div className="card mutedPaper"><h2>{t('当前运行方式','Runtime')}</h2>{(w.here||w.publicDemo||w.standalone)&&<button className="link" onClick={w.settings}>{t('AI 与 Agent 设置','AI & Agent settings')}</button>}<p>{w.here?({hermes:'Hermes Agent'} as Record<string,string>)[w.config.runtime]||t('本地服务','Local server'):t('浏览器 · 无模型','Browser · no model')}</p><small>{t('会话仅本页保留，保存记录后清空。','Session lasts until reload or saving a record.')}</small>
  {w.model&&<><button className="line" onClick={async()=>{showProbe('…');try{const r=await w.call('probe',{});showProbe('JSON '+(r.json?'✓':'×')+' · Tools '+(r.tools?'✓':'×'))}catch{showProbe(t('测试失败','Test failed'))}}}>{t('测试模型能力（仅样例）','Probe with sample data')}</button><p>{probe}</p>
  <button className="line" disabled={sample==='…'} onClick={async()=>{
   check('…')
   try{
    const r=await w.call('calibrate',{})
    check(!r.available?t('分组响应无效，请检查模型及接口。','Invalid grouping response. Check model and endpoint.'):
     [t('同义','Equivalence'),t('冲突','Conflict'),t('先后变更','Changes over time'),t('计划与完成','Plan vs completion')].map((v,i)=>v+([r.same,r.clash,r.change,r.plan][i]?' ✓':' ×')).join(' · '))
   }catch{check(t('测试失败','Test failed'))}
  }}>{t('测试跨批归组（8 条虚构样例）','Test grouping (8 synthetic claims)')}</button>
  <p role="status">{sample}</p></>}
  {!w.here&&!w.practice&&<button className="line" onClick={w.manage}>{t('本地版与数据管理','Local app & data')}</button>}</div>
  <div className="card"><h3>{t('可继续跟进','To follow up')}</h3>{w.knowledge.stale.map((g:any)=><button className="cite" key={g.key} onClick={()=>{setP(g.name);select('proactive')}}>{g.name} · {t('七天未更新','Idle for 7+ days')}</button>)}<button className="link" onClick={()=>w.nav(6)}>{t('查看每日简报','Open briefing')} →</button></div></div></div></>
 }
 return <><Shell w={w}/>{w.page===0?<Home w={w}/>:<div className="studio">{w.page===1?<History w={w}/>:w.page===3&&w.result?<Report w={w}/>:w.page===4?<ProjectBook w={w} rows={rows} choices={sectionNames} p={w.group} summary={summary(w.group)}/>:w.page===9?<Progress w={w}/>:w.page===5?<Topics/>:w.page===6?<Briefing/>:w.page===2?<Documents/>:w.page===3?<Assistant/>:w.page===7?<Decisions/>:<Overview/>}</div>}</>
}
export function mount(element:HTMLElement,host:Host){
 const root=createRoot(element)
 flushSync(()=>root.render(workspace(host)))
 return root
}
