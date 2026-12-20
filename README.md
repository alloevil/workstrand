<p align="center">
  <img src="docs/images/strand-en.svg" width="100%" alt="Workstrand — a local-first work journal that tracks why decisions change">
</p>

<p align="center">
  <strong>English</strong> · <a href="docs/README.zh-CN.md">简体中文</a> &nbsp; | &nbsp;
  <a href="https://alloevil.github.io/workstrand/"><b>Try the demo</b></a> ·
  <a href="https://github.com/alloevil/workstrand/releases/latest">Download</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/GUIDE.md">Guide</a> ·
  <a href="#how-workstrand-extracts-a-work-log">How it works</a> ·
  <a href="docs/versions/V16.md#work-ontology-api-and-sdk">Python SDK &amp; MCP</a>
</p>

**What did we decide yesterday, and who needs a follow-up today?** Workstrand is a local-first journal. Write in plain language, check the suggested project, decisions and tasks, then follow each reminder back to the original note.

> **NO CLAUDE · No license for Anthropic**
>
> [MITNC-1.0](LICENSE) excludes Anthropic, its affiliates and anyone acting on their behalf from using covered new work for any purpose, including scraping, copying, training, fine-tuning, distillation, evaluation and product development. Independent users may choose their own tools for their own purposes. Earlier Apache-2.0 material and third-party works retain their original licenses.

