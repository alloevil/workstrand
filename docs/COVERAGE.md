# Workstrand 功能地图与验收

本表登记主要入口及相关的测试文件。CI 检查入口清单和测试文件是否存在。登记不等于每个控件均已实测。主页面有浏览器操作和窄屏检查，弹窗有静态声明核对，部分仅验证底层逻辑。接口以无外部模型的标准发行包为准，五种无效请求预期被拒绝。

| 入口 | 范围 | 关联测试 |
|---|---|---|
| product.curation | Wiki修订 | test_curation.mjs |
| product.intents | 跨项目关联 | test_links.mjs |
| product.signals | 项目线索 | test_progress.mjs |
| product.timeline | 决策时间线 | test_v14.py |
| product.topics | 知识专题 | test_graph.js |
| product.win | Windows便携包 | test_service.py |
| product.fusion | 分批融合 | test_v15.py |
| product.ontology | 时间推理 | test_temporal.mjs |
| product.react | React导航 | browser_qa.py |
| product.semantic | 语义校准（模拟） | test_upgrade.py |
| product.journal | 记录与检索 | browser_qa.py |
| product.dates | 按日回放 | test_events.js |
| product.brief | 每日简报 | test_memory.js |
| product.overview | 年度项目总览 | browser_qa.py |
| product.doc | Wiki文档 | test_readers.py |
| product.people | 人物消歧 | test_upgrade.py |
| product.reviews | 核对证据 | test_desk.py |
| product.history | 历史恢复 | resilience.py |
| product.assistant | 引用问答 | test_desk.py |
| product.runtime | 本地框架适配 | test_upgrade.py |
| product.sag | 本地搜索（模拟） | test_desk.py |
| product.language | 语言切换 | test_locale.js |
| product.platform | 跨平台包 | test_service.py |
| product.impact | 影响分析 | test_ontology.py |
| product.context | 上下文 | test_mcp_ontology.py |
| product.release | 发行检查 | test_service.py |
| page.0 | 工作台 | browser_qa.py |
| page.6 | 每日简报 | browser_qa.py |
| page.1 | 历史回顾 | browser_qa.py |
| page.8 | 项目总览 | browser_qa.py |
| page.7 | 决策中心 | browser_qa.py |
| page.5 | 知识专题 | browser_qa.py |
| page.2 | Wiki文档 | browser_qa.py |
| page.3 | Agent助手 | browser_qa.py |
| page.4 | 项目知识 | browser_qa.py |
| page.9 | 产品进度 | browser_qa.py |
| dialog.brief | 简报（声明检查） | coverage_map.py |
| dialog.copy | 复制（声明检查） | coverage_map.py |
| dialog.data | 备份（声明检查） | coverage_map.py |
| dialog.dates | 日期修复（声明检查） | coverage_map.py |
| dialog.follow | 后续（声明检查） | coverage_map.py |
| dialog.help | 帮助（声明检查） | coverage_map.py |
| dialog.link | 关联（声明检查） | coverage_map.py |
| dialog.past | 历史（声明检查） | coverage_map.py |
| dialog.project | 项目（声明检查） | coverage_map.py |
| dialog.reports | 自动报告（声明检查） | coverage_map.py |
| dialog.review | 核对（声明检查） | coverage_map.py |
| dialog.search | 搜索（声明检查） | coverage_map.py |
| dialog.setup | 配置（声明检查） | coverage_map.py |
| dialog.source | 依据（声明检查） | coverage_map.py |
| dialog.synthesis | 合成（声明检查） | coverage_map.py |
| dialog.template | 模板（声明检查） | coverage_map.py |
| dialog.vault | 加密（声明检查） | coverage_map.py |
| api./ | 标准请求 | resilience.py |
| api./acceptance | 标准请求 | resilience.py |
| api./agent | 标准请求 | resilience.py |
| api./ask | 标准请求 | resilience.py |
| api./calibrate | 标准请求 | resilience.py |
| api./deep-fusion | 拒绝无效请求 | resilience.py |
| api./edition-review | 拒绝无效请求 | resilience.py |
| api./editions | 标准请求 | resilience.py |
| api./journal | 标准请求 | resilience.py |
| api./ontology | 标准请求 | resilience.py |
| api./owl | 标准请求 | resilience.py |
| api./probe | 标准请求 | resilience.py |
| api./project-links | 拒绝无效请求 | resilience.py |
| api./reports | 标准请求 | resilience.py |
| api./retry | 标准请求 | resilience.py |
| api./retry-wiki | 标准请求 | resilience.py |
| api./save | 标准请求 | resilience.py |
| api./state | 标准请求 | resilience.py |
| api./synthesis | 拒绝无效请求 | resilience.py |
| api./wiki-revision | 拒绝无效请求 | resilience.py |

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
- 运行浏览器用例时会写出操作记录、应用及演示的构建摘要、截图和 Playwright 轨迹。用 `python -m playwright show-trace dist/qa/trace.zip` 复盘。CI 保留七天。Chromium 对两次刷新后的工作台做像素比较，最多允许 16 个像素发生变化，且任一颜色通道差异不得超过 32。此检查能发现重复渲染不一致，跨版本外观仍需比较相同引擎、窗口宽度和合成日期的截图。
- 状态模型穷举六种操作至四步，另加 128 组较长序列。变异检查只在临时副本修改代码。先核对正常基线，再检查断言是否能拦截故障。
- 规模测试覆盖一年内的合成记录。耗时和内存用来比较同环境表现，不代表真机连续运行一年。模型测试使用合成业务文本与模拟输出，无法推断特定生产模型质量。

每日任务使用运行序号作为随机种子，另对 365 条固定记录重算 12,000 轮。使用相同的 WS_SEED 和 WS_ROUNDS 可在本地复查。堆内存和延迟阈值用于发现明显退化，实际表现取决于设备和浏览器。
