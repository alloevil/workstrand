import React,{useEffect,useLayoutEffect,useRef,useState} from 'react'

export function Preferences({w}:{w:any}){
 const t=w.t
 const [before,load]=useState<any>(),[v,set]=useState<any>({}),[message,say]=useState(''),[busy,wait]=useState(false)
 const error=t('保存或读取失败。检查地址、模型名及环境变量，重新打开设置再试。','Check the endpoint, model and environment overrides. Reopen settings to retry.')
 useEffect(()=>{
  w.call('preferences',{}).then((b:any)=>{
   load(b)
   set({url:b.url,name:b.name,role:b.role,auto:b.auto,use:b.use,memory:!!b.memory})
  }).catch(()=>say(error))
 },[])
 if(!before)return <p role="status">{message||t('读取设置中…','Loading…')}</p>
 const locked=(k:string)=>before.locked.includes(k)||k==='url'&&(before.externalKey||before.fixed)
 const bind=(k:string)=>({value:v[k],disabled:locked(k),onChange:(e:any)=>set({...v,[k]:e.target.value})})
 const toggle=(k:string,title:string)=><label><input type="checkbox" checked={v[k]} disabled={locked(k)} onChange={e=>set({...v,[k]:e.target.checked})}/> {title}</label>
 async function submit(e:React.FormEvent<HTMLFormElement>){
  e.preventDefault()
  const form=e.currentTarget
  const key=new FormData(form).get('token')
  wait(true);say('')
  try{
   const saved=await w.call('preferences',{before,values:v,key,clear:new FormData(form).has('clear')})
   w.applied(saved)
  }catch{say(error)}finally{wait(false)}
 }
 return <form className="aiSettings" onSubmit={submit} autoComplete="off">
 <fieldset disabled={busy}><legend>{t('模型连接','Model connection')}</legend>
 <label>{t('完整接口地址','Endpoint URL')}<input type="url" placeholder="https://host/v1/chat/completions" {...bind('url')}/></label>
 <label>{t('模型名称','Model ID')}<input {...bind('name')}/></label>
 <label>{t('API 密钥 · 仅本次服务有效','API key · current server session only')}<input name="token" type="password" autoComplete="new-password" disabled={before.externalKey} placeholder={before.hasKey?t('已配置，留空保留同一地址的密钥','Configured for this endpoint'):t('可选','Optional')}/></label>
 {before.hasKey&&!before.externalKey&&<label><input name="clear" type="checkbox"/> {t('清除会话密钥','Clear session key')}</label>}
 <small>{t('请仅使用获准的接口，密钥请通过 HTTPS 或本机接口传输。受启动配置管理的字段已锁定。','Use an approved endpoint and HTTPS or localhost for keys. Startup overrides are locked.')}</small>
 </fieldset>
 <fieldset disabled={busy}><legend>{t('Agent 默认设置','Agent defaults')}</legend>
 <small>{t('仅使用 Hermes Agent。请在服务端配置 HERMES_PYTHON。','Hermes Agent only. Set HERMES_PYTHON on the server.')}</small>
 <label>{t('默认角色','Default role')}<select {...bind('role')}>{['research','knowledge','decision','review','proactive','meeting','librarian'].map((r,i)=><option key={r} value={r}>{t(['资料检索','知识整理','决策核查','工作报告','主动洞察','会议准备','知识检查'][i],['Research','Knowledge','Decisions','Report','Insights','Meeting','Quality'][i])}</option>)}</select></label>
 {toggle('use',t('提问时默认使用模型，发送问题和范围内的记录片段','Use model by default for questions and scoped excerpts'))}
 </fieldset>
 <fieldset disabled={busy}><legend>{t('工作日志','Work log')}</legend>
 {toggle('memory',t('参考历史记录和我的纠正','Use history and my corrections'))}
 <small>{t('开启后，手动和自动识别都会把最多 10 段历史原文、项目名、模板偏好和已保存的分类纠正发送给模型。','Sends up to 10 excerpts, project names, template preferences and saved classification edits for both manual and automatic suggestions.')}</small>
 {toggle('auto',t('输入停顿后自动识别项目和模板','Suggest a project and template after typing pauses'))}
 <small>{t('开启后，未保存的草稿和项目名称会发送到模型。保存前可改选或忽略。关闭后仍可点按识别。','Sends unsaved drafts and project names to the model. Review before saving. Manual suggestions remain available.')}</small>
 <small>{t('保存后提取','Extraction after save')} · {before.extract?'ON':'OFF'}　Wiki · {before.wiki?'ON':'OFF'}</small>
 <small>{t('后台任务可通过 settings.bat 或 settings.sh 修改后重启。','Configure background jobs via settings.bat or settings.sh and restart.')}</small>
 </fieldset>
 <div role="status">{message}</div>
 <button className="primary" disabled={busy}>{t('保存设置','Save settings')}</button>
 </form>
}

