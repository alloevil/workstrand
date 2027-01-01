// One atomic value contains notes and trash. Compare both legacy keys until migrated.
let browserSnapshot,trashSnapshot,inlineTrash=[],generation=null
const trashKey='workstrand.trash',workspaceKey='sagdesk1'
function loadBrowserRows(){
 browserSnapshot=localStorage.getItem(workspaceKey)
 trashSnapshot=localStorage.getItem(trashKey)
 const saved=JSON.parse(browserSnapshot??'[]')
 if(!Array.isArray(saved)&&(saved?.format!==1||!Array.isArray(saved.trash)))throw Error('Unknown workspace')
 const older=saved.unified?[]:JSON.parse(trashSnapshot??'[]')
 inlineTrash=[...(saved.trash||[]),...older].slice(0,30)
 const rows=normalize(Array.isArray(saved)?saved:saved.rows)
 inlineTrash=separateTrash(rows,inlineTrash)
 return rows
}
// A restored backup owns its original IDs. Keep colliding deleted drafts
// independently recoverable, including workspaces saved by older clients.
function separateTrash(rows,trash){
 const used=new Set(rows.map(x=>x.id))
 const reserved=new Set(trash.map(t=>t.note.id))
 return trash.map(t=>{
  let id=t.note.id
  if(used.has(id)){
   let n=0
   do{id=t.note.id+'-recovered-'+(++n)}while(used.has(id)||reserved.has(id))
  }
  used.add(id)
  return id===t.note.id?t:{...t,note:{...t.note,id}}
 })
}
function browserTrash(){return inlineTrash}
function addToTrash(rows,x){
 return [{note:x,at:new Date().toISOString()},...rows.filter(r=>r.note.id!==x.id)].slice(0,30)
}
function browserUsage(){
 const bytes=new Blob([browserSnapshot||'',trashSnapshot||'']).size
 return {size:(bytes/1048576).toFixed(2),count:inlineTrash.length}
}
function browserLock(fn){
 return navigator.locks?.request?navigator.locks.request('workstrand.sagdesk1',fn):fn()
}
function unchanged(){
 return localStorage.getItem(workspaceKey)===browserSnapshot&&localStorage.getItem(trashKey)===trashSnapshot
}
async function transaction(action){
 const db=await new Promise((resolve,reject)=>{
  const req=indexedDB.open('workstrand-trash-migration',1)
  req.onupgradeneeded=()=>req.result.createObjectStore('backup')
  req.onsuccess=()=>resolve(req.result)
  req.onerror=()=>reject(req.error)
 })
 try{
  return await new Promise((resolve,reject)=>{
   const tx=db.transaction('backup','readwrite')
   const req=action(tx.objectStore('backup'))
   tx.oncomplete=()=>resolve(req.result)
   tx.onabort=()=>reject(tx.error)
  })
 }finally{db.close()}
}
async function recoverMigration(){
 if(localStorage.getItem(trashKey)!=='migrating')return
 if(JSON.parse(localStorage.getItem(workspaceKey)??'[]').unified)localStorage.removeItem(trashKey)
 else{
  const original=await transaction(s=>s.get(trashKey))
  if(typeof original!=='string')throw Error('Missing trash snapshot')
  localStorage.setItem(trashKey,original)
 }
 await transaction(s=>s.delete(trashKey))
}
async function openBrowserWorkspace(){
 await recoverMigration()
 if(navigator.locks?.request){
  try{generation=(await transaction(s=>s.get('generation')))??0}
  catch{generation=null}
 }
 return loadBrowserRows().map(x=>x.taskMode?x:{...x,taskMode:'legacy'})
}
// Local storage updates may reach another tab after the lock is released.
async function reserveWrite(){
 const expected=generation
 const prior=await transaction(store=>{
  const read=store.get('generation')
  read.onsuccess=()=>{if((read.result??0)===expected)store.put(expected+1,'generation')}
  return read
 })
 if((prior??0)!==expected)return false
 generation=expected+1
 return true
}
async function migrateAtQuota(raw,error){
 if(generation===null)throw error
 await transaction(s=>s.put(trashSnapshot,trashKey))
 try{
  if(!unchanged())return false
  localStorage.setItem(trashKey,'migrating')
  try{localStorage.setItem(workspaceKey,raw)}
  catch(e){localStorage.setItem(trashKey,trashSnapshot);throw e}
  return true
 }finally{
  if(localStorage.getItem(trashKey)!=='migrating')await transaction(s=>s.delete(trashKey)).catch(()=>{})
 }
}
function commitWorkspace(rows,trash){
 return browserLock(async()=>{
  if(!unchanged())return false
  if(generation!==null&&(!await reserveWrite()||!unchanged()))return false
  const migrating=trashSnapshot!==null
  const raw=JSON.stringify(trash.length||migrating?{format:1,unified:true,rows,trash}:rows)
  let staged=false
  try{localStorage.setItem(workspaceKey,raw)}
  catch(e){
   if(e.name!=='QuotaExceededError'||!migrating)throw e
   if(!await migrateAtQuota(raw,e))return false
   staged=true
  }
  if(migrating)localStorage.removeItem(trashKey)
  browserSnapshot=raw
  trashSnapshot=null
  inlineTrash=trash
  if(staged)await transaction(s=>s.delete(trashKey)).catch(()=>{})
  return true
 })
}
function warnPendingWrite(event){event.preventDefault();event.returnValue=true}
function setSaving(active){
 busy=active
 if(active)window.addEventListener('beforeunload',warnPendingWrite)
 else window.removeEventListener('beforeunload',warnPendingWrite)
}
async function emptyTrash(){
 if(busy||!confirm(word('永久清空浏览器回收站？备份不包含已删除的记录。','Permanently empty browser trash? Backups exclude deleted entries.')))return
 setSaving(true)
 try{
  if(await commitWorkspace(data,[]))manage()
  else alert(word('其他窗口已更新，请刷新后重试。','Another tab saved changes. Reload first.'))
 }catch{alert(storageWarning())}
 finally{setSaving(false)}
}
function writeBrowserRows(next,removed,restored){
 if(restored&&!inlineTrash.some(t=>t.note.id===restored))return false
 const trash=removed?addToTrash(inlineTrash,removed):restored?inlineTrash.filter(t=>t.note.id!==restored):inlineTrash
 return commitWorkspace(next,separateTrash(next,trash))
}
function storageWarning(){return word('浏览器空间不足，操作未完成。请先备份，再到数据管理清理回收站。','Browser storage full. Back up your data and clear trash in Data settings.')}
// Use the same field walk for health checks, repair, exports and strict imports.
// Live writes alone may carry the same bad field of an existing record.
function dateIssues(x,old){
 const issues=[]
 function scan(note,prior,version){
  function inspect(target,key,prev,label){
   const value=target[key]
   if(calendarDay(value)||(typeof value==='string'&&prev?.[key]===value))return
   issues.push({target,key,value,label,version})
  }
  if(!version||note.day!==undefined)inspect(note,'day',prior,word('记录日期','Entry date'))
  for(const k of ['checks','ratings','reminders']){
   const items=note[k]??[]
   const key=k==='reminders'?'until':'day'
   items.forEach((item,i)=>{
    if(key==='until'&&item.until==='dismissed')return
    const kind=k==='checks'?word('待办核对','Task check'):k==='ratings'?word('提醒反馈','Feedback'):word('提醒截止','Reminder until')
    inspect(item,key,prior?.[k]?.[i],kind+' #'+(i+1))
   })
  }
  ;(note.decisions??[]).forEach((d,i)=>{
   for(const k of ['support','against'])if(d[k]){
    inspect(d[k],'day',prior?.decisions?.[i]?.[k],(k==='support'?word('支持证据','Supporting source'):word('反对证据','Counterevidence'))+' #'+(i+1))
   }
  })
 }
 scan(x,old,0)
 ;(x.versions??[]).forEach((v,i)=>scan(v,old?.versions?.[i],i+1))
 return issues
}
function checkDays(rows,baseline=[]){
 const prior=new Map(baseline.map(x=>[x.id,x]))
 const bad=rows.findIndex(x=>dateIssues(x,prior.get(x.id)).length)
 if(bad<0)return true
 alert(word('第 '+(bad+1)+' 条记录的日期无效，请检查原文和历史版本。未保存任何更改。',
  'Invalid date in entry '+(bad+1)+'. Check the entry and its history. No changes saved.'))
 return false
}
function correctDates(x,values){
 const copy=JSON.parse(JSON.stringify(x))
 const issues=dateIssues(copy)
 if(values.length!==issues.length||!values.every(calendarDay))throw Error('Invalid correction')
 let day
 issues.forEach(({target,key,value},i)=>{
  if(target===copy){day=values[i];return}
  target[key==='day'?'legacyDay':'legacyUntil']=value
  target[key]=values[i]
 })
 // Archive the original date only after repairing nested fields so that the
 // new snapshot cannot reintroduce invalid checks or reminder deadlines.
 return day?revise(copy,{...copy,day}):copy
}
// Stage corrections on the parsed backup only. The workspace is replaced
// once, after all notes pass validation and the user confirms the restore.
function repairImport(rows,start=0){
 for(let i=start;i<rows.length;i++){
  if(!dateIssues(rows[i]).length)continue
  return repairDates(rows[i],fixed=>{
   rows[i]=fixed
   return repairImport(rows,i+1)
  },word('修正备份日期','Correct backup dates')+' · '+(i+1)+' / '+rows.length)
 }
 if(!checkDays(rows))return
 if(confirm(word('已修正备份副本。替换当前数据？','Replace current data with the corrected backup?')))return save(rows)
 modal.close()
}
function repairDates(x,commit,title=word('修正日期','Correct dates')){
 const issues=dateIssues(x)
 openDialog('dates',title,{x,issues,commit:values=>{
  if(!values.every(calendarDay))return alert(word('请填写有效日期。','Enter valid dates.'))
  return commit(correctDates(x,values))
 }})
}
function repairEntry(x){
 repairDates(x,fixed=>{
  if(get(x.id)!==x)return alert(word('数据已变化，请重新打开。','Data changed. Reopen this entry.'))
  return save(data.map(y=>y===x?fixed:y))
 })
}
function backupText(rows){
 const text=JSON.stringify(rows)
 const copy=JSON.parse(text)
 if(new Set(copy.map(x=>x.id)).size!==copy.length||copy.some(x=>dateIssues(x).length))throw Error('Invalid backup')
 normalize(copy)
 return text
}
function prepareBackup(){
 const invalid=data.find(x=>dateIssues(x).length)
 if(invalid){repairEntry(invalid);return}
 try{return backupText(data)}
 catch{alert(word('备份校验失败，未导出。请检查记录格式。','Backup validation failed. Check entry formats before exporting.'))}
}
function exportBackup(){
 const text=prepareBackup()
 if(text)download('workstrand-backup.json',text)
}
function restoreNote(x){
 if(get(x.id)||!confirm(word('恢复这条记录及历史版本？','Restore this note with its revisions?')))return
 const commit=async note=>{
  if(get(note.id))return
  if(await save([note,...data],null,note.id)&&practice)deletedSample=deletedSample.filter(t=>t.note.id!==note.id)
 }
 return dateIssues(x).length?repairDates(x,commit):commit(x)
}
function validLinks(events){
 return Array.isArray(events)&&events.every(e=>e&&['accepted','dismissed','pending'].includes(e.action)&&
  typeof e.reason==='string'&&e.reason.length<=360&&typeof e.model==='boolean'&&typeof e.at==='string'&&Number.isFinite(Date.parse(e.at))&&
  Array.isArray(e.refs)&&e.refs.length===2&&e.refs.every(r=>r&&typeof r.id==='string'&&/^[a-zA-Z0-9-]+$/.test(r.id)&&
   typeof r.quote==='string'&&r.quote.length<=240&&typeof r.p==='string'&&Number.isSafeInteger(r.version)&&r.version>0&&['risk','insight'].includes(r.kind)))
}
function workTitle(){return word('Workstrand 事脉 · 本地工作日志与决策追踪','Workstrand · Local-first work journal and decision log')}
// Boundary between the plain JS editor and React views. No note content in HTML attributes.
if(globalThis.WSLocale){
 const zhLabels=['工作台','历史回顾','Wiki 文档','Agent 助手','项目知识']
 const enLabels=['Home','History','Wiki Document','Agent Assistant','Projects']
 enLabels.forEach((k,i)=>{label[i]=word(zhLabels[i],k)})
 Object.assign(allKinds,{decision:word('决策','Decision'),todo:word('待办','Task'),risk:word('风险','Risk'),insight:word('经验','Lesson')})
}
label.push(word('决策中心','Decisions'),word('项目总览','Overview'))
label.push(word('产品进度','Progress'))
keys.push('scales','chart','progress')
icons.progress='M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2M7 9l1 1 2-3m3 2h4M7 15l1 1 2-3m3 2h4'
icons.scales='M12 3v17M7 21h10M3 6h18M6 6l-4 8h8L6 6m12 0-4 8h8l-4-8M2 14q4 5 8 0m4 0q4 5 8 0'
icons.chart='M3 21V3m0 18h18M8 16v-5m5 5V6m5 10V9'
let runtimeState={},mount=null,launchArgs={},activeThread=[],demoThread=[]
let deletedSample=[],sampleReviews={}
function sampleWorkspace(){
 const rows=normalize(seed).map(x=>({...x,taskMode:'legacy'}))
 if(globalThis.workstrandDemoRows)rows.unshift(...normalize(globalThis.workstrandDemoRows(today,word)))
 const source=rows.find(x=>x.id==='trial-a')
 const curated={schema:1,lang:word('zh','en'),project:source.p,entries:[{id:source.id,day:source.day,version:1,kind:'decision',quote:source.body,verified:true}]}
 return [{id:'trial-wiki',p:source.p,wiki:true,demo:true,title:source.p+word(' · 项目要点',' · Project highlights'),time:'09:00',day:source.day,curated,
  body:window.WorkstrandUI.block(curated)+word('\n\n手写备注：复盘时请保留抽检样本。','\n\nPersonal note: Keep the test samples for review.')},...rows]
}
// Keep the API's ready state for completed drafts. The edition view needs
// a separate warning for a draft built from partially processed records.
function editionView(result){
 const pages=result.pages.map(page=>page.extraction?.partial
  ?{...page,fusion:{...page.fusion,partialExtraction:true}}:page)
 const partial=result.status==='ready'&&pages[0]?.extraction?.partial
 return {...result,pages,status:partial?'partial':result.status}
}
function sampleEdition(rows){
 const notes=['review1','review2'].map(id=>rows.find(x=>x.id===id))
 if(notes.some(x=>!x||x.versions?.length||x.decisions?.length))return null
 const variants=notes.map(x=>{
  const text=extract(x).items.find(o=>o.k==='decision')?.v
  return {text,refs:[{id:x.id,quote:text}]}
 })
 if(variants.some(v=>!v.text))return null
 return {status:'ready',pages:[{id:1,at:today+'T12:00:00',current:true,editable:true,reviews:sampleReviews,
  fusion:{status:'done',merged:1,conflicts:0},items:[{text:variants[0].text,refs:variants.flatMap(v=>v.refs),variants}]}]}
}
function goDesk(n,options={}){
 launchArgs=options
 nav(n)
}
function unmountDesk(){
 if(mount){mount.unmount();mount=null}
}
function desk(){
 if(page===5&&!knowledge.pages.some(v=>v.key===topic))topic=knowledge.pages[0]?.key||''
 const args=launchArgs
 launchArgs={}
 const here=local&&!practice
 const sandbox=practice
 const model=here&&modelReady
 const rows=data.filter(x=>practice||!x.demo)
 const revision=rev
 center.replaceChildren()
 $('grid').className='newViews'
 const trash=()=>practice?deletedSample:browserTrash()
 const memory=page===0||page===4?workMemory(datedRows,today,{view:eventView,dueDate,relativeDay,status:decisionStatus}):null
 mount=window.WorkstrandUI.mount(center,{
  memory,invalidDays,calendarDay,
  reviewEvent:source=>{
   launchArgs={reviewSource:source}
   book(source.x.p,'memory')
  },
  projectAnswer:(p,q,filter)=>projectAnswer(memory.projects.get(p),today,q,filter),
  clock,flowPreview:v=>engine.flow(v),
  reviewCandidate:async (x,accepted)=>{
   if(busy||sandbox!==practice||revision!==rev||get(x.id)!==x)return false
   const candidate=extract(x).candidate
   if(!candidate&&accepted!==null)return false
   const interpretation=accepted===null?undefined:{accepted,project:x.p,version:1+(x.versions?.length||0),day:x.day,candidate}
   const next={...x,interpretation}
   if(accepted&&!capture(next).items.some(o=>o.v===candidate.quote&&o.origin==='user'&&o.k==='todo'))return false
   return save(data.map(row=>row===x?next:row))
  },
  recordAction:async (item,type,title)=>{
   if(busy||sandbox!==practice||revision!==rev||get(item.x.id)!==item.x)return false
   if(!memory.projects.get(item.x.p)?.tasks.includes(item))return false
   const child={id:uid(),title,body:'',day:today,time:clock(),p:item.x.p,parent:item.x.id,
    createdAt:new Date().toISOString(),wiki:false,demo:!!item.x.demo}
   if(!child.demo)child.taskAction={workId:item.workId,action:type,quote:title,version:1+(item.x.versions?.length||0)}
   // A generated follow-up must bind to exactly the displayed task before saving.
   const view=replayEvents([...rows,child],today)
   const applied=view.events.filter(e=>e.source.x===child)
   if(applied.length!==1||applied[0].type!==type||applied[0].status!=='applied'||applied[0].workId!==item.workId)return false
   const ok=await save([child,...data])
   if(ok)tip(word('已记录后续，未发送消息','Follow-up logged. No message sent.'))
   return ok
  },
  activate:async (event,text,when)=>{
   const s=event.source,x=s.x
   if(busy||sandbox!==practice||revision!==rev||get(x.id)!==x||!memory.projects.get(x.p)?.events.includes(event))return false
   const task=conditionTask(event,text,when,today,word('待办：','TODO: '),capture)
   if(!task)return false
   const ok=await save([{...task,id:uid(),time:clock()},...data])
   if(ok)tip(word('已创建待办，可在原文中编辑或删除','Task created. Edit or delete its entry to revise it.'))
   return ok
  },
  linkEvent:async ({source:{x,v}},target)=>{
   if(busy||sandbox!==practice||revision!==rev||get(x.id)!==x)return false
   const eventLinks=(x.eventLinks||[]).filter(b=>b.text!==v)
   if(target)eventLinks.push({text:v,id:target.x.id,version:target.version,offset:target.offset,length:target.length})
   return save(data.map(y=>y===x?{...x,eventLinks}:y))
  },
  toggleEvent:async ({source:{x,v}})=>{
   if(busy||sandbox!==practice||revision!==rev||get(x.id)!==x)return false
   const ignored=new Set(x.ignoredEvents||[])
   if(!ignored.delete(v))ignored.add(v)
   return save(data.map(y=>y===x?{...x,ignoredEvents:[...ignored]}:y))
  },
  rateReminder:async (alert,useful)=>{
   const note=alert.source.x
   if(busy||sandbox!==practice||revision!==rev||get(note.id)!==note)return false
   const ratings=(note.ratings||[]).filter(r=>r.id!==alert.id)
   if(alert.useful!==useful)ratings.push({id:alert.id,day:today,useful})
   return save(data.map(x=>x===note?{...x,ratings}:x))
  },
  reminder:async (alert,until,restore=false)=>{
   const note=alert.source.x
   if(busy||sandbox!==practice||revision!==rev||get(note.id)!==note)return false
   const reminders=(note.reminders||[]).filter(r=>r.id!==alert.id)
   const value=restore&&['conditional','risk'].includes(alert.type)?today:until
   if(value)reminders.push({id:alert.id,until:value})
   const ok=await save(data.map(x=>x===note?{...x,reminders}:x))
   if(ok)tip(restore?word('提醒已恢复','Reminder restored'):until?word('已移至稍后查看','Moved to set aside'):word('已取消提醒','Reminder cancelled'))
   return ok
  },
  async commitFacts(proposal){
   if(!here||practice||busy||revision!==rev||proposal.rev!==revision)throw Error('stale')
   setSaving(true)
   try{
    await call('facts',{...proposal,confirm:true})
    const state=await call('state')
    readState(state)
    activeThread=[];answer=query='';refs=[];seq++
    launchArgs={facts:true,project:proposal.project}
    render()
   }finally{setSaving(false)}
  },
  ...journalState(rows),impactExample:globalThis.impactExample?.[uiLocale.startsWith('zh')?'zh':'en'],language:globalThis.WSLocale,page,args,rev:revision,here,model,config:here?runtimeState:{},today,word,decisionLabel,decisionStatus,decisionForm,
  checked,topicName,reportArchive,category,taskFlip,reviewChange,allKinds,resolveName,snapshotTopic,downloadTopic,modelDraft,
  topicKey:topic,chooseTopic:key=>{topic=key},publicDemo:!!globalThis.workstrandDemo,hosted:!globalThis.workstrandDemo&&!local&&!standalone,
  openFeature:(n,opts,demo)=>{
    if(demo&&!practice)switchWorkspace()
    if(n===4)return book(practice?demoProject:undefined,opts.tab)
    goDesk(n,(n===8||n===7&&opts.facts)&&practice?{...opts,project:demoProject}:opts)
  },
  group,bookTab:tabKey,rememberTab:k=>{tabKey=k},exportBook,
  projectHistory:q=>archive(group||'__none__','','','',q),
  applyRevision:async (doc,index,paragraph,suggestion)=>{
   if(!model||practice||page!==4||doc.p!==group||!doc.wiki||doc.curated||revision!==rev||rows.some(x=>get(x.id)!==x))return false
   const lines=doc.body.split('\n')
   if(lines[index]!==paragraph||!suggestion.refs?.length||!suggestion.text?.trim())return false
   lines[index]=suggestion.text
   const next=revise(doc,{...doc,body:lines.join('\n'),day:today,time:clock(),suggestion:{...suggestion,index,before:paragraph,at:new Date().toISOString()}})
   return save([next,...data.filter(x=>x!==doc)])
  },
  publishHighlights:async ({doc,body,next,conflict,changed})=>{
   if(!changed||conflict||!window.WorkstrandUI.validSection(next)||next.project!==group||page!==4||
      sandbox!==practice||rev!==revision||rows.some(x=>get(x.id)!==x))return false
   const base=doc||{id:uid(),wiki:true,p:group,title:nameOf(group)+word(' · 项目要点',' · Project highlights'),demo:sandbox}
   const target={...base,body,curated:next,day:today,time:clock()}
   const ok=await save([doc?revise(doc,target):target,...data.filter(x=>x!==doc)])
   if(ok)tip(word('Wiki 要点已更新','Wiki highlights updated'))
   return ok
  },
  briefAction:(p,kind,id,n)=>{
   launchArgs={project:p}
   if(kind==='task')return taskFlip(id,n)
   return reviewChange(id)
  },
  uid,resolvePerson,identityHistory,identityUpdate,
  editions:async p=>sandbox?sampleEdition(rows):editionView(await call('editions',{project:p})),
  reviewGroup:async d=>{
   if(!sandbox)return editionView(await call('edition-review',d))
   const prev=sampleReviews[d.group]||[]
   if((prev.at(-1)?.seq||0)!==d.head)throw Error()
   sampleReviews={...sampleReviews,[d.group]:[...prev,{seq:d.head+1,reason:d.reason,action:d.action,at:new Date().toISOString()}]}
   return sampleEdition(rows)
  },
  saveLink:async (event,opts)=>{
   if(sandbox!==practice||rev!==revision||rows.some(x=>get(x.id)!==x)||!validLinks([event]))return false
   const id=event.refs[0].id
   launchArgs={...opts,signals:true,links:true}
   const ok=await save(data.map(x=>x.id===id?{...x,linkReviews:[...(x.linkReviews||[]),event]}:x))
   if(!ok)launchArgs={}
   return ok
  },
  savePeople:async action=>{
   if(sandbox!==practice||rev!==revision||rows.some(x=>get(x.id)!==x))return false
   const changed=identityUpdate(rows,action,uid(),new Date().toISOString())
   const byId=new Map(changed.map(x=>[x.id,x]))
   launchArgs={people:true,project:action.project,notice:action.undo?'undone':'saved'}
   const ok=await save(data.map(x=>byId.get(x.id)||x))
   if(!ok)launchArgs={}
   return ok
  },
  practice,rows,extract,knowledge,call,nav,book,openTopic,tip,modal,changeDate,quickNote,manage,download,prepare,trace,
  annual:(p,y)=>{periodProject=p==='*'?'':p;selectRange(y+'-01-01',y+'-12-31');if(model)modelDraft(false);else summarizePeriod()},
  importDocument,importFiles,fusionLine,claimLine,
  newDocument:p=>{filter=p==='*'?'':p;edit(null,true)},
  newNote:()=>edit(),follow,switchWorkspace,goDesk,
  source:id=>get(id)?.wiki?edit(id):trace(id),
  thread:practice?demoThread:activeThread,
  rememberThread:t=>{if(sandbox)demoThread=t;else activeThread=t},
  draft:(title,text,p,refs=[])=>{const previous=filter;query=title;filter=p||'__none__';try{edit(null,true,text,refs)}finally{filter=previous}},
  snapshot:async until=>{
   if(here)return call('journal',{until})
   const at=Date.parse(until)
   const all=[...rows,...trash().filter(t=>Date.parse(t.at)>at&&!get(t.note.id)).map(t=>t.note)]
   return {rows:all.filter(x=>!x.createdAt||Date.parse(x.createdAt)<=at).map(x=>{
    const versions=x.versions||[],j=versions.findIndex(v=>Date.parse(v.archivedAt)>at)
    const v=j<0?x:versions[j]
    return {...v,id:x.id,identityLog:(v.identityLog||[]).filter(r=>Date.parse(r.at)<=at),versions:versions.slice(0,j<0?versions.length:j),decisions:(v.decisions||[]).filter(r=>Date.parse(r.at)<=at)}
   }),trash:trash().filter(t=>Date.parse(t.at)<=at&&!get(t.note.id))}
  },
  restore:restoreNote,
  replace:async(x,o,text,reason)=>{
   if(!text.trim()||!reason.trim()||x!==get(x.id))return false
   if(!extract({title:word('决定：','Decision: ')+text.trim(),body:''}).items.some(o=>o.k==='decision'))return tip(word('请写明肯定的决定，原判断尚未撤回。','Enter a definite decision. The previous one is unchanged.'))
   const id=uid(),at=new Date().toISOString(),line=word('决定：','Decision: ')+text.trim()
   const event={at,state:'withdrawn',version:(x.versions?.length||0)+1,quote:o.v,reason:reason.trim(),owner:'',options:'',reviewer:'',replacedBy:id}
   const next={id,title:line,body:word('变更原因：','Reason: ')+reason.trim(),day:today,time:clock(),p:x.p,parent:x.id,wiki:false,createdAt:at,replaces:{id:x.id,quote:o.v}}
   return save([next,...data.map(y=>y===x?{...y,decisions:[...(x.decisions||[]),event]}:y)])
  }
 })
}
function visibleNote(x){
 let text=x.title+'\n'+x.body
 for(const r of x.decisions||[])if(['withdrawn','stale'].includes(decisionStatus(x,r.quote)))text=text.replaceAll(r.quote,word('〔已排除〕','[excluded]'))
 return text
}
function askAgent(){
 const q=$('q').value.trim()
 if(q)goDesk(3,{q,use:!!$('ai')?.checked,send:true})
}
function captureTemplate(key,fields){
 const text={
  meeting:word('会议纪要\n参与人：@\n议题：\n决定：\n待办：','Meeting notes\nParticipants: @\nTopic: \nDecision: \nTODO: '),
  choice:word('方案评审\n备选：\n依据：\n决定：\n风险：','Review\nOptions: \nEvidence: \nDecision: \nRisk: '),
  retro:word('项目复盘\n预期：\n结果：\n经验：\n下一步：','Retrospective\nGoal: \nOutcome: \nLesson: \nNext step: ')
 }[key]
 if(!text)return
 const n=$('note')
 const filled=fields?text.split('\n').map((line,i)=>i&&fields[i-1]?line.replace(/@$/,'')+fields[i-1]:line).join('\n'):text
 n.value=(draft?draft+'\n':'')+filled
 n.focus();n.dispatchEvent(new Event('input',{bubbles:true}))
}
async function importDocument(el){
 const f=el.files[0]
 if(!f)return
 try{
  if(f.size>5242880)throw Error()
  const text=await new Promise((ok,fail)=>{const reader=new FileReader();reader.onload=()=>ok(reader.result.split(',')[1]);reader.onerror=fail;reader.readAsDataURL(f)})
  const result=await call('document',{ext:f.name.split('.').at(-1).toLowerCase(),data:text})
  query=f.name;edit(null,true,result.text)
 }catch{alert(word('需使用增强版。请检查文件格式和大小（5 MB 以内），扫描件不支持。','Requires Plus and a text document under 5 MB. Scans unsupported.'))}
}
function deleteMessage(){return word('移入回收站？浏览器保留最近 30 条，本地服务保留变更历史。','Move to trash? Browser retains 30 entries. Local server keeps history.')}

