# From a work note to a follow-up

[Try the English demo](https://alloevil.github.io/workstrand/) · [中文](#中文)

Open **Project memory** on the demo home page. The fictional AI+CAD team originally prioritized automatic dimensioning. It later moved drawing review ahead of dimensioning. The current sample has missing tolerances.

1. Return to **Home**. Under **Today’s focus**, compare the two priority quotes. Select either date to inspect the entry and its version. Use **Review** to record your judgment. Only a human can confirm or withdraw a decision.
2. Mark the overdue sample check **Done**. You can undo the action. Try **Tomorrow**, **Dismiss**, then **Set aside → Restore**. The first four reminders favor overdue tasks and conflicts. Use **Show all** for the rest.
3. Enter “AI+CAD. We decided to check tolerances first. We will send samples tomorrow.” Check the draft labels and save. Open **Project memory** on this entry. The new decision awaits review. The task is due tomorrow. Select a date and expand **Adjust labels** to correct a classification.
4. Reload the public demo to discard edits. It uses an in-memory sample and blocks outgoing connections. The hosting provider still receives the page request. Use the local app for real notes.

The app matches an explicit project, a unique known name or a compound name like AI+CAD. Check ambiguous matches manually. A bare “next week” opens a follow-up window on Monday without asserting an exact deadline. Recent risks cover seven days. Quiet projects need both an open undated task and seven days without updates. Owner overlap uses explicit Owner lines with optional start and exclusive end dates. Priority comparisons flag wording changes for review. Synonyms can create false alarms.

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
2. 完成已过期的样本确认，试试「明天提醒」「忽略」和「稍后与已忽略 → 恢复提醒」。默认最多展示四条，优先展示过期任务和冲突。
3. 输入「今天和设计部讨论了 AI+CAD，暂时放弃工艺生成，优先推进智能审图，下周约示例科技交流。」核对两项待确认决定和一项待办，保存后打开「项目记忆」。点日期回到原文，可以手动改分类。「下周」从下周一开始提醒，不推定截止日期。
4. 公开演示仅使用虚构数据。刷新会清空改动。真实记录请使用本地版。

系统识别明确指定的项目、唯一匹配的已有项目和 AI+CAD 这类复合名称。多个项目同时出现时请人工核对。近期风险覆盖七天。项目连续七天没有进展且仍有未定期待办时会提醒。负责人冲突按显式记录和有效期判断。优先级措辞改变可能误报。

**如何解读评测**　上表来自连续 30 天、每天一条的中英文虚构记录。初始给定三个已知项目名。决定命中 17/17，待办命中 15/16，漏掉了 11 月 27 日的一条隐含请求。优先级变化仅比较两条记录的日期。原文可追溯仅说明引文存在。样本参与了开发，结果只适合回归检查。

**如何实测**　在本地连续使用 30 天，记录首次保存耗时，给提醒评价，并对照自己的每日清单记录遗漏。将备份放在仓库外。运行上方第三条命令，把最后一个参数替换为观察结束日。它只打印汇总数字，排除示例和 Wiki，按保留记录上的最新评价统计。未评价、忽略均不计入有用率。没有评价时返回 null。准确率需另用独立标注集运行第二条命令。

独立验证目标为首次保存少于 30 秒，决定和待办 F1 各至少 90%，项目归属准确率至少 95%，变化 F1 至少 85%，原文可追溯率 100%，已评价提醒的有用率至少 85%。公布有用率时也要给出评价数。真实用户耗时、有用率和模型表现仍待验证。
