"""Hard filters and the 0-100 match score. Deterministic, so every skip has a logged reason."""
import re

from .common import norm, norm_company

INDIA_PLACES = [
    "india", "bengaluru", "bangalore", "pune", "mumbai", "navi mumbai", "thane", "delhi", "new delhi",
    "ncr", "gurgaon", "gurugram", "noida", "hyderabad", "chennai", "kolkata", "ahmedabad", "jaipur",
    "kochi", "cochin", "trivandrum", "thiruvananthapuram", "coimbatore", "indore", "chandigarh",
    "mohali", "nagpur", "vadodara", "bhubaneswar", "lucknow", "mysore", "mysuru", "gandhinagar",
]
FOREIGN_MARKERS = [
    "united states", "usa", "u s ", "us remote", "remote us", "canada", "united kingdom", " uk",
    "london", "europe", "emea", "germany", "france", "ireland", "netherlands", "poland", "spain",
    "israel", "australia", "singapore", "japan", "brazil", "mexico", "latam", "americas", "dubai",
    "uae", "philippines", "new york", "san francisco", "california", "texas", "toronto",
]


def title_relevant(title, cfg):
    t = " " + norm(title) + " "
    return any(" " + norm(k) + " " in t or norm(k) in t for k in cfg["title_keywords"])


def title_skip_word(title, cfg):
    t = " " + norm(title) + " "
    for w in cfg["title_skip_words"]:
        if " " + norm(w) + " " in t:
            return w
    return None


def is_blocked_company(company, cfg):
    c = norm_company(company)
    full = norm(company)
    for b in cfg["blocked_companies"]:
        nb = norm(b)
        if nb and (nb in c or nb in full):
            return b
    return None


def location_class(location, cfg):
    """india | remote | foreign | unknown"""
    loc = " " + norm(location) + " "
    if not loc.strip():
        return "unknown"
    if any(" " + p + " " in loc for p in INDIA_PLACES):
        return "india"
    foreign = any(m.strip() and (" " + m.strip() + " ") in loc for m in FOREIGN_MARKERS)
    if "remote" in loc or "anywhere" in loc or "work from home" in loc:
        return "foreign" if foreign else "remote"
    return "foreign" if foreign else "unknown"


_YEARS = re.compile(
    r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|–|—|to)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)"
    r"|(\d{1,2})\s*(?:\+|plus)?\s*(?:years?|yrs?)", re.I)


def required_years(text):
    """Largest 'minimum years' stated near the word experience. None if not stated."""
    mins = []
    for m in _YEARS.finditer(text or ""):
        lo = int(m.group(1) or m.group(3))
        if lo > 15:
            continue
        window = text[max(0, m.start() - 90): m.end() + 90].lower()
        if "experience" in window or "exp." in window or "hands-on" in window:
            mins.append(lo)
    return max(mins) if mins else None


def mandatory_cert(text, cfg):
    """Returns (cert, 'required'|'mentioned') for the strongest hit, else (None, None)."""
    low = (text or "").lower()
    best = (None, None)
    for cert in cfg["certs_not_held"]:
        for m in re.finditer(r"\b" + re.escape(cert.lower()) + r"\b", low):
            window = low[max(0, m.start() - 110): m.end() + 110]
            soft = re.search(r"prefer|plus|nice to have|good to have|desir|advantage|bonus|or equivalent|"
                             r"such as|like |e\.g|optional|added", window)
            hard = re.search(r"mandatory|must have|must hold|must possess|is required|are required|"
                             r"required certification|compulsory|essential", window)
            if hard and not soft:
                return cert, "required"
            best = (cert, "mentioned")
    return best


_LPA = re.compile(r"(\d{1,3}(?:\.\d)?)\s*(?:-|–|to)\s*(\d{1,3}(?:\.\d)?)\s*(?:lpa|lakhs?|lacs?|l\b)"
                  r"|(?:upto|up to|max(?:imum)?)\s*(?:₹|inr|rs\.?)?\s*(\d{1,3}(?:\.\d)?)\s*(?:lpa|lakhs?|lacs?)"
                  r"|(\d{1,3}(?:\.\d)?)\s*(?:lpa|lakhs? per annum|lacs? per annum)", re.I)


