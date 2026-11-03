#!/usr/bin/env python3
"""Build mcgale.dev. Python 3.9+, standard library only.

1. Rewrites the shared parts of every page IN PLACE (head meta, header,
   footer, crumbs, prev/next nav, project numbers, link rows), between
   <!-- build:NAME --> ... <!-- /build:NAME --> markers. Pages stay plain
   HTML that opens straight from disk.
2. Copies the public files to _site/ and writes sitemap.xml + robots.txt.
3. Prints every TODO block still on the site.

Usage:  python3 scripts/build.py [--check]
        --check: fail (exit 1) if any page was out of date instead of
        silently fixing it. CI uses this so the repo and the deploy match.
"""
import html
import os
import re
import shutil
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_site")

SITE_URL = "https://mcgale.dev"
NAME = "Chris McGale"

# ---- one place for every outbound link ------------------------------------
# None = not known yet: renders as a visible TODO and the build warns.
LINKS = {
    "github": "https://github.com/chrismcgale",
    "linkedin": None,  # TODO: paste your LinkedIn profile URL
    "youtube": "https://www.youtube.com/@tightlyCoupled",  # TODO: confirm handle
    "email": "mailto:chrismcgale@gmail.com",
}
CV_PATH = "assets/docs/chris-mcgale-cv.pdf"  # drop the PDF here

# ---- project order: drives numbers, crumbs, prev/next, sitemap -------------
PROJECTS = [
    ("rinnegan", "Rinnegan"),
    ("doppelgan", "Doppelgan"),
    ("pursuit-evasion", "BT defender/attacker sim"),
    ("submersivity", "Submersivity"),
    ("seven-inch-quad", "7-inch quad"),
    ("carpark", "CarPark"),
    ("drone-gate-navigation", "Gate navigation"),
    ("quadrotor-control", "Quadrotor control"),
    ("fixed-wing-uav", "Fixed-wing UAV"),
    ("multirotor-uav", "Multirotor UAV"),
    ("rook-flight-controller", "Rook"),
    ("kickbox-coach", "Kickbox coach"),
    ("openscribe", "OpenScribe"),
    ("air-quality-node", "AQI node"),
    ("voron-24", "Voron 2.4"),
]
NUM = {slug: f"{i + 1:02d}" for i, (slug, _) in enumerate(PROJECTS)}

ROOT_PAGES = ["index.html", "about.html", "404.html"]
REDIRECTS = {"projects/fmcw-radar.html": "projects/doppelgan.html"}
PUBLIC = ["index.html", "about.html", "404.html", "styles.css", "main.js",
          "projects", "assets"]

FONTS = ("https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600"
         "&family=JetBrains+Mono:wght@400;700;800&display=swap")

esc = lambda s: html.escape(s, quote=True)
changed, warnings = [], []


# ---- helpers ----------------------------------------------------------------

def region(doc, name, content, legacy=None, after=None, indent="  "):
    """Replace the marked region NAME. On first run, convert a legacy
    element (regex) into a marked region, or insert after a regex match."""
    start, end = f"<!-- build:{name} -->", f"<!-- /build:{name} -->"
    block = f"{start}\n{content}\n{indent}{end}"
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if pat.search(doc):
        return pat.sub(lambda m: block, doc, count=1)
    if legacy:
        m = re.search(legacy, doc, re.S)
        if m:
            return doc[:m.start()] + indent + block + doc[m.end():]
    if after:
        m = re.search(after, doc, re.S)
        if m:
            return doc[:m.end()] + "\n" + indent + block + doc[m.end():]
    raise SystemExit(f"build: cannot place region '{name}'")


def img_size(path):
    """(w, h) for PNG / JPEG / WebP, without Pillow."""
    with open(path, "rb") as f:
        head = f.read(64)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", head[16:24])
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            kind = head[12:16]
            if kind == b"VP8 ":
                w, h = struct.unpack("<HH", head[26:30])
                return w & 0x3FFF, h & 0x3FFF
            if kind == b"VP8L":
                b = head[21:25]
                w = 1 + (((b[1] & 0x3F) << 8) | b[0])
                h = 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
                return w, h
            if kind == b"VP8X":
                w = 1 + int.from_bytes(head[24:27], "little")
                h = 1 + int.from_bytes(head[27:30], "little")
                return w, h
        if head[:2] == b"\xff\xd8":
            f.seek(2)
            while True:
                marker = f.read(2)
                if len(marker) < 2 or marker[0] != 0xFF:
                    return None
                if marker[1] in (0xD8, 0x01) or 0xD0 <= marker[1] <= 0xD7:
                    continue
                (length,) = struct.unpack(">H", f.read(2))
                if marker[1] in (0xC0, 0xC1, 0xC2):
                    f.read(1)
                    h, w = struct.unpack(">HH", f.read(4))
                    return w, h
                f.seek(length - 2, 1)
    return None


