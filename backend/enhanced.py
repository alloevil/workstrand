"""Opt-in ASGI transport, local-only. Keep the same storage and endpoints."""
import threading,datetime,webbrowser,os,sys,sqlite3
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import HTMLResponse,JSONResponse
from pydantic import BaseModel,Field,ConfigDict
from apscheduler.schedulers.background import BackgroundScheduler
from starlette.concurrency import run_in_threadpool
import uvicorn

class AgentQuery(BaseModel):
    model_config=ConfigDict(extra='forbid')
    q:str=Field(min_length=1,max_length=1600)
    role:str='research'
    project:str|None=None
    lang:str='zh'
    start:str=''
    end:str=''
    rev:int
    use:bool=False
    semantic:bool=False
    sag:bool=False
    previous:list[str]=Field(default_factory=list,max_length=4)

def backup(s):
    folder=s.DATA/'daily'
    folder.mkdir(exist_ok=True)
    path=folder/(datetime.date.today().isoformat()+'.sqlite3')
    if path.exists():
        return
    tmp=path.with_suffix('.part')
    target=sqlite3.connect(tmp)
    try:
        with s.db() as c:
            c.backup(target)
    finally:
        target.close()
    tmp.replace(path)
    for old in sorted(folder.glob('????-??-??.sqlite3'))[:-14]:
        old.unlink()

def create_app(s):
    app=FastAPI(openapi_url=None,docs_url=None,redoc_url=None)
    @app.middleware('http')
    async def localhost(request:Request,call_next):
        h=request.headers
        if h.get('host')!=s.HOST or (request.method!='GET' and (h.get('origin')!='http://'+s.HOST or
                h.get('content-type','').split(';')[0]!='application/json')):
            return JSONResponse({},403)
        if request.method=='POST' and (not h.get('content-length','').isdigit() or not 0<int(h['content-length'])<=32*1024*1024):
            return JSONResponse({},413)
        response=await call_next(request)
        response.headers.update({'Cache-Control':'no-store','X-Frame-Options':'DENY','Cross-Origin-Resource-Policy':'same-origin'})
        return response
    @app.get('/')
    def home():
        return HTMLResponse(s.HTML.read_bytes())
    @app.get('/state')
    def state():
        with s.db() as c:
            return s.state(c)
    @app.post('/{path}')
    async def invoke(path:str,request:Request):
        try:
            d=await request.json()
            if path=='agent':
                d=AgentQuery.model_validate(d).model_dump()
            if path=='document':
                from backend.office import extract_text
                return await run_in_threadpool(extract_text,d)
            result=await run_in_threadpool(s.dispatch,'/'+path,d)
        except Exception:
            raise HTTPException(400,'Request failed')
        if result is None:
            raise HTTPException(409,'Revision changed')
        return result
    return app

def launch(s):
    s.setup()
    for fn in (s.worker,s.wiki_worker):
        threading.Thread(target=fn,daemon=True).start()
    scheduler=BackgroundScheduler()
    scheduler.add_job(backup,'interval',hours=1,args=[s],next_run_time=datetime.datetime.now())
    if s.intel.enabled(s,'AUTO_DIGEST'):
        def daily():
            try:
                s.intel.run_digest(s)
            except Exception as e:
                print('Report failed:',type(e).__name__)
        scheduler.add_job(daily,'cron',hour=9,minute=0)
        scheduler.add_job(daily,'date',run_date=datetime.datetime.now()+datetime.timedelta(seconds=30))
    scheduler.start()
    if os.name=='nt' or os.getenv('DISPLAY') or sys.platform=='darwin':
        threading.Timer(1,webbrowser.open,args=['http://'+s.HOST+'/']).start()
    try:
        uvicorn.run(create_app(s),host='127.0.0.1',port=8765,proxy_headers=False,access_log=False)
    finally:
        scheduler.shutdown()
