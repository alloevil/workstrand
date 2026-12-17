# Workstrand 工作记忆技术设计

对应 [产品需求 R1–R7](WORK_MEMORY_PRD.zh-CN.md)。基于本地 Python 服务、React 工作台和 SQLite 变更日志。兼容现有桌面包，复用增量摘要、证据检查和任务变更复核。

## 设计选择

| 关注点 | 本轮决定 | 理由 |
| --- | --- | --- |
| 理解日志 | 模型直接给出可审阅的工作片段和事项，保留可选结构化事件 | 增加业务类别无需再加关键词分支 |
| 工具调用 | 一个 Agent 在受控 JSON 协议内按需查找，最多两轮补查 | 兼容仅支持 Chat Completions 的服务，成本可观测 |
| 持久数据 | SQLite 中的原始记录、变更序列、人工操作和 Wiki 版本 | 单机可部署，索引丢失可以重建 |
| 时态复盘 | 先按系统知悉时间重放，再按日志有效日筛选并重建状态 | 同一日期可以从不同知悉视角审视 |
| 外部资料 | 独立 SAG 目录默认仅展示，逐次允许后才交给模型 | 该目录与项目、日期及记录 ID 没有可靠的权限映射 |
| 写入 | 草稿预览、用户保存、版本校验、后台派生分离 | 模型不能直接修改任务、确认决策或覆盖 Wiki |

## 数据流与责任

~~~mermaid
flowchart TD
  A["原文和用户选择"] --> B["日志理解或问答"]
  B --> C{"需要补充材料"}
  C -->|是| D["范围内搜索和原文工具"]
  D --> B
  C -->|否| E["引文、版本与结构检查"]
  E --> F["只读回答"]
  E --> G["可编辑的保存预览"]
  G --> H["SQLite 记录与变更日志"]
  H --> I["按项目生成 Wiki 版本"]
  H --> J["重放历史状态"]
  I --> D
  J --> D
~~~

- 工作记忆是本次允许使用的记录和工具结果。历史事件取自 journal，任务与决策来自原文及人工操作。专题知识通过 editions 和手写 Wiki 维护。用户纠正作为有出处的样例，暂不做模型训练。
- 指令与记录分离。模型只返回候选事件、引文或只读工具请求。程序限制参数、过滤作用域、检查精确引文，禁止任意 SQL、文件路径、命令和写工具。模型判定仍可能出错，界面保留原文与人工更正入口。

## 接口契约

### 记录识别 R1、R2

`POST /suggest` 使用 `version=3`、`agent=true` 和轻量引擎。输入保留 draft、selected、projects、memory、rev。模型可返回如下结果。

~~~json
{"items":[{"text":"我明天复测。","project":"星桥","refs":[1],"evidence":"明天复测","facts":[{"kind":"todo","quote":"我明天复测"}]}]}
~~~

事件标签为可选信息。标签缺省时用普通工作记录承载证据。逐段验证正文连续性、事实引文、UTF-16 范围和项目来源。旧协议与 LangExtract 使用原兼容路径。只有开启历史参考且客户端请求时才可在作用域内补查。初始样例和补查合计最多 10 条，每项目至多 3 条，每条正文最多 240 字。模型借助编号引用样例，不能替用户选择新项目。保存沿用事务版本检查。

### 问答 R3、R6

基础 Chat Completions 路径接受 `{"tool":"search","query":"装配体"}`、`{"tool":"open","id":"a1"}`、`{"tool":"tasks"}`、`{"tool":"wiki","query":"远岚"}` 或终态 items。仅允许一个操作，工具返回限定长度的材料。前两轮允许补查，第三轮必须回答。自由文本另做一次独立复核，结构化状态仍由本地检查。其他运行时保留原入口。

默认按现有范围检索，SQLite FTS5 可用时优先，历史快照使用该快照自己的检索空间。外部资料仅在 sag 与 sagContext 同时启用且不受范围限制时参与问答。外部引文独立标识，不授予工作状态证明。仅选 sag 仍为独立展示。外部内容只读，不进入日志或自动 Wiki。历史视图禁止使用实时索引、Embedding、SAG 及实时专题。

### 时态 R4

`POST /agent` 新增两个可选参数。validOn 为 YYYY-MM-DD，表示截至哪一天的业务记录。knownAt 为带时区偏移的 ISO 时间戳，表示当时数据库已经收到的版本。日历输入按浏览器本地时间转换为 UTC。start、end 与有效日取交集，project 与 ids 继续收窄范围。

例如 4 月 8 日补录 4 月 5 日的决定。validOn 取 4 月 6 日，knownAt 取 4 月 6 日晚时不可见，改为 4 月 9 日晚后可见。重放前校验日志摘要链及现表，完整性失败则拒绝回看。升级前未入日志的旧版本无法凭空恢复。时间戳只代表本机入库顺序，摘要链不能提供防篡改认证。

业务时间采用日志日及已保存的手工操作日期。变更历史排除异步 knowledge 缓存。这里提供记录粒度的双时间查询，未实现任意实体关系的有效区间推理。

### 项目知识 R5

按项目汇总非演示、非 Wiki 日志，保留每个版本的来源摘要、引文和人工复核。记录改变时触发项目队列，生成时复用未变片段，签名过期的结果不得写入当前版本。工具可以在当前 AI 专题中找到相关结论，再取回范围内的原始记录。由生成物定位原文，可减少模型反复引用自己。时间回看与受限查询不得借助范围之外的专题。手写 Wiki 与 AI 版本分开维护。

## 验收与回退 R7

在仓库根目录运行以下离线命令，测试只使用虚构记录。

~~~sh
python -m unittest tests.test_desk.WorkMemory
python -m tests.unit_gate tests.test_desk tests.test_capture tests.test_upgrade
python -m tests.pcc_eval
npm run check
npm run build
python -m scripts.package_app
python -m scripts.release_check dist/Workstrand.zip
python -m tests.test_service dist/Workstrand.zip
~~~

需要本地模型时在设置中指定获准的接口。未提供模型配置仍返回本机来源。参考历史、自动提取、自动 Wiki、SAG 与向量检索各自单独控制。回退时可关闭智能入口或使用上版服务和匹配的前端。新设计复用原表及可选字段，不迁移原始日志。不要回滚用户数据库来回退代码。

## 参考

- [LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) 的持续维护与原始材料分离。
- [Utopia](https://github.com/deeplethe/utopia) 和 [Graphiti](https://github.com/getzep/graphiti) 的时态与来源设计。
- [SAG-Wiki CLI](https://sag-wiki.zleap.com/zh/docs/cli) 的索引、匹配与目录约束。
