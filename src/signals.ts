// Local suggestions only. Keep source language and match explicit statements.
type Fact={k:string,v:string}
type Review={version:number,quote:string,state:string,reason:string,at:string,replacedBy?:string,owner?:string,reviewer?:string,options?:string}
type Note={id:string,title:string,p:string,day:string,body:string,wiki?:boolean,versions?:unknown[],decisions?:Review[],replaces?:{id:string,quote:string}}
type Extract=(x:any)=>{items:Fact[]}
type Status=(x:any,q:string)=>string
type Mention={x:Note,quote:string}
type LinkGroup={kind:string,name:string,mentions:Mention[],projects:Set<string>}
export function discover(notes:Note[],extract:Extract,status:Status){
 const index=new Map<string,LinkGroup>()
 for(const x of notes){
  if(!x.p||x.wiki)continue
  const text=x.title+'\n'+x.body
  const retired=(x.decisions||[]).filter(e=>['withdrawn','stale'].includes(status(x,e.quote))).map(e=>e.quote)
  function add(kind:string,name:string,quote:string){
   if(!text.includes(quote)||retired.some(v=>quote.includes(v)||v.includes(quote)))return
   const norm=name.normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase()
   if(norm.length<(kind==='org'?2:4)||/^(未知|待定|不详|无|其他|unknown|none|tbd|n\/a)$/i.test(norm))return
   const key=JSON.stringify([kind,norm])
   let g=index.get(key)
   if(!g){g={kind,name,mentions:[],projects:new Set()};index.set(key,g)}
   if(g.mentions.at(-1)?.x===x)return
   g.mentions.push({x,quote});g.projects.add(x.p)
  }
  for(const m of text.matchAll(/(?:^|[\n。；;！!])\s*((?:机构|厂商|公司|组织|vendor|company|org)\s*[:：]\s*([^，。；;,\n]{1,60})(?=[，。；;,\n]|$))/gi))add('org',m[2].trim(),m[1].trim())
  for(const o of extract(x).items)if(o.k==='risk'||o.k==='insight'){
   const name=o.v.replace(/^(?:风险|问题|经验|教训|risk|lesson|insight)\s*[:：]\s*/i,'')
   add(o.k,name,o.v)
  }
 }
 return [...index.values()].filter(g=>g.projects.size>=2).sort((a,b)=>b.projects.size-a.projects.size||b.mentions.length-a.mentions.length)
}
export function events(notes:Note[],extract:Extract,status:Status){
 type Event={day:string,at:string,x:Note,quote:string,kind:string,review?:Review,missing:boolean,current:string}
 const result:Event[]=[],pool=new Map(notes.map(x=>[x.id,x]))
 for(const x of notes){
  if(x.wiki)continue
  const quotes=new Set(extract(x).items.filter(o=>o.k==='decision').map(o=>o.v))
  for(const quote of quotes){
   // The replacement is written in the title. Extra decisions in its body are independent.
   const replaced=x.title.trim().startsWith(quote)?x.replaces:undefined
   const from=replaced&&pool.get(replaced.id)
   const linked=!!(from&&from.p===x.p&&from.decisions?.some(r=>r.replacedBy===x.id&&r.quote===replaced?.quote))
   result.push({day:x.day,at:'',x,quote,kind:replaced?'replace':'note',missing:!!replaced&&!linked,current:status(x,quote)})
  }
  for(const r of x.decisions||[]){
   const dt=new Date(r.at)
   if(!Number.isFinite(dt.getTime()))continue
   const day=[dt.getFullYear(),String(dt.getMonth()+1).padStart(2,'0'),String(dt.getDate()).padStart(2,'0')].join('-')
   const next=r.replacedBy&&pool.get(r.replacedBy)
   result.push({day,at:r.at,x,quote:r.quote,kind:r.replacedBy?'supersede':r.state,review:r,
    missing:!!r.replacedBy&&(!next||next.p!==x.p||next.replaces?.id!==x.id||next.replaces?.quote!==r.quote),
    current:quotes.has(r.quote)?status(x,r.quote):'stale'})
  }
 }
 return result.sort((a,b)=>b.day.localeCompare(a.day)||((b.at?Date.parse(b.at):0)-(a.at?Date.parse(a.at):0)))
}
