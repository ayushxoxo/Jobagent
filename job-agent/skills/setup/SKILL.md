---
name: setup
description: First-time setup and health check for the job agent. Creates the private data folder, checks the master CV, answer bank and company list, and lists what the user still has to provide. Use when the user installs the plugin or asks what is missing.
---

# Setup

`JA` means `python "${CLAUDE_PLUGIN_ROOT}/scripts/ja.py"`. Run it from the user's job-search folder.

## 1. Data folder

`JA init` creates `job-agent-data/` in the current folder if it is missing. It never overwrites a file. The folder holds personal data and stays out of git.

| File | Purpose |
|---|---|
| `master_cv.json` | Every true fact about the candidate. The only source for CVs. |
| `answers.json` | Answers to form questions. `status: ask` means the agent must stop and ask. |
| `config.json` | Filters, score threshold, caps, blocked companies, submit mode. |
| `companies.json` | Company job feeds to read. |
| `tracker.db` | Every job, its state, the CV sent, the answers sent, and proof. |

## 2. Master CV

If `master_cv.json` is missing, build it with the user from their CV:

1. Read their CV file.
2. Copy `job-agent-data/master_cv.json` structure from the plugin's README section "Master CV format".
3. Write one bullet per fact. Keep numbers exactly as the user confirms them. Mark lab or course work in a `lab` section, never under an employer.
4. Show the user the file and get their confirmation.

Then run `JA cv variants`. It renders one base CV per variant under `job-agent-data/cv/base-*/`. Show the user the paths.

## 3. Health check

`JA doctor`

Report the problems and notes. For each answer still marked `ask`, ask the user for the value and store it with `JA answers set <key> "<value>"`. Legal and salary answers come from the user only. Do not suggest values for them.

## 4. Companies

`JA companies list`. To add a company, run `JA companies probe <board-name>`, then `JA companies add "<Name>" <ats> <token>` for a feed that exists.

## 5. Browser

Tell the user to:

1. Install the Claude in Chrome extension in the Chrome profile they want the agent to use, signed in to the same Claude account. This can be their everyday profile.
2. Sign in to Gmail in that profile with the address in `alerts_email`. Job alerts from LinkedIn, Indeed and Naukri must go to that address. The agent finds them with the search in `alerts_gmail_query`, so no label is needed.
3. Switch on job alerts themselves in LinkedIn, Indeed and Naukri. The agent does not open those sites.
4. Start Claude Code with `claude --chrome` from the job-search folder.

Employer sites that need an account: the agent fills the sign-up form with `account_email` and stops. The user sets the password and verifies the email.

## 6. First run

The agent starts in supervised mode with a cap of 10 a day: it fills each form and the user presses submit. Start with `/job-agent:run`.
