// Imports have no baseline. Live writes may carry an existing bad date only
// in the same field of the same stored record, never introduce a new one.
function checkDays(rows,baseline=[]){
 const prior=new Map(baseline.map(x=>[x.id,x]))
 const allowed=(value,old)=>calendarDay(value)||(typeof value==='string'&&value===old)
 function valid(x,old,archived=false){
  return ((archived&&x.day===undefined)||allowed(x.day,old?.day))&&
   (x.checks??[]).every((c,i)=>allowed(c.day,old?.checks?.[i]?.day))&&
   (x.ratings??[]).every((r,i)=>allowed(r.day,old?.ratings?.[i]?.day))&&
   (x.reminders??[]).every((r,i)=>r.until==='dismissed'||allowed(r.until,old?.reminders?.[i]?.until))&&
   (x.decisions??[]).every((d,i)=>['support','against'].every(k=>
    !d[k]||allowed(d[k].day,old?.decisions?.[i]?.[k]?.day)))
 }
 const bad=rows.findIndex(x=>{
  const old=prior.get(x.id)
  return !valid(x,old)||(x.versions??[]).some((v,i)=>!valid(v,old?.versions?.[i],true))
 })
 if(bad<0)return true
 alert(word('第 '+(bad+1)+' 条记录的日期无效，请检查原文和历史版本。未保存任何更改。',
  'Invalid date in entry '+(bad+1)+'. Check the entry and its history. No changes saved.'))
 return false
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
 const rows=normalize(seed)
 const source=rows.find(x=>x.id==='trial-a')
 const curated={schema:1,lang:word('zh','en'),project:source.p,entries:[{id:source.id,day:source.day,version:1,kind:'decision',quote:source.body,verified:true}]}
 return [{id:'trial-wiki',p:source.p,wiki:true,demo:true,title:source.p+word(' · 项目要点',' · Project highlights'),time:'09:00',day:source.day,curated,
  body:window.WorkstrandUI.block(curated)+word('\n\n手写备注：复盘时请保留抽检样本。','\n\nPersonal note: Keep the test samples for review.')},...rows]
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
 const key='workstrand.trash'
 const trash=()=>practice?deletedSample:JSON.parse(localStorage.getItem(key)||'[]')
 const memory=page===0||page===4?workMemory(datedRows,today,{view:eventView,dueDate,relativeDay,status:decisionStatus}):null
 mount=window.WorkstrandUI.mount(center,{
  memory,invalidDays,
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
  editions:async p=>sandbox?sampleEdition(rows):call('editions',{project:p}),
  reviewGroup:async d=>{
   if(!sandbox)return call('edition-review',d)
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
  draft:(title,text,p)=>{const previous=filter;query=title;filter=p||'__none__';try{edit(null,true,text)}finally{filter=previous}},
  snapshot:async until=>{
   if(here)return call('journal',{until})
   const at=Date.parse(until)
   const all=[...rows,...trash().filter(t=>Date.parse(t.at)>at&&!get(t.note.id)).map(t=>t.note)]
   return {rows:all.filter(x=>!x.createdAt||Date.parse(x.createdAt)<=at).map(x=>{
    const versions=x.versions||[],j=versions.findIndex(v=>Date.parse(v.archivedAt)>at)
    const v=j<0?x:versions[j]
    return {...v,id:x.id,identityLog:(v.identityLog||[]).filter(r=>Date.parse(r.at)<=at),versions:versions.slice(0,j<0?versions.length:j),decisions:(v.decisions||[]).filter(r=>Date.parse(r.at)<=at)}
   }),trash:trash().filter(t=>!get(t.note.id))}
  },
  restore:async x=>{
   if(get(x.id)||!confirm(word('恢复这条记录及历史版本？','Restore this note with its revisions?')))return
   if(await save([x,...data])&&!here){
    const keep=trash().filter(t=>t.note.id!==x.id)
    if(practice)deletedSample=keep
    else localStorage.setItem(key,JSON.stringify(keep))
   }
  },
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
function localTrash(x){
 const key='workstrand.trash'
 const rows=practice?deletedSample:JSON.parse(localStorage.getItem(key)||'[]')
 const next=[{note:x,at:new Date().toISOString()},...rows.filter(r=>r.note.id!==x.id)].slice(0,30)
 if(practice)deletedSample=next
 else localStorage.setItem(key,JSON.stringify(next))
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
function captureTemplate(key){
 const text={
  meeting:word('会议纪要\n参与人：@\n议题：\n决定：\n待办：','Meeting notes\nParticipants: @\nTopic: \nDecision: \nTODO: '),
  choice:word('方案评审\n备选：\n依据：\n决定：\n风险：','Review\nOptions: \nEvidence: \nDecision: \nRisk: '),
  retro:word('项目复盘\n预期：\n结果：\n经验：\n下一步：','Retrospective\nGoal: \nOutcome: \nLesson: \nNext step: ')
 }[key]
 if(!text)return
 const n=$('note')
 draft=n.value=(draft?draft+'\n':'')+text
 n.focus();remember();n.dispatchEvent(new Event('input',{bubbles:true}))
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
   $('note').value=draft='/';$('note').focus();remember();$('note').dispatchEvent(new Event('input',{bubbles:true}))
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
    const blob=await protect(new TextEncoder().encode(JSON.stringify(data)),password)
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
function edit(id,w=false,body=''){
 const x=get(id)||{id:uid(),title:body?query:'',day:page===0?day:page===1&&from&&from===until?from:today,time:clock(),p:page===4?group:filter==='__none__'?'':filter||project,body,wiki:w}
 const rows=data.filter(y=>practice||!y.demo)
 const links=connections(x)
 const heading=(id?word('编辑','Edit '):word('新建','New '))+(x.wiki?word('文档','document'):word('记录','entry'))
 releaseEditor()
 modal.replaceChildren()
 editorRoot=window.WorkstrandUI.editor(modal,{
  existing:!!id,repairDay:!calendarDay(x.day),x,word,rows,projects:projects(),links,heading,inspect:inspectSource,
  close:()=>modal.close(),remove:()=>removeItem(id),
  commit:values=>{
   if(id&&get(id)!==x)return tip(word('数据已变化，请重新打开。','Data changed. Reopen this entry.'))
   const next={...x,...values,p:values.p||(!x.wiki?guess(values.title+' '+values.body):''),day:x.wiki&&calendarDay(x.day)?today:values.day,link:x.wiki?undefined:values.link,knowledge:null,demo:practice}
   return save([id?revise(x,next):next,...data.filter(y=>y.id!==id)])
  }
 })
 if(!modal.open)modal.showModal()
}
function journalState(rows){
 const [a,b]=bounds(day,period)
 const names=[...new Set(rows.map(x=>x.p).filter(Boolean))]
 if(!names.includes(periodProject))periodProject=''
 return {
  side,topbar,mobile:$('mobileNav'),label,keys,icons,search,toggleTheme,languageToggle,createProject,projects:names,
  logs:logs().filter(x=>practice||!x.demo),hasDemo:data.some(x=>x.demo),color,noteDraft:draft,project,linked,autoAI,day,period,periodProject,
  a,b,goPeriod,selectRange,turnPeriod,weekday,shift,bounds,shortDate,date,monthShift,archive,filtered,recap,
  replayEvents,periodWork,get,guess,linkDoc,add,fillExample,paperTitle,overviewText,ask,report,copyText,edit,help,captureTemplate,summarizePeriod,statusText,
  result:legacyAgent?{query,answer,refs}:null,backend:local&&!practice?backend:word('浏览器检索','Browser search'),
  history:{from,until,term,filter,kind,month},historySet:x=>{({from,until,term,filter,kind,month}=x)},
  choose:p=>{if(p==='!')return createProject();project=p;remember();render()},
  periodFilter:p=>{periodProject=p;render()},
  write:v=>{draft=v;remember()},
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
