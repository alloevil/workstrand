# Workstrand development

Use synthetic data and no service credentials. Python 3.12 and Node 22 are the reference targets. The prebuilt UI is included. Run npm ci, npm run check, npm run build and python package_app.py after editing the React components. For changes to the plain JS editor only, run python package_app.py.

Run python test_desk.py, python test_upgrade.py, node test_graph.js and node test_intelligence.js. In an isolated environment with requirements-plus.txt installed, set TEST_PLUS=1 before running test_upgrade.py to exercise ASGI, document import, backup and the two-turn framework integration against a temporary loopback stub. No actual model is needed.

Keep zh and en experiences aligned. Use paper backgrounds, strong greens for selection, amber review labels and violet AI attribution. Always pair color with text. Preserve reduced motion, keyboard operation, both themes and narrow screens. Links to evidence must show original wording and revision. Shared functions live in src/bridge.js. src/ui.tsx owns the new views.

Avoid bundling real notes, runtime config, caches, credentials, virtual environments and binary dependencies in source releases. Contributions to Workstrand are under Apache-2.0. Check third-party terms and preserve notices. Use synthetic fixtures only.

Run the full matrix in .github/workflows/test.yml when changing the storage or capture flows. Check the built release with python release_check.py dist/Workstrand.zip and python test_service.py dist/Workstrand.zip. Use a separate checkout for public releases. Never publish development history or runtime directories.
