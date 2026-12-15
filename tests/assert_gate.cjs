// Preload for the mapped Node suites. Count completed strict assertions in the entry file.
const strict=require('node:assert/strict')
const name=require('node:path').basename(process.argv[1])
let count=0
for(const method of ['equal','deepEqual','strictEqual','deepStrictEqual','ok','throws','notEqual','notDeepEqual']){
 const original=strict[method]
 strict[method]=function(...args){
  const value=original.apply(this,args)
  if((new Error().stack.split('\n')[2]||'').includes(name)) count++
  return value
 }
}
process.on('exit',()=>{
 if(count<2){
  console.error(name,'expected multiple executed assertions, got',count)
  process.exitCode=1
 }else console.log(name,count,'executed assertions')
})
