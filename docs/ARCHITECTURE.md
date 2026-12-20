# Workstrand · 架构与数据模型

## 后续架构方向

采用 **Hermes Agent + 标准化工具 + 确定性数据核心**。Hermes 负责选择工具，Workstrand 负责范围、原始证据、版本和写入。浏览器、本机 CLI 与 MCP 的目标是共享工具契约。详见[工作记忆技术设计](WORK_MEMORY_DESIGN.zh-CN.md)开头的迁移顺序与验收场景。

Hermes Agent 是唯一模型运行时。标准工具受同一项目、时间与版本快照约束。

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

本机编辑器通过 `/suggest` 版本 3 请求保存前的整理建议。保存后的后台提取、Wiki 生成和问答各自独立。浏览器单文件版仍可离线使用规则。

| 环节 | 实现和边界 |
| --- | --- |
| 草稿 | [编辑器](../src/EntryAI.tsx)发送草稿、项目名列表和已选项目。手动触发或开启自动识别后停顿约 1.4 秒触发。过期回复会丢弃，各段拼接后必须与输入完全一致。 |
| 历史 | 另行开启后，[检索](../backend/entry.py)按相邻字符对重叠、用户纠正和日期排序，排除 Wiki 和演示项。已选项目限制范围。最多 10 段，每项目最多 3 段，每段最多 240 字符。随附日期、项目、模板、字段名、纠正标记和已有的事件类型与阶段。 |
| 生成 | 模型拆出 1 到 12 个连续事件。每个事件返回类型、阶段、项目、原文依据、字段、事实和引用编号。例如「样件已签收，尚未验收」对应 `delivery.received`，通过验收后才用 `delivery.accepted`。 |
| 校验 | [原文定位](../backend/grounding.py)检查类型与阶段组合并逐字定位引文。重复引文必须指定第几次出现，从 1 开始。预订会议不得附带决策。结构化引擎对无效建议最多再请求一次，仍无效则整批拒绝，草稿保留。 |
| 展示与保存 | 根据段落语言给出默认模板名。引用同一项目下的纠正时，已记录的阶段必须匹配。旧记录可能没有阶段信息。其他类型可用 `other.recorded` 自定义名称，信息不足时 `note.unspecified` 留空。用户仍可修改项目和模板、移除字段和待办。 |

以「松塔明天检查管道。」为例，轻量引擎收到的模型回复可以是下面的形式。

```json
{
  "items": [{
    "text": "松塔明天检查管道。",
    "event_type": "inspection",
    "stage": "planned",
    "project": "松塔",
    "refs": [],
    "evidence": "明天检查管道",
    "fields": [{"name": "时间", "quote": "明天"}],
    "facts": [{"kind": "todo", "quote": "明天检查管道"}]
  }]
}
```

本机服务返回「检查计划」，`event.span` 为 `[2,8]`，时间字段的位置为 `[2,4]`。可选的 `value` 仅作为模型建议值展示。原文和字段摘录均保留。位置相对于当前段的 `raw`，用 JavaScript 的 UTF-16 码元计数，含起点、不含终点。重复的事件依据用 `evidence_occurrence` 指定次序，字段和事实用 `occurrence`。编辑原文或字段后清除旧事件定位，旧版本仍可回看。定位只能验证引文，不能证明结论或归属正确。

### 引擎选择

