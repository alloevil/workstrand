import React, {useState} from 'react'

type Props = {w:any}

function Evidence({w,source}:{w:any,source:any}){
 const t=w.word
 return <button className="memoryEvidence" onClick={()=>w.trace(source.x.id,source.n)}>
  {source.origin==='model'&&<span className="chip insight">{t('AI 建议','AI suggestion')}</span>}
  {source.x.day} · v{source.version} ↗
 </button>
}

export function FocusList({w}:Props){
 const t=w.word
 const [all,expand]=useState(false)
 const {active,hidden,top}=w.memory
 const names:Record<string,string>={
  today:t('今天到期','Due today'),overdue:t('已过期 · 待核对','Past due'),
  owner:t('负责人有重叠','Overlapping owners'),priority:t('优先级可能有变','Priority may have changed'),
  stale:t('决策依据已变','Evidence changed'),review:t('原决定已撤回','Decision withdrawn'),
  quiet:t('七天以上无新记录','No entry for 7+ days'),risk:t('近期风险','Recent risk'),
  week:t('本周起待跟进','Weekly follow-up')
 }
 function card(a:any,held=false){
  const s=a.source, x=s.x, other=a.related
  const task=['today','overdue','quiet','week','review'].includes(a.type)
  return <article className="attentionItem" key={a.id}>
   <div className="bar"><strong>{names[a.type]}</strong>
    {a.when&&a.type!=='quiet'&&<small>{a.when}</small>}
    <button className="memoryProject" onClick={()=>w.book(x.p,'memory')}>{x.p||t('未分类','Unassigned')} ↗</button>
   </div>
   <p>{s.v}</p><Evidence w={w} source={s}/>
   {other&&<div className="memoryCompare"><small>{t('对照记录','Compare')}</small>
    <p>{other.v}</p><Evidence w={w} source={other}/></div>}
   {held?<div className="bar"><small>{a.until==='dismissed'?t('已忽略','Dismissed'):t('下次提醒 ','Returns ')+a.until}</small>
    <button className="link" onClick={()=>w.reminder(a,'')}>{t('恢复提醒','Restore')}</button></div>:
    <div className="bar attentionActions">
     {task?<button className="line" onClick={()=>w.taskFlip(x.id,s.n)}>{t('完成','Done')}</button>:
      ['priority','stale'].includes(a.type)?<button className="line" onClick={()=>w.decisionForm(x.id,s.n)}>{t('核对','Review')}</button>:
       <button className="line" onClick={()=>w.follow(x.id)}>{t('跟进','Follow up')}</button>}
     <button className="link" onClick={()=>w.reminder(a,w.date(1))}>{t('明天提醒','Tomorrow')}</button>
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
  {!active.length&&<p className="sub">{t('目前没有需要核对的提醒。','Nothing needs review right now.')}</p>}
  {(all?active:top).map((a:any)=>card(a))}
  {active.length>top.length&&<button className="link" onClick={()=>expand(!all)}>{all?t('收起','Show less'):t('查看全部','Show all')+' · '+active.length}</button>}
  {!!hidden.length&&<details><summary>{t('稍后与已忽略','Set aside')} · {hidden.length}</summary>
   {hidden.map((a:any)=>card(a,true))}</details>}
 </div>
}

export const eventLabels=(t:any):Record<string,string>=>({
 rescheduled:t('调整期限','Rescheduled'),resolved:t('风险解除','Risk resolved'),
 completed:t('任务完成','Task completed'),cancelled:t('任务取消','Task cancelled'),
 reopened:t('重新开启','Task reopened'),unverified:t('消息待核实','Unverified report'),conditional:t('等待条件','Waiting for a condition')
})
function EventHistory({w,events}:{w:any,events:any[]}){
 const t=w.word, labels=eventLabels(t)
 const states:Record<string,string>={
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
 if(!events.length)return null
 function card(e:any){
  const {source,target}=e
  return <div className="memoryFact" key={JSON.stringify([source.x.id,source.v])}>
   <div className="bar"><b>{labels[e.type]}</b><small>{e.reason&&reasons[e.reason]+' · '}{states[e.status]}</small></div>
   <p>{source.v}</p><Evidence w={w} source={source}/>
   {target&&<div className="memoryCompare">
    <small>{t('关联原文','Linked entry')}</small><p>{target.v}</p><Evidence w={w} source={target}/>
   </div>}
   {e.type==='reopened'&&e.status==='applied'&&<small>{t('重开时已清除旧期限','Previous deadline cleared on reopening')}</small>}
   {e.when&&<p>{e.before&&e.before+' → '}{e.when}</p>}
   {e.daysEarly!==undefined&&<small>{e.daysEarly>0?t('提前 '+e.daysEarly+' 天完成',e.daysEarly+(e.daysEarly===1?' day':' days')+' early'):
    e.daysEarly===0?t('按期完成','On time'):t('晚 '+(-e.daysEarly)+' 天完成',(-e.daysEarly)+(e.daysEarly===-1?' day':' days')+' late')}</small>}
   {e.options?.map((s:any)=><div key={JSON.stringify([s.x.id,s.v])} className="memoryCompare">
    <p>{s.v}</p><Evidence w={w} source={s}/>
    <button className="line" onClick={()=>w.linkEvent(e,s)}>{t('确认关联','Confirm link')}</button>
   </div>)}
   {e.explicit&&<button className="link" onClick={()=>w.linkEvent(e,null)}>{t('解除人工关联','Clear manual link')}</button>}
   {['applied','ignored','conflict'].includes(e.status)&&<button className="link" onClick={()=>w.toggleEvent(e)}>
    {e.status==='ignored'?t('恢复事件','Restore event'):t('忽略事件','Ignore event')}
   </button>}
  </div>
 }
 return <article className="card eventHistory">
  <h2>{t('事件记录','Event history')} <span className="count">{events.length}</span></h2>
  <p className="sub">{t('仅在项目内唯一匹配时更新状态。忽略事件可重新计算，不改原文。','Only unique project matches change state. Ignore an event to recalculate without editing the entry.')}</p>
  {events.slice(0,4).map(card)}
  {events.length>4&&<details><summary>{t('更多','More')}</summary>{events.slice(4).map(card)}</details>}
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
    {o.state&&<button className="line" onClick={()=>w.decisionForm(o.x.id,o.n)}>{w.decisionLabel(o.state)}</button>}
    {o.when&&<small>{t('到期 ','Due ')}{o.when}</small>}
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
