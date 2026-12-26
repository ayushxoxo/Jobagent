#!/usr/bin/env python3
"""Submit Guard: PreToolUse hook for every Claude in Chrome tool call.

Active only in a folder that has a job-agent-data directory. Elsewhere it allows everything,
so the plugin does not interfere with other browser work.

Rules, in order:
  1. Any link to a job board in the assisted list, or to a blocked employer, is refused.
  2. Reading tools are allowed.
  3. Clicks need an open session (apply or browse).
  4. Typing, form input, file upload and scripts need an apply session.
  5. Enter key presses and scripted submits need a live submit ticket.
Exit code 2 blocks the call and shows the reason to Claude.
"""
import datetime
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

READ_TOOLS = {
    "tabs_context_mcp", "tabs_context", "tabs_create_mcp", "tabs_create", "tabs_close_mcp", "read_page",
    "get_page_text", "find", "read_console_messages", "read_network_requests", "navigate",
    "resize_window", "update_plan", "shortcuts_list", "switch_browser", "screenshot", "gif_creator",
}
READ_ACTIONS = {"screenshot", "scroll", "scroll_to", "zoom", "wait", "hover", "mouse_move", "cursor_position"}
CLICK_ACTIONS = {"left_click", "right_click", "double_click", "triple_click", "middle_click"}


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


def deny(reason):
    print("Job agent submit guard: " + reason, file=sys.stderr)
    sys.exit(2)


def main():
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except Exception:
        sys.exit(0)
    tool = payload.get("tool_name", "")
    if "claude-in-chrome" not in tool and "Claude_in_Chrome" not in tool:
        sys.exit(0)
    from jobagent import guard
    from jobagent.common import find_data_dir, host_matches

    d = find_data_dir(payload.get("cwd") or None)
    if d is None:
        sys.exit(0)

    try:
        cfg = json.loads((d / "config.json").read_text(encoding="utf-8"))
        short = tool.split("__")[-1]
        inp = payload.get("tool_input") or {}
        session = guard.read(d)

        # audit trail
        try:
            with open(d / "logs" / "browser-audit.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": datetime.datetime.now().isoformat(timespec="seconds"),
                                    "tool": short, "session": session and (session.get("job_id") or session.get("purpose")),
                                    "input": json.dumps(inp, ensure_ascii=False)[:400]}) + "\n")
        except Exception:
            pass

        # 1. forbidden hosts anywhere in the input
        # Only link fields are checked, so typing a LinkedIn profile link into a form is fine.
        if short in ("navigate", "tabs_create_mcp", "tabs_create"):
            link_values = list(strings(inp))
        else:
            link_values = [v for k, v in inp.items() if "url" in k.lower() and isinstance(v, str)] \
                if isinstance(inp, dict) else []
        for s in link_values:
            for m in re.finditer(r"(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?=[/:?#\s\"']|$)", s.lower()):
                host = m.group(1)
                if host_matches(host, cfg["assisted_domains"]):
                    deny(f"{host} is an assisted-lane site. The agent never opens or drives it. "
                         "Put the job in the ready-for-you queue instead.")
                if host_matches(host, cfg["blocked_domains"]):
                    deny(f"{host} belongs to a blocked employer.")

        action = str(inp.get("action", "")).lower()
        if short in READ_TOOLS or (short == "computer" and action in READ_ACTIONS):
            sys.exit(0)

        # 5. submit-like input
        text = " ".join(strings(inp)).lower()
        submit_like = False
        if short == "computer" and action == "key" and re.search(r"\b(enter|return)\b", text):
            submit_like = True
        if short == "javascript_tool" or "javascript" in short:
            if re.search(r"\.submit\s*\(|requestsubmit|\.click\s*\(|dispatchevent|fetch\s*\(|xmlhttprequest", text):
                submit_like = True
        if submit_like:
            if session and session.get("type") == "apply" and guard.ticket_live(session):
                sys.exit(0)
            if session and session.get("type") == "browse" and short == "computer":
                sys.exit(0)  # Enter in a search box while browsing
            deny("Enter key presses and scripted clicks or submits need a submit ticket. "
                 "Run `apply authorize <job_id>` first. In supervised mode the user presses submit.")

        # 3. clicks
        if short == "computer" and action in CLICK_ACTIONS:
            if session:
                sys.exit(0)
            deny("No open session. Run `browse begin <purpose>` to look around, or "
                 "`apply begin <job_id>` to fill a form.")

        # 4. everything else writes to the page
        if session and session.get("type") == "apply":
            sys.exit(0)
        if session and session.get("type") == "browse" and short == "computer" and action == "type":
            sys.exit(0)  # typing in a search box
        deny(f"'{short}' changes a page and needs an apply session. Run `apply begin <job_id>` first. "
             "It checks the blocked list, duplicates, the company limit and the daily cap.")
    except SystemExit:
        raise
    except Exception as e:  # fail closed inside a job-agent folder
        deny(f"guard error ({e}). Fix job-agent-data/config.json and try again.")


if __name__ == "__main__":
    main()
