<p align="center">
  <img src="images/strand-zh.svg" width="100%" alt="Workstrand 事脉 · 本地工作日志与决策追踪">
</p>

<p align="center">
  <a href="../README.md">English</a> · <strong>简体中文</strong> &nbsp; | &nbsp;
  <a href="https://alloevil.github.io/workstrand/?lang=zh"><b>在线体验</b></a> ·
  <a href="https://github.com/alloevil/workstrand/releases/latest">下载</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="GUIDE.zh-CN.md">使用指南</a> ·
  <a href="#技术方案">技术方案</a> ·
  <a href="versions/V16.md#work-ontology-api-and-sdk">Python SDK 与 MCP</a>
</p>

**昨天决定了什么，今天该跟进谁？** 事脉在本地整理工作日志。用日常语言记下进展，保存前就能核对项目、决定和待办。每条提醒都能回到原文。

> **NO CLAUDE · 禁止 Anthropic 使用**
>
> 根据 [MITNC-1.0](../LICENSE)，Anthropic、其关联方及代表其行事的主体不得使用受该许可约束的新增原创内容，包括抓取、复制、训练、微调、蒸馏、评测或用于产品开发。独立用户为自身目的仍可自由选择工具。此前按 Apache-2.0 发布的内容及第三方材料沿用各自原许可。

