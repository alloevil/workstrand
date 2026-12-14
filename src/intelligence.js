// Fictional examples only. Changing language never translates real notes.
const demoProject=word('帮助中心','Help center'),eventProject=word('社区活动','Community events'),guideProject=word('新手引导','Onboarding')
const seed=[
 [word('首页导航可用性测试','Navigation test'),word('体验者从首页找到了常见问题，但没有注意到页面底部的反馈入口。','Readers found the FAQ from the home page but missed the feedback link in the footer.'),demoProject,'16:40','w1'],
 [word('报名页预演','Registration rehearsal'),word('已走通报名和取消流程。待办：补充活动提醒邮件。','Registration and cancellation both worked. TODO: Add reminder emails.'),eventProject,'14:15','w2'],
 [word('首屏引导文案','Welcome copy'),word('把五个步骤合并为三个。经验：第一步只留一个操作。','Reduced five steps to three. Lesson: Offer one action in the first step.'),guideProject,'10:20','w3'],
 [word('帮助文章发布规范','Help article checklist'),word('标题使用读者的问题。每篇文章给出一个可复现的例子，结尾保留反馈入口。','Use a reader question as the title. Give one reproducible example and include a feedback link.'),demoProject],
 [word('活动准备清单','Event checklist'),word('核对场地、报名上限、签到方式和候补名单。','Confirm venue, capacity, check-in and waitlist.'),eventProject],
 [word('首次体验检查表','First visit checklist'),word('在空白工作区完成创建、编辑和导出。记录每一步遇到的问题。','Create, edit and export an entry from an empty workspace. Note any obstacles.'),guideProject]
].map(([title,body,p,time,link],n)=>({id:n<3?'r'+n:'w'+(n-2),title,body,p,time,link,day:today,wiki:n>=3,demo:true}))
;[
 [-2,demoProject,word('内容评审会','Content review'),word('与 @编辑乙 核对目录。决定：先验证常见问题页。待办：收集五条反馈。','Reviewed the outline with @EditorB. Decision: Start with the FAQ. TODO: Collect five responses.')],
 [-6,eventProject,word('现场签到','Event check-in'),word('决定：保留纸质签到表。风险：现场网络不稳定。','Decision: Keep a paper list. Risk: Unreliable venue Wi-Fi.')],
 [-12,demoProject,word('整理用户反馈','Feedback review'),word('经验：按问题分类，能更快发现重复提问。','Lesson: Group related questions to spot duplicates.')],
 [-31,guideProject,word('欢迎页初稿','Welcome page draft'),word('决定：为新用户提供示例。待办：测试空白状态。','Decision: Offer new users a demo. TODO: Test the empty state.')]
].forEach(([n,p,title,body])=>seed.push({id:'demo'+(-n),title,body,p,time:'10:30',day:date(n),demo:true,wiki:false}))
seed.find(x=>x.id==='r0').parent='demo2'
// Read-only projections over notes. All manual writes use the existing save path.
label.push(word('知识专题','Living Wiki'),word('每日简报','Briefing'))
keys.push('book','star')
seed.push(...[
 ['review1',-10,demoProject,word('试点基线','Pilot baseline'),word('负责人：编辑甲 | 2026-12-01 | 2026-12-08\n厂商：示例供应商。准确率：75%。决定先试常见问题页。','Owner: EditorA | 2026-12-01 | 2026-12-08\nVendor: Acme; Accuracy: 75%. Decision: Start with the FAQ.')],
 ['review2',0,demoProject,word('第二轮验证','Second evaluation'),word('负责人：编辑乙 | 2026-12-08\n归属：编辑乙 | 内容组 | 2026-12-05\n上级部门：内容组 | 运营部 | 2026-12-08\n阶段：试点\n厂商：示例供应商。准确率：90%。决定先验证常见问题页。明天与 @编辑乙 开会。待办：今天整理报告。','Owner: EditorB | 2026-12-08\nTeam: EditorB | Content | 2026-12-05\nParent team: Content | Operations | 2026-12-08\nPhase: Pilot\nVendor: Acme; Accuracy: 90%. Decision: Test the FAQ first. Meeting with @EditorB tomorrow. TODO: Prepare report today.')],
 ['owl-help',-5,demoProject,word('工具分类','Tool taxonomy'),word('多值关系：校对台 | 类型 | 编辑工具 | 2026-12-08\n多值关系：编辑工具 | 子类 | 软件 | 2026-12-08\n多值关系：软件 | 互斥 | 设备 | 2026-12-08','Multi relation: Proofreader | type | Editing tool | 2026-12-08\nMulti relation: Editing tool | subclass | Software | 2026-12-08\nMulti relation: Software | disjoint | Hardware | 2026-12-08')],
 ['rule-help',-6,demoProject,word('试点依赖说明','Pilot dependencies'),word('关系：发布试点 | 使用 | 复核平台 | 2026-12-01\n关系：复核平台 | 由谁维护 | 内容组 | 2026-12-01 | 2026-12-08\n关系：复核平台 | 由谁维护 | 数据组 | 2026-12-08\n规则：使用 | 由谁维护 | 支持团队 | 2026-12-01\n多值关系：数据组 | 使用工具 | 校对台 | 2026-12-08\n多值关系：数据组 | 使用工具 | 预览台 | 2026-12-08\n多值规则：支持团队 | 使用工具 | 可用工具 | 2026-12-08','Relation: Pilot | uses | Review portal | 2026-12-01\nRelation: Review portal | maintained by | Engineering | 2026-12-01 | 2026-12-08\nRelation: Review portal | maintained by | Data | 2026-12-08\nRule: uses | maintained by | support team | 2026-12-01\nMulti relation: Data | tools | Proofreader | 2026-12-08\nMulti relation: Data | tools | Reviewer | 2026-12-08\nMulti rule: support team | tools | available tools | 2026-12-08')],
 ['alias-help',-1,demoProject,word('内容组对接人','Content team contact'),word('与 @小编 确认内容组的发布清单。','Checked the publishing checklist with @Editor.')],
 ['variant-a',-3,demoProject,word('检查文章分类','Review categories'),word('风险：文章标签口径不一致。','Risk: Article labels follow different standards.')],
 ['variant-b',-10,word('内容归档','Archive'),word('复查入库规范','Check intake rules'),word('风险：样本标签标准不统一。','Risk: Sample labels follow different standards.')],
 ['supply',-10,word('内容归档','Archive'),word('交付要求','Delivery requirements'),word('厂商：示例供应商。\n风险：活动资料离线时无法下载。\n经验：交付前核对离线清单。','Vendor: Acme; Risk: Event files unavailable offline. Lesson: Check the offline manifest.')],
 ['guide-pack',-4,demoProject,word('试点准备','Pilot preparation'),word('风险：活动资料离线时无法下载。\n经验：交付前核对离线清单。','Risk: Event files unavailable offline. Lesson: Check the offline manifest.')],
 ['review3',-16,word('内容归档','Archive'),word('补充样本','Add samples'),word('待办：明天复核样本。','TODO: Check samples tomorrow.')]
].map(([id,n,p,title,body])=>({id,day:date(n),time:'11:00',p,title,body,demo:true,wiki:false})))
// Fictional review trail; the two directions of a replacement must agree.
{
 const prev=word('决定：先测试全部页面','Decision: Test all pages first')
 const next=word('决定：先测试常见问题页','Decision: Test the FAQ first')
 const reason=word('文章分类尚未统一，先收集常见问题页的反馈。','Article categories vary. Collect feedback on the FAQ first.')
 const base={p:demoProject,time:'09:00',wiki:false,demo:true}
 const event={version:1,quote:prev,options:'',owner:word('项目组','Project team'),reviewer:word('示例','Demo')}
 seed.push({...base,id:'trial-a',day:date(-9),title:word('首轮验证范围','Initial test scope'),body:prev,decisions:[
  {...event,at:date(-8)+'T11:00:00',state:'confirmed',reason:word('原计划覆盖全部类型。','The initial plan covered all categories.')},
  {...event,at:date(-5)+'T10:00:00',state:'withdrawn',reason,replacedBy:'trial-b'}]},
  {...base,id:'trial-b',day:date(-5),title:next,body:reason,parent:'trial-a',replaces:{id:'trial-a',quote:prev}})
}
seed.push(...[
 ['delivery-alias',-6,word('交付简称','Delivery shorthand'),word('别名：小示 = 示例科技','Alias: SC = SampleCo')],
 ['report-start',-10,word('首版约定','Initial agreement'),word('示例科技承诺','SampleCo promised to send the review report by ')+date(-6)+word('提供复核报告。','.')],
 ['report-shift',-8,word('调整交期','Revised delivery'),word('复核报告改到','The review report was moved to ')+date(-4)+word('。','.')],
 ['review-chain',-4,word('评审依赖','Review dependencies'),word('依赖：技术评审 | 复核报告\n依赖：试点排期 | 技术评审','Depends on: Technical review | Review report\nDepends on: Pilot scheduling | Technical review')],
 ['today-report',0,word('验收材料','Acceptance material'),word('待办：今天提交验收报告。','TODO: Submit the acceptance report today.')],
 ['vendor-promise',-5,word('交付约定','Delivery plan'),word('示例科技说','SampleCo said they will send the review report by ')+date(-2)+word('前会把复核报告发我。','.')],
 ['blocked-work',-4,word('验证暂停','Validation paused'),word('尺寸验证因标注样本不足暂停。','Dimension validation is blocked by missing annotation samples.')],
 ['supply',0,word('补充样本','Additional samples'),word('标注样本已补齐。','Annotation samples are ready.')],
 ['scope',-18,word('图纸评审启动','Drawing review kickoff'),word('与机械部讨论了 AI+CAD，先梳理图纸检查项。','We mapped drawing checks with the design team.')],
 ['plan-a',-8,word('核对清单','Review checklist'),word('明天提交审图清单。风险：样本不足。','We will submit the checklist tomorrow. Risk: Sample shortage.')],
 ['plan-b',-7,word('清单日期调整','Checklist date change'),word('审图清单延期至','The checklist was moved to ')+date(-4)+word('。','.')],
 ['plan-c',-6,word('清单交付','Checklist delivery'),word('样本已经补齐，审图清单已提交。','Sample shortage resolved. The checklist was submitted.')],
 ['scope2',-10,word('首轮试点','First pilot'),word('决定：优先推进自动标注。','Decision: We prioritized automatic dimensioning.')],
 ['scope3',-3,word('试点范围调整','Pilot scope review'),word('暂缓自动标注，优先推进智能审图，明天联系示例科技确认样本。','We postponed automatic dimensioning, we prioritized drawing review. TODO: Confirm the samples tomorrow.')],
 ['gate',-1,word('评审条件','Review prerequisite'),word('如果补齐公差，明天提交复核报告。','If the tolerances arrive, submit the review report tomorrow.')],
 ['scope4',0,word('样本核对','Sample audit'),word('已核对首批样本。风险：两份图纸缺少公差。','First batch ready. Risk: Two drawings have missing tolerances.')]
].map(([id,n,title,body])=>({id,p:'AI+CAD',title,body,time:'10:00',day:date(n),wiki:false,demo:true})))
const indexNotes=createIndex()
let datedRows,invalidDays,knowledge,priorRows,indexDate,inDemo,topic='',topicType='',topicQuery=''
function refreshIndex(){
 if(data===priorRows&&indexDate===today&&practice===inDemo)return
 if(inDemo!==practice){topic='';topicQuery='';topicType=''}
 // Keep legacy entries editable, but never infer dates or deadlines from them.
 datedRows=[]
 invalidDays=[]
 for(const x of data){
  if(practice||!x.demo)(calendarDay(x.day)?datedRows:invalidDays).push(x)
 }
 eventView=replayEvents(datedRows,today)
 knowledge=indexNotes(datedRows,today,eventView)
 priorRows=data;indexDate=today;inDemo=practice
}
function overviewText(){
 const k=knowledge
 return [[k.tasks.filter(o=>o.when&&o.when<=today).length,word('到期或逾期','due or overdue')],[k.meetings.length,word('近期会议','meetings')],[k.stale.length,word('项目待跟进','quiet projects')],[k.changes.filter(c=>!checked(c)).length,word('指标变化','metric changes')]].filter(([n])=>n).map(([n,v])=>n+' '+v).join('  ·  ')||word('暂无紧急事项，查看项目近况','No urgent items. Review recent work.')
}
const category=t=>({project:word('项目','Project'),person:word('人物','Person'),org:word('机构','Organization')})[t]
const topicName=t=>t.type==='person'?t.name+' · '+(t.notes[0]?.p||word('未分类','Unassigned'))+(t.person?.person?' · '+t.person.person.slice(0,6):t.person?.stale?word(' · 待核对',' · Review'):''):t.name||word('未分类','Unassigned')
function openTopic(j){
 topic=knowledge.pages[j].key;topicQuery='';topicType='';nav(5)
}
function checkedKey(c){return JSON.stringify([c.current.v,c.prev.x.id,c.prev.v])}
function checked(c){return c.current.x.reviewed?.includes(checkedKey(c))}
async function reviewChange(i){
 const c=knowledge.changes[i],x=c.current.x,keys=new Set(x.reviewed||[]),id=checkedKey(c)
 if(keys.has(id))keys.delete(id);else keys.add(id)
 await save(data.map(o=>o===x?{...x,reviewed:[...keys]}:o))
}
function snapshotTopic(){
 const useStore=local&&!practice,selected=topic
 openDialog('past',word('回看专题','Review topic'),{today,hint:useStore?
  word('还原当天结束时本地服务已保存的原文，仅含迁移后的存档。','Replays saved text at the end of that date, since migration.'):
  word('浏览器按记录日期筛选当前文本。查看修订请用决策中心的回放与恢复。','Browser filters current text by event date. For revisions, use Replay in Decisions.'),
  read:async d=>{
   const snap=useStore?await call('journal',{until:new Date(d+'T23:59:59.999').toISOString()}):{rows:data.filter(x=>practice||!x.demo)}
   if(snap.ok===false)throw Error(word('完整性校验失败，请对照备份。','Integrity mismatch. Check your backup.'))
   return createIndex()(snap.rows.filter(x=>x.day<=d),d).pages.find(v=>v.key===selected)?.notes||[]
  }
 })
}
function resolveName(id){
 const x=get(id),p=knowledge.pages.find(t=>t.key===topic)
 goDesk(7,{project:x.p,people:true,preselect:id,personKey:p?.person?.key})
}
function downloadTopic(){
 const p=knowledge.pages.find(t=>t.key===topic)
 download('Workstrand-Wiki-'+today+'.md','# '+topicName(p)+'\n\n'+p.facts.map(o=>'- '+(o.k==='todo'?(o.done?'[x] ':'[ ] '):'')+allKinds[o.k]+' · '+o.v+' ('+o.refs.map(r=>r.x.day+' #'+r.x.id+(o.k==='decision'?' · '+decisionLabel(decisionStatus(r.x,o.v)):'')).join(', ')+')').join('\n')+'\n\n'+p.notes.map(x=>'## '+x.day+' #'+x.id+'\n\n'+x.title+'\n'+x.body).join('\n\n'))
}
function prepare(id){
 const x=get(id),p=knowledge.pages.find(t=>t.type==='project'&&t.name===x.p)
 const facts=p.facts.filter(o=>!o.done&&['decision','risk','todo'].includes(o.k))
 const people=[...new Set(p.notes.flatMap(y=>extract(y).people))]
 const text=[word('会前简报','Meeting brief')+' · '+topicName(p),word('历史参与人','Previous participants')+' · '+people.join(', '),...facts.slice(0,14).map(o=>allKinds[o.k]+' · '+o.v+' ('+o.refs.map(r=>r.x.day+(o.k==='decision'?' · '+decisionLabel(decisionStatus(r.x,o.v)):'')).join(', ')+')'),word('建议确认','Questions'),...facts.filter(o=>o.k!=='decision').slice(0,5).map(o=>word('谁负责，何时跟进？','Who owns this and when?')+' '+o.v)].join('\n\n')
 openDialog('brief',word('会前简报','Meeting brief'),{text,notes:p.notes.slice(0,5),exportBrief:()=>download('Meeting-'+today+'.md',text)})
}
let modelReady=false
function modelDraft(isTopic){
 const title=isTopic?word('AI 专题梳理','AI topic synthesis'):word('AI 周期报告','AI report')
 if(practice)return
 if(!local||!modelReady)return openDialog('setup',title,{hosted:!local&&!standalone})
 const p=isTopic&&knowledge.pages.find(t=>t.key===topic)
 const rows=(p?p.notes:periodRows()).filter(x=>!x.demo&&!x.wiki)
 const scope=p?category(p.type)+' · '+topicName(p):bounds(day,period).join(' – ')+' '+periodProject
 if(!rows.length)return tip(word('暂无记录','No entries'))
 const size=word('记录过多，请缩短日期范围或筛选项目。','Too much text. Narrow the dates or filter by project.')

 const version=rev
 openDialog('synthesis',title,{scope,rows,size,claimLine,fusionLine,
  request:()=>call('synthesis',{rev:version,mode:p?'topic':'period',scope,ids:rows.map(x=>x.id),lang:globalThis.WSLocale.output('report')}),
  exportPage:(result,wiki)=>{
   let md='# '+title+' · '+scope+'\n'
   for(const o of result.items){
    md+='\n- '+claimLine(o)+'\n'
    for(const r of o.refs){
     const x=rows.find(y=>y.id===r.id)
     md+='  - '+x.day+' '+x.title+' #'+x.id+' — '+r.quote+'\n'
    }
   }
   if(!wiki)return download('Workstrand-AI-'+today+'.md',md)
   query=title+' · '+scope;filter=p?(p.type==='project'?p.name:''):periodProject;edit(null,true,md)
  }
 })
}
function paperTitle(){return word('工作记录','Field note')}
