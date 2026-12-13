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
    "SAG JS 入口（可选）": "SAG JS entry (optional)",
    "自动向上方服务提交新建和修改的工作记录，提取摘要和要点": "Send new and edited notes to this model for automatic extraction",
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
for n,(key,title) in enumerate([("MODEL_URL",tr("内网接口完整地址")),("MODEL_NAME",tr("模型名称")),("MODEL_KEY",tr("密钥（仅本次）")),("SEARCH_MODE",tr("检索方式")),("SAG_ROOT",tr("SAG 索引目录")),("SAG_JS",tr("SAG JS 入口（可选）"))],2):
    ttk.Label(frame,text=title).grid(row=n,column=0,sticky="w",padx=(0,12),pady=7)
    var=values[key]=tk.StringVar(value=cfg.get(key,"") if key!="MODEL_KEY" else "")
    field=ttk.Combobox(frame,values=["sqlite","sag-text","sag-fast","sag-deep"],state="readonly",textvariable=var) if key=="SEARCH_MODE" else ttk.Entry(frame,textvariable=var,show="*" if key=="MODEL_KEY" else "")
    field.grid(row=n,column=1,sticky="ew")
auto=tk.BooleanVar(value=bool(cfg.get("AUTO_EXTRACT",False)))
ttk.Checkbutton(frame,text=tr("自动向上方服务提交新建和修改的工作记录，提取摘要和要点"),variable=auto).grid(row=8,columnspan=2,sticky="w",pady=10)
ttk.Label(frame,text=tr("接口示例  https://内网主机/v1/chat/completions\nsqlite 仅查本机记录，sag-text 查原文，sag-deep 需预先配置决策服务。")).grid(row=9,columnspan=2,sticky="w")
result=tk.StringVar(value=tr("连接测试只发送一句测试文本。修改配置前请停止旧服务。"))
ttk.Label(frame,textvariable=result,wraplength=540).grid(row=10,columnspan=2,sticky="w",pady=10)
workflow=tk.BooleanVar(value=bool(cfg.get('AUTO_WIKI',False)))
ttk.Checkbutton(frame,text=('Automatically send all project logs to the model for Wiki drafts, including existing logs' if english else '自动向模型发送各项目日志并更新 Wiki 草稿（含历史记录）'),variable=workflow).grid(row=12,columnspan=2,sticky="w",pady=8)
ttk.Label(frame,text='Agent runtime' if english else 'Agent 运行框架').grid(row=13,column=0,sticky='w')
values['AGENT_RUNTIME']=tk.StringVar(value=cfg.get('AGENT_RUNTIME','basic'))
ttk.Combobox(frame,values=['basic','microsoft','pi','hermes'],state='readonly',textvariable=values['AGENT_RUNTIME']).grid(row=13,column=1,sticky='ew')
def settings():
    data={k:v.get().strip() for k,v in values.items()}
    url=data['MODEL_URL']
    if url and (urlsplit(url).scheme not in ('http','https') or not urlsplit(url).hostname):
        raise ValueError(tr("请填写有效的 HTTP 或 HTTPS 地址"))
    if (url or data['MODEL_NAME'] or auto.get() or workflow.get() or data['MODEL_KEY']) and not (url and data['MODEL_NAME']):
        raise ValueError(tr("请同时填写模型地址和名称"))
    if data['SEARCH_MODE']!='sqlite' and not Path(data['SAG_ROOT'] or '_not_set_').is_dir():
        raise ValueError(tr("请选择有效的 SAG 索引目录"))
    data['AUTO_EXTRACT']=auto.get()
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
            payload=json.dumps(dict(model=data['MODEL_NAME'],messages=[dict(role='user',content='Reply OK')])).encode()
            headers={'Content-Type':'application/json'}
            if data['MODEL_KEY']:headers['Authorization']='Bearer '+data['MODEL_KEY']
            req=urllib.request.Request(data['MODEL_URL'],payload,headers)
            with urllib.request.urlopen(req,timeout=20) as r:
                if not json.load(r)['choices'][0]['message']['content']:raise ValueError()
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
        out.write_text(json.dumps({**{k:v for k,v in cfg.items() if not k.endswith("_KEY")},**data},ensure_ascii=False,indent=2),encoding='utf-8')
        out.replace(path)
        env={**os.environ,**{k:str(v) for k,v in data.items()},'MODEL_KEY':key}
        subprocess.Popen([sys.executable,str(base/'server.py')],cwd=base,env=env,start_new_session=os.name!='nt',creationflags=getattr(subprocess,'CREATE_NEW_CONSOLE',0))
        root.destroy()
    except (ValueError,OSError) as e:
        messagebox.showerror(tr('无法启动'),str(e))
ttk.Button(frame,text=tr("测试模型连接"),command=test).grid(row=11,column=0,sticky="w")
ttk.Button(frame,text=tr("保存设置并启动"),command=launch).grid(row=11,column=1,sticky="e")
root.mainloop()
