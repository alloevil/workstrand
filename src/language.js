// Only translate product strings. Source text and identifiers never pass through the catalog.
const names={'zh':'简体中文','zh-TW':'繁體中文',en:'English',ja:'日本語',ko:'한국어',de:'Deutsch',fr:'Français',es:'Español'}
function detectLanguage(raw){
 const tag=String(raw).toLowerCase().replaceAll('_','-')
 if(/^zh-(tw|hk|mo|hant)(-|$)/.test(tag))return 'zh-TW'
 const code=tag.split('-')[0]
 return Object.hasOwn(names,code)?code:'en'
}
const selected=detectLanguage(localStorage.getItem('workstrand.language')||(globalThis.workstrandDemo?'en':navigator.language))
const english=selected!=='zh'
const uiLocale=selected==='zh'?'zh-CN':selected==='en'?'en-US':selected
const localeTable=catalogs[selected]||{}
globalThis.WSLocale={
 names,selected,
 translate:(cn,en)=>selected==='zh'?cn:(Object.hasOwn(localeTable,en)?localeTable[en]:selected==='zh-TW'?cn:en),
 output:key=>{
  const code=localStorage.getItem('workstrand.'+key)
  return Object.hasOwn(names,code)?code:selected
 }
}
document.documentElement.lang=uiLocale
document.documentElement.dataset.theme=localStorage.getItem('wsTheme')||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light')
