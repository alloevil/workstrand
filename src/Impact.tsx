import React,{useEffect,useState} from 'react'

type Source={note:string,version:number,quote:string,day:string}
type Report={
 project:string,day:string,root:string|null,
 entities:{id:string,type:string,name:string}[],
 tasks:{id:string,source:Source}[],
 edges:{source:Source,subject:string,object:string,predicate:string}[],
 conflicts:number[][],issues:{source:Source,reason:string}[],
 replacements:{before:Source,after:Source,reviewTasks:string[]}[],
 affected:{entity:string,via:number[]}[]
}

export function Impact({w,initial}:{w:any,initial:string}){
 const t=w.word
 const projects=Array.from(new Set<string>(w.logs.map((x:any)=>x.p).filter((v:string)=>v&&v!=='*')))
 const [project,setProject]=useState<string>(projects.includes(initial)?initial:projects[0]||'')
 const [day,setDay]=useState(w.today),[changed,choose]=useState('')
 const [state,set]=useState<{key:string,result?:Report,error?:boolean}>({key:''})
 const [sample,demo]=useState(!w.here||!project)
 const key=JSON.stringify([sample,project,day,changed,w.rev])
 useEffect(()=>{
  if(sample||!project||!w.here||!day)return
  set({key})
  let active=true
  w.call('ontology',{project,day,changed,rev:w.rev}).then((result:Report)=>{
   if(active)set({key,result})
  }).catch(()=>{if(active)set({key,error:true})})
  return ()=>{active=false}
 },[key])
 const report:Report|undefined=sample?w.impactExample:state.key===key?state.result:undefined
 const names=new Map(report?.entities.map(e=>[e.id,e.name]))
 const tasks=new Map(report?.tasks.map(v=>[v.id,v.source]))
 const controls=report?.entities.filter(e=>['Resource','Project'].includes(e.type))||[]
 const source=(s:Source)=><div className="impactSource">
   <span>{s.quote}</span>
   {sample?<small>{s.day} · v{s.version}</small>:<button className="link" onClick={()=>w.trace(s.note)}>{s.day} · v{s.version} ↗</button>}
 </div>
 const heading=t('影响分析','Impact')
 return <div className="impact">
  <div className="bar">
   <b className="grow">{heading}</b>
   {w.here&&project&&<button className="line" onClick={()=>{demo(!sample);choose('')}}>{sample?t('返回我的项目','My projects'):t('查看示例','View example')}</button>}
   {report&&<button className="line" onClick={()=>w.download('Workstrand-ontology.json',JSON.stringify(report,null,2))}>{t('导出关系 JSON','Export graph JSON')}</button>}
  </div>
  {sample?<p className="impactHint">{t('虚构示例 · 测试范围调整后，检查清单和发布计划都值得复核。使用本机服务并记录带 #项目 的日志后，可分析自己的数据。','Sample only. A scope change could affect the checklist and launch. Start the local server and save a #project entry to analyze your notes.')}</p>:
   <div className="bar impactControls">
    <label>{t('项目','Project')}<select value={project} onChange={e=>{setProject(e.target.value);choose('')}}>{projects.map(v=><option key={v}>{v}</option>)}</select></label>
    <label>{t('生效日','Effective date')}<input type="date" required value={day} onChange={e=>{setDay(e.target.value);choose('')}}/></label>
    <label>{t('变更对象','Changed object')}<select value={changed} onChange={e=>choose(e.target.value)}>
     <option value="">{t('选择对象查看下游','Select an object')}</option>
     {controls.map(e=><option key={e.id} value={e.name}>{e.name}</option>)}
    </select></label>
   </div>}
  <small>{t('按当前记录和生效区间计算。仅提示复核，不自动修改任务。','Based on current notes and effective dates. Review suggestions never modify tasks.')}</small>
  {!report?<p role="status">{!day?t('请选择日期','Select a date'):state.key===key&&state.error?t('无法分析。请检查工作区版本、数据和扩展设置后刷新。','Check the workspace revision, data and extension settings, then refresh.'):t('正在读取…','Loading…')}</p>:
   <div className="impactCards">
    <article className="card"><h2>{t('决策变更','Changed decisions')} · {report.replacements.length}</h2>
     {report.replacements.map((x,i)=><div key={i}>
      {source(x.before)}<small>↓ {t('替代决定','Replacement')}</small>{source(x.after)}
      <b>{t('复核旧记录下的待办','Review linked tasks')} · {x.reviewTasks.length}</b>
      {x.reviewTasks.map(id=><div key={id}>{source(tasks.get(id)!)}</div>)}
     </div>)}
     {!report.replacements.length&&<p>{t('通过「替代决定」关联前后方案。旧记录下直接跟进的未完成待办会出现在这里。','Use Supersede to link a new decision. Open tasks on direct follow-ups to the old note appear here.')}</p>}
    </article>
    <article className="card"><h2>{t('依赖路径','Dependencies')} · {report.affected.length}</h2>
     {report.affected.map(item=><div key={item.entity}>
      <b>{[report.root!,...item.via.map(i=>report.edges[i].subject)].map(id=>names.get(id)).join(' → ')}</b>
      <details><summary>{t('查看依据','Evidence')}</summary>{item.via.map(i=><div key={i}>{source(report.edges[i].source)}</div>)}</details>
     </div>)}
     {!report.affected.length&&<p>{t('在日志中单独写一行「依赖：发布 | 验收」，再选择「验收」查看影响。','Write “Depends on: Launch | Review” on a separate line and select Review.')}</p>}
    </article>
    <article className="card"><h2>{t('冲突','Conflicts')} · {report.conflicts.length}</h2>
     {report.conflicts.map((ids,i)=><div key={i}>{ids.map(j=><div key={j}>{source(report.edges[j].source)}</div>)}</div>)}
     {!report.conflicts.length&&<p>{t('未发现同一时段的单值冲突。','No overlapping single-value conflicts found.')}</p>}
    </article>
    {!!report.issues.length&&<article className="card"><h2>{t('未纳入推理','Excluded')} · {report.issues.length}</h2>
     {report.issues.map((v,i)=><div key={i}><small>{({invalid:t('关系格式或日期错误','Invalid relation or date'),undeclared:t('未声明的关系','Undeclared relation'),stale:t('原文有变动','Edited source'),withdrawn:t('已撤回','Withdrawn'),'unverified-replacement':t('替代记录不完整或版本已变','Check replacement link or revision')} as Record<string,string>)[v.reason]||v.reason}</small>{source(v.source)}</div>)}
    </article>}
   </div>}
  <details className="card"><summary>{t('怎样记录依赖和时间？','How to record dependencies and dates')}</summary>
   <pre>{t('依赖：发布 | 验收\n依赖：验收 | 图纸\n负责人：甲 | 2026-12-01 | 2026-12-10\n负责人：乙 | 2026-12-08','Depends on: Launch | Review\nDepends on: Review | Drawing\nOwner: A | 2026-12-01 | 2026-12-10\nOwner: B | 2026-12-08')}</pre>
   <p>{t('左侧依赖右侧，结束日不计入区间。生效日只筛选当日及更早的当前记录，回放历史版本请用「回放与恢复」。导出文件含原文，请妥善保管。','The left item depends on the right. End dates are exclusive. To see earlier versions use Replay & restore. Exports contain source text.')}</p>
  </details>
 </div>
}
