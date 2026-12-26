"""Command line for the job agent. Every skill drives the system through these commands."""
import argparse
import json
import pathlib
import re
import shutil
import sys
import urllib.error

from . import cv as cvmod
from . import db, guard, scoring, sources
from .common import (DATA_DIR_NAME, PLUGIN_ROOT, JAError, clean_url, config, data_dir, host_matches,
                     host_of, load_json, norm, norm_company, now, now_iso, out, save_json, today)

EXIT_UNKNOWN_QUESTION = 3
EXIT_SUPERVISED = 4


# ---------------------------------------------------------------- setup

def cmd_init(a):
    target = pathlib.Path.cwd() / DATA_DIR_NAME
    target.mkdir(exist_ok=True)
    for sub in ("cv", "proof", "logs"):
        (target / sub).mkdir(exist_ok=True)
    made = []
    for seed in (PLUGIN_ROOT / "seed").glob("*.json"):
        dest = target / seed.name
        if not dest.exists():
            shutil.copy(seed, dest)
            made.append(seed.name)
    gi = target / ".gitignore"
    if not gi.exists():
        gi.write_text("*\n", encoding="utf-8")
    con = db.connect()
    con.commit()
    out({"data_dir": str(target), "created": made})


def cmd_doctor(a):
    d = data_dir()
    cfg = config()
    problems, notes = [], []
    for f in ("config.json", "master_cv.json", "answers.json", "companies.json"):
        if not (d / f).exists():
            problems.append(f"missing {f}")
    if (d / "master_cv.json").exists():
        master = load_json(d / "master_cv.json")
        for v in master["variants"]:
            errs, _ = cvmod.verify(cvmod.base_spec(master, v), master)
            if errs:
                problems.append(f"base CV variant {v} fails its own fact check: {errs[:2]}")
    if (d / "answers.json").exists():
        bank = load_json(d / "answers.json")
        ask = [x["key"] for x in bank["answers"] if x.get("status") == "ask"]
        if ask:
            notes.append(f"{len(ask)} answers still need you: {', '.join(ask)}")
    try:
        notes.append("PDF browser: " + cvmod.find_browser(cfg))
    except JAError as e:
        problems.append(str(e))
    comps = load_json(d / "companies.json", {"companies": []})["companies"]
    notes.append(f"{len(comps)} companies in the feed list")
    notes.append(f"submit mode: {cfg['submit_mode']}, daily cap: {cfg['daily_cap']}, "
                 f"minimum score: {cfg['min_score']}")
    con = db.connect()
    counts = {r["state"]: r["n"] for r in con.execute("SELECT state, COUNT(*) n FROM jobs GROUP BY state")}
    out({"ok": not problems, "problems": problems, "notes": notes, "jobs_by_state": counts})
    if problems:
        sys.exit(1)


def cmd_config(a):
    d = data_dir()
    cfg = config()
    if a.action == "get":
        out(cfg if not a.key else {a.key: cfg.get(a.key)})
        return
    if a.key not in cfg:
        raise JAError(f"Unknown config key {a.key}")
    if a.value is None:
        raise JAError("usage: config set <key> <value>")
    try:
        val = json.loads(a.value)
    except ValueError:
        val = a.value
    if a.key == "submit_mode":
        if val not in ("supervised", "auto"):
            raise JAError("submit_mode must be supervised or auto")
        if val == "auto":
            con = db.connect()
            rows = con.execute(
                "SELECT wrong_answer FROM applications WHERE mode='supervised' AND submitted_at IS NOT NULL "
                "ORDER BY submitted_at DESC LIMIT ?", (cfg["supervised_required"],)).fetchall()
            if len(rows) < cfg["supervised_required"] or any(r["wrong_answer"] for r in rows):
                raise JAError(
                    f"Auto submit stays locked until the last {cfg['supervised_required']} supervised "
                    f"applications were submitted with no wrong answer. So far: {len(rows)} submitted, "
                    f"{sum(r['wrong_answer'] for r in rows)} flagged.")
    if a.key == "daily_cap" and int(val) > cfg["max_daily_cap"]:
        raise JAError(f"daily_cap cannot exceed {cfg['max_daily_cap']}")
    cfg[a.key] = val
    save_json(d / "config.json", cfg)
    out({a.key: val})


# ---------------------------------------------------------------- companies and feeds

def cmd_companies(a):
    d = data_dir()
    path = d / "companies.json"
    data = load_json(path, {"companies": []})
    if a.action == "list":
        out(data["companies"])
    elif a.action == "probe":
        res = {}
        for token in a.args:
            res[token] = [{"ats": ats, "open_jobs": n} for ats, n in sources.probe(token)]
        out(res)
    elif a.action == "add":
        if len(a.args) != 3:
            raise JAError("usage: companies add <name> <ats> <token>")
        name, ats, token = a.args
        if ats not in sources.FETCHERS:
            raise JAError(f"ats must be one of {sorted(sources.FETCHERS)}")
        if scoring.is_blocked_company(name, config()):
            raise JAError(f"{name} is on the blocked list")
        if not any(c["ats"] == ats and c["token"] == token for c in data["companies"]):
            data["companies"].append({"name": name, "ats": ats, "token": token})
            save_json(path, data)
        out({"companies": len(data["companies"])})
    elif a.action == "remove":
        data["companies"] = [c for c in data["companies"] if c["token"] not in a.args]
        save_json(path, data)
        out({"companies": len(data["companies"])})


