"""Rebuild and package only the tracked, distributable sources."""
from pathlib import Path
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parent
subprocess.run([sys.executable, str(root/'build.py')], check=True)
entries = [
    'VERSION','RELEASE.md','docs/versions/V16.md','workstrand.py','ontology.schema.json','test_ontology.py','test_mcp_ontology.py',
    'test_locale.js','src/Impact.tsx','src/Language.tsx','src/language.js','docs/images/impact-zh.png',
    'examples/impact.json','examples/impact.zh.json','examples/quality.json',
    'locales/zh-TW.json','locales/de.json','locales/es.json','locales/fr.json','locales/ja.json','locales/ko.json',
    'LICENSE','NOTICE','docs/versions/V15.md','deepfusion.py','owl_bridge.py','test_v15.py','test_service.py','test_owl.mjs','src/Advanced.tsx','src/owl.ts','release_check.py',
    'docs/versions/V14.md','acceptance.py','src/Journal.tsx','src/Dialogs.tsx','test_v14.py','test_readers.py','runtime_agent.py','runtime_pi.mjs',
    'docs/versions/V13.md','src/curation.ts','src/ProjectBook.tsx','test_curation.mjs',
    'docs/versions/V12.md','src/links.ts','src/ProjectLinks.tsx','test_links.mjs',
    'docs/versions/V11.md','src/progress.ts','src/progress.css','src/ProgressView.tsx','src/signals.ts','test_progress.mjs',
    'docs/versions/V10.md','docs/versions/V9.md','docs/PORTABLE.md','portable.py','build_portable.py','fusion.py','src/temporal.ts',
    'test_temporal.mjs','bench_pi.mjs','bench_agents.py',
    'docs/UPGRADE.md','docs/CONTRIBUTING.md','THIRD_PARTY.txt','package.json','package-lock.json',
    'src/bridge.js','src/ui.tsx','src/ui.bundle.js','start-plus.bat','start-plus.sh',
    'enhanced.py','intelligence.py','memory_engine.py','probe.py','office.py','mcp_server.py',
    'test_upgrade.py','requirements-plus.txt','windows.lock','Dockerfile','.dockerignore','compose.yaml',
    'docs/GUIDE.zh-CN.md','docs/GUIDE.md','docs/images/strand-en.svg','docs/images/strand-zh.svg','docs/images/start-zh.png','docs/images/start-en.png',
    'docs/images/decision-zh.png','docs/images/decision-en.png',
    'docs/README.zh-CN.md','README.md','docs/ARCHITECTURE.md','.gitignore',
    'start.bat','settings.bat','start.sh','Start.command','settings.sh',
    'build.py','package_app.py','test_desk.py','test_graph.js',
    'server.py','configure.py','config.example.json','check_jev.py',
    'src/shell.html','src/workspace.js','src/interactions.js','src/workspace.css',
    'src/ontology.js','src/decisions.js','src/intelligence.js','test_intelligence.js','.github/workflows/test.yml','src/design.css','src/en.json','dist/index.html'
]
with zipfile.ZipFile(root/'dist/Workstrand.zip','w',zipfile.ZIP_DEFLATED) as out:
    for name in entries:
        out.write(root/name,name)
(root/"dist/SAG-Desk.zip").write_bytes((root/"dist/Workstrand.zip").read_bytes())
