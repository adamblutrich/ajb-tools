#!/usr/bin/env python3
"""Rebuild README.md and data/tools.json from the public AJB Systems sitemap.

Only pages not already in data/tools.json are fetched, so nightly runs are cheap.
Standard library only.
"""
import html, json, os, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

SITE = "https://ajbsystems.co"
SKIP = {"index", "what-is-ajb", "privacy", "terms"}
DATA = "data/tools.json"
UA = {"User-Agent": "ajb-tools-catalog/1.0 (+https://github.com/adamblutrich/ajb-tools)"}

CATEGORIES = [
    ("Money and business", r"budget|loan|mortgage|invoice|tax|tip|bill|salary|pay|interest|compound|profit|breakeven|discount|cost|price|currency|invest|rent|freelance|savings|debt|card|gift|fee"),
    ("Health and fitness", r"bmi|calorie|water|sleep|heart|run|pace|workout|macro|protein|steps|weight|fitness|health|blink|posture"),
    ("Math and units", r"percent|fraction|ratio|gcd|lcm|average|area|circle|volume|convert|unit|number|prime|math|angle|triangle|scientific|random|dice|coin"),
    ("Writing and text", r"word|text|essay|case|cite|citation|grammar|readab|character|slug|lorem|caesar|format|diff|sort|reverse|palindrome|anagram"),
    ("Developer tools", r"json|csv|base64|hash|regex|uuid|url|html|css|color|colour|contrast|hex|password|bytes?|binary|timestamp|cron|encode|decode|markdown"),
    ("Time and dates", r"date|time|clock|age|deadline|countdown|timer|calendar|zone|schedule|golden|commute|pomodoro"),
    ("Home and travel", r"fuel|gas|electric|bulb|compost|paint|concrete|cabin|airport|trip|travel|garden|energy|recipe|cook|coffee|frozen|laundry|cleanup"),
    ("Study and learning", r"gpa|grade|course|flash|quiz|capitals|element|study|exam|final|book|read|learn"),
]

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()

def fetch(slug):
    try:
        page = get(f"{SITE}/{slug}.html")
    except Exception as e:
        print("skip", slug, e, file=sys.stderr)
        return None
    t = re.search(r"<title>(.*?)</title>", page, re.S)
    d = re.search(r'<meta name="description" content="(.*?)"', page, re.S)
    name = clean(t.group(1)).split(" | ")[0] if t else slug
    return {"slug": slug, "name": name, "description": clean(d.group(1)) if d else ""}

def category(t):
    text = f'{t["slug"]} {t["name"]} {t["description"]}'.lower()
    for name, pat in CATEGORIES:
        if re.search(pat, text):
            return name
    return "Other"

def featured():
    out = []
    try:
        txt = get(f"{SITE}/llms.txt")
        sec = txt.split("## AJB Systems products", 1)[1].split("\n## ", 1)[0]
        for line in sec.splitlines():
            m = re.match(r"- ([A-Za-z][\w &-]*?)(?: \([^)]*\))?: (.+?) (https://\S+)$", line.strip())
            if m and not m.group(1)[0].isdigit():
                out.append((m.group(1), m.group(2).rstrip("."), m.group(3)))
    except Exception as e:
        print("featured fallback", e, file=sys.stderr)
    return out

def main():
    known = {}
    first_run = not os.path.exists(DATA)
    if os.path.exists(DATA):
        known = {t["slug"]: t for t in json.load(open(DATA))["tools"]}
    sm = get(f"{SITE}/sitemap.xml")
    slugs = [m for m in re.findall(r"<loc>https://ajbsystems\.co/([a-z0-9-]+)\.html</loc>", sm) if m not in SKIP]
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    new = [s for s in slugs if s not in known]
    with ThreadPoolExecutor(8) as ex:
        for t in ex.map(fetch, new):
            if t:
                t["added"] = today if first_run is False else "initial"
                known[t["slug"]] = t
    tools = [known[s] for s in slugs if s in known]
    for t in tools:
        t["category"] = category(t)
    os.makedirs("data", exist_ok=True)
    json.dump({"updated": today, "count": len(tools), "tools": tools}, open(DATA, "w"), indent=1)

    groups = {}
    for t in tools:
        groups.setdefault(t["category"], []).append(t)
    tdash = today.replace("-", "--")
    L = ["# AJB Systems tools", "",
         f"![Free tools](https://img.shields.io/badge/free%20tools-{len(tools)}-111827) ![Price](https://img.shields.io/badge/price-free-16a34a) ![Accounts](https://img.shields.io/badge/accounts-none-2563eb) ![Updated](https://img.shields.io/badge/updated-{tdash}-6b7280)", "",
         "A catalog of the free apps, tools and calculators published by [AJB Systems](https://ajbsystems.co/), founded by Adam Blutrich.",
         "Everything is free to use. This page is rebuilt automatically from the public [sitemap](https://ajbsystems.co/sitemap.xml) every night, so new products appear here without manual edits.", ""]
    f = featured()
    if f:
        L += ["## Products", ""] + [f"- **[{n}]({u})**: {d}" for n, d, u in f] + [""]
    L += [f"## All tools ({len(tools)})", "", "| Category | Tools |", "|---|---|"]
    for c in sorted(groups, key=lambda c: (c == "Other", -len(groups[c]), c)):
        L.append(f"| [{c}](#{re.sub(r'[^a-z0-9]+', '-', c.lower()).strip('-')}) | {len(groups[c])} |")
    L += ["", "Categories are grouped automatically by keyword.", ""]
    top = sorted(groups, key=lambda c: (c == "Other", -len(groups[c])))[:3]
    recent = [t for t in tools if t.get("added") not in (None, "initial")][-10:]
    if recent:
        L += ["## Recently added", ""] + [f"- [{t['name']}]({SITE}/{t['slug']}.html) ({t['added']})" for t in reversed(recent)] + [""]
    for c in sorted(groups, key=lambda c: (c == "Other", -len(groups[c]), c)):
        L += [f"## {c}", "", f"<details><summary>Show all {len(groups[c])} tools</summary>", ""]
        for t in sorted(groups[c], key=lambda t: t["name"].lower()):
            d = f": {t['description']}" if t["description"] else ""
            L.append(f"- [{t['name']}]({SITE}/{t['slug']}.html){d}")
        L += ["", "</details>", ""]
    L += ["---", f"Last updated {today}. Website: https://ajbsystems.co/ . Machine-readable list: [data/tools.json](data/tools.json)."]
    open("README.md", "w").write("\n".join(L) + "\n")
    print(f"{len(tools)} tools, {len(new)} new")

if __name__ == "__main__":
    main()