def _city_token(location, cfg):
    loc = " " + norm(location) + " "
    for p in scoring.INDIA_PLACES[1:]:
        if " " + p + " " in loc:
            return {"bangalore": "bengaluru", "gurgaon": "gurugram", "new delhi": "delhi"}.get(p, p)
    if "remote" in loc:
        return "remote"
    return norm(location)[:24]


def _dedupe_key(company, title, location, cfg):
    return f"{norm_company(company)}|{norm(title)}|{_city_token(location, cfg)}"


def upsert_job(con, cfg, j):
    """Insert a job or merge it into an existing one. Returns (job_id, 'new'|'known'|'merged')."""
    url = clean_url(j["url"])
    row = con.execute("SELECT job_id FROM job_urls WHERE url=?", (url,)).fetchone()
    if row:
        return row["job_id"], "known"
    key = _dedupe_key(j["company"], j["title"], j.get("location", ""), cfg)
    existing = con.execute("SELECT * FROM jobs WHERE dedupe_key=?", (key,)).fetchone()
    if existing:
        con.execute("INSERT OR IGNORE INTO job_urls(url, job_id, source) VALUES(?,?,?)",
                    (url, existing["id"], j["source"]))
        if (existing["lane"] == "assisted" and j["lane"] == "auto"
                and existing["state"] in ("found", "matched", "skipped")):
            con.execute("UPDATE jobs SET lane='auto', url=?, apply_url=?, ats=?, source=?, source_id=?, "
                        "description=CASE WHEN length(?)>length(coalesce(description,'')) THEN ? "
                        "ELSE description END, updated_at=? WHERE id=?",
                        (url, clean_url(j.get("apply_url") or url), j.get("ats"), j["source"],
                         j.get("source_id"), j.get("description", ""), j.get("description", ""),
                         now_iso(), existing["id"]))
            db.event(con, existing["id"], "lane:assisted->auto", f"original listing found: {url}")
            return existing["id"], "merged"
        return existing["id"], "known"
    cur = con.execute(
        "INSERT INTO jobs(dedupe_key, source, source_id, ats, company, title, location, url, apply_url, "
        "lane, description, posted_at, found_at, state, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (key, j["source"], j.get("source_id"), j.get("ats"), j["company"], j["title"],
         j.get("location", ""), url, clean_url(j.get("apply_url") or url), j["lane"],
         j.get("description", ""), j.get("posted_at"), now_iso(), "found", now_iso()))
    con.execute("INSERT OR IGNORE INTO job_urls(url, job_id, source) VALUES(?,?,?)",
                (url, cur.lastrowid, j["source"]))
    db.event(con, cur.lastrowid, "found", j["source"])
    return cur.lastrowid, "new"


def evaluate_job(con, cfg, job_id):
    job = db.get_job(con, job_id)
    if job["state"] != "found":
        return None
    r = scoring.evaluate(job, cfg)
    detail = json.dumps(r["detail"], ensure_ascii=False)
    if r["decision"] == "match":
        db.set_state(con, job_id, "matched", f"score {r['score']}", score=r["score"],
                     score_detail=detail, variant=r["variant"])
    else:
        db.set_state(con, job_id, "skipped", r["reason"], score=r["score"], score_detail=detail,
                     skip_reason=r["reason"], variant=r["variant"])
    return r


def cmd_fetch(a):
    d = data_dir()
    cfg = config()
    comps = load_json(d / "companies.json", {"companies": []})["companies"]
    if a.company:
        comps = [c for c in comps if a.company.lower() in (c["name"].lower(), c["token"].lower())]
    con = db.connect()
    stats = {"companies": 0, "failed": [], "postings_seen": 0, "irrelevant_title": 0, "new": 0,
             "matched": 0, "skipped": 0, "closed": 0, "merged": 0}
    for c in comps:
        if scoring.is_blocked_company(c["name"], cfg):
            continue
        fn = sources.FETCHERS[c["ats"]]
        try:
            if c["ats"] == "smartrecruiters":
                items = list(fn(c["token"], lambda t: scoring.title_relevant(t, cfg)
                                and not scoring.title_skip_word(t, cfg)))
            else:
                items = list(fn(c["token"]))
        except (urllib.error.URLError, ValueError, TimeoutError, OSError) as e:
            stats["failed"].append(f"{c['name']}: {e}")
            continue
        stats["companies"] += 1
        source = f"{c['ats']}:{c['token']}"
        live_ids = set()
        for it in items:
            stats["postings_seen"] += 1
            live_ids.add(it["source_id"])
            if not scoring.title_relevant(it["title"], cfg):
                stats["irrelevant_title"] += 1
                continue
            it.update(company=c["name"], source=source, ats=c["ats"], lane="auto")
            job_id, status = upsert_job(con, cfg, it)
            if status == "merged":
                stats["merged"] += 1
            if status == "new":
                stats["new"] += 1
                r = evaluate_job(con, cfg, job_id)
                stats["matched" if r["decision"] == "match" else "skipped"] += 1
        for row in con.execute("SELECT id, source_id FROM jobs WHERE source=? AND state IN "
                               "('found','matched','tailored')", (source,)).fetchall():
            if row["source_id"] not in live_ids:
                db.set_state(con, row["id"], "skipped", "posting closed", skip_reason="posting closed")
                stats["closed"] += 1
        con.commit()
    out(stats)


# ---------------------------------------------------------------- jobs