def add_img_sizes(doc, page_dir):
    """Give every local <img> width/height so the layout doesn't shift."""
    def fix(m):
        tag = m.group(0)
        if " width=" in tag:
            return tag
        src = re.search(r'src="([^"]+)"', tag)
        if not src or src.group(1).startswith(("http", "data:")):
            return tag
        p = (os.path.join(ROOT, src.group(1).lstrip("/")) if src.group(1).startswith("/")
             else os.path.normpath(os.path.join(page_dir, src.group(1))))
        if not os.path.exists(p) or p.endswith(".svg"):
            return tag
        size = img_size(p)
        if not size:
            return tag
        extra = f' width="{size[0]}" height="{size[1]}"'
        if "decoding=" not in tag:
            extra += ' decoding="async"'
        return tag[:-1].rstrip("/").rstrip() + extra + ">"
    return re.sub(r"<img\b[^>]*>", fix, doc)


def link_html(key, label, cls=""):
    url = LINKS.get(key)
    if url:
        ext = "" if url.startswith("mailto:") else ' rel="me noopener"'
        return f'<a{cls} href="{esc(url)}"{ext}>{label}</a>'
    warnings.append(f"LINKS['{key}'] is not set: rendered as TODO")
    return f'<span class="todo-inline" title="TODO: add {label} URL">{label} (TODO)</span>'


def cv_html(prefix, label="cv"):
    if os.path.exists(os.path.join(ROOT, CV_PATH)):
        return f'<a href="{prefix}{CV_PATH}">{label}</a>'
    warnings.append(f"CV missing: add {CV_PATH}")
    return f'<span class="todo-inline" title="TODO: add {CV_PATH}">{label} (TODO)</span>'


# ---- chrome templates ---------------------------------------------------------

def head_html(title, desc, url, og_image, prefix, kind):
    t, d = esc(title), esc(desc)
    return f"""  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{t}</title>
  <meta name="description" content="{d}">
  <meta name="author" content="{NAME}">
  <link rel="canonical" href="{url}">
  <meta name="theme-color" content="#f3eee3">
  <meta property="og:type" content="{kind}">
  <meta property="og:site_name" content="mcgale.dev">
  <meta property="og:title" content="{t}">
  <meta property="og:description" content="{d}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{SITE_URL}/{og_image}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{t}">
  <meta name="twitter:description" content="{d}">
  <meta name="twitter:image" content="{SITE_URL}/{og_image}">
  <link rel="icon" type="image/svg+xml" href="{prefix}assets/favicon.svg">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="{FONTS.replace('&', '&amp;')}" media="print" onload="this.media='all'">
  <noscript><link rel="stylesheet" href="{FONTS.replace('&', '&amp;')}"></noscript>
  <link rel="stylesheet" href="{prefix}styles.css">
  <script src="{prefix}main.js"></script>"""


def header_html(prefix):
    return f"""  <a class="skip-link" href="#main">Skip to content</a>
  <header class="site-header">
    <a class="wordmark" href="{prefix}index.html">mcgale<span class="tld">.dev</span></a>
    <nav class="site-nav" aria-label="Main">
      <a href="{prefix}index.html#projects">projects</a>
      <a href="{prefix}about.html">about</a>
      {cv_html(prefix)}
      <button class="theme-toggle" type="button" aria-pressed="false" aria-label="Dark theme">[dark]</button>
    </nav>
  </header>"""


def links_row(prefix):
    items = [link_html("github", "GitHub"), link_html("linkedin", "LinkedIn"),
             cv_html(prefix, "CV (PDF)"), link_html("youtube", "YouTube: tightlyCoupled"),
             link_html("email", "Email")]
    lis = "\n".join(f"      <li>{i}</li>" for i in items)
    return f'  <ul class="link-row" aria-label="Links">\n{lis}\n  </ul>'


def footer_html(prefix):
    links = " ".join([link_html("github", "github"), link_html("linkedin", "linkedin"),
                      link_html("youtube", "youtube"), cv_html(prefix),
                      link_html("email", "email")])
    return f"""  <footer class="site-footer" id="contact">
    <span>© 2026 {NAME}</span>
    <span class="links">{links}</span>
  </footer>"""


def nav_html(slug):
    i = [s for s, _ in PROJECTS].index(slug)
    prev = (f'<a href="{PROJECTS[i - 1][0]}.html">← {NUM[PROJECTS[i - 1][0]]} · '
            f'{PROJECTS[i - 1][1]}</a>' if i > 0 else '<a href="../index.html#projects">← index</a>')
    nxt = (f'<a href="{PROJECTS[i + 1][0]}.html">{NUM[PROJECTS[i + 1][0]]} · '
           f'{PROJECTS[i + 1][1]} →</a>' if i + 1 < len(PROJECTS)
           else '<a href="../index.html#projects">index →</a>')
    return f'  <nav class="project-nav" aria-label="Projects">\n    {prev}\n    {nxt}\n  </nav>'


# ---- page processing ------------------------------------------------------------

def og_image_for(rel):
    slug = os.path.splitext(os.path.basename(rel))[0]
    cand = f"assets/og/{slug}.png"
    return cand if os.path.exists(os.path.join(ROOT, cand)) else "assets/og/home.png"


