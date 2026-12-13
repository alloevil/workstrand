"""Explicitly launched stdio only. Grants a trusted host read-only access."""
from mcp.server.fastmcp import FastMCP
import server as s
import intelligence as intel
import memory_engine as mem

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

if __name__=='__main__':
    if not (s.DATA/'desk.sqlite3').exists():
        raise SystemExit('Launch Workstrand before first use')
    mcp.run(transport='stdio')
