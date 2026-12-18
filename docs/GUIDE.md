# Workstrand user guide

[Quick start](../README.md) · [中文指南](GUIDE.zh-CN.md) · [Data model](ARCHITECTURE.md)

## AI & Agent settings

Start the local service. Open **AI & Agent settings** in the sidebar or Agent view. Enter the approved Chat Completions URL, model ID and optional key. Choose a default role and whether to use the model by default for questions. Changes apply immediately. Preferences persist in config.json. Keys entered here last only until the server stops. Environment overrides take priority. For endpoints locked by startup credentials or background processing, change the startup configuration and restart.

Click **AI suggestions** or enable suggestions after typing pauses. The local server sends the draft (up to 14,000 characters), the project list (up to 300 names) and the current selection. Browser-only and public demos stay offline.

**Use history and my corrections** is off by default. Enabling it sends up to ten 240-character excerpts with dates, project names, template labels and correction flags on manual and automatic requests. At most three examples come from each project. Selecting a project restricts history to it. Corrections influence retrieval without retraining the model. Wiki and demo rows are excluded.

Review up to 12 suggested segments. Existing projects can be preselected. Confirm new names, edit the template name, reclassify facts or remove fields before saving the entire batch. Each entry stores the source separately from the template. Dismiss suggestions to save the original. A failed or incomplete response leaves the draft intact. Explicit project selections, linked Wiki pages, #tags and marked fields such as TODO: remain available offline. Historical notes keep their original interpretation. Background extraction has separate settings.

## Languages and impact