def process(rel):
    path = os.path.join(ROOT, rel)
    doc = open(path, encoding="utf-8").read()
    orig = doc
    is_project = rel.startswith("projects/")
    slug = os.path.splitext(os.path.basename(rel))[0]
    prefix = "/" if rel == "404.html" else ("../" if is_project else "")

    title = html.unescape(re.search(r"<title>(.*?)</title>", doc, re.S).group(1).strip())
    desc = html.unescape(re.search(r'<meta name="description" content="(.*?)">', doc, re.S).group(1))
    url = SITE_URL + "/" + ("" if rel == "index.html" else rel)

    # head: drop the old hand-written lines once, then keep a marked region
    head_legacy = r'  <(?:meta|title)\b.*?<script src="[^"]*main\.js"></script>'
    doc = region(doc, "head", head_html(title, desc, url, og_image_for(rel), prefix,
                                        "article" if is_project else "website"),
                 legacy=head_legacy)

    doc = region(doc, "header", header_html(prefix),
                 legacy=r'  <header class="site-header">.*?</header>', after=r'<div class="page">')
    doc = region(doc, "footer", footer_html(prefix),
                 legacy=r'  <footer class="site-footer".*?</footer>')
    if "<!-- build:links -->" in doc:
        doc = region(doc, "links", links_row(prefix))

    # one <main> landmark around the content, for the skip link
    if '<main id="main">' not in doc:
        doc = doc.replace("<!-- /build:header -->", '<!-- /build:header -->\n\n  <main id="main">', 1)
        doc = doc.replace("  <!-- build:footer -->", "  </main>\n\n  <!-- build:footer -->", 1)

    if is_project and slug in NUM:
        n = NUM[slug]
        doc = region(doc, "crumb",
                     f'  <p class="crumb"><a href="../index.html#projects">index</a> / {n}</p>',
                     legacy=r'  <p class="crumb">.*?</p>')
        doc = region(doc, "nav", nav_html(slug), legacy=r'  <nav class="project-nav">.*?</nav>')
        doc = re.sub(r'(<div class="project-head">\s*<span class="card-index">)\d\d( /)',
                     lambda m: m.group(1) + n + m.group(2), doc, count=1)

    # index cards: number follows the project order
    def renum(m):
        s = m.group(2)
        return m.group(1) + NUM.get(s, m.group(3)) + m.group(4)
    doc = re.sub(r'(href="(?:projects/)?([a-z0-9-]+)\.html">\s*(?:<div class="card-body">\s*)?'
                 r'<span class="card-index">)(\d\d)( /)', renum, doc)
    # inline "project NN" links in prose
    doc = re.sub(r'(<a href="(?:\.\./projects/|projects/)?([a-z0-9-]+)\.html">project )(\d\d)(</a>)',
                 renum, doc)

    doc = add_img_sizes(doc, os.path.dirname(path))

    if doc != orig:
        changed.append(rel)
        if "--check" not in sys.argv:
            open(path, "w", encoding="utf-8").write(doc)
    return doc


def todo_report(rel, doc):
    items = []
    for m in re.finditer(r'<div class="todo-block"[^>]*>(.*?)</div>', doc, re.S):
        items.append(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip())
    for m in re.finditer(r'<span class="todo-desc">(.*?)</span>', doc, re.S):
        items.append("[figure] " + re.sub(r"\s+", " ", html.unescape(m.group(1))).strip())
    return items


def main():
    pages = ROOT_PAGES + [f"projects/{s}.html" for s, _ in PROJECTS]
    for p in pages:
        if not os.path.exists(os.path.join(ROOT, p)):
            raise SystemExit(f"build: missing page {p}")
    docs = {p: process(p) for p in pages}

    # orphan pages under projects/ that are not in PROJECTS or REDIRECTS
    for f in sorted(os.listdir(os.path.join(ROOT, "projects"))):
        rel = f"projects/{f}"
        if f.endswith(".html") and rel not in docs and rel not in REDIRECTS:
            warnings.append(f"{rel} is not in PROJECTS: it gets no nav and no number")

    # ---- _site ----
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    for item in PUBLIC:
        src = os.path.join(ROOT, item)
        dst = os.path.join(OUT, item)
        if os.path.isdir(src):
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    urls = [SITE_URL + "/"] + [f"{SITE_URL}/{p}" for p in pages if p not in ("index.html", "404.html")]
    with open(os.path.join(OUT, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        f.writelines(f"  <url><loc>{u}</loc></url>\n" for u in urls)
        f.write("</urlset>\n")
    with open(os.path.join(OUT, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")

    # ---- report ----
    total = 0
    print("TODO blocks still on the site:")
    for p in pages:
        items = todo_report(p, docs[p])
        total += len(items)
        for it in items:
            print(f"  {p}: {it[:110]}")
    print(f"  ({total} total)")
    for w in sorted(set(warnings)):
        print("warning:", w)
    if changed:
        verb = "out of date" if "--check" in sys.argv else "updated"
        print(f"{verb}: {', '.join(changed)}")
    print(f"built {len(pages)} pages -> {os.path.relpath(OUT, ROOT)}/")
    if changed and "--check" in sys.argv:
        print("run python3 scripts/build.py and commit the result")
        sys.exit(1)


if __name__ == "__main__":
    main()
