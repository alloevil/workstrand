import React, {useEffect,useRef,useState} from 'react'

type Props = {w:any}

function Evidence({w,source}:{w:any,source:any}){
 const t=w.word
 return <button className="memoryEvidence" onClick={()=>w.trace(source.x.id,source.n)}>
  {source.origin==='model'&&<span className="chip insight">{t('AI 建议','AI suggestion')}</span>}
  {source.x.day} · v{source.version} ↗
 </button>
}

function Schedule({w,alert,condition=false}:{w:any,alert:any,condition?:boolean}){
 const t=w.word
 const [open,toggle]=useState(false),[when,set]=useState('')
 return <>
  <button className="link" aria-expanded={open} onClick={()=>toggle(!open)}>{condition?t('安排核对','Schedule review'):t('选日期','Pick date')}</button>
  {open&&<div className="bar scheduleReview">
   <input aria-label={t('提醒日期','Reminder date')} type="date" min={w.date(1)} value={when} onChange={e=>set(e.target.value)}/>
   <button className="line" disabled={!when||when<=w.today} onClick={()=>w.reminder(alert,when)}>{t('设置提醒','Set reminder')}</button>
  </div>}
 </>
}

function Brief({w}:Props){
 const t=w.word,b=w.memory.brief
 if(!b.changes.length&&!b.inspection&&!b.waiting&&!b.blocked&&!b.ready)return null
 return <div className="dayBrief">
  <div className="bar"><b>{t('行动简报','Action brief')}</b>
   <small>{w.today}</small></div>
  <div className="briefMetrics">
   {[[t('等反馈','Awaiting'),b.waiting],[t('受阻','Blocked'),b.blocked],[t('待确认恢复','Check readiness'),b.ready]].map(([label,n])=>
    <div key={label}><strong>{n}</strong><small>{label}</small></div>)}
  </div>
  {!!b.inspection&&<p>{t('待验收','Awaiting acceptance')} · {b.inspection}</p>}
  {!!b.changes.length&&<details><summary>{t('昨天以来的变更','Changes since yesterday')} · {b.changes.length}</summary>
   {b.changes.map(({event:e,day}:any,i:number)=>{
    const s=e.status==='activated'?e.target:e.source
    return <div key={i} className="briefEntry">
     <small>{day} · {s.x.p} · {e.status==='activated'?t('已建待办','Task created'):eventLabels(t)[e.type]}</small>
     <p>{s.v}</p><Evidence w={w} source={s}/>
    </div>
   })}
  </details>}
 </div>
}

function ActionLog({w,item}:Props&{item:any}){
 const t=w.word
 const [choice,choose]=useState<string[]>([]),[failed,fail]=useState(false),[busy,wait]=useState(false)
 const {topic,actor}=item.flow
 const options=item.phase==='received'?[
  ['accepted',t('验收通过','Accept delivery'),t('已验收通过'+actor+'的'+topic,'Accepted '+topic+' from '+actor+'.')],
  ['rejected',t('退回重交','Request revision'),t('已退回'+actor+'的'+topic,'Rejected '+topic+' from '+actor+'.')]
 ]:actor?[
  ['followed',t('记录已催办','Log follow-up'),t('已催办'+actor+'的'+topic,'Followed up with '+actor+' about '+topic+'.')],
  ['received',t('记录已收到','Log receipt'),t('已收到'+actor+'的'+topic,'Received '+topic+' from '+actor+'.')]
 ]:[['resumed',t('记录已恢复','Log resumption'),t(topic+'已恢复推进',topic+' resumed.')]]
 async function record(){
  wait(true)
  try{
   if(await w.recordAction(item,choice[0],choice[2])){choose([]);return}
   fail(true)
  }catch{fail(true)}finally{wait(false)}
 }
 if(!choice.length)return <div className="bar">{options.map(row=>
  <button key={row[0]} className="line" onClick={()=>{choose(row);fail(false)}}>{row[1]}</button>)}</div>
 return <div className="actionConfirm">
  <p>{choice[2]}</p>
  <small>{t('仅记录已经发生的事，不发送消息。','Log only what happened. No message will be sent.')}</small>
  {(w.autoAI||w.config.autoWiki)&&<p>{t('保存的记录可能发送到已配置的模型。','Saving may send the entry to the configured model.')}</p>}
  <div className="bar">
   <button className="primary" disabled={busy} onClick={record}>{t('确认记录','Confirm entry')}</button>
   <button className="link" disabled={busy} onClick={()=>choose([])}>{t('取消','Cancel')}</button>
  </div>
  {failed&&<p role="alert">{t('未保存，请核对原文、日期或其他窗口的更改。','Not saved. Check source, time and other window edits.')}</p>}
 </div>
}

