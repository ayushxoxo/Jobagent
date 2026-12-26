"""Tracker database: schema, state machine, events."""
import json
import sqlite3

from .common import JAError, data_dir, now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY,
  dedupe_key TEXT UNIQUE NOT NULL,
  source TEXT, source_id TEXT, ats TEXT,
  company TEXT, title TEXT, location TEXT,
  url TEXT, apply_url TEXT, lane TEXT,
  description TEXT, posted_at TEXT, found_at TEXT,
  state TEXT NOT NULL, score INTEGER, score_detail TEXT, skip_reason TEXT,
  variant TEXT, note TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state);
CREATE TABLE IF NOT EXISTS job_urls(url TEXT PRIMARY KEY, job_id INTEGER NOT NULL, source TEXT);
CREATE TABLE IF NOT EXISTS applications(
  job_id INTEGER PRIMARY KEY,
  spec_path TEXT, cv_path TEXT, cv_sha256 TEXT, pages INTEGER,
  mech_check TEXT, fact_check TEXT, fact_report TEXT,
  mode TEXT, fill_started_at TEXT, submitted_at TEXT, submitted_by TEXT,
  confirm_text TEXT, proof_path TEXT, wrong_answer INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS answers_sent(
  id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL, question TEXT, key TEXT, value TEXT,
  kind TEXT, required INTEGER, ts TEXT
);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, job_id INTEGER, ts TEXT, type TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, started_at TEXT, ended_at TEXT, stats TEXT);
"""

# Allowed moves. Anything else is refused, so a job cannot skip a step.
TRANSITIONS = {
    "found": {"skipped", "matched"},
    "matched": {"tailored", "skipped"},
    "tailored": {"filling", "ready_for_you", "needs_you", "skipped", "matched"},
    "filling": {"submitted", "ready_for_you", "needs_you", "verify"},
    "needs_you": {"filling", "submitted", "skipped", "ready_for_you"},
    "ready_for_you": {"submitted", "skipped", "verify"},
    "verify": {"submitted", "skipped"},
    "submitted": {"interview", "rejected", "no_reply"},
    "no_reply": {"interview", "rejected"},
    "interview": {"rejected", "offer"},
    "skipped": {"matched"},
    "rejected": set(),
    "offer": set(),
}

# States that mean "an application exists or is in progress" for limits and duplicates.
ACTIVE = ("filling", "ready_for_you", "verify", "submitted", "interview", "no_reply", "rejected", "offer")


def connect():
    path = data_dir() / "tracker.db"
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con


def event(con, job_id, type_, detail=""):
    if not isinstance(detail, str):
        detail = json.dumps(detail, ensure_ascii=False)
    con.execute("INSERT INTO events(job_id, ts, type, detail) VALUES(?,?,?,?)",
                (job_id, now_iso(), type_, detail))


def get_job(con, job_id):
    row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if row is None:
        raise JAError(f"No job with id {job_id}")
    return row


def set_state(con, job_id, new_state, detail="", **fields):
    job = get_job(con, job_id)
    old = job["state"]
    if new_state != old and new_state not in TRANSITIONS.get(old, set()):
        raise JAError(f"Job {job_id}: move {old} -> {new_state} is not allowed")
    fields["state"] = new_state
    fields["updated_at"] = now_iso()
    sets = ", ".join(f"{k}=?" for k in fields)
    con.execute(f"UPDATE jobs SET {sets} WHERE id=?", (*fields.values(), job_id))
    event(con, job_id, f"state:{old}->{new_state}", detail)


def get_app(con, job_id, create=False):
    row = con.execute("SELECT * FROM applications WHERE job_id=?", (job_id,)).fetchone()
    if row is None and create:
        con.execute("INSERT INTO applications(job_id) VALUES(?)", (job_id,))
        row = con.execute("SELECT * FROM applications WHERE job_id=?", (job_id,)).fetchone()
    return row


def set_app(con, job_id, **fields):
    get_app(con, job_id, create=True)
    sets = ", ".join(f"{k}=?" for k in fields)
    con.execute(f"UPDATE applications SET {sets} WHERE job_id=?", (*fields.values(), job_id))