type Interval=[number,number]
type WorkEvent={
 type:string,stage:string,span?:Interval,
 fields:{name:string,value:string,span:Interval}[],facts:Interval[]
}
const kinds:Record<string,string>={meeting:'会议',project:'项目',inspection:'检查',test:'测试',release:'发布',decision:'决策',retrospective:'复盘',incident:'问题',procurement:'采购',handoff:'交接',delivery:'交付',task:'任务',other:'其他',note:'笔记'}
const stages:Record<string,string>={scheduled:'已安排',held:'已举行',started:'已启动',active:'进行中',planned:'计划中',completed:'已完成',confirmed:'已确认',withdrawn:'已撤回',risk:'存在风险',resolved:'已解决',quoted:'已报价',ordered:'已下单',requested:'已提出要求',promised:'已承诺',received:'已签收',accepted:'验收通过',rejected:'已退回',cancelled:'已取消',reopened:'已重开',recorded:'已记录',unspecified:'未指定'}

function fieldLabel(key:string,t:(zh:string,en:string)=>string){
 if(key==='activity')return t('本次工作','Work performed')
 if(key==='waiting')return t('等待对方','Waiting on others')
 return key
}

function EventEvidence({item,t}:{item:Part,t:(zh:string,en:string)=>string}){
 const e=item.event
 if(!e)return null
 return <details className="eventEvidence">
  <summary>{t(kinds[e.type],e.type)} · {t(stages[e.stage],e.stage)} · {t('查看原文位置','Show source')}</summary>
  {e.span&&<p>{item.raw.slice(0,e.span[0])}<mark>{item.raw.slice(...e.span)}</mark>{item.raw.slice(e.span[1])}</p>}
  {e.fields.map(field=><div key={field.name}>{fieldLabel(field.name,t)} · <mark>{item.raw.slice(...field.span)}</mark>
   {field.value!==item.fields[field.name]&&<small>　{t('模型建议值 · 待核对','Suggested value · unverified')}　{field.value}</small>}</div>)}
  {e.facts.map((span,i)=><div key={i}>{t('事项分类待核对','Check classification')} · <mark>{item.raw.slice(...span)}</mark></div>)}
  <small>{t('仅核对了引文位置，事件和阶段仍需确认。','Only the excerpts are matched. Check the event and stage.')}</small>
 </details>
}

type Part={
 event?:WorkEvent,
 raw:string,project:string,template:string,evidence:string,new:boolean,corrected?:boolean,dismissed?:string[],
 fields:Record<string,string>,facts:{quote:string,kind:string}[],
 sources:{day:string,project:string,excerpt:string,corrected:boolean,ref:number}[]
}

