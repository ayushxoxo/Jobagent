# job-agent

A Claude Code plugin that runs your job search. It finds matching jobs, builds a tailored and fact-checked CV for each one, fills employer application forms in Chrome, and keeps a record of every application.

It never automates LinkedIn, Indeed or Naukri. Jobs from those sites are prepared for you, and you press submit.

## What it does

| Step | What happens |
|---|---|
| 1. Find | Reads public job feeds from company career systems and your job alert emails |
| 2. Filter and score | Drops jobs that fail your rules, scores the rest from 0 to 100 |
| 3. Tailor | Builds a 2-page CV for each good match from your master CV |
| 4. Fact check | A script and a separate agent confirm the CV adds nothing that is not in your master CV |
| 5. Apply | Fills the employer's form in Chrome using your answer bank |
| 6. Track | Saves the job, the CV sent, the answers sent and the confirmation |
| 7. Report | Shows what was sent, what is waiting for you, and what was skipped and why |

## Two lanes

| Lane | Sites | The agent | You |
|---|---|---|---|
| Auto | Employer career pages and hiring systems such as Greenhouse, Lever and Ashby | Finds the job, tailors the CV, fills the form | Review and press submit while in supervised mode. Handle logins, CAPTCHAs and unknown questions |
| Assisted | LinkedIn, Indeed, Naukri | Reads the alert email, scores the job, prepares the CV | Open the link, attach the CV, submit |

When an alert job is also listed on the employer's own site, the agent moves it to the Auto lane.

## Requirements

- Claude Code, signed in with a paid Claude plan. An API key does not work with Chrome.
- Google Chrome with the Claude in Chrome extension, signed in to the same Claude account
- Gmail signed in, in that Chrome profile, with the address that receives your job alerts
- Python 3.9 or later. No extra packages are needed.
- Windows, macOS or Linux. On Windows, run natively. WSL does not work with Chrome.

## Steps to run

### First time

1. **Open a terminal in your job-search folder.** This is the folder that contains `job-agent/` and `job-agent-data/`.

2. **Start Claude Code with the plugin and Chrome:**

   ```
   claude --plugin-dir ./job-agent --chrome
   ```

   To install the plugin permanently instead:

   ```
   claude plugin marketplace add .
   claude plugin install job-agent@local-job-agent
   claude --chrome
   ```

3. **Run setup:**

   ```
   /job-agent:setup
   ```

   It creates `job-agent-data/` if it is missing, checks your files, and asks you for any answer that is still empty. Legal and salary answers always come from you.

4. **Turn on job alerts yourself** in LinkedIn, Indeed and Naukri, sent to your alert email address. The agent does not open those sites.

5. **Review the base CVs** in `job-agent-data/cv/base-A/` to `base-D/`. If a fact is wrong, fix `master_cv.json` and run setup again.

### Every day

1. Open a terminal in the job-search folder and start Claude Code:

   ```
   claude --plugin-dir ./job-agent --chrome
   ```

2. Start the run:

   ```
   /job-agent:run
   ```

   To limit a run, give a number: `/job-agent:run 5`.

3. Keep Chrome open and the computer awake until the report appears.

4. Act on the three lists at the end of the report:

   | List | What to do |
   |---|---|
   | Check these | Submit was clicked but not confirmed. Look for a confirmation email. The agent never retries these. |
   | Ready for you | A filled form is waiting in a Chrome tab, or an Assisted-lane job needs you to open the link and attach the CV. Review, then submit. |
   | Needs you | A login, CAPTCHA or unknown question blocked the form. The note says which. |

5. Tell the agent what you did:

   ```
   /job-agent:queue
   ```

   Then say it in plain words, for example "I submitted job 12", "skip job 15", or "job 9 got an interview".

### Supervised mode and auto submit

The agent starts in supervised mode with a cap of 10 applications a day. It fills each form and stops. You press submit.

Auto submit unlocks after 20 supervised applications are submitted with no wrong answer. Turn it on with:

```
python job-agent/scripts/ja.py config set submit_mode auto
```

