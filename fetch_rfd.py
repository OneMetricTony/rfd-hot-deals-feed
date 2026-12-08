#!/usr/bin/env python3
"""Mirror the RedFlagDeals Hot Deals Atom feed to rfd.json (stdlib only)."""
import html, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

FEED = "https://forums.redflagdeals.com/feed/forum/9"
SOURCE = "https://forums.redflagdeals.com/hot-deals-f9/"
OUT = "rfd.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
NS = {"a": "http://www.w3.org/2005/Atom"}
KEEP_DAYS, CAP = 7, 500


def text(el, path):
    e = el.find(path, NS)
    return (e.text or "").strip() if e is not None and e.text else ""


def plain(s):
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= 300 else s[:297].rstrip() + "..."


def parse_title(t):
    retailer = price = None
    m = re.match(r"^\s*\[([^\]]+)\]\s*(.*)$", t)
    rest = t
    if m:
        retailer, rest = m.group(1).strip(), m.group(2)
    p = re.search(r"\$\s?\d[\d,]*(?:\.\d{1,2})?", rest)
    if p:
        price = p.group(0).replace(" ", "")
    return retailer, price


def to_utc(s):
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:
        return None


def main():
    req = urllib.request.Request(FEED, headers={"User-Agent": UA, "Accept": "application/atom+xml,*/*"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    root = ET.fromstring(data)
    new = []
    for e in root.findall("a:entry", NS):
        title = text(e, "a:title")
        link_el = e.find("a:link[@href]", NS)
        link = link_el.get("href") if link_el is not None else text(e, "a:id")
        if not title or not link:
            continue
        retailer, price = parse_title(title)
        pub = to_utc(text(e, "a:published") or text(e, "a:updated"))
        upd = to_utc(text(e, "a:updated"))
        summ = text(e, "a:summary") or text(e, "a:content")
        new.append({
            "title": title, "link": link,
            "author": text(e, "a:author/a:name"),
            "published": pub.isoformat() if pub else "",
            "updated": upd.isoformat() if upd else "",
            "summary": plain(summ),
            "retailer": retailer, "price": price,
        })
    if not new:
        print("0 entries; not overwriting", file=sys.stderr)
        return 1
    merged = {}
    try:
        with open(OUT, encoding="utf-8") as f:
            for it in json.load(f).get("items", []):
                merged[it["link"]] = it
    except (FileNotFoundError, ValueError):
        pass
    for it in new:
        merged[it["link"]] = it
    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat()
    items = [i for i in merged.values() if (i.get("published") or "9") >= cutoff]
    items.sort(key=lambda i: i.get("published") or "", reverse=True)
    items = items[:CAP]
    out = {"pulled": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": SOURCE, "items": items}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"wrote {len(items)} items ({len(new)} fetched)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as ex:
        print(f"fetch failed: {ex}", file=sys.stderr)
        sys.exit(1)
