# Workstrand development

Use synthetic data and no service credentials. Run commands from the repository root with Python 3.12 and Node 22.

## Repository layout

| Path | Purpose |
| --- | --- |
| `src/` and `locales/` | Editor, React views, styles and translations |
| `backend/` | Storage, extraction, inference and optional integrations |
| `scripts/` | UI builds, packaging, release checks and benchmarks |
| `tests/` | Python and Node tests |
| `docs/` | User guides, screenshots and version notes |
| `dist/index.html` | Prebuilt offline workspace |

The public Python SDK remains in `workstrand.py`. Start the service with `python server.py`.

## Review a work-memory change

Use [the interactive review](Workstrand-Review.html) to identify the affected requirement IDs before changing behavior. Record the expected behavior, an example that must still be rejected, and the regression command in the PR. Treat review decisions and test results separately. Exported notes are private by default.

1. Update [the product requirements](WORK_MEMORY_PRD.zh-CN.md) and [the design](WORK_MEMORY_DESIGN.zh-CN.md) when the contract changes. Keep IDs stable. Maintain the symbol and test list in `scripts/work_memory_docs.py` and the scenarios in `docs/Workstrand-Review.html`.
2. Run `python -m scripts.work_memory_docs --write`, read the diff, then run `python -m scripts.work_memory_docs`. The JSON block is generated. Packaging checks that each mapped function and test still exists and that the HTML matches the sources.
3. Open the HTML offline and run the tests for the affected requirements. A changed review version invalidates previous approvals in the local review. The check can catch a missing reference, but only behavioral tests and review can establish that the implementation still fits the requirement.

## Build and test

After editing React components, run `npm ci`, `npm run check` and `npm run build`. Plain JavaScript changes only need the packaging step below to regenerate the workspace.

```sh
python -m scripts.package_app
python -m scripts.release_check dist/Workstrand.zip
python -m tests.test_service dist/Workstrand.zip
python -m tests.test_desk
python -m tests.test_upgrade
node tests/test_graph.js
node tests/test_intelligence.js
```

In an isolated environment with `requirements-plus.txt` installed, set `TEST_PLUS=1` before running `python -m tests.test_upgrade` to exercise ASGI, document import, backup and the two-turn framework integration against a temporary loopback stub. No actual model is needed.

Keep zh and en experiences aligned. Use paper backgrounds, strong greens for selection, amber review labels and violet AI attribution. Always pair color with text. Preserve reduced motion, keyboard operation, both themes and narrow screens. Links to evidence must show original wording and revision. Shared functions live in src/bridge.js. src/ui.tsx owns the new views.

Avoid bundling real notes, runtime config, caches, credentials, virtual environments and binary dependencies in source releases. Submit only work you are authorized to license. By submitting a new original contribution you agree to license it under [MITNC-1.0](../LICENSE). Earlier Apache-2.0 material keeps its terms. Check third-party terms and preserve notices. Use synthetic fixtures only.

Run the full matrix in .github/workflows/test.yml when changing the storage or capture flows. Use a separate checkout for public releases. Never publish development history or runtime directories.

## Ontology extensions and languages

Start with the [V16 SDK example](versions/V16.md#work-ontology-api-and-sdk). Copy examples/quality.json for local experimentation. To propose a shared vocabulary, include a namespace, relationship direction, cardinality, effective dates, synthetic positive and negative examples and the expected source links. Include a conflict or cycle test where relevant. Run `python -m tests.test_ontology`. With the optional MCP package, run `python -m tests.test_mcp_ontology`.

The existing Chinese and English UI supplies the defaults. Preview locale dictionaries under locales/ translate core English keys at build time. Edit only product labels, never project names or original records. Keep dictionary keys aligned across preview locales. For a new locale register the tag in src/language.js, scripts/build.py, backend/intelligence.py and scripts/package_app.py. Provide an example decision and a dated task. Run `node tests/test_locale.js` and exercise the language dialog, draft, save, follow-up and return flow on a narrow screen. Include a screenshot with fictional data only. Use the example issue template to report missing strings.

Maintainers publish a release by reviewing VERSION and docs/RELEASE.md together. Only a version change on main after all matrix checks can publish the two tested Windows-runner ZIPs and SHA256SUMS. An existing release is never overwritten.
