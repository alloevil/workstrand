import React,{useState} from 'react'

type Source={id:string,p:string,day:string,title:string,body:string,wiki?:boolean,demo?:boolean,factLog?:Fact[]}
type Fact={id:string,subject:string,predicate:string,object:string,status:string,valid_from:string,valid_to:string,
 known_from:string,known_to:string,evidence:{note:string,version:number,quote:string}}
type Notice={note:string,fact:string,predicate:string,reason:string}
type Props={invalidations?:Notice[],w:any,project:string,list:Fact[],previous?:Fact[],knownAt:string,error:boolean,t:(zh:string,en:string)=>string}

export function CoreFacts({w,project,list,previous,knownAt,error,t,invalidations=[]}:Props){
 const [source,choose]=useState('')
 const sources:Source[]=knownAt?[]:w.rows.filter((x:Source)=>x.p&&!x.demo&&!x.wiki&&(project==='*'||x.p===project))
 const note=sources.find(x=>x.id===source)
 const prior=new Set(previous?.map(f=>f.id)),current=new Set(list.map(f=>f.id))
 const removed=previous?.filter(f=>!current.has(f.id))||[]
 return <section className="card" data-core="facts">
  <h2>{t('有原文依据的事实','Source-backed facts')}</h2>
  {invalidations.map(x=><p key={x.fact} role="status">#{x.note} · {x.predicate} · {x.reason==='source_changed'
   ?t('原文已变更，请重新核对。','Source changed. Please review.')
   :t('必要依据不可用，已停止确认该事实。','Required evidence unavailable. This fact is no longer confirmed.')}</p>)}
  {previous&&removed.map(f=><p key={f.id}>− {f.subject} · {f.predicate} · {f.object} · {f.evidence.quote}</p>)}
  {error?<p role="alert">{t('快照不可用，请刷新后重试。','Snapshot unavailable. Refresh to retry.')}</p>:
   !list.length?<p className="sub">{t('所选时间内没有已登记的事实。','No registered facts at this time.')}</p>:
   list.map(x=><details className="audit" key={x.id}>
    <summary>{previous&&!prior.has(x.id)&&'＋ '}{x.subject} · {x.predicate} · {x.object} {x.status==='Counterevidence'?t('（反证）','(counterevidence)'):x.status==='Disputed'&&t('（有争议）','(disputed)')}</summary>
    <p>{x.valid_from} {x.valid_to&&t('至 ','until ')+x.valid_to} · {t('知悉于','Known from')} {new Date(x.known_from).toLocaleString()}</p>
    <p className="quote">#{x.evidence.note} v{x.evidence.version} · {x.evidence.quote}</p>
   </details>)}
  {!knownAt&&<details className="audit"><summary>{t('登记、更正或撤回事实','Register, correct or withdraw a fact')}</summary>
   <label>{t('选择原始日志','Original entry')}<select value={source} onChange={e=>choose(e.target.value)}>
    <option value="">{t('请选择','Select')}</option>{sources.map(x=><option value={x.id} key={x.id}>{x.day} · {x.p} · {x.title.slice(0,60)}</option>)}
   </select></label>
   {note&&<FactEditor key={note.id+':'+w.rev} note={note} w={w} t={t}/>}
  </details>}
 </section>
}

