"""Browser session and submit ticket. Shared by the CLI and the PreToolUse hook.

The hook cannot see the page, so it cannot recognise a submit button. The guard therefore works
in two layers:
  1. No form input reaches Chrome unless `apply begin` passed every rule check for one job and
     opened a session for it.
  2. Enter key presses and scripted submits are refused unless `apply authorize` issued a ticket.
"""
import datetime
import json
import pathlib

SESSION_FILE = "session.json"
APPLY_MINUTES = 25
BROWSE_MINUTES = 20
TICKET_SECONDS = 180


def _now():
    return datetime.datetime.now().replace(microsecond=0)


def read(data_dir):
    p = pathlib.Path(data_dir) / SESSION_FILE
    if not p.exists():
        return None
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
        if datetime.datetime.fromisoformat(s["expires"]) < _now():
            return None
        return s
    except Exception:
        return None


def write(data_dir, session):
    p = pathlib.Path(data_dir) / SESSION_FILE
    p.write_text(json.dumps(session, indent=2), encoding="utf-8")


def clear(data_dir):
    p = pathlib.Path(data_dir) / SESSION_FILE
    if p.exists():
        p.unlink()


def open_apply(data_dir, job_id, mode, host):
    s = {"type": "apply", "job_id": job_id, "mode": mode, "host": host,
         "started": _now().isoformat(),
         "expires": (_now() + datetime.timedelta(minutes=APPLY_MINUTES)).isoformat(),
         "ticket_expires": None}
    write(data_dir, s)
    return s


def open_browse(data_dir, purpose):
    s = {"type": "browse", "purpose": purpose, "started": _now().isoformat(),
         "expires": (_now() + datetime.timedelta(minutes=BROWSE_MINUTES)).isoformat()}
    write(data_dir, s)
    return s


def issue_ticket(data_dir, session):
    session["ticket_expires"] = (_now() + datetime.timedelta(seconds=TICKET_SECONDS)).isoformat()
    write(data_dir, session)
    return session


def ticket_live(session):
    t = session.get("ticket_expires") if session else None
    return bool(t) and datetime.datetime.fromisoformat(t) >= _now()
