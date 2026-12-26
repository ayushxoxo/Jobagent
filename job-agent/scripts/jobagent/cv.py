"""CV engine: base specs, mechanical fact check against the master CV, HTML and PDF export.

A tailored CV is a *spec*: a selection of master-CV bullets, each with optional rewording.
Names, employers, job titles, dates, education and certifications are never in the spec.
The renderer copies them from the master CV, so the tailor cannot change them.
"""
import hashlib
import html
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

from .common import PLUGIN_ROOT, JAError

INFLATION = [
    "led", "lead", "leading", "managed", "headed", "spearheaded", "architected", "owned", "expert",
    "senior", "principal", "mastery", "extensive", "award", "awarded", "certified", "published",
    "discovered cve", "cve", "zero-day", "bug bounty", "clients", "client", "fortune", "enterprise-wide",
    "production", "mentored", "trained",
]


def _bullets_index(master):
    """bullet id -> (section, parent id, text)"""
    idx = {}
    for e in master["experience"]:
        for b in e["bullets"]:
            idx[b["id"]] = ("experience", e["id"], b["text"])
    for b in master["lab"]["bullets"]:
        idx[b["id"]] = ("lab", "lab", b["text"])
    for p in master["projects"]:
        for b in p["bullets"]:
            idx[b["id"]] = ("projects", p["id"], b["text"])
    return idx


def vocabulary(master):
    """All skill terms, lower-case -> evidence level."""
    vocab = {}
    for g in master["skills"]:
        for item in g["items"]:
            vocab[item.lower()] = g.get("level", "general")
    for term, level in master.get("extra_terms", {}).items():
        vocab[term.lower()] = level
    return vocab


def _terms_in(text, vocab):
    low = text.lower()
    found = set()
    for term in vocab:
        if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", low):
            found.add(term)
    return found


def _numbers(text):
    return set(re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?", text))


def _inflation(text):
    low = text.lower()
    return {w for w in INFLATION if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low)}


def _content_words(text):
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())}


def base_spec(master, variant):
    v = master["variants"].get(variant)
    if not v:
        raise JAError(f"Unknown CV variant '{variant}'. Use one of {sorted(master['variants'])}")
    idx = _bullets_index(master)

    def bl(ids):
        return [{"src": i, "text": idx[i][2]} for i in ids]

    return {
        "variant": variant,
        "headline": v["headline"],
        "summary": v["summary"],
        "order": v["order"],
        "experience": [{"id": eid, "bullets": bl(ids)} for eid, ids in v["experience"].items()],
        "lab": bl(v.get("lab", [])),
        "projects": [{"id": pid, "bullets": bl(ids)} for pid, ids in v.get("projects", {}).items()],
        "skills": [{"group": g, "items": list(next(s["items"] for s in master["skills"] if s["group"] == g))}
                   for g in v["skill_groups"]],
        "include_training": v.get("include_training", True),
    }