def salary_max_lpa(text):
    m = _LPA.search(text or "")
    if not m:
        return None
    for g in (2, 3, 4):
        if m.group(g):
            return float(m.group(g))
    return None


def pick_variant(title):
    t = norm(title)
    if re.search(r"forensic|dfir|incident response", t):
        return "D"
    if re.search(r"red team|adversary|offensive", t):
        return "C"
    if re.search(r"application security|appsec|product security|secure code|devsecops", t):
        return "B"
    return "A"


def evaluate(job, cfg):
    """Returns dict: decision ('skip'|'match'|'below'), reason, score, detail, variant."""
    title, desc = job["title"] or "", job["description"] or ""
    text = title + "\n" + desc
    low = text.lower()

    b = is_blocked_company(job["company"], cfg)
    if b:
        return _skip(f"blocked company ({b})")
    w = title_skip_word(title, cfg) or title_skip_word(job["location"] or "", cfg)
    if w:
        return _skip(f"title or location contains '{w}'")
    if not title_relevant(title, cfg):
        return _skip("title not in target list")
    loc = location_class(job["location"], cfg)
    if loc == "foreign" and not cfg["locations"].get("allow_foreign", False):
        return _skip(f"location outside India ({job['location']})")
    yrs = required_years(desc)
    if yrs is not None and yrs > cfg["experience"]["max_required_years"]:
        return _skip(f"asks for {yrs}+ years")
    cert, strength = mandatory_cert(desc, cfg)
    if strength == "required":
        return _skip(f"{cert.upper()} is mandatory")
    smax = salary_max_lpa(desc)
    if smax is not None and smax < cfg["salary"]["min_lpa"]:
        return _skip(f"pay tops out at {smax:g} LPA")

    detail = {}
    # 1. Title and duties, 30
    t = norm(title)
    if re.search(r"penetration|pentest|pen test|vapt|ethical hack|vulnerability assessment", t):
        pts = 30
    elif re.search(r"application security|appsec|product security|offensive|security consultant|"
                   r"security test", t):
        pts = 26
    elif re.search(r"red team|adversary", t):
        pts = 20
    elif re.search(r"forensic|dfir", t):
        pts = 18
    else:
        duty = len(re.findall(r"penetration test|pentest|vapt|vulnerability assessment|burp|owasp", low))
        pts = 12 + min(10, duty * 3)
    detail["title"] = pts

    # 2. Skills held at professional level, 30
    hits = sorted({s for s in cfg["professional_skills"] if re.search(r"\b" + re.escape(s.lower()) + r"\b", low)})
    gaps = sorted({s for s in cfg["skill_gaps"] if re.search(r"\b" + re.escape(s.lower()) + r"\b", low)})
    if not desc.strip():
        sk = 15
    else:
        sk = round(30 * min(1.0, len(hits) / 6)) - min(8, 2 * len(gaps))
    detail["skills"] = max(0, sk)
    detail["skill_hits"], detail["skill_gaps"] = hits, gaps

    # 3. Experience, 20
    if yrs is None:
        ex = 14
    elif yrs <= 1:
        ex = 20
    elif yrs == 2:
        ex = 14
    else:
        ex = 8
    detail["experience"], detail["years_asked"] = ex, yrs

    # 4. Location, 10
    detail["location"] = {"india": 10, "remote": 8, "foreign": 4}.get(loc, 5)
    # 5. Salary, 10 (listed and too low was already skipped)
    detail["salary"] = 10
    penalty = 5 if strength == "mentioned" else 0
    detail["cert_penalty"] = penalty

    score = detail["title"] + detail["skills"] + ex + detail["location"] + detail["salary"] - penalty
    score = max(0, min(100, score))
    decision = "match" if score >= cfg["min_score"] else "below"
    reason = "" if decision == "match" else f"score {score} below {cfg['min_score']}"
    return {"decision": decision, "reason": reason, "score": score, "detail": detail,
            "variant": pick_variant(title)}


def _skip(reason):
    return {"decision": "skip", "reason": reason, "score": None, "detail": {}, "variant": None}
