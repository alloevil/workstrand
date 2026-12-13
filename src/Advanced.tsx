import React,{useEffect,useState,useRef} from 'react'
import type {Edge} from './temporal'
import {snapshotFacts} from './owl'

export function Owl({w,day,p,result,known}:{w:any,day:string,p:string,result:any,known:string}){
 const t=w.word
 const [report,set]=useState<any>(),[busy,wait]=useState(false)
 const args=snapshotFacts(result.active)
 const projects=[...new Set<string>(result.active.map((a:Edge)=>a.p))]
 const project=p==='*'&&projects.length===1?projects[0]:p
 const invalid=result.limited||result.disputed>0||result.active.some((v:Edge)=>v.conflict)
 const unavailable=project==='*'||invalid||!args.length||args.length>2000
 const run=async()=>{
  wait(true)
  try{set(await w.call('owl',{project,facts:args.map(x=>x.fact)}))}
  catch{set({status:'invalid'})}finally{wait(false)}
 }
 const issues:Record<string,string>={
  missing:t('未检测到 Java 或 HermiT。安装方式见 V15.md。','Java or HermiT missing. See V15.md.'),
  inconsistent:t('本体不一致。已停止输出，请检查互斥类型和约束。','Inconsistent ontology. Check disjoint types and constraints.'),
  timeout:t('计算超时，请缩小范围。','Timed out. Reduce the scope.'),
  busy:t('已有任务在运行，请稍后重试。','Another task is running. Try again later.'),
  invalid:t('未通过检查。请核对本体、规则和运行环境。','Check ontology, rules and local runtime.')}
 const given=new Set(args.map(({fact:[kind,a,b,c]})=>JSON.stringify([a,kind==='type'?'rdf:type':b,c])))
 const derived=(report?.facts||[]).filter((f:string[])=>!given.has(JSON.stringify(f)))
 const download=()=>w.download('Workstrand-OWL-'+day+'.json',JSON.stringify({project,day,knownBy:known||'current',inputs:args,report},null,2))
 return <div className="card owlBox">
 <h2>{t('本体一致性检查','Ontology consistency')}</h2>
 <p className="sub">{t('按当前日期和知悉时间选取项目内的自定义关系。HermiT 在本机运行，不调用大模型。','Check custom relations at the selected valid and knowledge times. HermiT runs locally without a language model.')}</p>
 <details className="audit"><summary>{t('查看输入与出处','Inputs and sources')} · {args.length}</summary>
 {args.map((v,i)=><p key={i}>{v.fact.slice(1).join(' · ')}<br/><small>#{v.proof[0].id} v{v.proof[0].version} · {v.proof[0].quote}</small></p>)}</details>
 <details className="audit"><summary>{t('如何声明类型','Declare types')}</summary>
 <pre className="exampleLines">{t('多值关系：校对台 | 类型 | 编辑工具\n多值关系：编辑工具 | 子类 | 软件\n多值关系：软件 | 互斥 | 设备','Multi relation: Proofreader | type | Editing tool\nMulti relation: Editing tool | subclass | Software\nMulti relation: Software | disjoint | Hardware')}</pre></details>
 {unavailable?<p>{project==='*'?t('请先选择一个项目。','Select one project.'):invalid?t('请先处理冲突或缩小推断范围。','Resolve conflicts or narrow the scope.'):t('每次检查 1 至 2,000 条自定义关系和规则。','Check 1 to 2,000 custom statements.')}</p>:<>
 {w.here?<button className="primary" disabled={busy} onClick={run}>{busy?t('推理中…','Running…'):t('运行 OWL 2 DL 检查','Run OWL 2 DL check')}</button>:<p>{t('使用本机版可运行 HermiT，网页端可导出快照。','Run HermiT in the local edition. Export a snapshot here.')}</p>}
 {report&&(issues[report.status]?<p role="alert">{issues[report.status]}</p>:<><p role="status">{t('本体一致 · 新推断 ','Consistent · New inferences ')}{derived.length}</p>
 {derived.slice(0,60).map((v:string[],i:number)=><p className="quote" key={i}>{v.join(' → ')}</p>)}
 {derived.length>60&&<small>{t('导出查看全部','Export to see all')}</small>}
 <small>HermiT · {report.digest.slice(0,12)}</small></>)}
 <button className="link" onClick={download}>{t('导出推理快照','Export reasoning snapshot')}</button></>}
 </div>
}

export function Deep({w,item,project,refresh}:{w:any,item:any,project:string,refresh:()=>void}){
 const [plan,set]=useState<any>(),[busy,wait]=useState(false),[msg,tell]=useState('')
 const stop=useRef(false),t=w.word
 useEffect(()=>()=>{stop.current=true},[])
 async function request(limit:number){
  stop.current=false;wait(true);tell('')
  try{
   let state=plan
   for(let i=0;i<Math.max(1,limit)&&!stop.current;i++){
    const r=await w.call('deep-fusion',{project,edition:item.id,action:limit?'step':'plan',run:state?.run,cursor:state?.cursor})
    if(r.busy){tell(t('有其他任务在进行，请稍后重试。','Another task is running. Try again later.'));break}
    state=r;set(r)
    if(r.cursor>=r.total)break
   }
  }catch{tell(t('已停止。模型未返回有效结果，或版本发生变化。刷新计划可检查已保存的进度。','Stopped on invalid model output or a changed edition. Reload the plan for saved progress.'))}
  finally{wait(false)}
 }
 const completed=plan&&plan.cursor===plan.total
 return <section className="scanBox"><div className="row wrap"><b className="grow">{t('全量语义复核','Full semantic review')}</b>
 <button className="link" disabled={busy} onClick={()=>request(0)}>{plan?t('刷新计划','Reload plan'):t('计算工作量','Estimate calls')}</button></div>
 <small>{t('计算计划只读本机。运行后，项目名、候选结论和引文样本会发送到内网模型。','Planning is local. Running sends project name, claims and sample quotes to the configured model.')}</small>
 {plan&&<><p>{plan.eligible}{t(' 项可比对 · ',' eligible · ')}{plan.pairs.toLocaleString()}{t(' 对 · ',' pairs · ')}{plan.total}{t(' 次模型调用',' calls')}</p>
 <small>{t('已复核或冲突，保留原状 ','Frozen reviews or conflicts ')}{plan.frozen} · {t('超长未覆盖 ','Oversized skipped ')}{plan.oversized}</small>
 {plan.total>0&&<><progress value={plan.cursor} max={plan.total}/><small>{plan.cursor} / {plan.total} · {t('候选关联 ','Links ')}{plan.links} · {t('拦截 ','Blocked ')}{plan.blocked}</small></>}
 <div className="bar">{busy?<button className="line" onClick={()=>{stop.current=true;tell(t('当前轮结束后暂停。','Pausing after this call.'))}}>{t('暂停','Pause')}</button>:completed?
 (plan.newEdition?<button className="primary" onClick={refresh}>{t('查看新版本','Open new edition')} #{plan.newEdition}</button>:<p>{t('没有需要新增的归组。','No new groups to save.')}</p>):
 <><button className="primary" onClick={()=>request(Math.min(5,plan.total-plan.cursor))}>{t('运行 ','Run ')}{Math.min(5,plan.total-plan.cursor)}{t(' 轮',' calls')}</button>
 {plan.total-plan.cursor>5&&<button className="line" onClick={()=>request(plan.total-plan.cursor)}>{t('运行全部剩余 ','Run remaining ')}{plan.total-plan.cursor}{t(' 轮',' calls')}</button>}</>}</div></>}
 {msg&&<p role="status">{msg}</p>}</section>
}