def verify(spec, master):
    """Mechanical fact check. Returns (errors, warnings). Any error blocks the CV."""
    errors, warnings = [], []
    idx = _bullets_index(master)
    vocab = vocabulary(master)
    lab_terms = {t for t, lvl in vocab.items() if lvl == "lab"}

    if spec.get("headline") not in master["headlines"]:
        errors.append(f"headline is not one of the approved headlines: {spec.get('headline')!r}")

    def check_bullet(b, section, parent):
        src = b.get("src")
        if src not in idx:
            errors.append(f"bullet has unknown source id {src!r}")
            return
        s_section, s_parent, s_text = idx[src]
        if (s_section, s_parent) != (section, parent):
            errors.append(f"bullet {src} belongs to {s_section}/{s_parent}, but is placed under "
                          f"{section}/{parent}")
        text = b.get("text", "")
        if not text.strip():
            errors.append(f"bullet {src} is empty")
        extra_n = _numbers(text) - _numbers(s_text)
        if extra_n:
            errors.append(f"bullet {src} adds numbers not in the master CV: {sorted(extra_n)}")
        extra_t = _terms_in(text, vocab) - _terms_in(s_text, vocab)
        if extra_t:
            errors.append(f"bullet {src} adds skills that its master bullet does not mention: "
                          f"{sorted(extra_t)}")
        extra_i = _inflation(text) - _inflation(s_text)
        if extra_i:
            errors.append(f"bullet {src} adds inflated wording: {sorted(extra_i)}")
        tw, sw = _content_words(text), _content_words(s_text)
        if tw and len(tw & sw) / len(tw) < 0.45:
            warnings.append(f"bullet {src} shares few words with its master bullet. Check the meaning.")
        if len(text) > 260:
            warnings.append(f"bullet {src} is long ({len(text)} characters)")

    exp_ids = {e["id"] for e in master["experience"]}
    seen = set()
    for e in spec.get("experience", []):
        if e["id"] not in exp_ids:
            errors.append(f"unknown experience id {e['id']!r}")
            continue
        if e["id"] in seen:
            errors.append(f"experience {e['id']} appears twice")
        seen.add(e["id"])
        if not e.get("bullets"):
            errors.append(f"experience {e['id']} has no bullets")
        for b in e.get("bullets", []):
            check_bullet(b, "experience", e["id"])
    for eid in master.get("required_experience", []):
        if eid not in seen:
            errors.append(f"experience {eid} must stay on the CV (removing it would hide work history)")
    for b in spec.get("lab", []):
        check_bullet(b, "lab", "lab")
    proj_ids = {p["id"] for p in master["projects"]}
    for p in spec.get("projects", []):
        if p["id"] not in proj_ids:
            errors.append(f"unknown project id {p['id']!r}")
            continue
        for b in p.get("bullets", []):
            check_bullet(b, "projects", p["id"])

    groups = {g["group"]: {i.lower() for i in g["items"]} for g in master["skills"]}
    for g in spec.get("skills", []):
        if g["group"] not in groups:
            errors.append(f"unknown skill group {g['group']!r}")
            continue
        bad = [i for i in g["items"] if i.lower() not in groups[g["group"]]]
        if bad:
            errors.append(f"skills not in master group '{g['group']}': {bad}")

    summary = spec.get("summary", "")
    allowed_n = set(master.get("summary_numbers", []))
    extra_n = _numbers(summary) - allowed_n
    if extra_n:
        errors.append(f"summary uses numbers that are not approved: {sorted(extra_n)}")
    if _inflation(summary) - _inflation(" ".join(master.get("summary_allowed_words", []))):
        errors.append(f"summary uses inflated wording: {sorted(_inflation(summary))}")
    for sentence in re.split(r"(?<=[.!?])\s+", summary):
        lt = _terms_in(sentence, {t: 1 for t in lab_terms})
        if lt and not re.search(r"\blabs?\b|self-hosted|home lab", sentence.lower()):
            errors.append(f"summary mentions lab-only skills {sorted(lt)} without saying they are lab work")
    if len(summary) > 620:
        warnings.append(f"summary is long ({len(summary)} characters)")

    known_sections = {"experience", "lab", "projects", "skills", "certifications", "education"}
    order = spec.get("order", [])
    if set(order) - known_sections:
        errors.append(f"unknown sections in order: {sorted(set(order) - known_sections)}")
    for must in ("experience", "skills", "education"):
        if must not in order:
            errors.append(f"section '{must}' is missing from order")
    return errors, warnings


def _e(s):
    return html.escape(s or "")