function references(x){
 const named=[...(x.title+'\n'+x.body).matchAll(/\[\[([^\]\n]{1,160})\]\]/g)].map(m=>m[1])
 return data.filter(y=>y.id!==x.id&&(practice||!y.demo)&&(named.includes(y.title)||y.id===x.link||y.id===x.parent))
}
function connections(x){
 const list=data.filter(y=>y.id!==x.id&&(practice||!y.demo)&&(y.link===x.id||y.parent===x.id||(y.title+'\n'+y.body).includes('[['+x.title+']]')))
 return [[word('引用','References'),references(x)],[word('反向链接','Backlinks'),list]]
}
function openDialog(type,title,props){
 if(type==='source')title+=extractionNotice(props.x.id)
 if(type==='setup'){
  const connected=local&&!practice
  props={...props,connected,call,applied:v=>{
   modelReady=!!(v.url&&v.name)
   Object.assign(runtimeState,{agentRole:v.role,agentUse:v.use,suggestDraft:v.auto,draftMemory:v.memory,runtime:v.runtime})
   const message=word('设置已保存','Settings saved')
   modal.close()
   render()
   tip(message)
  }}
 }
 releaseEditor()
 modal.replaceChildren()
 editorRoot=window.WorkstrandUI.dialog(modal,{t:word,type,title,close:()=>modal.close(),fields:reviewFields(),inspect:inspectSource,
  status:decisionStatus,label:decisionLabel,locale:uiLocale,stale:evidenceStale,review:decisionForm,get,trace,follow,edit,...props})
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
document.addEventListener('keydown',e=>{
 if(e.target.id==='note'&&e.key==='/'&&!e.isComposing&&!e.target.value){
  e.preventDefault()
  openDialog('template',word('选择模板','Choose template'),{choose:k=>{
   modal.close()
   if(k!=='/')return captureTemplate(k)
   $('note').value='/';$('note').focus();$('note').dispatchEvent(new Event('input',{bubbles:true}))
  }})
 }
})


async function reportArchive(){
 try{
  const result=await call('reports',{})
  openDialog('reports',word('自动报告','Automatic reports'),{reports:result.reports,claimLine,fusionLine})
 }catch(e){tip(e.message)}
}
async function backupKey(password,salt){
 const material=await crypto.subtle.importKey('raw',new TextEncoder().encode(password),'PBKDF2',false,['deriveKey'])
 return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:600000,hash:'SHA-256'},material,{name:'AES-GCM',length:256},false,['encrypt','decrypt'])
}
async function protect(bytes,password){
 const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12))
 const key=await backupKey(password,salt)
 const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv},key,bytes)
 return new Blob(['WS01',salt,iv,cipher],{type:'application/octet-stream'})
}
async function unlock(file,password){
 const bytes=new Uint8Array(await file.arrayBuffer())
 if(new TextDecoder().decode(bytes.slice(0,4))!=='WS01')throw Error()
 const key=await backupKey(password,bytes.slice(4,20))
 return crypto.subtle.decrypt({name:'AES-GCM',iv:bytes.slice(20,32)},key,bytes.slice(32))
}
function secureDialog(read){
 const title=read?word('恢复加密备份','Restore encrypted backup'):word('加密备份','Encrypted backup')
 openDialog('vault',title,{read})
 const go=$('vaultGo'),error=$('vaultError')
 go.onclick=async()=>{
  const password=$('pass1').value
  if(password.length<12||(!read&&password!==$('pass2').value)){error.textContent=word('密码过短或不一致','Password too short or mismatched');return}
  go.disabled=true
  try{
   if(read){
    const file=$('vaultFile').files[0]
    if(!file||file.size>40*1024*1024)throw Error()
    const buffer=await unlock(file,password)
    if(go.isConnected&&modal.open)await restore({files:[new Blob([buffer])]})
   }else{
    const text=prepareBackup()
    if(!text)return
    const blob=await protect(new TextEncoder().encode(text),password)
    if(blob.size>40*1024*1024){error.textContent=word('超过加密恢复上限 40 MB，请改用 JSON 备份。','Exceeds the 40 MB restore limit. Use JSON backup.');return}
    const link=document.createElement('a')
    link.href=URL.createObjectURL(blob);link.download='Workstrand-'+today+'.wsbk';link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),3000)
    if(go.isConnected)modal.close()
   }
  }catch{error.textContent=word('密码或文件无效，未恢复数据。','Invalid password or file. Nothing restored.')}
  finally{go.disabled=false}
 }
 modal.addEventListener('close',()=>go.parentElement?.querySelectorAll('input[type=password]').forEach(el=>el.value=''),{once:true})
}

