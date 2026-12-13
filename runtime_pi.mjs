import {Agent} from '@earendil-works/pi-agent-core'
import {streamSimple} from '@earendil-works/pi-ai/api/openai-completions'
import {readFileSync} from 'node:fs'
const p=JSON.parse(readFileSync(0,'utf8'))
const counts=[]
const model={id:p.model,name:p.model,provider:'local',api:'openai-completions',baseUrl:p.baseUrl,reasoning:false,input:['text'],cost:{input:0,output:0,cacheRead:0,cacheWrite:0},contextWindow:32768,maxTokens:3000}
const tool={...p.schema,label:'Workstrand',execute:async(_,args)=>{
 const q=args.query.trim().toLowerCase().slice(0,300)
 const rows=p.records.filter(x=>q&&(x.p+' '+x.title+' '+x.body).toLowerCase().includes(q))
 counts.push(rows.length)
 return {content:[{type:'text',text:JSON.stringify(rows)}],details:{}}
}}
let turns=0
const agent=new Agent({initialState:{model,systemPrompt:p.instruction,tools:[tool]},streamFn:(m,c,o)=>{
 if(++turns>4)throw Error('turn limit')
 return streamSimple(m,c,{...o,apiKey:p.key,maxRetries:0})
}})
await agent.prompt(p.message)
const msg=agent.state.messages.at(-1)
if(msg.errorMessage||msg.role!=='assistant')throw Error('incomplete')
console.log('WS_RESULT='+JSON.stringify({text:msg.content.map(x=>x.text).join(''),counts}))
