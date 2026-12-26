"""Job sources: public hiring-system feeds. No login, no scraping of logged-in pages."""
import datetime
import html
import json
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser

UA = "Mozilla/5.0 (compatible; job-feed-reader/1.0)"


def http_json(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


class _Text(HTMLParser):
    BLOCK = {"p", "br", "li", "div", "h1", "h2", "h3", "h4", "h5", "ul", "ol", "tr"}

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def html_to_text(s):
    if not s:
        return ""
    s = html.unescape(s) if "&lt;" in s else s
    p = _Text()
    try:
        p.feed(s)
        text = "".join(p.parts)
    except Exception:
        text = re.sub(r"<[^>]+>", " ", s)
    text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def _iso(v):
    if not v:
        return None
    if isinstance(v, (int, float)):
        return datetime.datetime.fromtimestamp(v / 1000).isoformat(timespec="seconds")
    return str(v)[:19]


def fetch_greenhouse(token):
    data = http_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true")
    for j in data.get("jobs", []):
        yield {
            "source_id": str(j.get("id")),
            "title": j.get("title", ""),
            "location": (j.get("location") or {}).get("name", ""),
            "url": j.get("absolute_url", ""),
            "apply_url": j.get("absolute_url", ""),
            "description": html_to_text(j.get("content", "")),
            "posted_at": _iso(j.get("first_published") or j.get("updated_at")),
        }


def fetch_lever(token):
    data = http_json(f"https://api.lever.co/v0/postings/{token}?mode=json")
    for j in data:
        cats = j.get("categories") or {}
        desc = [j.get("descriptionPlain") or html_to_text(j.get("description", ""))]
        for lst in j.get("lists") or []:
            desc.append(lst.get("text", ""))
            desc.append(html_to_text(lst.get("content", "")))
        desc.append(j.get("additionalPlain") or "")
        loc = cats.get("location", "") or ""
        if j.get("workplaceType") == "remote" and "remote" not in loc.lower():
            loc = (loc + " (Remote)").strip()
        yield {
            "source_id": str(j.get("id")),
            "title": j.get("text", ""),
            "location": loc,
            "url": j.get("hostedUrl", ""),
            "apply_url": j.get("applyUrl") or j.get("hostedUrl", ""),
            "description": "\n".join(d for d in desc if d),
            "posted_at": _iso(j.get("createdAt")),
        }


def fetch_ashby(token):
    data = http_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true")
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""]
        locs += [s.get("location", "") for s in j.get("secondaryLocations") or []]
        loc = "; ".join(x for x in locs if x)
        if j.get("isRemote") and "remote" not in loc.lower():
            loc = (loc + " (Remote)").strip()
        comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
        desc = j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", ""))
        yield {
            "source_id": str(j.get("id")),
            "title": j.get("title", ""),
            "location": loc,
            "url": j.get("jobUrl", ""),
            "apply_url": j.get("applyUrl") or j.get("jobUrl", ""),
            "description": desc + (f"\nCompensation: {comp}" if comp else ""),
            "posted_at": _iso(j.get("publishedAt")),
        }


def fetch_smartrecruiters(token, title_ok=None):
    """Descriptions need one extra request each, so only fetch them for relevant titles."""
    offset = 0
    while True:
        data = http_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings"
                         f"?limit=100&offset={offset}")
        items = data.get("content", [])
        for j in items:
            loc = j.get("location") or {}
            loc_s = ", ".join(x for x in [loc.get("city"), loc.get("region"),
                                          (loc.get("country") or "").upper()] if x)
            if loc.get("remote"):
                loc_s += " (Remote)"
            title = j.get("name", "")
            desc = ""
            if title_ok is None or title_ok(title):
                try:
                    d = http_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings/{j['id']}")
                    secs = ((d.get("jobAd") or {}).get("sections") or {})
                    desc = "\n".join(html_to_text((secs.get(k) or {}).get("text", ""))
                                     for k in ("jobDescription", "qualifications", "additionalInformation"))
                except Exception:
                    desc = ""
            url = f"https://jobs.smartrecruiters.com/{token}/{j.get('id')}"
            yield {
                "source_id": str(j.get("id")), "title": title, "location": loc_s,
                "url": url, "apply_url": url, "description": desc,
                "posted_at": _iso(j.get("releasedDate")),
            }
        offset += len(items)
        if not items or offset >= data.get("totalFound", 0):
            break


FETCHERS = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "smartrecruiters": fetch_smartrecruiters,
}

# Hosts where the application form is a public hiring-system page (Auto lane).
ATS_HOSTS = {
    "greenhouse": ["greenhouse.io"],
    "lever": ["lever.co"],
    "ashby": ["ashbyhq.com"],
    "smartrecruiters": ["smartrecruiters.com"],
    "workable": ["workable.com"],
    "workday": ["myworkdayjobs.com", "myworkdaysite.com"],
    "darwinbox": ["darwinbox.in", "darwinbox.com"],
    "keka": ["keka.com"],
    "zohorecruit": ["zohorecruit.com", "zohorecruit.in"],
    "freshteam": ["freshteam.com"],
}


def ats_of_url(url):
    from .common import host_matches, host_of
    h = host_of(url)
    for ats, domains in ATS_HOSTS.items():
        if host_matches(h, domains):
            return ats
    return None


def probe(token):
    """Try a board token on each feed. Returns [(ats, job_count)]."""
    found = []
    for ats, fn in FETCHERS.items():
        try:
            if ats == "smartrecruiters":
                d = http_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings?limit=1")
                n = d.get("totalFound", 0)
            else:
                n = sum(1 for _ in fn(token))
            if n:
                found.append((ats, n))
        except (urllib.error.URLError, ValueError, TimeoutError, OSError):
            continue
    return found
