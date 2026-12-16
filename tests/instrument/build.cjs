// Instrument a disposable Chinese app; never rewrite the distribution or source.
const fs=require('node:fs')
const {createInstrumenter}=require('istanbul-lib-instrument')
const esbuild=require('esbuild')
const read=f=>fs.readFileSync(f,'utf8').replace(/\r\n/g,'\n')
const files=JSON.parse(process.argv[2])
const out='dist/quality/'
const metadata={}
function instrument(file,source=read(file)){
 const i=createInstrumenter({parserPlugins:['jsx','typescript'],esModules:true,compact:true})
 const result=i.instrumentSync(source,file)
 metadata[file]=i.lastFileCoverage()
 return result
}
async function build(){
 let html=read('dist/index.html')
 const source=read('src/shell.html')
 const shell=source.split('<script>')[1].split('</script>')[0].replace('/* WORKSPACE */\ninit()', '')
 const parts=['workspace','events','ontology','attention','memory','interactions','decisions','intelligence','bridge']
 const policy='globalThis.workstrandCapture='+read('backend/capture.json')+';'
 const body=[instrument('src/shell.html','\n'.repeat(source.split('<script>')[0].split('\n').length-1)+shell),policy,
  ...parts.map(name=>{const f='src/'+name+'.js';return files.includes(f)||['interactions','bridge'].includes(name)?instrument(f):read(f)}),'init()'].join('\n')
 html=html.replace(/(id="zh-app">)[\s\S]*?<\/script>/,(_,head)=>head+body+'</script>')
 if(files.includes('src/language.js'))html=html.replace(read('src/language.js'),()=>instrument('src/language.js'))
 if(files.some(f=>/\.tsx?$/.test(f))){
  const result=await esbuild.build({entryPoints:['src/ui.tsx'],write:false,bundle:true,minify:true,
   format:'iife',globalName:'WorkstrandUI',plugins:[{name:'coverage',setup(b){
    b.onLoad({filter:/\.tsx?$/},args=>{
     const path=require('node:path').relative(process.cwd(),args.path).replaceAll('\\','/')
     if(files.includes(path))return {contents:instrument(path),loader:path.endsWith('x')?'tsx':'ts'}
    })
   }}]})
  const bundle=read('src/ui.bundle.js')
  if(!html.includes(bundle))throw Error('Packaged UI does not match the current bundle')
  html=html.replace(bundle,()=>result.outputFiles[0].text)
 }
 for(const f of files)if(!metadata[f])throw Error('No instrumentation for '+f)
 fs.writeFileSync(out+'initial.json',JSON.stringify(metadata))
 fs.writeFileSync(out+'index.html',html)
}
build().catch(e=>{console.error(e);process.exitCode=1})
