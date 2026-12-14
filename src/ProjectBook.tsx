import {MemoryPage} from './WorkMemory'
import React,{useState} from 'react'
import {line,type Plan} from './curation'

export function ProjectBook({w,rows,p,choices,summary}:{w:any,rows:any[],p:string,choices:string[],summary:Plan}){
 const t=w.word
 const [tab,select]=useState<string>(w.bookTab||'timeline')
 const [working,wait]=useState(false),[error,fail]=useState(false)
 const show=(key:string)=>{select(key);w.rememberTab(key)}
 const name=(v:string)=>v||t('未分类','Unassigned')
 const list=rows.filter(x=>!x.wiki&&x.p===p),ids=new Map(rows.map(x=>[x.id,x]))
 const related=new Set(list.map(x=>x.link))
 const docs=rows.filter(x=>x.wiki&&(x.p===p||related.has(x.id)))
 const people=[...new Set<string>(list.flatMap(x=>w.extract(x).people))]
 const facts=list.flatMap(x=>w.extract(x).items.map((o:any,n:number)=>({x,n,...o})))
 const tasks=facts.filter(a=>a.k==='todo'&&!a.done)
 const filtered=facts.filter(a=>tab==='all'||tab===a.k)
 const {doc,changed,added,removed,conflict,next,excluded}=summary
 const link=(x:any,n?:number)=><button className="link" onClick={()=>w.trace(x.id,n)}>{x.day} · {t('原文','Source')}</button>
 const checkbox=(a:any)=><label className={'wikiCheck '+(a.done?'done':'')}><input type="checkbox" checked={!!a.done} onChange={()=>w.taskFlip(a.x.id,a.n)}/>{a.v}</label>
 async function apply(){
  wait(true);fail(false)
  try{if(await w.publishHighlights(summary))return}catch{}
  fail(true);wait(false)
 }
 const reasons:Record<string,string>={
  missing:t('来源已移除或移出项目','Source removed or moved'),
  withdrawn:t('原决策已撤回','Decision withdrawn'),stale:t('依据已失效','Evidence outdated'),
  edited:t('原文已更新','Source revised'),completed:t('待办已完成','Task completed'),
  review:t('核对状态变化','Review changed'),classification:t('分类或提取结果变化','Classification or extraction changed')
 }
 function changes(items:Plan['added'],remove:boolean){
  return items.map((e,i)=><div className={'revisionLine '+(remove?'minus':'plus')} key={i}>
   <span aria-hidden="true">{remove?'−':'+'}</span><div><b>{w.allKinds[e.kind]}{remove?' · '+reasons[summary.reasons[i]]:e.kind==='decision'?' · '+(e.verified?t('已核对','Verified'):t('待核对','Unverified')):''}</b>
   <p>{e.quote}</p><small>{e.day} · #{e.id} v{e.version}</small>
   {ids.has(e.id)&&<button className="link" onClick={()=>w.source(e.id)}>{t('当前原文','Current source')}</button>}</div></div>)
 }
 const maint=<article className="card">
  <div className="row wrap"><h2 className="grow">{doc?doc.title:t('生成项目要点','Create project highlights')}</h2>
  {doc&&<button className="line" onClick={()=>w.source(doc.id)}>{t('打开 Wiki','Open Wiki')}</button>}</div>
  {conflict?<p role="alert">{t('自动整理区域已被编辑、项目已变更或存在多份要点文档。已停止写入。请先查看现有文档，保留手写内容。','The managed section changed, moved or has duplicates. Writing is paused to protect your edits. Check the Wiki first.')}</p>:<>
  <p className="sub">{t('本地规则汇总当前项目的决策、未完成待办、风险记录和经验。待核对的决定单独标明。','Local rules collect decisions, open tasks, risk mentions and lessons. Unverified decisions are labeled.')}</p>
  {!!excluded&&<p className="sub">{t('已略过完成、撤回、失效或缺少原文的条目','Excluded completed, withdrawn, stale or unquoted items')} · {excluded}</p>}
  {changed?<><div className="bar changeSummary"><b>{t('新增','Add')} {added.length}</b><b>{t('移出','Remove')} {removed.length}</b><span>{doc?t('仅更新要点区域，保留区外文字和历史版本。','Only highlights change. Other text and history are kept.'):t('新建一份 Wiki 文档，原始记录不变。','Creates one Wiki document. Source notes stay intact.')}</span></div>
    {changes(removed,true)}{changes(added,false)}
    <details className="audit"><summary>{t('预览写入后的完整文档','Preview the full document')}</summary><pre className="exampleLines">{summary.body}</pre></details>
    <button disabled={working} className="primary" onClick={apply}>{doc?t('应用到 Wiki','Update Wiki'):t('创建 Wiki 要点','Create Wiki highlights')}</button>
    {error&&<p role="alert">{t('保存未成功。请刷新后重新核对。','Could not save. Reload and review again.')}</p>}
   </>:doc?<><p role="status">{t('已与当前记录同步','Up to date')} · {next.entries.length}</p>
    {next.entries.map((e,i)=><div key={i} className="audit"><p>{line(e,next.lang).slice(2)}</p><button className="link" onClick={()=>w.trace(e.id)}>{t('查看原文','View source')}</button></div>)}</>:<p>{t('还没有可整理的要点。可以在记录里写「决定：」或「经验：」。','No highlights yet. Add a decision or lesson to an entry.')}</p>}
  </>}
  {doc&&!!doc.versions?.length&&<details className="audit"><summary>{t('查看文档旧版','Previous versions')} · {doc.versions.length}</summary>
  {doc.versions.map((v:any,i:number)=><details className="audit" key={i}><summary>v{i+1} · {v.day??(typeof v.legacyDay==='string'?v.legacyDay:'')} · {v.title}</summary><pre className="exampleLines">{v.body}</pre></details>)}</details>}
 </article>
 if(!choices.length)return <div className="starter"><h1>{t('项目知识','Project knowledge')}</h1><p>{t('新建一条工作记录，或先用示例了解项目时间线。','Start with a work entry or explore the sample timeline.')}</p><button className="primary" onClick={w.quickNote}>{t('写记录','New entry')}</button> <button onClick={w.switchWorkspace}>{t('体验示例','Try demo')}</button></div>
 return <><div className="deskHead"><div className="grow"><h1>{t('项目知识','Project knowledge')}</h1><div className="sub">{list.length?list.at(-1).day+' — '+list[0].day:t('暂无日志','No journal entries')}</div></div>
  <select aria-label={t('选择项目','Choose project')} value={p} onChange={e=>w.book(e.target.value,tab)}>{choices.map(v=><option value={v} key={v}>{name(v)}</option>)}</select>
  <button className="line" onClick={w.exportBook}>{t('导出','Export')}</button><button className="primary" onClick={w.newNote}>{t('补充记录','Add entry')}</button></div>
  <div className="deskCols bookDesk"><div>
  <div className="card mutedPaper"><div className="row wrap"><h2 className="grow">{name(p)}</h2><button className="link" onClick={()=>w.projectHistory('')}>{t('查看历史','History')}</button></div>
  <div className="bar">{[['timeline',list.length],['decision',facts.filter(a=>a.k==='decision').length],['todo',tasks.length],['risk',facts.filter(a=>a.k==='risk').length]].map(([k,v])=><button className="line" key={k} onClick={()=>show(String(k))}>{k==='todo'?t('待办中','Open tasks'):k==='timeline'?t('记录','Entries'):w.allKinds[k]} · {v}</button>)}</div></div>
  <div className="bar signalFilters"><button className={tab==='memory'?'active':'line'} aria-pressed={tab==='memory'} onClick={()=>show('memory')}>{t('项目记忆','Project memory')}</button><button aria-pressed={tab==='maintain'} className={tab==='maintain'?'active':'line'} onClick={()=>show('maintain')}>{t('维护 Wiki','Maintain Wiki')}{changed?' · '+(conflict?t('需检查','Check'):added.length+removed.length):''}</button>
  {Object.keys(w.allKinds).map(k=><button key={k} aria-pressed={tab===k} className={tab===k?'active':''} onClick={()=>show(k)}>{w.allKinds[k]}</button>)}</div>
  {tab==='memory'?<MemoryPage w={w} p={p}/>:tab==='maintain'?<>{maint}<Revision w={w} docs={docs.filter(x=>p&&x.p===p&&!x.curated)} entries={next.entries}/></>:['timeline','progress'].includes(tab)?<>
   {!list.length&&<p>{t('该项目暂无记录。','No records in this project.')}</p>}
   {list.map(x=><article className="card" key={x.id}><div className="bar"><small>{x.day} · {x.time}</small>{ids.has(x.parent)&&<button className="link" onClick={()=>w.source(x.parent)}>{t('接续','Follows')} · {ids.get(x.parent).title}</button>}</div>
   <h3>{x.title}</h3><p className="bookText">{tab==='progress'?w.extract(x).summary:x.knowledge?.summary||x.body}</p><div className="bar">{link(x)}<button className="line" onClick={()=>w.follow(x.id)}>{t('补充后续','Follow up')}</button></div></article>)}</>:<>
   {!filtered.length&&<button className="line" onClick={()=>show('progress')}>{t('暂无相应条目，查看项目进展','No items. See progress')}</button>}
   {filtered.map(a=><article key={a.x.id+'-'+a.n} className="card"><div className="row wrap"><small className="grow">{w.allKinds[a.k]}</small>{a.k==='decision'&&<button className="line" onClick={()=>w.decisionForm(a.x.id,a.n)}>{w.decisionLabel(w.decisionStatus(a.x,a.v))}</button>}{link(a.x,a.n)}</div>
   {a.k==='todo'?checkbox(a):<p>{a.v}</p>}</article>)}</>}
  </div><div className="deskRail">
  <div className="card"><h2>{t('项目待办','Open tasks')} · {tasks.length}</h2>{tasks.slice(0,4).map(a=><div className="audit" key={a.x.id+a.n}>{checkbox(a)}{link(a.x,a.n)}</div>)}
  <div className="bar"><button className="link" onClick={()=>w.goDesk(8,{project:p})}>{t('项目总览','Overview')}</button><button className="link" onClick={()=>w.goDesk(7,{project:p})}>{t('决策中心','Decisions')}</button></div></div>
  <div className="card"><h2>{t('相关人员','People')}</h2><div className="bar">{people.length?people.map(v=><button className="soft" key={v} onClick={()=>w.projectHistory(v)}>@{v}</button>):t('使用 @姓名 标记参与人。','Mention people with @name.')}</div></div>
  <div className="card"><h2>{t('关联文档','Related documents')}</h2>{docs.map(x=><button className="cite" key={x.id} onClick={()=>w.source(x.id)}>{x.title}</button>)}<button className="link" onClick={()=>w.newDocument(p)}>{t('新建文档','New document')}</button></div>
  </div></div></>
}

