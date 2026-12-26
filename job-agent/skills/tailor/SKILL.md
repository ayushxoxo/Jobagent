---
name: tailor
description: Produce a tailored, fact-checked CV PDF for one matched job. Use when the user asks to tailor the CV for a job id.
argument-hint: "<job id>"
---

# Tailor the CV for one job

`JA` means `python "${CLAUDE_PLUGIN_ROOT}/scripts/ja.py"`, run from the folder that contains `job-agent-data`. The job id is `$ARGUMENTS` unless the run skill gave you one.

A tailored CV is a spec file: a selection of bullets from the master CV, each with optional rewording. Names, employers, titles, dates, education and certifications are copied from the master CV by the renderer and cannot be changed.

## Steps

1. `JA cv base <id>`. This writes the starting spec and prints its path and the master CV path.
2. Start the `job-agent:cv-tailor` subagent. Give it the job id, the spec path and the master CV path. It edits the spec in place.
3. `JA cv check <id>`. This runs the mechanical fact check, renders the PDF and counts pages.
   - If it fails, send the error list to the cv-tailor subagent and run the check again. Allow two retries.
4. Start the `job-agent:fact-checker` subagent. Give it the spec path and the master CV path only. Do not pass the tailor's notes or your own opinion.
5. Record its verdict exactly as given:
   - `JA cv factcheck <id> --verdict pass --report "<its summary>"`
   - `JA cv factcheck <id> --verdict fail --report "<its findings>"`
6. On a fail, send the findings to the cv-tailor subagent, then repeat from step 3. Allow two rounds. After that, stop and report the job as not tailored.

On a pass the job moves to `tailored`. An Assisted-lane job then moves straight to `ready_for_you`.

Never record a pass that the fact-checker did not give. Never edit the spec yourself between the fact check and the record step: the command detects the change and refuses.
