# Workstrand 16 · Windows x64 便携版

详见 [V16 使用说明](versions/V16.md)。本机进度页支持运行自检并导出结果。

1. 将整个 ZIP 解压到本机有写权限的独立文件夹。不要在压缩包内直接运行。无需系统 Python、Node、管理员安装或联网下载。
2. 双击 Start.bat。若浏览器未自动打开，访问 http://127.0.0.1:8765/ 。运行期间保留窗口，按 Ctrl+C 退出。遇到端口占用请先关闭另一份 Workstrand。双击 SelfTest.bat 可在临时目录测试 Python、SQLite 和日志校验。
3. 可选内网模型。便携包内置的 Python 只负责本地服务。模型功能另需装有 Hermes Agent 0.19.0 的 Python 环境，可用 HERMES_PYTHON 指定解释器绝对路径。先退出，再双击 Model.bat，输入受信任的完整 Chat Completions 地址和模型名。默认不开自动整理。若选 y，现有项目及后续变动记录会提交到该模型。密钥仅当前进程使用，之后启动可重新输入。换模型前确认端点，建议 HTTPS。禁用模型时关闭程序，移走 config.json 并检查系统相关环境变量。
4. 在项目日志中每行写一条关系，进入「决策中心 → 时态查询」。例子如下。

```
负责人：编辑甲 | 2026-12-01 | 2026-12-08
负责人：编辑乙 | 2026-12-08
归属：编辑乙 | 内容组 | 2026-12-05
阶段：试点
```

日期区间含首不含尾，省略时从记录日开始。选择 12 月 7 日和 8 日对比。可以按保存时刻回放，支持后补更正。推断以明示的关系为准。

## 数据和更新

关闭服务后备份整个 data 文件夹，包括历史。原文和配置在本机明文存放，切勿转发使用过的文件夹。升级时解压到新目录，关闭旧版，复制 data 的副本后再启动。网页版和便携版的数据分开，浏览器记录可在数据管理中导出、恢复，恢复前先备份。基础版不包含 Plus、Office 解析、定时简报和外置 Agent 依赖。无代码签名，遵循单位软件准入要求。

## English

Extract all files into a writable folder. Run Start.bat, keep the console open and browse to http://127.0.0.1:8765/ . Stop with Ctrl+C. SelfTest.bat uses temporary data. Hermes Agent is installed separately. Set HERMES_PYTHON to the interpreter with hermes-agent==0.19.0 installed. Model.bat configures a trusted Chat Completions endpoint and prompts for a session key. Automatic drafts opt in to sending existing and future project notes. Back up data/ with the service stopped. This archive contains the standard edition and the embedded CPython 3.14.10 runtime. See runtime/LICENSE.txt and THIRD_PARTY.txt. The only runtime configuration change is the module path in python314._pth.