function Revision({w,docs,entries}:{w:any,docs:any[],entries:Plan['added']}){
 const t=w.word
 const [id,select]=useState(docs[0]?.id),[pos,pick]=useState(0),[busy,wait]=useState(false)
 const [proposal,show]=useState<any>(),[message,tell]=useState('')
 const doc=docs.find(x=>x.id===id)
 if(!doc)return null
 const lines=doc.body.split('\n'),options=lines.map((s:string,i:number)=>({s,i})).filter(({s}:any)=>s.trim()&&s.length<=1800&&!s.trimStart().startsWith('#'))
 const clips=entries.filter(x=>x.quote.length<=300).slice(0,12)
 const index=options[pos]?.i
 const paragraph=lines[index]
 const previous=doc.suggestion
 function reset(){show(null);tell('')}
 async function suggest(){
  wait(true);reset()
  try{
   const result=await w.call('wiki-revision',{rev:w.rev,doc:id,paragraph,clips:clips.map(({id,version,quote})=>({id,version,quote})),lang:w.language.output('report')})
   if(result.proposal)show(result.proposal)
   else tell(t('本次没有通过引用检查的修改建议。','No proposed change passed citation checks.'))
  }catch{tell(t('请求失败或材料已变化。请刷新后重试。','Request failed or material changed. Reload and retry.'))}finally{wait(false)}
 }
 async function apply(){
  wait(true)
  try{if(await w.applyRevision(doc,index,paragraph,proposal))return}catch{}
  wait(false);tell(t('保存失败，请刷新后重新核对。','Save failed. Reload and review again.'))
 }
 return <article className="card"><h2>{t('修订手写 Wiki','Revise a written Wiki')}</h2>
 <select disabled={busy} value={id} aria-label={t('选择文档','Document')} onChange={e=>{select(e.target.value);pick(0);reset()}}>{docs.map(x=><option key={x.id} value={x.id}>{x.title}</option>)}</select>
 {previous&&typeof previous.before==='string'&&typeof previous.text==='string'&&<details className="audit"><summary>{t('上次采纳的修改','Last accepted edit')}</summary><p>− {previous.before}</p><p>＋ {previous.text}</p>{Array.isArray(previous.refs)&&previous.refs.map((r:any,i:number)=><p key={i}>{String(r?.quote)} · #{String(r?.id)} v{String(r?.version)}</p>)}</details>}
 {!w.model?<p>{t('连接内网模型后，可逐段预览并采纳修改。','Connect a model in the local app to review edits paragraph by paragraph.')}</p>:!options.length||!clips.length?<p>{t('需要一段正文和同一项目的要点。','Add a paragraph and highlights in this project.')}</p>:<>
 <select disabled={busy} style={{maxWidth:'100%'}} aria-label={t('选择段落','Paragraph')} value={pos} onChange={e=>{pick(+e.target.value);reset()}}>{options.map(({s,i}:any,n:number)=><option key={i} value={n}>{i+1} · {s.slice(0,60)}</option>)}</select>
 <p>{paragraph}</p>
 <details className="audit"><summary>{t('将发送选中段落与以下要点、日期','Send this paragraph with these excerpts and dates')} · {clips.length}</summary>{clips.map((c,i)=><p key={i}>{c.day} · {c.quote}</p>)}</details>
 <button disabled={busy} className="line" onClick={suggest}>{busy?t('处理中…','Working…'):t('发送并生成修改建议','Send and suggest changes')}</button>
 {proposal&&<><p className="quote">＋ {proposal.text}</p><small>{t('请核对原句是否支持修改。仅替换选中段落，旧版保留。','Check that the quotes support this edit. Only the selected paragraph changes. History is preserved.')}</small>
 {proposal.refs.map((r:any,i:number)=><button key={i} className="cite" onClick={()=>w.source(r.id)}>{r.quote} · #{r.id} v{r.version}</button>)}<button disabled={busy} className="primary" onClick={apply}>{t('采纳并保存新版本','Accept and save revision')}</button> <button disabled={busy} onClick={reset}>{t('放弃','Discard')}</button></>}
 {message&&<p role="status">{message}</p>}</>}</article>
}
