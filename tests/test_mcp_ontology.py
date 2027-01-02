"""Real MCP stdio test. Use a disposable server directory, never the user's files."""
import asyncio
from pathlib import Path
import json
import shutil
import sys
import tempfile
import subprocess
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        for filename in ('server.py','mcp_server.py','workstrand.py'):
            shutil.copy(root/filename, tmp)
        (Path(tmp)/'backend').mkdir()
        for filename in ('__init__.py','capture.py','capture.json','events.py','entry.py','grounding.py','langextract_adapter.py','task_judgment.py','journal_mirror.py','journal_sync.py','memory_engine.py','terminology.py','alias_search.py','answer_types.py','qualifications.py','lexicon.py','work_terms.py','facts.py','tools.py','claims.py','work_memory.py','intelligence.py','fusion.py','deepfusion.py'):
            shutil.copy(root/'backend'/filename, Path(tmp)/'backend')
        rows=json.loads((root/'examples/impact.json').read_text(encoding='utf8'))
        subprocess.run([sys.executable,'-c',
            'import server as s,sys,json; s.setup(); s.update(dict(rev=0,rows=json.load(sys.stdin)))'],
            cwd=tmp,input=json.dumps(rows),text=True,check=True)
        params=StdioServerParameters(command=sys.executable,args=[str(Path(tmp)/'mcp_server.py')],cwd=tmp)
        async with stdio_client(params) as (reader,writer):
            async with ClientSession(reader,writer) as client:
                await client.initialize()
                names={v.name for v in (await client.list_tools()).tools}
                assert {'work_context','core_read','core_tools'} <= names
                assert not {'save','confirm','facts'} & names
                tools=await client.call_tool('core_tools',{})
                assert 'timeline.query' in str(tools.content)
                items=await client.call_tool('core_read',dict(tool='memory.search',args={'query':'Pilot'},project='Pilot'))
                assert not items.isError and 'Pilot' in str(items.content)
                blocked=await client.call_tool('core_read',dict(tool='save',args={}))
                assert blocked.isError
                out=await client.call_tool('work_context',{'day':'2026-12-08','project':'Pilot','changed':'Scope'})
                assert not out.isError,out.content
                facts=json.loads(out.content[0].text)['facts']
                assert [f['kind'] for f in facts].count('dependency') == 2
                assert 'review' in [f['kind'] for f in facts]
                print('MCP work_context stdio OK')


if __name__=='__main__':
    asyncio.run(main())
