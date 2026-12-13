"""Optional readers. Only the bounded, already scoped evidence set is passed to the worker."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SCHEMA=dict(name='look_up',description='Find a phrase in the supplied evidence only.',
            parameters=dict(type='object',properties=dict(query=dict(type='string')),required=['query']))

def run(s,runtime,instruction,message,records):
    url=s.opt('MODEL_URL').rstrip('/')
    if runtime not in ('pi','hermes') or not url.endswith('/chat/completions'):
        raise ValueError('runtime')
    payload=dict(instruction=instruction,message=message,records=records,schema=SCHEMA,
                 baseUrl=url[:-len('/chat/completions')],model=s.opt('MODEL_NAME'),key=s.opt('MODEL_KEY') or 'local')
    exe=s.opt('HERMES_PYTHON') or sys.executable
    cmd=['node',str(ROOT/'runtime_pi.mjs')] if runtime=='pi' else [exe,'-I','-X','utf8',str(ROOT/'runtime_agent.py')]
    with tempfile.TemporaryDirectory() as tmp:
        env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','PATHEXT','SSL_CERT_FILE','NODE_EXTRA_CA_CERTS','LANG')}
        env.update(HOME=tmp,USERPROFILE=tmp,HERMES_HOME=tmp,TMP=tmp,TEMP=tmp,TMPDIR=tmp,
                   HERMES_NO_TELEMETRY='1',OTEL_SDK_DISABLED='true',NO_PROXY='*',PYTHONUTF8='1')
        raw=subprocess.run(cmd,input=json.dumps(payload).encode(),cwd=tmp,env=env,
                           stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=95,check=True)
        answer=json.loads(raw.stdout.decode().rsplit('WS_RESULT=',1)[1])
    return answer['text'],answer['counts']

def hermes():
    p=json.load(sys.stdin)
    from run_agent import AIAgent
    from tools.registry import registry
    from toolsets import create_custom_toolset
    counts=[]
    def search(args,**kwargs):
        q=args.get('query','').strip().lower()[:300]
        rows=[r for r in p['records'] if q and q in (r['p']+' '+r['title']+' '+r['body']).lower()]
        counts.append(len(rows))
        return json.dumps(rows,ensure_ascii=False)
    create_custom_toolset('workstrand_reader','Workstrand scoped reader',tools=['look_up'])
    registry.register(name='look_up',toolset='workstrand_reader',schema=p['schema'],handler=search)
    reader=AIAgent(base_url=p['baseUrl'],api_key=p['key'],model=p['model'],provider='custom',api_mode='chat_completions',
                   enabled_toolsets=['workstrand_reader'],skip_memory=True,skip_context_files=True,quiet_mode=True,
                   tool_delay=0,max_iterations=4)
    result=reader.run_conversation(p['instruction']+'\n'+p['message'])
    print('WS_RESULT='+json.dumps(dict(text=result['final_response'],counts=counts)),flush=True)
if __name__=='__main__':
    hermes()
