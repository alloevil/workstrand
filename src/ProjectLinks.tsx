import React,{useState} from 'react'
import {comparison,linkPairs,ref,term,type LinkReview,type Pair,type Clip} from './links'

type Extras=LinkReview['refs'][]
export function ProjectLinks({w,p,all,logs,pairs,extra,update}:{w:any,p:string,all:Clip[],logs:any[],pairs:Pair[],extra:Extras,update:(v:Extras)=>void}){
 const t=w.word
 const [tab,choose]=useState<string>(w.args.linkTab||'pending')
 const [busy,wait]=useState(false),[info,tell]=useState('')
 const projects=[...new Set(all.map(c=>c.p))]
 const [left,first]=useState<string>(p==='*'?projects[0]:p)
 const [right,second]=useState<string>(projects.find(x=>x!==left)||'')
 const scoped=pairs.filter(a=>p==='*'||a.left.p===p||a.right.p===p)
 const state=(a:Pair)=>a.history.at(-1)?.action||'pending'
 const states:Record<string,string>={pending:t('待核对','To review'),accepted:t('已关联','Linked'),dismissed:t('已排除','Dismissed')}
 const [offset,page]=useState([0,0])
 const collections=[left,right].map(k=>all.filter(c=>c.p===k))
 const selected=collections.map((clips,i)=>clips.slice(offset[i],offset[i]+60))
 const scope=selected.flat()
 const batches=comparison(selected[0],selected[1])
 const valid=left!==right&&batches.length>0
 const candidates=scoped.filter(a=>state(a)===tab)
 async function match(){
  wait(true);tell('')
  try{
   const more:Extras=[]
   let count=0
   for(const clips of batches){
    tell(t('正在比对 ','Comparing ')+(count+1)+' / '+batches.length)
    const result=await w.call('project-links',{rev:w.rev,clips:clips.map(ref)})
    more.push(...result.pairs.map(([a,b]:number[])=>[ref(clips[a]),ref(clips[b])]))
    count++
   }
   const before=new Set(pairs.map(a=>a.key))
   const next=[...new Map< string,LinkReview["refs"] >([...extra,...more].map((pair:LinkReview["refs"])=>[JSON.stringify(pair),pair])).values()]
   const delta=linkPairs(logs,all,next).filter(a=>!before.has(a.key)).length
   update(next);choose('pending')
   tell(t('新增候选 ','New suggestions ')+delta+t(' 条。未核对的模型建议仅在本次简报中保留。','. Unreviewed suggestions last until you leave Briefing.'))
  }catch{tell(t('比对失败或原文已更新。请检查模型配置或刷新后重试。本地线索不受影响。','Model unavailable or sources changed. Check settings or reload. Local suggestions are unchanged.'))}
  finally{wait(false)}
 }
 const [reason,edit]=useState<Record<string,string>>(w.args.reasons||{})
 async function review(a:Pair,action:string){
  const event={refs:[ref(a.left),ref(a.right)],action,at:new Date().toISOString(),model:a.model,reason:(reason[a.key]||'').trim()}
  wait(true)
  const reasons={...reason}
  delete reasons[a.key]
  const ok=await w.saveLink(event,{project:p,extra,linkTab:action,reasons})
  if(!ok){tell(t('未保存，请刷新后重试。','Could not save. Reload and retry.'));wait(false)}
 }
 function draft(a:Pair){
  const title=t('关联复盘','Linked findings')+' · '+a.left.p+' / '+a.right.p
  const reason=a.history.at(-1)?.reason
  w.draft(title,(reason?reason+'\n\n':'')+[a.left,a.right].map(c=>c.day+' · '+c.p+' · #'+c.id+' · v'+c.version+'\n'+c.quote).join('\n\n'),'')
 }
 return <div className="deskCols linkDesk"><div>
  <div className="bar signalFilters">{Object.keys(states).map(s=><button key={s} aria-pressed={s===tab} className={s===tab?'active':''} onClick={()=>choose(s)}>{states[s]} · {scoped.filter(a=>state(a)===s).length}</button>)}</div>
  {info&&<p role="status">{info}</p>}
  {!candidates.length&&<div className="starter"><h3>{t('这里暂无记录','Nothing here yet')}</h3><p>{t('可切换核对状态、项目，或在两个项目中分别记录同类风险和经验。','Switch status or project, or add related risks and lessons to different projects.')}</p>{!w.practice&&<button className="line" onClick={w.switchWorkspace}>{t('体验示例','Try demo')}</button>}</div>}
  {candidates.map(a=><article className="card" key={a.key}>
   <div className="row wrap"><span className="grow"><b>{a.left.kind==='risk'?t('项目风险','Project risk'):t('复用经验','Lesson')}</b></span><small>{a.model?t('内网模型建议','Model suggestion'):t('本地概念匹配','Local match')}</small></div>
   <div className="pairClips">{[a.left,a.right].map(c=><button key={c.id} onClick={()=>w.trace(c.id)}><b>{c.p}</b><span>{c.quote}</span><small>{c.day} · v{c.version} · {t('查看原文','Open source')}</small></button>)}</div>
   <div className="bar">{a.shared.length?<><small>{t('共同概念','Shared concepts')}</small>{a.shared.map(i=><span key={i} className="chip">{term(i,t)}</span>)}</>:<small>{t('模型推荐，无共同词典概念。请逐句核对。','Suggested by the model without shared dictionary terms. Check both quotes.')}</small>}</div>
   {!!a.history.length&&<details><summary>{t('核对记录','Review history')} · {a.history.length}</summary>{a.history.map((r,i)=><p key={i}>{new Date(r.at).toLocaleString()} · {states[r.action]} {r.reason}</p>)}</details>}
   {tab==='pending'&&<input className="reviewNote" maxLength={360} placeholder={t('核对理由（选填）','Review note (optional)')} aria-label={t('核对理由','Review note')} value={reason[a.key]||''} onChange={e=>edit({...reason,[a.key]:e.target.value})}/>}
   <div className="bar linkButtons">{tab==='pending'?<><button className="primary" disabled={busy} onClick={()=>review(a,'accepted')}>{t('确认关联','Link sources')}</button><button className="line" disabled={busy} onClick={()=>review(a,'dismissed')}>{t('排除这对','Dismiss pair')}</button></>:<>
    {tab==='accepted'&&<button className="primary" onClick={()=>draft(a)}>{t('整理成 Wiki 草稿','Draft a Wiki note')}</button>}
    <button className="line" disabled={busy} onClick={()=>review(a,'pending')}>{t('重新核对','Reopen')}</button></>}</div>
  </article>)}
 </div><div className="deskRail">
 <div className="card mutedPaper"><h2>{t('为什么放在一起','Why these match')}</h2>
 <p>{t('同类风险或经验命中至少两个共同概念，且措辞不同，就会提示核对。相同原文请看「跨项目线索」。','Different wording and two shared concepts trigger a local suggestion within a category. See Project signals for exact matches.')}</p>
 <p>{t('核对结果只适用于当前版本。修改任一原文后需要重新核对。确认关联不会合并原文。','Reviews apply to the current versions only. If either source changes, review again. Linking leaves originals intact.')}</p>
 <small>{t('匹配上限为每条 240 字、100 对本地候选。','Up to 240 characters per excerpt and 100 local candidates.')}</small></div>
 <div className="card linkModel"><h2>{t('内网模型比对','Model comparison')}</h2>
 {!w.model?<p>{t('当前使用离线词典。在本地服务中配置模型后，可选择两个项目，预览摘录再比对。','Using the offline dictionary. Configure a model in the local app to preview and compare two projects.')}</p>:<>
 <p>{t('每个项目每页 60 条，可翻页查找历史。只发送以下摘录、类别和编号，不附项目名或全文。','Browse 60 excerpts per project per page. Only the listed excerpts, categories and numeric labels are sent.')}</p>
 {[left,right].map((value,i)=><select key={i} disabled={busy||(!i&&p!=='*')} aria-label={t('比对项目','Compare project')+(i+1)} value={value||''} onChange={e=>{(i?second:first)(e.target.value);page([0,0]);tell('')}}><option value="">{t('选择项目','Select a project')}</option>{projects.map(v=><option key={v} value={v}>{v}</option>)}</select>)}
 {collections.map((c,i)=>c.length>60&&<div className="bar" key={i}><small>{[left,right][i]} · {offset[i]+1}–{offset[i]+selected[i].length}/{c.length}</small>{[-60,60].map(d=><button key={d} className="link" disabled={busy||offset[i]+d<0||offset[i]+d>=c.length} onClick={()=>{page(offset.map((x,k)=>i===k?x+d:x));tell('')}}>{d<0?t('上一页','Previous'):t('下一页','Next')}</button>)}</div>)}
 {valid?<details><summary>{t('预览摘录','Preview excerpts')} · {scope.length} · {batches.length} {t('轮','calls')}</summary>{scope.map((c,i)=><p key={i}>{c.p} · {c.quote}</p>)}</details>:<p>{t('请选择两个含同类摘录的不同项目。','Choose two different projects sharing a category.')}</p>}
 <button className="line" disabled={busy||!valid} onClick={match}>{busy?t('处理中…','Working…'):t('发送摘录并比对','Send excerpts and compare')}</button></>}
 </div></div></div>
}