def _job_brief(r):
    return {"id": r["id"], "state": r["state"], "score": r["score"], "lane": r["lane"],
            "company": r["company"], "title": r["title"], "location": r["location"],
            "variant": r["variant"], "url": r["url"], "skip_reason": r["skip_reason"], "note": r["note"]}


def cmd_jobs(a):
    cfg = config()
    con = db.connect()
    if a.action == "add":
        if not (a.company and a.title and a.url):
            raise JAError("jobs add needs --company, --title and --url")
        desc = ""
        if a.description_file:
            desc = pathlib.Path(a.description_file).read_text(encoding="utf-8", errors="replace")
        host = host_of(a.url)
        if not host:
            raise JAError("--url must be a full http(s) link")
        lane = "assisted" if host_matches(host, cfg["assisted_domains"]) else "auto"
        j = {"company": a.company, "title": a.title, "location": a.location or "", "url": a.url,
             "apply_url": a.url, "description": desc, "source": a.source or "manual", "lane": lane,
             "ats": sources.ats_of_url(a.url)}
        job_id, status = upsert_job(con, cfg, j)
        r = evaluate_job(con, cfg, job_id) if status == "new" else None
        con.commit()
        out({"job": _job_brief(db.get_job(con, job_id)), "status": status,
             "evaluation": r and {k: r[k] for k in ("decision", "reason", "score")}})
    elif a.action == "list":
        q, params = "SELECT * FROM jobs", []
        if a.state:
            q += " WHERE state IN (%s)" % ",".join("?" * len(a.state.split(",")))
            params = a.state.split(",")
        q += " ORDER BY coalesce(score,0) DESC, id DESC LIMIT ?"
        out([_job_brief(r) for r in con.execute(q, (*params, a.limit))])
    elif a.action == "show":
        r = db.get_job(con, a.id)
        app = db.get_app(con, a.id)
        full = dict(r)
        full["score_detail"] = json.loads(r["score_detail"] or "{}")
        if not a.full and full["description"] and len(full["description"]) > 6000:
            full["description"] = full["description"][:6000] + "\n[cut]"
        out({"job": full, "application": dict(app) if app else None,
             "events": [dict(e) for e in con.execute(
                 "SELECT ts, type, detail FROM events WHERE job_id=? ORDER BY id", (a.id,))]})
    elif a.action == "set-score":
        r = db.get_job(con, a.id)
        if r["state"] not in ("matched", "skipped"):
            raise JAError("score can only change before tailoring")
        if not a.reason:
            raise JAError("--reason is required")
        if scoring.is_blocked_company(r["company"], cfg):
            raise JAError("blocked company")
        score = max(0, min(100, a.score))
        new = "matched" if score >= cfg["min_score"] else "skipped"
        db.set_state(con, a.id, new, f"score set to {score}: {a.reason}", score=score,
                     skip_reason=None if new == "matched" else f"score {score}: {a.reason}",
                     variant=r["variant"] or scoring.pick_variant(r["title"]))
        con.commit()
        out(_job_brief(db.get_job(con, a.id)))
    elif a.action == "set-url":
        r = db.get_job(con, a.id)
        host = host_of(a.url)
        if not host or host_matches(host, cfg["assisted_domains"]):
            raise JAError("set-url needs the employer's own listing, not a job-board link")
        if host_matches(host, cfg["blocked_domains"]):
            raise JAError("blocked domain")
        if r["state"] not in ("found", "matched", "skipped", "ready_for_you"):
            raise JAError(f"cannot change the link in state {r['state']}")
        url = clean_url(a.url)
        con.execute("UPDATE jobs SET url=?, apply_url=?, lane='auto', ats=?, updated_at=? WHERE id=?",
                    (url, url, sources.ats_of_url(url), now_iso(), a.id))
        con.execute("INSERT OR IGNORE INTO job_urls(url, job_id, source) VALUES(?,?,?)",
                    (url, a.id, "resolved"))
        db.event(con, a.id, "lane:->auto", f"original listing: {url}")
        con.commit()
        out(_job_brief(db.get_job(con, a.id)))
    elif a.action == "set-description":
        r = db.get_job(con, a.id)
        if r["state"] not in ("found", "matched", "skipped"):
            raise JAError("description can only change before tailoring")
        desc = pathlib.Path(a.description_file).read_text(encoding="utf-8", errors="replace")
        con.execute("UPDATE jobs SET description=?, state='found', skip_reason=NULL, updated_at=? "
                    "WHERE id=?", (desc, now_iso(), a.id))
        db.event(con, a.id, "description updated", "re-scored")
        res = evaluate_job(con, cfg, a.id)
        con.commit()
        out({"job": _job_brief(db.get_job(con, a.id)), "evaluation": res})
    elif a.action == "skip":
        db.set_state(con, a.id, "skipped", a.reason or "skipped by hand",
                     skip_reason=a.reason or "skipped by hand")
        con.commit()
        out(_job_brief(db.get_job(con, a.id)))


def _prepared_today(con):
    return con.execute(
        "SELECT COUNT(DISTINCT job_id) n FROM events WHERE ts>=? AND "
        "(type LIKE 'state:%->filling' OR type='state:tailored->ready_for_you')",
        (today(),)).fetchone()["n"]


