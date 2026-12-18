# Workstrand 功能地图与验收

功能地图从源码提取入口，校验测试绑定和断言。产品项只标明关联场景，不能据此推断全部业务分支通过。页面和弹窗另有浏览器运行报告，接口按打包服务的实际响应核对。

| 入口 | 范围 | 关联测试 |
|---|---|---|
| product.curation | Wiki修订 | test_curation.mjs |
| product.intents | 跨项目关联 | test_links.mjs |
| product.signals | 项目线索 | test_progress.mjs |
| product.timeline | 决策时间线 | test_capture.py#test_work_history |
| product.topics | 知识专题 | test_graph.js |
| product.win | Windows便携包 | test_service.py#exercise |
| product.fusion | 分批融合 | test_v15.py#test_all_pairs |
| product.ontology | 时间推理 | test_temporal.mjs |
| product.react | React导航 | browser_qa.py#demo |
| product.semantic | 语义校准（模拟） | test_upgrade.py#test_calibration |
| product.journal | 记录与检索 | browser_qa.py#exercise |
| product.dates | 按日回放 | test_events.js |
| product.brief | 每日简报 | test_memory.js |
| product.overview | 年度项目总览 | browser_qa.py#demo |
| product.doc | Wiki文档 | browser_qa.py#journeys |
| product.people | 人物消歧 | test_upgrade.py#test_identity_replay |
| product.reviews | 核对证据 | test_desk.py#test_structured_review |
| product.history | 历史恢复 | test_reliability.py#test_history |
| product.assistant | 引用问答 | test_upgrade.py#test_search |
| product.runtime | 本地框架适配 | test_upgrade.py#test_plus |
| product.sag | 本地搜索（模拟） | test_desk.py#test_sag |
| product.language | 语言切换 | test_locale.js |
| product.platform | 跨平台包 | test_service.py#exercise |
| product.impact | 影响分析 | test_ontology.py#test_scope_and_evidence |
| product.context | 上下文 | test_mcp_ontology.py#main |
| product.release | 发行检查 | test_service.py#exercise |
| page.0 | 工作台 | browser_qa.py#demo |
| page.6 | 每日简报 | browser_qa.py#demo |
| page.1 | 历史回顾 | browser_qa.py#demo |
| page.8 | 项目总览 | browser_qa.py#demo |
| page.7 | 决策中心 | browser_qa.py#demo |
| page.5 | 知识专题 | browser_qa.py#demo |
| page.2 | Wiki 文档 | browser_qa.py#demo |
| page.3 | Agent 助手 | browser_qa.py#demo |
| page.4 | 项目知识 | browser_qa.py#demo |
| page.9 | 产品进度 | browser_qa.py#demo |
| dialog.brief | 简报 | dialog_checks.py#capture |
| dialog.copy | 复制 | dialog_checks.py#capture |
| dialog.data | 备份 | browser_qa.py#exercise |
| dialog.dates | 日期修复 | dialog_checks.py#backups |
| dialog.follow | 后续 | browser_qa.py#journeys |
| dialog.help | 帮助 | dialog_checks.py#capture |
| dialog.link | 关联 | browser_qa.py#journeys |
| dialog.past | 历史 | dialog_checks.py#capture |
| dialog.project | 项目 | dialog_checks.py#capture |
| dialog.reports | 自动报告 | dialog_checks.py#reports |
| dialog.review | 核对 | browser_qa.py#journeys |
| dialog.search | 搜索 | browser_qa.py#exercise |
| dialog.setup | 配置 | dialog_checks.py#capture |
| dialog.source | 依据 | browser_qa.py#journeys |
| dialog.synthesis | 合成 | dialog_checks.py#reports |
| dialog.template | 模板 | dialog_checks.py#capture |
| dialog.vault | 加密 | dialog_checks.py#backups |
| api./ | 标准请求 | resilience.py#verify |
| api./acceptance | 标准请求 | resilience.py#verify |
| api./core | 标准请求 | resilience.py#verify |
| api./facts | 拒绝无效请求 | resilience.py#verify |
| api./agent | 标准请求 | resilience.py#verify |
| api./ask | 标准请求 | resilience.py#verify |
| api./calibrate | 标准请求 | resilience.py#verify |
| api./deep-fusion | 拒绝无效请求 | resilience.py#verify |
| api./edition-review | 拒绝无效请求 | resilience.py#verify |
| api./editions | 标准请求 | resilience.py#verify |
| api./journal | 标准请求 | resilience.py#verify |
| api./ontology | 标准请求 | resilience.py#verify |
| api./owl | 标准请求 | resilience.py#verify |
| api./probe | 标准请求 | resilience.py#verify |
| api./preferences | 标准请求 | resilience.py#verify |
| api./suggest | 拒绝无效请求 | resilience.py#verify |
| api./project-links | 拒绝无效请求 | resilience.py#verify |
| api./reports | 标准请求 | resilience.py#verify |
| api./retry | 标准请求 | resilience.py#verify |
| api./retry-wiki | 标准请求 | resilience.py#verify |
| api./save | 标准请求 | resilience.py#verify |
| api./state | 标准请求 | resilience.py#verify |
| api./synthesis | 拒绝无效请求 | resilience.py#verify |
| api./wiki-revision | 拒绝无效请求 | resilience.py#verify |