function claimLine(a){
 const warn=a.conflict?word('〔疑似冲突 ','[Possible conflict ')+a.conflict+word('〕','] '):''
 const variants=a.variants?word(' 〔同义候选〕',' [Possible equivalents] ')+a.variants.slice(1).map(x=>x.text).join(' / '):''
 return warn+a.text+variants
}
function fusionLine(f){
 if(f?.partialExtraction){
  const {partialExtraction,...fusion}=f
  return word('本版为草稿，部分日志未完成提取或待办复核。','This draft includes entries with incomplete extraction or task review.')+(fusion.status?fusionLine(fusion):'')
 }
 if(!f||f.status==='skipped'||f.status==='off')return ''
 if(f.status==='partitioned')return (f.bridgeCalls?word(' · 跨分区候选对 ',' · Cross-window pairs ')+f.bridgePairs+word(' · 归组 ',' · Groups ')+f.bridgeHits:'')+(f.bridgeFailed?word(' · 跨分区复核未完成',' · Cross-window check incomplete'):'')+(f.vectorFallback?word(' · 向量不可用，使用文本召回',' · Text fallback'):'')+word(' · 分区比对 ',' · Compared in partitions ')+f.covered+'/'+f.total+word(' 项，未覆盖项保留原文',' claims. Unchecked items retained')+fusionLine({...f,status:'done'})
 if(f.status==='done')return word(' · 跨批归组 ',' · Grouped ')+f.merged+word(' · 疑似冲突组 ',' · Possible conflicts ')+f.conflicts+(f.blocked?word(' · 本地规则拦截归组 ',' · Groups blocked locally ')+f.blocked:'')
 return f.status==='limit'?word(' · 超出归组上限，保留分批结果',' · Grouping limit reached. Showing batch results.'):word(' · 归组未通过校验，保留分批结果',' · Grouping unavailable. Showing batch results.')
}