function FactEditor({note,w,t}:{note:Source,w:any,t:Props['t']}){
 const [current,edit]=useState<Fact>(),[remove,withdraw]=useState(false)
 const [preview,setPreview]=useState<any>(),[error,fail]=useState(false),[busy,wait]=useState(false)
 const [reason,explain]=useState('')
 const draft=(x?:Fact)=>({subject:x?.subject||note.p,predicate:x?.predicate||'owner',object:x?.object||'',
   valid_from:x?(x.valid_from??''):note.day,valid_to:x?.valid_to||'',quote:x?.evidence.quote||''})
 const [fields,fill]=useState(draft())
 const [candidates,offer]=useState<(typeof fields)[]>()
 async function suggest(){
  wait(true);fail(false);offer(undefined)
  try{
   const result=await w.call('facts',{suggest:true,id:note.id,project:note.p,rev:w.rev})
   offer(result.candidates)
  }catch{fail(true)}finally{wait(false)}
 }
 function select(x?:Fact,deleting=false){
  edit(x);withdraw(deleting);setPreview(null);fail(false);explain('');fill(draft(x))
 }
 async function submit(){
  wait(true);fail(false)
  try{
   if(preview){await w.commitFacts(preview);select();return}
   const proposal={...fields,valid_from:fields.valid_from||null}
   const change=remove?{retract:current!.id,reason}:current?{...proposal,replaces:current.id,reason}:proposal
   const check=await w.call('core',{tool:current?'fact.correct':'fact.propose',scope:{project:note.p,rev:w.rev},args:{id:note.id,changes:[change]}})
   setPreview(check.result.proposal)
  }catch{setPreview(null);fail(true)}finally{wait(false)}
 }
 return <>
  <p className="quote">{note.title}{'\n'}{note.body}</p>
  {w.model&&!preview&&<div className="audit">
   <button className="link" disabled={busy} onClick={suggest}>{t('用 Hermes 从本条日志提取事实建议','Ask Hermes for facts from this entry')}</button>
   {candidates?.length===0&&<p>{t('没有可定位的新事实建议。','No new grounded suggestions.')}</p>}
   {candidates?.map((x,i)=><div key={i}><p className="quote">{x.quote}</p>
    <button className="link" disabled={busy} onClick={()=>{select();fill({...draft(),...x})}}>
     {t('填入草稿','Use suggestion')} · {x.subject} · {x.predicate} · {x.object} · {x.valid_from}
    </button></div>)}
  </div>}
  {note.factLog?.filter(x=>!x.known_to).map(x=><div className="bar" key={x.id}>
   <span>{x.subject} · {x.predicate} · {x.object}</span>
   <button className="link" disabled={busy} onClick={()=>select(x)}>{t('更正','Correct')}</button>
   <button className="link" disabled={busy} onClick={()=>select(x,true)}>{t('撤回','Withdraw')}</button></div>)}
  <fieldset disabled={busy||!!preview} style={{border:0,padding:0,minWidth:0}}>
   {remove?<p>{t('撤回','Withdraw')} · {current?.evidence.quote}</p>:<>
    <label>{t('关系','Relation')}<select value={fields.predicate} onChange={e=>fill({...fields,predicate:e.target.value})}>
     {Object.entries({owner:t('负责人','Owner'),phase:t('阶段','Phase'),dependsOn:t('依赖','Depends on'),decision:t('决定','Decision'),provides:t('提供','Provides'),alias:t('别名','Alias'),task:t('任务','Task'),risk:t('风险','Risk')}).map(([k,v])=><option key={k} value={k}>{v}</option>)}
    </select></label>
    {([['subject',t('主体','Subject')],['object',t('对象（原文用词）','Object (verbatim)')],['quote',t('唯一原文片段','Unique quotation')],['valid_from',t('生效日（留空为未知）','Valid from (blank if unknown)')],['valid_to',t('失效日（不含，可留空）','Valid until (exclusive, optional)')]] as const).map(([key,label])=>
     <label key={key} style={{display:'block'}}>{label}<input type={key.startsWith('valid_')?'date':'text'} value={fields[key]} onChange={e=>fill({...fields,[key]:e.target.value})}/></label>)}
   </>}
   {current&&<label>{t('变更理由','Reason')}<input value={reason} onChange={e=>explain(e.target.value)}/></label>}
  </fieldset>
  {preview&&<p role="status">{t('引文已定位。请确认含义和日期，确认后才会保存。','Quotation located. Verify meaning and dates before saving.')}</p>}
  {error&&<p role="alert">{t('未能核验。检查原文、日期和版本，刷新后确认保存状态。','Check evidence, dates and revision. Refresh to verify the saved state.')}</p>}
  <button className="primary" disabled={busy} onClick={submit}>{preview?t('确认提交','Confirm'):t('核对原文','Check quote')}</button>
  <button className="link" disabled={busy} onClick={()=>select()}>{t('取消','Cancel')}</button>
 </>
}