## 如何复核

在仓库根目录使用 Python 3.12 和 Node 22。只使用合成数据。首次运行需要安装依赖。

```sh
npm ci
npm run build
python -m scripts.package_app
python -m scripts.build_demo
python -m tests.coverage_map
python -m tests.resilience
python -m tests.state_model
node tests/volume.js
node tests/endurance.js
node --expose-gc tests/soak.js
python -m tests.model_grounding
python -m tests.mutations
python -m pip install -r tests/requirements-browser.txt
python -m playwright install --with-deps chromium
python -m tests.browser_qa --engine chromium --seed 1214 --steps 60
```

- 复查并发、迁移、恢复时，先核对备份中记录 ID、标题和正文，再核对回收站。保存时浏览器可能限制离开提示，强制关闭仍可能中断未完成的操作。禁用锁或 IndexedDB 时建议单窗口操作。
- 运行浏览器用例时会写出操作记录、应用及演示的构建摘要、截图和 Playwright 轨迹。用 `python -m playwright show-trace dist/qa/trace.zip` 复盘。CI 保留七天。Chromium 对两次刷新后的工作台做像素比较，最多允许 16 个像素发生变化，且任一颜色通道差异不得超过 32。此检查能发现重复渲染不一致，下文另列跨版本截图覆盖范围。
- 状态模型穷举六种操作至四步，另加 128 组较长序列。变异检查只在临时副本修改代码。先核对正常基线，再检查断言是否能拦截故障。
- 规模测试覆盖一年内的合成记录。耗时和内存用来比较同环境表现，不代表真机连续运行一年。模型测试使用合成业务文本与模拟输出，无法推断特定生产模型质量。

每日任务使用运行序号作为随机种子，另对 365 条固定记录重算 12,000 轮。使用相同的 WS_SEED 和 WS_ROUNDS 可在本地复查。堆内存和延迟阈值用于发现明显退化，实际表现取决于设备和浏览器。

## 合并前验收

- 每次变更在 Linux、macOS 和 Windows 运行核心测试。额外用 Chromium、Firefox 和 WebKit 各运行两组固定种子，Chromium 再运行 60 步恢复序列。每轮工作区测试按场景记录实际打开的弹窗，场景断言通过后才计入。演示检查记录两种宽度下选中的页面编号和名称。随机点击不计入弹窗覆盖。
- 独立任务从六个浏览器作业收集七份 result.json，逐一核对运行编号、提交、应用和演示 SHA-256、引擎、种子、操作数、页面、弹窗与错误。缺项、重复、错误构建或失败记录都会阻断发布。本地复查时使用对应提交的构建，设置 GITHUB_SHA 和 GITHUB_RUN_ID 后运行 `python -m tests.evidence reports`，reports 下分别放置每次运行的 result.json。文件摘要用于发现串包，不提供防篡改保证。
- 使用完整 Git 历史运行 `python -m tests.upgrade_browser`。Chromium 从 #15 的实际页面写入、删除，然后升级到候选包，恢复后逐字段核对。加载 100 个项目的 10,000 条合成记录，刷新、检索并全量导出十轮。导入或单轮上限 90 秒，回收后 JS 堆小于 512 MiB，末轮较首轮增长小于 64 MiB。该检查不涵盖整个浏览器进程的内存，也不能排除长期泄漏。
- 在同一 Chromium 环境比较 #16 和候选演示的工作台、每日简报、项目总览及产品进度。沿用上文的像素阈值，截图与负载数据在 dist/upgrade。预期界面变化需复核前后截图，在后续提交中将 BASELINE 更新为已审核、能从 Git 历史取到的提交。不要因失败直接放宽阈值。
- `node tests/schedules.js` 用打包代码检查两窗口各自打开、申请锁和提交的 20 种交错顺序，组合编辑、删除、恢复共 180 例。每次持久化写入后从副本重新加载，检查旧回收站与新格式的一致性。这是有界检查，未穷尽浏览器调度方式。
- 离线草稿检查使用临时 SQLite 和模拟模型，核对范围外资料、错误引文、混合来源及推理中途编辑后的结果。它只能说明数据范围及引用校验行为，不能证明结论语义正确。真实模型、真机触控和长时间连续使用仍需单独验收。

