# Workstrand · 架构与数据模型

## V16 只读工作本体

[工作本体数据契约](../ontology.schema.json) 对当前项目按生效日期生成只读视图。原有 workstrand/1 导出继续可用。界面、Python 和 MCP 的影响分析共享 [workstrand.py](../workstrand.py)，使用[同一套证据和边界](versions/V16.md#semantics)。

## 从一条记录到可追溯的知识

用户写下「#发布评审 和 @编辑甲 开会。决定先小范围试用。待办：周五收集反馈。」系统保留完整原文，归入发布评审，提取编辑甲、一条决策和一条任务。下次点击「补充后续」写下验证结果，两个事件通过 follows 关联。修正打字错误用「编辑」，会保留旧版。要修正误判，用「原文与依据 → 校正分类」，不用改动笔记。

工作台以日期为入口，项目页展示长期脉络，知识关系导出面向其他应用。普通用户无需建立本体或维护关系表。

## 运行方式及边界

| 环境 | 存储 | 检索与提取 |
| --- | --- | --- |
| 单文件或私有站点 | localStorage，按浏览器和来源隔离 | 规则提取、原文和关键词匹配 |
| 本机 Python 服务 | data/desk.sqlite3 | 同上，可选 Chat Completions 和 SAG CLI |
| 体验示例 | 标签页内存 | 规则提取，绕开提交和模型接口 |

工作台按日期将草稿暂存到 sessionStorage，关闭浏览器标签页后不能依赖其继续保留。语言与外观是浏览器偏好。桌面本地服务仅绑定 127.0.0.1。手机打开私有站点使用独立数据。跨设备迁移需导出并恢复 JSON，当前没有后台同步、多人权限或冲突合并。

## 日志提取

在本机服务中，保存前的项目与模板建议走 `/suggest` 的版本 2 接口。保存后的后台提取、Wiki 生成和问答分别有自己的开关和请求流程。这里以「云雀完成导出。松塔明天检查管道。」为例。

| 环节 | 系统如何处理 | 如何核查 |
| --- | --- | --- |
| 草稿 | 把原文、项目名列表和已选项目传给本机服务。启用自动识别后，输入停顿约 1.4 秒触发。 | [EntryAI.tsx](../src/EntryAI.tsx) 会丢弃过期回答，并检查各段拼接后是否与草稿完全相同。 |
| 历史 | 仅在启用历史参考时检索。已选项目会限制候选范围。按相邻字符对的重叠、用户纠正和日期排序，最多 10 段，每项目最多 3 段，每段最多 240 个字符。 | [entry.py](../backend/entry.py) 的 `recall` 排除 Wiki 和演示项。历史上下文包括摘录、日期、项目、模板、字段名和纠正标记。 |
| 生成 | [server.py](../server.py) 将消息发给配置的模型。提示词要求保留原文，区分已完成和未来动作，逐段给出项目、引用、证据、字段、事实和模板名。 | 示例中第一段可归入「工作进展」，第二段可归入「检查计划」，并将「明天检查管道」列作待办建议。 |
| 校验 | `classify` 接受 1 到 12 段，逐段检查顺序、引用编号、字段和事实的原文依据。模型复制了完整的双语示例名时，对仅含汉字或仅含英文字母的段落选取对应名称。历史里已有的名称保持原样。 | 字段值必须是当前段的连续原文。「已于凌晨正式发布」可作证据，「已正式发布」省略中间文字，不能直接引用。 |
| 保存 | [bridge.js](../src/bridge.js) 保存核对后的分段、项目及整理信息。[ontology.js](../src/ontology.js) 将事实关联到原文，支持后续纠正。 | 当前记录可编辑。修改原文若使证据失效，可到旧版本核查。 |

下面是第二段建议的示例。原文中的“明天”可以直接引用。若要展示具体日期，应另外计算并保留原文供核对。

```json
{
  "text": "松塔明天检查管道。",
  "project": "松塔",
  "refs": [],
  "evidence": "明天检查管道",
  "fields": {"时间": "明天", "事项": "检查管道"},
  "facts": [{"kind": "todo", "quote": "明天检查管道"}],
  "template": "检查计划"
}
```

这是模型响应中 `items` 数组的一项。模型返回的是建议。把“已检查管道”标成待办，即使引文完全匹配也属于语义错误。[评测与重放](EVALUATION.md#template-selection-across-event-stages)分别记录模板命中、语义复核、输出拒绝和成对通过率。

当前模板是自由文本。模型根据事件状态选名，程序没有独立的事件阶段枚举。格式或顶层分段列表不合格时，分类器可再请求一次。字段摘录、事实或分段边界校验失败会拒绝整批建议。用户仍可保留草稿。对日志建议的检查不包含第二个模型裁判。

### 可选改进

下面列出可以独立验证的改进。当前基础版无需安装下面提到的库。

- **结构。** 对明确支持 [JSON Schema 约束输出](https://developers.openai.com/api/docs/guides/structured-outputs) 的接口，分别约束事件类型和阶段，界面根据二者显示本地化名称，同时允许用户自定义。继续支持普通 Chat Completions。先用预约与纪要、报价与下单等成对案例验证。
- **证据。** 参考 [LangExtract](https://github.com/google/langextract) 的原文定位方法，为字段保存可核对的起止位置。区分展示用的标准化值与逐字证据。用重复文字、否定和跨句输入验证定位。
- **失败处理。** 参考 [Instructor](https://python.useinstructor.com/concepts/retrying/) 对校验重试和网络重试的区分，单独报告无效字段、超时和语义错误，并限制总请求数。保留原始响应以便在虚构样本上离线重放。

## Journal extraction

The local Python service handles draft suggestions through version 2 of `/suggest`. Background extraction after saving, Wiki generation and question answering use separate requests. The browser preview works without a model.

| Step | Data and checks |
| --- | --- |
| Context | [EntryAI.tsx](../src/EntryAI.tsx) sends the draft, project list and current selection on demand or after a 1.4-second pause when enabled. Optional history adds at most ten excerpts of up to 240 characters, at most three per project. The selection restricts the history search. |
| Retrieval | [entry.py](../backend/entry.py) ranks candidates by overlapping character pairs, corrections and recency. Excerpts include project, date, template, field names and correction status. Demo and Wiki entries are excluded. |
| Generation | [server.py](../server.py) sends messages to the configured Chat Completions endpoint. The model returns up to 12 ordered segments with projects, evidence, fields, facts, history references and free-form template names. It infers stage from the text. There is no separate stage enum. |
| Validation | Python checks references and requires field values and fact quotes to occur verbatim within their segment. A malformed response or invalid top-level item list can trigger one retry. An invalid field or boundary can reject the batch. The editor ignores stale replies and checks that the segments reconstruct the draft. |
| Review | [bridge.js](../src/bridge.js) saves the reviewed suggestions with the source. [ontology.js](../src/ontology.js) links facts to the text. Users can edit entries and inspect prior versions. |

The current classifier asks for JSON and validates the reply locally. Future experiments include [schema-constrained generation](https://developers.openai.com/api/docs/guides/structured-outputs) for event types and stages, [source offsets](https://github.com/google/langextract) for individual fields and [bounded validation retries](https://python.useinstructor.com/concepts/retrying/). These are design references. The basic Python installation requires none of those libraries.

See [evaluation and replay](EVALUATION.md#template-selection-across-event-stages) to compare automatic matches, reviewed names, rejected outputs and pairs where both stages pass.

## 数据契约

应用数据以记录为单位保存。核心对象和关系由工作记录派生，导出的版本标识为 workstrand/1。src/workspace.js 的 graph 函数输出 objects 和 relations 两个数组。

| 对象 | 标识与字段 | 语义 |
| --- | --- | --- |
| Event | id, date, time, text, version | 工作事件。日期是发生日期，允许补记 |
| Document | id, date, time, text, version | 手写或导入的 Wiki 文档 |
| Project | project:名称 | 当前按名称归并，不自动合并别名 |
| Person | person:姓名 | 文本提及，同名可能是不同人 |
| Memory | 事件 ID、版本、起始偏移组成的 ID，kind, text, done, origin | 一句原文及分类。来源为 user、rule 或 model |
| Evidence | note, version, start, end | 原文区间，采用 JavaScript UTF-16 码元，左闭右开 |

关系包括 Event → belongsTo → Project、Event → mentions → Person、Event → references → Document、后续 Event → follows → 早先 Event、Memory → supportedBy → Evidence、Evidence → in → Event。后续只表示关联，不自动断言因果或取代先前决定。相同原句在同一条记录内只呈现一次。

用 event.text.slice(evidence.start, evidence.end) 核对原文。项目知识页通过来源按钮打开原文并高亮句子。图导出仅覆盖当前版本。完整备份是记录数组，其中 versions 保存替换前的内容，corrections 记录按原句匹配的人工更正，closed 保存已完成的原句。编辑句子会改变匹配。删除一条记录同时移除该记录历史，数据库的短期备份可能仍有副本。

## 写入与推理

1. 规则预览和关联推荐在当前页面执行。手动识别或启用自动识别后，草稿可在保存前发送到配置的模型，具体范围见[日志提取](#日志提取)。
2. 服务端接收工作区版本号和记录数组，以事务保存。版本冲突返回 409，避免静默覆盖。客户端保存前应留意并行打开的窗口。浏览器独立模式不提供多窗口合并。
3. 生成任务按内容摘要标识。模型显式开启后，单个后台线程处理待整理项，旧请求只能更新摘要一致的记录。服务失效不阻塞手写日志。失败项可手动重试。
4. 人工分类优先，其次是规则，最后是模型摘录。模型摘要是可出错的辅助材料。模型提出的条目和人物需要在原文中匹配。拒绝把没有证据的猜测当作可导出的事实。
5. 模型只在本地服务配置后使用。自动整理发送单条记录及项目和日期。主动问答按需发送检索片段。SAG CLI 的决策服务由其独立配置控制。示例不调用上述接口。

## 源码导航

| 路径 | 职责 |
| --- | --- |
| src/EntryAI.tsx、backend/entry.py | 草稿建议、历史检索、原文与字段校验 |
| src/Journal.tsx、src/bridge.js | 记录编辑、分段保存和版本修订 |
| src/ontology.js、src/shell.html | 规则提取、原文定位和数据校验 |
| src/workspace.js | 工作区切换、原文、项目后续、版本与关系导出 |
| src/interactions.js | 草稿、快捷键、相关推荐、手机导航、撤销 |
| src/design.css、src/workspace.css | 主题变量、布局、响应式交互 |
| src/en.json、scripts/build.py | 构建时生成双语界面，不翻译用户原文 |
| configure.py | 可选的 Tk 桌面设置窗口 |
| server.py | HTTP 回环服务、SQLite、模型和 SAG 适配 |
| tests/test_desk.py、tests/test_graph.js | 离线测试，分别验证后端与双语领域逻辑 |

## 组件选择和扩展条件

基础版保留标准库。增强版使用 FastAPI、Pydantic、Microsoft Agent Framework、APScheduler。日志和编辑器使用 React 与 TypeScript，与原生 JavaScript 工作区共享数据。前端预构建包随源码分发。

本版适用于文字日志。每次提交仍携带整个工作区，单次请求小于 32 MiB，备份最多保留十个工作区快照，浏览器配额通常更小。应先用代表性数据测量保存和搜索延迟。数据增长后优先改成按记录提交、增量索引和分页查询，再评估 SQLite FTS5 和中文分词。引入多人同步前必须设计身份验证、隔离、加密和冲突处理。MCP 写入、任意 YAML 本体、自动身份合并均尚未实现。

## 开源准备

打包使用明确文件清单，排除 config.json、数据库、真实笔记、令牌和宿主配置。发布前进一步检查示例、许可证、依赖分发条件和各平台实测结果。项目采用 Apache-2.0，第三方组件保留各自许可。

## Derived views

src/ontology.js contains extraction, graph export and a deterministic index over immutable rows. Each rebuild drops missing IDs and reuses unchanged extraction results. Each fact preserves source references. Topic membership means co-occurrence in a note, without assuming ownership. Optional aliases and reviewed arrays are saved through the existing note transaction. src/intelligence.js renders the bilingual projections. Demo and real rows never participate in the same projection. No extra database or background process is required.

## Release 8 modules

- backend/memory_engine.py maintains a source journal, independent of automatic extraction, plus disposable FTS5 and vector indexes. A journal digest covers the previous digest, UTC timestamp, record ID and source snapshot. Deleted rows use a tombstone. Integrity is local and unauthenticated.
- backend/intelligence.py groups notes, validates exact quotes, hashes batches and rejects stale project updates. Jobs are persisted in SQLite. The manual synthesis and background jobs share the projection and validation functions. Current decision state depends on the source version and linked evidence snapshots.
- backend/enhanced.py is an optional localhost ASGI transport. server.py retains the portable transport and dispatches both through the same methods. backend/probe.py uses only synthetic data. mcp_server.py offers opt-in stdio access.
- The seven roles use shared read-only search, lookup and decision tools. The framework can make multiple tool calls, with a fallback to Chat Completions. Structured outputs are checked against scoped excerpts. The model never calls save or review endpoints.
- src/ui.tsx renders the Agent, Decisions and Overview views. src/bridge.js mediates access to the original renderer, editor and storage paths. Bundled React notices are in THIRD_PARTY.txt.
