
const word=(cn,en)=>globalThis.WSLocale?globalThis.WSLocale.translate(cn,en):english?en:cn
const stateKey=()=> 'workstrand.'+(practice?'sample.':local?'server.':'web.')+'draft.'+day
const sampleDraft=new Map()
function remember(){
 try{
  const saved=draft?JSON.stringify({draft,project,linked}):''
  if(practice)sampleDraft.set(stateKey(),saved)
  else if(saved)sessionStorage.setItem(stateKey(),saved)
  else sessionStorage.removeItem(stateKey())
  if($('saved'))$('saved').textContent=draft?word('本页草稿已存','Draft saved'):''
 }catch{if($('saved'))$('saved').textContent=word('未存草稿','Draft not saved')}
}
function recall(){
 let o={}
 try{o=JSON.parse((practice?sampleDraft.get(stateKey()):sessionStorage.getItem(stateKey()))||'{}')}catch{}
 draft=o.draft||'';project=o.project||'';linked=get(o.linked)?.id||''
}
// Recheck local time on input as well as on wake. Timers can be throttled.
// A draft stays on its original day. An empty editor follows today's date.
function syncDay(){
 const next=date()
 if(next===today)return false
 if(day===today&&!draft){
  const selection={project,linked}
  day=next
  recall()
  if(!draft)({project,linked}=selection)
 }
 today=next
 return true
}
function writeDraft(value){
 const changed=!draft&&syncDay()
 const note=$('note')
 // A draft for the destination date may already exist (future entry).
 draft=changed&&draft?draft+'\n'+value:value
 if(note.value!==draft)note.value=draft
 remember()
 if(changed){
  // Do not unmount React while it is dispatching the input event.
  setTimeout(()=>{
   if(note!==$('note')||modal.open)return
   const focused=document.activeElement===note
   render()
   if(focused)$('note').focus()
  },0)
 }
}
function quickNote(){
 period='day';periodProject=''
 side.classList.remove('open');modal.close()
 if(day!==today){remember();day=today;recall()}
 nav(0);const n=$('note');n.focus();n.setSelectionRange(draft.length,draft.length)
}
function createProject(){
 openDialog('project',word('开始一个项目','Start a project'),{begin:beginProject})
 $('newName').focus()
}
function beginProject(){
 const p=$('newName').value.trim()
 if(!p||p==='!'||p==='__none__')return $('newName').focus()
 if(draft&&project&&project!==p&&!confirm(word('将当前草稿归到新项目吗？','Move this draft to the new project?')))return
 period='day';project=p;modal.close();nav(0);$('note').focus();remember()
}
function toggleTheme(){
 const mode=document.documentElement.dataset.theme==='dark'?'light':'dark'
 document.documentElement.dataset.theme=mode
 localStorage.setItem('wsTheme',mode)
}
function findOverlay(){
 openDialog('search',word('搜索与快捷操作','Search and commands'),{
  matches:q=>matches(q).filter(x=>practice||!x.demo),recent:logs().filter(x=>practice||!x.demo).slice(0,5),
  projects:projects(),book,commands:[()=>nav(7),()=>nav(8),quickNote,()=>archive(),()=>archive('','','','todo')]
 })
 $('term').focus()
}
function taskFlip(id,n){
 const x=get(id),item=extract(x).items[n]
 if(item.done&&item.update)return book(x.p,'memory')
 flip(id,n).then(ok=>{
  if(!ok)return
  tip(word('待办已更新','Task updated'),()=>undoTask(id,n))
 })
}
async function undoTask(id,n){tip('');if(get(id)&&extract(get(id)).items[n]?.k==='todo')await flip(id,n)}
document.addEventListener('keydown',e=>{
 if(e.key==='Escape')side.classList.remove('open')
 if(!modal.open&&(e.metaKey||e.ctrlKey)&&e.shiftKey&&e.key.toLowerCase()==='l'){e.preventDefault();quickNote()}
})
document.addEventListener('click',e=>{
 if(side.classList.contains('open')&&!e.target.closest('aside,header'))side.classList.remove('open')
})

