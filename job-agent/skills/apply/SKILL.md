---
name: apply
description: Fill one employer application form in Chrome for a job that already has a fact-checked CV. Use when the user asks to apply to a job id.
argument-hint: "<job id>"
disable-model-invocation: true
---

# Apply to one job

`JA` means `python "${CLAUDE_PLUGIN_ROOT}/scripts/ja.py"`, run from the folder that contains `job-agent-data`. The job id is `$ARGUMENTS` unless the run skill gave you one.

Use the Claude in Chrome tools for all browser work. A hook checks every browser call. If it refuses a call, read the reason and follow it. Never try another way around it.

## 1. Open the session

`JA apply begin <id>`

This checks the blocked list, duplicates, the company limit, the daily cap and the CV file. It returns `form_url`, `cv_file`, `submit_mode` and the contact details. If it prints `REFUSED:`, stop and report the reason.

The session lasts 25 minutes.

## 2. Open the form

Go to `form_url`. If the page shows the job post, click its Apply button.

### Account pages

Some employer sites, such as Workday, need an account before the form opens.

- **Sign-up page:** fill the name, email and phone fields through step 3. The email is `account_email` from `JA config get account_email`. Leave every password field empty. Tick only the consent box that the sign-up requires, through step 3. Do not press the create or sign-up button. Then run `JA apply block <id> --reason "Account needed at <site>: set a password, create the account and verify the email, then tell me to continue"` and stop this job.
- **Login page:** if the browser is already signed in, continue. Otherwise run `JA apply block <id> --reason "Login needed at <site>"` and stop this job.
- Never type, read, generate or store a password or an OTP. Never open a verification email to click its link.

### Stop conditions

Park the job with `JA apply block <id> --reason "<what you saw>"` and stop if you see any of these:

- a CAPTCHA or "verify you are human" step
- an OTP or email verification step
- the job is closed or the page does not load
- the form redirects to LinkedIn, Indeed or Naukri

## 3. Fill every field through the answer bank

For each field on the form, including optional ones you intend to fill:

`JA apply ask <id> --q "<the field label or question, word for word>"`

Add `--optional` when the form does not mark the field as required.

| Result | What to do |
|---|---|
| `known` | Enter `value`. Use an entry from `alt` when the field needs another format, such as a number of days. For a dropdown or radio group, pick the option that means the same as `value`. Read `note` first. |
| `known` with value `UPLOAD_CV_FILE` | Attach the file at `cv_file` with the Chrome file upload tool. |
| `generate` | Write 2 to 4 sentences from the master CV and the job post only. Record it with `JA apply generated <id> --q "<question>" --text "<answer>"`, then enter it. If the command refuses, fix the text. |
| `leave_blank` | Leave the field empty. |
| `unknown` (exit code 3) | Do not guess. Run `JA apply block <id> --reason "Unknown question: <question>"` and stop this job. |

Rules:

- Enter exactly what the answer bank returns. Do not round, improve or reword it.
- If no dropdown option means the same as the value, treat the field as `unknown`.
- A question with two parts counts as two questions. Ask each part.
- Skip optional uploads other than the CV.
- A cover letter is written only when the form marks it required. It goes through `generate`.

## 4. Check the page

Read the filled form back from the page. Confirm that:

- every required field has a value and no validation error is shown
- the attached file name matches `cv_file`
- each value matches what `JA apply answers <id>` lists

Fix any mismatch through step 3.

## 5. Submit

`JA apply authorize <id>`

**Exit code 4, status `supervised`:** do not press submit. Run `JA apply handoff <id>`, leave the tab open and tell the user that the form is ready for their review. Stop.

**Status `authorized`:** you have 3 minutes.

1. Click the submit button once.
2. Read the page that follows.
3. If it clearly confirms the application, run `JA apply done <id> --confirm-text "<the confirmation message, quoted>" --page-url "<url>"`.
4. If it shows a validation error and the form is still open, fix the field through step 3 and run `JA apply authorize <id>` again.
5. Anything else, including a blank page, a timeout or a doubt: run `JA apply unconfirmed <id> --reason "<what you saw>"`. Never click submit a second time.

## 6. Close

Close the tab after `done` or `unconfirmed`. Keep it open after `handoff` or `block`.
