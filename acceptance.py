"""Only synthetic examples. Never import, export or mutate the live database."""
import json, platform, sqlite3, sys, tempfile, time
from pathlib import Path

def offline():
    # Run this in a dedicated process, before importing the local server.
    import server as s
    with tempfile.TemporaryDirectory(prefix='workstrand-') as tmp:
        s.DATA=Path(tmp)/'离线测试 sample'
        s.opt=lambda key,default='':default
        s.AUTO=False
        s.setup()
        item=dict(id='test-a',title='样本检查',body='决定：先验证常见问题页。',day='2026-12-08',time='12:00',p='FAQ',wiki=False)
        first=s.update(dict(rev=0,rows=[item]))
        stale=s.update(dict(rev=0,rows=[]))
        s.setup()
        with s.db() as c:
            saved=s.state(c)
            ok=c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        archive=s.dispatch('/journal',{})
        # Upgrade a synthetic database without the new projection tables.
        with s.db() as c:
            c.executescript('DROP TABLE deep_links; DROP TABLE deep_runs;')
        s.setup()
        with s.db() as c:
            migrated=bool(c.execute("SELECT 1 FROM sqlite_master WHERE name='deep_runs'").fetchone()) and s.state(c)['rows']==[item]
        modified=dict(item,body='决定：推迟到下周。')
        s.update(dict(rev=1,rows=[modified]))
        with s.db() as c:
            backup=json.loads(c.execute('SELECT snapshot FROM backups WHERE rev=1').fetchone()[0])
        s.update(dict(rev=2,rows=backup))
        restored=s.dispatch('/journal',{})
        major=Path(__file__).with_name("VERSION").read_text(encoding="utf8").strip().split(".")[0]
        result=dict(platform=platform.system(),architecture=platform.machine(),python=platform.python_version(),
                    sqlite=sqlite3.sqlite_version,embedded=(Path(sys.executable).parent.resolve()==(Path(__file__).parent/'runtime').resolve()),
                    checks=dict(ui=major.isdigit() and f'Workstrand V{major}' in s.HTML.read_text(encoding='utf8'),
                    sqlite=ok,reopen=first['rev']==saved['rev']==1 and saved['rows']==[item],
                    migration=migrated,restore=restored['ok'] and restored['rows']==[item],
                    history=archive['ok'] and archive['rows']==[item],concurrency=stale is None))
        return result

def test_host():
    import subprocess
    root=Path(__file__).resolve().parent
    raw=subprocess.check_output([sys.executable,'-X','utf8','-B',str(root/'acceptance.py')],
                                cwd=root,timeout=25,stderr=subprocess.DEVNULL)
    return json.loads(raw)

def model(s):
    from backend import probe, intelligence
    begin=time.monotonic()
    flags=probe.check(s)
    flags.update(probe.calibration(s))
    note=dict(id='n1',day='2026-12-08',title='虚构测试',p='Sample',body='决定先验证常见问题页。')
    try:
        result=intelligence.verify(s.chat(intelligence.prompt('research','zh'),json.dumps(dict(
            question='决定先验证什么？引用原文。',records=[note]),ensure_ascii=False)),[note])
        flags['citation']=any('常见问题页' in r['quote'] and '常见问题页' in v['text'] for v in result['items'] for r in v['refs'])
    except Exception:
        flags['citation']=False
    return dict(checks=flags,seconds=round(time.monotonic()-begin,2))


def free_memory_mb():
    # Available physical memory on the entire Windows host, not per-process usage.
    if platform.system()!='Windows':
        return None
    try:
        import ctypes
        from ctypes import wintypes
        class Status(ctypes.Structure):
            _fields_=[('length',wintypes.DWORD),('load',wintypes.DWORD),
                      ('total',ctypes.c_uint64),('available',ctypes.c_uint64),('rest',ctypes.c_uint64*5)]
        value=Status()
        value.length=ctypes.sizeof(value)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
            return value.available//(1024*1024)
    except Exception:
        pass

def jev():
    import check_jev, statistics
    start=time.monotonic()
    flags={'reachable':False}
    times=[]
    before=free_memory_mb()
    try:
        for i,(text,q,expected) in enumerate(check_jev.cases):
            probability,ms=check_jev.ask(text,q)
            if not 0<=probability<=1:
                raise ValueError('invalid score')
            flags['reachable']=True
            times.append(ms)
            flags['case'+str(i+1)]=(probability>=.5)==expected
    except Exception:
        pass
    flags['complete']=len(times)==len(check_jev.cases)
    return dict(platform='JEV · 127.0.0.1:8017',checks=flags,seconds=round(time.monotonic()-start,2),
                medianMs=statistics.median(times) if times else None,latenciesMs=times,
                availableSystemMiB=[before,free_memory_mb()])

if __name__=='__main__':
    report=offline()
    print(json.dumps(report))
    sys.exit(0 if all(report['checks'].values()) else 1)
