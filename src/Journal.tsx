import {EntryAI,SavedOrganisation} from './EntryAI'
import {actionLabel} from './curation'
import {FocusList,eventLabels} from './WorkMemory'
import {Language} from './Language'
import React,{useState,useRef,useEffect} from 'react'
import {createPortal} from 'react-dom'
import {createRoot} from 'react-dom/client'
type Props={w:any}
type Item=any
const Icon=({w,k}:{w:any,k:string})=><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={w.icons[k]}/></svg>
export function Shell({w}:{w:any}){
 const t=w.word,I=(k:string)=><Icon w={w} k={k}/>
 const mobile=[t('首页','Home'),t('回顾','History'),t('记录','Write'),t('项目','Projects'),t('助手','Agent')]
 const demo=w.publicDemo?t('重置示例','Reset demo'):w.practice?t('返回我的工作区','My workspace'):t('体验示例','Try demo')
 return <>
 {createPortal(<><div className="logo"><svg viewBox="0 0 40 40"><rect width="40" height="40" rx="12" fill="#105c4e"/><path d="M6 12l6 16q1 2 2 0l6-15 6 15q1 2 2 0l4-10" fill="none" stroke="#fff8e6" strokeWidth="3.1" strokeLinecap="round" strokeLinejoin="round"/><circle cx="33" cy="11" r="3.2" fill="#ffbd78"/></svg>Workstrand</div>
 {[0,6,1,8,7,5,2,3,4,9].map(n=><button key={n} className={w.page===n?'active':''} aria-current={w.page===n?'page':undefined} onClick={()=>w.nav(n)}>{I(w.keys[n])}{w.label[n]}</button>)}
 <div className="row sectionTitle"><small className="grow">{t('我的项目','My projects')}</small><button className="mini" aria-label={t('创建项目','New project')} onClick={w.createProject}>{I('plus')}</button></div>
 {w.projects.length?w.projects.map((p:string)=><button key={p} className={w.page===4&&w.group===p?'selectedProject':''} onClick={()=>w.book(p)}><span className="dot" style={{'--c':w.color(p)} as any}/><span className="truncate">{p}</span></button>):<button className="firstProject" onClick={w.createProject}>{t('创建第一个项目','Create a project')}</button>}
 <div className="grow"/><div className="sideFoot">{(w.here||w.publicDemo||w.standalone)&&<button onClick={w.settings}>{I('star')}{t('AI 与 Agent 设置','AI & Agent settings')}</button>}<button onClick={w.switchWorkspace}>{I('book')}{demo}</button>{!w.publicDemo&&<button onClick={w.manage}>{I('db')}{t('数据管理','Data')}</button>}{w.hosted&&<><a href="Workstrand-Win64.zip" download>{I('down')}Windows x64</a><a href="Workstrand.zip" download>{I('down')}{t('下载本地版','Download')}</a></>}</div></>,w.side)}
 {createPortal(<><button className="mobile" aria-label={t('菜单','Menu')} onClick={()=>w.side.classList.toggle('open')}>{I('menu')}</button><span className="desktop muted">{w.practice?t('示例空间','Demo'):t('个人空间','Workspace')}　 /　</span><b>{w.label[w.page]}</b><div className="grow"/><button className="findBtn" aria-label={t('搜索','Search')} onClick={w.search}>{I('find')}<span className="desktop">{t('搜索','Search')}</span><kbd className="desktop">Ctrl K</kbd></button><Language w={w}/><button className="themeBtn" aria-label={t('切换外观','Toggle theme')} onClick={w.toggleTheme}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 3v18a9 9 0 0 0 0-18" fill="currentColor"/></svg></button></>,w.topbar)}
 {createPortal([0,1,-1,4,3].map((n,j)=><button className={n<0?'floating':w.page===n?'picked':''} key={n} onClick={()=>n<0?w.quickNote():w.nav(n)}>{I(n<0?'plus':w.keys[n])}<span>{mobile[j]}</span></button>),w.mobile)}
 {(w.practice||w.hasDemo)&&<div className="notice bar" id="notice"><span className="grow">{w.publicDemo?t('公开演示 · 仅使用虚构数据，刷新后重置。','Public demo · Use fictional data only. Reload to reset.'):w.practice?t('示例工作区 · 修改仅本次有效','Demo · changes last for this session'):t('已排除旧版示例，可在数据管理中清除。','Old examples excluded. Remove them under Data.')}</span><button className="line" onClick={w.practice?w.switchWorkspace:w.manage}>{w.practice?demo:t('数据管理','Data')}</button></div>}
 </>
}
function Calendar({w,anchor,list,choose,small=false}:{w:any,anchor:string,list:Item[],choose:(v:string)=>void,small?:boolean}){
 const [a,b]=w.bounds(anchor,'month'),first=w.bounds(a,'week')[0]
 const size=Math.ceil(((new Date(a+'T12:00:00').getDay()+6)%7+Number(b.slice(8)))/7)*7
 const map=new Map<string,Item[]>()
 for(const x of list){if(!map.has(x.day))map.set(x.day,[]);map.get(x.day)!.push(x)}
 return <div className={'monthGrid '+(small?'compact':'')}>{Array.from({length:7},(_,i)=><small key={i}>{w.weekday(w.shift(first,i))}</small>)}{Array.from({length:size},(_,i)=>{
  const d=w.shift(first,i),notes=map.get(d)||[]
  return <button key={d} className={'dateCell '+(d<a||d>b?'outside ':'')+(d===w.today?'isToday ':'')+(d===w.day?'selectedDay ':'')+(notes.length?'hasEntries':'')} onClick={()=>choose(d)} aria-label={d+' · '+notes.length+w.word(' 条记录',' entries')}><span>{+d.slice(-2)}</span>{!!notes.length&&<>{!small&&<small>{notes.length}{w.word(' 条','')}</small>}<span className="meter">{[...new Set(notes.map(x=>x.p))].slice(0,3).map(p=><em key={p} style={{background:w.color(p)}}/>)}</span></>}</button>
 })}</div>
}
function Tags({w,x}:{w:any,x:Item}){
 const tags=new Set<string>(w.extract(x).items.filter((a:any)=>!a.done).map((a:any)=>a.k))
 return <>{x.p&&<button className="tagLink" onClick={()=>w.book(x.p)}><span className="tag" style={{'--c':w.color(x.p)} as any}>{x.p}</span></button>}{[...tags].map(k=><span key={k} className={'chip '+k}>{w.allKinds[k]}</span>)}</>
}
function Picker({w,initial,change}:{w:any,initial:string,change:(a:string,b:string,m:string)=>void}){
 const t=w.word,[anchor,set]=useState(initial.slice(0,7)+'-01'),[a,start]=useState(w.a),[b,end]=useState(w.b)
 return <div className="card journalPicker"><div className="row"><button onClick={()=>set(w.monthShift(anchor,-1))}><Icon w={w} k="left"/></button><input type="month" aria-label={t('年月','Month')} value={anchor.slice(0,7)} onChange={e=>{if(e.target.value)set(e.target.value+'-01')}}/><button onClick={()=>set(w.monthShift(anchor,1))}><Icon w={w} k="right"/></button><button className="link" onClick={()=>change(anchor,w.bounds(anchor,'month')[1],'month')}>{t('整月','Full month')}</button></div>
 <Calendar small w={w} list={w.logs} anchor={anchor} choose={d=>change(d,d,'day')}/>
 <div className="bar">{[[t('昨天','Yesterday'),'day',w.date(-1)],[t('上周','Last week'),'week',w.date(-7)],[t('上月','Last month'),'month',w.monthShift(w.today,-1)],[t('近 7 天','Last 7 days'),'range',w.date(-6)],[t('近 30 天','Last 30 days'),'range',w.date(-29)]].map(([s,m,d])=><button className="soft" key={s} onClick={()=>change(d,w.today,m)}>{s}</button>)}</div>
 <div className="bar customPeriod"><input aria-label={t('开始日期','From')} type="date" value={a} onChange={e=>start(e.target.value)}/>–<input aria-label={t('结束日期','To')} type="date" value={b} onChange={e=>end(e.target.value)}/><button className="primary" disabled={!a||!b||b<a} onClick={()=>change(a,b,'range')}>{t('查看','View')}</button></div></div>
}
function FirstEntry({w,empty}:{w:any,empty:boolean}){
 const t=w.word
 return <div className="firstEntry" role="region" aria-labelledby="firstTitle">
  <h2 id="firstTitle">{t('今天推进了什么？','What moved forward today?')}</h2>
  <p>{t('写一句就好。保存前可以核对下方识别出的项目、决定和待办。','Write one sentence. Check the project, decisions and tasks below before saving.')}</p>
  <div className="bar">
   {empty?<button className="primary" onClick={w.fillExample}>{t('填入示例','Insert example')}</button>
    :<button className="line" onClick={()=>document.getElementById('note')?.focus()}>{t('继续编辑','Continue writing')}</button>}
   <button className="link" onClick={w.switchWorkspace}>{t('体验今日关注','Try daily focus')}</button>
   <button className="link" onClick={()=>w.openFeature(7,{evolution:true,firstDecision:true},true)}>{t('看决策示例','View demo')} <span aria-hidden="true">→</span></button>
  </div>
 </div>
}
function EntryGuide({w}:Props){
 const t=w.word
 return <div className="card entryGuide memoryGuide">
  <small>{t('一句话示例','One sentence')}</small>
  <h2>{t('从记录到跟进','From note to follow-up')}</h2>
  <p>{t('今天讨论了 AI+CAD，优先推进智能审图，明天联系示例科技。','We discussed AI+CAD, we prioritized drawing review, we will call the vendor tomorrow.')}</p>
  <div className="memoryThread">
   <div><small>{t('项目','Project')}</small><b>AI+CAD</b></div>
   <div><small>{t('待核对的决定','Unverified decision')}</small><b>{t('优先推进智能审图','we prioritized drawing review')}</b></div>
   <div><small>{t('待办','Task')}</small><b>{t('明天联系示例科技','we will call the vendor tomorrow.')}</b></div>
  </div>
  <small>{t('可以修改分类，再到项目记忆里查看原文。','Correct labels at the source. Open Project memory to review the evidence.')}</small>
 </div>
}
function CandidateReview({w,x}:{w:any,x:Item}){
 const [busy,setBusy]=useState(false),[failed,setFailed]=useState(false)
 const t=w.word,c=w.extract(x).candidate
 if(!c)return null
 const decision=x.interpretation?.accepted
 async function choose(value:boolean|null){
  setBusy(true)
  try{setFailed(!await w.reviewCandidate(x,value))}catch{setFailed(true)}finally{setBusy(false)}
 }
 const name=c.mode==='promise'?t('对方承诺','Promise'):c.mode==='blocked'?t('受阻','Blocked'):t('等待反馈','Waiting')
 return <div className="actionConfirm">
  <b>{t('模型建议','Model suggestion')} · {decision===undefined?t('待核对','Needs review'):decision?t('已确认','Confirmed'):t('已忽略','Dismissed')}</b>
  <p>{c.quote}</p>
  <p>{name} · {c.actor||c.dependency} · {c.topic}{c.date&&' · '+c.date}</p>
  <div className="bar">
   {decision===undefined?<><button className="line" disabled={busy} onClick={()=>choose(true)}>{t('确认并跟踪','Confirm and track')}</button>
    <button className="link" disabled={busy} onClick={()=>choose(false)}>{t('忽略建议','Dismiss suggestion')}</button></>:
    <button className="link" disabled={busy} onClick={()=>choose(null)}>{t('撤销选择','Undo choice')}</button>}
  </div>
  {failed&&<small role="alert">{t('未保存，请检查原文和其他窗口。','Not saved. Check the source and other windows.')}</small>}
 </div>
}
export function Home({w}:Props){
 const t=w.word,{a,b,period,day,today}=w
 const invalid=w.invalidDays?.[0]
 const paused=new Set(w.invalidDays)
 const logs=invalid?w.logs.filter((x:any)=>!paused.has(x)):w.logs
 const [picker,toggle]=useState(false)
 const daily=period==='day',list=logs.filter((x:any)=>x.day>=a&&x.day<=b&&(daily||!w.periodProject||x.p===w.periodProject))
 const first=daily&&!w.practice&&!w.rows.length
 const single=daily&&!w.practice&&logs.length===1&&list.length===1
 const days=[...new Set<string>(list.map((x:any)=>x.day))]
 const scope=daily?null:w.periodWork(logs,a,b,w.periodProject,today)
 const getFacts=daily?w.extract:scope.extract
 const facts=(daily?logs:list).flatMap((x:any)=>getFacts(x).items.map((o:any,n:number)=>({...o,x,n})))
 // Keep the current backlog on past days. When planning ahead, include tasks through the selected day.
 const tasks=daily?facts.filter((o:any)=>o.k==='todo'&&!o.done&&(o.x.day<=today||o.x.day<=day)):scope.tasks,decisions=facts.filter((o:any)=>o.k==='decision')
 const weekStart=w.bounds(day,'week')[0],week=Array.from({length:7},(_,j)=>w.shift(weekStart,j))
 const I=(k:string)=><Icon w={w} k={k}/>
 const current=period==='month'?t('本月','This month'):period==='week'?t('本周','This week'):t('今天','Today')
 const [focus,setFocus]=useState(false)
 const [text,setText]=useState(w.noteDraft)
 const inProject=w.project||w.get(w.linked)?.p||w.guess(text)
 useEffect(()=>{const node=document.getElementById('note') as HTMLTextAreaElement
  const sync=()=>{if(node)setText(node.value)}
  const escape=(e:KeyboardEvent)=>{if(e.key==='Escape'&&!w.modal.open)setFocus(false)}
  node?.addEventListener('input',sync);document.addEventListener('keydown',escape)
  return ()=>{node?.removeEventListener('input',sync);document.removeEventListener('keydown',escape)}
 },[])
 useEffect(()=>{document.body.classList.toggle('writing',focus);if(focus){document.getElementById('note')?.focus();scrollTo(0,0)}return ()=>document.body.classList.remove('writing')},[focus])
 const [related,suggest]=useState<Item[]>([])
 useEffect(()=>{
  if(!text.trim()){suggest([]);return}
  const handle=setTimeout(()=>suggest(w.related(text,inProject)),260)
  return ()=>clearTimeout(handle)
 },[text,inProject])
 const stamp=(d:string)=>w.shortDate(d,{year:'numeric',month:'short',day:'numeric'})
 function taskLabel(o:any){
  const label=actionLabel({state:o.state,action:o.ready?'ready':o.flow?.mode},t('zh','en'))
  return label?' · '+label:''
 }
 const panel=(title:string,items:any[])=> <div className="card"><div className="row"><h2 className="grow">{title} <span className="count">{items.length}</span></h2>{daily&&<button className="link" onClick={()=>w.archive('','','','todo')}>{t('全部','All')}</button>}</div>
 {items.slice(0,daily?5:items.length).map(o=><div className="quickTask" key={o.x.id+o.n}>{o.k==='todo'&&daily?<label><input type="checkbox" checked={false} onChange={()=>w.taskFlip(o.x.id,o.n)}/>{o.v}{taskLabel(o)}</label>:<p>{o.v}{taskLabel(o)}{o.carry&&<small> · {t('上期转入','Carried over')}</small>}{o.when&&' → '+o.when}</p>}<button className="link" onClick={()=>w.trace(o.x.id,o.n)}>{o.x.p} · {o.x.day}</button></div>)}{!items.length&&<small>{t('暂无内容','Nothing here yet')}</small>}</div>
 return <div className="journal"><div className="row"><h1 className="grow">{t('工作日志','Work log')}</h1><div className="switcher">{['day','week','month'].map((m,i)=><button className={period===m?'chosen':''} key={m} onClick={()=>w.goPeriod(m)}>{[t('日','Day'),t('周','Week'),t('月','Month')][i]}</button>)}</div></div>
 {invalid&&<div className="card" role="status">
  <b>{t('记录日期无效，已暂停该记录的提醒。','Reminders paused for an entry with an invalid date.')}</b>
  <p>{invalid.title} · {invalid.day}</p>
  <button className="line" onClick={()=>w.edit(invalid.id)}>{t('修正日期','Correct date')}</button>
 </div>}
 <div className="row periodNav"><button className="pickDate" aria-label={t('选择日期或范围','Pick a date or range')} aria-expanded={picker} onClick={()=>toggle(!picker)}>{I('day')}{daily?stamp(day):period==='month'?w.shortDate(day,{year:'numeric',month:'long'}):stamp(a)+' – '+stamp(b)} ⌄</button><div className="grow"/><div className="row moves"><button className="line" aria-label={t('上一时段','Previous period')} onClick={()=>w.turnPeriod(-1)}>{I('left')}</button><button className="line" onClick={()=>w.goPeriod(period==='range'?'day':period,today)}>{current}</button><button aria-label={t('下一时段','Next period')} className="line" onClick={()=>w.turnPeriod(1)}>{I('right')}</button></div></div>
 {picker&&<Picker w={w} initial={day} change={(l,r,m)=>m==='range'?w.selectRange(l,r):w.goPeriod(m,l)}/>}
 <div className="deskCols"><div className="journalMain">
 {daily?<>{day===today&&!!logs.length&&<div className="bar memoryNav">
  <button className="line" onClick={()=>w.nav(6)}>{I('star')} {w.label[6]}</button>
  <button className="line" onClick={()=>w.book(inProject||(w.practice?'AI+CAD':list[0]?.p||logs[0]?.p),'memory')}>{I('book')} {t('项目记忆','Project memory')}</button>
  <button className="line focusJump" onClick={()=>document.querySelector('.attention')?.scrollIntoView({block:'start'})}>{t('今日关注','Today’s focus')} · {w.memory.active.length}</button>

 </div>}
 {first?<FirstEntry w={w} empty={!text}/>:<div className="week">{week.map(d=><button key={d} className={day===d?'primary':''} aria-label={d} onClick={()=>w.changeDate(d)}><small>{w.weekday(d)}</small><b>{+d.slice(-2)}</b>{logs.some((x:any)=>x.day===d)&&<i className="pip"/>}</button>)}</div>}
 {single&&<div className="firstLinks bar">
  <b>{t('第 1 条记录','First entry')}</b>
  <button className="link" onClick={()=>w.trace(list[0].id)}>{t('查看原文与分类','Review source and labels')}</button>
  {!!decisions.length&&<button className="link" onClick={()=>w.goDesk(7,{project:list[0].p||'*'})}>{t('查看决策','View decisions')}</button>}
  {!!tasks.length&&<button className="link" onClick={()=>w.archive('','','','todo')}>{t('查看待办','View tasks')}</button>}
 </div>}
 <div className="card compose"><div className="row paperLabel"><span className="grow">{I('edit')} {w.paperTitle()}</span>
 <select aria-label={t('记录模板','Templates')} defaultValue="" onChange={e=>{w.captureTemplate(e.target.value);e.target.value=''}}><option value="">/ {t('模板','Templates')}</option>{['meeting','choice','retro'].map((k,i)=><option key={k} value={k}>{[t('会议','Meeting'),t('决策','Decision'),t('复盘','Retro')][i]}</option>)}</select>
 <button className="focusWrite" onClick={()=>setFocus(!focus)}>{I(focus?'fold':'expand')}{focus?t('退出专注','Exit focus'):t('专注','Focus')}</button></div>
 <textarea id="note" className={first?'firstDraft':''} aria-label={t('工作记录','Work entry')} defaultValue={w.noteDraft} onInput={e=>w.write(e.currentTarget.value)} placeholder={first?[t('#网站改版','#Redesign')+' '+t('首页加载慢。','The homepage loads slowly.'),t('决定：先压缩图片。','Decision: Compress images first.'),t('待办：周五复测。','TODO: Retest Friday.')].join('\n'):t('例如，AI+CAD 优先推进智能审图，明天确认样本。','Try “AI+CAD. We prioritized drawing review. We will check samples tomorrow.”')}/>
 <EntryAI w={w} text={text}/>
 <div className="row wrap"><select aria-label={t('项目','Project')} value={w.project} onChange={e=>w.choose(e.target.value)}><option value="">＃ {t('项目','Project')}</option>{[...new Set<string>([...w.projects,w.project].filter(Boolean))].map(p=><option key={p}>{p}</option>)}<option value="!">{t('＋ 新项目','＋ New project')}</option></select>
 {first&&<small className="firstStorage">{w.here?t('本机 SQLite','Local SQLite'):t('仅此浏览器','This browser only')}</small>}<button className="soft" onClick={w.linkDoc}>{I('link')}{w.get(w.linked)?.title.slice(0,10)||t('关联 Wiki','Link Wiki')}</button><div className="grow"/><span id="saved" className="desktop muted"/><button className="primary" onClick={w.add}>{I('plus')}{first?t('保存记录','Save entry'):t('记录','Save')}</button></div></div>
 {related.map(x=><button key={x.id} className="cite" onClick={()=>w.source(x.id)}>{x.title} · {x.day}</button>)}
 <div className="bar below"><button className="link" onClick={w.help}>{I('star')}{w.autoAI?t('内网模型自动整理','Automatic extraction'):t('自动整理规则','How it works')}</button><div className="grow"/><small>Ctrl + Enter</small></div>
 {first&&<p className="firstTip">{(w.autoAI||w.config.autoWiki)?t('已开启自动整理，保存的记录可能发送到配置的模型。','Automatic processing is on. Saved notes may go to the configured model.'):t('「看决策示例」只打开临时工作区。「填入示例」会写入草稿，保存后才计入个人日志。','The demo is separate. An inserted example becomes a personal entry only when you save it.')}</p>}
 {!first&&<><div className="row title"><h2>{day===today?t('今日动态','Today'):t('当日动态','Entries')}</h2><span className="count">{list.length}</span><div className="grow"/><button className="link" onClick={()=>w.report(1)}>{t('生成日报','Daily report')}</button></div>
 {list.map((x:any)=><article key={x.id} className="entry" style={{'--c':w.color(x.p)} as any}><div className="row wrap"><time>{x.time}</time><Tags w={w} x={x}/><div className="grow"/><EditEntry w={w} x={x}/></div><h3 onClick={()=>w.trace(x.id)}>{x.title}</h3><p>{x.body}</p>
 <SavedOrganisation x={x} t={t}/>
 {x.knowledge?.summary&&<p className="welcome">{x.knowledge.summary}</p>}{x.knowledge?.candidate&&<CandidateReview w={w} x={x}/>}<div className="bar entryLinks">{x.p&&<button className="link" onClick={()=>w.book(x.p,'memory')}>{t('项目记忆','Project memory')}</button>}<button className="link" onClick={()=>w.trace(x.id)}>{t('原文与依据','Evidence')}</button><button className="link" onClick={()=>w.follow(x.id)}>{t('补充后续','Follow up')}</button>{w.get(x.link)&&<button className="link" onClick={()=>w.edit(x.link)}>{w.get(x.link).title}</button>}</div></article>)}
 {!list.length&&<div className="starter"><button className="link" onClick={()=>w.archive()}>{t('查看有记录的日期','Browse previous dates')}</button></div>}</>}</>:<>
 <div className="bar periodFilters"><select aria-label={t('筛选项目','Filter project')} value={w.periodProject} onChange={e=>w.periodFilter(e.target.value)}><option value="">{t('全部项目','All projects')}</option>{w.projects.map((p:string)=><option key={p}>{p}</option>)}</select><div className="grow"/>{!w.practice&&<button className="line" onClick={()=>w.modelDraft(false)}>{t('AI 报告','AI report')}</button>}<button className="primary" onClick={w.summarizePeriod}>{period==='week'?t('生成周报','Weekly report'):period==='month'?t('生成月报','Monthly report'):t('生成回顾','Summarize')}</button></div>
 <div className="periodStats">{[t('记录天数','Active days'),t('记录','Entries'),t('决策','Decisions'),t('待跟进','Open tasks')].map((label,j)=><div key={j}><b>{[days.length,list.length,decisions.length,tasks.length][j]}</b><small>{label}</small></div>)}</div>
 {period==='month'&&<div className="card monthPanel"><Calendar w={w} anchor={day} list={list} choose={w.changeDate}/></div>}
 <div className="agenda">{(period==='week'?week:days).map(d=><div key={d} className="agendaDay"><button className="agendaDate" onClick={()=>w.changeDate(d)}><b>{w.weekday(d)}</b><small>{w.shortDate(d)}</small></button><div className="grow wide">{list.filter((x:any)=>x.day===d).map((x:any)=><div className="agendaItem" key={x.id}><Tags w={w} x={x}/><button className="readPeriod" onClick={()=>w.trace(x.id)}>{x.time} · {x.title}</button><EditEntry w={w} x={x}/></div>)}{!days.includes(d)&&<button className="emptyDay" onClick={()=>w.changeDate(d)}>{t('补记','Add entry')}</button>}</div></div>)}</div>
 {!list.length&&<p>{t('这段时间没有记录','No entries in this period.')}</p>}</>}
 </div>
 <div className="deskRail">{first?<EntryGuide w={w}/>:<>
 {daily&&day===today&&<FocusList w={w}/>}
 {panel(t('待跟进','Open tasks'),tasks)}
 {daily?<><div className="card agent"><h2>Agent {t('助手','')}</h2><div className="ask"><textarea id="q" placeholder={t('搜索记录或向知识库提问…','Ask your workspace…')} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();w.ask()}}}/><div className="row"><small className="grow">{w.backend}</small><button className="primary" aria-label={t('提交','Ask')} onClick={w.ask}>{I('up')}</button></div></div>
 <button className="full" onClick={()=>w.report(7)}>{t('生成本周周报','Weekly report')}</button><button className="full" onClick={()=>w.report(0)}>{t('提取未完成待办','Find open tasks')}</button></div>
 <div className="card"><h2>{t('近期文档','Recent documents')}</h2>{w.rows.filter((x:any)=>x.wiki).slice(0,4).map((x:any)=><button key={x.id} className="cite" onClick={()=>w.edit(x.id)}>{x.title}</button>)}<button className="link" onClick={()=>w.nav(2)}>{t('全部文档','Documents')}</button></div></>:<>{panel(t('关键决策','Decisions'),decisions)}<button className="line" onClick={()=>w.archive(w.periodProject,a,b)}>{t('在历史中筛选','Filter history')}</button></>}
 </>}
 {w.here&&!first&&<label className="sub"><input id="ai" type="checkbox"/>{t('用配置的模型整理报告和检索结果','Use model for reports and search')}</label>}<small id="status">{w.statusText()}</small></div></div></div>
}