function focusLabels(t:any):Record<string,string>{
 return {
  schedule:t('核对排期','Check dates'),stalled:t('核对项目进展','Check project activity'),
  today:t('今天到期','Due today'),overdue:t('已过期 · 待核对','Past due'),
  owner:t('负责人有重叠','Overlapping owners'),priority:t('优先级可能有变','Priority may have changed'),
  stale:t('决策依据已变','Evidence changed'),review:t('原决定已撤回','Decision withdrawn'),
  inspect:t('待验收','Awaiting acceptance'),unmatched:t('改期未关联','Unlinked schedule change'),
  chase:t('核对对方反馈','Check for a reply'),expect:t('明天应收到','Expected tomorrow'),
  blocked:t('检查阻塞原因','Check the blocker'),resume:t('核对是否可以恢复','Check readiness'),
  quiet:t('这项工作七天未更新','No task update for 7+ days'),risk:t('近期风险','Recent risk'),
  week:t('本周起待跟进','Weekly follow-up'),tomorrow:t('明天到期','Due tomorrow'),
  conditional:t('核对条件','Check condition'),unverified:t('消息待核实','Unverified report'),
  ambiguous:t('需要确认关联','Review link'),conflict:t('事件冲突','Conflicting updates'),
  staleLink:t('事件关联失效','Outdated event link'),invalid:t('日期无效','Invalid date')
 }
}

function Rationale({w,alert:a}:Props&{alert:any}){
 const t=w.word,i=a.insight
 const hints:string[]=[]
 if(i?.prerequisites?.length)hints.push(t('核对前置任务','Check prerequisites'))
 if(i?.paths.length)hints.push(t('影响 '+i.paths.length+' 项','Affects '+i.paths.length+' downstream'))
 if(i?.inversion)hints.push(t('下游先到期','Downstream due first'))
 if(i?.slips.length>=2)hints.push(t('已推迟 '+i.slips.length+' 次',i.slips.length+' postponements'))
 if(i?.idle)hints.push(t('项目 '+i.idle.days+' 天未记录进展',i.idle.days+' days without recorded progress'))
 if(a.useful!=null)hints.push(a.useful?t('你标记为有帮助','Marked helpful'):t('你标记为没帮助','Marked unhelpful'))
 if(!hints.length)return null
 function quote(r:any){
  return <div className="priorityQuote">{r.v} <Evidence w={w} source={r}/></div>
 }
 const edges=new Set<any>()
 for(const path of i?.paths||[])for(const edge of path.edges)edges.add(edge)
 return <details className="priorityProof">
  <summary>{hints.join(' · ')}</summary>
  {!!i?.prerequisites?.length&&<>
   <b>{t('前置任务尚未标记完成','Prerequisites not marked complete')}</b>
   {i.prerequisites.map(({relation,task}:any,n:number)=><div className="prerequisite" key={n}>
    {quote(relation)}{quote(task)}
   </div>)}
   {i.morePrerequisites&&<small>{t('仅显示前三项。','Showing the first 3 only.')}</small>}
  </>}
  {i?.inversion&&<>
   <b>{t('核对排期','Check dates')}</b>
   <div>{t('上游预计 ','Upstream due ')}{a.source.when}{t('，下游截止 ',' · Downstream due ')}{i.inversion.when}</div>
   {quote(i.inversion)}{i.inversion.update&&quote(i.inversion.update)}
  </>}
  {!!edges.size&&<>
   <b>{t('可能受影响的工作','Potential impact')}</b>
   <div>{i.paths.map((p:any)=>p.name).join(t('、',', '))}</div>
   {i.limited&&<small>{t('仅显示前四层、最多 32 项。','Limited to four levels and 32 items.')}</small>}
   {Array.from(edges).map((r:any,n:number)=><div key={n}>{quote(r)}</div>)}
  </>}
  {i?.slips.length>=2&&<>
   <b>{t('建议重新确认交付时间','Reconfirm delivery dates')}</b>
   {i.slips.map((e:any,n:number)=><div key={n}>{e.before} → {e.when}{quote(e.source)}</div>)}
  </>}
  {i?.idle&&<>
   <b>{t('核对项目进展','Check project activity')}</b>
   <div>{t('自 '+i.idle.since+' 以来未记录开工、恢复、收件或完成。','No start, resumption, receipt or completion recorded since '+i.idle.since+'.')}</div>
   {quote(i.idle.evidence)}
  </>}
  {a.useful!=null&&<div>{t('反馈只调整这条提醒的排序。','Feedback adjusts only this reminder’s position.')}</div>}
 </details>
}