def cmd_next(a):
    cfg = config()
    con = db.connect()
    done = _prepared_today(con)
    counts = {r["state"]: r["n"] for r in con.execute("SELECT state, COUNT(*) n FROM jobs GROUP BY state")}
    base = {"prepared_today": done, "daily_cap": cfg["daily_cap"], "submit_mode": cfg["submit_mode"],
            "waiting": {k: counts.get(k, 0) for k in ("matched", "tailored", "needs_you", "ready_for_you",
                                                      "verify")}}
    if done >= cfg["daily_cap"]:
        out({**base, "action": "stop", "reason": "daily cap reached"})
        return
    r = con.execute("SELECT * FROM jobs WHERE state='tailored' AND lane='auto' "
                    "ORDER BY score DESC, id LIMIT 1").fetchone()
    if r:
        out({**base, "action": "apply", "job": _job_brief(r)})
        return
    skip_ids = [int(x) for x in (a.exclude or "").split(",") if x.strip()]
    for r in con.execute("SELECT * FROM jobs WHERE state='matched' ORDER BY score DESC, id"):
        if r["id"] in skip_ids:
            continue
        if _company_count(con, cfg, r["company"]) >= cfg["per_company_limit"]:
            continue
        out({**base, "action": "tailor", "job": _job_brief(r)})
        return
    out({**base, "action": "stop", "reason": "no more good matches"})


# ---------------------------------------------------------------- CV

def _job_dir(job_id):
    p = data_dir() / "cv" / f"job-{job_id}"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _render(spec, master, folder, cfg):
    errors, warnings = cvmod.verify(spec, master)
    result = {"errors": errors, "warnings": warnings, "pages": None, "pdf": None}
    if errors:
        return result
    html_path = folder / "cv.html"
    html_path.write_text(cvmod.render_html(spec, master), encoding="utf-8")
    pdf = cvmod.html_to_pdf(html_path, folder / cfg["cv_file_name"], cfg)
    pages = cvmod.pdf_pages(pdf)
    result.update(pages=pages, pdf=str(pdf))
    if pages > cfg["max_cv_pages"]:
        errors.append(f"CV is {pages} pages. The limit is {cfg['max_cv_pages']}. Cut or shorten bullets.")
    return result


def cmd_cv(a):
    d = data_dir()
    cfg = config()
    master = load_json(d / "master_cv.json")
    con = db.connect()
    if a.action == "variants":
        res = {}
        for v in sorted(master["variants"]):
            folder = d / "cv" / f"base-{v}"
            folder.mkdir(parents=True, exist_ok=True)
            spec = cvmod.base_spec(master, v)
            save_json(folder / "spec.json", spec)
            res[v] = _render(spec, master, folder, cfg)
        out(res)
        if any(r["errors"] for r in res.values()):
            sys.exit(1)
        return
    job = db.get_job(con, a.id)
    folder = _job_dir(a.id)
    spec_path = folder / "spec.json"
    if a.action == "base":
        if job["state"] != "matched":
            raise JAError(f"job {a.id} is in state {job['state']}, expected matched")
        variant = a.variant or job["variant"] or "A"
        save_json(spec_path, cvmod.base_spec(master, variant))
        out({"spec": str(spec_path), "variant": variant, "master_cv": str(d / "master_cv.json")})
    elif a.action == "check":
        if job["state"] != "matched":
            raise JAError(f"job {a.id} is in state {job['state']}, expected matched")
        spec = load_json(spec_path)
        res = _render(spec, master, folder, cfg)
        ok = not res["errors"]
        db.set_app(con, a.id, spec_path=str(spec_path), cv_path=res["pdf"], pages=res["pages"],
                   cv_sha256=cvmod.sha256(res["pdf"]) if ok else None,
                   mech_check=("pass:" + cvmod.sha256(spec_path)) if ok else "fail",
                   fact_check=None, fact_report=None)
        db.event(con, a.id, "cv check " + ("passed" if ok else "failed"), res["errors"] or res["warnings"])
        con.commit()
        out({"ok": ok, **res, "spec": str(spec_path)})
        if not ok:
            sys.exit(1)
    elif a.action == "factcheck":
        if job["state"] != "matched":
            raise JAError(f"job {a.id} is in state {job['state']}, expected matched")
        app = db.get_app(con, a.id)
        if not app or not (app["mech_check"] or "").startswith("pass:"):
            raise JAError("run `cv check` first, and it must pass")
        if app["mech_check"] != "pass:" + cvmod.sha256(spec_path):
            raise JAError("the spec changed after `cv check`. Run `cv check` again.")
        report = a.report or ""
        if a.verdict == "fail":
            db.set_app(con, a.id, fact_check="fail", fact_report=report)
            db.event(con, a.id, "fact check failed", report)
            con.commit()
            out({"ok": False, "next": "fix the spec, then run cv check and the fact checker again"})
            return
        db.set_app(con, a.id, fact_check="pass", fact_report=report)
        db.set_state(con, a.id, "tailored", "CV passed both checks")
        if job["lane"] == "assisted":
            db.set_state(con, a.id, "ready_for_you", "assisted lane",
                         note="Open the link, attach the CV, press submit.")
        con.commit()
        out({"ok": True, "job": _job_brief(db.get_job(con, a.id)), "cv": app["cv_path"]})


# ---------------------------------------------------------------- answers

def _match_answer(bank, question):
    q = question.lower().strip()
    for entry in bank["answers"]:
        for pat in entry["patterns"]:
            if re.search(pat, q):
                return entry
    return None


def _is_generated(bank, question):
    q = question.lower()
    return any(re.search(p, q) for p in bank.get("generated_patterns", []))


