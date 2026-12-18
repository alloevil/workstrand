"""Read-only checks against a trusted Workstrand checkout. No server/config import."""
import json, sqlite3, sys
from pathlib import Path
from types import SimpleNamespace
from contextlib import closing
from unittest.mock import patch

def inspect(repo):
    if __name__=="__main__":sys.path.insert(0,str(Path(repo).resolve()))
    from backend import memory_engine as m, work_memory as w, intelligence as i, tools, runtime_agent
    results=[]
    def check(code,ok,detail):
        results.append(dict(id=code,passed=bool(ok),observed=detail))
    with closing(sqlite3.connect(':memory:')) as c:
        c.executescript('CREATE TABLE notes(id TEXT,raw TEXT);CREATE TABLE app(id INTEGER,rev INTEGER);INSERT INTO app VALUES(1,1);')
        m.setup(c,[])
        first=dict(id='a',p='星桥',title='星桥',body='接口清单',day='2026-04-01')
        later=dict(first,id='b',title='未来新增',body='不可提前看到',day='2026-04-03')
        rows=[]
        for date,next_rows in [('01',[first]),('03',[first,later]),('04',[first])]:
            with patch.object(m,'now',return_value='2026-04-'+date+'T10:00:00.000000+00:00'):
                m.changes(c,rows,next_rows)
            rows=next_rows
        c.execute('INSERT INTO notes VALUES(?,?)',('a',m.wire(first)))
        c.commit()
        cutoff='2026-04-02T00:00:00Z'
        snap=m.snapshot(c,cutoff)
        check('A1',snap['ok'] and snap['rows']==[first] and not snap['trash'],
              '4 月 2 日回放，正文 %d 条，回收站 %d 条。后者含 4 月 4 日的删除记录。'%(len(snap['rows']),len(snap['trash'])) if snap['trash'] else '无未来回收项')
        cfg={'MODEL_NAME':'fake','MODEL_URL':'fixture'}
        s=SimpleNamespace(db=lambda:c,state=lambda c:dict(rev=1,rows=rows),opt=cfg.get,MODE='sqlite')
        args=dict(project='星桥',q='接口清单',rev=1,use=True)
        with patch.object(runtime_agent,'run_hermes',return_value='{"items":[]}'):
            answer=i.agent(s,args)
        check('A2',not answer['items'] and len(answer['records'])==1,
              '模型未调工具，返回空 items。可读来源 %d 条，阶段 %s。'%(len(answer['records']),answer['failureStage']))
        note=dict(first,body='暂停',decisions=[dict(quote='暂停',state='withdrawn',version=1)])
        rec=m.record(note)
        fake=m.wire(dict(items=[dict(text='标记',refs=[dict(id='a',quote='excluded')])]))
        passed=i.verify(fake,[rec],originals={'a':rec})['items']
        check('A3',not passed,'确定性校验接受 %d 条只引用遮蔽占位符内部文字的声明。'%len(passed))
        wscope=w.Scope.parse(dict(project='星桥',knownAt=cutoff))
        check('A4',wscope.read(s)==[first],'Agent 历史正文仅含 4 月 1 日的 a。')
        with patch.object(runtime_agent,'run_hermes',side_effect=TimeoutError()):
            failed=i.agent(s,args)
        check('A5',failed['fallback'] and [r['id'] for r in failed['records']]==['a'],'抛出超时异常后可读来源 %d 条。'%len(failed['records']))
        session=w.EvidenceSession(s,w.Scope.parse(dict(ids=[])),1)
        reader=tools.Reader(session)
        empty=reader.invoke('open_record',dict(id='a'))+reader.invoke('look_up',dict(query='接口清单'))
        blocked=False
        try:reader.invoke('tasks',{})
        except w.ReadLimitError:blocked=True
        check('A6',blocked and not empty,'显式空 ID 集返回 %d 条，第三次读取被阻止 %s。'%(len(empty),blocked))
        check('A7',not i.sag_allowed(dict(sag=True,knownAt=cutoff)) and not i.sag_allowed(dict(sag=True,ids=[])),
              '历史查询和空 ID 范围均未授权外部索引。')
        # Equivalent replacement fields used by src/bridge.js.
        new=dict(first,id='c',body='暂停试用',replaces=dict(id='a',quote='接口清单'),
                 decisions=[dict(quote='暂停试用',state='confirmed',version=1)])
        rows=[dict(first,decisions=[dict(quote='接口清单',state='withdrawn',version=1,replacedBy='c')]),new]
        # A8 is a real state transition, including both the ledger and source rows.
        m.changes(c,[first],rows,ts='2026-04-05T10:00:00.000000+00:00')
        c.execute('DELETE FROM notes')
        c.executemany('INSERT INTO notes VALUES(?,?)',[(r['id'],m.wire(r)) for r in rows])
        records=tools.Reader(w.EvidenceSession(s,w.Scope.parse(dict(project='星桥')),1)).run('decision.history',{})
        check('A8',any('replaces' in r or 'replacedBy' in r for r in records),
              'decision_history 返回 ID %s，可见替代边 %d 条。'%([r['id'] for r in records],sum('replaces' in r or 'replacedBy' in r for r in records)))
    return results
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('python -B audit.py PATH_TO_REPO')
    data=inspect(sys.argv[1])
    print(json.dumps(data,ensure_ascii=False,indent=2))
    sys.exit(1 if any(not r['passed'] for r in data) else 0)
