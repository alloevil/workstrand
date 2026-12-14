# From a work note to a follow-up

[Try the English demo](https://alloevil.github.io/workstrand/) · [中文](#中文)

Open **Project memory** on the demo home page. The fictional AI+CAD team originally prioritized automatic dimensioning. It later moved drawing review ahead of dimensioning. The current sample has missing tolerances.

1. Return to **Home**. Under **Today’s focus**, compare the two priority quotes. Select either date to inspect the entry and its version. Use **Review** to record your judgment. Only a human can confirm or withdraw a decision.
2. Mark the overdue sample check **Done**. You can undo the action. Try **Tomorrow**, **Dismiss**, then **Set aside → Restore**. Use **Show all** for the rest.
3. Enter “AI+CAD. We decided to check tolerances first. We will send samples tomorrow.” Check the draft labels and save. Open **Project memory** on this entry. The new decision awaits review. The task is due tomorrow. Select a date and expand **Adjust labels** to correct a classification.
4. Reload the public demo to discard edits. It uses an in-memory sample and blocks outgoing connections. The hosting provider still receives the page request. Use the local app for real notes.

The app matches an explicit project, a unique known name or a compound name like AI+CAD. Check ambiguous matches manually. A bare “next week” opens a follow-up window on Monday without asserting an exact deadline. Recent risks cover seven days. An undated task triggers a reminder after seven days without an update. Owner overlap uses explicit Owner lines with optional start and exclusive end dates. Priority comparisons flag wording changes for review. Synonyms can create false alarms.

## Decide what to do first

Expand the review report under **Today’s focus**. Two postponements affect technical review and pilot scheduling. Open **Project questions → What needs attention and why?** in AI+CAD and search for “Pilot scheduling” to see the original dependency lines and date changes.

The first four cards reserve one place each for a task due today, a delivery needing follow-up or acceptance, and a conflicting event when available. Equal scores favor different projects. Timing contributes up to 30 points, downstream impact 25, an external commitment 15, a blocker or schedule warning 15, the current reminder’s rating 10 (5 unrated, 0 unhelpful) and inactivity 5. Snoozes, dismissals and follow-up cooldowns apply first.

- Write `Depends on: Release | Review` to say Release needs Review. Optional dates after the names give an inclusive start and exclusive end. Only explicit links within one project count. Matching uses normalized names and skips ambiguous open tasks. Paths stop at four levels or 32 downstream names. A name alone can show impact, but comparing dates requires two open tasks with deadlines.
- Two applied moves to later dates or an upstream deadline later than a downstream deadline trigger a schedule check. The signal estimates no probability and never changes dates or status.
- One open task represents a project after 14 days with no recorded progress. The clock starts with the oldest open task or the last recorded start, resumption, receipt, acceptance, resolution or completion, whichever is later. Meetings, follow-ups and date changes do not reset it. Work outside the journal can cause false alarms.

## Follow an event across entries

In a local workspace, save these separately in the same project on Monday, Tuesday and Wednesday. Keep the project tag on each entry.

| Day | Entry | Expected change |
| --- | --- | --- |
| Monday | #Pilot We will submit the report tomorrow. Risk: Shortage. | One task due Tuesday and one open risk |
| Tuesday | #Pilot The report was moved to Friday. | Friday replaces Tuesday |
| Wednesday | #Pilot Shortage resolved. The report was submitted. | Both reminders clear. The report was two days early |

Open **Project memory → Event history** to inspect both sources. **Ignore event** and **Restore event** recalculate the result. Cancellation and reopening work the same way. A checked task stays closed until you undo the manual check. A conditional note like “If approved, we will submit the report tomorrow” is held out of reminders. Record a definite commitment once its condition is met.

The offline engine replays the current entries in time order through today when notes or the day change. Edits and deletions change the replay. This is a projection over the remaining notes, with no independent permanent event log. Unassigned entries cannot close tasks. An explicit follow-up narrows the search to its parent. The engine uses a limited set of English and Chinese forms and compares normalized subjects and actions. Shortened names and multiple candidates require review. **Confirm link** pins a source revision and span. Check the link again after editing the source. Review actions remain local to the workspace.

The Python ontology report includes events, risks, and the effective task status. A cancelled task is closed with state cancelled. For a reschedule, the task's when field holds the revised date. The event's before and when fields show the two dates. Positive daysEarly counts calendar days before the effective deadline. Each event reports its source and match status. Run `node tests/test_events.js` and `python -m tests.test_capture` to check replay and parity. The 900-note scenario tests ten scripted projects over 90 days. It measures state consistency on repeated patterns only.

## What can change a task

A statement such as “Reportedly, the report was submitted” remains unverified. When a task recurs under the same name, a completed instance does not compete with a single open instance. Reopening clears the old due date until the next explicit reschedule. Project, date and note filters apply before replay for Agent and report inputs. The optional SAG directory is not queried under any of these filters.

### Review conflicting updates

The engine checks the full sentence and the entry title for hearsay, speculation, plans, denials and requests to verify. A comma does not make an unsupported lead-in reliable. The event history shows why an update was held. Check the source, then record a direct update if verified. This limited grammar can miss qualifications across separate sentences or notes.

Events with identical day, time and creation timestamp are evaluated together. Conflicting outcomes or different new dates for a possible shared target leave its previous state intact. Ignore the incorrect event to recalculate. Restore it to undo the choice. Two records created at different instants follow their recorded order.

### Local history and field measures

The local server's SQLite journal can reconstruct source versions, including entries later deleted. Run this only on your own database. No historical endpoint is added to the assistant or MCP.

```python
from workstrand import analyze_as_of
report = analyze_as_of("data/desk.sqlite3", "Pilot", "2026-12-10T17:30:00+08:00")
```

The instant selects the saved versions. Its local calendar date limits effective entries. Current rules replay those sources without cached model extractions. Missing coverage, integrity failures, reversed journal times and future cutoffs raise errors. The chain checks internal consistency and cannot authenticate the database against an external record.

```sh
python -m tests.benchmark_events
python -m scripts.pilot --template ../private-pilot.csv 2027-01-31
python -m scripts.pilot --report ../private-pilot.csv 2027-01-31
```

The benchmark checks the same examples in JavaScript and Python. Its fixed inputs cover 48 development cases and 131 bilingual patterns crossed with five histories for 655 test cases. The histories cover a fresh task, a revised deadline, a reply to one of two related tasks, a repeated task and a reopened task. The first test run matched 644/655. It missed ten completions and applied conflicting updates to different occurrences once. After fixes the regression suite matches 655/655, with 435 cases requiring no transition and 220 requiring a change. CI requires at least 95% exact results, zero incorrect transitions and agreement across engines. The cases share templates and the author of the rules supplied the labels. Independent field validation is outstanding.

Choose the last day of the 30-day observation window for both CSV commands. Keep the file outside the repository. Each day record the reminders reviewed and how many were erroneous, automatic closures reviewed and how many were wrong, then distinct extracted items reviewed and how many needed correction. Use zero for no reviews on a logged day. Leave unobserved rows blank. For comparable tasks, optionally time both workflows in seconds including review. The report gives each error count and denominator. Unobserved rates are null. Saved time sums baseline minus assisted time on paired days only and can be negative. Only aggregates are printed. This self-reported sample can be biased.

### Schedule a review and check the result

1. In the AI+CAD demo open **Project memory → Event history**. The review report depends on receiving the tolerances. Choose **Schedule review** and pick a future date. This adds a reminder for that date without creating a task. Choose **Cancel reminder** to remove it.
2. Once you verify the condition, choose **Condition met**, enter “Submit the review report” and select a deadline. Confirm to save a separate, linked task. Only this explicit action creates work. The original sentence stays intact. Editing either entry invalidates the link. Check existing tasks before creating a replacement. Deleting the new entry returns the condition to waiting.
3. Open **Project questions** and choose **What is still open?**. Filter by “review report” and follow a date back to its source. Choose **What evidence explains each change?** for the linked entries. The eleven questions use current project records, with a literal keyword filter. Seven-day windows include today. Changes cover applied events and task creations from conditions. New manual checks and reversals are dated and included. Owner overlaps stay visible and only confirmed decisions appear in the decisions answer.
4. **Today’s focus** now flags upcoming deadlines one day ahead, unverified reports, conflicts, ambiguous or outdated links and invalid dates. **Review event** jumps to the specific entry. **Pick date** moves a reminder without moving the deadline. **Dismiss** hides only the reminder. **Ignore event** changes replay and can be undone in event history. Reminders appear inside the app on opening or day rollover. There are no background notifications.

Queries run locally without a model. Creation uses the normal save path, including any automatic processing you have enabled. The public demo uses fictional notes and resets on reload.

### Follow one work item across periods

An item keeps its workId across reschedules, completion, correction and return. The ID combines the source note ID, kind and a fingerprint of the exact quote. Changing another line does not change it. Rewriting the task itself creates a new identity. The short code visible in Project memory is a display hint. Explicit links still check the full source revision and span.

A local period report replays the selected projects up to the earlier of today and the end date. It includes older open work changed or due during the period, even on a week with no new notes. Model reports and agent requests retain their explicit source selection. They do not receive extra historical notes. Workstrand cannot reconstruct a date for older checkbox actions that have no log.

Test with separate entries in one project. Write “We will submit the report tomorrow.” on Sunday, “The report was moved to Friday.” on Monday and “The report was submitted.” on Tuesday. On Wednesday enter “Correction: The report was not submitted.” to restore the previous deadline. “The report was returned for revision.” after submission instead clears the deadline. You can ignore a mistaken update to recalculate. A contradictory update against a manual closure needs review.

### Follow up on a commitment

Open **Today’s focus → Action brief** for counts of outstanding replies, blocked work and items to check before resuming. Expand the changes since yesterday for dated events and source links. **Project questions** lists the individual items, including those without reminders.

Enter each sentence as a separate note in the same project.

| What happened | Example | What to expect |
| --- | --- | --- |
| Promise | Acme promised to send the checklist by Friday. | Check for a reply the day before and on or after the due date. |
| Waiting without a date | Waiting for the estimate from Acme. | The first reminder appears after seven days. |
| Follow-up | Followed up with Acme about the checklist. | The item stays open. Reminders pause for three days. |
| Receipt | Received the checklist from Acme. | Stops reply reminders and starts acceptance review, including for prior receipts. Manual closures stay closed. |
| Acceptance | Accepted checklist from Acme. | Closes an item awaiting acceptance. |
| Revision | Rejected checklist from Acme. | Reopens the request without the old deadline. |
| Blocker | Dimension validation is blocked by missing annotation samples. | The task stays open. |
| Dependency supplied | Annotation samples are ready. | Review the evidence. This only suggests resuming. |
| Work resumed | Dimension validation resumed. | Clears the blocker. Completion still needs its own record. |

A later dated promise for the same actor and exact deliverable updates a single open request within the same project. Use distinct batch names for separate deliveries. Ignore the rescheduling event to separate the two promises. Simultaneous or ambiguous matches require review. For ordinary tasks, “Report is in progress” records progress without closing work.

Use **Log follow-up**, **Log receipt** or **Log resumption** to preview and confirm a linked entry after it happened. No messages are sent to the other party. The normal local save and any configured automatic processing still apply. These rules match explicit wording, project, actor and subject. Aliases and paraphrases can require manual review. Unrelated project updates no longer reset the seven-day clock on an undated task.

### Everyday language and review

With AI+CAD selected in the demo, enter “They moved it to Friday.” Inspect the warning, save and open **Project memory → Event history**. Choose the correct delivery and verify the two dates. Clear the link to undo. A pronoun alone never selects a target. With a direct title like “Review report moved to Friday”, the preview checks the current project before showing a proposed change.

Use a separate line such as `Alias: SC = SampleCo` before “Got the review report from SC.” One explicit mapping applies to later delivery events in that project. Conflicting names need review. This is one-way matching, without fuzzy or chained aliases.

Rule matches, unresolved links and model suggestions are distinct review states, not calibrated probabilities. In the local service, existing opt-in automatic extraction can propose one waiting, promise or blocked item per note. Each field must match the original line. Confirm or dismiss the suggestion under the journal entry. Undo restores the choice. Source edits clear the choice. No model is needed for the demo. Existing saved extractions are not resubmitted.

The Python capture suite also replays a 30-day synthetic stream of 1,000 notes across 10 projects. It checks the same 100 deliveries in both engines and guards against cross-project changes. These are regression cases, without independent human labels.

## Reproduce the evaluation

Run from a source checkout with Node 22 or later. No network or model required.

```sh
node scripts/evaluate_memory.mjs
node scripts/evaluate_memory.mjs /private/labelled.json
node scripts/evaluate_memory.mjs --snapshot /private/workstrand-backup.json 2026-11-30
```

[Fixture](../examples/work-month.json) · [Evaluator](../scripts/evaluate_memory.mjs) · [Reminder tests](../tests/test_memory.js)

The regression set has one fictional note per day for 30 consecutive days, with three known project names at the start. Labels were written during development. This small set measures regressions only. It cannot establish accuracy on real work or compare language models.

| Check | Hits | Extra | Missed | Result |
| --- | ---: | ---: | ---: | ---: |
| Decision quotes | 17 | 0 | 0 | F1 100% |
| Task quotes | 15 | 0 | 1 | F1 96.77% |
| Priority change pairs | 5 | 0 | 0 | F1 100% |
| Project including abstentions | 30/30 | — | — | Accuracy 100% |
| Extracted quotes in source | 35/35 | — | — | 100% |

A missed implicit request appears on November 27. The change score compares source dates for priority transitions only. It does not measure every change in scope. The source check tests literal presence, which cannot establish correctness.

For an independent evaluation, copy the fixture format outside the repo. List the initially known names, date-ordered entries with their expected project (empty string for abstention), exact decision, todo and risk substrings including punctuation, and the previous priority date in changeFrom when applicable. Use distinct days for priority transitions. Omitted lists mean no expected quotes. Label before inspecting results. CI checks the bundled fixture only.

## Private pilot

Use the local workspace for 30 days. Time the first save from opening the editor. Aim for under 30 seconds. Rate reminders **Yes** or **No**, including false alarms. A second click removes a vote. Track missed follow-ups separately against your own daily checklist. Keep the JSON backup outside the repository and run the snapshot command with the final date. It prints aggregate counts for the inclusive 30-day window. Demo and Wiki rows are excluded. Counts reflect the surviving entries and latest ratings retained on them. Unrated items and dismissals are excluded from usefulness. No votes returns null.

Targets for a separately labelled pilot are decision and task F1 ≥90%, project accuracy ≥95%, change F1 ≥85%, all quotes traceable, and ≥85% helpful among rated reminders. Report vote counts alongside the rate. Selective ratings may bias it. Real user timing, usefulness and model accuracy remain unmeasured.

## 中文

[在线体验](https://alloevil.github.io/workstrand/?lang=zh)中的 AI+CAD 团队最初优先做自动标注，后来转向智能审图。首批样本里有两份图纸缺少公差。

1. 打开「今日关注」，对照两条优先级记录。点日期看原文和版本，点「核对」记录判断。系统不会自动撤回旧决定。
2. 完成已过期的样本确认，试试「明天提醒」「忽略」和「稍后与已忽略 → 恢复提醒」。默认展示四条，展开可查看全部。
3. 输入「今天和设计部讨论了 AI+CAD，暂时放弃工艺生成，优先推进智能审图，下周约示例科技交流。」核对两项待确认决定和一项待办，保存后打开「项目记忆」。点日期回到原文，可以手动改分类。「下周」从下周一开始提醒，不推定截止日期。
4. 公开演示仅使用虚构数据。刷新会清空改动。真实记录请使用本地版。

系统识别明确指定的项目、唯一匹配的已有项目和 AI+CAD 这类复合名称。多个项目同时出现时请人工核对。近期风险覆盖七天。未定期待办连续七天未更新时会提醒。负责人冲突按显式记录和有效期判断。优先级措辞改变可能误报。

### 今天先做什么

在「今日关注」展开复核报告，可以看到两次改期和受影响的技术评审、试点排期。打开 AI+CAD 的「项目问答」，选择「哪些事优先处理，为什么？」，搜索“试点排期”即可核对依赖原文和历次交付日期。

前四条为今天到期、待催办或验收、事件冲突各预留一个位置，同分时优先覆盖不同项目。时间紧迫度最高 30 分，下游影响最高 25 分，外部承诺 15 分，阻塞或排期风险 15 分，本条反馈最高 10 分（未评价 5 分、没帮助 0 分），项目缺少进展记录 5 分。先排除已忽略、暂缓以及仍在催办冷却期的事项。

- 写入 `依赖：上线 | 评审` 表示上线依赖评审。名称后可以追加 `| 开始日期 | 结束日期`，开始日生效，结束日失效。只沿同一项目中明确写出的关系查询，名称规范化后精确匹配，跳过重名的未完成任务。最多追踪四层、32 个下游名称。仅有名称也可显示影响，比较日期则要求上下游都有未完成任务和明确期限。
- 同一事项有两次生效的延期，或上游晚于下游到期时，系统会提示核对排期。提示不计算延期概率，也不会自动改期或改变状态。
- 项目连续 14 天没有记录进展时，在一条未完成任务上提示。从最早的未完成任务和最近一次开工、恢复、收件、验收、解决风险或完成工作中取较晚日期。会议、催办和改期不重置计时。线下有进展但没记入工作台时可能误报。

### 跨日志事件回放

在本地工作区分三次保存以下日志。每条使用同一个项目，时间按先后排列。

| 日期 | 日志 | 预期结果 |
| --- | --- | --- |
| 周一 | #试点 明天提交智能审图方案。 | 周二到期 |
| 周二 | #试点 由于样本不足，智能审图方案延期至周五。 | 日期改到周五，新增样本不足风险 |
| 周三 | #试点 样本已经补齐，智能审图方案提前提交了。 | 风险解除，任务提前两天完成 |

在「项目记忆 → 事件记录」查看原任务和变更原文。可忽略事件或恢复，修改、删除日志后会根据剩余记录重新计算。手动勾选的完成状态优先。取消和重新开启也有记录。

引擎按日期、时间和创建顺序回放当前版本，未分类的日志不会自动关闭任务。只处理有限的中英文句式，出现简称或多个候选时需要确认关联。原记录版本变更后，该确认失效。条件句暂时保留，条件满足后需明确记录行动。没有另存一份永久事件日志。90 天、10 个项目、900 条记录的自动测试验证固定模式下的状态一致性。

“听说，报告已提交”会标为待核实。同名任务重复出现时，已完成的任务不参与新的完成匹配。重开时清除旧期限，等待新日期。助手和报告先限定范围再计算状态。指定项目、日期或记录 ID 后不会调用独立 SAG 目录。

**如何解读评测**　上表来自连续 30 天、每天一条的中英文虚构记录。初始给定三个已知项目名。决定命中 17/17，待办命中 15/16，漏掉了 11 月 27 日的一条隐含请求。优先级变化仅比较两条记录的日期。原文可追溯仅说明引文存在。样本参与了开发，结果只适合回归检查。

**如何实测**　在本地连续使用 30 天，记录首次保存耗时，给提醒评价，并对照自己的每日清单记录遗漏。将备份放在仓库外。运行上方第三条命令，把最后一个参数替换为观察结束日。它只打印汇总数字，排除示例和 Wiki，按保留记录上的最新评价统计。未评价、忽略均不计入有用率。没有评价时返回 null。准确率需另用独立标注集运行第二条命令。

独立验证目标为首次保存少于 30 秒，决定和待办 F1 各至少 90%，项目归属准确率至少 95%，变化 F1 至少 85%，原文可追溯率 100%，已评价提醒的有用率至少 85%。公布有用率时也要给出评价数。真实用户耗时、有用率和模型表现仍待验证。

### 冲突核对与历史回放

系统会结合标题和完整句子判断转述、推测、计划、否定和核实请求。在「事件记录」里查看暂缓原因，查证后另记明确结果。跨句或跨日志的限定语仍可能漏判。日期、时间、创建时间戳都相同的更新会一起判断。若可能指向同一任务，但结论或新期限冲突，保留原状态。忽略有误事件即可重算，恢复后可撤销选择。

上方 Python 示例仅用于本机服务版数据库。它按带时区的时间点恢复当时保存的版本，按当地日期和当前规则回放，可能读到后来删除的原文。不会恢复模型缓存。时间早于日志起点、晚于当前时间、日志顺序异常或完整性校验失败时拒绝返回结果。原有按日期筛选的界面仍使用现存版本。

### 如何理解新增的评测

运行 `python -m tests.benchmark_events` 可对比网页和 Python 的结果。开发集 48 例，测试集由 131 种中英文表述和 5 种任务历史组合而成。首次测试匹配 644/655，漏判 10 例完成，另有 1 例将矛盾事件应用到新旧同名任务。修复后回归匹配 655/655，其中 435 例应保留原状态，220 例应变更。样本在改规则前固定，标签和规则由同一方编写，仍待独立标注和真实验证。

上方两条 `scripts.pilot` 命令用同一个观察结束日，生成并统计仓库外的 30 天表格。每天按列填写复核提醒数及误提醒数、复核自动关闭数及错误关闭数、复核条目数及需人工纠正的条目数。未观察的日期留空，观察过但没有复核填零。最后两列选填可比任务的原流程秒数、使用工具并完成复核的秒数。只有成对计时才统计节省时间，允许负值。输出包含分母，无样本的比率为空。请勿填写工作原文或提交表格。

### 从条件到待办

1. 在 AI+CAD 示例的「项目记忆 → 事件记录」找到“如果补齐公差，明天提交复核报告”。选「安排核对」并指定日期。届时会在「今日关注」看到核对提醒。可以取消提醒，此时没有新增待办。
2. 确认公差补齐后，点「条件已满足」，输入“提交复核报告”，选择明确截止日并确认。系统会保留原句，另存一条关联待办。修改任一记录后关联失效，请先检查已有任务，避免重复创建。删除新任务记录后，条件恢复为待核对。
3. 在「项目问答」选择“还有哪些待办？”，按“复核报告”筛选，点日期回到原文。选择“历次变更的依据是什么？”可对照条件和任务。十一种预设问题按当前项目的现存记录查询，关键词按原文匹配。七天窗口包含今天。变更包含已应用事件、条件转待办以及新版记录的手动勾选与撤销。负责人重叠会提示核对，决定只展示已确认项。
4. 「今日关注」提前一天提示到期任务，也会列出未核实消息、冲突、关联不明或失效、无效日期。点「核对事件」直达原事件。「选日期」只推迟提醒，截止日期保持不变。「忽略」隐藏提醒，「忽略事件」则改变回放结果，可在事件记录恢复。

提醒在打开工作台或跨日时更新，无后台推送。项目问答无需模型。新建待办沿用现有保存流程，若自行开启自动整理，记录可能发送到已配置的模型。公开演示只用虚构数据，刷新后重置。

### 追踪同一个工作项

周日记录“明天提交审图报告”，周一记录“审图报告延期至周五”，周二记录“我把审图报告提交了”。周三记录“更正，审图报告尚未提交”，本地周报将恢复原工作项，保留周五期限。若周三记录的是“审图报告被退回，需要重新提交”，则清空期限，等待重新安排。手动勾选与更正冲突时保留人工结果并提示核对。

工作项标识由来源记录、类型和原句指纹组成。修改其他行不会改变它，重写任务原句会产生新标识。项目记忆显示简码，人工关联仍检查原文位置和版本。旧版没有时间戳的勾选无法还原操作日期。本地周期报告回放至今天与期末中较早的日期，带入本期有变化或本期到期且仍未完成的历史任务。模型报告和 Agent 仍只使用选定范围内的记录。

### 跟进承诺和阻塞

打开「今日关注」里的「行动简报」，查看等反馈、受阻和待确认恢复的工作项数量。展开「昨天以来的变更」可追溯原文。在「项目问答」里查询“在等谁交付什么？”或“哪些工作受阻或可以恢复？”，还可以看到暂未提醒的事项。

在同一项目分条记录，按时间顺序试一次。

1. 记录“示例科技承诺周五提供复核报告”。到期前一天、到期当天及逾期后都会提示核对。没有明确日期的“等待样本组反馈抽检结果”从第七天开始提醒。项目内其他事的进展不会重置无期限任务的计时。
2. 实际催过之后选择「记录已催办」，预览并确认。待办保留，三天内暂停催办提醒。收到后选择「记录已收到」，或写“已收到示例科技的复核报告”。收件后进入「待验收」，核实后选「验收通过」或「退回重交」。旧日志中的收件也按此规则重新计算，手动完成不变。
3. 先记“尺寸验证因标注样本不足暂停”，再记“标注样本已补齐”。简报会提示核对能否恢复。确认工作已继续时再点「记录已恢复」。任务仍需单独记录完成。

这些操作只新增关联记录，不给对方发消息。沿用当前保存和自动整理设置。规则依赖明确的项目、对方名称和事项表述，别名和复杂转述可能需要手动核对。

同一项目、同一对方、同一交付物只有一个等待项时，再记明确日期的承诺会更新期限。不同批次请写明批次名。若应分开，去「事件记录」忽略该次改期。重名且同时发生的交付不会强行合并。写「审图报告已开始推进」可标记普通任务的进度。「更正，标注样本仍不足」会取消对应恢复提示。

### 口语、别名与模型建议

- 在演示里选 AI+CAD，输入「他们改到下周二了」。保存后打开「项目记忆 → 事件记录」，核对原文后选择「确认关联」。可以解除关联。输入「复核报告改到周五」可先预览新旧日期。
- 单独一行写「别名：小示 = 示例科技」，后续「复核报告收到了，小示今天发的」可以关联到该项目的交付。别名只向后生效，不跨项目，不递归推断。冲突时先核对。
- 「规则匹配」「待核对」「模型建议」表示依据和所需操作，不代表统计概率。仅在本机服务已主动开启模型自动整理时，每条记录可另提一项等待、承诺或阻塞建议，字段需来自完整原文行。可确认、忽略、撤销，修改原文后选择失效。模型不能通过此入口验收或关闭任务。公开演示不连接模型。
- 运行 `python -m tests.test_capture` 可回放 30 天、10 个项目、1,000 条合成记录，核对网页与 Python 中 100 项交付的状态。模板回归结果不能代替独立标注和真实用户试验。