启动本机服务前设置环境变量 `DRAFT_ENGINE`，也可在本地服务配置中设置同名键。`light` 为默认值，`legacy` 沿用旧版自由命名，`langextract` 使用可选的 Google LangExtract。版本 2 客户端始终走旧版。基础版和便携包均无需安装额外库。可选库需单独安装到运行服务的 Python 环境中，缺少依赖时不会自动联网安装或改用其他模型。安装与离线验证命令见[三种引擎对照](EVALUATION.md#compare-journal-extractors)。

## Journal extraction

The editor calls version 3 of `/suggest`. On demand, or after a 1.4-second pause when enabled, it sends the draft, project names and selection to the local service. An independent history setting adds at most ten excerpts of up to 240 characters, at most three per project. Retrieval uses character pairs, corrections and recency within the selection. It excludes Wiki and demo entries. Background extraction after saving, Wiki generation and Q&A run separately.

Set `DRAFT_ENGINE` in the service environment or local configuration before startup.

| Value | Behaviour |
| --- | --- |
| `light` (default) | [Native extractor](../backend/grounding.py) requests JSON through the existing Chat Completions client. It validates each event type and stage locally, then selects a label in the segment language. |
| `langextract` | The [optional adapter](../backend/langextract_adapter.py) calls [LangExtract](https://github.com/google/langextract) with one example and a custom model backed by the same client. It checks each `event` and `event_attributes` pair against the library's character interval. URL fetching and fuzzy matching are off. One chunk and one pass are allowed per attempt. Install the library separately. |
| `legacy` | Use the earlier free-form template classifier. Version 2 clients always take this path. Old entries remain readable without event metadata. |

Both structured paths use [the same checks](../backend/entry.py). Up to 12 segments must reconstruct the draft. A validation failure permits one retry before the batch is rejected. A cited correction can keep its exact name within the same project, subject to a matching event pair when available. Use `other.recorded` for custom forms and `note.unspecified` for abstentions. These are suggestions. The user can revise the project and template or decline the entire batch.

Each accepted item retains literal fields and facts. The optional `event` object stores type, stage, evidence span, field spans with suggested values and fact spans in order. All offsets are half-open UTF-16 intervals relative to that item's `raw` string, including leading whitespace. Repeated quotes need a one-based occurrence. [Saving](../src/bridge.js) preserves the evidence and drops stale event metadata after text or field edits. [Validation](../src/ontology.js) checks that the saved spans reproduce the quotes. Exact matches cannot establish whether the stage or interpretation is correct. See [evaluation and replay](EVALUATION.md#compare-journal-extractors).

## 声明级验证

Workstrand 借鉴 [Proof-Carrying Claims](https://arxiv.org/abs/2612.18116) 的受限声明结构和确定性渲染方法。[验证器](../backend/claims.py)只对下表四种关系给出核验标记。模型提出结构与引用，不能为结构化声明填写结论、项目、期限或核验标记。

| 操作 | 证据与约束 |
| --- | --- |
| `work` | 逐字引用 `workStates` 中的完整事项。核对事项标识、状态、日期，从记录取回状态更新来源与有效期限。签收、验收通过和验收退回各自独立。 |
| `closed` | 引文必须在完成列表中，且没有另行记录的事项状态。仅陈述记录中已有完成标记。 |
| `decision` | `decisionStates` 的对应原句必须标为人工确认。已撤回、失效或缺少支撑记录的决定无法通过。 |
| `before` | 两条不同记录属于同一项目，各引用一整行，第一条记录的日期必须更早。只比较记录日期，不推断事件发生时间或因果。 |

同一条记录在输入批次内必须唯一，引文在标题与正文内也必须唯一。引用的原文、项目、日期和位置可供复核。事项状态仅对所选范围内的投影成立。例如仅查询截至周三的日志，会排除周四的验收记录。任何提取错误、错误录入或范围选择错误仍可能影响结论。快照摘要用于检测变化，不提供签名认证。

对于选定项目的单句交付，系统要求事件证据的原文位置和句意一致。无附加事项且证据覆盖整句时，明确的等待可以纠正误标的承诺，明确的退回可以纠正普通记录。不会由此推断验收通过。若已保存的分类漏掉同一主体、同一交付物的后续明确状态变化，系统暂停核验旧状态，直到有新的有效事件。仅当模型引用完整标题或正文、引文唯一且去掉句末标点后精确命中事项键时，才允许规范化引文。

## Claim verification

A saved v3 delivery can enter the same scoped replay as historical work. Python and JavaScript check the raw segment, its UTF-16 evidence span and an independent reading of the complete sentence under the shared grammar. Only an explicit request or promise with a named party and object starts tracking. A later date can revise a unique open promise. Receipt must precede acceptance or return. A return allows another receipt. Project, party (including explicit aliases) and object must match. Conflicting or ambiguous transitions stay unapplied.

The replay uses literal wording, never a model-normalized field. Unsupported wording can leave the projection incomplete. The preview lets users skip the delivery event. Corrections and edited source text suppress stale associations. Scoped replay recomputes status before proof verification, so changing a receipt's project can invalidate a later acceptance.

Before saving, a complete single-sentence quote without additional facts can correct a promise label to a request or a generic record to an explicit return. Neither correction can grant acceptance. A later explicit but unrecognized transition for the same party and object withholds proof of a superseded status. A full, unique title or body citation may retain sentence punctuation if removing it yields the exact work key. A partial quote or invented punctuation fails verification.

For Agent answers and summaries, [intelligence.py](../backend/intelligence.py) accepts a restricted item inside the usual `items` array.

```json
{"frame":{"op":"work","state":"received"},"refs":[{"id":"a","quote":"Deliver the checklist"}]}
```

The trusted input is the scoped projection exposed to the generator. The [renderer](../backend/claims.py) checks the exact grammar, resolves unambiguous citations, validates the requested relation and fills all factual slots from records. A `work` frame binds to a projected work ID and its status. The other operations take no state argument. They report a completion mark (`closed`), a confirmed decision (`decision`) or strictly ordered record dates in one project (`before`). The latter needs two references in chronological order. Unsupported frames are omitted without a prose fallback.

Proofs carry the frame, record identity, half-open UTF-16 offsets relative to the cited title or body, and a SHA-256 digest of the projected input row. The renderer uses Chinese or English. It makes no model call. Cached claims are reconstructed and compared before reuse. Current AI editions and reports are checked again on read. Historical pages lose their current badge. Grouping cannot merge a checked frame with generated prose.

Free-form items retain the separate model review. They never receive the deterministic badge. Journal highlights establish literal alignment only. A copied Wiki document is ordinary editable text. This adaptation of [Proof-Carrying Claims](https://arxiv.org/abs/2612.18116) does not verify the real-world accuracy of the records, completeness of retrieval or the correctness of the underlying event projection.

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

基础版保留标准库。增强版使用 FastAPI、Pydantic、Hermes Agent (optional external Python)、APScheduler。日志和编辑器使用 React 与 TypeScript，与原生 JavaScript 工作区共享数据。前端预构建包随源码分发。

本版适用于文字日志。每次提交仍携带整个工作区，单次请求小于 32 MiB，备份最多保留十个工作区快照，浏览器配额通常更小。应先用代表性数据测量保存和搜索延迟。数据增长后优先改成按记录提交、增量索引和分页查询，再评估 SQLite FTS5 和中文分词。引入多人同步前必须设计身份验证、隔离、加密和冲突处理。MCP 写入、任意 YAML 本体、自动身份合并均尚未实现。

## 开源准备

打包使用明确文件清单，排除 config.json、数据库、真实笔记、令牌和宿主配置。发布前进一步检查示例、许可证、依赖分发条件和各平台实测结果。新增原创内容适用 [MITNC-1.0](../LICENSE)。此前按 Apache-2.0 发布的内容和第三方组件保留各自许可。

## Derived views

src/ontology.js contains extraction, graph export and a deterministic index over immutable rows. Each rebuild drops missing IDs and reuses unchanged extraction results. Each fact preserves source references. Topic membership means co-occurrence in a note, without assuming ownership. Optional aliases and reviewed arrays are saved through the existing note transaction. src/intelligence.js renders the bilingual projections. Demo and real rows never participate in the same projection. No extra database or background process is required.

## Release 8 modules

- backend/memory_engine.py maintains a source journal, independent of automatic extraction, plus disposable FTS5 and vector indexes. A journal digest covers the previous digest, UTC timestamp, record ID and source snapshot. Deleted rows use a tombstone. Integrity is local and unauthenticated.
- backend/intelligence.py groups notes, validates exact quotes, hashes batches and rejects stale project updates. Jobs are persisted in SQLite. The manual synthesis and background jobs share the projection and validation functions. Current decision state depends on the source version and linked evidence snapshots.
- backend/enhanced.py is an optional localhost ASGI transport. server.py retains the portable transport and dispatches both through the same methods. backend/probe.py uses only synthetic data. mcp_server.py offers opt-in stdio access.
- The seven roles use shared read-only search, lookup and decision tools. Hermes can make up to two read calls. If the model is unavailable, Workstrand displays local source excerpts only. Structured outputs are checked against scoped excerpts. The model never calls save or review endpoints.
- src/ui.tsx renders the Agent, Decisions and Overview views. src/bridge.js mediates access to the original renderer, editor and storage paths. Bundled React notices are in THIRD_PARTY.txt.
