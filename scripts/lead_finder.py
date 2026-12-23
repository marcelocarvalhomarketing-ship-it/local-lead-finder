#!/usr/bin/env python3
"""Local business lead lists for the US. Standard library only. Each person uses their own accounts.

check                          what is connected on this computer (never shows keys)
plan   --job DIR               how many cities and what it will cost (free)
search --job DIR --max-usd X   Google Maps search through DataForSEO (PAID)
emails --job DIR               reads the websites and finds e-mail, Facebook and Instagram (free)
verify --job DIR [--yes]       verifies e-mails with DeBounce (without --yes it only shows the cost)
import-checks --job DIR CSV    results from another verifier (columns email,result)
build  --job DIR               filterable page (list.html) and CSV files
"""
import argparse, base64, csv, datetime, json, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
USD_PER_CITY_TERM = 0.002
SAFE = "Safe to Send"
UA = {"User-Agent": "Mozilla/5.0 (local-lead-finder)"}
DEFAULTS = {"niche": "", "terms": ["house painters"], "states": [], "cities": [], "min_population": 10000, "max_cities": 0,
            "min_reviews": 15, "max_reviews": 150, "min_rating": 4.0, "name_must_match": "", "exclude_words": [], "drop_leaders": True}
NOT_A_SITE = ("facebook.com", "instagram.com", "yelp.com", "google.com", "sites.google.com", "wixsite.com", "business.site", "linktr.ee", "nextdoor.com", "angi.com", "thumbtack.com")
LEGAL = re.compile(r"(?:^|[\s,.\-]+)(l\.?\s?l\.?\s?c|l\.?l\.?p|p\.?l\.?l\.?c|inc(?:orporated)?|corp(?:oration)?|co|ltd|company)\b[\s.,]*$", re.I)
MIDDLE = re.compile(r"[\s,]+(?:l\.?l\.?c|inc|corp)\b\.?(?=[\s,])", re.I)


def die(msg):
    sys.exit("ERROR: " + msg)


def read_env(path):
    out = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip().removeprefix("export ")
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip("\"'")
    return out


def secret(name, job=None):
    home = Path.home() / ".config"
    files = [home / "dataforseo.env", home / "instantly.env"] + ([Path(job) / ".env"] if job else []) + [Path(".env")]
    if os.environ.get(name):
        return os.environ[name]
    for f in files:
        if read_env(f).get(name):
            return read_env(f)[name]
    key = home / "debounce" / "api-key"
    return key.read_text().strip() if name == "DEBOUNCE_API_KEY" and key.is_file() else ""


def load(job, name, empty):
    p = Path(job) / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else empty


def save(job, name, data):
    p = Path(job) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def config(job):
    if not (Path(job) / "job.json").exists():
        die(f"Missing {job}/job.json")
    return {**DEFAULTS, **load(job, "job.json", {})}


