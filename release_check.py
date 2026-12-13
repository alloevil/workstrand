"""Verify a local release against reviewed source files. Never scan live data."""
import ast
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import zipfile

BASE = Path(__file__).resolve().parent

def manifest(script, key):
    nodes = ast.parse((BASE / script).read_text(encoding="utf-8")).body
    return set(next(ast.literal_eval(n.value) for n in nodes if isinstance(n, ast.Assign)
                    and getattr(n.targets[0], 'id', None) == key))

def check(path):
    portable = path.name == 'Workstrand-Win64.zip'
    files = manifest('build_portable.py','files') if portable else manifest('package_app.py','entries')
    allowed = files | ({'Start.bat','Model.bat','SelfTest.bat'} if portable else set())
    reject = re.compile(r'(^|/)(\.git|\.openai|data|notes|\.env[^/]*|config\.json|__pycache__)(/|$)|\.(db|sqlite3?|log|pem|key|wsbk|bak)$', re.I)
    secret = re.compile(rb'-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-)[A-Za-z0-9_-]{25,}|/Users/[\w.-]+/|[A-Z]:\\Users\\[\w.-]+\\|[\w.-]+\.chatgpt\.site\b', re.I)
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        if archive.testzip() or len(names)!=len(archive.infolist()) or not allowed <= names:
            raise ValueError('Missing, duplicate or corrupt entries')
        if portable and 'runtime/LICENSE.txt' not in names:
            raise ValueError('Missing runtime license')
        for entry in archive.infolist():
            name = entry.filename
            if (stat.S_ISLNK(entry.external_attr >> 16) or '\\' in name or ':' in name or
                any(n in ('','.','..') for n in name.split('/')) or reject.search(name)):
                raise ValueError('Unsafe archive path')
            if portable and name.startswith('runtime/'):
                continue  # The build pins the upstream runtime ZIP by SHA-256.
            if name not in allowed:
                raise ValueError('Unlisted file')
            body = archive.read(name)
            if name in files:
                src = BASE / name
                if BASE not in src.resolve().parents or src.is_symlink() or src.read_bytes()!=body:
                    raise ValueError('Unexpected source: '+name)
            if secret.search(body):
                raise ValueError('Possible private content in '+name)
            if name == 'config.example.json':
                for key, val in json.loads(body).items():
                    if val and key.endswith(('_URL','_KEY','_NAME','_ROOT','_PROJECT','_SCHEMA','_JS','_DIR','_JAVA')):
                        raise ValueError('Nonempty sample setting: '+key)
    print(hashlib.sha256(path.read_bytes()).hexdigest(), ' '+path.name)

if __name__=='__main__':
    for arg in sys.argv[1:]:
        check(Path(arg))
