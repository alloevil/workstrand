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

Run `python -m tests.journal_eval --live` from a checkout with the same HTTPS evaluation variables as above. This makes at most 24 requests across 12 cases including one allowed syntax retry per case, all with fictional records. The runner measures exact ordered project assignment, segment count, template labels on annotated cases, lossless reconstruction and abstention on ambiguous, negative and instruction-like inputs. The output shows pass counts and denominators. Errors count as failures. A nonzero exit signals a mismatch. Template scoring accepts the listed synonyms only. This small suite does not measure accuracy on personal records.

The offline tests in `tests.test_desk.DraftAssistance` use fixed model responses to verify history isolation, manual overrides and rejection of unsupported output.