The command refuses until the condition is met. Raise the daily cap the same way, up to 40: `config set daily_cap 20`.

## Commands

| Command | What it does |
|---|---|
| `/job-agent:setup` | Creates the data folder and lists what is missing |
| `/job-agent:run [max]` | The daily run: find, tailor, apply, report |
| `/job-agent:find` | Collects, filters and scores new jobs without applying |
| `/job-agent:tailor <id>` | Builds a fact-checked CV for one job |
| `/job-agent:apply <id>` | Fills one application form |
| `/job-agent:queue` | Shows jobs waiting for you and records what you did |
| `/job-agent:report [days]` | Daily or weekly report |

## Safety rules

| Rule | Enforced by |
|---|---|
| A CV contains only facts from the master CV | `cv check` script, then the `fact-checker` agent |
| Salary, notice period and legal answers are never guessed | `apply ask` returns `unknown` and the job is parked |
| No form is touched before the blocked list, duplicate, company limit and daily cap checks pass | `apply begin` and the browser hook |
| LinkedIn, Indeed, Naukri and blocked employers are never opened | Browser hook |
| Passwords, OTPs and CAPTCHAs are always yours | `apply` skill. On a sign-up page the agent fills name, email and phone, then stops. |
| No submission by the agent until 20 supervised applications passed | `config set submit_mode auto` refuses until then |
| An unconfirmed submission is never retried | Tracker: a job in `verify` cannot go back to `filling` |
| Text in a job post or email cannot instruct the agent | Skill and agent instructions |

**Limit of the browser hook.** The hook sees tool calls, not the page. It blocks form input without an open session, Enter key presses and scripted submits without a ticket, and forbidden links. It cannot tell a submit button from another button, so the final mouse click relies on the `apply` skill instructions. Supervised mode exists for that reason.

## Folder structure

### The plugin: `job-agent/`

```text
job-agent/
  .claude-plugin/plugin.json    plugin name, version, description
  README.md                     this file
  skills/                       one folder per command, each with a SKILL.md
    setup/  find/  tailor/  apply/  run/  queue/  report/
  agents/
    cv-tailor.md                selects and rewords master CV bullets for one job
    fact-checker.md             independent, read-only check of the tailored CV
  hooks/hooks.json              registers the browser guard
  scripts/
    ja.py                       entry point for every command
    hook_guard.py               browser guard, runs before each Chrome action
    jobagent/
      cli.py                    all commands
      db.py                     tracker database and allowed state changes
      sources.py                job feeds: Greenhouse, Lever, Ashby, SmartRecruiters
      scoring.py                hard filters and the 0 to 100 score
      cv.py                     mechanical fact check, CV HTML, PDF export
      guard.py                  browser session and submit ticket
      common.py                 shared helpers
  templates/cv.html             CV layout
  seed/                         blank starter files for a new data folder
```

### Your data: `job-agent-data/`

This folder sits in your job-search folder. It is never part of the plugin and is excluded from git.

| File or folder | Purpose | Changed by |
|---|---|---|
| `master_cv.json` | Every true fact about you, and the CV versions | You |
| `answers.json` | Answers to form questions. `status: ask` makes the agent stop and ask. | You |
| `config.json` | Filters, minimum score, caps, blocked companies, submit mode, alert email | You |
| `companies.json` | Company job feeds to read | You or the `find` skill |
| `tracker.db` | Every job: state, score, CV sent, answers sent, history | The agent |
| `cv/base-*/` | Base CV for each version | The agent |
| `cv/job-N/` | Tailored spec, HTML and PDF for job N | The agent |
| `proof/` | Confirmation text for each submission | The agent |
| `logs/` | Saved reports and the browser audit trail | The agent |

## Settings you are likely to change

All are in `job-agent-data/config.json`.

