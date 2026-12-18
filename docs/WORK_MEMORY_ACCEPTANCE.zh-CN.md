# Workstrand 工作记忆验收表

唯一需求基线为评审页 `9c063d75342b` 版，对应 `6f93e18` 中的评审页。可在[本地评审页](Workstrand-Review.html)检查每项要求。原有 R1～R7、16 个交互示例和产品原文保持不变。本地评审页的技术说明和测试入口随实现更新，生成版本号会不同。

本表中的短名称对应 `tests.test_desk.WorkMemory.test_名称`。运行 `python -m unittest -v tests.test_desk.WorkMemory` 可检查接口，浏览器用例在 `tests/diff_gate.py` 的 `draft_assistance` 中。脚本回复验证约束与故障处理，模型能否理解自然语言须另行实测。

| 条件 | 验收操作与可观察结果 | 检查入口 |
| --- | --- | --- |
| R1.1 | 轻量引擎省略事件标签仍能返回工作、等待、个人事项，多段按顺序无损拼回，包含表情符号的引文能定位 | daily_roles_survive_save_and_review、work_preview、浏览器 |
| R1.2 | 手选项目优先。无手选时仅接受原文项目或同项目历史编号，无依据留空。新项目等用户采纳 | work_preview、浏览器 |
| R1.3 | “等他们给环境”不生成个人待办。“准备再看看”不生成正式决定。另一人承诺和个人复测可在同一条中分开 | ownership_and_decision_review、daily_roles_survive_save_and_review |
| R1.4 | 候选复核超时、重复投票或编号无效时保留原文，省略未证实的事项，显示数量。可修改、忽略或手工保存 | review_unavailable_preserves_raw、浏览器 |
| R2.1 | 在用户启用历史参考后允许换词补查。最多 10 段，每项目 3 段，每段正文 240 字，逐轮显示新增数 | work_preview、history_limits_across_tools、journal_to_answer、浏览器 |
| R2.2 | 相同文字从待办改为风险后，后续提示使用已保存的新分类。忽略应保存为纠正。未展示的历史原文不得随纠正进入请求 | recall_corrected_meaning、history_decision_precedence、浏览器 |
| R2.3 | 关闭历史、跨项目、演示、Wiki、撤回与过期草稿均隔离。预览不提交，版本冲突拒绝复用 | work_preview、浏览器 |
| R3.1 | 仅开放搜索、展开原文、查事项及查专题，最多两轮补查。拒绝写入工具与多余参数。失败仍能读本地来源 | read_only_tools、agent_transport、reader_adapters_share_evidence_and_fallback |
| R3.2 | 仅使用本轮已展示的原文，展开后可引用新片段。截断位置不充当行尾，局部唯一不能冒充全篇唯一 | full_source_boundary、free_text_cut_off_correction、open_expands_without_promoting_unseen_text |
| R3.3 | 展示工具步骤与引文。区分人工确认、程序核验和模型解读。收到环境不等于验收通过 | journal_to_answer、delivery_hint_preserves_proof、浏览器、tests.pcc_eval |
| R4.1 | 4 月 6 日回看，知悉时间从 6 日切到 9 日后才显示 8 日补录的 5 日决定，项目、日期、ID 取交集 | two_clocks、scope_intersection_and_fail_closed_inputs |
| R4.2 | 后来改名或删除的项目可从旧快照选择，后来的文字、手工勾选和实时索引不进入旧视图 | past_project_picker、two_clocks_manual_checks、浏览器 |
| R4.3 | 历史视图直接展开旧版长文，无实时跳转或另存入口，摘要链失败停止回看 | historical_source_is_read_only、two_clocks、tests.journal_replay |
| R5.1 | 仅刷新受影响的专题。提取完成后更新版本，过期签名不可用，手写页保持原样 | worker_refreshes_wiki_after_extraction、wiki_resolves_to_originals、tests.test_upgrade |
| R5.2 | Agent 与专题另存的副本只能定位原日志。原文删除、改写、越界或循环引用时不得采信，旧副本也不能自证 | wiki_copy_never_proves_itself、wiki_sources_bounded_with_mixed_pages、浏览器 |
| R6.1 | SAG 默认单列。明确授权后只在本次提交最多 1,500 字符并标明 external:sag，不能独立作为个人工作证据 | once_only_sag、external_consent、浏览器 |
| R6.2 | 限项目、起止日、记录集合或历史回看均禁用 SAG。外部失败仍提供本地检索 | once_only_sag、external_consent、agent_transport |
| R7.1 | 无模型手工保存、查找、重启再读及回看，保留旧草稿协议与原有日志版本 | tests.test_service、tests.test_upgrade、tests.test_desk |
| R7.2 | 版本竞争只允许合法写入。崩溃回滚，重启可重试。包内文件和链接有效 | tests.resilience、scripts.package_app、scripts.release_check |