function EditEntry({w,x}:{w:any,x:any}){
 const label=w.word('编辑记录','Edit entry')
 return <button className="link editEntry" aria-label={label} onClick={()=>w.edit(x.id)}>{label}</button>
}
export function History({w}:Props){
 const t=w.word,[q,query]=useState(w.history),[limit,more]=useState(40),[anchor,set]=useState(w.history.month+'-01')
 const change=(patch:any)=>{const v={...q,...patch};query(v);w.historySet(v);more(40);if(v.month!==q.month)set(v.month+'-01')}
 const range=(from:string,until:string)=>change({from,until,month:(from||until||w.today).slice(0,7)})
 const list=w.filtered(),months=new Map<string,number>()
 for(const x of w.filtered(false)){if(!w.calendarDay(x.day))continue;const key=x.day.slice(0,7);months.set(key,(months.get(key)||0)+1)}
 return <><div className="deskHead"><h1 className="grow">{w.label[1]}</h1><button className="primary" onClick={w.newNote}>{t('补记','Add entry')}</button></div><div className="deskCols historyDesk"><div>
 <div className="card filters"><div className="finder"><Icon w={w} k="find"/><input aria-label={t('搜索历史','Search history')} type="search" value={q.term} placeholder={t('搜索原文、人物或关联文档…','Notes, people and documents…')} onChange={e=>change({term:e.target.value})}/></div>
 <div className="bar">{[[t('全部','All'),'',''],[t('近 7 天','7 days'),w.date(-6),w.today],[t('近 30 天','30 days'),w.date(-29),w.today],[t('本周','This week'),w.bounds(w.today,'week')[0],w.today],[t('本月','This month'),w.today.slice(0,7)+'-01',w.today]].map(([s,a,b])=><button className={q.from===a&&q.until===b?'active':''} key={s} onClick={()=>range(a,b)}>{s}</button>)}</div>
 <div className="bar"><input aria-label={t('开始日期','From')} type="date" value={q.from} onChange={e=>range(e.target.value,q.until)}/>–<input aria-label={t('结束日期','To')} type="date" value={q.until} onChange={e=>range(q.from,e.target.value)}/></div>
 <div className="bar"><select aria-label={t('筛选项目','Project')} value={q.filter} onChange={e=>change({filter:e.target.value})}><option value="">{t('全部项目','All projects')}</option><option value="__none__">{t('未分类','Unassigned')}</option>{w.projects.map((p:string)=><option key={p}>{p}</option>)}</select>
 <select aria-label={t('筛选类型','Type')} value={q.kind} onChange={e=>change({kind:e.target.value})}><option value="">{t('全部类型','All types')}</option>{['decision','todo','risk','insight'].map(k=><option value={k} key={k}>{k==='todo'?t('未完成待办','Open tasks'):w.allKinds[k]}</option>)}</select><button className="link" onClick={()=>w.archive()}>{t('重置','Reset')}</button></div></div>
 <div className="row"><small className="grow">{new Set(list.map((x:any)=>x.day)).size} {t('天','days')} · {list.length} {t('条记录','entries')}</small>{!!list.length&&<button className="link" onClick={w.recap}>{t('汇总筛选结果','Summarize results')}</button>}</div>
 {list.slice(0,limit).map((x:any,i:number)=><React.Fragment key={x.id}>{!w.calendarDay(x.day)?<button className="histday" onClick={()=>w.edit(x.id)}>{x.day} · {t('修正日期','Correct date')}</button>:x.day!==list[i-1]?.day&&<button className="histday" onClick={()=>w.changeDate(x.day)}>{x.day} · {w.weekday(x.day)}</button>}<div className="hist"><div className="bar"><time>{x.time}</time><Tags w={w} x={x}/><div className="grow"/><EditEntry w={w} x={x}/></div><button className="read" onClick={()=>w.trace(x.id)}>{x.title}</button><p>{x.knowledge?.summary||x.body}</p></div></React.Fragment>)}
 {limit<list.length&&<button className="line" onClick={()=>more(limit+40)}>{t('加载更多','Show more')}</button>}
 {!list.length&&<div className="empty">{q.until&&q.from>q.until?t('开始日期晚于结束日期','Check the date order'):t('没有符合条件的记录','No matching entries')}<button className="link" onClick={()=>w.archive()}>{t('查看全部','Show all')}</button></div>}</div>
 <div className="deskRail"><div className="card"><div className="row"><button aria-label={t('上月','Previous month')} onClick={()=>set(w.monthShift(anchor,-1))}><Icon w={w} k="left"/></button><input aria-label={t('年月','Month')} type="month" value={anchor.slice(0,7)} onChange={e=>{if(e.target.value)set(e.target.value+'-01')}}/><button aria-label={t('下月','Next month')} onClick={()=>set(w.monthShift(anchor,1))}><Icon w={w} k="right"/></button></div>
 <Calendar small w={w} anchor={anchor} list={w.filtered(false)} choose={d=>range(d,d)}/><button className="line" onClick={()=>range(anchor,w.bounds(anchor,'month')[1])}>{t('整月','Full month')}</button></div>
 <div className="card jumpMonths"><h3>{t('按月跳转','Jump to month')}</h3>{[...months].map(([m,n])=><button className="full" key={m} onClick={()=>range(m+'-01',w.bounds(m+'-01','month')[1])}>{m} · {n}</button>)}</div></div></div></>
}
export function Report({w}:Props){
 const t=w.word
 return <div className="card"><h2>{w.result.query}</h2><p className="bookText">{w.result.answer}</p><div className="bar"><button className="line" onClick={w.copyText}>{t('复制结果','Copy')}</button><button className="line" onClick={()=>w.edit(null,true,w.result.answer)}>{t('存为 Wiki','Save as Wiki')}</button><button className="link" onClick={()=>w.nav(3)}>{t('打开助手','Open assistant')}</button></div>{w.result.refs.map((id:string)=>w.get(id)&&<button key={id} className="cite" onClick={()=>w.source(id)}>{w.get(id).title}</button>)}</div>
}
function Editor({w}:Props){
 const {x,word:t,rows}=w,[title,setTitle]=useState(x.title),[body,write]=useState(x.body),[project,pick]=useState(x.p),[day,date]=useState(w.repairDay?'':x.day),[link,connect]=useState(x.link||''),[preview,show]=useState(false),[images,setImages]=useState<string[]>(x.images||[]),[busy,wait]=useState(false)
 const [newProject,nameProject]=useState('')
 const assignment=project==='!'?newProject.trim():project
 const canOrganise=w.existing&&!x.wiki
 const m=x.organised,originalTitle=title===x.title?title:title.trim()
 const revision=w.journalRevision(x,originalTitle,body)
 const [label,rename]=useState<string|undefined>()
 const [pairs,update]=useState<[string,string][]|undefined>()
 const template=label??(revision.anchored?m?.template||'':'')
 const fields:[string,string][]=pairs??Object.entries(revision.fields)
 const keys=fields.map(([k])=>k.trim())
 const invalidFields=fields.some(([k,v],i)=>!k.trim()||keys.indexOf(k.trim())!==i||!v.trim()||!revision.raw.includes(v))
 const hasMetadata=canOrganise&&(!!template.trim()||!!fields.length||!!m&&revision.anchored)
 const tooLong=hasMetadata&&revision.raw.length>14000
 const removed=canOrganise&&revision.changed?[...new Set<string>([
  ...(m?.facts||[]).map((f:any)=>f.quote).filter((q:string)=>!revision.keep(q)),
  ...(x.corrections||[]).filter((c:any)=>c.kind&&!revision.keep(c.text)).map((c:any)=>c.text),
  ...Object.keys(m?.fields||{}).filter(k=>!Object.hasOwn(revision.fields,k)),
  ...(!revision.anchored&&m?.template?[m.template]:[])])]:[]
 function changeField(i:number,j:number,value:string){
  update(fields.map(([k,v],n)=>n===i?[j===0?value:k,j===1?value:v]:[k,v]))
 }
 const invalidProject=project==='!'&&(!assignment||['!','*','__none__'].includes(assignment)||assignment.length>160||/[\u0000-\u001f\u007f]/.test(assignment))
 const area=useRef<HTMLTextAreaElement>(null),file=useRef<HTMLInputElement>(null)
 function attach(f?:File){
  if(!f)return
  if(!/^image\/(png|jpeg|webp)$/.test(f.type)||images.length>=3||f.size>524288)return alert(t('最多 3 张 PNG、JPG、WebP，每张 512 KB 以内。','Up to 3 PNG, JPG or WebP images, 512 KB each.'))
  const r=new FileReader();wait(true);r.onload=()=>setImages(old=>[...old,String(r.result)].slice(0,3));r.onloadend=()=>wait(false);r.readAsDataURL(f)
 }
 function insert(id:string){
  const ref=rows.find((y:any)=>y.id===id),el=area.current
  if(!ref||!el)return
  show(false);const tag='[['+ref.title+']]',at=el.selectionStart
  write(body.slice(0,at)+tag+body.slice(el.selectionEnd))
  requestAnimationFrame(()=>{el.focus();el.setSelectionRange(at+tag.length,at+tag.length)})
 }
 async function submit(){
  if(!title.trim()||!day||invalidProject||invalidFields||tooLong||busy)return
  wait(true)
  const metadata=hasMetadata?{template:template.trim(),fields:Object.fromEntries(fields.map(([,v],i)=>[keys[i],v])),
   edited:label!==undefined||pairs!==undefined}:undefined
  try{await w.commit({title:originalTitle,body,p:assignment,day,link,images},metadata)}finally{wait(false)}
 }
 return <><div className="row"><h2 className="grow">{w.heading}</h2><button aria-label={t('关闭','Close')} onClick={w.close}>×</button></div>
 <input id="et" placeholder={t('标题','Title')} value={title} onChange={e=>setTitle(e.target.value)}/>
 <div className="editProject">
  <label htmlFor="ep">{t('所属项目','Assigned project')}</label>
  <select id="ep" value={project} onChange={e=>pick(e.target.value)}>
   <option value="">{t('未分类','Unassigned')}</option>
   {[...new Set<string>([...w.projects,x.p].filter(Boolean))].map(p=><option key={p} value={p}>{p}</option>)}
   <option value="!">{t('＋ 新项目','＋ New project')}</option>
  </select>
  {project==='!'&&<input id="editNewProject" aria-label={t('新项目名称','New project name')} placeholder={t('新项目名称','New project name')} autoFocus maxLength={160} value={newProject} onChange={e=>nameProject(e.target.value)}/>}
 </div>
 <textarea hidden={preview} id="eb" rows={7} value={body} onChange={e=>write(e.target.value)} placeholder={t('正文','Body')} onPaste={e=>{if(e.clipboardData.files.length){e.preventDefault();attach(e.clipboardData.files[0])}}} onDragOver={e=>e.preventDefault()} onDrop={e=>{if(e.dataTransfer.files.length){e.preventDefault();attach(e.dataTransfer.files[0])}}}/>
 <div className="bar"><button className="line" onClick={()=>show(!preview)}>{preview?t('继续编辑','Edit'):t('Markdown · 预览','Markdown · Preview')}</button><input hidden ref={file} type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>{attach(e.target.files?.[0]);e.target.value=''}}/><button className="soft" onClick={()=>file.current?.click()}>{t('添加图片','Attach image')}</button>
 <select style={{maxWidth:'40%'}} aria-label={t('引用','Reference')} value="" onChange={e=>insert(e.target.value)}><option value="">{t('[[ 引用 ]]','[[ Link ]]')}</option>{rows.filter((y:any)=>y.id!==x.id).map((y:any)=><option key={y.id} value={y.id}>{y.title.slice(0,58)}</option>)}</select></div>
 {preview&&<Markdown text={body}/>}
 {canOrganise&&<details className="audit editTemplate" open={!!m}>
  <summary>{t('模板与字段','Template and fields')}</summary>
  <label>{t('模板名称','Template name')}
   <input id="entryTemplate" value={template} maxLength={48} placeholder={t('普通记录','Plain note')} onChange={e=>rename(e.target.value)}/>
  </label>
  {fields.map(([k,v],i)=><div key={i} className="bar">
   <input aria-label={t('字段名','Field name')+' '+(i+1)} maxLength={40} value={k} onChange={e=>changeField(i,0,e.target.value)}/>
   <input aria-label={t('原文片段','Source excerpt')+' '+(i+1)} maxLength={500} value={v} onChange={e=>changeField(i,1,e.target.value)}/>
   <button className="link" onClick={()=>update(fields.filter((_,n)=>i!==n))}>{t('移除','Remove')}</button>
  </div>)}
  <button className="link" disabled={fields.length>=8} onClick={()=>update([...fields,['','']])}>{t('＋ 添加字段','＋ Add field')}</button>
  {invalidFields&&<p role="alert">{t('请填写不重复的字段名，字段值须逐字摘自当前记录。','Use unique field names and copy each value from the current entry.')}</p>}
 </details>}
 {tooLong&&<p role="alert">{t('含模板的记录最多 14000 字，请分条保存。','Split entries with templates over 14,000 characters.')}</p>}
 {!!removed.length&&<p role="status">{t('原文依据已变，以下内容将移至旧版本。','Evidence changed. These items will remain in the previous version.')} {removed.join(' · ')}</p>}
 <div id="pics">{images.map((v,i)=><div key={i}><img className="localImage" src={v} alt={t('本地配图','Local image')}/><button onClick={()=>setImages(images.filter((_,j)=>i!==j))}>{t('移除图片','Remove')}</button></div>)}</div>
 {w.links.map(([name,items]:any)=>items.length>0&&<details className="audit" key={name}><summary>{name} · {items.length}</summary>{items.map((v:any)=><button className="full" key={v.id} onClick={()=>w.inspect(v.id)}>{v.day} · {v.title}</button>)}</details>)}
 {x.knowledge?.summary&&<p className="welcome">{x.knowledge.summary}</p>}
 {w.repairDay&&<p>{t('请选择正确的日期。原记录为 ','Choose a valid date. Original value was ')}{x.day}</p>}
 {(!x.wiki||w.repairDay)&&<input id="ed" type="date" value={day} onChange={e=>date(e.target.value)}/>}
 {!x.wiki&&<select id="el" value={link} onChange={e=>connect(e.target.value)}><option value="">{t('关联 Wiki','Link Wiki')}</option>{rows.filter((v:any)=>v.wiki).map((v:any)=><option key={v.id} value={v.id}>{v.title}</option>)}</select>}
 <div className="row title">{w.existing&&<button onClick={w.remove}>{t('删除','Delete')}</button>}<div className="grow"/><button id="ok" className="primary" disabled={!title.trim()||!day||invalidProject||invalidFields||tooLong||busy} onClick={submit}>{t('保存','Save')}</button></div></>
}
export function editor(el:HTMLElement,w:any){const root=createRoot(el);root.render(<Editor w={w}/>);return root}

function Markdown({text}:{text:string}){
 return <div className="mdReader">{text.split('\n').map((line,i)=>{
  const heading=/^#{1,3} /.test(line)
  const content=line.replace(/^#{1,3} /,'').replace(/^[-*] /,'• ')
  const parts=content.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((v,j)=>j%2===0?v:v.startsWith('**')?<strong key={j}>{v.slice(2,-2)}</strong>:<code key={j}>{v.slice(1,-1)}</code>)
  return heading?<h3 key={i}>{parts}</h3>:<div key={i}>{content?parts:<br/>}</div>
 })}</div>
}
let notifications:ReturnType<typeof createRoot>|undefined
export function notify(el:HTMLElement,text:string,label?:string,undo?:()=>void){
 if(!notifications)notifications=createRoot(el)
 notifications.render(text?<>{text}{undo&&<> <button className="undo" onClick={undo}>{label}</button></>}</>:null)
}