export function FocusList({w}:Props){
 const t=w.word
 const [all,expand]=useState(false)
 const {active,hidden,top}=w.memory
 const names=focusLabels(t)
 function card(a:any,held=false){
  const s=a.source, x=s.x, other=a.related
  const task=['today','tomorrow','overdue','quiet','week','review','schedule','stalled'].includes(a.type)
  return <article className="attentionItem" key={a.id}>
   <div className="bar"><strong>{names[a.type]}</strong>
    {a.when&&a.type!=='quiet'&&<small>{a.when}</small>}
    <button className="memoryProject" onClick={()=>w.book(x.p,'memory')}>{x.p||t('未分类','Unassigned')} ↗</button>
   </div>
   <p>{s.v}</p><Evidence w={w} source={s}/>
   {!held&&<Rationale w={w} alert={a}/>}
   {s.flow&&<p className="actionReason">{s.phase==='received'?t('已收件，请核对版本和内容再验收。','Check the version and contents before accepting.'):
    s.phase==='rejected'?t('等待对方重新交付。','Waiting for a replacement.'):s.flow.actor?
    (s.followed?t('上次催办 ','Last follow-up ')+s.followed+' · ':'')+
    (s.when&&s.when<w.today?t('已过约定日期，尚无收件记录。','Past the promised date. No receipt recorded.'):
      s.when?t('核对是否收到交付物。','Check whether it arrived.'):t('尚无收件记录，建议确认进展。','No receipt recorded. Check progress.')):
    s.ready?t('发现依赖补齐记录，请核对后再恢复。','A matching update was found. Verify before resuming.'):
    t('待补齐 ','Waiting on ')+s.flow.dependency}</p>}
   {other&&<div className="memoryCompare"><small>{t('对照记录','Compare')}</small>
    <p>{other.v}</p><Evidence w={w} source={other}/></div>}
   {held?<div className="bar"><small>{a.until==='dismissed'?t('已忽略','Dismissed'):t('下次提醒 ','Returns ')+a.until}</small>
    <button className="link" onClick={()=>w.reminder(a,'',true)}>{t('恢复提醒','Restore')}</button></div>:
    <div className="bar attentionActions">
     {s.flow?<ActionLog w={w} item={s}/>:a.event?<button className="line" onClick={()=>w.reviewEvent(s)}>{t('核对事件','Review event')}</button>:task?<button className="line" onClick={()=>w.taskFlip(x.id,s.n)}>{t('完成','Done')}</button>:
      ['priority','stale'].includes(a.type)?<button className="line" onClick={()=>w.decisionForm(x.id,s.n)}>{t('核对','Review')}</button>:
       <button className="line" onClick={()=>w.follow(x.id)}>{t('跟进','Follow up')}</button>}
     <button className="link" onClick={()=>w.reminder(a,w.date(1))}>{t('明天提醒','Tomorrow')}</button>
     <Schedule w={w} alert={a}/>
     <button className="link" onClick={()=>w.reminder(a,'dismissed')}>{t('忽略','Dismiss')}</button>
    </div>}
   {!held&&<div className="bar memoryRating">
    <small>{t('这条提醒有帮助吗？','Helpful?')}</small>
    {[true,false].map(value=><button key={String(value)} aria-pressed={a.useful===value}
     onClick={()=>w.rateReminder(a,value)}>{value?t('有','Yes'):t('没有','No')}</button>)}
   </div>}
  </article>
 }
 return <div className="card attention" aria-label={t('今日关注','Today’s focus')}>
  <div className="row"><h2 className="grow">{t('今日关注','Today’s focus')}</h2><span className="count">{active.length}</span></div>
  <Brief w={w}/>
  {!!active.length&&<details className="focusRules"><summary>{t('如何排序？','How is this ranked?')}</summary>
   {t('综合期限、下游影响、交付承诺、阻塞或延期、你的反馈和项目进展。前四条尽量保留今天到期、待催办或验收、事件冲突各一条。点击提示可核对原文。','Ranked by timing, downstream impact, commitments, blockers or delays, feedback and project activity. The first four reserve space for a task due today, a delivery to check and a conflict when present. Expand hints to inspect sources.')}
  </details>}
  {!active.length&&<p className="sub">{t('目前没有需要核对的提醒。','Nothing needs review right now.')}</p>}
  {(all?active:top).map((a:any)=>card(a))}
  {active.length>top.length&&<button className="link" onClick={()=>expand(!all)}>{all?t('收起','Show less'):t('查看全部','Show all')+' · '+active.length}</button>}
  {!!hidden.length&&<details><summary>{t('稍后与已忽略','Set aside')} · {hidden.length}</summary>
   {hidden.map((a:any)=>card(a,true))}</details>}
 </div>
}