let editorRoot
function releaseEditor(){
 if(editorRoot){editorRoot.unmount();editorRoot=null}
}
if(typeof modal!=='undefined')modal.addEventListener?.('close',()=>{if(!modal.open)releaseEditor()})
function edit(id,w=false,body='',derivedRefs){
 const x=get(id)||{id:uid(),title:body?query:'',day:page===0?day:page===1&&from&&from===until?from:today,time:clock(),p:page===4?group:filter==='__none__'?'':filter||project,body,wiki:w}
 if(!id&&w&&derivedRefs)x.derivedRefs=derivedRefs.map(({id,quote})=>({id,quote}))
 if(id&&dateIssues(x).some(i=>i.target!==x))return repairEntry(x)
 const rows=data.filter(y=>practice||!y.demo)
 const links=connections(x)
 const heading=(id?word('编辑','Edit '):word('新建','New '))+(x.wiki?word('文档','document'):word('记录','entry'))+
  extractionNotice(id)
 releaseEditor()
 modal.replaceChildren()
 editorRoot=window.WorkstrandUI.editor(modal,{
  existing:!!id,journalRevision,repairDay:!calendarDay(x.day),x,word,rows,projects:[...new Set(rows.map(y=>y.p).filter(Boolean))],links,heading,inspect:inspectSource,
  close:()=>modal.close(),remove:()=>removeItem(id),
  commit:async(values,metadata)=>{
   if(id&&get(id)!==x)return tip(word('数据已变化，请重新打开。','Data changed. Reopen this entry.'))
   const next={...x,...values,p:values.p,day:x.wiki&&calendarDay(x.day)?today:values.day,link:x.wiki?undefined:values.link,knowledge:null,demo:practice}
   if(!x.wiki){
    next.captureMode='semantic'
    const r=journalRevision(x,next.title,next.body)
    if(r.changed){
     delete next.sourceRaw
     if(x.corrections)next.corrections=x.corrections.filter(c=>r.keep(c.text))
     if(x.closed)next.closed=x.closed.filter(r.keep)
     if(x.decisions)next.decisions=x.decisions.filter(d=>r.keep(d.quote))
    }
    if(metadata){
     const m=x.organised
     const corrected=!!(m?.corrected||metadata.edited||next.p!==x.p)
     const sources=r.anchored&&m?m.sources:[]
     if(!m||metadata.edited||r.changed||next.p!==x.p)next.organised={...(m||{batch:x.id,index:0,count:1}),raw:r.raw,template:metadata.template,
      fields:metadata.fields,facts:r.facts,evidence:r.evidence,sources,corrected,
      event:r.changed||JSON.stringify(metadata.fields)!==JSON.stringify(m?.fields)?undefined:m?.event}
    }else if(r.changed)delete next.organised
   }
   const saved=await save([id?revise(x,next):next,...data.filter(y=>y.id!==id)])
   if(saved&&skippedExtraction(next.id))tip(longNoteMessage())
   return saved
  }
 })
 if(!modal.open)modal.showModal()
}
let draftReview
function skippedExtraction(id){
 return local&&!practice&&runtimeState.tooLongIds?.has(id)
}
function extractionNotice(id){
 if(skippedExtraction(id))return word(' · 此前因长度跳过自动提取',' · Extraction previously skipped for length')
 if(local&&!practice&&runtimeState.taskLimitIds?.has(id))
  return word(' · 此前待办候选超限，请手动核对',' · Task review skipped due to size. Check manually.')
 return ''
}
function journalMirrorStatus(){
 const state=runtimeState.sagMirror
 if(state==='ready')return word(' · SAG 本机明文副本已同步',' · SAG local plain-text copy synced')
 if(state==='pending')return word(' · SAG 本机明文副本待同步',' · SAG local plain-text copy pending')
 if(state==='error')return word(' · SAG 副本同步失败，原文仍可用',' · SAG copy failed. Originals are available.')
 if(state==='cleanup-error')return word(' · SAG 本机副本未清除，请检查数据目录',' · SAG copy removal failed. Check the data folder.')
 return ''
}
function taskReviewStatus(){
 const count=runtimeState.taskLimitIds?.size
 const mode=autoAI&&runtimeState.largeTasks?word(' · 允许发送超过 80 条待办摘录',' · Over 80 task excerpts allowed'):''
 if(!count)return mode
 return mode+' · '+count+word(' 条记录因候选超限跳过待办核对，请手动检查',count===1?' note exceeded the task review limit. Check manually.':' notes exceeded the task review limit. Check manually.')
}
function longNoteMessage(){
 return word('原文已保存。超长记录未自动提取，请拆分或缩短后再保存。','Originals saved. Split or shorten long notes to run automatic extraction.')
}
function lengthStatus(){
 const count=runtimeState.tooLongIds?.size
 if(!count)return ''
 return ' · '+count+word(' 条记录因长度跳过自动提取',count===1?' long note skipped':' long notes skipped')+
  (autoAI?word('，当前字符上限 ',' · Character limit ')+runtimeState.extractLimit:'')
}
function splitMessage(){return word('已分条保存','Saved separately')}
function composeEntries(preview){
 const batch=uid()
 const parts=preview||[{raw:draft,project:project||get(linked)?.p||guess(draft)}]
 if(parts.map(part=>part.raw).join('')!==draft)throw Error('Stale draft')
 return parts.map((part,i)=>{
  const text=part.raw.trim(),title=text.split('\n')[0]
  const row={id:i?uid():batch,day,time:clock(),demo:practice,title,body:text.slice(title.length).trim(),
   p:part.project.trim(),link:linked,wiki:false,captureMode:'semantic'}
  if(!preview&&part.raw!==title+(row.body?'\n'+row.body:''))row.sourceRaw=part.raw
  if(preview){
   const {raw,template,fields,evidence,facts,corrected}=part
   if(part.dismissed?.length)row.corrections=part.dismissed.map(text=>({text,kind:''}))
   row.organised={raw,batch,index:i,count:parts.length,template,fields,evidence,facts,corrected:!!corrected,
    event:part.event,sources:part.sources.map(s=>({project:s.project,day:s.day,ref:s.ref}))}
  }
  return row
 })
}
function journalState(rows){
 const [a,b]=bounds(day,period)
 const names=[...new Set(rows.map(x=>x.p).filter(Boolean))]
 if(!names.includes(periodProject))periodProject=''
 if(page===1&&filter&&filter!=='__none__'&&!names.includes(filter))filter=''
 return {
  side,topbar,standalone,mobile:$('mobileNav'),label,keys,icons,search,toggleTheme,languageToggle,createProject,projects:names,
  logs:logs().filter(x=>practice||!x.demo),hasDemo:data.some(x=>x.demo),color,noteDraft:draft,project,linked,autoAI,day,period,periodProject,
  a,b,goPeriod,selectRange,turnPeriod,weekday,shift,bounds,shortDate,date,monthShift,archive,filtered,recap,
  replayEvents,periodWork,get,guess,linkDoc,add,fillExample,paperTitle,overviewText,ask,report,copyText,edit,help,captureTemplate,summarizePeriod,statusText,
  result:legacyAgent?{query,answer,refs}:null,backend:local&&!practice?backend:word('浏览器检索','Browser search'),
  history:{from,until,term,filter,kind,month},historySet:x=>{({from,until,term,filter,kind,month}=x)},
  settings:()=>openDialog('setup',word('AI 与 Agent 设置','AI & Agent settings'),{explain:true}),
  choose:p=>{if(p==='!')return createProject();project=p;remember();render()},
  periodFilter:p=>{periodProject=p;render()},
  write:writeDraft,bindReview:read=>{draftReview=read},
  related:(text,p)=>{
   const tokens=new Set(text.toLowerCase().match(/[a-z0-9]{3,}|[一-龥]{2}/g)||[])
   return rows.map(x=>{
    const str=(x.title+' '+x.body.slice(0,800)).toLowerCase()
    let score=p&&p===x.p?4:0
    for(const k of tokens)if(str.includes(k))score+=x.title.toLowerCase().includes(k)?3:1
    return {score,x}
   }).filter(v=>v.score>=3).sort((a,b)=>b.score-a.score).slice(0,2).map(v=>v.x)
  }
 }
}