Use the language button to select interface, AI answers and manual AI report languages. Save edits before switching. Open Decisions → Impact for the [project analysis example](versions/V16.md#work-ontology-api-and-sdk). The single-file preview shows sample data for this view. Start the local service to use your own projects.

## Three-minute tour

1. Open `dist/index.html` and choose Progress → Explore demo. Follow the sample dependency from Scope through Checklist to Launch.
2. In Decisions, follow the revised FAQ test plan back to its original scope, withdrawal reason and source.
3. Switch between weeks, months and custom ranges in History. Exit the demo to return to your own journal.

The demo needs no model. Keep your settings, notes, history and exported files on your device.

## Run

| Platform | Start | Optional configuration |
| --- | --- | --- |
| Windows | Double-click start.bat | settings.bat --en |
| macOS | sh start.sh or Start.command | sh settings.sh --en |
| Linux | sh start.sh | sh settings.sh --en |
| Phone or tablet | Open the private web version | Web features only |

Extract the archive to a writable folder. Use Python 3.9 or newer. The server uses only Python standard library modules. Visit http://127.0.0.1:8765/ on the same computer. Keep the terminal open. Stop it with Ctrl+C. The settings window needs Tk. Without Tk, copy config.example.json to config.json and run python3 server.py. Use --zh for the Chinese setup window.

For a quick preview open dist/index.html directly in a modern browser that allows local storage. The hosted and standalone pages use browser storage. They do not connect to your desktop. Use Data → Back up JSON to transfer records. Restore replaces the destination. Back up first. Files and exports are unencrypted. Do not upload private workplace data to public repositories.

## First minute

1. Choose Try demo to explore temporary samples, then return to My workspace.
2. Type “#Release We decided to start small. TODO: Ask @EditorA for feedback.” Press Ctrl+Enter or Command+Enter.
3. Open the project. Choose Follow up to link the next result, or Source to review labels and previous versions. Check off a task from Home. Undo is available briefly.
4. Open History, select a date range, and filter by project or type. Ctrl+K or Command+K opens quick search.

Drafts are isolated by day and browser tab. Save important work before closing the tab. The project graph export contains the current event text, derived facts and source offsets. It is not a restorable backup.

## Windows model setup

For the Python edition, use the steps below. For the portable build, use [Model.bat](PORTABLE.md#english).

Use an approved OpenAI Chat Completions compatible service.

1. Stop any running instance. Run `settings.bat --en` from the extracted folder. The graphical launcher requires Tk.
2. Enter the full endpoint (usually ending in `/v1/chat/completions`), model ID and optional key. Select `sqlite` search and set HERMES_PYTHON to the interpreter of a separate Python 3.12 environment with hermes-agent==0.19.0. Leave automatic extraction and automatic Wiki drafts off for the first test.
3. Select **Test model**, then **Save and start**. Try **Week → AI report** with fictional entries and verify the quotes against their sources.

The launcher passes the key to the current process only. If required, enter it again at the next launch. [Configuration without Tk](#run)

## Optional integrations

Set MODEL_URL to the complete approved Chat Completions endpoint, MODEL_NAME to its model ID, and provide MODEL_KEY only when required. Test with a synthetic message first. The settings window passes the key to the launched service for that session only. Model extraction defaults to off. AUTO_EXTRACT sends new or changed work notes, including applicable restored notes, to the configured model. It sends at most 14,000 characters from the new note. It also sends earlier eligible task quotes from that project, their dates, IDs, versions and completion status. A parent link limits the scope to that note. Demo, wiki, manually checked or reopened tasks and explicit delivery workflows are excluded. Over 80 eligible tasks, over 12,000 characters of task quotes or a truncated note disables automatic status changes for that entry.

For new or edited notes, only a model response citing the source and an eligible task can automatically complete, cancel, reopen or reschedule a task. Duplicate task quotes require an explicit parent link or manual action. The model checks closed tasks separately for reopening and open tasks for completion, cancellation or rescheduling. Each populated group gets a fresh review even when extraction proposes no changes. Reviews see the original input without earlier answers. An additional proposal needs a separate confirmation of the whole group. If a reopening proposal has valid evidence but its review is not parseable JSON, a single blind replacement must confirm the exact proposal. Disagreement on any proposed target, action or deadline blocks the batch. With eligible tasks this makes two to five calls to the same model per note, with corresponding time and cost. Text matching still suggests tasks and dates. With extraction off, offline, on timeout or without valid evidence, use the checkbox in Project knowledge. Manual changes take priority. Check cited conclusions. Developers can run `python -m tests.task_eval` for the offline contract or explicitly add `--live` to evaluate 24 synthetic cases against the configured model. Only the live run measures model decisions. Pre-upgrade notes retain historical playback until edited, and the sample workspace still reproduces its original scenarios. Review task states after importing a legacy JSON backup without historical metadata. Manual model queries can also send search results and file paths. Verify all model output.

SEARCH_MODE defaults to sqlite. The app filters notes in memory. For external documents, prepare the separate SAG CLI and indexed folder, set SAG_ROOT and select sag-text or sag-fast for literal matching. Windows npm wrappers require SAG_JS to point at the underlying JS entry. Use sag-deep only after validating the decision endpoint. Local jevos is optional and not bundled. See [local setup](GUIDE.zh-CN.md#选配本地-jevos-v5) for the full setup and check_jev.py for a synthetic Chinese smoke test.

## Development

Run python3 -m scripts.build to regenerate dist/index.html. Run python3 -m tests.test_desk and node tests/test_graph.js for offline tests. Node is not needed for daily use. See ARCHITECTURE.md for the data contract. The current service is intended for single-user use. It stores ten previous snapshots and submits the entire workspace per save, limited to less than 32 MiB. There is no automatic multi-device sync.

## Edit a saved entry

Choose **Edit entry** on the daily feed, a week, a month, a date range or a History result. Under **Assigned project**, choose an existing project, **Unassigned**, or **＋ New project** and type its name. You can also edit the title, body, date and linked Wiki. Save to revise that entry, or close to discard the changes.

Reassigning a project preserves the source and template and marks the assignment as corrected. Other entries from the same draft stay in their original projects.

Open **Edit entry** and expand **Template and fields** to add, rename or clear a template. You can add, rename or remove up to eight fields. Use unique names and copy values directly from the current entry. A template-only change also saves a revision.

Append notes on a new line to preserve existing quotes. Unchanged sentences retain their labels and fields. When an edit changes the supporting sentence, the editor lists what will move to the previous version. Changing “Check the valve tomorrow” to “Cancel the check tomorrow” retires the old task. If you leave the original sentence intact and append a cancellation separately, correct the label too.

If the model labels past work as a task, open **Evidence** and expand **Adjust labels**. Find the quoted text, choose **No category**, then select **Save labels**. You can also change the label to Risk, Decision or Lesson. The original text and other tasks in the same sentence stay intact.

## Period reviews

Use Day, Week or Month in Work log. Arrows move one period. Click the date to choose a day, a full month or an inclusive date range. Weeks start on Monday. Reports follow the selected dates and project. Open tasks come from notes in that period. Select a date to return to all entries on that day. Colored dots represent up to three projects per day.

## Living Wiki and briefing

Try the demo or log “Vendor: Acme; Meeting with @EditorA tomorrow. Accuracy: 75%. TODO: Prepare report today.” Add “Accuracy: 90%.” in the same project and compare the two sources in Briefing. Undo a review on the project topic. The wiki groups current notes by project, person and organization. Resolve identities per source. Browser as-of filters current text by event date. Local service replays saved sources since migration. Manual documents stay separate.

The in-app briefing uses note dates and text, without calendar sync or background notifications. It flags projects with open tasks and no updates for at least seven days. Metric comparisons require matching names and units within a project. Verify context before drawing conclusions. No model is required.

Run `python -m scripts.package_app`, `python -m tests.test_desk`, `node tests/test_graph.js` and `node tests/test_intelligence.js` in order. Node is only needed for UI development and tests.

## Model drafts

Configure the full chat completions URL and model name in local settings. Automatic extraction is optional. Use AI synthesis on a topic or AI report on a week, month or date range. Verify the selection before generating. Large inputs are split into batches of up to 40 notes. The server checks exact quotes against selected sources. Review interpretations before exporting Markdown. Drafts never overwrite notes.

## Decision reviews

Open a source or a decision badge in Living Wiki. Append a reason and status for a specific sentence and revision. Use Follow up to link a later decision and explicitly withdraw the old one when appropriate. Reviews use device time and self-reported names. Deleting a note moves it to the trash. Export JSON backups. This is a personal review trail without tamper protection or formal approval. AI synthesis receives decision statuses and excludes reviewer notes. Verify generated conclusions against sources.


## Editing, Plus and offline setup

Use Decisions for review, replacement, evidence snapshots, replay and trash. Browser history is approximate. The local service journals source changes starting at migration. Dashboard activity counts entries, not hours. Project links indicate mentions. Type / in an empty composer for templates. The editor offers basic Markdown preview, [[title]] links and up to three images of 512 KiB each.

For Windows x64 install CPython 3.12 with Tk. Place the separate offline wheels directory beside start-plus.bat. Run start-plus.bat to install with the included hash lock. Fresh macOS or Linux setups can create .venv-plus with Python 3.12, install requirements-plus.txt and use sh start-plus.sh with a local config.json. Back up the entire data folder with the old service stopped before migration.

Plus uses FastAPI, Hermes Agent (optional external Python) and a read-only tool set. The Agent tab provides seven modes. When model use is enabled, your question, up to four previous questions in scope and retrieved excerpts go to your configured service. Only use approved internal endpoints. Optional semantic search uses EMBED_URL and EMBED_NAME, with EMBED_KEY from the environment. It sends uncached text excerpts and the query. SAG searches a separate indexed directory only when explicitly selected. Project, date, history or note filters disable SAG. An additional one-question opt-in shares the first 1,500 characters of the SAG result with the configured model, including any file names. Without it, results are displayed separately. Open **Time travel** to combine the record cutoff day with the local time at which information had to be known. Historical questions omit prior turns, current AI editions and embeddings. Hermes can request up to two reads of scoped records, tasks or Wiki sources before answering. The optional mcp_server.py provides scoped stdio tools to a trusted host.

AUTO_WIKI processes existing project logs as well as future updates and caches matching batches. AUTO_DIGEST in Plus processes the last seven days of logs across projects at startup and 09:00 local time. Both default off. Automatic drafts never overwrite user documents. Check every interpretation. Plus keeps 14 daily database backups. Live data, history, indexes and automatic backups remain unencrypted, including retained deleted content. Password-protected exports include live records only. The full workspace must fit the 32 MiB request limit. See CONTRIBUTING.md for test and build commands.

## Previous versions

[V14 local checks, Wiki revisions and recursive rules](versions/V14.md) · [V13 Wiki maintenance and temporal inference](versions/V13.md) · [V12 related issues and partitions](versions/V12.md) · [V11 progress and examples](versions/V11.md) · [V10 guide](versions/V10.md) · [V9 evaluation](versions/V9.md) · [Portable Windows x64](PORTABLE.md)