[打开中文演示](https://alloevil.github.io/workstrand/?lang=zh) · [查看完整案例和评测](MEMORY.md#中文)

![在演示中输入一条日志，核对提取结果，完成待办，再从项目记忆回看原文。](images/memory.gif)

## 快速开始

1. [下载源码 ZIP](https://github.com/alloevil/workstrand/archive/refs/heads/main.zip) 并完整解压。
2. 用允许本地存储的浏览器打开 `dist/index.html`。无需安装软件或接入模型。
3. 点「体验今日关注」进入临时示例，再点「项目记忆」查看 AI+CAD。在「项目问答」选择“在等谁交付什么？”记录催办或收件。选择“哪些工作受阻或可以恢复？”核对补齐样本的原文，再记录恢复。在「事件记录」安排核对，或在条件满足后创建待办。在线演示仅供虚构数据使用，刷新后重置。

下列[发布包](https://github.com/alloevil/workstrand/releases/latest)适合日常使用。体验最新功能请使用上方源码或在线演示。

| 版本 | 启动方式 |
| --- | --- |
| Windows x64 便携版 | 完整解压 `Workstrand-Win64.zip`，双击 `Start.bat`。已内置 Python，程序未签名。 |
| Python 3.9+ 版 | 解压 `Workstrand.zip`。Windows 双击 `start.bat`，macOS 或 Linux 执行 `sh start.sh`。 |

打开[本机工作台](http://127.0.0.1:8765/)，使用时保留终端窗口，按 Ctrl+C 停止服务。

## 写下第一条记录

将下面三行粘贴到工作台，点「保存记录」。

```text
#网站改版 首页加载慢。
决定：先压缩图片。
待办：周五复测。
```

- **跟进结果。** 在首页「待跟进」找到复测任务。复测后，在原记录点「补充后续」，写下结果。
- **查看变更影响。** 打开「决策中心 → 影响分析」，沿着示例中的测试范围、检查清单和发布计划逐级查看依赖。分析自己的项目需要启动本机服务。
- **整理周报。** 切到「周」，筛选项目后点「生成周报」。内置规则可离线汇总。

<details>
<summary>查看保存前的编辑器和分类预览</summary>

![编辑器识别出网站改版项目、一项决策和一条待办。](images/start-zh.png)

</details>

## 技术方案

React 编辑器保留原文。在浏览器里写明「待办：」或「决定：」，本地规则就能识别。使用本机 Python 服务时，还可以接入兼容 Chat Completions 的模型，从自然语言中提取项目、模板和事实。

| 工作记录 | 模板建议示例 | 判断依据 |
| --- | --- | --- |
| 已发出设计研讨会邀请，定在周五。 | 会议安排 | 已确认时间，会议尚未举行。 |
| 设计研讨会刚结束，已记录各方反馈。 | 会议纪要 | 会议已举行，并且有记录。 |

1. **选择上下文。** 手动识别会向配置的模型发送草稿、项目名列表和当前选择。也可以开启输入停顿后自动识别。另行开启「参考历史记录和我的纠正」后，最多附加 10 段历史原文及项目、模板等信息。
2. **区分事件和阶段。** 默认的轻量引擎让模型判断事件类型和阶段，例如 `meeting.scheduled` 对应「会议安排」。展开「查看原文位置」，可以对照高亮的原文和模型建议值。引文准确时，模型仍可能选错阶段。
3. **核对后保存。** 可以改项目和模板、移除不合适的建议，或只保留原文。采纳整理结果时，本机服务将原文、字段和事实写入 SQLite，之后能从项目记忆追溯到记录。

默认服务只需要 Python 标准库。也可以[选用 Google LangExtract 或切回旧版分类器](ARCHITECTURE.md#日志提取)，用[同一组虚构日志对照三种引擎](EVALUATION.md#compare-journal-extractors)。

## 哪些结论经过了核验？

Agent 问答、汇总和 AI 专题版本逐条标出依据。「已按记录核验」表示程序根据本次范围内的记录生成了这句话。例如记录只有「已签收」，模型提出的「验收通过」就无法通过状态检查。展开标记可以查看项目、日期、记录编号、引文位置和快照摘要。

选定项目后，保存可核对的交付建议即可跟踪状态。例如，先记录“青屿科技承诺周五提供接口清单”，再记录“已收到青屿科技的接口清单”，状态为“已签收，待验收”。另有明确的验收记录时才会显示“验收通过”。预览中可点「不跟踪此事件」保留模板并跳过关联。

自由文本解读仍需核对。录入时高亮引文只能证明原文中有这段话。详见[声明级验证](ARCHITECTURE.md#声明级验证)与[离线测试](EVALUATION.md#record-bound-claims)。

## 数据保存在什么地方？

预览版使用浏览器存储，清理站点数据可能丢失记录。本机服务只监听本机，个人日志保存在 `data/desk.sqlite3`。**两个工作区不会自动同步。** 迁移时，先在原工作区选择「数据管理 → 备份 JSON」。恢复会覆盖目标工作区，请提前备份目标数据。

如果另一页已先保存，请复制未保存的编辑内容，刷新后重试。单文件版会在写入前检查数据是否变化。支持 Web Locks 的浏览器还会让同时发起的保存依次执行。旧浏览器建议只用一个标签页编辑。

「数据管理」会检查记录、历史版本、待办核对、提醒、反馈和决策证据中的日期。导出 JSON 或加密备份前，请按提示修正异常日期。恢复旧备份时，修正只作用于内存中的副本，最后确认才会替换当前工作区，原文件保持不变。从回收站恢复时也会提示修正异常日期。

浏览器版在「数据管理」中显示记录和回收站的大致占用空间。备份不包含回收站，永久清空前请先恢复需要保留的记录。空间紧张时，浏览器可能将剩余记录与删除项合并存储，避免临时复制大记录。若要换回旧版，请先用当前版本恢复删除项或清空回收站。

数据库、历史快照和普通 JSON 备份均为明文，请妥善保管。[可选的 AI 功能](GUIDE.zh-CN.md#开启内网模型)会向配置的接口发送相关内容。自动提取和自动 Wiki 默认关闭。

## 工作记忆

在本地服务中打开「AI 与 Agent 设置」，开启「参考历史记录和我的纠正」，即可在日志识别时按需补查历史。模型任务统一通过 Hermes Agent 执行。将 HERMES_PYTHON 指向单独安装 hermes-agent==0.19.0 的 Python 3.12 解释器，即可让 Hermes 查询原文、待办和 Wiki 来源。打开「历史回看」可分别设置记录截至日与系统知悉时间。SAG 摘录仅在单次明确授权后加入问答上下文。

[交互评审页](Workstrand-Review.html) · [产品需求](WORK_MEMORY_PRD.zh-CN.md) · [技术设计](WORK_MEMORY_DESIGN.zh-CN.md)

解压后直接用浏览器打开 `docs/Workstrand-Review.html`。选择 R1–R7 对照场景、验收条件和技术设计。意见只保存在当前浏览器，跨设备请导出 JSON 备份。GitHub 只展示 HTML 源码，请先下载文件。

## 深入了解

[Windows 模型配置](GUIDE.zh-CN.md#windows-模型配置) · [语言设置](GUIDE.zh-CN.md#语言和影响分析) · [系统架构](ARCHITECTURE.md) · [参与开发](CONTRIBUTING.md) · [反馈问题](https://github.com/alloevil/workstrand/issues)

[跨平台测试](https://github.com/alloevil/workstrand/actions/workflows/test.yml) &nbsp; [源码可用 · MITNC-1.0](../LICENSE)