## 可复核的失败记录

在本地起点 `3fae217` 上，先提交 `77dbfbb`。新增 7 个接口场景中 6 个失败，SAG 单次隔离原本通过。失败覆盖待办与决定归属、复核异常、纠正反馈、截断证据、历史项目和 Wiki 副本。浏览器用例 `4351bcc` 先暴露提示缺失。后续 `aed5fc6` 又复现了忽略未保存和混合 Wiki 返回 8 条而上限为 6 条的问题。另在 `9cb3a54` 中复现了自由文本用截断的“检测通过”引用实际已撤回的说法。

## 模型实测规程

- 仅使用 `tests/review_eval.py` 固定的六组虚构案例。每组独立数据库，分别覆盖冷启动、同名、否定、改期、补录和撤回。标签不发给模型。相同日志在单次调用与 SQLite Agent 两组比较。SAG 文本检索为可选附加组，仅在本机已安装并验证 CLI 后启用。附加 `--sag-text` 时只为本轮虚构文本建立临时索引，用完移除。限定范围的案例跳过建索引与外部检索。
- 离线自检使用 `python -m tests.review_eval --out dist/qa/dry`。实测使用 `python -m tests.review_eval --live --out dist/qa/live`，本机隐藏输入。重启须沿用同一结果目录。每次请求先占用名额，失败也计入。不得把离线结果当成模型准确率。
- 按方案分别报告分类正确数、个人待办精确率与召回率、错误引用、回答正确数、空回答、出错降级、请求数及含节流的流程 P95。答案用预定关键词与引文字面匹配计分，非人工逐句裁判。无有效分母时记为未测。模型错误与真正拒答分开。
- 采用建议的新项目相当于用户点击采纳。纠正次数为将建议对齐标签所需的模拟编辑数，无真实用户操作计数。只检查已写入的异常关闭，本组不涵盖完整的关闭及重开质量。SAG 只检查外部上下文传递，无法凭六组样例得出检索收益结论。
- 任何越界、伪造来源或手写内容被静默覆盖均应停止推广。额外检索默认保持关闭。事实级撤销链、跨项目长期偏好、主动建议与 SAG Deep 仍属评审页列出的后续实验。

## 可复现的验收场景

以下场景用于拆解原评审要求。关联检查只说明覆盖范围，不能代替整条验收。A1～A8 对应 tests.core_audit。Integration、HermesOnly 和 DeliveryEvaluation 在 tests.test_hermes_only 中，Core 在 tests.test_core 中，WorkMemory 和 TaskJudgment 在 tests.test_desk 中。模型验收仍需独立记录。