def cities(cfg):
    with open(HERE / "assets" / "us-cities.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    states = {s.upper() for s in cfg["states"]}
    wanted = {c.lower() for c in cfg["cities"]}
    out = [r for r in rows if (not states or r["state"] in states) and int(r["population"]) >= cfg["min_population"]
           and (not wanted or r["city"].lower() in wanted)]
    if not states and not wanted:
        die("Set states or cities in job.json.")
    return out[: cfg["max_cities"]] if cfg["max_cities"] else out


def pending(job, cfg):
    done = set(load(job, "searched.json", []))
    return [(c, term) for c in cities(cfg) for term in cfg["terms"] if f"{c['state']}|{c['city']}|{term}" not in done]


def cmd_check(args):
    print("Local notes (references/local.md):", "yes" if (HERE / "references" / "local.md").exists() else "no")
    print("DataForSEO (search):", "connected" if secret("DATAFORSEO_LOGIN", args.job) and secret("DATAFORSEO_PASSWORD", args.job) else "not connected")
    for label, name in (("DeBounce", "DEBOUNCE_API_KEY"), ("MillionVerifier", "MILLIONVERIFIER_API_KEY"), ("ZeroBounce", "ZEROBOUNCE_API_KEY"), ("Instantly", "INSTANTLY_API_KEY")):
        print(f"{label}:", "connected" if secret(name, args.job) else "not connected")


def cmd_plan(args):
    cfg = config(args.job)
    todo = pending(args.job, cfg)
    print(json.dumps({"cities": len(cities(cfg)), "searches_left": len(todo), "cost_usd": round(len(todo) * USD_PER_CITY_TERM, 2)}))


def parse_maps(response):
    """Google Maps items in a DataForSEO response."""
    for task in response.get("tasks") or []:
        for result in task.get("result") or []:
            for i in result.get("items") or []:
                if i.get("type") != "maps_search" or not i.get("title"):
                    continue
                rating, info = i.get("rating") or {}, i.get("address_info") or {}
                yield {"cid": str(i.get("cid") or ""), "name": i["title"], "website": i.get("url") or "", "phone": i.get("phone") or "",
                       "category": i.get("category") or "", "rating": rating.get("value"), "reviews": rating.get("votes_count") or 0,
                       "city": info.get("city") or "", "rank": i.get("rank_group") or 999}


def merge(found, items, state, city):
    for b in items:
        key = b["cid"] or f"{b['name']}|{b['phone']}"
        row = found.setdefault(key, {**b, "state": state, "top_in": [], "emails": [], "facebook": "", "instagram": "", "read": False})
        if b["rank"] <= 5 and city not in row["top_in"]:
            row["top_in"].append(city)


def cmd_search(args):
    cfg = config(args.job)
    login, password = secret("DATAFORSEO_LOGIN", args.job), secret("DATAFORSEO_PASSWORD", args.job)
    if not (login and password):
        die("DataForSEO is not connected: put DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD in ~/.config/dataforseo.env")
    todo = pending(args.job, cfg)
    cost = len(todo) * USD_PER_CITY_TERM
    if cost > args.max_usd + 1e-9:
        die(f"The search costs US$ {cost:.2f} and the approved cap is US$ {args.max_usd:.2f}.")
    auth = "Basic " + base64.b64encode(f"{login}:{password}".encode()).decode()
    found, done = load(args.job, "businesses.json", {}), load(args.job, "searched.json", [])
    for n, (c, term) in enumerate(todo, 1):
        body = [{"keyword": term, "language_code": "en", "device": "desktop", "depth": 100, "search_places": False,
                 "location_coordinate": f"{float(c['lat']):.6f},{float(c['lng']):.6f},12z"}]
        req = urllib.request.Request("https://api.dataforseo.com/v3/serp/google/maps/live/advanced", data=json.dumps(body).encode(),
                                     headers={"Authorization": auth, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                got = json.load(r)
        except Exception as e:  # no retry: we cannot know whether it was charged
            print(f"stopped at {c['city']}, {c['state']}: {type(e).__name__}. Run again to continue.")
            break
        if got.get("status_code") != 20000 or got.get("tasks_error"):
            print(f"stopped: DataForSEO returned an error at {c['city']}, {c['state']}.")
            break
        merge(found, parse_maps(got), c["state"], c["city"])
        done.append(f"{c['state']}|{c['city']}|{term}")
        save(args.job, "businesses.json", found)
        save(args.job, "searched.json", done)
        if n % 25 == 0:
            print(f"{n} of {len(todo)}", flush=True)
    print(f"{len(found)} businesses saved.")


def clean_name(name):
    """The name as people say it: no LLC, Inc, Co, Corp, Company or slogan."""
    out = re.split(r"\s*\|\s*", (name or "").strip())[0]
    head = re.split(r"\s+[-–—]\s+", out)[0]
    out = head if len(head.split()) >= 2 else out
    m = MIDDLE.search(out)
    if m:
        out = out[: m.start()] if len(out[: m.start()].split()) >= 2 else out[: m.start()] + out[m.end():]
    while True:
        m = LEGAL.search(out)
        if not m:
            break
        rest = re.sub(r"(?:\s+(?:&|and|\+))?[\s,.\-]*$", "", out[: m.start()], flags=re.I)
        if not rest or (m[1].lower() == "company" and len(rest.split()) < 2):
            break
        out = rest
    out = out.strip(" ,;:-")
    if (out.isupper() and len(out.split()) > 1) or out.islower():
        out = " ".join(w.upper() if len(w) <= 2 and w.lower() not in ("a", "an", "of", "on", "in", "at", "by", "to", "my", "so") else w.capitalize() for w in out.split())
    return out


def qualified(b, cfg):
    text = f"{b['name']} {b['category']}"
    if cfg["name_must_match"] and not re.search(cfg["name_must_match"], text, re.I):
        return False
    always = json.loads((HERE / "assets" / "franchises.json").read_text(encoding="utf-8"))
    if any(re.search(w, b["name"], re.I) for w in always + cfg["exclude_words"]):
        return False
    if cfg["drop_leaders"] and len(b["top_in"]) >= 3:
        return False
    return cfg["min_reviews"] <= (b["reviews"] or 0) <= (cfg["max_reviews"] or 10**9) and (b["rating"] or 0) >= cfg["min_rating"]


def own_site(url):
    host = urllib.parse.urlsplit(url or "").netloc.lower().removeprefix("www.")
    return bool(host) and not any(host == d or host.endswith("." + d) for d in NOT_A_SITE)


def extract(html):
    """E-mails, Facebook and Instagram found on the page. Nothing is guessed or made up."""
    emails = []
    for e in re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", urllib.parse.unquote(html)):
        e = e.lower().strip(".")
        if not re.search(r"\.(png|jpe?g|gif|webp|svg|js|css)$", e) and not re.search(r"sentry|wixpress|example\.|domain\.com|yourname|@2x", e) and e not in emails:
            emails.append(e)
    fb = re.search(r"https?://(?:www\.|m\.)?facebook\.com/(?!sharer|tr\b|plugins|share)[A-Za-z0-9.\-_/?=]{3,80}", html)
    ig = re.search(r"https?://(?:www\.)?instagram\.com/(?!p/|reel)[A-Za-z0-9._]{2,30}", html)
    return emails[:5], fb[0] if fb else "", ig[0] if ig else ""


def fetch(url):
    if not url.lower().startswith(("http://", "https://")):
        return ""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
            return r.read(1_500_000).decode("utf-8", "ignore")
    except Exception:
        return ""


def read_site(b):
    url = b["website"]
    if not own_site(url):
        if "facebook.com" in url:
            b["facebook"] = url
        if "instagram.com" in url:
            b["instagram"] = url
    else:
        base = f"{urllib.parse.urlsplit(url).scheme}://{urllib.parse.urlsplit(url).netloc}"
        for page in (url, base + "/contact", base + "/contact-us", base + "/about"):
            emails, fb, ig = extract(fetch(page))
            b["emails"] += [e for e in emails if e not in b["emails"]]
            b["facebook"], b["instagram"] = b["facebook"] or fb, b["instagram"] or ig
            if b["emails"]:
                break
    b["read"] = True
    return b


def cmd_emails(args):
    cfg = config(args.job)
    found = load(args.job, "businesses.json", {})
    todo = [k for k, b in found.items() if not b["read"] and qualified(b, cfg)]
    with ThreadPoolExecutor(12) as pool:
        for n, _ in enumerate(pool.map(read_site, [found[k] for k in todo]), 1):
            if n % 100 == 0 or n == len(todo):
                save(args.job, "businesses.json", found)
                print(f"{n} of {len(todo)}", flush=True)
    save(args.job, "businesses.json", found)
    print(f"{sum(bool(b['emails']) for b in found.values() if qualified(b, cfg))} qualifying businesses have an e-mail.")


def best_email(b):
    host = urllib.parse.urlsplit(b["website"] or "").netloc.lower().removeprefix("www.")
    own = [e for e in b["emails"] if host and e.endswith("@" + host)]
    return (own or b["emails"] or [""])[0]


def rows(job):
    cfg = config(job)
    checks = load(job, "checks.json", {})
    out, seen = [], set()
    for b in load(job, "businesses.json", {}).values():
        if not qualified(b, cfg):
            continue
        email = best_email(b)
        if email and email in seen:
            continue
        seen.add(email)
        out.append({"email": email, "name": clean_name(b["name"]), "phone": b["phone"], "website": b["website"], "city": b["city"], "state": b["state"],
                    "reviews": b["reviews"], "rating": b["rating"], "google": f"https://maps.google.com/?cid={b['cid']}" if b["cid"] else "",
                    "instagram": b["instagram"], "facebook": b["facebook"], "check": checks.get(email, ""), "has_site": own_site(b["website"])})
    return out


def cmd_verify(args):
    checks = load(args.job, "checks.json", {})
    todo = sorted({r["email"] for r in rows(args.job) if r["email"] and r["email"] not in checks})
    key = secret("DEBOUNCE_API_KEY", args.job)
    print(f"{len(todo)} e-mails to verify = about {len(todo)} credits.")
    if not args.yes:
        return
    if not key:
        die("DeBounce is not connected: save the key in ~/.config/debounce/api-key")
    for n, email in enumerate(todo, 1):
        url = "https://api.debounce.io/v1/?" + urllib.parse.urlencode({"api": key, "email": email})
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                checks[email] = json.load(r)["debounce"]["result"]
        except Exception as e:  # the URL carries the key: never print the full error
            print(f"stopped at number {n}: {type(e).__name__}. Run again to continue.")
            break
        save(args.job, "checks.json", checks)
        if n % 50 == 0:
            print(f"{n} of {len(todo)}", flush=True)
    print(f"{sum(v == SAFE for v in checks.values())} safe.")


def cmd_import_checks(args):
    checks = load(args.job, "checks.json", {})
    with open(args.csv, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            result = (r.get("result") or "").strip()
            if r.get("email") and result:
                checks[r["email"].strip().lower()] = SAFE if result.lower() in ("safe to send", "valid", "ok", "deliverable") else result
    save(args.job, "checks.json", checks)
    print(f"{len(checks)} results saved.")


HEAD = ["email", "first_name", "company_name", "phone", "website", "city", "state", "google_reviews", "google_rating", "google_profile", "instagram", "facebook", "debounce", "has_website"]


def line(r):
    return [r["email"], "there", r["name"], r["phone"], r["website"], r["city"], r["state"], r["reviews"], r["rating"], r["google"], r["instagram"], r["facebook"],
            r["check"] or ("Not verified" if r["email"] else "No email"), "Yes" if r["has_site"] else "No"]


def cmd_build(args):
    data = rows(args.job)
    job = Path(args.job)
    for name, part in (("instantly.csv", [r for r in data if r["email"] and r["check"] == SAFE]),
                       ("other-channels.csv", [r for r in data if not (r["email"] and r["check"] == SAFE)])):
        with open(job / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(HEAD)
            w.writerows([["'" + v if isinstance(v, str) and v[:1] in ("=", "@") else v for v in line(r)] for r in part])
        print(f"{name}: {len(part)}")
    cfg = config(args.job)
    save(args.job, "leads.json", {"niche": cfg["niche"] or cfg["terms"][0], "created": datetime.date.today().isoformat(), "rows": data})
    page = (HERE / "assets" / "page.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    (job / "list.html").write_text(page.replace("/*DATA*/[]", payload), encoding="utf-8")
    print(f"list.html: {len(data)} businesses")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("check", cmd_check), ("plan", cmd_plan), ("search", cmd_search), ("emails", cmd_emails), ("verify", cmd_verify), ("import-checks", cmd_import_checks), ("build", cmd_build)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        p.add_argument("--job", required=name != "check")
        if name == "search":
            p.add_argument("--max-usd", type=float, required=True)
        if name == "verify":
            p.add_argument("--yes", action="store_true")
        if name == "import-checks":
            p.add_argument("csv")
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
