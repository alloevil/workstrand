// Local bilingual concepts are hints, not a probability of equivalence.
type Log={id:string,p:string,day:string,title:string,body:string,wiki?:boolean,versions?:unknown[],decisions?:{quote:string}[],linkReviews?:LinkReview[]}
type Ref={id:string,p:string,version:number,quote:string,kind:string}
export type Clip=Ref&{day:string,terms:number[]}
export type LinkReview={refs:Ref[],action:string,reason:string,at:string,model:boolean}
export type Pair={key:string,left:Clip,right:Clip,shared:number[],model:boolean,history:LinkReview[]}
const concepts:[string,string,RegExp][]=[
 ['离线环境','Offline access',/内网|离线|隔离网|无外网|不能联网|断网|offline|air[- ]?gap|intranet/i],
 ['软件依赖','Dependencies',/依赖|安装包|第三方库|软件包|依存库|依存项|packages?|dependenc|libraries/i],
 ['获取受阻','Access blocked',/下载失败|无法下载|无法.{0,5}(拉取|获取|下载)|下载不了|拉取失败|获取失败|下不来|装不上|unavailable|cannot (fetch|download)|download fail/i],
 ['交付节点','Delivery',/交付|交货|发版|上线|发布|delivery|deliverable|release|shipment|launch/i],
 ['进度推迟','Delay',/延期|延误|延迟|推迟|推后|晚点|赶不上|滞后|delay|postpon|behind schedule|slipp/i],
 ['样本数据','Samples',/样本|样例|训练集|数据集|sample|dataset|training data/i],
 ['标注质量','Label quality',/标注|标签|打标|label|annotat/i],
 ['规则不一致','Inconsistency',/不一致|不统一|各不相同|口径不同|差异|不匹配|inconsisten|mismatch|different standards/i],
 ['文章','Articles',/文章|稿件|页面|文稿|article|page/i],
 ['权限','Permissions',/授权|权限|访问控制|permission|authori[zs]|access control/i],
 ['尚未开通','Not granted',/未开通|未获批|未批准|未下发|没开通|被拒|denied|not granted|not approved/i],
 ['备份','Backups',/备份|备份副本|backup|back up/i],
 ['恢复','Restoration',/恢复|还原|回滚|restore|rollback|recover/i],
 ['先行验证','Preflight',/提前|事先|预先|先行|先做|先检查|预检|先核对|preflight|in advance|beforehand/i],
 ['小范围试点','Pilot',/小范围|试点|小批量|抽样|pilot|small batch/i],
 ['容量','Memory',/内存|显存|memory|vram|\bram\b/i],
 ['资源不足','Shortage',/不足|不够|耗尽|短缺|超限|insufficient|exhausted|shortage|out of memory/i]
]
export function term(n:number,t:(a:string,b:string)=>string){return t(concepts[n][0],concepts[n][1])}
const clean=(v:string)=>v.normalize('NFKC').toLowerCase().replace(/^(风险|问题|经验|教训|risk|insight|lesson)\s*:\s*/,'').replace(/[。.\s]+$/,'')
export function clips(rows:Log[],extract:(x:any)=>{items:{v:string,k:string}[]},status:(x:any,q:string)=>string){
 const out:Clip[]=[]
 for(const x of rows){
  if(!x.p||x.wiki)continue
  const blocked=(x.decisions||[]).filter(r=>['withdrawn','stale'].includes(status(x,r.quote)))
  for(const {v:quote,k:kind} of extract(x).items){
   if(!['risk','insight'].includes(kind)||quote.length>240||!quote||!(x.title+'\n'+x.body).includes(quote))continue
   if(blocked.some(r=>r.quote.includes(quote)||quote.includes(r.quote)))continue
   if(kind==='risk'&&/已解决|已消除|已恢复|不再|不存在|没有风险|无需|不会延期|\b(resolved|fixed|no longer|no risk|not delayed)\b/i.test(quote))continue
   const terms=concepts.flatMap((c,i)=>c[2].test(quote)?[i]:[])
   out.push({id:x.id,p:x.p,day:x.day,version:1+(x.versions?.length||0),quote,kind,terms})
  }
 }
 return out
}
export const ref=({id,p,version,quote,kind}:Ref)=>({id,p,version,quote,kind})
const identity=(x:Ref)=>JSON.stringify(ref(x))
export function linkPairs(rows:Log[],all:Clip[],extra:Ref[][]=[]){
 const index=new Map(all.map(x=>[identity(x),x]))
 const pairs=new Map<string,Pair>()
 function add(a?:Clip,b?:Clip,model=false,event?:LinkReview){
  if(!a||!b||a.p===b.p||a.kind!==b.kind||clean(a.quote)===clean(b.quote))return
  const [left,right]=a.id<b.id?[a,b]:[b,a]
  const shared=left.terms.filter(n=>right.terms.includes(n))
  if(!model&&!event&&shared.length<2)return
  const key=JSON.stringify([ref(left),ref(right)])
  const item:Pair=pairs.get(key)||{key,left,right,shared,model,history:[]}
  if(event)item.history.push(event)
  if(model)item.model=true
  pairs.set(key,item)
 }
 // Limit each concept posting list and total suggestions. Reviewed pairs survive the cap.
 const buckets=new Map<string,Clip[]>()
 for(const a of all){
  if(pairs.size>=100)break
  for(const [n,i] of a.terms.entries())for(const j of a.terms.slice(n+1)){
   const key=[a.kind,i,j].join('-'),bucket=buckets.get(key)||[]
   for(const b of bucket)if(pairs.size<100)add(a,b)
   if(bucket.length<16){bucket.push(a);buckets.set(key,bucket)}
  }
 }
 for(const [a,b] of extra)add(index.get(identity(a)),index.get(identity(b)),true)
 for(const x of rows)for(const e of x.linkReviews||[]){
  const [a,b]=e.refs
  if(a.id===x.id&&a.id<b.id)add(index.get(identity(a)),index.get(identity(b)),e.model,e)
 }
 return [...pairs.values()].sort((a,b)=>b.shared.length-a.shared.length)
}

// Split the exact preview into disjoint pages. Never omit an older page because of rank.
export function comparison(left:Clip[],right:Clip[]){
 const pages=(a:Clip[])=>Array.from({length:Math.ceil(a.length/20)},(_,i)=>a.slice(i*20,i*20+20))
 const batches:Clip[][]=[]
 for(const a of pages(left))for(const b of pages(right)){
  if(a.some(x=>b.some(y=>x.kind===y.kind)))batches.push([...a,...b])
 }
 return batches
}
