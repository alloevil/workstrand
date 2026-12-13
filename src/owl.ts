import type {Edge} from './temporal'
const labels=new Map<string,string>(Object.entries({
 '类型':'type','type':'type','子类':'sub','subclass':'sub','互斥':'disjoint','disjoint':'disjoint',
 '逆关系':'inverse','inverse':'inverse','定义域':'domain','domain':'domain','值域':'range','range':'range',
 '同一实体':'same','same':'same','不同实体':'different','different':'different','等价类':'equivalent','equivalent':'equivalent'
}))
export function snapshotFacts(active:Edge[]){
 return active.filter(e=>!e.conflict&&(e.kind==='relation'||e.kind==='rule')).map(e=>({
  fact:[e.kind==='rule'?'chain':labels.get(e.predicate!.toLowerCase())||'triple',e.subject,e.predicate!,e.value],
  proof:e.proof
 }))
}