export const eventLabels=(t:any):Record<string,string>=>({
 started:t('进行中','In progress'),missing:t('依赖仍缺失','Still missing'),
 accepted:t('验收通过','Accepted'),rejected:t('退回重交','Returned for revision'),
 supplied:t('依赖更新','Dependency update'),followed:t('已催办','Followed up'),received:t('已收到','Received'),resumed:t('已恢复推进','Work resumed'),
 corrected:t('已更正完成状态','Completion retracted'),returned:t('已退回，期限待定','Returned for revision'),
 checked:t('手动完成','Checked'),unchecked:t('撤销勾选','Unchecked'),
 rescheduled:t('调整期限','Rescheduled'),resolved:t('风险解除','Risk resolved'),
 completed:t('任务完成','Task completed'),cancelled:t('任务取消','Task cancelled'),
 reopened:t('重新开启','Task reopened'),unverified:t('消息待核实','Unverified report'),conditional:t('等待条件','Waiting for a condition')
})
function EventHistory({w,events}:{w:any,events:any[]}){
 const t=w.word, labels=eventLabels(t)
 const states:Record<string,string>={
  suggested:t('依赖可能已补齐，等待核对','Dependency may be ready. Check first.'),
  manual:t('手动操作','Manual action'),
  activated:t('已转为待办','Task created'),
  stale:t('原记录已变更，请重新关联','Source changed. Relink to continue.'),
  conflict:t('同时出现冲突，请忽略有误的事件','Conflicting updates. Ignore the incorrect event.'),
  applied:t('已应用','Applied'),ambiguous:t('关联待核对','Review link'),
  unmatched:t('未找到对应记录','No matching entry'),blocked:t('保留已有状态','Existing state retained'),
  invalid:t('日期无效','Invalid date'),ignored:t('已忽略','Ignored'),waiting:t('未更新状态','No state change')
 }
 const reasons:Record<string,string>={
  reported:t('转述','Reported'),speculative:t('推测','Speculation'),denied:t('否定','Denial'),
  planned:t('计划','Plan'),verification:t('需要核实','Needs verification'),context:t('上下文待核对','Check context')
 }
 const focus=w.args.reviewSource
 const selected=events.find(e=>e.source.x.id===focus?.x.id&&e.source.v===focus?.v)
 const [review,setReview]=useState(false)
 const visible=review?events.filter(e=>['conflict','ambiguous','stale','waiting','invalid'].includes(e.status)||(e.status==='unmatched'&&e.type==='rescheduled')):events
 const ordered=selected&&visible.includes(selected)?[selected,...visible.filter(e=>e!==selected)]:visible
 const active=useRef<HTMLDivElement>(null)
 useEffect(()=>{if(selected)active.current?.focus()},[selected])
 if(!events.length)return null
 function card(e:any){
  const {source,target}=e
  const alert=w.memory.projects.get(source.x.p)?.reviewAlerts.get(e)
  return <div className="memoryFact" ref={e===selected?active:undefined} tabIndex={-1} key={JSON.stringify([source.x.id,source.v,e.at])}>
   <div className="bar"><b>{labels[e.status==='suggested'&&e.type!=='missing'?'supplied':e.type]}</b>{e.day&&<small>{e.day}</small>}<small>{e.reason&&reasons[e.reason]+' · '}{e.type==='missing'&&e.status==='suggested'?t('保持受阻','Still blocked'):states[e.status]}</small></div>
   <p>{source.v}</p><Evidence w={w} source={source}/>
   {e.workId&&<small>{t('工作项','Item')} · {e.workId.split(':')[0].slice(-6)+'/'+e.workId.slice(-8)}</small>}
   {target&&<div className="memoryCompare">
    <small>{e.status==='activated'?t('新待办','New task'):t('关联原文','Linked entry')}</small><p>{target.v}</p><Evidence w={w} source={target}/>
   </div>}
   {e.type==='reopened'&&e.status==='applied'&&<small>{t('重开时已清除旧期限','Previous deadline cleared on reopening')}</small>}
   {e.when&&<p>{e.before&&e.before+' → '}{e.when}</p>}
   {e.daysEarly!==undefined&&<small>{e.daysEarly>0?t('提前 '+e.daysEarly+' 天完成',e.daysEarly+(e.daysEarly===1?' day':' days')+' early'):
    e.daysEarly===0?t('按期完成','On time'):t('晚 '+(-e.daysEarly)+' 天完成',(-e.daysEarly)+(e.daysEarly===-1?' day':' days')+' late')}</small>}
   {!!e.options?.length&&<p className="sub">{t('尚未变更。请核对原文并选择具体事项。','No change yet. Compare the sources and choose a work item.')}</p>}
   {e.options?.map((s:any)=><div key={JSON.stringify([s.x.id,s.v])} className="memoryCompare">
    <p>{s.v}</p><Evidence w={w} source={s}/>
    <button className="line" onClick={()=>w.linkEvent(e,s)}>{t('确认关联','Confirm link')}</button>
   </div>)}
   {e.explicit&&<button className="link" onClick={()=>w.linkEvent(e,null)}>{t('解除人工关联','Clear manual link')}</button>}
   {e.type==='conditional'&&e.status==='waiting'&&source.x.p&&<Condition w={w} event={e} alert={alert}/>}
   {e.status==='waiting'&&e.type==='unverified'&&<p className="sub">{t('请查证后另记明确结果。忽略这条消息不会改变任务状态。','Verify first, then record the outcome in a new entry. Ignoring this report leaves the task unchanged.')}</p>}
   {['waiting','stale','invalid','ambiguous','unmatched'].includes(e.status)&&<button className="link" onClick={()=>w.edit(source.x.id)}>{t('编辑原文','Edit source')}</button>}
   {['applied','ignored','conflict','waiting','ambiguous','invalid','stale','suggested','unmatched'].includes(e.status)&&<button className="link" onClick={()=>w.toggleEvent(e)}>
    {e.status==='ignored'?t('恢复事件','Restore event'):t('忽略事件','Ignore event')}
   </button>}
  </div>
 }
 return <article className="card eventHistory">
  <h2>{t('事件记录','Event history')} <span className="count">{events.length}</span></h2>
  <p className="sub">{t('仅在项目内唯一匹配时更新状态。忽略事件可重新计算，不改原文。','Only unique project matches change state. Ignore an event to recalculate without editing the entry.')}</p>
  <button className="line" aria-pressed={review} onClick={()=>setReview(!review)}>{review?t('全部事件','All events'):t('只看待核对','Needs review')}</button>
  {ordered.slice(0,4).map(card)}
  {!ordered.length&&<p>{t('没有待核对事件。','No events to review.')}</p>}
  {ordered.length>4&&<details><summary>{t('更多','More')} · {ordered.length-4}</summary>{ordered.slice(4).map(card)}</details>}
 </article>
}

