"""Publish the public pages from XENCSJ/portfolio at the account root.
Run in a clean directory: python3 build.py SOURCE OUTPUT
"""
from pathlib import Path
import json, re, shutil, sys
from xml.etree import ElementTree as ET

src, out = map(Path, sys.argv[1:])
out.mkdir(parents=True, exist_ok=False)
origin = "https://xencsj.github.io"
prefix = origin + "/portfolio/"
places = {
    "sunsun-store":"sunsun", "shibuya-cpla":"cpla",
    "shibuya-aonodokutsu-2026":"aonodokutsu", "shintoyosu-christmas-2026":"toyosu-xmas",
    "cinnamoroll-park":"cinnamoroll", "ikebukuro-kabeuranai":"ikebukuro",
    "shibuya-kabeuranai":"shibuya", "japa-valley-tokyo":"japa-valley",
    "moominvalley":"moomin", "snoopy-museum":"snoopy", "studio-tour-tokyo":"studio-tour",
    "sugar-rush-sweet-rescue":"sugar-rush", "tokyo-yomiuri-aquarium":"yomiuri",
    "ukiyoe-ginza":"ukiyoe", "tim-burton":"burton",
}
def slug(name):
    if name.startswith("places-"):
        key = name[7:]
        return places.get(key, key)
    return re.sub(r"^news-(\d+)$", r"news\1", name)

# Resolve Jekyll aliases and retain source names as backwards-compatible routes.
routes, pages = {}, {}
def register(key, target):
    assert re.fullmatch("[a-z0-9-]*", key), key
    assert key not in routes or routes[key] == target, key
    routes[key] = target
for loc in ET.parse(src / "sitemap.xml").findall(".//{*}loc"):
    assert loc.text.startswith(prefix), loc.text
    old = loc.text[len(prefix):].removesuffix(".html")
    target = slug(old)
    name = old or "index"
    data = (src / (name + ".html")).read_text()
    include = re.search(r"{%\s*include_relative ([a-z0-9-]+)\.html\s*%}", data)
    if include:
        name = include[1]
        data = (src / (name + ".html")).read_text()
    assert target not in pages and "<!doctype html" in data.lower(), target
    pages[target] = data
    for key in (name, old, target):
        register(key, target)
assert {"", "profile", "news", "anime", "books", "places", "quiz", "sunsun"} <= pages.keys()
assert len(pages) >= 47
(out / "routes.json").write_text(json.dumps(routes, indent=2) + "\n")

# Only rewrite URLs belonging to this site. Keep filenames used as data keys intact.
urlpaths = re.compile(r'(https://xencsj\.github\.io/|(?<=["\x27])\./|(?<=["\x27])/)([a-z0-9-]+)\.html(?=[?\x23"\x27<\s]|$)')
def convert(text):
    text = text.replace(prefix, origin + "/")
    text = re.sub(r'(["\x27])/portfolio/', r'\1/', text)
    return urlpaths.sub(lambda m: m[1] + routes[m[2]] if m[2] in routes else m[0], text)

for target, html in pages.items():
    canonical = origin + "/" + target
    html = convert(html)
    if target == "quiz" and 'property="og:url"' not in html:
        # This standalone page has no shared metadata template.
        title = re.search(r"<title>(.*?)</title>", html)[1]
        info = {"@context":"https://schema.org", "@type":"WebPage",
                "name":title, "url":canonical, "inLanguage":"ja"}
        html = html.replace("</title>", '</title>\n<meta property="og:type" content="website">'
            f'<meta property="og:url" content="{canonical}"><meta property="og:title" content="{title}">'
            f'<script type="application/ld+json">{json.dumps(info)}</script>', 1)
    assert 'rel="canonical" href="' + canonical + '"' in html, canonical
    assert prefix not in html and "{% include_relative" not in html
    # Normalize direct requests for .html while preserving anchors and filters.
    clean = ('<script>if(location.pathname.endsWith(".html"))'
             'history.replaceState(history.state,"","/' + target + '"+location.search+location.hash)</script>')
    html = html.replace("<head>", "<head>\n" + clean, 1)
    (out / ((target or "index") + ".html")).write_text(html)

# Old filenames on the new host also resolve, without duplicating the page.
for key, target in routes.items():
    if key == target or key == "index": continue
    url = "/" + target
    (out / (key + ".html")).write_text(
        '<!doctype html><html lang="ja"><meta charset="utf-8"><title>XEN CREATIVE INDEX</title>'
        f'<link rel="canonical" href="{origin}{url}">'
        f'<script>location.replace("{url}"+location.search+location.hash)</script>'
        f'<meta http-equiv="refresh" content="0;url={url}"><a href="{url}">XEN</a></html>')

assets = {".jpg", ".jpeg", ".webp", ".png", ".svg", ".ico", ".mp4",
          ".webm", ".woff", ".woff2", ".gif", ".avif", ".mp3", ".m4a", ".pdf"}
feeds = {"base-products.json", "youtube-latest.json", "news-archive.json", "xen-channels.json",
         "xen-discovery-data.json", "xen-discovery-gallery.json", "xen-shop-gallery.json", "xen-graphic-content.json"}
for path in src.rglob("*"):
    rel = path.relative_to(src)
    if any(p.startswith(".") for p in rel.parts) or not path.is_file(): continue
    assert not path.is_symlink()
    dest = out / rel
    ext = path.suffix.lower()
    if ext in assets:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        continue
    if ext not in {".css", ".js", ".webmanifest", ".xml"} and str(rel) not in feeds: continue
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = path.read_text()
    if path.name == "xen-analytics.js":
        # Extend the source lookup for dynamic links without losing GA4 categories.
        extra = {k+".html":v for k,v in routes.items()
                 if k.startswith(("news-","places-")) or k in {"shirowashi","takoleo"}}
        data = data.replace("const sources = new Map(",
            "Object.entries(" + json.dumps(extra) + ").forEach(([k,v])=>routes.set(k,v));\n  const sources = new Map(")
    elif path.name == "xen-places.js":
        live = ["/"+v for k,v in routes.items() if k.startswith("places-") or k=="places"]
        data, n = re.subn(r'const live = location.origin === "https://xencsj.github.io" && .+?;', 
             'const live = location.origin === "' + origin + '" && ' + json.dumps(live) + '.includes(location.pathname);', data)
        assert n == 1
        data = convert(data)
    elif path.name == "xen-news.js":
        data = data.replace("!url.pathname.endsWith('.html')",
            "!url.pathname.endsWith('.html') && !['/design','/music'].includes(url.pathname)")
    else:
        data = convert(data)
    if ext in {".json", ".webmanifest"}: json.loads(data)
    if ext == ".xml": ET.fromstring(data)
    dest.write_text(data)

(out / "robots.txt").write_text("User-agent: *\nAllow: /\nSitemap: " + origin + "/sitemap-index.xml\n")
for url in ET.parse(out / "sitemap.xml").findall(".//{*}loc"):
    assert url.text.removeprefix(origin + "/") in pages, url.text
print(f"Built {len(pages)} public pages and {len(routes)} route keys.")
