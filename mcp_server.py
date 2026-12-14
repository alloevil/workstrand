"""Explicitly launched stdio only. Grants a trusted host read-only access."""
from mcp.server.fastmcp import FastMCP
import server as s
from backend import intelligence as intel
from backend import memory_engine as mem

mcp=FastMCP('Workstrand')
@mcp.tool()
def search_notes(query:str,project:str|None=None):
    """Search current notes by keyword without contacting model services."""
    return mem.search(s,query[:300],intel.scoped(s,dict(project=project)),limit=8)[0]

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

if __name__=='__main__':
    if not (s.DATA/'desk.sqlite3').exists():
        raise SystemExit('Launch Workstrand before first use')
    mcp.run(transport='stdio')