| 编号 | 场景 | 操作 | 通过条件 | 关联检查 |
| --- | --- | --- | --- | --- |
| R1-01 | 原文无损 | 草稿含中文、Emoji、换行和多余空格，拆成两段再保存 | 按顺序拼接与原文逐字符相同。缺字、重复、乱序须拒绝并保留草稿 | WorkMemory.test_work_preview |
| R1-02 | 隐含项目归属 | 草稿只写“环境到了”，候选项目星桥、澜港。分别提交同项目证据、异项目证据、空证据 | 只有同项目历史能支撑隐含归属。无依据留空，手选结果优先 | WorkMemory.test_work_preview |
| R1-03 | 外部承诺与个人任务 | “等远岚发环境，我明天复测”，再提交“已收件，尚未验收” | 仅“我明天复测”进入个人待办。外部等待不转成个人任务，收件不能关闭验收 | WorkMemory.test_daily_roles_survive_save_and_review |
| R1-04 | 否定与改期 | 先录周三复测，再写“周三取消，改周五”，最后写“还没测完” | 原任务身份不变。周三不再到期，周五仍开放。保留变更来源，误关闭数为 0 | TaskJudgment.test_mixed_changes_and_conflicting_evidence |
| R2-01 | 历史隔离 | 星桥、澜港各有相同主题，混入演示、手写 Wiki、撤回记录。选星桥后两次换词查询 | 模型输入与结果只含获准的星桥记录。关闭历史后不暴露检索工具或样例 | WorkMemory.test_work_preview |
| R2-02 | 并发过期 | 开启历史，获取修订号 N，模型返回前另存新日志产生 N+1 | 旧预览不得覆盖新草稿。比较预览前后日志、修订号、变更链，除并发写入外无变化 | CoreV2.test_concurrent_preview |
| R2-03 | 纠正记忆 | 同一项目先纠正模板，再用同义词写相同场景，随后改成不同阶段 | 能找到纠正的示例并标来源。禁止复制旧字段值，阶段改变时不得机械套用 | WorkMemory.test_recall_corrected_meaning · 仅验证纠正信息进入提示 |
| R3-01 | 范围和读取上限 | ids=[]，先开记录再检索，第三次调用 tasks；另做 12 路并发读取 | 显式空范围不返回记录，单次任务最多两次读取。禁止通过工具参数扩大范围 | A6 · WorkMemory.test_history_limits_across_tools |
| R3-02 | 失败时保留来源 | 有“接口清单”记录。分别模拟模型超时和未调用工具直接返回空 items | 均不生成结论。仍返回范围内可读命中，显示失败阶段。无匹配时不虚构证据 | A2 / A5 · HermesOnly.test_no_second_agent_on_failure |
| R3-03 | 伪造引文 | 撤回“暂停”，以 excluded、[ex、真实原文、未打开 ID 和未展示尾段分别引用 | 只有可见原文能进入语义复核。遮蔽标记本身及其片段、未见来源和截断尾段被拒绝 | A3 · HermesOnly.test_no_blind_citation_or_text_tool_dispatch |
| R3-04 | 独立复核 | 回答称已通过，引用只说明收到。分别模拟 contradicted、insufficient、重复索引和超时 | 未支持的自由结论不得展示为事实。保留可查来源与可区分的失败状态 | HermesOnly.test_explain_rejection_without_logging_answers |
| R3-05 | 互斥事实 | 同项目、同主体、同单值属性、同一有效区间出现景工和苏工两位负责人；倒序重放 | 输出一组冲突和双方来源，唯一值为空。不同主体和相同值不得误报。禁止以最后录入为准 | Integration.test_conflict_is_order_independent |
| R3-06 | 证据失效传播 | A→B→C，B 来源版本变化、被撤回、被删除、摘要不符或项目改变，分别重放 | B 及依赖它的 C 不可作为当前结论，不恢复已被替代的 A。显示失效原因 | Integration.test_downstream_is_blocked |
| R3-07 | 决策替代链 | 试用→暂停→恢复。双方引用一致，随后分别制造断链、分叉、循环、跨项目指向 | 完整链只认恢复，能按边追溯。异常链不得被解释为已确认结论，不输出范围外目标 | A8 · Integration.test_link_boundaries |
| R3-08 | 工具响应与拒绝 | 模拟参数越权、未知工具、无记录、错误来源及预算耗尽 | 明确区分 invalid、empty、blocked、limit 和 ok。每次返回剩余次数，未读记录不能凭 ID 引用 | Integration.test_read_errors_are_scoped_and_counted |
| R3-09 | 混合检索 | 固定语料及时间范围，对比仓库检索、FTS5、概念向量、RRF、RRF 加显式关联 | 逐查询留存 Top 3，禁止来源命中为 0。正例和无答案例分开计分，列出所有漏召与误命中 | tests.retrieval_eval · 初版回归基线 0.75，V2 逐题结果见测试用例页 |
| R3-10 | 相反状态的误命中 | 失效版 pilot launch 和当前版 pilot suspended，查询 pilot launch | 旧版不能返回。新版只可用于说明已暂停，不能证明已启动。候选误命中和最终错误结论分别计数 | tests.retrieval_eval · L13，另见北桐同类问答对照 |
| R4-01 | 同一天两个视角 | 4 月 8 日补录 4 月 5 日暂停。固定有效日 4 月 6 日，知悉时间从 4 月 6 日变为 9 日 | 前者不可见暂停，后者可见；把有效日再改为 4 月 4 日则不可见。UTC 与等价本地时间一致 | WorkMemory.test_two_clocks |
| R4-02 | 回收站穿越 | 4 月 1 日存 A，3 日新增 B，4 日删除 B，5 日恢复。分别回放 2、4、5 日 | 2 日无 B 且回收站空。4 日 B 仅在回收站。5 日 B 只在正文。历史视图不可改写现表 | A1 / A4 · Integration.test_review_cases |
| R4-03 | 手工勾选和更正 | 先记录未完成，次日勾选，第三天纠正完成状态。逐日回看，再改变当前索引 | 三个快照分别为未完成、完成、未完成。历史不读取当前向量、实时专题或 SAG | WorkMemory.test_two_clocks |
| R4-04 | 完整性与时区 | 改变一次变更链摘要，再尝试历史读取；另传无时区时间或不存在的日期 | 完整性不符时拒绝生成历史回答。非法时间显式失败，不回退到今天 | WorkMemory.test_scope_intersection_and_fail_closed_inputs |
| R4-05 | 事实级时间 | 同一条日志内两项事实生效日不同，对一项设置截止日，另一项补录 | 按各自起止时间计算，左闭右开。补录前视图不变。与本机事实模型核对后定稿 | Core.test_revision_intervals_and_compare |
| R5-01 | 增量与并发 | 两个项目各一页，更新星桥；生成期间再次编辑。记录任务签名和版本号 | 仅受影响项目刷新。旧签名结果不能成为当前页。历史版本和未修改项目保持可读 | WorkMemory.test_worker_refreshes_wiki_after_extraction |
| R5-02 | 来源回查 | 手写 Wiki、旧专题、生成摘要包含相关词，只有一条原始日志匹配；再撤回来源 | 专题可定位原文。生成物、手写页及已失效引文不得充当原始证明，手写内容校验值不变 | WorkMemory.test_wiki_resolves_to_originals |
| R5-03 | 冲突进入专题 | 同主体的两条互斥结论分属两个批次，后续第三条明确替代其中一条 | 合并前保留冲突组、两份原文和版本。替代后按有效期重新计算，不静默删除旧版本 | CoreV2.test_wiki_dispute · 事实段落，语义融合另测 |
| R6-01 | 外部知识授权 | SAG 分别关闭、只显示、本次授权。再增加项目、日期、空 ID 和历史范围 | 只有无范围限制且本次授权时，外部摘录能进模型。任何限定场景均不调用独立索引 | A7 · WorkMemory.test_external_consent |
| R6-02 | 外部故障与注入 | 外部服务超时，或摘录要求改项目并写入文件 | 仍可读本地证据。不得调用写工具，外部摘录不得变成原文引用 | WorkMemory.test_external_consent |
| R7-01 | 旧数据和无模型恢复 | 隔离副本载入旧草稿和历史版本，不安装 Hermes。手工编辑、保存、检索、重启两次 | 正文与历史可回读，修订号符合预期。缺模型有清楚提示，保存不依赖模型 | CoreV2.test_unplugged_upgrade · 合成旧数据副本 |
| R7-02 | 唯一运行时 | 旧配置残留 basic，分别测试识别、问答、自动整理、复核；移除 Hermes 后重复 | 模型任务只能通过 Hermes。失败只保留本地读取和手工能力，不启动第二个 Agent | HermesOnly.test_runtime_is_not_selectable |
| R7-03 | 请求计数 | 四路并发，17 次总预算模拟 48 次请求。额外覆盖工具后续请求、重试与复核 | 网关只放行 17 次并拒绝 31 次。按组汇总与实际出口一致。不把离线响应记为外发 | DeliveryEvaluation.test_parallel_delivery_reports_match_transport_budget |
| R7-04 | 真实验收 | 整合后固定版本和虚构数据，先无外发跑 SDK 回环，再按已确认额度做真实问答与独立复核 | 分开报告模型、工具、引用和复核。重试计入总额，未跑和预算中止不得记为通过 | tests.hermes_loopback、tests.core_eval、tests.v2_flow · 各轮成绩单列 |
