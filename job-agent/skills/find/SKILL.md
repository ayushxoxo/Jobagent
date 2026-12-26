---
name: find
description: Collect new jobs from hiring-system feeds and job alert emails, remove duplicates, filter and score them. Use when the user asks to find or refresh jobs without applying.
---

# Find jobs

`JA` means `python "${CLAUDE_PLUGIN_ROOT}/scripts/ja.py"`, run from the folder that contains `job-agent-data`.

## 1. Feeds

`JA fetch`

This reads every company in `companies.json`, stores postings with a relevant title, applies the hard filters and scores the rest. Report the counts. A company listed under `failed` is a network or token problem: mention it and continue.

## 2. Job alert emails

Skip this step if Claude in Chrome is not connected.

1. `JA browse begin gmail`
2. Open `https://mail.google.com/mail/u/0/#search/<query>`, where `<query>` is `alerts_gmail_query` from `JA config get alerts_gmail_query`, URL-encoded. Check that the signed-in account is `alerts_email`. If it is another account, use `/u/1/` or `/u/2/`. If a login page appears, tell the user and skip this step.
3. Open each alert email in the results and read its text. Read only these emails. Do not open, change, archive or reply to anything else in the mailbox. For each job, collect the title, company, location and link.
4. Do not click any job link. Copy the link text only. The links point at job boards the agent must not open.
5. For each job: `JA jobs add --source <linkedin-alert|indeed-alert|naukri-alert> --company "<company>" --title "<title>" --location "<location>" --url "<link>"`
6. `JA browse end`

Alert jobs have no description yet, so their score is rough.

## 3. Look for the employer's own listing

For each alert job that came back `matched` with lane `assisted`:

1. `JA companies probe <likely-board-name>` with the company name in lower case without spaces. If a feed exists, run `JA companies add "<Company>" <ats> <token>` and `JA fetch --company <token>`. The same job from the feed merges into the alert job and moves it to the Auto lane.
2. If no feed exists, search the web for `"<company>" careers "<title>"`. If you find the same job on the employer's own site or hiring system, save the page text to a file and run:
   - `JA jobs set-url <id> --url "<employer link>"`
   - `JA jobs set-description <id> --description-file <file>`
3. If you find nothing in two searches, leave the job in the Assisted lane.

## 4. Review borderline scores

`JA jobs list --state matched,skipped --limit 60`

Read the description (`JA jobs show <id>`) for each job that is:

- `matched` with a score from 70 to 79, or
- `skipped` with a reason of the form `score N below 70` where N is 60 or more.

Judge the post against the profile: about 1 year of web and network penetration testing at one employer as an intern and then a graduate engineer trainee, lab-only red team skills, no OSCP or CEH. If the script's score is clearly wrong, correct it with `JA jobs set-score <id> <score> --reason "<one sentence>"`. Raise a score only for a reason stated in the post. Never raise a job that was skipped by a hard filter.

## 5. Report

State how many jobs were found, matched and skipped, and the top skip reasons.
