type Fact={k:string,v:string,done?:boolean,flow?:{mode:string},ready?:unknown,when?:string,state?:string,workId?:string}
type Language='zh'|'en'
type Entry={id:string,day:string,version:number,kind:string,quote:string,verified:boolean,action?:string,when?:string,state?:string,workId?:string}
type Section={schema:1,lang:Language,project:string,entries:Entry[]}
type Note={id:string,title:string,p:string,day:string,body:string,wiki?:boolean,versions?:unknown[],curated?:Section,decisions?:{quote:string}[]}
const labels:Record<Language,Record<string,string>>={
 zh:{decision:'决策',todo:'待办',risk:'风险记录',insight:'经验',pending:'待核对',verified:'已核对',title:'项目要点',end:'项目要点结束'},
 en:{decision:'Decision',todo:'Open task',risk:'Risk noted',insight:'Lesson',pending:'Unverified',verified:'Verified',title:'Project highlights',end:'End of highlights'}
}
export function validSection(s?:Section){
 return !!s&&s.schema===1&&['zh','en'].includes(s.lang)&&typeof s.project==='string'&&Array.isArray(s.entries)&&s.entries.every(a=>a&&
  typeof a.id==='string'&&/^[a-z0-9-]+$/i.test(a.id)&&typeof a.day==='string'&&/^\d{4}-\d\d-\d\d$/.test(a.day)&&
  Number.isSafeInteger(a.version)&&a.version>0&&['decision','todo','risk','insight'].includes(a.kind)&&
  (a.when===undefined||typeof a.when==='string'&&/^\d{4}-\d\d-\d\d$/.test(a.when))&&
  (a.action===undefined||['waiting','promise','blocked','ready'].includes(a.action))&&
  (a.state===undefined||['rescheduled','reopened','returned','corrected','started','followed','resumed','received','rejected'].includes(a.state))&&
  (a.workId===undefined||typeof a.workId==='string')&&typeof a.quote==='string'&&!!a.quote.trim()&&!/[\r\n]/.test(a.quote)&&typeof a.verified==='boolean')
}
export function actionLabel(e:Pick<Entry,'state'|'action'>,lang:Language){
 return e.state==='started'?(lang==='zh'?'进行中':'In progress'):
  e.state==='received'?(lang==='zh'?'待验收':'Awaiting acceptance'):
  e.state==='rejected'?(lang==='zh'?'已退回待重交':'Awaiting replacement'):
  e.state==='resumed'?(lang==='zh'?'已恢复推进':'Resumed'):
  e.action==='ready'?(lang==='zh'?'可核对恢复':'Check readiness'):
  e.action==='blocked'?(lang==='zh'?'受阻':'Blocked'):
  e.state==='followed'?(lang==='zh'?'已催办，等待反馈':'Followed up, awaiting reply'):
  e.action?(lang==='zh'?'等待反馈':'Awaiting reply'):''
}
export function line(e:Entry,lang:Language){
 const l=labels[lang]
 const tag=actionLabel(e,lang)
 return '- '+l[e.kind]+(e.kind==='decision'?' · '+(e.verified?l.verified:l.pending):'')+' · '+e.quote+(tag?' · '+tag:'')+(e.when?' → '+e.when:
  ['returned','reopened'].includes(e.state||'')?(lang==='zh'?' · 期限待定':' · Date pending'):'')+'  ('+e.day+' · #'+e.id+' v'+e.version+')'
}
export function block(s:Section){
 const l=labels[s.lang]
 return ['## '+l.title+' · Workstrand',...s.entries.map(e=>line(e,s.lang)),'--- '+l.end+' · Workstrand ---'].join('\n')
}
export function plan(rows:Note[],project:string,lang:Language,extract:(x:any)=>{items:Fact[]},status:(x:any,q:string)=>string){
 const docs=rows.filter(x=>x.wiki&&x.p===project&&x.curated)
 const doc=docs[0],old=doc?.curated
 const entries:Entry[]=[]
 let excluded=0
 for(const x of rows){
  if(x.wiki||x.p!==project)continue
  const blocked=(x.decisions||[]).filter(r=>['withdrawn','stale'].includes(status(x,r.quote)))
  const text=x.title+'\n'+x.body
  for(const {k:kind,v:quote,done,state:phase,when,workId,flow,ready} of extract(x).items){
   if(!['decision','todo','risk','insight'].includes(kind))continue
   const state=status(x,quote)
   if(done||!text.includes(quote)||/[\r\n]/.test(quote)||['withdrawn','stale'].includes(state)||
      blocked.some(r=>quote.includes(r.quote)||r.quote.includes(quote))){excluded++;continue}
   entries.push({id:x.id,day:x.day,version:(x.versions?.length||0)+1,kind,quote,workId,state:phase,action:ready?'ready':flow?.mode,when:when||undefined,verified:kind==='decision'&&state==='confirmed'})
  }
 }
 entries.sort((a,b)=>a.day===b.day?(a.id===b.id?0:a.id<b.id?-1:1):a.day>b.day?-1:1)
 const valid=validSection(old)
 const next:Section={schema:1,lang:valid?old!.lang:lang,project,entries}
 const before=valid?block(old!):'',after=block(next)
 const at=doc&&before?doc.body.indexOf(before):-1
 const conflict=!!doc&&(docs.length!==1||!valid||old?.project!==project||at<0||at!==doc.body.lastIndexOf(before))
 const body=!doc?after:conflict?doc.body:doc.body.slice(0,at)+after+doc.body.slice(at+before.length)
 const prev=valid?old!.entries:[]
 const key=(e:Entry)=>JSON.stringify([e.id,e.version,e.day,e.kind,e.quote,e.verified,e.when,e.state,e.action])
 const minus=(a:Entry[],b:Entry[])=>{const set=new Set(b.map(key));return a.filter(e=>!set.has(key(e)))}
 const added=minus(entries,prev),removed=minus(prev,entries)
 const current=new Map(rows.map(x=>[x.id,x]))
 const reasons=removed.map(e=>{
  const x=current.get(e.id)
  if(!x||x.wiki||x.p!==project)return 'missing'
  const state=status(x,e.quote)
  if(state==='withdrawn'||state==='stale')return state
  if(e.version!==(x.versions?.length||0)+1)return 'edited'
  const fact=extract(x).items.find(f=>f.k===e.kind&&f.v===e.quote)
  if(fact?.done)return 'completed'
  if(fact&&e.kind==='decision'&&e.verified!==(state==='confirmed'))return 'review'
  return 'classification'
 })
 const changed=!!(added.length||removed.length||conflict)
 return {doc,body,added,removed,reasons,conflict,changed,next,excluded}
}
export type Plan=ReturnType<typeof plan>
