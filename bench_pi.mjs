import {Agent} from '@earendil-works/pi-agent-core'
import {streamSimple} from '@earendil-works/pi-ai/api/openai-completions'
import {readFileSync} from 'node:fs'
const {baseUrl,record,schema,question}=JSON.parse(readFileSync(0,'utf8'))
if(!/^http:\/\/127\.0\.0\.1:\d+\/v1$/.test(baseUrl))throw Error()
const model={id:'test',name:'test',provider:'local',api:'openai-completions',baseUrl,reasoning:false,input:['text'],cost:{input:0,output:0,cacheRead:0,cacheWrite:0},contextWindow:32768,maxTokens:2000}
const agent=new Agent({initialState:{model,systemPrompt:'Answer with cited JSON only.',tools:[{...schema,label:'Lookup',execute:async(_,args)=>({content:[{type:'text',text:JSON.stringify(args.query==='FAQ'?[record]:[])}],details:{}})}]},streamFn:(m,c,o)=>streamSimple(m,c,{...o,apiKey:'fixture',maxRetries:0})})
await agent.prompt(question)
const msg=agent.state.messages.at(-1)
if(msg.errorMessage)throw Error(msg.errorMessage)
console.log(msg.content.map(x=>x.text).join(''))