def cmd_answers(a):
    d = data_dir()
    bank = load_json(d / "answers.json")
    if a.action == "list":
        out([{k: e.get(k) for k in ("key", "value", "status")} for e in bank["answers"]])
    elif a.action == "match":
        e = _match_answer(bank, a.text)
        out({"status": "unknown"} if not e else {k: e.get(k) for k in ("key", "value", "alt", "status", "note")})
    elif a.action == "set":
        for e in bank["answers"]:
            if e["key"] == a.key:
                e["value"], e["status"] = a.text, "set"
                save_json(d / "answers.json", bank)
                out({a.key: a.text})
                return
        raise JAError(f"No answer with key {a.key}. Add a new entry to answers.json for new questions.")


# ---------------------------------------------------------------- apply

def _company_count(con, cfg, company):
    since = (now() - __import__("datetime").timedelta(days=cfg["per_company_days"])).isoformat()
    nc = norm_company(company)
    n = 0
    for r in con.execute("SELECT company FROM jobs WHERE state IN (%s) AND updated_at>=?"
                         % ",".join("?" * len(db.ACTIVE)), (*db.ACTIVE, since)):
        if norm_company(r["company"]) == nc:
            n += 1
    return n


def _need_session(d, job_id):
    s = guard.read(d)
    if not s or s.get("type") != "apply" or s.get("job_id") != job_id:
        raise JAError(f"No live apply session for job {job_id}. Sessions expire after "
                      f"{guard.APPLY_MINUTES} minutes. If the form was not submitted, run `apply block`.")
    return s


def cmd_browse(a):
    d = data_dir()
    if a.action == "begin":
        s = guard.read(d)
        if s and s["type"] == "apply":
            raise JAError(f"An apply session for job {s['job_id']} is open. Finish it first.")
        out(guard.open_browse(d, a.purpose or "browse"))
    else:
        s = guard.read(d)
        if s and s["type"] == "browse":
            guard.clear(d)
        out({"closed": True})