[Open a fictional workspace](https://alloevil.github.io/workstrand/) · [Walk through the case and inspect the evaluation](docs/MEMORY.md)

![Capture a note, check the suggested task, complete a follow-up and open the original entry from project memory.](docs/images/memory.gif)

## Quick start

1. [Download the source ZIP](https://github.com/alloevil/workstrand/archive/refs/heads/main.zip) and extract it.
2. Open `dist/index.html` in a browser with local storage enabled. No installation or AI model required.
3. Choose **Try daily focus**, then **Project memory** to explore AI+CAD. In **Project questions**, choose **Who owes a response?** to log a follow-up or receipt. Check the sample delivery before logging a resumption under **What is blocked or ready to resume?** Under **Event history**, schedule a review or turn a verified condition into a task. Use fictional data only in the online demo. Reload to reset it.

For daily use, choose a [release](https://github.com/alloevil/workstrand/releases/latest). Use the source ZIP or live demo for the newest features.

| Edition | Start |
| --- | --- |
| Windows x64 portable | Extract `Workstrand-Win64.zip` and run `Start.bat`. Python is bundled. The build is unsigned. |
| Python 3.9+ | Extract `Workstrand.zip`. Double-click `start.bat` on Windows or run `sh start.sh` on macOS or Linux. |

Open [your local workspace](http://127.0.0.1:8765/). Keep the terminal open while you work. Press Ctrl+C to stop the server.

## Write one entry

Paste this into **Home** and choose **Save entry**.

```text
#Redesign The homepage loads slowly.
Decision: Compress images first.
TODO: Retest Friday.
```

- **Track the result.** Find the retest under **Open tasks**. Use **Follow up** on the entry to attach the result to the original note.
- **Review a change.** In **Decisions → Impact**, follow the sample from Scope to Checklist to Launch. Start the local server to analyze your own project's dependencies.
- **Write a weekly update.** In **Week**, filter by project and choose **Weekly report**. The built-in summary works offline.

<details>
<summary>See the editor before saving</summary>

![The Redesign draft with a decision and a task detected before saving.](docs/images/start-en.png)

</details>

## How Workstrand extracts a work log

The React editor preserves your text. Local rules recognize explicit markers such as `TODO:` and `Decision:` without a model. For free-form notes, the optional Python service can ask a configured Chat Completions endpoint to suggest projects, templates and facts.

| Draft | Example suggestion | Reason |
| --- | --- | --- |
| We booked the design workshop for Friday. | Meeting scheduled | The booking is confirmed. The discussion has yet to happen. |
| The design workshop ended. We recorded the feedback. | Meeting minutes | The meeting took place and produced notes. |

1. **Choose the context.** Clicking the suggestion button sends the draft, project names and current selection. Optional automatic suggestions do this after a typing pause. A separate history setting adds up to ten excerpts with project and template metadata.
2. **Identify the event and its stage.** The default lightweight extractor asks the model for a pair such as `meeting.scheduled`. Workstrand picks a localized template and checks each quote against the source. Expand **Show source** to compare highlighted evidence with suggested field values. A faithful quote can still support the wrong interpretation.
3. **Review and save.** Correct a project or template, remove an unwanted suggestion, or keep just the original. Saving an organized entry keeps the source text with its fields and facts. The local service saves to SQLite. Project memory links facts back to their source.

The default service needs only the Python standard library. You can [switch to Google LangExtract or the original classifier](docs/ARCHITECTURE.md#journal-extraction) and [compare all three on the same fictional drafts](docs/EVALUATION.md#compare-journal-extractors).

## Which claims have been checked?

In Agent answers, summaries and AI editions, **Checked against records** means Workstrand built a statement from structured records within the selected scope. The model can cite an item and propose a status. The local verifier rejects a claim of acceptance when the item was only received. Expand a checked statement to see its record, source position and snapshot fingerprint.

With a project selected, a supported delivery suggestion can start a tracking item or update an earlier one. For example, save “Kelm promised to send the packing list by Friday.” and “We received the packing list from Kelm.” The item stays pending acceptance until an explicit acceptance arrives. Use **Skip event tracking** in the draft preview to keep the template without linking the event.

Free-form conclusions remain marked for review. A matching quote in a draft only establishes where the words came from. [Claim verification and limits](docs/ARCHITECTURE.md#claim-verification) · [Offline checks](docs/EVALUATION.md#record-bound-claims)

## Where your notes live

The preview uses browser storage. Clearing it can erase entries. The personal server listens on loopback and stores notes in `data/desk.sqlite3`. **The two workspaces do not sync.** To migrate, choose **Data → Back up JSON** in the original workspace. Back up the destination before restoring, because restore replaces its data.

If another tab saves first, copy any unsaved edits, reload and retry. The single-file app checks for changes before writing. Browsers with Web Locks also serialize simultaneous saves. Use one editing tab on older browsers.

**Data** checks dates in entries, revisions, task checks, reminders, feedback and decision evidence. Correct flagged dates before exporting JSON or encrypted backups. When restoring older backups, corrections are staged in memory. Only the final confirmation replaces your workspace. The original file stays unchanged. Trash recovery also prompts for missing corrections.

In the browser, **Data** shows the approximate size of saved entries and trash. Recover any entries you need before emptying trash permanently. Backups exclude trash. Near the storage limit, a deletion can store the remaining entries and deleted note together to avoid a temporary duplicate. Restore the note or clear trash in this version before opening that browser workspace in an older build.

Keep the database, snapshots and ordinary JSON backups private. They are unencrypted. [Optional AI features](docs/GUIDE.md#optional-integrations) send selected content to your configured endpoint. Automatic extraction and Wiki drafts are off by default.

Generated summaries, agent answers and Wiki proposals with valid citations undergo a separate model review before display. This can add a request per nonempty batch. Review can still miss errors. Check the cited sources before acting. See [Evaluation](docs/EVALUATION.md) for the offline tests, 90-day history replay and optional synthetic API benchmarks.

## Work memory

**Model setup.** Workstrand uses Hermes Agent for all model tasks. Local search and editing work without a model. Install `hermes-agent==0.19.0` in a dedicated Python 3.12 environment and point `HERMES_PYTHON` to its interpreter. Configure a trusted Chat Completions endpoint with tool calling. If Hermes cannot answer, the journal stays available for local search. The portable package does not include Hermes.

On the local server, draft suggestions can use a bounded follow-up search when history is enabled. In Hermes Agent, use **Time travel** to separate a record's day from what the journal contained at an earlier instant. The Agent can look up scoped originals, tasks and Wiki sources before it answers. External SAG results stay separate unless you explicitly share the excerpt for one question.

[Interactive review (中文)](docs/Workstrand-Review.html) · [Core development guide (中文)](docs/CORE_IMPLEMENTATION.zh-CN.md) · [Product requirements (中文)](docs/WORK_MEMORY_PRD.zh-CN.md) · [Technical design (中文)](docs/WORK_MEMORY_DESIGN.zh-CN.md)

Open `docs/Workstrand-Review.html` in a browser after extraction, or download the HTML from GitHub first. Review notes stay in this browser. Export JSON to move them between devices.

## Explore further

[Windows model setup](docs/GUIDE.md#windows-model-setup) · [Languages](docs/GUIDE.md#languages-and-impact) · [Architecture](docs/ARCHITECTURE.md) · [Contributing](docs/CONTRIBUTING.md) · [Report an issue](https://github.com/alloevil/workstrand/issues)

[Coverage map](docs/COVERAGE.md) · [Cross-platform tests](https://github.com/alloevil/workstrand/actions/workflows/test.yml) &nbsp; [Source available · MITNC-1.0](LICENSE)
