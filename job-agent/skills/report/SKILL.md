---
name: report
description: Show the job application report: what was submitted, what is waiting, what was skipped and why, and results by CV version. Use when the user asks for a status, daily or weekly report on applications.
argument-hint: "[days, default 1]"
---

# Report

`JA` means `python "${CLAUDE_PLUGIN_ROOT}/scripts/ja.py"`, run from the folder that contains `job-agent-data`.

1. `JA report --days <N>`. Use the number in `$ARGUMENTS`, or 1.
2. Show the report as printed. It is also saved under `job-agent-data/logs/`.
3. For a report of 7 days or more, add up to three suggestions based on the numbers, for example:
   - Few matches: name the top skip reasons and which setting in `config.json` controls each.
   - One CV version gets interviews and another does not: say so.
   - Many jobs in `needs_you` for the same question: suggest adding that answer.

Do not change any setting yourself.