def cmd_apply(a):
    d = data_dir()
    cfg = config()
    con = db.connect()
    bank = load_json(d / "answers.json")
    master = load_json(d / "master_cv.json")
    job = db.get_job(con, a.id)
    app = db.get_app(con, a.id)

    if a.action == "begin":
        if job["state"] not in ("tailored", "needs_you"):
            raise JAError(f"job {a.id} is in state {job['state']}. Only tailored or needs_you jobs can be opened.")
        if job["lane"] != "auto":
            raise JAError("assisted-lane job. The agent never fills job-board forms.")
        host = host_of(job["apply_url"])
        if host_matches(host, cfg["assisted_domains"]) or host_matches(host, cfg["blocked_domains"]):
            raise JAError(f"{host} is not allowed")
        if scoring.is_blocked_company(job["company"], cfg):
            raise JAError("blocked company")
        if not app or app["fact_check"] != "pass" or not app["cv_path"]:
            raise JAError("no fact-checked CV for this job")
        if not pathlib.Path(app["cv_path"]).exists() or cvmod.sha256(app["cv_path"]) != app["cv_sha256"]:
            raise JAError("the CV file changed after the fact check. Tailor it again.")
        if app["submitted_at"]:
            raise JAError("already submitted")
        if _company_count(con, cfg, job["company"]) >= cfg["per_company_limit"]:
            raise JAError(f"company limit reached ({cfg['per_company_limit']} per {cfg['per_company_days']} days)")
        if job["state"] == "tailored" and _prepared_today(con) >= cfg["daily_cap"]:
            raise JAError("daily cap reached")
        s = guard.read(d)
        if s and s["type"] == "apply" and s["job_id"] != a.id:
            raise JAError(f"apply session for job {s['job_id']} is still open")
        con.execute("DELETE FROM answers_sent WHERE job_id=?", (a.id,))
        db.set_state(con, a.id, "filling", f"mode {cfg['submit_mode']}")
        db.set_app(con, a.id, mode=cfg["submit_mode"], fill_started_at=now_iso())
        con.commit()
        guard.open_apply(d, a.id, cfg["submit_mode"], host)
        out({"job": _job_brief(db.get_job(con, a.id)), "form_url": job["apply_url"],
             "cv_file": app["cv_path"], "submit_mode": cfg["submit_mode"],
             "session_minutes": guard.APPLY_MINUTES, "contact": master["contact"]})

    elif a.action == "ask":
        _need_session(d, a.id)
        q = a.q.strip()
        con.execute("DELETE FROM answers_sent WHERE job_id=? AND question=?", (a.id, q))
        e = _match_answer(bank, q)
        if e and e.get("status") == "set":
            con.execute("INSERT INTO answers_sent(job_id, question, key, value, kind, required, ts) "
                        "VALUES(?,?,?,?,?,?,?)", (a.id, q, e["key"], e["value"], "bank", int(not a.optional), now_iso()))
            con.commit()
            out({"status": "known", "key": e["key"], "value": e["value"], "alt": e.get("alt", {}),
                 "note": e.get("note", "")})
            return
        if not e and _is_generated(bank, q):
            out({"status": "generate",
                 "rule": "Write 2 to 4 sentences using only facts from the master CV and the job post. "
                         "Then record it with `apply generated`."})
            return
        if a.optional:
            out({"status": "leave_blank", "key": e["key"] if e else None})
            return
        con.execute("INSERT INTO answers_sent(job_id, question, key, value, kind, required, ts) "
                    "VALUES(?,?,?,?,?,?,?)", (a.id, q, e["key"] if e else None, None, "unknown", 1, now_iso()))
        con.commit()
        out({"status": "unknown", "key": e["key"] if e else None,
             "next": "Do not guess. Run `apply block` with this question as the reason."})
        sys.exit(EXIT_UNKNOWN_QUESTION)

    elif a.action == "generated":
        _need_session(d, a.id)
        text = (pathlib.Path(a.text_file).read_text(encoding="utf-8") if a.text_file else a.text or "").strip()
        if not text:
            raise JAError("empty text")
        if _match_answer(bank, a.q):
            raise JAError("this question has an answer-bank entry. Use `apply ask`.")
        if not _is_generated(bank, a.q):
            raise JAError("this question is not a free-text motivation question. Use `apply ask`.")
        master_text = json.dumps(master, ensure_ascii=False) + " " + (job["description"] or "") + job["title"]
        extra = cvmod._numbers(text) - cvmod._numbers(master_text)
        if extra:
            raise JAError(f"text contains numbers that are not in the master CV or job post: {sorted(extra)}")
        vocab = cvmod.vocabulary(master)
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            lt = [t for t, lvl in vocab.items() if lvl == "lab"
                  and re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", sentence.lower())]
            if lt and not re.search(r"\blabs?\b|self-hosted", sentence.lower()):
                raise JAError(f"lab-only skills {lt} must be described as lab work")
        if len(text) > 1500:
            raise JAError("keep generated answers under 1500 characters")
        con.execute("DELETE FROM answers_sent WHERE job_id=? AND question=?", (a.id, a.q.strip()))
        con.execute("INSERT INTO answers_sent(job_id, question, key, value, kind, required, ts) "
                    "VALUES(?,?,?,?,?,?,?)", (a.id, a.q.strip(), None, text, "generated", 1, now_iso()))
        con.commit()
        out({"status": "recorded"})

    elif a.action == "authorize":
        s = _need_session(d, a.id)
        if job["state"] != "filling":
            raise JAError(f"job is in state {job['state']}")
        unknown = [r["question"] for r in con.execute(
            "SELECT question FROM answers_sent WHERE job_id=? AND kind='unknown'", (a.id,))]
        if unknown:
            raise JAError(f"unanswered required questions: {unknown}. Run `apply block`.")
        n = con.execute("SELECT COUNT(*) n FROM answers_sent WHERE job_id=?", (a.id,)).fetchone()["n"]
        if n == 0:
            raise JAError("no answers were recorded with `apply ask`. Every field must go through it.")
        if cvmod.sha256(app["cv_path"]) != app["cv_sha256"]:
            raise JAError("CV file changed")
        if scoring.is_blocked_company(job["company"], cfg):
            raise JAError("blocked company")
        if cfg["submit_mode"] != "auto" or s.get("mode") != "auto":
            out({"status": "supervised",
                 "next": "Do NOT press submit. Run `apply handoff` and leave the tab open for the user."})
            sys.exit(EXIT_SUPERVISED)
        guard.issue_ticket(d, s)
        db.event(con, a.id, "submit authorized", f"{n} answers")
        con.commit()
        out({"status": "authorized", "valid_seconds": guard.TICKET_SECONDS,
             "next": "Click the submit button once. Then read the page and run `apply done` or `apply unconfirmed`."})

    elif a.action == "handoff":
        _need_session(d, a.id)
        db.set_state(con, a.id, "ready_for_you", "form filled, waiting for the user to submit",
                     note=a.note or "Form is filled in an open Chrome tab. Review it and press Submit.")
        con.commit()
        guard.clear(d)
        out({"status": "ready_for_you"})

    elif a.action == "done":
        s = _need_session(d, a.id)
        if not s.get("ticket_expires"):
            raise JAError("no submit ticket was issued for this session")
        text = (a.confirm_text or "").strip()
        if len(text) < 8:
            raise JAError("--confirm-text must quote the confirmation message shown by the site")
        proof = d / "proof" / f"job-{a.id}.txt"
        proof.write_text(f"{now_iso()}\n{a.page_url or ''}\n\n{text}\n", encoding="utf-8")
        db.set_app(con, a.id, submitted_at=now_iso(), submitted_by="agent", confirm_text=text[:2000],
                   proof_path=str(proof))
        db.set_state(con, a.id, "submitted", "confirmed by the site")
        con.commit()
        guard.clear(d)
        out({"status": "submitted", "proof": str(proof)})

    elif a.action == "unconfirmed":
        _need_session(d, a.id)
        db.set_state(con, a.id, "verify", a.reason or "no confirmation page seen",
                     note="Submit was clicked but not confirmed. Check your email or the site. Never retried.")
        con.commit()
        guard.clear(d)
        out({"status": "verify"})

    elif a.action == "block":
        if job["state"] not in ("filling", "tailored"):
            raise JAError(f"job is in state {job['state']}")
        if not a.reason:
            raise JAError("--reason is required")
        s = guard.read(d)
        if s and s.get("ticket_expires"):
            db.set_state(con, a.id, "verify", "blocked after a submit ticket was issued: " + a.reason,
                         note="Submit may have been clicked. Check before doing anything. " + a.reason)
        else:
            db.set_state(con, a.id, "needs_you", a.reason, note=a.reason)
        con.commit()
        if s and s.get("type") == "apply" and s.get("job_id") == a.id:
            guard.clear(d)
        out({"status": db.get_job(con, a.id)["state"]})

    elif a.action == "answers":
        out([dict(r) for r in con.execute(
            "SELECT question, key, value, kind FROM answers_sent WHERE job_id=? ORDER BY id", (a.id,))])


# ---------------------------------------------------------------- queue, outcomes, report

def cmd_queue(a):
    con = db.connect()
    if a.action == "list":
        res = {}
        for st in ("needs_you", "ready_for_you", "verify"):
            rows = []
            for r in con.execute("SELECT * FROM jobs WHERE state=? ORDER BY score DESC", (st,)):
                app = db.get_app(con, r["id"])
                rows.append({**_job_brief(r), "cv": app["cv_path"] if app else None})
            res[st] = rows
        out(res)
        return
    job = db.get_job(con, a.id)
    if a.action == "confirm":
        if job["state"] not in ("ready_for_you", "needs_you", "verify"):
            raise JAError(f"job is in state {job['state']}")
        app = db.get_app(con, a.id, create=True)
        db.set_app(con, a.id, submitted_at=now_iso(), submitted_by="user",
                   mode=app["mode"] or "assisted")
        db.set_state(con, a.id, "submitted", "confirmed by the user", note=None)
    elif a.action == "skip":
        db.set_state(con, a.id, "skipped", a.reason or "skipped from queue",
                     skip_reason=a.reason or "skipped from queue", note=None)
    elif a.action == "wrong":
        db.set_app(con, a.id, wrong_answer=1)
        db.event(con, a.id, "wrong answer flagged", a.reason or "")
    con.commit()
    out(_job_brief(db.get_job(con, a.id)))


def cmd_outcome(a):
    con = db.connect()
    db.set_state(con, a.id, a.result, a.note or "")
    con.commit()
    out(_job_brief(db.get_job(con, a.id)))


def cmd_run(a):
    con = db.connect()
    if a.action == "start":
        s = guard.read(data_dir())
        if s and s["type"] == "apply":
            job = db.get_job(con, s["job_id"])
            if job["state"] == "filling":
                db.set_state(con, s["job_id"], "verify" if s.get("ticket_expires") else "needs_you",
                             "left open by an earlier run", note="An earlier run stopped part-way through this form.")
            guard.clear(data_dir())
        for r in con.execute("SELECT id FROM jobs WHERE state='filling'").fetchall():
            db.set_state(con, r["id"], "needs_you", "left open by an earlier run",
                         note="An earlier run stopped part-way through this form.")
        cur = con.execute("INSERT INTO runs(started_at) VALUES(?)", (now_iso(),))
        con.commit()
        out({"run": cur.lastrowid})
    else:
        guard.clear(data_dir())
        con.execute("UPDATE runs SET ended_at=? WHERE id=(SELECT MAX(id) FROM runs)", (now_iso(),))
        con.commit()
        out({"ended": True})


def cmd_report(a):
    cfg = config()
    con = db.connect()
    since = (now() - __import__("datetime").timedelta(days=a.days - 1)).date().isoformat()
    L = [f"# Job agent report, {since} to {today()}" if a.days > 1 else f"# Job agent report, {today()}", ""]

    def moved(to):
        return con.execute(
            "SELECT j.* FROM jobs j WHERE j.id IN (SELECT job_id FROM events WHERE ts>=? AND type LIKE ?) "
            "ORDER BY j.score DESC", (since, f"state:%->{to}")).fetchall()

    def table(rows, extra=None):
        if not rows:
            return ["None.", ""]
        t = ["| ID | Score | Company | Title | Location |" + (" Note |" if extra else ""),
             "|---|---|---|---|---|" + ("---|" if extra else "")]
        for r in rows:
            t.append(f"| {r['id']} | {r['score'] if r['score'] is not None else ''} | {r['company']} | "
                     f"{r['title']} | {r['location'] or ''} |" + (f" {extra(r) or ''} |" if extra else ""))
        return t + [""]

    sub = [r for r in moved("submitted") if r["state"] in ("submitted", "interview", "rejected", "no_reply", "offer")]
    L += [f"## Submitted ({len(sub)})"] + table(sub)
    for st, label in (("ready_for_you", "Ready for you to submit"), ("needs_you", "Needs you"),
                      ("verify", "Check these: submission not confirmed")):
        rows = con.execute("SELECT * FROM jobs WHERE state=? ORDER BY score DESC", (st,)).fetchall()
        L += [f"## {label} ({len(rows)})"] + table(rows, lambda r: (r["note"] or "") + " " + (r["url"] or ""))
    waiting = con.execute("SELECT * FROM jobs WHERE state IN ('matched','tailored') ORDER BY score DESC").fetchall()
    L += [f"## Good matches not yet processed ({len(waiting)})"] + table(waiting[:15])
    skipped = con.execute(
        "SELECT skip_reason, COUNT(*) n FROM jobs WHERE state='skipped' AND updated_at>=? "
        "GROUP BY skip_reason ORDER BY n DESC", (since,)).fetchall()
    grouped = {}
    for r in skipped:
        reason = r["skip_reason"] or "no reason"
        reason = re.sub(r"^score \d+ below (\d+)$", r"score below \1", reason)
        reason = re.sub(r"^score \d+: .*", "score lowered after review", reason)
        reason = re.sub(r"^asks for \d+\+ years$", "asks for more years than the limit", reason)
        reason = re.sub(r"\s*\(.*\)$", "", reason).strip()
        grouped[reason] = grouped.get(reason, 0) + r["n"]
    L += [f"## Skipped ({sum(grouped.values())})"]
    L += [f"- {n}: {reason}" for reason, n in sorted(grouped.items(), key=lambda x: -x[1])[:12]] or ["None."]
    L += ["", "## Results so far", "| Group | Submitted | Interview | Rejected | Offer |", "|---|---|---|---|---|"]
    for col, label in (("variant", "CV version"), ("lane", "Lane")):
        for r in con.execute(
                f"SELECT {col} g, SUM(state IN ('submitted','no_reply','interview','rejected','offer')) s, "
                f"SUM(state IN ('interview','offer')) i, SUM(state='rejected') rj, SUM(state='offer') o "
                f"FROM jobs GROUP BY {col} HAVING s>0"):
            L.append(f"| {label} {r['g']} | {r['s']} | {r['i']} | {r['rj']} | {r['o']} |")
    L += ["", f"Submit mode: {cfg['submit_mode']}. Daily cap: {cfg['daily_cap']}. "
              f"Prepared today: {_prepared_today(con)}."]
    text = "\n".join(L)
    path = data_dir() / "logs" / f"report-{today()}.md"
    path.write_text(text, encoding="utf-8")
    out(text + f"\n\nSaved to {path}")


# ---------------------------------------------------------------- parser

def build():
    p = argparse.ArgumentParser(prog="ja", description="Job application agent")
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init").set_defaults(fn=cmd_init)
    sp.add_parser("doctor").set_defaults(fn=cmd_doctor)

    c = sp.add_parser("config"); c.add_argument("action", choices=["get", "set"])
    c.add_argument("key", nargs="?"); c.add_argument("value", nargs="?"); c.set_defaults(fn=cmd_config)

    c = sp.add_parser("companies"); c.add_argument("action", choices=["list", "add", "remove", "probe"])
    c.add_argument("args", nargs="*"); c.set_defaults(fn=cmd_companies)

    c = sp.add_parser("fetch"); c.add_argument("--company"); c.set_defaults(fn=cmd_fetch)

    c = sp.add_parser("jobs")
    c.add_argument("action", choices=["add", "list", "show", "set-score", "set-url", "set-description", "skip"])
    c.add_argument("id", nargs="?", type=int); c.add_argument("score", nargs="?", type=int)
    c.add_argument("--company"); c.add_argument("--title"); c.add_argument("--url"); c.add_argument("--location")
    c.add_argument("--source"); c.add_argument("--description-file"); c.add_argument("--state")
    c.add_argument("--limit", type=int, default=50); c.add_argument("--reason"); c.add_argument("--full", action="store_true")
    c.set_defaults(fn=cmd_jobs)

    c = sp.add_parser("next"); c.add_argument("--exclude"); c.set_defaults(fn=cmd_next)

    c = sp.add_parser("cv"); c.add_argument("action", choices=["variants", "base", "check", "factcheck"])
    c.add_argument("id", nargs="?", type=int); c.add_argument("--variant")
    c.add_argument("--verdict", choices=["pass", "fail"]); c.add_argument("--report"); c.set_defaults(fn=cmd_cv)

    c = sp.add_parser("answers"); c.add_argument("action", choices=["list", "match", "set"])
    c.add_argument("key", nargs="?"); c.add_argument("text", nargs="?"); c.set_defaults(fn=cmd_answers)

    c = sp.add_parser("browse"); c.add_argument("action", choices=["begin", "end"])
    c.add_argument("purpose", nargs="?"); c.set_defaults(fn=cmd_browse)

    c = sp.add_parser("apply")
    c.add_argument("action", choices=["begin", "ask", "generated", "authorize", "handoff", "done",
                                      "unconfirmed", "block", "answers"])
    c.add_argument("id", type=int); c.add_argument("--q"); c.add_argument("--optional", action="store_true")
    c.add_argument("--text"); c.add_argument("--text-file"); c.add_argument("--confirm-text")
    c.add_argument("--page-url"); c.add_argument("--reason"); c.add_argument("--note"); c.set_defaults(fn=cmd_apply)

    c = sp.add_parser("queue"); c.add_argument("action", choices=["list", "confirm", "skip", "wrong"])
    c.add_argument("id", nargs="?", type=int); c.add_argument("--reason"); c.set_defaults(fn=cmd_queue)

    c = sp.add_parser("outcome"); c.add_argument("id", type=int)
    c.add_argument("result", choices=["interview", "rejected", "no_reply", "offer"]); c.add_argument("--note")
    c.set_defaults(fn=cmd_outcome)

    c = sp.add_parser("run"); c.add_argument("action", choices=["start", "end"]); c.set_defaults(fn=cmd_run)
    c = sp.add_parser("report"); c.add_argument("--days", type=int, default=1); c.set_defaults(fn=cmd_report)
    return p


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    args = build().parse_args(argv)
    if args.cmd == "answers" and args.action == "match" and args.key and not args.text:
        args.text = args.key
    for name in ("jobs", "cv", "queue"):
        if args.cmd == name and args.action not in ("add", "list", "variants") and args.id is None:
            print(f"error: {name} {args.action} needs a job id", file=sys.stderr)
            sys.exit(2)
    try:
        args.fn(args)
    except JAError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        sys.exit(e.code)
