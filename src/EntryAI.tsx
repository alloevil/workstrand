import React,{useEffect,useRef,useState} from 'react'

export function Preferences({w}:{w:any}){
 const t=w.t
 const [before,load]=useState<any>(),[v,set]=useState<any>({}),[message,say]=useState(''),[busy,wait]=useState(false)
 const error=t('保存或读取失败。检查地址、模型名及环境变量，重新打开设置再试。','Check the endpoint, model and environment overrides. Reopen settings to retry.')
 useEffect(()=>{
  w.call('preferences',{}).then((b:any)=>{
   load(b)
   set({url:b.url,name:b.name,role:b.role,runtime:b.runtime,auto:b.auto,use:b.use})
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
 <label>{t('运行框架','Runtime')}<select {...bind('runtime')}>{['basic','microsoft','pi','hermes'].map((r,i)=><option value={r} key={r}>{['Chat Completions','Microsoft Agent Framework','Pi Agent Core','Hermes Agent'][i]}</option>)}</select></label>
 <small>{t('其他框架需要在本机另装相应依赖。','Additional runtimes require local dependencies.')}</small>
 <label>{t('默认角色','Default role')}<select {...bind('role')}>{['research','knowledge','decision','review','proactive','meeting','librarian'].map((r,i)=><option key={r} value={r}>{t(['资料检索','知识整理','决策核查','工作报告','主动洞察','会议准备','知识检查'][i],['Research','Knowledge','Decisions','Report','Insights','Meeting','Quality'][i])}</option>)}</select></label>
 {toggle('use',t('提问时默认使用模型，发送问题和范围内的记录片段','Use model by default for questions and scoped excerpts'))}
 </fieldset>
 <fieldset disabled={busy}><legend>{t('工作日志','Work log')}</legend>
 {toggle('auto',t('输入停顿后自动识别项目和模板','Suggest a project and template after typing pauses'))}
 <small>{t('开启后，未保存的草稿和项目名称会发送到模型。建议需手动采纳。关闭后仍可点按识别。','Sends unsaved drafts and project names to the model. Review before applying. Manual suggestions remain available.')}</small>
 <small>{t('保存后提取','Extraction after save')} · {before.extract?'ON':'OFF'}　Wiki · {before.wiki?'ON':'OFF'}</small>
 <small>{t('后台任务可通过 settings.bat 或 settings.sh 修改后重启。','Configure background jobs via settings.bat or settings.sh and restart.')}</small>
 </fieldset>
 <div role="status">{message}</div>
 <button className="primary" disabled={busy}>{t('保存设置','Save settings')}</button>
 </form>
}

export function EntryAI({w,text}:{w:any,text:string}){
 const t=w.word,selected=w.project||w.get(w.linked)?.p||''
 const [result,show]=useState<any>(),[state,status]=useState('')
 const seq=useRef(0),last=useRef(text),timer=useRef<number|undefined>(undefined)
 const auto=w.model&&w.config.suggestDraft
 const applied=useRef('')
 function append(){
  w.captureTemplate(result.template,result.fields)
  applied.current=(document.getElementById('note') as HTMLTextAreaElement).value
 }
 const failed=t('识别失败，草稿未变。可重试或手动选择。','No suggestion available. Retry or select manually.')
 async function request(automatic:boolean){
  clearTimeout(timer.current)
  const id=++seq.current
  show(null);status(t('正在识别…','Analyzing…'))
  try{
   const answer=await w.call('suggest',{draft:text,projects:w.projects,selected,automatic})
   if(id===seq.current){show(answer);status('')}
  }catch{if(id===seq.current)status(failed)}
 }
 useEffect(()=>{
  show(null);status('')
  const edited=last.current!==text&&applied.current!==text
  applied.current=''
  last.current=text
  timer.current=edited&&text.trim()&&auto&&text.length<=14000?window.setTimeout(()=>request(true),1400):undefined
  return ()=>{clearTimeout(timer.current);seq.current++}
 },[text,selected,w.day,auto])
 if(!text.trim())return null
 if(!w.here)return <button className="link" onClick={w.settings}>{t('本机版可用 AI 识别项目和模板','AI suggestions require the local server')}</button>
 const kind=result?.template
 const label=kind==='meeting'?t('会议','Meeting'):kind==='choice'?t('决策','Decision'):t('复盘','Retro')
 const project=!selected&&result?.project
 return <div className="entryAI" aria-live="polite">
 <div className="bar">
 {w.model?<button className="line" disabled={text.length>14000} onClick={()=>request(false)}>{t('AI 识别','AI suggestions')}</button>:<button className="link" onClick={w.settings}>{t('配置模型以识别项目和模板','Set up AI project and template suggestions')}</button>}
 <small>{state||(w.model&&(text.length>14000?t('草稿超过 14000 字，请分段。','Split drafts over 14,000 characters.'):auto?t('自动识别已开启','Automatic suggestions on'):t('点按发送草稿和项目名','Send draft and project names on click')))}</small>
 </div>
 {result&&<><div className="bar">
 {project&&kind!=='none'&&<button className="primary" onClick={()=>{append();w.choose(project)}}>{t('同时采用','Apply both')}</button>}
 {project&&<button className="soft" onClick={()=>w.choose(project)}>{w.projects.includes(project)?t('采用项目','Use project'):t('使用新项目','Use new project')} · {project}</button>}
 {kind!=='none'&&<button className="soft" onClick={append}>{t('追加模板','Append template')} · {label}</button>}
 {!project&&kind==='none'&&<small>{t('未发现明确建议','No clear suggestion')}</small>}
 <button className="link" onClick={()=>show(null)}>{t('忽略','Dismiss')}</button></div>
 {kind!=='none'&&result.fields&&<div>{Object.entries(result.fields).map(([i,x])=><small key={i} style={{display:'block'}}>{t(({meeting:['参与人','议题','决定','待办'],choice:['备选','依据','决定','风险'],retro:['预期','结果','经验','下一步']} as any)[kind][i],({meeting:['Participants','Topic','Decision','TODO'],choice:['Options','Evidence','Decision','Risk'],retro:['Goal','Outcome','Lesson','Next step']} as any)[kind][i])} · {String(x)}</small>)}</div>}
 {result.evidence&&<small>{t('依据','Evidence')} · {result.evidence}</small>}</>}
 </div>
}
