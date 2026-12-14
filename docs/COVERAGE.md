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
