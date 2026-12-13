// Human attestations, scoped to a single source revision and sentence.
function validReviews(rows){
 return Array.isArray(rows)&&rows.every(r=>r&&Number.isSafeInteger(r.version)&&r.version>0&&['confirmed','withdrawn','pending'].includes(r.state)&&['quote','at','reason','options','owner','reviewer'].every(k=>typeof r[k]==='string')&&Number.isFinite(Date.parse(r.at))&&[r.support,r.against].every(s=>!s||(/^[a-zA-Z0-9-]+$/.test(s.id)&&Number.isSafeInteger(s.version)&&[s.day,s.title,s.body].every(v=>typeof v==='string'))))
}
function decisionStatus(x,q){
 const last=(x.decisions||[]).filter(r=>r.quote===q).at(-1)
 if(!last)return 'pending'
 if(last.state==='confirmed'&&(evidenceStale(last.support)||evidenceStale(last.against)))return 'stale'
 return last.version===(x.versions?.length||0)+1?last.state:'stale'
}
function decisionLabel(state){
 return ({pending:word('待核对','Unverified'),confirmed:word('人工确认','Confirmed'),withdrawn:word('已撤回','Withdrawn'),stale:word('依据有改动 · 待复核','Evidence changed · review')})[state]
}
function reviewFields(){
 return {reason:word('依据与原因','Reason and evidence'),options:word('备选方案','Alternatives'),owner:word('决策人','Decision maker'),reviewer:word('核对人（自填）','Reviewer (self-reported)')}
}
function decisionForm(id,n){
 const x=get(id),o=extract(x).items[n],state=decisionStatus(x,o.v),version=(x.versions?.length||0)+1
 const history=(x.decisions||[]).filter(r=>r.quote===o.v).reverse()
 openDialog('review',word('核对决策','Review decision'),{x,n,o,state,history,others:data.filter(y=>y.id!==x.id&&(practice||!y.demo)),onSave:async()=>{
  const event={version,quote:o.v,at:new Date().toISOString(),state:$('outcome').value}
  event.support=captureEvidence($('support').value);event.against=captureEvidence($('against').value)
  if(event.support&&event.support.id===event.against?.id)return tip(word('请选择两份不同的证据','Choose different sources'))
  for(const k in reviewFields())event[k]=$('review'+k).value.trim()
  if(!event.reason)return $('reviewreason').focus(),tip(word('请说明核对依据或撤回原因','Add a reason for this review'))
  if(get(id)!==x)return tip(word('原文已更新，请重新打开','Reopen the updated note'))
  if(await save(data.map(y=>y===x?{...y,decisions:[...(x.decisions||[]),event]}:y)))trace(id,n)
 }})
}

function captureEvidence(id){
 const x=get(id)
 if(!x)return null
 return {id,version:1+(x.versions?.length||0),day:x.day,title:x.title,body:x.body}
}
function evidenceStale(s){
 if(!s)return false
 const y=get(s.id)
 return !y||y.title!==s.title||y.body!==s.body||y.day!==s.day||1+(y.versions?.length||0)!==s.version
}
function inspectSource(id){
 const x=get(id)
 if(x)x.wiki?edit(id):trace(id)
}
