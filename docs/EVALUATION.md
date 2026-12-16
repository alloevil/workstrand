# Workstrand evaluation

Run these commands in the repository root with Python 3.12 and Node 22. The offline commands require no credentials or model downloads.

```sh
python -m tests.evaluate
python -m tests.longitudinal
python -m tests.unit_gate tests.test_desk tests.test_upgrade
```

The three-platform CI step `python -m tests.model_grounding` runs both offline suites. Do not interpret scripted scores as model accuracy. CI supplies predefined outputs to the same extraction, review and replay code paths used in the app. It also checks that intentionally bad predictions lower the scores.

## Optional API evaluation

Use only a provider and model approved for synthetic evaluation. Confirm the current free allowance, model ID, terms and rate limit in the provider console. The runner caps requests and does not control provider billing. It never selects a model automatically.

For [NVIDIA NIM](https://build.nvidia.com/explore/discover), set `NVIDIA_API_KEY` in your private shell environment and `WS_EVAL_MODEL` to the exact hosted model ID. The default URL is `https://integrate.api.nvidia.com/v1/chat/completions`. For a different compatible service, set `WS_EVAL_URL` to its full HTTPS chat completions URL, `WS_EVAL_KEY` to that service's key and `WS_EVAL_MODEL` to an eligible model. The NVIDIA key fallback applies only to the exact default URL. Keep keys out of files, commands, pull requests and CI.

```sh
python -m tests.evaluate --live --suite tasks --split dev --start 0 --limit 5 --rpm 6
python -m tests.evaluate --live --suite reopen --start 0 --limit 6 --rpm 6
python -m tests.evaluate --live --suite claims --limit 6 --rpm 6
```

Only `--live` in this runner sends requests. It uses the checked-in synthetic data and production prompts. It does not open the notes database or send app settings, personal notes or expected labels. No redirects or transport retries. If an otherwise valid reopening proposal gets a syntactically unreadable review, a single blind replacement must agree exactly. It uses the confirmation slot and cannot add changes. Unresolved invalid output counts as failure. Transport failures including HTTP 429 stop the batch without a score. A failing scored batch exits with status 1. Keep the JSON report with the commit, model ID and run date. Use the same suite, split and reported `next_offset` as the next `--start` until it reaches `total`.

Task cases use one extraction request and a blind review for each populated task state (open or closed), even on an empty extraction. Each review that finds additional changes needs one more blind confirmation. The same model receives the original input each time. Requests may share errors. A one-state case uses at most three requests, a mixed case at most five. For the current fixtures this bounds the 525-case suite at 1,785 requests and the paired reopening suite at 250. The six-case reopening command above permits up to 30 requests. Claim review uses one request per batch of 12 claims, six requests total. The default selection for live tasks is five development cases, paced at six requests per minute. The rate setting is a client pacing limit.

## What is measured

* **Status changes.** Each row in [work.tsv](../tests/benchmark/work.tsv) contains the domain, task, five distinct messages in order (complete, no change, cancel, reopen, reschedule), and the new ISO due date. Each message starts from a fresh scenario on 2026-12-14. Reopening starts from a completed task. A same-domain distractor and an identical task in another project must remain unchanged. Python and JavaScript replay independently. With no inference all original states must persist.
* **Splits.** There are 105 task families across 21 domains, giving 525 scenarios. The 400 development cases and 125 held-out cases share no domains or tasks. Use `--split holdout` only after freezing prompts. The public holdout is a regression set and can be contaminated. The five messages per family are correlated. These synthetic cases do not estimate real-world prevalence.
* **Reopening.** The fixed `--suite reopen` pairs 25 existing reopening scenarios with 25 new controls in [reopen.tsv](../tests/benchmark/reopen.tsv). Each pair starts with the same completed target and same distractors. The first three pairs cover returned invoices, withdrawn merchandise and damaged master copies. Each TSV row contains the original case ID and a message that should leave the target closed. Keep offsets and limits even to compare whole pairs. These examples overlap the holdout and are regression checks. Do not add the 50 results to the 525 as independent examples.
* **Reopening scores.** `reopen_recall` counts required reopenings that actually happened. `false_reopen_rate` counts reopened targets among completed controls that should stay closed. Closed controls are excluded from false closure and completion metrics. Check exact matches, wrong-task counts and errors alongside these ratios. A malformed response leaves state unchanged but still fails the case.
* **Metrics.** Exact accuracy requires the right action, date, target and unaffected controls. Completion recall uses all expected completions. Precision includes mistaken completions on distractors in its denominator. False closure counts completion or cancellation of a target that must stay open, including rescheduling. A missed reopening is reported as a failed reopening. Wrong-task counts changes to control tasks. Undefined ratios are null. Per-action pairs show correct and total. Failure records identify case keys, never raw replies.
* **Evidence.** First validate literal quotes, then ask the configured model in a separate request whether each claim follows from its own references. Only supported claims survive. Invalid or incomplete verdict sets fail the batch. Existing cached fragments, wiki freshness and digest freshness are tied to the review prompt. A second request adds latency and may share the first model's errors. It checks the supplied evidence window, which can be a preview or a chunk. It cannot establish external truth or recover material missing from that window.
* **Claim benchmark.** 24 bilingual sources yield 24 supported paraphrases, 24 false conclusions with real quotes and 24 conclusions attached to unrelated real sources. Precision, recall, omissions and the two types of mistaken acceptance refer to reviewer performance on supplied claims. For selection and citation by a generator, see the separate eight-source challenge in [ai_eval.py](../tests/ai_eval.py).
* **History.** A disposable SQLite workspace receives daily updates across four projects spanning 90 calendar days and the new year. Independent expectations cover owner handoffs, manual closing and reopening, decision replacements, deleted and restored records, stale writes and database reopening at 30, 60 and 90 days. Historical reads run after all changes. Source history intentionally excludes derived model extractions. This simulation does not replace a longitudinal user pilot.

## Journal capture

Each run uses the 12 fictional Chinese and English drafts in [journal_rubric.py](../tests/journal_rubric.py). No workspace is loaded. The production classifier receives the draft and ranked synthetic history. It never sees the scoring annotations.

```sh
python -m tests.unit_gate tests.test_journal_eval
python -m tests.journal_eval --replay replies.jsonl
python -m tests.journal_eval --live
```

The first two commands run offline. The live command uses the HTTPS settings above, with at most 24 generator calls including one retry per draft. The parser can unwrap a single JSON fence or reorder a transposed closing suffix if every required delimiter is present. It never completes a truncated response. All recovered objects still pass through the same duplicate-key, segment and quotation checks. A zero exit from replay or live mode requires all 12 cases to pass. A partial replay can still diagnose individual cases.

### Reading the report

| Field | Interpretation |
| --- | --- |
| `total`, `attempted`, `valid`, `missing` | Fixed case count, evaluated cases, accepted responses and absent inputs |
| `end_to_end` | Fully correct cases out of all 12. Missing, malformed, unavailable and unresolved cases earn no credit |
| `strict_end_to_end` | Original exact rubric on the same parsed items, before policy allowances and optional review |
| `policy_differences` | Case IDs and dimensions whose final verdict differs from that strict comparison |
| `suggested_todos` | Count of extra, editable task suggestions admitted by the narrowly annotated action cases |
| `recoveries` | Valid results obtained after a format normalization or a second response |
| `metrics` | Pass count and eligible case count for each check. Only valid responses enter these denominators. A zero denominator means no observation |
| `errors` | Timeouts, rate limits, other transport failures, invalid JSON and rejected schema or grounding. Reviewer errors have a separate prefix |
| `semantic_failures`, `needs_review` | Failed checks by case, and otherwise valid cases whose template labels still need adjudication |

Each case must match the ordered projects and segment boundaries, reconstruct the original text verbatim, and supply only the annotated historical sources. Separators may belong to either adjacent segment. Required decisions and open actions must appear with the right type and literal evidence. Unsupported claims fail, including a decision inferred from a project kickoff or a task attached to completed work. A retrospective may include the supported lesson. For the two ambiguous action phrases in `three`, a verbatim optional task can count as an editable suggestion. The strict score still flags it. Negative and instruction-only notes must abstain from project, template, fact and history assignments. The generic filing note may use a neutral descriptive template and a literal description, without inferring a project or task. The negative fixture permits a literal undecided status with an optional topic. A topic without the negation or a decision label still fails.

Every concrete segment needs its own template. Full labels are compared after case, spacing and Unicode normalization. An exact project prefix with a separator is allowed for unpinned templates. Unknown wording remains unresolved. A corrected historical label must match the user's preferred wording. The suite checks literal field grounding through the classifier and does not measure the completeness of arbitrary generated fields.

A replay file is UTF-8 JSON Lines with one unique case key and raw generator reply per line, for example

```json
{"case":"ambiguity","reply":{"items":[{}]}}
```

A string reply preserves malformed JSON for diagnosis. The optional draft must exactly match the fixture. Keep evaluation files local. Summaries exclude response bodies, history and credentials.

The live CLI creates a separate, Git-ignored file under `dist/journal-evaluations/`. Use `--no-trace` to disable it or `--trace PATH` to choose a new file for a live run or replay. Existing files are never overwritten. The synthetic runner flushes one line per case, including the draft, all returned attempts, final reply, parsed templates, fields, facts and pre-review verdicts. Transport failures without a reply remain missing during replay. An independent review changes only the final summary. The production journal does not log model replies.

```sh
python -m tests.journal_eval --live --trace dist/journal-evaluations/run-01.jsonl
python -m tests.journal_eval --replay dist/journal-evaluations/run-01.jsonl
```

Earlier captures can also be replayed directly. Each line is a two-string JSON array containing the case ID or the complete original draft, followed by the raw model reply. Both keys resolve to the same case. Unknown drafts, duplicate cases and malformed pairs are rejected. Replay each batch separately so a partial retest cannot borrow answers from another model or prompt.

### Optional independent template review

Generate a human labeling sheet and set only each `accept` field to a boolean. Keep the eight bilingual controls separate from the twelve benchmark drafts.

```sh
python -m tests.journal_eval --calibration-sheet > labels.json
python -m tests.journal_eval --live --judge labels.json
```

Use a UTF-8 file. Configure `WS_JUDGE_URL`, `WS_JUDGE_MODEL` and `WS_JUDGE_KEY` explicitly. Choose a different model from the generator. One request compares the reviewer with all eight human labels, withheld from the reviewer. All eight must agree before scoring. One additional batch may resolve unfamiliar template wording on otherwise correct examples. It receives only synthetic segments, intents, labels and identifiers. Missing, duplicated or non-boolean verdicts invalidate the entire batch. The reviewer cannot waive missing templates, wrong assignments, unsupported claims or broken source links.

The offline controls include 22 expected successes and 29 deliberately flawed outputs, including five splits with the right count but wrong boundaries. They test the evaluator. Report a live model's accuracy separately, with the model version, sample count and unresolved cases. A pass on this small fixture set cannot establish accuracy on personal records.
