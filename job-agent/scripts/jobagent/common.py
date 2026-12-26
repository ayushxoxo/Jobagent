"""Shared helpers: data folder lookup, config, time, text normalising."""
import datetime
import json
import os
import pathlib
import re
import sys

PLUGIN_ROOT = pathlib.Path(__file__).resolve().parents[2]
DATA_DIR_NAME = "job-agent-data"


class JAError(Exception):
    """An expected failure. `code` becomes the process exit code."""

    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


def find_data_dir(start=None):
    """JOB_AGENT_DATA, else ./job-agent-data in `start` or up to 3 parents. None if absent."""
    env = os.environ.get("JOB_AGENT_DATA")
    if env:
        p = pathlib.Path(env)
        return p if p.is_dir() else None
    cur = pathlib.Path(start) if start else pathlib.Path.cwd()
    for p in [cur, *list(cur.parents)[:3]]:
        cand = p / DATA_DIR_NAME
        if cand.is_dir():
            return cand
    return None


def data_dir():
    d = find_data_dir()
    if d is None:
        raise JAError(
            f"No '{DATA_DIR_NAME}' folder found here. Run `ja.py init` in your job-search folder "
            "or set JOB_AGENT_DATA.")
    return d


def load_json(path, default=None):
    path = pathlib.Path(path)
    if not path.exists():
        if default is not None:
            return default
        raise JAError(f"Missing file: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def config():
    return load_json(data_dir() / "config.json")


def now():
    return datetime.datetime.now().replace(microsecond=0)


def now_iso():
    return now().isoformat()


def today():
    return datetime.date.today().isoformat()


def parse_iso(s):
    return datetime.datetime.fromisoformat(s)


_SUFFIXES = {
    "inc", "ltd", "pvt", "private", "limited", "llc", "llp", "corp", "corporation", "co",
    "company", "india", "technologies", "technology", "solutions", "services", "software",
    "systems", "group", "global", "the", "gmbh", "plc",
}


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower())).strip()


def norm_company(s):
    words = [w for w in norm(s).split() if w not in _SUFFIXES]
    return " ".join(words) or norm(s)


def host_of(url):
    m = re.match(r"^[a-z][a-z0-9+.-]*://([^/?#:]+)", (url or "").strip().lower())
    return m.group(1) if m else ""


def host_matches(host, domains):
    host = (host or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def clean_url(url):
    """Drop tracking parameters and fragments so the same posting gives the same URL."""
    url = (url or "").strip()
    url = url.split("#", 1)[0]
    if "?" not in url:
        return url.rstrip("/")
    base, q = url.split("?", 1)
    keep = [kv for kv in q.split("&")
            if kv and not re.match(r"(utm_|trk|ref|refid|src|source|gh_src|lever-source|trackingid|"
                                   r"position|pagenum|ebp|recommendedflavor|sk|from|tk|vjk$)",
                                   kv.lower()) or kv.lower().startswith(("gh_jid", "jk=", "currentjobid"))]
    return base.rstrip("/") + ("?" + "&".join(keep) if keep else "")


def out(obj):
    """Print JSON for the calling skill."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if isinstance(obj, str):
        print(obj)
    else:
        print(json.dumps(obj, indent=2, ensure_ascii=False))
