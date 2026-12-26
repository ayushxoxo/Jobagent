---
name: queue
description: Show and clear the jobs that are waiting for the user: forms ready for review, blocked jobs, unconfirmed submissions, and interview or rejection results. Use when the user says they submitted, fixed, skipped or heard back about a job.
argument-hint: "[job id] [what happened]"
---

# Queue

`JA` means `python "${CLAUDE_PLUGIN_ROOT}/scripts/ja.py"`, run from the folder that contains `job-agent-data`.

## Show the queue

`JA queue list`

Present three groups, each as a table with id, company, title, link, CV path and note:

1. **Check these** (`verify`): submit was clicked but the site did not confirm. The user should look for a confirmation email or check the site. The agent never retries these.
2. **Ready for you** (`ready_for_you`): either a filled form waiting in an open Chrome tab, or an Assisted-lane job where the user opens the link, attaches the CV and submits.
3. **Needs you** (`needs_you`): blocked by a login, CAPTCHA or an unknown question. The note says which.

## Record what the user did

| The user says | Command |
|---|---|
| They submitted job N | `JA queue confirm N` |
| They do not want job N | `JA queue skip N --reason "<reason>"` |
| An answer on job N's form was wrong | `JA queue wrong N --reason "<which answer>"`. Then fix the answer bank. |
| They logged in or solved the CAPTCHA for job N | Follow the `apply` skill for N. `apply begin` accepts `needs_you` jobs. |
| They give the answer to an unknown question | `JA answers set <key> "<value>"` when a key exists. For a new question, add an entry to `job-agent-data/answers.json` with a pattern, then follow the `apply` skill again. |
| They got an interview, rejection or offer for job N | `JA outcome N interview`, `rejected` or `offer` |
| No reply after about three weeks | `JA outcome N no_reply` |

Only record a submission the user states they made. Do not infer it.

## Switching on auto submit

Auto submit unlocks after 20 supervised applications with no wrong answer. The user turns it on with `JA config set submit_mode auto`. The command refuses until the condition is met. Never run it unless the user asks in this conversation.