function Condition({w,event,alert}:{w:any,event:any,alert:any}){
 const t=w.word
 const [open,show]=useState(false),[action,write]=useState(''),[when,set]=useState('')
 const [error,fail]=useState(false),[busy,wait]=useState(false)
 async function submit(){
  wait(true)
  if(!await w.activate(event,action,when)){wait(false);fail(true)}
 }
 return <div className="condition">
  <div className="bar">
   <button className="line" aria-expanded={open} onClick={()=>show(!open)}>{t('条件已满足','Condition met')}</button>
   {!!alert&&<Schedule w={w} alert={alert} condition/>}
   {alert?.until&&alert.until!=='dismissed'&&<>
    <small>{t('核对日期 ','Review on ')}{alert.until}</small>
    <button className="link" onClick={()=>w.reminder(alert,'')}>{t('取消提醒','Cancel reminder')}</button>
   </>}
  </div>
  {open&&<div className="gateForm">
   <label>{t('填写一项明确动作，不含日期','One action without a date')}
    <input maxLength={180} value={action} onChange={e=>write(e.target.value)} placeholder={t('提交复核报告','Submit the review report')}/>
   </label>
   <label>{t('截止日期','Deadline')}<input type="date" value={when} min={w.today} onChange={e=>set(e.target.value)}/></label>
   <p className="sub">{t('另存为当前项目的新记录，原始条件保留。','Save a separate entry in this project and keep the original condition.')}</p>
   {(w.autoAI||w.config.autoWiki)&&<p>{t('保存后可能发送到已配置的模型。','Saving may send this entry to the configured model.')}</p>}
   <button className="primary" disabled={busy||!action.trim()||!when||when<w.today} onClick={submit}>{t('确认并创建待办','Confirm and create task')}</button>
   {error&&<p role="alert">{t('未保存。请检查动作、日期和最新记录。','Not saved. Check the action, date and latest entry.')}</p>}
  </div>}
 </div>
}

