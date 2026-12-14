import React,{useState} from 'react'
import {roadmap,type Phase,type Item} from './progress'
function Trail(){
 const pine=(x:number,y:number,h:number,n:number)=><path key={n} transform={'translate('+x+' '+y+') scale('+h/40+')'} d="M0 0l-5 14 2-1-5 11 3-1-6 11 10-2v8h2v-8l10 2-6-11 3 1-5-11 2 1Z"/>
 return <svg className="progressArt" viewBox="0 0 580 208" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
  <defs><linearGradient id="sky" x1=".4" y1="0" x2=".4" y2="1"><stop stopColor="#dcece4"/><stop offset="1" stopColor="#fdf3d5"/></linearGradient>
  <linearGradient id="wash"><stop stopColor="var(--sky)"/><stop offset=".45" stopColor="var(--sky)" stopOpacity=".18"/><stop offset="1" stopColor="var(--sky)" stopOpacity="0"/></linearGradient>
  <pattern id="inkgrain" width="4" height="4" patternUnits="userSpaceOnUse"><circle cx="1" cy="2" r=".55" fill="#233a2a" opacity=".18"/></pattern></defs>
  <path fill="url(#sky)" d="M0 0h580v208H0z"/>
  <circle cx="397" cy="73" r="42" fill="#f3b067"/>
  <path d="M300 72h82m-31 5h-84m150-25h90M450 46h42" stroke="#fff9de" opacity=".8" strokeWidth="2"/>
  <path fill="#afcfc3" d="M0 180L144 123 207 100 237 103 290 77 317 87 342 82 380 98 399 95 435 83 477 59 490 62 521 46 547 53 580 34V208H0Z"/>
  <path fill="#73a698" d="M0 196Q63 147 176 138L231 119 267 122 323 104 396 124 440 108 463 104 517 78 544 81 580 66V208H0Z"/>
  <path fill="#e4ddaf" d="M210 130Q355 131 423 143L513 208H110Z"/>
  <path fill="#417f6c" d="M45 208Q128 124 249 134Q324 137 410 158L503 208Z"/>
  <g fill="#417f6c">{Array.from({length:55},(_,i)=>pine(131+i*4,139-13*Math.cos((i-22)*.06)-6*Math.sin(i*17),15+9*Math.cos(i*2),i))}</g>
  <path fill="#256653" d="M253 208Q274 176 365 155T580 97V208Z"/>
  <g fill="#256653">{Array.from({length:72},(_,i)=>pine(380+i*3,150-i*.65-17*Math.abs(Math.sin(i*2)),17+12*Math.abs(Math.sin(i)),i))}</g>
  <path fill="#f4e3ad" d="M409 129Q316 134 382 147C488 164 298 160 268 208H342C338 179 515 157 394 146Q334 134 409 129"/>
  <path fill="#10483f" d="M369 208Q471 170 499 171L580 139V208Z"/>
  <g fill="#10483f">{[[456,134,61],[484,106,81],[515,111,63],[536,79,94],[554,97,76],[574,60,109]].map(([x,y,h],i)=>pine(x,y,h,i))}</g>
  <path d="M300 39q6-2 10 4 5-7 12-6m-46 16q5-2 8 3 4-6 10-5m-42 9q4-1 7 3 2-5 8-4" stroke="#3b6f61" fill="none" strokeWidth="1.7" strokeLinecap="round"/>
  <path fill="url(#inkgrain)" d="M0 0h580v208H0z"/><path fill="url(#wash)" d="M0 0h580v208H0z"/>
 </svg>
}
const paths={done:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M7 12l3 3 7-7',partial:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 2v20M12 6h6M12 10h9m-9 4h9m-9 4h6',check:'M20 11a9 9 0 1 1-18 0 9 9 0 1 1 18 0M11 6v5l3 2m4 5 4 4',next:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',search:'M17 10A7 7 0 1 1 3 10a7 7 0 1 1 14 0m-2 5 6 6',download:'M12 3v11m-5-4 5 5 5-5M4 16v4h16v-4',plus:'M5 12h14M12 5v14',minus:'M5 12h14'}
function Mark({id}:{id:keyof typeof paths}){
 return <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[id]}/></svg>
}
export function Progress({w}:{w:any}){
 const t=w.word,items=roadmap(t),states:Phase[]=['done','partial','check','next']
 const text={done:t('已完成','Done'),partial:t('部分完成','Partial'),check:t('待验证','To verify'),next:t('未开始','Planned')}
 const [phase,set]=useState(''),[q,search]=useState(''),[group,pick]=useState(''),[expanded,open]=useState<string[]>([])
 const groups=Array.from(new Set(items.map(x=>x.group)))
 const matches=items.filter(x=>(phase==='open'?x.state!=='done':phase==='new'?x.newRelease:!phase||x.state===phase)&&(!group||x.group===group)&&[x.title,x.group,x.now,x.detail].join(' ').toLowerCase().includes(q.trim().toLowerCase()))
 const count=(s:Phase)=>items.filter(x=>x.state===s).length
 const toggle=(id:string)=>open(expanded.includes(id)?expanded.filter(v=>v!==id):[...expanded,id])
 const jump=(x:Item,demo=false)=>w.openFeature(x.page,x.args||{},demo)
 const [diagnostics,show]=useState<any>(null),[waiting,wait]=useState(false)
 async function test(model:boolean,jev=false){
  wait(true)
  try{const report=await w.call('acceptance',{model,jev});show({version:16,at:new Date().toISOString(),type:jev?'jev':model?'model':'offline',...report})}
  catch{show({error:true})}finally{wait(false)}
 }
 const reset=()=>{search('');pick('');set('')}
 const download=()=>w.download('Workstrand-V16.md','# Workstrand V16 · 2026-12-14\n\n'+matches.map(x=>'## '+text[x.state]+' · '+x.title+'\n\n'+x.now+'\n\n'+x.detail).join('\n\n'))
 return <div className="progressPage">
 <div className="progressHero"><Trail/><div className="heroText">
  <div className="releaseLine"><b>Workstrand V16</b><span>2026.12.14</span></div>
  <h1>{t('产品进度','Product progress')}</h1>
  <p>{t('方案有变，哪些任务值得复核？从一份测试计划开始。','See how a change in test scope affects a launch plan.')}</p>
  <div className="bar"><button className="primary" onClick={()=>jump(items.find(x=>x.id==='impact')!,true)}>{t('体验本版示例','Explore demo')}</button>
  <button className="heroExport" disabled={!matches.length} onClick={download}><Mark id="download"/>{t('导出清单','Export list')}</button></div>
 </div></div>
 {w.here&&<div className="card localChecks"><div className="bar"><b className="grow">{t('本机验收','Local checks')}</b>
 <button disabled={waiting} className="line" onClick={()=>test(false)}>{t('离线自检','Offline test')}</button>
 <button disabled={waiting} className="line" onClick={()=>test(false,true)}>{t('测试本机 JEV · 8017','Test local JEV · 8017')}</button>
 {w.model&&<button disabled={waiting} className="line" onClick={()=>test(true)}>{t('发送虚构样例测试模型','Test model with synthetic examples')}</button>}</div>
 <small>{t('自检使用临时数据库。模型测试仅发送虚构材料，结果不代表业务准确率。','Checks use a temporary database. Model tests use fictional data and do not measure production accuracy.')}</small>
 {waiting?<p role="status">{t('正在检查…','Running…')}</p>:diagnostics?.error?<p role="alert">{t('未完成，请查看本地服务窗口。','Test incomplete. Check the local console.')}</p>:diagnostics&&<><p>{diagnostics.platform||t('内网模型','Intranet model')} {diagnostics.python} {diagnostics.seconds?diagnostics.seconds+' s':''}</p>
 {diagnostics.type==='jev'&&<p>{diagnostics.medianMs!=null?t('延迟中位数 ','Median latency ')+diagnostics.medianMs+' ms':t('请检查本机 JEV 服务和 8017 端口。','Check local JEV on port 8017.')}{diagnostics.availableSystemMiB.every((x:any)=>x!=null)&&t(' · 系统可用内存（前后）',' · Free system memory (before/after) ')+diagnostics.availableSystemMiB.join(' → ')+' MiB'}</p>}
 <div className="bar">{Object.entries(diagnostics.checks).map(([k,v])=><span className="chip" key={k}>{v?'✓':'×'} {k}</span>)}<button className="link" onClick={()=>w.download('Workstrand-check.json',JSON.stringify(diagnostics,null,2))}>{t('导出结果','Export results')}</button></div></>}</div>}
 <div className="statusGrid">{states.map(k=><button key={k} data-state={k} aria-pressed={phase===k} onClick={()=>set(phase===k?'':k)}>
  <span><Mark id={k}/>{text[k]}</span><b>{count(k)}</b></button>)}</div>
 <div className="spectrum" aria-hidden="true">{states.map(k=><i data-state={k} key={k} style={{flex:count(k)}}/>)}</div>
 <div className="listTools"><div className="scopeTabs">{[['',t('全部','All')],['open',t('尚未完成','Remaining')],['new',t('本版更新','This release')]].map(([key,name])=><button key={key} aria-pressed={phase===key} onClick={()=>set(key)}>{name}</button>)}</div>
 <div className="featureFilters"><div className="featureSearch"><Mark id="search"/><input type="search" aria-label={t('搜索功能','Search features')} value={q} onChange={e=>search(e.target.value)} placeholder={t('搜索功能','Search features')}/></div>
 <select aria-label={t('功能模块','Module')} value={group} onChange={e=>pick(e.target.value)}><option value="">{t('全部模块','All modules')}</option>{groups.map(g=><option key={g}>{g}</option>)}</select></div></div>
 <div className="releaseTable">
  <div className="releaseCols"><b>{t('功能','Feature')} · {matches.length}/{items.length}</b><b>{t('状态','Status')}</b><b>{t('当前进展','Current scope')}</b><button onClick={()=>open(matches.length&&matches.every(x=>expanded.includes(x.id))?[]:matches.map(x=>x.id))}>{matches.length&&matches.every(x=>expanded.includes(x.id))?t('收起','Collapse'):t('展开全部','Expand all')}</button></div>
  {matches.map(x=>{
   const show=expanded.includes(x.id)
   return <div className="feature" key={x.id}>
    <button className="featureRow" aria-expanded={show} onClick={()=>toggle(x.id)}><span><b>{x.title}</b><small>{x.group}{x.newRelease?' · V16':''}</small></span><span className="stateTag" data-state={x.state}><Mark id={x.state}/>{text[x.state]}</span><span className="scopeText">{x.now}</span><Mark id={show?'minus':'plus'}/></button>
    {show&&<div className="featureDetail"><b>{x.state==='done'?t('使用说明','How to use'):x.state==='check'?t('待验证项','Validation'):t('下一步','Next step')}</b><p>{x.detail}</p>
     <div className="bar">{x.page!==undefined&&<button className="line" onClick={()=>jump(x)}>{t('打开功能','Open feature')}</button>}
     {x.page!==undefined&&!w.practice&&<button className="link" onClick={()=>jump(x,true)}>{t('用示例体验','Use demo data')}</button>}
     {x.id==='win'&&w.hosted&&<a className="line" href="Workstrand-Win64.zip" download><Mark id="download"/>Windows x64</a>}
     {x.id==='release'&&w.hosted&&<a className="line" href="Workstrand.zip" download><Mark id="download"/>{t('源码','Source')}</a>}</div>
    </div>}
   </div>
  })}
  {!matches.length&&<div className="starter"><h3>{t('没有匹配的功能','No matching features')}</h3><button className="line" onClick={reset}>{t('清空筛选','Clear filters')}</button></div>}
 </div>
 <div className="progressFoot">{t('按功能项计数，部分完成和待验证均计入尚未完成。','Counts are by feature. Remaining includes partial and unverified items.')} {w.hosted&&<><a href="Workstrand-Win64.zip" download>Windows x64</a><a href="Workstrand.zip" download>{t('下载源码','Source code')}</a></>}</div>
 </div>
}
