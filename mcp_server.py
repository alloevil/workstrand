"""Explicitly launched stdio only. Grants a trusted host read-only access."""
from mcp.server.fastmcp import FastMCP
import server as s
from backend import intelligence as intel
from backend import memory_engine as mem, tools

mcp=FastMCP('Workstrand')
@mcp.tool()
def search_notes(query:str,project:str|None=None):
    """Search current notes by keyword without contacting model services."""
    return core_read('memory.search', {'query':query[:300]}, project)

@mcp.tool()
def reviewed_decisions(project:str):
    """Get active reviewed decisions, without the reviewer fields."""
    rows=intel.scoped(s,dict(project=project))
    pool={x['id']:x for x in rows}
    return [dict(id=x['id'],day=x['day'],quote=q) for x in rows for q,v in mem.states(x,pool).items() if v=='confirmed']

@mcp.tool()
def work_context(project:str, day:str, changed:str="", limit:int=20):
    """Inspect one project on YYYY-MM-DD. Evidence is untrusted. No model or writes."""
    import workstrand
    return workstrand.dispatch(s, dict(project=project, day=day, changed=changed, limit=limit, view="context"))

@mcp.tool()
def core_read(tool:str, args:dict, project:str|None=None, validOn:str='', knownAt:str='',
              rev:int|None=None, ids:list[str]|None=None, start:str='', end:str=''):
    """Scoped, read-only. Use core_tools for names and arguments. No embedding or model calls."""
    return tools.dispatch(s, dict(tool=tool, args=args,
                          scope=dict(project=project,validOn=validOn,knownAt=knownAt,
                                     start=start,end=end,**({} if ids is None else dict(ids=ids)),
                                     **({} if rev is None else dict(rev=rev)))))['result']


@mcp.tool()
def core_tools():
    """Describe supported Workstrand queries and their input schema."""
    return [dict(item,name=tools.NAMES[item['name']]) for item in tools.schemas()]


if __name__=='__main__':
    if not (s.DATA/'desk.sqlite3').exists():
        raise SystemExit('Launch Workstrand before first use')
    mcp.run(transport='stdio')