export function EntryAI({w,text}:{w:any,text:string}){
 const t=w.word,selected=w.project||w.get(w.linked)?.p||w.guess(text)
 const [preview,show]=useState<{items:Part[],withheld?:number,steps?:{tool:string,count:number}[]}>()
 const items=preview?.items
 const [state,status]=useState('')
 const seq=useRef(0),last=useRef(text),timer=useRef<number|undefined>(undefined)
 const auto=w.model&&w.config.suggestDraft
 const memory=!!w.config.draftMemory
 function clear(){
  clearTimeout(timer.current)
  timer.current=undefined
  seq.current++
  show(undefined);status('')
 }
 async function request(automatic:boolean){
  clear()
  const id=seq.current
  status('pending')
  try{
   const answer=await w.call('suggest',{version:3,agent:true,draft:text,projects:w.projects,selected,automatic,memory,rev:w.rev})
   if(id!==seq.current)return
   if(answer.items.map((i:Part)=>i.raw).join('')!==text)throw Error('Source mismatch')
   show(answer);status('')
  }catch{if(id===seq.current)status('failed')}
 }
 useLayoutEffect(()=>{
  clear()
  if(last.current!==text&&text.trim()&&auto&&text.length<=14000)timer.current=window.setTimeout(()=>request(true),1400)
  last.current=text
  return ()=>{seq.current++;clearTimeout(timer.current)}
 },[text,selected,w.day,w.rev,auto,memory,w.model])
 useLayoutEffect(()=>{
  w.bindReview(()=>{
   if(timer.current!==undefined){request(true);return false}
   if(state==='pending')return false
   return items?.map(item=>({...item,project:item.new?'':item.project}))
  })
  return ()=>w.bindReview(undefined)
 })
 if(!text.trim())return null
 if(!w.here)return <button className="link" onClick={w.settings}>{t('本机版可用 AI 识别项目和模板','AI suggestions require the local server')}</button>
 function change(i:number,patch:Partial<Part>){
  show({...preview,items:items!.map((item,n)=>{
   if(i!==n)return item
   const next={...item,...patch,corrected:true}
   if(patch.facts){
    const removed=item.facts.filter(f=>!next.facts.some(v=>f.quote===v.quote))
    if(removed.length)next.dismissed=[...item.dismissed||[],...removed.map(f=>f.quote)]
   }
   if(item.event?.type==='delivery'&&patch.facts)next.event=undefined
   else if(next.event&&item.event)next.event={...item.event,fields:item.event.fields.filter(f=>Object.hasOwn(next.fields,f.name)),
    facts:item.event.facts.filter((_,j)=>next.facts.some(f=>f.quote===item.facts[j].quote))}
   return next
  })})
 }
 return <div className="entryAI" aria-live="polite">
  <div className="bar">
   {w.model?<button className="line" disabled={text.length>14000||state==='pending'} onClick={()=>request(false)}>{t('AI 识别','AI suggestions')}</button>:<button className="link" onClick={w.settings}>{t('配置模型以识别项目和模板','Set up AI project and template suggestions')}</button>}
   <small>{state==='pending'?t('正在识别…','Analyzing…'):state==='failed'?t('识别失败，草稿未变。可重试或直接保存。','No suggestion. Retry or save the original.'):items?t('保存时按下方预览归档，原文不变。','Save the preview and original together.'):w.model&&(text.length>14000?t('草稿超过 14000 字，请分段。','Split drafts over 14,000 characters.'):auto?t('自动识别已开启','Automatic suggestions on'):t('点按发送草稿和项目名','Send draft and project names on click'))}</small>
   {!!preview?.withheld&&<small role="status">{t('未通过复核的事项未加入预览，原文已保留。数量 ','Unverified items omitted. Original text retained. Count ')}{preview.withheld}</small>}
   {!!preview?.steps?.length&&<details className="draftLookups">
    <summary>{t('历史检索','History lookups')} · {preview.steps.length}</summary>
    {preview.steps.map((step,n)=><small key={n}>{n?t('补查','Follow-up'):t('初查','Initial')} · {step.count} {t('条新增片段','new excerpts')}</small>)}
   </details>}
   {(items||state==='pending')&&<button className="link" onClick={clear}>{t('忽略，仅保留原文','Dismiss and keep original')}</button>}
  </div>
  {items?.map((item,i)=><section className="suggestion" key={i}>
   {items.length>1&&<p><b>{i+1} / {items.length}</b>　{item.raw}</p>}
   <div className="bar">
    <label>{t('归入项目','File under')}
     <select value={item.new?'':item.project} onChange={e=>change(i,{project:e.target.value,new:false})}>
      <option value="">{t('未分类','Unassigned')}</option>
      {[...new Set<string>([...w.projects,item.project].filter(Boolean))].map(name=><option key={name}>{name}</option>)}
     </select>
    </label>
    <label>{t('模板名称','Template name')}
     <input value={item.template} maxLength={48} placeholder={t('普通记录','Plain note')} onChange={e=>change(i,{template:e.target.value})}/>
    </label>
   </div>
   {item.new&&<button className="line" onClick={()=>change(i,{new:false})}>{t('使用新项目','Use new project')} · {item.project}</button>}
   {Object.entries(item.fields).map(([key,value])=><div className="bar" key={key}>
    <b>{fieldLabel(key,t)}</b><span className="grow">{value}</span>
    <button className="link" onClick={()=>change(i,{fields:Object.fromEntries(Object.entries(item.fields).filter(([k])=>k!==key))})}>{t('移除','Remove')}</button>
   </div>)}
   {item.facts.map((f,j)=><div className="bar" key={j}>
    <select aria-label={t('事项分类','Fact type')} value={f.kind} onChange={e=>change(i,{facts:item.facts.map((v,n)=>n===j?{...v,kind:e.target.value}:v).filter(v=>v.kind)})}>
     {['todo','decision','risk','insight'].map(k=><option key={k} value={k}>{k==='todo'?t('我的待办','My task'):w.allKinds[k]}</option>)}
     <option value="">{t('忽略','Dismiss')}</option>
    </select><span>{f.quote}</span>
   </div>)}
   {item.event?.type==='delivery'&&<div className="bar">
    <small>{t('保存后，原文可核对的交付事件会参与项目状态跟踪。','Supported delivery statements can update project tracking when saved.')}</small>
    <button className="link" onClick={()=>change(i,{event:undefined})}>{t('不跟踪此事件','Skip event tracking')}</button>
   </div>}
   <EventEvidence item={item} t={t}/>
   {item.evidence&&<small>{t('依据','Evidence')} · {item.evidence}</small>}
   {item.sources.map(s=><details key={s.ref}><summary>{s.corrected?t('参考纠正','Correction'):t('参考历史','History')} · {s.project} · {s.day}</summary>{s.excerpt}</details>)}
  </section>)}
 </div>
}

export function SavedOrganisation({x,t}:{x:any,t:any}){
 const m=x.organised
 if(!m)return null
 return <>
 {['activity','waiting'].filter(k=>m.fields[k]).map(k=><div className="bar" key={k}>
  <small>{fieldLabel(k,t)}</small> {m.fields[k]}
 </div>)}
 <details className="suggestion">
  <summary>{m.template||t('工作记录','Work entry')} {m.count>1&&(' · '+(m.index+1)+'/'+m.count)} {m.corrected&&t(' · 已纠正',' · Corrected')}</summary>
  <EventEvidence item={m} t={t}/>
  {Object.entries(m.fields).filter(([k])=>k!=='activity'&&k!=='waiting').map(([k,v])=><div key={k}><small>{fieldLabel(k,t)}</small>　{String(v)}</div>)}
  <small>{t('原文依据','Evidence')} · {m.evidence}</small>
  {m.sources.map((s:any,i:number)=><div key={i}>{s.project} · {s.day}</div>)}
 </details></>
}
