#!/usr/bin/env python3
"""Check every internal link in _site/: files must exist, #anchors must
resolve to an id on the target page. External URLs are listed, and only
fetched with --external (the build sandbox may have no network).

Usage:  python3 scripts/linkcheck.py [--external]
"""
import os
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_site")
ATTRS = {"a": "href", "link": "href", "img": "src", "video": "src", "source": "src",
         "script": "src", "iframe": "src"}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and "name" in a:
            self.ids.add(a["name"])
        want = ATTRS.get(tag)
        if want and a.get(want):
            self.links.append((self.getpos()[0], a[want]))
        if tag == "video" and a.get("poster"):
            self.links.append((self.getpos()[0], a["poster"]))


def parse(path, cache={}):
    if path not in cache:
        p = Page()
        p.feed(open(path, encoding="utf-8").read())
        cache[path] = p
    return cache[path]


def main():
    errors, external, checked = [], set(), 0
    for dirpath, _, files in os.walk(ROOT):
        for f in files:
            if not f.endswith(".html"):
                continue
            page = os.path.join(dirpath, f)
            rel_page = os.path.relpath(page, ROOT)
            for line, url in parse(page).links:
                if url.startswith(("http://", "https://", "//")):
                    external.add(url)
                    continue
                if url.startswith(("mailto:", "tel:", "data:", "javascript:")):
                    continue
                checked += 1
                parts = urllib.parse.urlsplit(url)
                target = page
                if parts.path:
                    base = ROOT if parts.path.startswith("/") else dirpath
                    target = os.path.normpath(os.path.join(base, urllib.parse.unquote(parts.path).lstrip("/")))
                    if os.path.isdir(target):
                        target = os.path.join(target, "index.html")
                    if not os.path.exists(target):
                        errors.append(f"{rel_page}:{line}: missing {url}")
                        continue
                if parts.fragment and target.endswith(".html"):
                    if parts.fragment not in parse(target).ids:
                        errors.append(f"{rel_page}:{line}: no #{parts.fragment} in {url or rel_page}")

    print(f"checked {checked} internal links, {len(external)} external URLs")
    if "--external" in sys.argv:
        for url in sorted(external):
            try:
                req = urllib.request.Request(url, method="GET", headers={"User-Agent": "linkcheck"})
                code = urllib.request.urlopen(req, timeout=15).status
            except Exception as e:  # noqa: BLE001 - report any failure
                code = getattr(e, "code", type(e).__name__)
            flag = "" if code == 200 else "  <-- check"
            print(f"  {code} {url}{flag}")
    else:
        for url in sorted(external):
            print(f"  (not fetched) {url}")
    for e in errors:
        print("ERROR", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
