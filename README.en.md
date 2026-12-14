# Workstrand · Local-first work journal and decision log

**Why did we change the plan last week? What still needs doing?** Workstrand groups decisions, tasks and follow-ups by project. Open a decision to read the original note, the reason it was withdrawn and the proposal that replaced it.

[**Download ZIP**](https://github.com/alloevil/workstrand/archive/refs/heads/main.zip) · [Windows setup](#connect-an-internal-model-on-windows) · [User guide](GUIDE.en.md) · [中文](README.md)

[![Cross-platform tests](https://github.com/alloevil/workstrand/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/alloevil/workstrand/actions/workflows/test.yml) · [Apache-2.0](LICENSE) · Python 3.9+ · English / 中文

**V16** · [Releases and portable Windows build](https://github.com/alloevil/workstrand/releases) · [Work ontology, Python SDK and MCP](V16.md#work-ontology-api-and-sdk)

What needs review when a specification changes? Open **Decisions → Impact** to follow project dependencies back to the original notes. Explore the fictional sample offline or start the local server for your projects. English and Simplified Chinese are the primary languages, with six additional preview locales for core actions.

## Try your first entry

1. **Extract the ZIP** and open the folder containing `start.bat`. For a preview, open `dist/index.html` in your browser. For daily use, start the local server as shown below.
2. **Select Insert example** and edit the draft. Check the project and labels under the editor.
3. **Select Save entry**, then **View decisions** or **View tasks**. Press Ctrl / ⌘ + Enter to save future notes.

![Workstrand showing a Redesign draft with a decision and a task before saving](docs/images/start-en.png)

Just looking? Choose **View demo** to explore a decision in a temporary workspace. Return to find your draft intact. **Insert example** fills your own editor and becomes a personal note when saved.

## Choose where to keep your journal

| Mode | Start in the extracted folder | Storage |
| --- | --- | --- |
| Offline preview | Open `dist/index.html` with local storage enabled | Current browser. Clearing site data can erase notes. |
| Windows | Double-click `start.bat` | Local `data/desk.sqlite3` |
| macOS / Linux | Run `sh start.sh` | Local `data/desk.sqlite3` |

The basic server uses Python 3.9+ and its standard library. The UI is prebuilt. No Node.js, separate database service or model is required. Visit [your local workspace](http://127.0.0.1:8765/), keep the terminal open and press Ctrl + C to stop.

## How does a note become a weekly review?

Type these three lines in Home. Project and category labels are optional.

```text
#Redesign The homepage loads slowly.
Decision: Compress images first.
TODO: Retest Friday.
```

| Question | Where to look |
| --- | --- |
| What is due Friday? | Check off the retest under Open tasks on Home. |
| Where do I put the result? | Select Follow up on the entry. Open the project to read both notes in order. |
| Which decisions changed? | Choose Decisions → Timeline. Review the withdrawal reason, replacement and original wording. Linking a follow-up leaves the previous decision in place. |
| What did I do this week? | Select Week, filter by project and choose Weekly report. The rule-based summary runs offline. AI report is optional. |

### Why did the team test only the FAQ?

In the fictional demo, the team planned to test every page. Article categories varied, so the team withdrew that plan and chose to collect feedback on the FAQ first. The timeline preserves both decisions and the reason for the change. [Inspect the demo records](src/intelligence.js)

![Decision timeline linking the original plan to the reason for narrowing the test to the FAQ](docs/images/decision-en.png)

## Connect an internal model on Windows

Use an approved OpenAI Chat Completions compatible service.

1. Stop any running instance. Run `settings.bat --en` from the extracted folder. The graphical launcher requires Tk.
2. Enter the full endpoint (usually ending in `/v1/chat/completions`), model ID and optional key. Select `sqlite` search and the `basic` runtime. Leave automatic extraction and automatic Wiki drafts off for the first test.
3. Select **Test model**, then **Save and start**. Try **Week → AI report** with fictional entries and verify the quotes against their sources.

The launcher passes the key to the current process only. If required, enter it again at the next launch. [Configuration without Tk](GUIDE.en.md#run)

## Frequently asked questions

**Does Workstrand work without AI?** Yes. Capture notes, track tasks, review decisions, browse the project Wiki and generate rule-based weekly summaries offline. AI summaries, answers and report drafts are optional. Check interpretations against the source text.

**What goes to the model?** Automatic extraction and automatic Wiki drafts default to off. Manual AI reports send selected content. Extraction can send new, edited or restored entries. Automatic Wiki drafts can also use existing project logs. [Integration and data boundaries](GUIDE.en.md#optional-integrations)

**Where did my notes go after switching to the local server?** Browser storage and SQLite are separate. Choose Data → Back up JSON in the original workspace, then restore in the destination. Back up the destination first because restore replaces its data. Graph exports are for analysis only.

**Can my team share one server?** Workstrand is a personal journal. The basic server listens on loopback and has no multi-user permissions or automatic cross-device sync. Protect the local database, snapshots and ordinary JSON backups. They are unencrypted.

## Resources

[User guide](GUIDE.en.md) · [Architecture and data model](ARCHITECTURE.md) · [V15 review and temporal queries](V15.md) · [Contributing](CONTRIBUTING.md) · [Report an issue](https://github.com/alloevil/workstrand/issues)

Use fictional records for bug reports. Remove credentials, internal URLs and personal notes before sharing.
