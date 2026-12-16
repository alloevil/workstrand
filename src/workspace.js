
let practice=false,real,practiceData
function switchWorkspace(){
 if(globalThis.workstrandDemo){location.reload();return}
 if(busy)return
 if(practice&&draft&&!confirm('切换工作区会清空当前输入框，继续吗？'))return
 if(!practice){
  remember();real={data,day,autoAI};data=practiceData||sampleWorkspace();practice=true;autoAI=false
 }else{
  practiceData=data;practice=false;data=real.data;autoAI=real.autoAI
 }
 period='day';periodProject='';day=practice?today:real.day;seq++;draft=project=linked=query=answer='';refs=[];modal.close();if(!practice)recall();nav(0)
}
function fillExample(){
 syncDay()
 if(!draft)draft=(project||linked?'':word('#网站改版','#Redesign')+' ')+word('首页加载慢。','The homepage loads slowly.')+'\n'+word('决定：先压缩图片。','Decision: Compress images first.')+'\n'+word('待办：周五复测。','TODO: Retest Friday.')
 $('note').value=draft;remember();$('note').dispatchEvent(new Event('input',{bubbles:true}));$('note').focus()
}
function follow(id){
 const x=get(id)
 openDialog('follow','补充后续',{x,today,onSave:async()=>{
  const t=$('more').value.trim(),dt=$('when').value,title=t.split('\n')[0]
  if(!t||!dt)return alert('请填写内容和日期')
  if(dt<x.day)return alert('后续日期不能早于原记录')
  if(await save([{id:uid(),parent:id,demo:practice,title,body:t.slice(title.length).trim(),day:dt,time:clock(),p:x.p,wiki:false},...data]))book(x.p,'timeline')
 }})
 $('more').focus()
}
function trace(id,n=-1){
 const x=get(id)
 if(!x)return
 const f={...extract(x)},item=f.items[n],text=x.organised?.raw??x.sourceRaw??(x.title+'\n'+x.body),start=item?text.indexOf(item.v):-1
 if(x.captureMode==='semantic'){
  // Edit the exact quotes used by capture, without changing the cached lines used by the graph.
  const quotes=new Set(f.items.map(o=>o.v))
  for(const c of x.corrections||[])if(!c.kind&&c.text&&text.includes(c.text))quotes.add(c.text)
  const spans=[...quotes]
  f.parts=[...spans,...f.parts.filter(line=>!spans.some(q=>line.includes(q)||q.includes(line)))]
 }
 const parent=get(x.parent),children=logs().filter(y=>y.parent===id)
 openDialog('source','原文与依据',{x,n,f,text,start,item,parent,children,links:connections(x),history:[...(x.decisions||[])].reverse(),timeline:()=>{modal.close();book(x.p,'timeline')},onSave:async()=>{
  const corrections=[...(x.corrections||[])]
  f.parts.forEach((v,j)=>{
   const k=$('kind'+j).value
   if(k===(f.items.find(o=>o.v===v)?.k||''))return
   const index=corrections.findIndex(c=>c.text===v)
   if(index>=0)corrections.splice(index,1)
   corrections.push({text:v,kind:k})
  })
  if(await save(data.map(y=>x===y?{...x,corrections}:y)))tip('已更新分类，原文未改动')
 }})
}
function exportGraph(){download('workstrand-graph-'+today+'.json',JSON.stringify(graph(data),null,2))}