// Period navigation uses local calendar days, including across DST changes.
let period='day',spanStart='',spanEnd='',periodProject='',pickerMonth=''
function monthShift(d,delta){
 const obj=dayObj(d),n=obj.getDate()
 obj.setDate(1);obj.setMonth(obj.getMonth()+delta)
 const end=new Date(obj.getFullYear(),obj.getMonth()+1,0).getDate()
 return date(Math.min(n,end)-1,obj)
}
function bounds(d,mode){
 if(mode==='week'){
  const first=shift(d,-((dayObj(d).getDay()+6)%7))
  return [first,shift(first,6)]
 }
 if(mode==='month'){
  const first=d.slice(0,7)+'-01'
  return [first,shift(monthShift(first,1),-1)]
 }
 return mode==='range'?[spanStart,spanEnd]:[d,d]
}
function goPeriod(mode,d=day){
 if(!d||d<'1000-01-01'||d>'9999-12-31')return
 remember();day=d;period=mode;recall();modal.close();nav(0)
}
function turnPeriod(n){
 if(period==='range'){
  const len=1+Math.round((dayObj(spanEnd)-dayObj(spanStart))/86400000)
  spanStart=shift(spanStart,n*len);spanEnd=shift(spanEnd,n*len)
  return goPeriod('range',spanStart)
 }
 goPeriod(period,period==='month'?monthShift(day,n):shift(day,period==='week'?7*n:n))
}
function shortDate(d,opts={month:'short',day:'numeric'}){return dayObj(d).toLocaleDateString(uiLocale,opts)}
function selectRange(a,b){
 if(!a||!b||a>b||a<'1000-01-01'||b>'9999-12-31'){
  tip(word('请填写有效的起止日期，结束日期不能早于开始日期。','Enter valid dates in chronological order.'));return
 }
 spanStart=a;spanEnd=b;goPeriod(a===b?'day':'range',a)
}
function periodRows(){
 const [a,b]=bounds(day,period)
 return logs().filter(x=>x.day>=a&&x.day<=b&&(!periodProject||x.p===periodProject))
}
function summarizePeriod(){
 const list=periodRows().filter(x=>practice||!x.demo),[a,b]=bounds(day,period)
 const scoped=periodWork(logs().filter(x=>practice||!x.demo),a,b,periodProject,today)
 if(!list.length&&!scoped.changes.length&&!scoped.tasks.length)return tip(word('没有可汇总的记录','No entries to summarize'))
 const title=({week:word('工作周报','Weekly report'),month:word('工作月报','Monthly report'),range:word('工作回顾','Work review')})[period]
 const items=[...new Set(list.map(x=>x.p))].map(p=>'【'+nameOf(p)+'】\n'+list.filter(x=>x.p===p).map(x=>x.day+'  '+(typeof visibleNote==='function'?visibleNote(x):x.title+' '+x.body)).join('\n')).join('\n\n')
 const tasks=scoped.tasks.map(o=>'• '+nameOf(o.x.p)+' · '+o.v+
  (o.carry?word('（上期转入）',' (carried over)'):'')+
  (o.due?word(' · 本期到期',' · Due this period'):'')+
  (o.state==='started'?word(' · 进行中',' · In progress'):o.state==='received'?word(' · 待验收',' · Awaiting acceptance'):o.state==='rejected'?word(' · 已退回待重交',' · Awaiting replacement'):o.state==='resumed'?word(' · 已恢复推进',' · Resumed'):o.state==='followed'?word(' · 已催办，等待反馈',' · Followed up, awaiting reply'):o.ready?word(' · 可核对恢复',' · Check readiness'):o.flow?.actor?word(' · 等待反馈',' · Awaiting reply'):o.flow?.dependency?word(' · 阻塞',' · Blocked'):'')+
  (['reopened','returned'].includes(o.state)?word('（待定日期）',' (date pending)'):o.when?' → '+o.when:''))
 const changes=scoped.changes.map(c=>c.day+' · '+nameOf(c.x.p)+' · '+(c.done?word('手动完成','Checked'):word('撤销勾选','Unchecked'))+' · '+c.quote)
 const sources=[...new Set([...list,...scoped.tasks.map(o=>o.x),...scoped.changes.map(c=>c.x)])]
 run(title+' · '+a+' – '+b,sources,(practice?word('示例数据\n','Sample data\n'):'')+items+
  (changes.length?'\n\n'+changes.join('\n'):'')+(tasks.length?'\n\n'+word('待跟进','Open tasks')+'\n'+tasks.join('\n'):''),false,true)
}
