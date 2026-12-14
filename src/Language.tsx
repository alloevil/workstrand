import React,{useRef,useState} from 'react'
import {createPortal} from 'react-dom'

export function Language({w}:{w:any}){
 const t=w.word
 const {names,selected}=w.language
 const modal=useRef<HTMLDialogElement>(null)
 const [language,set]=useState(selected)
 const [answer,setAnswer]=useState(localStorage.getItem('workstrand.answer')||'')
 const [report,setReport]=useState(localStorage.getItem('workstrand.report')||'')
 const options=Object.keys(names).map(k=><option key={k} value={k}>{names[k]}</option>)
 const inherit=<option value="">{t('跟随界面','Same as interface')}</option>
 function open(){
  set(selected)
  setAnswer(localStorage.getItem('workstrand.answer')||'')
  setReport(localStorage.getItem('workstrand.report')||'')
  modal.current?.showModal()
 }
 return <><button className="langBtn" aria-label={t('语言','Language')} title={names[selected]} onClick={open}>
  <span aria-hidden="true">◎</span> {selected==='zh'?'简':selected==='zh-TW'?'繁':selected.toUpperCase()}
 </button>
 {createPortal(<dialog ref={modal} className="languagePanel" aria-labelledby="languageTitle">
  <h2 id="languageTitle">{t('语言','Language')}</h2>
  <label>{t('界面语言','Interface')}<select value={language} onChange={e=>set(e.target.value)}>{options}</select></label>
  <label>{t('AI 回答','AI answers')}<select value={answer} onChange={e=>setAnswer(e.target.value)}>{inherit}{options}</select></label>
  <label>{t('AI 报告','AI reports')}<select value={report} onChange={e=>setReport(e.target.value)}>{inherit}{options}</select></label>
  <p className="sub">{t('保留记录原文。切换界面语言会刷新页面。新增语言的部分功能使用英文。','Notes keep their original wording. Changing the interface reloads the page. Preview languages use fallbacks.')}</p>
  <div className="bar"><button className="line" onClick={()=>modal.current?.close()}>{t('取消','Cancel')}</button>
  <button className="primary" onClick={()=>{if(w.languageToggle(language,answer,report))modal.current?.close()}}>{t('应用','Apply')}</button></div>
 </dialog>,document.body)}</>
}
