import {Preferences} from './EntryAI'
import React from 'react'
import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'

type DialogProps={w:any}
function Evidence({w}:DialogProps){
 const {x,t,history,fields}=w
 return <>{history.map((r:any,i:number)=><div key={i} className="decisionRecord"><b>{w.label(r.state)}</b> · v{r.version} · {new Date(r.at).toLocaleString(w.locale)}<p>{r.quote}</p>
 {['support','against'].map(k=>{
  const v=r[k]
  return v?<details key={k} className="audit"><summary>{k==='support'?t('支持证据','Supporting source'):t('反对证据','Counterevidence')} · v{v.version}{w.stale(v)&&t(' · 已变更或移除',' · Changed or removed')}</summary><p>{v.day} · {v.title}{'\n'}{v.body}</p>{w.get(v.id)&&<button className="link" onClick={()=>w.inspect(v.id)}>{t('查看当前版本','Current revision')}</button>}</details>:null
 })}
 {Object.keys(fields).map(k=><p key={k}><small>{fields[k]}</small>　{r[k]||t('未记录','Not recorded')}</p>)}</div>)}</>
}
function Review({w}:DialogProps){
 const {x,n,o,t,history,state,fields}=w
 return <><small>{x.day} · #{x.id} · v{1+(x.versions?.length||0)}</small><p className="quote">{o.v}</p>
 <button className="link" onClick={()=>w.trace(x.id,n)}>{t('返回完整原文','Back to source')}</button>
 <p className="sub">{t('核对说明由你填写。原文变化后需要重新核对。','Reviews are self-reported. Recheck after edits.')}</p>
 <label>{t('核对结果','Status')} <select id="outcome" defaultValue={state==='stale'?'pending':state}>{['pending','confirmed','withdrawn'].map(k=><option key={k} value={k}>{w.label(k)}</option>)}</select></label>
 {Object.keys(fields).map(k=><label key={k} style={{display:'block',marginTop:10}}>{fields[k]}{k==='reason'?<textarea id="reviewreason" rows={2}/>:<input id={'review'+k} maxLength={300} defaultValue={state!=='stale'&&k!=='reviewer'?history[0]?.[k]||'':''}/>}</label>)}
 {['support','against'].map(k=><label key={k} className="evidenceSelect">{k==='support'?t('支持证据','Supporting source'):t('反对证据','Counterevidence')}<select id={k} defaultValue={history[0]?.[k]?.id||''}><option value="">{t('未关联','Not linked')}</option>{w.others.map((v:any)=><option value={v.id} key={v.id}>{v.day} · {v.title.slice(0,65)}</option>)}</select></label>)}
 <button className="primary" onClick={w.onSave}>{t('追加核对记录','Append review')}</button><Evidence w={w}/></>
}
function Source({w}:DialogProps){
 const {x,t,f,text,start,item}=w
 const end=start>=0?start+item.v.length:0
 const options:Record<string,string>={'':t('不分类','No category'),decision:t('决策','Decision'),todo:t('待办','Task'),risk:t('风险','Risk'),insight:t('经验','Lesson')}
 const origin:Record<string,string>={rule:t('规则提取','Rule'),model:t('模型提取','Model'),user:t('已校正','Corrected')}
 return <div id="trace"><div className="bar centered"><b>{x.p}</b><small>{x.day} · {x.time} · v{1+(x.versions?.length||0)}</small><div className="grow"/><button className="soft" onClick={()=>w.edit(x.id)}>{t('编辑','Edit')}</button></div>
 <p className="quote">{start<0?text:<>{text.slice(0,start)}<mark>{text.slice(start,end)}</mark>{text.slice(end)}</>}</p>
 {(x.images||[]).map((v:string,i:number)=><img key={i} loading="lazy" className="localImage" alt={t('本地配图','Local attachment')} src={v}/>)}
 {w.links.map(([label,links]:any)=>links.length>0&&<details className="audit" key={label}><summary>{label} · {links.length}</summary>{links.map((y:any)=><button className="full" key={y.id} onClick={()=>w.inspect(y.id)}>{y.day} · {y.title}</button>)}</details>)}
 {f.items.some((o:any)=>o.k==='decision')&&<h3>{t('决策依据','Decision records')}</h3>}
 {f.items.map((o:any,n:number)=>o.k==='decision'&&<div key={n} className="audit"><button className={'receiptLabel '+w.status(x,o.v)} onClick={()=>w.review(x.id,n)}>{w.label(w.status(x,o.v))} ›</button><p>{o.v}</p></div>)}
 {!!w.history.length&&<details className="audit"><summary>{t('全部核对历史','All review events')} · {w.history.length}</summary><Evidence w={w}/></details>}
 {x.knowledge&&<p className="sub">{t('模型摘要','Model summary')} · {f.summary}</p>}
 {w.parent&&<button className="ref" onClick={()=>w.trace(w.parent.id)}>{t('前序','Previous')} · {w.parent.title}</button>}
 {w.children.map((y:any)=><button key={y.id} className="ref" onClick={()=>w.trace(y.id)}>{t('后续','Follow-up')} · {y.title}</button>)}
 <div className="bar"><button className="link" onClick={()=>w.follow(x.id)}>＋ {t('补充后续','Follow up')}</button><button className="link" onClick={w.timeline}>{t('查看项目时间线','Project timeline')}</button></div>
 <details className="audit centered"><summary>{t('校正分类','Adjust labels')} · {f.parts.length}</summary>
 {f.parts.map((v:string,j:number)=>{const match=f.items.find((o:any)=>o.v===v)
 return <div key={j} className="audit"><p>{v}</p><div className="bar"><small className="grow">{origin[match?.origin]||t('原文','Source')}</small><select aria-label={t('分类','Label')+(j+1)} id={'kind'+j} defaultValue={match?.k||''}>{Object.keys(options).map(k=><option key={k} value={k}>{options[k]}</option>)}</select></div></div>})}
 <button className="primary" onClick={w.onSave}>{t('保存分类','Save labels')}</button></details>
 {!!x.versions?.length&&<h3>{t('历史版本','Previous versions')}</h3>}{(x.versions||[]).map((v:any,j:number)=><details className="audit" key={j}><summary>v{j+1} · {v.day??(typeof v.legacyDay==='string'?v.legacyDay:'')} · {v.title}</summary><p>{v.body}</p><small>{new Date(v.archivedAt).toLocaleString(w.locale)}</small></details>).reverse()}</div>
}
function Data({w}:DialogProps){
 const t=w.t
 if(w.practice)return <><p>{t('这里的修改只在本次体验中有效，关闭网页后清除。','Demo changes last for this session.')}</p><button className="primary" onClick={w.exit}>{t('返回我的工作区','My workspace')}</button></>
 return <><p className="sub">{w.status}</p><p>{w.local?'data/desk.sqlite3 · '+(w.auto?t('新记录和修改的记录会发送到配置的模型。','New and updated notes go to your configured model.'):t('模型自动提取已关闭','Automatic extraction off')):t('数据保存在当前浏览器。更换设备前请备份。','Stored in this browser. Back up before switching devices.')}</p>
 {w.issues.length>0?<div className="audit" role="alert">
  <b>{t('备份前需修正日期','Correct dates before backup')} · {w.issues.length}</b>
  <p>{t('原日期会保留。请核对记录及历史版本。','Original values are retained. Check entries and their revisions.')}</p>
  {w.issues.map((x:any)=><button key={x.id} className="full" onClick={()=>w.repairEntry(x)}>{t('修正日期','Correct dates')} · {x.title}</button>)}
 </div>:<p className="sub">{t('当前记录和历史版本的日期检查通过。','Entry and revision date checks passed.')}</p>}
 {w.storageInfo&&<div className="bar">
  <small>{t('记录和回收站约占','Entries and trash use about')} {w.storageInfo.size} MiB · {t('已删除','Deleted')} {w.storageInfo.count}</small>
  {w.storageInfo.count>0&&<button className="line" onClick={w.emptyTrash}>{t('清空回收站','Empty trash')}</button>}
 </div>}
 {w.wiki&&<p>{t('自动专题会向模型发送项目历史记录。','Automatic editions send project history to your model.')}</p>}
 {w.retry&&<button className="full" onClick={w.retry}>{t('重试失败的整理','Retry extraction')}</button>}
 {w.encrypt&&[false,true].map(read=><button key={String(read)} className="full" onClick={()=>w.encrypt(read)}>{read?t('恢复加密备份','Restore encrypted backup'):t('加密备份','Encrypted export')}</button>)}
 <button className="full" onClick={w.graph}>{t('导出知识关系','Export graph')} JSON</button>
 <button className="full" onClick={w.markdown}>{t('导出 Markdown','Export Markdown')}</button>
 <button className="full" onClick={w.backup}>{t('备份 JSON','Back up JSON')}</button>
 <input type="file" hidden id="backup" accept=".json" onChange={e=>w.restore(e.currentTarget)}/><button className="full" onClick={()=>document.getElementById('backup')?.click()}>{t('恢复备份','Restore backup')}</button>
 {w.clear&&<button className="full" onClick={w.clear}>{t('清除示例数据','Remove sample data')}</button>}{w.hosted&&<a href="Workstrand.zip" download>{t('下载本地版（含接入说明）','Download the local app and guide')}</a>}</>
}
export function dialog(el:HTMLElement,w:any){
 const root=createRoot(el)
 const t=w.t
 flushSync(()=>root.render(<><div className="row"><h2 className="grow">{w.title}</h2><button aria-label={t('关闭','Close')} onClick={w.close}>×</button></div>
 {w.type==='source'?<Source w={w}/>:w.type==='review'?<Review w={w}/>:w.type==='data'?<Data w={w}/>:w.type==='follow'?<>
 <p className="quote">{w.x.title}</p><p className="sub">{t('新记录会关联以上原文，保留当时的判断。','The new entry links back to the original.')}</p>
 <input id="when" type="date" min={w.x.day} defaultValue={w.x.day>w.today?w.x.day:w.today}/><textarea id="more" rows={5} placeholder={t('发生了什么变化？原因是什么？','What changed and why?')}/>
 <div className="row"><span className="grow">{w.x.p}</span><button className="primary" onClick={w.onSave}>{t('保存后续','Save follow-up')}</button></div></>:<Extra w={w}/>}</>))
 return root
}

