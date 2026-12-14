// Exercise the shipped app in two independent JS contexts sharing one store.
const fs=require('node:fs')
const vm=require('node:vm')
const assert=require('node:assert/strict')
const html=fs.readFileSync('dist/index.html','utf8')
function openTab(storage,lang,locks){
 const code=html.split('id="'+lang+'-app">')[1].split('</script>')[0]
 const messages=[],els={}
 const ctx={
  window:new EventTarget(),localStorage:{removeItem:k=>storage.delete(k),getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v)},
  navigator:{locks},english:lang==='en',uiLocale:lang,location:{protocol:'file:'},
  innerWidth:1200,document:{addEventListener(){},getElementById:id=>els[id]??={},querySelector:()=>({})},
  setInterval(){},heading:{},center:{},rail:{style:{}},modal:{close(){}},
  confirm:()=>true,alert:m=>messages.push(m)
 }
 vm.runInNewContext(code.slice(0,code.lastIndexOf('init()'))+'\nrender=()=>{};data=loadBrowserRows()',ctx)
 return {...ctx,messages,dialogs:()=>{
  let form
  ctx.modal={open:true,replaceChildren(){},close(){this.open=false}}
  ctx.window.WorkstrandUI={dialog:(el,w)=>{form=w;return {unmount(){}}}}
  return ()=>form
 },editSample:async note=>{
  let form
  ctx.window.WorkstrandUI={editor:(el,w)=>{form=w}}
  ctx.modal={replaceChildren(){},showModal(){},close(){}}
  ctx.sample=note
  vm.runInNewContext('practice=true;data=[sample];edit(sample.id)',ctx)
  assert.ok(await form.commit({...note,body:'Background.\n'+note.body}))
  return vm.runInNewContext('data[0]',ctx)
 },index:()=>vm.runInNewContext('refreshIndex(); [datedRows.length,invalidDays.length]',ctx)}
}
module.exports={openTab}
