"""Standalone Windows launcher. The API key lives only in this process."""
import getpass
import json
import os
from pathlib import Path
import runpy
import sys
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent

def configure():
    # Windows console streams support Unicode, but redirected output may default to cp1252.
    if hasattr(sys.stdout,'reconfigure') and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding='utf-8')
    cfgfile=ROOT/'config.json'
    cfg=json.loads(cfgfile.read_text(encoding='utf-8-sig')) if cfgfile.exists() else {}
    print('内网模型 / Intranet model · Enter 保留现值 / keeps current value')
    def ask(key,label):
        old=cfg.get(key,'')
        return input(f'{label} [{old}]: ').strip() or old
    url=ask('MODEL_URL','完整地址 / Full URL (…/v1/chat/completions)')
    name=ask('MODEL_NAME','模型名 / Model')
    parts=urlsplit(url)
    if not name or parts.scheme not in ('http','https') or not parts.hostname or parts.username or parts.query or parts.fragment:
        sys.exit('请检查地址及模型名称 / Check URL and model name')
    print('仅发往所配置的模型 / Only use a trusted endpoint. HTTP 明文传输 / HTTP is unencrypted.')
    auto=input('自动提交项目记录并生成草稿？Send logs for automatic Wiki drafts? [y/N] ').lower()=='y'
    exe=os.getenv('HERMES_PYTHON') or ask('HERMES_PYTHON','Hermes Agent · Python')
    if not exe or not Path(exe).is_file():
        sys.exit('请指定安装了 Hermes 的 Python / Select your Hermes Python executable')
    cfg.pop('AGENT_RUNTIME',None)
    cfg.update(MODEL_URL=url,MODEL_NAME=name,AUTO_WIKI=auto,HERMES_PYTHON=exe)
    cfg.pop('MODEL_KEY',None)
    temp=cfgfile.with_suffix('.tmp')
    temp.write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8')
    temp.replace(cfgfile)

if __name__=='__main__':
    os.chdir(ROOT)
    if '--test' in sys.argv:
        from acceptance import offline
        result=offline()
        print(json.dumps(result,indent=2))
        if not all(result['checks'].values()):
            sys.exit('Workstrand portable check failed')
        print('Workstrand portable OK')
    else:
        if '--model' in sys.argv:
            configure()
        if (ROOT/'config.json').exists() and not os.environ.get('MODEL_KEY'):
            key=getpass.getpass('密钥（仅本次，可留空）/ Session API key (optional): ')
            if key:
                os.environ['MODEL_KEY']=key
        runpy.run_path(str(ROOT/'server.py'),run_name='__main__')