## 持续质量检查

### 每个 PR

- 浏览器在每步操作完成后才记录动作、对象和下载的记录。汇总程序按随机种子单独重算动作、正文、删除与恢复顺序，并核对每条记录的 ID。空操作、重复刷新冒充完整流程、错误正文、丢失或重复 ID 均应失败。演示检查还会核对导航顺序。负例在 tests/test_guards.py 和 tests/evidence.py。
- 参与功能地图的 Node 断言套件通过 tests/assert_gate.cjs 统计实际执行的严格断言。静态检查拒绝单独用常量、同一表达式自比等常见占位写法。Python 单元测试从 tests.unit_gate 启动。仅标准依赖环境中的 Plus 测试、非 Linux 平台的两个 HermiT 用例允许跳过。Linux 运行 HermiT，安装增强依赖后重跑 Plus。简单计数与静态检查不能判断每个断言的业务含义。
- Chromium、WebKit 和 Firefox 模拟跨年、闰日、夏令时切换、唤醒、跨日输入、预存草稿、模板、弹窗打断及历史日期。Chromium 还会在同一标签页从上海时区切换到洛杉矶。午夜前已经开始的草稿保留记录日期。空白编辑器跟随当天，若当天已有草稿，首次输入会追加到已有内容。
- 日期属性测试每轮生成 1,200 个有效和异常样本，比较打包的 JavaScript 与 Python 的结果，包含历史版本、提醒、核对和证据。每日任务用运行编号换种子。SQLite 检查以页数限制触发 SQLITE_FULL，用子进程在迁移期间退出，核对重启后的记录、日志、版本与备份。这些实验不能模拟设备的所有断电和磁盘故障。
- 独立验收使用 Windows 作业上传的标准 ZIP，在 Linux 的 Chromium 中只通过界面和下载文件验证。两个隔离的浏览器配置之间迁移记录及后续关联。截断和篡改密文不得覆盖目标工作区。此用例不导入产品代码和其他测试的操作助手。
- 公开演示的 4 个视图以 #27 为基准，包含新增的设置按钮。多语言跨版本视觉检查保留 #17 的页面、脚本和已校对文案，只替换为独立提交固定的深浅主题样式（见 tests/upgrade_browser.py 的 THEME）。另检查正文、输入提示、项目标签、选中日期和主按钮等样本的文字对比度至少为 4.5∶1。在 Chromium 的 1366 × 900 视口对全部 10 个页面和 17 个弹窗各取一个固定状态，遍历 8 种语言和两类主题，合计 432 对。通过程序打开的弹窗只计视觉检查，交互检查仍由真实按钮流程负责。窄屏另有页面检查。比较清单和差异截图见 dist/visual。
- 变异检查只修改临时副本，按拦截数除以注入数计算得分。当前 29 个定向变异必须全部触发预期测试中的断言，包括日期、跨项目归属、存储迁移、并发和 AI 引用。编译失败或环境错误不计作检出。
- tests/ai_eval.py 包含 8 组中英文标准结论、逐字证据和反例，分别计算遗漏、来源错配、标准集不支持的结论、引文准确率、精确率和召回率。使用合成响应验证引用过滤与评测器。真实引文可能被配上错误结论，因此不能用引用通过率推断真实模型正确率。没有接入外部模型。