def render_html(spec, master):
    c = master["contact"]
    exp = {e["id"]: e for e in master["experience"]}
    proj = {p["id"]: p for p in master["projects"]}

    def ul(bullets):
        return "<ul>" + "".join(f"<li>{_e(b['text'])}</li>" for b in bullets) + "</ul>"

    sec = {}
    parts = []
    for e in spec.get("experience", []):
        m = exp[e["id"]]
        roles = m.get("roles") or [{"title": m["title"], "start": m["start"], "end": m["end"]}]
        rows = "".join(
            f"<div class='row'><span class='role'>{_e(r['title'])}</span>"
            f"<span class='date'>{_e(r['start'])} – {_e(r['end'])}</span></div>" for r in roles)
        parts.append(
            f"<div class='item'>{rows}"
            f"<div class='org'>{_e(m['company'])}{(' – ' + _e(m['location'])) if m.get('location') else ''}</div>"
            f"{ul(e['bullets'])}</div>")
    sec["experience"] = ("Experience", "".join(parts))
    if spec.get("lab"):
        sec["lab"] = (master["lab"]["title"], ul(spec["lab"]))
    if spec.get("projects"):
        sec["projects"] = ("Projects", "".join(
            f"<div class='item'><div class='role'>{_e(proj[p['id']]['name'])}</div>{ul(p['bullets'])}</div>"
            for p in spec["projects"]))
    if spec.get("skills"):
        sec["skills"] = ("Technical Skills", "".join(
            f"<p class='skill'><b>{_e(g['group'])}:</b> {_e(', '.join(g['items']))}</p>"
            for g in spec["skills"] if g["items"]))
    certs = "".join(
        f"<p class='skill'><b>{_e(x['name'])}</b> – {_e(x['issuer'])}, {_e(x['date'])}"
        f"{(' (' + _e(x['detail']) + ')') if x.get('detail') else ''}</p>"
        for x in master["certifications"])
    if spec.get("include_training", True) and master.get("training"):
        certs += ("<p class='skill'><b>Training:</b> "
                  + _e("; ".join(t["name"] for t in master["training"])) + "</p>")
    sec["certifications"] = ("Certifications and Training", certs)
    sec["education"] = ("Education", "".join(
        f"<div class='item'><div class='row'><span class='role'>{_e(x['school'])}</span>"
        f"<span class='date'>{_e(x.get('date', ''))}</span></div>"
        f"<div class='org'>{_e(x['detail'])}</div></div>" for x in master["education"]))

    body = "".join(f"<h2>{_e(sec[k][0])}</h2>{sec[k][1]}" for k in spec["order"] if k in sec)
    contact = " | ".join(_e(x) for x in [c.get("location"), c["email"], c["phone"]] if x)
    links = " | ".join(f"<a href='https://{_e(u)}'>{_e(u)}</a>"
                       for u in [c.get("linkedin"), c.get("github"), c.get("portfolio")] if u)
    tpl = (PLUGIN_ROOT / "templates" / "cv.html").read_text(encoding="utf-8")
    return (tpl.replace("{{NAME}}", _e(c["name"])).replace("{{HEADLINE}}", _e(spec["headline"]))
            .replace("{{CONTACT}}", contact).replace("{{LINKS}}", links)
            .replace("{{SUMMARY}}", _e(spec["summary"])).replace("{{BODY}}", body))


def find_browser(cfg=None):
    cands = []
    if cfg and cfg.get("pdf_browser"):
        cands.append(cfg["pdf_browser"])
    pf, pf86 = os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get(
        "ProgramFiles(x86)", r"C:\Program Files (x86)")
    cands += [
        rf"{pf}\Google\Chrome\Application\chrome.exe", rf"{pf86}\Google\Chrome\Application\chrome.exe",
        rf"{pf86}\Microsoft\Edge\Application\msedge.exe", rf"{pf}\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        w = shutil.which(name)
        if w:
            cands.append(w)
    for c in cands:
        if c and pathlib.Path(c).exists():
            return c
    raise JAError("No Chrome or Edge found for PDF export. Set 'pdf_browser' in config.json.")


def html_to_pdf(html_path, pdf_path, cfg=None):
    browser = find_browser(cfg)
    html_path, pdf_path = pathlib.Path(html_path).resolve(), pathlib.Path(pdf_path).resolve()
    if pdf_path.exists():
        pdf_path.unlink()
    profile = tempfile.mkdtemp(prefix="ja-pdf-")
    try:
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
               f"--user-data-dir={profile}", f"--print-to-pdf={pdf_path}", html_path.as_uri()]
        subprocess.run(cmd, capture_output=True, timeout=90)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if not pdf_path.exists() or pdf_path.stat().st_size < 1000:
        raise JAError(f"PDF export failed using {browser}")
    return pdf_path


def pdf_pages(pdf_path):
    data = pathlib.Path(pdf_path).read_bytes()
    n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))
    if n == 0:
        m = re.findall(rb"/Count\s+(\d+)", data)
        n = max((int(x) for x in m), default=0)
    return n


def sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