function Search({w}:DialogProps){
 const {t}=w,[term,set]=React.useState(''),q=term.trim().toLowerCase()
 const list=q?w.matches(q):w.recent
 const actions=[t('决策中心','Decisions'),t('项目总览','Overview'),t('记一笔','New note'),t('查历史','History'),t('待跟进','Open tasks')]
 return <><input id="term" type="search" autoComplete="off" value={term} onChange={e=>set(e.target.value)} placeholder={t('搜索项目、人物、记录和文档…','Find projects, people, notes or documents…')}/>
 <div id="hits"><div className="bar finderActions">{actions.map((name,i)=>name.toLowerCase().includes(q)&&<button key={i} className="soft" onClick={()=>{w.close();w.commands[i]()}}>{name}</button>)}</div>
 {q&&w.projects.filter((p:string)=>p.toLowerCase().includes(q)).map((p:string)=><button className="full" key={p} onClick={()=>{w.close();w.book(p)}}>{p}</button>)}
 <small>{q?list.length+t(' 条匹配',' results'):t('最近记录','Recent notes')}</small>
 {list.slice(0,50).map((x:any)=><button key={x.id} className="full searchRow" onClick={()=>w.inspect(x.id)}><span className="grow">{x.title}</span><small>{x.day}</small></button>)}</div></>
}
function Past({w}:DialogProps){
 const t=w.t,[day,change]=React.useState(w.today),[notes,set]=React.useState<any[]>([]),[error,tell]=React.useState('')
 React.useEffect(()=>{
  let cancelled=false
  tell('');set([])
  if(day)w.read(day).then((rows:any[])=>{if(!cancelled)set(rows)}).catch((e:any)=>{if(!cancelled)tell(e.message)})
  return ()=>{cancelled=true}
 },[day])
 return <><p className="sub">{w.hint}</p><input type="date" value={day} onChange={e=>change(e.target.value)}/>
 {error||(!notes.length?t('当时没有该专题的存档。','No topic snapshot on this date.'):notes.map(x=><div className="audit" key={x.id}><small>{x.day} · v{1+(x.versions?.length||0)}</small><p>{x.title}<br/>{x.body}</p>
 {w.get(x.id)&&<button className="link" onClick={()=>w.inspect(x.id)}>{t('打开当前原文','Current source')}</button>}</div>))}</>
}
export function ClaimStatus({claim,t,historical}:{claim:any,t:(zh:string,en:string)=>string,historical?:boolean}){
 if(historical)return <small className="receiptLabel pending">{t('历史快照 · 请重新核对','Historical snapshot · recheck')}</small>
 if(!claim.proof)return <small className="receiptLabel pending">{t('模型解读 · 待核对','Interpretation · check meaning')}</small>
 const proof=claim.proof
 const labels:Record<string,string[]>={decision:['人工确认','User confirmation'],work:['事项状态','Work status'],closed:['完成标记','Completion mark'],before:['日期先后','Date order']}
 const [zh,en]=labels[proof.frame.op]
 return <details className="claimStatus">
  <summary className="receiptLabel confirmed">{t('已按记录核验','Checked against records')} · {t(zh,en)}</summary>
  {proof.sources.map((s:any)=><small key={s.id}>{s.project} · {s.day} · #{s.id} · {s.field==='title'?t('标题','Title'):t('正文','Body')} [{s.span.join(', ')}) · {s.digest.slice(0,12)}</small>)}
  <p>{t('仅核对本次范围内的记录。原文是否真实仍需自行判断。','Checked within this selection. Source accuracy requires separate review.')}</p>
 </details>
}

function Claims({w,page}:{w:any,page:any}){
 return <>{w.fusionLine(page.fusion)}{page.items.map((o:any,j:number)=><div key={j} className="audit aiText"><ClaimStatus claim={o} t={w.t} historical={page.current===false}/><b>{w.claimLine(o)}</b>{o.refs.map((r:any,i:number)=><p key={i}>“{r.quote}” {w.get(r.id)?<button className="link" onClick={()=>w.inspect(r.id)}>{w.get(r.id).day} · {w.t('查看原文','Source')}</button>:'#'+r.id}</p>)}</div>)}</>
}
function Synthesis({w}:DialogProps){
 const t=w.t,[page,set]=React.useState<any>(),[msg,tell]=React.useState(''),[busy,wait]=React.useState(false)
 async function run(){
  wait(true);tell('')
  try{
   const r=await w.request()
   if(r.error==='size')tell(w.size)
   else if(!r.items.length)tell(t('没有可核对的引文，未生成草稿。','No verifiable quotes. No draft generated.'))
   else set(r)
  }catch{tell(t('生成失败，请检查模型连接或刷新记录后重试。','Check the model connection or reload.'))}finally{wait(false)}
 }
 return <><p>{w.scope}</p><p>{w.rows.length}{t(' 条记录的编号、日期、项目、标题、正文、决策核对状态和已完成事项将发送至配置的模型服务。',' notes will be sent to your configured model, including IDs, dates, projects, titles, text, decision statuses and completed tasks.')}</p>
 <details><summary>{t('查看范围','Check scope')}</summary>{w.rows.map((x:any)=><p key={x.id}>{x.day} · {x.title}</p>)}</details>
 <div aria-live="polite">{page?<><small>{t('引文已匹配，请复核结论。略过 ','Quotes matched. Check conclusions. Omitted ')}{page.omitted} · {t('批次','Batches')} {page.batches}</small>
 <Claims w={w} page={page}/><button className="primary" onClick={()=>w.exportPage(page,false)}>{t('导出 Markdown','Export Markdown')}</button>
 <button className="line" onClick={()=>w.exportPage(page,true)}>{t('存为 Wiki','Save as Wiki')}</button></>:<><button className="primary" disabled={busy} onClick={run}>{busy?t('正在整理并核对引文…','Checking quotes…'):t('生成草稿','Generate draft')}</button>{msg}</>}</div></>
}
function Extra({w}:DialogProps){
 const {type,t}=w
 switch(type){
 case 'dates':return <form onSubmit={e=>{
  e.preventDefault()
  w.commit(Array.from(e.currentTarget.querySelectorAll('input'),el=>el.value))
 }}>
  <b>{w.x.title}</b>
  <p>{t('请核对每个日期。保存后保留原值，取消不会修改记录。','Check each date. Saving retains the original values. Cancel to leave the entry unchanged.')}</p>
  {w.issues.map((item:any,i:number)=><label className="full" key={i}>
   {item.version?'v'+item.version:t('当前记录','Current entry')} · {item.label} · {String(item.value??'')}
   <input type="date" required max="9999-12-31"/>
  </label>)}
  <button type="submit" className="primary">{t('保存修正','Save corrections')}</button>
 </form>
 case 'search':return <Search w={w}/>
 case 'past':return <Past w={w}/>
 case 'synthesis':return <Synthesis w={w}/>
 case 'reports':return <><p className="sub">{t('AI 草稿。历史草稿链接到当前原文，使用前请重新核对。','AI drafts. Links open current notes. Recheck historical reports.')}</p>
 {w.reports.length?w.reports.map((v:any,i:number)=><details className="audit" key={i}><summary>{v.day} · {v.kind==='review'?t('周报','Weekly report'):t('每日洞察','Insights')} · {v.current?t('当前版本','Current'):t('历史草稿','Historical draft')}</summary><Claims w={w} page={v}/></details>):t('暂无报告。增强版可设置 AUTO_DIGEST，每天整理过去七天。','No reports. Set AUTO_DIGEST in Plus for rolling seven-day drafts.')}</>
 case 'brief':return <><p className="bookText">{w.text}</p><button className="primary" onClick={w.exportBrief}>{t('导出','Export')}</button><h3>{t('最近记录','Recent notes')}</h3>{w.notes.map((y:any)=><button key={y.id} className="full" onClick={()=>w.inspect(y.id)}>{y.day} · {y.title}</button>)}</>
 case 'vault':return <><p className="sub">{t('仅包含当前记录、文档与核对历史。请妥善保管密码，遗失后无法恢复。','Includes live entries, documents and their review histories. A lost password cannot be recovered.')}</p>
 {w.read&&<input type="file" id="vaultFile" accept=".wsbk"/>}<input type="password" id="pass1" autoComplete="new-password" placeholder={t('至少 12 个字符','12 characters minimum')}/>
 {!w.read&&<input type="password" id="pass2" autoComplete="new-password" placeholder={t('再次输入密码','Repeat password')}/>}<button id="vaultGo" className="primary">{w.title}</button><div role="alert" id="vaultError"/></>
 case 'link':return <><button className="full" onClick={()=>w.choose('')}>{t('解除关联','Unlink')}</button>{w.docs.map((x:any)=><button key={x.id} className="full" onClick={()=>w.choose(x.id)}>{x.title}</button>)}<button className="soft" onClick={()=>w.edit(null,true)}>{t('新建文档','New document')}</button></>
 case 'project':return <><p className="sub">{t('写下项目名称，保存第一条记录时创建。','The project will appear when you save its first note.')}</p><input id="newName" maxLength={72} placeholder={t('项目名称','Project name')} onKeyDown={e=>{
  if(e.key==='Enter'&&!e.nativeEvent.isComposing&&e.keyCode!==229){
   e.preventDefault()
   w.begin()
  }
 }}/><button className="primary" onClick={w.begin}>{t('写第一条记录','Write a note')}</button></>
 case 'template':return <>{[t('会议纪要','Meeting notes'),t('方案评审','Decision'),t('项目复盘','Retrospective'),t('输入 /','Insert /')].map((label,j)=><button key={j} className={j===3?'link':'full'} onClick={()=>w.choose(['meeting','choice','retro','/'][j])}>{label}</button>)}</>
 case 'copy':return <textarea readOnly value={w.text}/>
 case 'setup':return w.connected?<Preferences w={w}/>:<>{w.explain&&<p>{t('浏览器和示例空间不连接模型。请启动本机服务，在「AI 与 Agent 设置」中配置。','Browser and demo workspaces stay offline. Start the local server and open AI & Agent settings.')}</p>}<p>{t('本机版请运行 Model.bat 或 settings.bat、settings.sh，配置完整模型接口地址和模型名。网页版记录可从数据管理导出。','Use Model.bat or settings.bat / settings.sh to configure the endpoint and model. Transfer browser notes via Data management.')}</p>{w.hosted&&<a href="Workstrand.zip" download>Workstrand.zip</a>}</>
 case 'help':return <><p>{t('选择项目或用 #项目名 标记，用 @姓名 记录参与人。未指定项目时尝试匹配已知项目名。','Choose a project or add #project and @name. Existing project names can also be matched automatically.')}</p>
 <p className="welcome bookText">{t('#内容评审 与 @编辑乙 讨论\n决定：先验证发布流程。\n风险：样本量不足。\n待办：周三补齐十份样本。','#Design Reviewed with @EditorA.\nDecision: Check the publishing flow first.\nRisk: Limited samples.\nTODO: Add ten samples on Wednesday.')}</p>
 <p>{t('保存后打开「项目知识」核对来源、勾选待办或导出 Markdown。','Open Project knowledge to check sources, complete tasks and export Markdown.')}{w.auto?t('新记录还会发送到配置的模型服务，提取结果需要核对。','New records will also go to the configured model. Check the results.'):t('规则只识别标记和关键词。','Rules detect labels and keywords.')}</p></>
 default:return null
 }
}
