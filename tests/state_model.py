"""Independent expected state, compared with both replay engines."""
from itertools import product
import random
import subprocess
import json
from tests.benchmark_events import python_view

OPS = ['报告已提交','报告已取消','报告重新开启','报告改到2026/12/20','报告改到2026年12月22日','请问报告已提交吗？']


def run():
    rng = random.Random(8613)
    paths = [p for i in range(5) for p in product(range(6), repeat=i)]
    paths += [rng.choices(range(6), k=rng.randint(5,35)) for _ in range(128)]
    inputs, expected = [], []
    for path in paths:
        state, due, done, applied = None, '', False, []
        rows = []
        for i, op in enumerate([-1, *path]):
            body = OPS[op] if i else '明天提交报告'
            rows.append(dict(taskMode='legacy',day='2026-12-14',time=f'09:{i:02}',id=str(i),p='Pilot',title='',body=body))
            if i==0 or op==5 or done != (op==2):
                continue
            applied.append(str(i))
            state = ['completed','cancelled','reopened','rescheduled','rescheduled'][op]
            done = op < 2
            if op >= 2:
                due = ['', '2026-12-20','2026-12-22'][op-2]
        rng.shuffle(rows)
        inputs.append(rows)
        expected.append([[['0',done,state,due]],sorted(applied)])
    js = """
    const {replayEvents}=require('./src/ontology')
    const cases=JSON.parse(require('node:fs').readFileSync(0,'utf8'))
    process.stdout.write(JSON.stringify(cases.map(rows=>{
      const v=replayEvents(rows,'2026-12-31')
      return [rows.flatMap(x=>v.extract(x).items.filter(i=>i.k==='todo')
        .map(i=>[x.id,i.done,i.state,i.when||''])),
        v.events.filter(e=>e.status==='applied').map(e=>e.source.x.id).sort()]
    })))
    """
    web = json.loads(subprocess.check_output(['node','-e',js], input=json.dumps(inputs).encode()))
    for rows,path,want,actual in zip(inputs,paths,expected,web,strict=True):
        states, events = python_view(rows)
        py = [states, sorted(e[0] for e in events if e[2]=='applied')]
        assert want == py == actual, (path,want,py,actual)
    print('Matched',len(paths),'task histories on both engines')


if __name__ == '__main__':
    run()