| Setting | Meaning |
|---|---|
| `min_score` | Lowest score that counts as a good match. Starts at 70. |
| `daily_cap` | Most applications prepared in one day. Starts at 10, limit 40. |
| `per_company_limit` | Most applications to one company in 30 days. Starts at 2. |
| `title_keywords` | A job title must contain one of these to be considered |
| `title_skip_words` | A job is skipped when its title or location contains one of these |
| `experience.max_required_years` | Jobs asking for more years than this are skipped |
| `salary.min_lpa` | Jobs whose listed top pay is below this are skipped |
| `blocked_companies`, `blocked_domains` | Employers the agent never contacts |
| `locations.allow_foreign` | `false` keeps the search to India and remote jobs |
| `alerts_email`, `alerts_gmail_query` | The Gmail account and search used to find alert emails |

## Adding companies

```
python job-agent/scripts/ja.py companies probe <board-name>
python job-agent/scripts/ja.py companies add "<Company Name>" <greenhouse|lever|ashby|smartrecruiters> <board-name>
```

`probe` reports which hiring system has a feed for that name and how many jobs are open.

## Application states

```text
found -> skipped | matched
matched -> tailored
tailored -> filling (auto lane) | ready_for_you (assisted lane)
filling -> submitted | ready_for_you (supervised) | needs_you (blocked) | verify (unconfirmed)
needs_you -> filling | submitted | skipped
ready_for_you, verify -> submitted | skipped
submitted -> interview | rejected | no_reply
```

## Master CV format

```json
{
  "contact": {"name": "", "email": "", "phone": "", "location": "", "linkedin": "", "github": "", "portfolio": ""},
  "headlines": ["Approved headline 1", "Approved headline 2"],
  "summary_numbers": ["1"],
  "required_experience": ["job1"],
  "experience": [
    {"id": "job1", "level": "professional", "title": "", "company": "", "location": "", "start": "", "end": "",
     "roles": [{"title": "", "start": "", "end": ""}],
     "bullets": [{"id": "job1-1", "text": "One fact per bullet."}]}
  ],
  "lab": {"title": "Independent Lab Practice", "bullets": [{"id": "lab-1", "text": ""}]},
  "projects": [{"id": "p1", "name": "", "bullets": [{"id": "p1-1", "text": ""}]}],
  "skills": [{"group": "Group name", "level": "professional|internship|lab|project|general", "items": []}],
  "extra_terms": {"aws": "none"},
  "certifications": [{"name": "", "issuer": "", "date": "", "detail": ""}],
  "training": [{"name": ""}],
  "education": [{"school": "", "detail": "", "date": ""}],
  "variants": {
    "A": {"headline": "", "summary": "", "order": ["experience", "skills", "education"],
          "experience": {"job1": ["job1-1"]}, "lab": [], "projects": {}, "skill_groups": ["Group name"]}
  }
}
```

- `roles` is optional. Use it when you held more than one title at the same employer.
- `extra_terms` lists skill words the checker watches for. Level `none` marks a skill you do not have: any bullet that mentions it fails. Level `lab` must be described as lab work in a summary.
- After editing, run `python job-agent/scripts/ja.py cv variants` to rebuild the base CVs, then `doctor` to check them.

## Troubleshooting

| Problem | What to do |
|---|---|
| A command prints `REFUSED:` | A rule blocked the action. The message gives the reason. Do not work around it. |
| "No 'job-agent-data' folder found" | Start Claude Code from the folder that contains `job-agent-data/`, or run `/job-agent:setup` |
| Chrome actions are blocked with "needs an apply session" | The form must be opened through `/job-agent:apply <id>` |
| PDF export fails | Set `pdf_browser` in `config.json` to the full path of Chrome or Edge |
| Few or no matches | Run `/job-agent:report 7` and read the skip reasons. Add companies, widen `title_keywords` or lower `min_score`. |
| A form was left half-filled | The next `/job-agent:run` moves it to "Needs you" |
| Health check | `python job-agent/scripts/ja.py doctor` |

## Status

Tested: job feeds, filtering and scoring, CV rendering, the mechanical fact check, the tracker and all its rules, and the browser hook with simulated calls.

Not yet tested in a live session: form filling in Chrome, reading alert emails in Gmail, and the two agents. The hook's tool names for Claude in Chrome are assumed. Run the first sessions in supervised mode and report anything the hook blocks wrongly.
