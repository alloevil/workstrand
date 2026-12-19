"""Optional desktop launcher. Credentials stay in the server process."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from urllib.parse import urlsplit
import urllib.request

import locale
english = ('--en' in sys.argv or (not '--zh' in sys.argv and not (locale.getlocale()[0] or os.environ.get('LANG','')).lower().startswith(('zh','chinese'))))
labels = {
    "Workstrand · 本机设置": "Workstrand · Local settings",
    "启动工作台": "Launch Workstrand",
    "直接启动即可保存和查阅记录。模型和 SAG 可稍后配置。": "Start now to write notes. Models and SAG are optional.",
    "内网接口完整地址": "Full model endpoint",
    "模型名称": "Model name",
    "密钥（仅本次）": "Key (session only)",
    "检索方式": "Search mode",
    "SAG 索引目录": "SAG index folder",
    "在本机保留当前日志的明文副本，供 SAG 检索": "Keep a local plain-text copy of current journals for SAG",
    "副本存于 data/journal-mirror-v1。关闭并重启后清除。同步本身不调用 SAG。": "Stored in data/journal-mirror-v1. Turn off and restart to remove copies. Sync never runs SAG.",
    "用 SAG 检索工作台日志": "Search Workstrand journals with SAG",
    "每次勾选 SAG 会发送本次问题，并将所有项目当前可见的日志临时加入 SAG 桌面端共享的知识库。清理失败可能留下索引。sag-deep 还可能调用其他服务。": "Selecting SAG sends this question and temporarily indexes visible journals across projects in the knowledge base shared with SAG Desktop. Cleanup failures may leave an index behind. sag-deep may also use other services.",
    "SAG JS 入口（可选）": "SAG JS entry (optional)",
    "自动向上方服务提交新建和修改的工作记录，提取摘要和要点": "Send new and edited notes to this model for automatic extraction",
    "补录或修改待办及进展时，允许重发同项目后续记录": "Recheck later project notes after task or progress changes",
    "允许自动提取和已开启的复核发送更长的全文（上限从 14,000 提高到 56,000 字符）": "Allow extraction and enabled rechecks to send full notes up to 56,000 characters instead of 14,000",
    "允许一次发送超过 80 条同项目待办摘录（含排队和重试的记录）": "Allow over 80 same-project task excerpts per request, including queued notes and retries",
    "需开启自动提取。模型会再次收到后续记录原文和待办摘录，可能增加调用费用。": "Requires automatic extraction. Resending later notes and task excerpts to the model may incur extra charges.",
    "接口示例  https://内网主机/v1/chat/completions\nsqlite 仅查本机记录，sag-text 查原文，sag-deep 需预先配置决策服务。": "Example  https://intranet-host/v1/chat/completions\nsqlite uses local notes. sag-text matches text. sag-deep requires a decision service.",
    "连接测试只发送一句测试文本。修改配置前请停止旧服务。": "The test sends a sample sentence. Stop the previous server before launching.",
    "请填写有效的 HTTP 或 HTTPS 地址": "Enter a valid HTTP or HTTPS endpoint",
    "请同时填写模型地址和名称": "Enter both endpoint and model name",
    "请选择有效的 SAG 索引目录": "Choose a valid SAG folder",
    "请先填写模型信息": "Enter model settings first",
    "正在测试…": "Testing…",
    "已收到模型回复。": "Model response received.",
    "连接失败，请检查接口地址、证书、模型名和密钥。": "Check the endpoint, certificates, model name and key. ",
    "无法启动": "Unable to start",
    "测试模型连接": "Test model",
    "保存设置并启动": "Save and start"
}
def tr(text):
    return labels.get(text, text) if english else text
base = Path(__file__).resolve().parent
path = base / "config.json"
cfg = json.loads((path if path.exists() else base / "config.example.json").read_text(encoding="utf-8-sig"))
root = tk.Tk()
root.title(tr("Workstrand · 本机设置"))
root.minsize(610, 480)
frame = ttk.Frame(root, padding=22)
frame.pack(fill="both",expand=True)
frame.columnconfigure(1,weight=1)
ttk.Label(frame,text=tr("启动工作台"),font=("Microsoft YaHei UI",15,"bold")).grid(row=0,columnspan=2,sticky="w")
ttk.Label(frame,text=tr("直接启动即可保存和查阅记录。模型和 SAG 可稍后配置。")).grid(row=1,columnspan=2,sticky="w",pady=9)
values={}
journal=tk.BooleanVar(value=str(cfg.get('SAG_JOURNAL'))=='1')
mirror=tk.BooleanVar(value=str(cfg.get('SAG_JOURNAL_MIRROR'))=='1')
def refresh_source(event=None):
    local=values['SEARCH_MODE'].get()=='sqlite'
    journal_button.configure(state='disabled' if local else 'normal')
    root_entry.configure(state='disabled' if local or journal.get() else 'normal')
    if local or not journal.get():
        mirror.set(False)
    mirror_button.configure(state='disabled' if local or not journal.get() else 'normal')

for n,(key,title) in enumerate([("MODEL_URL",tr("内网接口完整地址")),("MODEL_NAME",tr("模型名称")),("MODEL_KEY",tr("密钥（仅本次）")),("SEARCH_MODE",tr("检索方式")),("SAG_ROOT",tr("SAG 索引目录")),("SAG_JS",tr("SAG JS 入口（可选）"))],2):
    ttk.Label(frame,text=title).grid(row=n,column=0,sticky="nw" if key=='SAG_ROOT' else "w",padx=(0,12),pady=7)
    var=values[key]=tk.StringVar(value=cfg.get(key,"") if key!="MODEL_KEY" else "")
    if key=='SAG_ROOT':
        source=ttk.Frame(frame)
        source.grid(row=n,column=1,sticky='ew',pady=5)
        source.columnconfigure(0,weight=1)
        root_entry=ttk.Entry(source,textvariable=var)
        root_entry.grid(row=0,column=0,sticky='ew')
        journal_button=ttk.Checkbutton(source,text=tr("用 SAG 检索工作台日志"),variable=journal,command=refresh_source)
        journal_button.grid(row=1,column=0,sticky='w',pady=5)
        ttk.Label(source,wraplength=410,text=tr("每次勾选 SAG 会发送本次问题，并将所有项目当前可见的日志临时加入 SAG 桌面端共享的知识库。清理失败可能留下索引。sag-deep 还可能调用其他服务。")).grid(row=2,column=0,sticky='w')
        mirror_button=ttk.Checkbutton(source,text=tr("在本机保留当前日志的明文副本，供 SAG 检索"),variable=mirror)
        mirror_button.grid(row=3,column=0,sticky='w',pady=3)
        ttk.Label(source,wraplength=410,text=tr("副本存于 data/journal-mirror-v1。关闭并重启后清除。同步本身不调用 SAG。")).grid(row=4,column=0,sticky='w')
        refresh_source()
        continue
    field=ttk.Combobox(frame,values=["sqlite","sag-text","sag-fast","sag-deep"],state="readonly",textvariable=var) if key=="SEARCH_MODE" else ttk.Entry(frame,textvariable=var,show="*" if key=="MODEL_KEY" else "")
    if key=='SEARCH_MODE':
        field.bind('<<ComboboxSelected>>',refresh_source)
    field.grid(row=n,column=1,sticky="ew")
auto=tk.BooleanVar(value=bool(cfg.get("AUTO_EXTRACT",False)))
recheck=tk.BooleanVar(value=auto.get() and cfg.get("AUTO_RECHECK_TASKS") is True)
long_notes=tk.BooleanVar(value=auto.get() and cfg.get("AUTO_LONG_NOTES") is True)
large_tasks=tk.BooleanVar(value=auto.get() and cfg.get("AUTO_LARGE_TASKS") is True)
options=ttk.Frame(frame)
options.grid(row=8,columnspan=2,sticky="w",pady=8)
ttk.Checkbutton(options,text=tr("自动向上方服务提交新建和修改的工作记录，提取摘要和要点"),variable=auto).pack(anchor="w")
check=ttk.Checkbutton(options,text=tr("补录或修改待办及进展时，允许重发同项目后续记录"),variable=recheck)
check.pack(anchor="w")
length_check=ttk.Checkbutton(options,text=tr("允许自动提取和已开启的复核发送更长的全文（上限从 14,000 提高到 56,000 字符）"),variable=long_notes)
length_check.pack(anchor="w")
task_check=ttk.Checkbutton(options,text=tr("允许一次发送超过 80 条同项目待办摘录（含排队和重试的记录）"),variable=large_tasks)
task_check.pack(anchor="w")
def sync_extraction_options(*_):
    if not auto.get():
        recheck.set(False)
        long_notes.set(False)
        large_tasks.set(False)
    for option in (check,length_check,task_check):
        option.configure(state="normal" if auto.get() else "disabled")
auto.trace_add("write",sync_extraction_options)
sync_extraction_options()
ttk.Label(options,text=tr("需开启自动提取。模型会再次收到后续记录原文和待办摘录，可能增加调用费用。"),wraplength=540).pack(anchor="w")
ttk.Label(frame,text=tr("接口示例  https://内网主机/v1/chat/completions\nsqlite 仅查本机记录，sag-text 查原文，sag-deep 需预先配置决策服务。")).grid(row=9,columnspan=2,sticky="w")
result=tk.StringVar(value=tr("连接测试只发送一句测试文本。修改配置前请停止旧服务。"))
ttk.Label(frame,textvariable=result,wraplength=540).grid(row=10,columnspan=2,sticky="w",pady=10)
workflow=tk.BooleanVar(value=bool(cfg.get('AUTO_WIKI',False)))
ttk.Checkbutton(frame,text=('Automatically send all project logs to the model for Wiki drafts, including existing logs' if english else '自动向模型发送各项目日志并更新 Wiki 草稿（含历史记录）'),variable=workflow).grid(row=12,columnspan=2,sticky="w",pady=8)
ttk.Label(frame,text='Hermes Agent · Python').grid(row=13,column=0,sticky='w')
values['HERMES_PYTHON']=tk.StringVar(value=os.getenv('HERMES_PYTHON') or cfg.get('HERMES_PYTHON',''))
ttk.Entry(frame,textvariable=values['HERMES_PYTHON']).grid(row=13,column=1,sticky='ew')
def settings():
    data={k:v.get().strip() for k,v in values.items()}
    data['SAG_JOURNAL']='1' if journal.get() else '0'
    data['SAG_JOURNAL_MIRROR']='1' if (data['SEARCH_MODE']!='sqlite' and journal.get() and mirror.get()) else '0'
    if (data['SEARCH_MODE']!='sqlite' and not journal.get()
            and (not data['SAG_ROOT'] or not Path(data['SAG_ROOT']).is_dir())):
        raise ValueError(tr("请选择有效的 SAG 索引目录"))
    url=data['MODEL_URL']
    if url and (urlsplit(url).scheme not in ('http','https') or not urlsplit(url).hostname):
        raise ValueError(tr("请填写有效的 HTTP 或 HTTPS 地址"))
    if (url or data['MODEL_NAME'] or auto.get() or workflow.get() or data['MODEL_KEY']) and not (url and data['MODEL_NAME']):
        raise ValueError(tr("请同时填写模型地址和名称"))
    data['AUTO_EXTRACT']=auto.get()
    data['AUTO_RECHECK_TASKS']=auto.get() and recheck.get()
    data['AUTO_LONG_NOTES']=auto.get() and long_notes.get()
    data['AUTO_LARGE_TASKS']=auto.get() and large_tasks.get()
    data['AUTO_WIKI']=workflow.get()
    data['WIKI_LANG']='en' if english else 'zh'
    return data
def test():
    try:
        data=settings()
        if not data['MODEL_URL']:raise ValueError(tr("请先填写模型信息"))
    except ValueError as e:
        return result.set(str(e))
    result.set(tr('正在测试…'))
    def do_test():
        try:
            from backend import runtime_agent
            from types import SimpleNamespace
            runtime_agent.run_hermes(SimpleNamespace(opt=data.get),'Reply OK','Connection check',[],None)
            text=tr('已收到模型回复。')
        except Exception as e:
            text=tr('连接失败，请检查接口地址、证书、模型名和密钥。')+type(e).__name__
        root.after(0,result.set,text)
    threading.Thread(target=do_test,daemon=True).start()
def launch():
    try:
        data=settings()
        key=data.pop('MODEL_KEY')
        out=path.with_suffix('.tmp')
        out.write_text(json.dumps({**{k:v for k,v in cfg.items() if not k.endswith("_KEY") and k!="AGENT_RUNTIME"},**data},ensure_ascii=False,indent=2),encoding='utf-8')
        out.replace(path)
        env={**os.environ,**{k:str(v) for k,v in data.items()},'MODEL_KEY':key}
        subprocess.Popen([sys.executable,str(base/'server.py')],cwd=base,env=env,start_new_session=os.name!='nt',creationflags=getattr(subprocess,'CREATE_NEW_CONSOLE',0))
        root.destroy()
    except (ValueError,OSError) as e:
        messagebox.showerror(tr('无法启动'),str(e))
ttk.Button(frame,text=tr("测试模型连接"),command=test).grid(row=11,column=0,sticky="w")
ttk.Button(frame,text=tr("保存设置并启动"),command=launch).grid(row=11,column=1,sticky="e")
root.mainloop()
