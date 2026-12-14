<p align="center">
  <img src="images/strand-zh.svg" width="100%" alt="Workstrand 事脉 · 本地工作日志与决策追踪">
</p>

<p align="center">
  <a href="../README.md">English</a> · <strong>简体中文</strong> &nbsp; | &nbsp;
  <a href="https://github.com/alloevil/workstrand/releases/latest">下载</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="GUIDE.zh-CN.md">使用指南</a> ·
  <a href="versions/V16.md#work-ontology-api-and-sdk">Python SDK 与 MCP</a>
</p>

**为什么从测试全部页面改成先测常见问题页？** 事脉按项目整理工作日志、决定和后续进展。打开内置示例的时间线，就能看到团队因文章分类尚未统一而缩小了测试范围。点开任一决定，都能回到当时的原文。

![示例时间线保留了原测试计划、撤回原因和先测试常见问题页的替代决定。](images/decision-zh.png)

## 快速开始

1. [下载源码 ZIP](https://github.com/alloevil/workstrand/archive/refs/heads/main.zip) 并完整解压。
2. 用允许本地存储的浏览器打开 `dist/index.html`。无需安装软件或接入模型。
3. 点「看决策示例」打开上图的时间线。点「查看原文」核对记录，点「返回我的工作区」退出临时示例。

日常使用建议从[发布页](https://github.com/alloevil/workstrand/releases/latest)下载适合自己的版本。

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

## 数据保存在什么地方？

预览版使用浏览器存储，清理站点数据可能丢失记录。本机服务只监听本机，个人日志保存在 `data/desk.sqlite3`。**两个工作区不会自动同步。** 迁移时，先在原工作区选择「数据管理 → 备份 JSON」。恢复会覆盖目标工作区，请提前备份目标数据。

数据库、历史快照和普通 JSON 备份均为明文，请妥善保管。[可选的 AI 功能](GUIDE.zh-CN.md#开启内网模型)会向配置的接口发送相关内容。自动提取和自动 Wiki 默认关闭。

## 深入了解

[Windows 模型配置](GUIDE.zh-CN.md#windows-模型配置) · [语言设置](GUIDE.zh-CN.md#语言和影响分析) · [系统架构](ARCHITECTURE.md) · [参与开发](CONTRIBUTING.md) · [反馈问题](https://github.com/alloevil/workstrand/issues)

[跨平台测试](https://github.com/alloevil/workstrand/actions/workflows/test.yml) &nbsp; [Apache-2.0](../LICENSE)
