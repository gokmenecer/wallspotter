"""Real-visitor numbers from Cloudflare Web Analytics (RUM) for the weekly check.
Needs the CF_API_TOKEN secret (a token with only "Account Analytics: Read").
Leaves out visits referred by Facebook, the Meta link-preview bot (reported as Chrome 139) and a page crawler
(is_crawler); each is reported as its own excluded_* number.
Usage: python3 scripts/cf_stats.py [--days 7]  -> prints this period and the one before it.
       python3 scripts/cf_stats.py --trending data/trending.json [--days 14]  -> most-visited wallpaper pages
       for the home page "Trending" strip (build.py reads the file; it is not committed)."""
import json
import os
import sys
import urllib.request
from collections import Counter
from datetime import date, timedelta

ACCOUNT = "0f50f173ccf1c14c45d074fd7478479a"
SITE = "9b41bdbed9364fc58063af40495b389f"
API = "https://api.cloudflare.com/client/v4/graphql"

Q = """query($a: String!, $f: AccountRumPageloadEventsAdaptiveGroupsFilter_InputObject!) {
  viewer { accounts(filter: {accountTag: $a}) {
    rumPageloadEventsAdaptiveGroups(limit: 5000, filter: $f) {
      count sum { visits } dimensions { date refererHost userAgentBrowser %s countryName requestPath }
    } } } }"""


def gql(query, variables):
    req = urllib.request.Request(API, json.dumps({"query": query, "variables": variables}).encode(),
                                 {"Authorization": "Bearer " + os.environ["CF_API_TOKEN"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch(start, end):
    f = {"siteTag": SITE, "date_geq": start.isoformat(), "date_leq": end.isoformat()}
    for extra in ("browserVersion bot", ""):  # fall back if the version dimension is not offered
        res = gql(Q % extra, {"a": ACCOUNT, "f": f})
        if not res.get("errors"):
            return res["data"]["viewer"]["accounts"][0]["rumPageloadEventsAdaptiveGroups"], bool(extra)
        err = res["errors"]
    sys.exit("Cloudflare API error: " + json.dumps(err)[:500])


def is_crawler(d):
    """The crawler seen since Dec 2026: no referrer, unknown browser or Chrome 99, one page per visit, mostly China."""
    ver = str(d.get("browserVersion") or "").split(".")[0]
    return not d.get("refererHost") and ((d.get("userAgentBrowser") or "Unknown") == "Unknown" or ver == "99")


def summarise(rows, has_version):
    real, bots, fb, crawler, crawler_countries = [], 0, 0, 0, Counter()
    for r in rows:
        d = r["dimensions"]
        v = r["sum"]["visits"]
        if "facebook" in (d.get("refererHost") or "").lower():
            fb += v
            continue
        ver = str(d.get("browserVersion") or "")
        if has_version and (d.get("bot") or (d.get("userAgentBrowser", "").lower().startswith("chrome")
                                             and ver.split(".")[0] == "139")):
            bots += v
            continue
        if has_version and is_crawler(d):
            crawler += v
            crawler_countries[d.get("countryName") or "?"] += v
            continue
        real.append(r)
    visits = sum(r["sum"]["visits"] for r in real)
    views = sum(r["count"] for r in real)
    src, country, page, day = Counter(), Counter(), Counter(), Counter()
    for r in real:
        d, v = r["dimensions"], r["sum"]["visits"]
        src[d.get("refererHost") or "(direct)"] += v
        country[d.get("countryName") or "?"] += v
        page[d.get("requestPath") or "?"] += r["count"]
        day[d["date"]] += v
    return {"visits": visits, "pageviews": views, "excluded_facebook": fb, "excluded_meta_bot": bots,
            "excluded_crawler": crawler, "excluded_crawler_countries": crawler_countries.most_common(5),
            "bot_filter": has_version, "sources": src.most_common(8), "countries": country.most_common(8),
            "pages": page.most_common(10), "days": sorted(day.items())}


def trending(out_path, days):
    """Visits per page over the last `days` days, real visitors only. Besides the filters above it also leaves out
    the crawler described in is_crawler."""
    end = date.today()
    rows, has_version = fetch(end - timedelta(days=days), end)
    hits = Counter()
    for r in rows:
        d = r["dimensions"]
        ref = (d.get("refererHost") or "").lower()
        br, ver = d.get("userAgentBrowser") or "", str(d.get("browserVersion") or "").split(".")[0]
        if "facebook" in ref or d.get("bot") or (br.lower().startswith("chrome") and ver == "139"):
            continue
        if has_version and is_crawler(d):
            continue
        path = d.get("requestPath") or ""
        if path.count("/") == 2 and len(path) > 2:  # "/<slug>/"
            hits[path.strip("/")] += r["sum"]["visits"]
    data = {"updated": end.isoformat(), "days": days, "pages": hits.most_common(60)}
    with open(out_path, "w") as f:
        json.dump(data, f, indent=0)
    print(f"trending: {len(hits)} pages -> {out_path}")


def main():
    if "--trending" in sys.argv:
        days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 14
        trending(sys.argv[sys.argv.index("--trending") + 1], days)
        return
    if "--schema" in sys.argv:  # list the dimension names Cloudflare offers for this dataset
        res = gql('{ __type(name: "AccountRumPageloadEventsAdaptiveGroupsDimensions") { fields { name } } }', {})
        print(json.dumps(res)[:3000])
        return
    days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 7
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)
    out = {}
    for name, (a, b) in {"this_period": (start, end), "previous_period": (prev_start, prev_end)}.items():
        rows, has_version = fetch(a, b)
        out[name] = {"from": a.isoformat(), "to": b.isoformat(), **summarise(rows, has_version)}
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