function ProjectQuestions({w,p}:Props&{p:string}){
 const t=w.word
 const [kind,choose]=useState('week'),[term,search]=useState(''),[limit,more]=useState(4)
 const questions=[
  ['attention',t('哪些事优先处理，为什么？','What needs attention and why?')],
  ['week',t('未来七天哪些任务到期？','What is due in the next seven days?')],
  ['overdue',t('哪些任务已逾期？','What is overdue?')],
  ['tasks',t('还有哪些待办？','What is still open?')],
  ['progress',t('近七天有哪些状态变更？','What changed in the last seven days?')],
  ['changes',t('历次变更的依据是什么？','What evidence explains each change?')],
  ['review',t('哪些事件需要核对？','Which events need review?')],
  ['waiting',t('在等谁交付什么？','Who owes a response?')],
  ['blocked',t('哪些工作受阻或可以恢复？','What is blocked or ready to resume?')],
  ['risks',t('哪些风险还没解除？','Which risks remain open?')],
  ['decisions',t('哪些决定已经确认？','Which decisions are confirmed?')],
  ['owners',t('当前记录的负责人是谁？','Who is listed as owner?')]
 ]
 const names:Record<string,string>={...eventLabels(t),confirmed:t('已确认','Confirmed'),risk:t('未解除','Open risk'),
  inspect:t('待验收','Awaiting acceptance'),unmatched:t('未关联','Unmatched'),waiting:t('等待反馈','Awaiting reply'),promise:t('对方承诺','Promised'),blocked:t('受阻','Blocked'),resume:t('可核对恢复','Check readiness'),
  activated:t('已建待办','Task created'),due:t('到期','Due'),overdue:t('逾期','Overdue'),today:t('今天到期','Due today'),
  undated:t('无明确期限','No exact deadline'),owner:t('负责人','Owner'),invalid:t('日期无效','Invalid date'),
  stale:t('关联已失效','Stale link'),conflict:t('冲突','Conflict'),ambiguous:t('关联待核对','Review link')}
 const results=w.projectAnswer(p,kind,term)
 return <article className="card projectQuestions">
  <div className="row wrap"><h2 className="grow">{t('项目问答','Project questions')}</h2><small>{t('本地查询 · 仅限当前项目','Local · This project only')}</small></div>
  <div className="questionInputs">
   <select aria-label={t('选择问题','Select question')} value={kind} onChange={e=>{choose(e.target.value);more(4)}}>
    {questions.map(([key,title])=><option key={key} value={key}>{title}</option>)}
   </select>
   <input type="search" value={term} aria-label={t('筛选原文','Filter evidence')} placeholder={t('输入原文关键词','Filter by keyword')} onChange={e=>{search(e.target.value);more(4)}}/>
  </div>
  <p className="sub" role="status">{results.length?t('匹配记录 ','Matching entries ')+results.length:t('未找到匹配依据。可调整问题或关键词。','No matching evidence. Try a different question or keyword.')}</p>
  {kind==='owners'&&w.memory.projects.get(p).owners.some((r:any,i:number,a:any[])=>r.name!==a[0].name)&&<p>{t('有多位负责人同时生效，请核对任期。','Multiple owners overlap. Check their effective dates.')}</p>}
  {results.slice(0,limit).map(({source,state,when,related,before,changed,alert}:any,i:number)=><div className="memoryFact" key={i}>
   <div className="bar"><b>{alert?focusLabels(t)[state]:names[state]}</b>{changed&&<small>{changed}</small>}{when&&<small>{before&&before+' → '}{when}</small>}<Evidence w={w} source={source}/></div>
   <p>{source.v}</p>
   {alert&&<Rationale w={w} alert={alert}/>}
   {source.phase==='resumed'&&<small>{t('已恢复推进','Resumed')}</small>}
   {related&&<div className="memoryCompare"><p>{related.v}</p><Evidence w={w} source={related}/></div>}
   {source.flow&&<ActionLog w={w} item={source} key={source.workId}/>}
   {kind==='review'&&<button className="line" onClick={()=>w.reviewEvent(source)}>{t('核对事件','Review event')}</button>}
  </div>)}
  {results.length>limit&&<button className="link" onClick={()=>more(limit+10)}>{t('查看更多','Show more')}</button>}
 </article>
}

