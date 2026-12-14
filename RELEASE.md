# Workstrand 16 · 事脉

**图纸改了，需要重新检查哪些工作？** 在「决策中心 → 影响分析」选择项目、生效日和变更对象，展开每条依赖查看原文。工作台还会提示时间冲突和被替代方案下需要复核的待办。只读分析，无需模型。

- **Windows x64 免安装** 下载 `Workstrand-Win64.zip`，完整解压后双击 `Start.bat`，需要内网模型时用 `Model.bat`。未签名，请遵循单位软件准入要求。
- **已有 Python** 下载 `Workstrand.zip`。Windows 双击 `start.bat`，图形化内网模型配置用 `settings.bat`。macOS 和 Linux 使用 `sh start.sh`。基础版需要 Python 3.9+，建议 3.12。
- **离线体验** 打开包内 `dist/index.html`，影响分析展示虚构样本。分析真实项目请启动本机服务。浏览器数据和本机 SQLite 独立。
- **升级** 停止旧服务并备份整个 `data` 目录。将副本放进新解压的目录后启动。JSON 备份可迁移记录，恢复会覆盖目标工作区。不要公开数据库、导出文件和配置。
- **语言** 简中和英文为主要界面。繁中、日、韩、德、法、西班牙语为核心流程预览，部分页面沿用英文或简中。顶栏可分别设置界面、AI 回答和手动 AI 报告语言。模型是否遵从取决于服务。
- **开发者** 本机只读 `POST /ontology`、Python SDK、声明式扩展和 MCP `work_context`。见 [V16](https://github.com/alloevil/workstrand/blob/v16.0.0/V16.md)。

## English

Open **Decisions → Impact** to inspect changed decisions, outstanding tasks on direct follow-ups, downstream dependencies and conflicting assignments. Each result links to source evidence. No automatic changes or model calls.

Choose **Workstrand.zip** for the Python edition (3.9+, 3.12 recommended) or **Workstrand-Win64.zip** for the unsigned portable Windows x64 edition. Extract fully and launch `start.bat` on Windows or `sh start.sh` on macOS/Linux. Stop the old server and back up `data/` before upgrading. Desktop previews use separate browser storage. Advanced screens can fall back to English or Simplified Chinese in the six new preview locales.

Verify your chosen file against **SHA256SUMS**. In PowerShell, run `Get-FileHash .\\Workstrand.zip -Algorithm SHA256` or substitute the portable filename.