### 增量覆盖率

PR 按目标分支 SHA 对比，推送按前一提交对比，新分支按 origin/main 对比。对 src 下 JS、TS、TSX、shell.html 内联脚本和根目录及 backend 的 Python 业务代码逐文件要求变更可执行行覆盖率至少 90%。打包生成的 ui.bundle.js 不重复计算。JS 以 Istanbul 语句起始行计，同一行任一语句未执行即算漏测。Python 使用 coverage.py。当前六个核心函数 validate_days、update、syncDay、writeDraft、unchanged、writeBrowserRows 各自要求分支覆盖率至少 95%。这些数值只反映指定的覆盖率作业，不能作为全库总覆盖率。注入计数器的页面只写入 dist/quality，不参与打包。

在 Linux 完整检出仓库，执行前文构建和浏览器安装步骤后，以下命令可复查。BASE_SHA 设为待比较的基准提交。HermiT 用例另需 Java 和 owlready2。流水线的精确参数见 Workstrand tests。

```sh
npm ci --prefix tests/instrument --ignore-scripts
python -m pip install coverage==7.10.7
python -m tests.unit_gate tests.test_guards tests.test_integrity
python -m tests.ai_eval
python -m tests.calendar_browser chromium
python -I tests/accept_release.py
python -m tests.visual_matrix
mkdir -p dist/quality
python -m coverage run --data-file=dist/quality/.coverage --branch --source=. -m tests.unit_gate tests.test_integrity tests.test_capture tests.test_reliability tests.test_desk tests.test_upgrade tests.test_ontology tests.test_v14
python -m coverage json --data-file=dist/quality/.coverage -o dist/quality/python.json --omit='node_modules/*,tests/*,scripts/*'
python -m tests.diff_gate "$BASE_SHA"
```

## 历史记录故障的复现与验收

每日任务用运行编号作为 WS_SEED。三平台检查默认固定为 1827。每轮先执行替换、过期写入、删除、恢复、重启，再随机生成操作，合计 100 步。失败日志给出种子、从零开始的步骤号和操作前缀。记录失败提交、运行环境和最短已验证的失败前缀，先在原版本复现，再修复。将最小反例写成固定回归测试，不依赖随机种子再次命中。

在相同提交上设置 WS_SEED 后，运行以下命令。PowerShell 使用 $env:WS_SEED='1827'，Bash 使用 export WS_SEED=1827。

~~~sh
python -m tests.unit_gate tests.test_integrity tests.test_upgrade
python -m scripts.package_app
python -m tests.resilience
python -m tests.mutations
~~~

内存中的预期数据只来自合成操作。第二次回放从 ZIP 在空目录启动独立服务，以 HTTP 核对版本、笔记、历史和回收站。两次回放共用操作生成器和预期模型，不能排除模型本身的错误。另一个并发验证不依赖该模型，在读取历史和核对笔记之间完成一次真实保存，要求旧请求返回保存前的数据，下一次请求返回新版本。屏障未命中或超时均为失败。

修复交付前需保留失败证据和修复后的结果，检查移除修复或破坏恢复操作能重新触发对应断言。只使用临时目录和合成数据。未复现、环境故障和真实产品缺陷分开记录。

### 失败缩减与模型评测

每日历史回放失败时，缩减器在全新的数据库中分块删除操作，保留原始步骤编号及合成内容。只有异常类型和断言消息相同才接受缩减，最后再次复验。日志中的 Reduced journal trace 为 null 表示未稳定复现。缩减只覆盖以写入开头的数据库历史断言，不覆盖浏览器或网络故障。

默认 python -m tests.ai_eval 仅运行离线对照。加 --prompt 导出八道合成选择题，加 --response answers.json 对模型原始输出离线评分。只有显式加 --live 才通过应用配置的 MODEL_URL、MODEL_NAME 和可选 MODEL_KEY 发起一次模型请求，可能产生费用。评分只打印汇总，报告遗漏、错误归属、不支持的断言和过滤数量。该任务衡量限定选项下的证据选择能力，不能代表自由生成质量。不要提交凭证或私人笔记。