export function MemoryPage({w,p}:Props&{p:string}){
 const t=w.word, memory=w.memory.projects.get(p)
 if(!memory)return <p>{t('截至今天没有工作记录。','No entries through today.')}</p>
 const {latest,first,decisions,tasks,risks,changes,people,organizations}=memory
 const who=[...people,...organizations].join(' · ')
 function item(o:any){
  return <div key={JSON.stringify([o.x.id,o.v])} className="memoryFact">
   <p>{o.v}</p><div className="bar">
    <Evidence w={w} source={o}/>
    {o.workId&&<small>{t('工作项','Item')} · {o.workId.split(':')[0].slice(-6)+'/'+o.workId.slice(-8)}</small>}
    {o.state&&<button className="line" onClick={()=>w.decisionForm(o.x.id,o.n)}>{w.decisionLabel(o.state)}</button>}
    {o.when&&<small>{t('到期 ','Due ')}{o.when}</small>}
    {o.phase==='started'&&<small>{t('进行中','In progress')}</small>}
    {o.phase==='resumed'&&<small>{t('已恢复推进','Resumed')}</small>}
    {o.flow&&<small>{o.phase==='received'?t('待验收','Awaiting acceptance'):o.ready?t('可核对恢复','Check readiness'):o.flow.actor?t('等待反馈','Awaiting reply'):t('受阻','Blocked')}</small>}
    {o.start&&<small>{t('计划周起始日 ','Week of ')}{o.start}</small>}
   </div>
  </div>
 }
 return <div className="memoryPage">
  <article className="card">
   <div className="row wrap"><h2 className="grow">{t('项目记忆','Project memory')}</h2><small>{t('截至 ','Through ')}{w.today}</small></div>
   <p className="sub">{t('按当前日志自动整理。待核对的决定不会当作已确认结论。','Updated from your entries. Only reviewed decisions count as confirmed.')}</p>
   {who&&<p className="memoryPeople">{who}</p>}
   <div className="memoryThread">
    {first.x!==latest.x&&<div><b>{t('最早记录','First entry')}</b>{item(first)}</div>}
    <div><b>{t('最近进展','Latest update')}</b>{item(latest)}</div>
   </div>
  </article>
  <ProjectQuestions w={w} p={p} key={p}/>
  <EventHistory w={w} events={memory.events}/>
  {[[t('已确认的决定','Confirmed decisions'),decisions.filter((d:any)=>d.state==='confirmed')],
    [t('待核对的决定','Unverified decisions'),decisions.filter((d:any)=>d.state!=='confirmed')],
    [t('待办','Open tasks'),tasks],[t('未解除的风险','Open risks'),risks],
    [t('撤回与依据变化','Withdrawals and revisions'),changes]].map(([title,items])=>
     <article className="card" key={title}><h2>{title} <span className="count">{items.length}</span></h2>
      {items.slice(0,4).map(item)}
      {items.length>4&&<details><summary>{t('更多','More')} · {items.length-4}</summary>{items.slice(4).map(item)}</details>}
      {!items.length&&<small>{t('暂无记录','No entries')}</small>}
     </article>)}
 </div>
}
