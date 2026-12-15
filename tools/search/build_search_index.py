#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Search V2.0 index generator for manhlongoptical.com (Vietnamese and English).

Writes, per language, two static files read by /assets/site-search.js:
  search-index.json   small: title, H1, headings, description, keywords, category
  search-body.json    full text: paragraphs, lists, tables, FAQ answers, image alt text
(/en/search-index.json and /en/search-body.json for English.)

Which pages are indexed: every page listed in sitemap.xml that is not noindex, not a
meta-refresh redirect and whose canonical points to itself. Text is read with an HTML
parser (BeautifulSoup + lxml). Navigation, header, footer, cookie banner, scripts, styles,
breadcrumbs, related-article lists, source lists, CTA and author boxes are dropped, and so
is any text block repeated on many pages of the same language (boilerplate).
The store page renders its frames in the browser, so its published catalogue is read with
tools/search/store-catalog.js (Node).

Run from the repository root:
  python3 tools/search/build_search_index.py            # write both languages
  python3 tools/search/build_search_index.py --check    # exit 1 if committed files are stale
The output is deterministic: the same pages give byte-identical files (no build date inside;
"src" is a hash of the inputs).
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time
import unicodedata

from bs4 import BeautifulSoup, Comment, NavigableString

ROOT = pathlib.Path(__file__).resolve().parents[2]
CFG_PATH = ROOT / "tools" / "search" / "search-config.json"
SITE = "https://manhlongoptical.com"
FORMAT = 2

BLOCKS = {"p", "li", "td", "th", "dt", "dd", "figcaption", "caption", "summary", "blockquote",
          "h1", "h2", "h3", "h4", "h5", "h6", "pre", "address", "label", "legend"}
CONTAINERS = {"div", "section", "article", "main", "body", "details", "figure", "aside",
              "table", "tr", "tbody", "thead", "ul", "ol", "dl", "x-dc"}


def nfc(s):
    return unicodedata.normalize("NFC", s)


def clean(s):
    s = nfc(s).replace(" ", " ").replace("​", "")
    return re.sub(r"\s+", " ", s).strip()


def fold(s):
    """Same folding as the browser: lowercase, no accents, đ -> d."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("đ", "d")


def load_cfg():
    return json.loads(CFG_PATH.read_text(encoding="utf-8"))


def sitemap_urls():
    xml = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    return re.findall(r"<loc>\s*" + re.escape(SITE) + r"([^<\s]*)\s*</loc>", xml)


def url_for(rel):
    u = "/" + rel
    return re.sub(r"(^|/)index\.html$", r"\1", u)


def file_for(url):
    p = url.lstrip("/")
    if p == "" or p.endswith("/"):
        p += "index.html"
    return ROOT / p


def lang_of(url):
    return "en" if url.startswith("/en/") else "vi"


def page_flags(soup):
    rob = soup.find("meta", attrs={"name": re.compile("^robots$", re.I)})
    noindex = bool(rob and "noindex" in rob.get("content", "").lower())
    refresh = bool(soup.find("meta", attrs={"http-equiv": re.compile("^refresh$", re.I)}))
    can = soup.find("link", rel="canonical")
    canonical = can.get("href", "").replace(SITE, "") if can else ""
    return noindex, refresh, canonical


def discover(cfg):
    """Return (eligible pages, report of everything that was skipped and why)."""
    listed = sitemap_urls()
    report = {"sitemap": len(listed), "skipped": [], "duplicates_in_sitemap": []}
    seen, pages = set(), []
    for url in listed:
        if url in seen:
            report["duplicates_in_sitemap"].append(url)
            continue
        seen.add(url)
        f = file_for(url)
        if f.name in cfg["exclude_files"]:
            report["skipped"].append([url, "excluded file"])
            continue
        if not f.exists():
            report["skipped"].append([url, "missing file"])
            continue
        html = f.read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "lxml")
        noindex, refresh, canonical = page_flags(soup)
        if noindex:
            report["skipped"].append([url, "noindex"]); continue
        if refresh:
            report["skipped"].append([url, "redirect"]); continue
        if canonical and canonical != url:
            report["skipped"].append([url, "canonical points to " + canonical]); continue
        pages.append((url, f, html, soup))
    on_disk = {url_for(p.relative_to(ROOT).as_posix()) for p in ROOT.rglob("*.html")
               if not p.relative_to(ROOT).as_posix().startswith((".git/", "templates/", "tools/"))}
    report["not_in_sitemap"] = sorted(on_disk - seen)
    return pages, report


def title_of(soup):
    t = soup.find("title")
    t = clean(t.get_text()) if t else ""
    return re.sub(r"\s*[|–-]\s*(Manh Long Optical|Mạnh Long Optical|Manh Long|Mạnh Long)\b.*$", "", t).strip()


def meta_desc(soup):
    m = soup.find("meta", attrs={"name": "description"})
    return clean(m.get("content", "")) if m else ""


def strip_noise(root, cfg):
    for c in root.find_all(string=lambda x: isinstance(x, Comment)):
        c.extract()
    for sel in cfg["exclude_selectors"]:
        for el in root.select(sel):
            el.decompose()


def blocks_of(root):
    """Text blocks in document order, each tagged with its element name.

    A text node belongs to its nearest ancestor that is a block (p, li, td, h2...) or,
    failing that, a container. Each block element yields one string, so nothing is
    counted twice and table cells stay separate."""
    order, text = [], {}
    for node in root.descendants:
        if not isinstance(node, NavigableString):
            continue
        s = str(node)
        if not s.strip():
            continue
        owner = node.parent
        while owner is not None and owner is not root and owner.name not in BLOCKS and owner.name not in CONTAINERS:
            owner = owner.parent
        if owner is None:
            owner = root
        key = id(owner)
        if key not in text:
            text[key] = []
            order.append((key, owner.name))
        text[key].append(s)
    out = []
    for key, name in order:
        s = clean(" ".join(text[key]))
        if s:
            out.append((name, s))
    return out


def alts_of(root):
    out = []
    for img in root.find_all("img"):
        a = clean(img.get("alt", ""))
        if len(a) >= 8 and not re.search(r"\blogo\b", a, re.I):
            out.append(a)
    return out


STORE_ITEMS = {}


def store_lines(path, lang):
    try:
        raw = subprocess.run(["node", str(ROOT / "tools" / "search" / "store-catalog.js"), str(path), lang],
                             check=True, capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise SystemExit("store-catalog.js failed (Node.js is required for the store page): %s" % e)
    items = json.loads(raw)
    STORE_ITEMS[lang] = items
    lines = []
    for it in items:
        bits = [it["name"], it["shape"], it["material"], "kính mát" if (it["sun"] and lang == "vi") else ("sunglasses" if it["sun"] else "")]
        lines.append(clean(" · ".join(b for b in bits if b)))
    # Same model in several colours appears once.
    return list(dict.fromkeys(lines)), len(items)


def _fold(s):
    s = unicodedata.normalize("NFD", str(s).lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " " + " ".join(re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", s)) + " "


def verified_families(docs, cfg, stats):
    """Product family names (Varilux, Magic Form...) kept only if the published text of this
    language uses them; a name that is not on the site never becomes a known product."""
    text = "".join(_fold(" ".join([d["t"], d["d"], d["h1"], " ".join(d["h"]), " ".join(d["b"]), d["k"]])) for d in docs)
    keep, drop = [], []
    for f in cfg.get("identity_families", []):
        (keep if _fold(f) in text else drop).append(_fold(f).strip())
    stats["identity_families"] = len(keep)
    stats["identity_families_not_published"] = drop
    return keep


def store_products(lang):
    """Published store frames: [id, name, shape, material, sunglasses]. Brand = the leading words
    every frame of that brand shares (JEAN PHILIPPE JOLY), never a guess."""
    if lang not in STORE_ITEMS:
        # The English index has no store page of its own; the frames are read from the same page
        # in English (cua-hang.html?lang=en uses the page's own English names).
        store_lines(ROOT / "cua-hang.html", lang)
    items = STORE_ITEMS.get(lang, [])
    products = [[it["id"], it["name"], it["shape"], it["material"], 1 if it["sun"] else 0] for it in items]
    by_first = {}
    for it in items:
        w = it["name"].split()
        by_first.setdefault(w[0], []).append(w)
    brands = []
    for first, names in sorted(by_first.items()):
        pref = []
        for i in range(min(len(n) for n in names)):
            col = {n[i] for n in names}
            if len(col) != 1:
                break
            tok = col.pop()
            if re.search(r"\d", tok) or tok in ("·",):
                break
            pref.append(tok)
        brands.append(_fold(" ".join(pref)).strip())
    return products, sorted(set(b for b in brands if b))


def category(url, lang, cfg):
    for pat, lab in cfg["categories"][lang]:
        if re.search(pat, url):
            return lab
    return ""


def extract(url, f, soup, cfg, lang, stats):
    title = title_of(soup)
    desc = meta_desc(soup)
    root = soup.find("main") or soup.body or soup
    strip_noise(root, cfg)
    h1 = ""
    heads, body = [], []
    for name, s in blocks_of(root):
        if name == "h1" and not h1:
            h1 = s
        elif name in ("h2", "h3", "h4", "h5", "h6"):
            heads.append(s)
        else:
            body.append(s)
    alts = alts_of(root)
    if url == "/cua-hang.html":
        lines, n = store_lines(f, lang)
        stats["store_products"] = n
        stats["store_lines"] = len(lines)
        body.extend(lines)
        # The template braces ({{ t.title }}) are not text a customer sees.
        body = [b for b in body if "{{" not in b]
        heads = [h for h in heads if "{{" not in h]
        h1 = "" if "{{" in h1 else h1
    return {"u": url, "t": title, "c": category(url, lang, cfg), "d": desc, "h1": h1,
            "h": heads, "b": body, "a": alts,
            "k": cfg["page_keywords"][lang].get(f.name if f.parent in (ROOT,) else "", "")}


def drop_boilerplate(docs, cfg):
    bp = cfg["boilerplate"]
    count = {}
    for d in docs:
        for s in set(d["b"]):
            if len(s) >= bp["min_chars"]:
                count[s] = count.get(s, 0) + 1
    limit = max(bp["min_pages"], int(len(docs) * bp["share"]))
    common = {s for s, n in count.items() if n >= limit}
    drop = [re.compile(x) for x in cfg.get("drop_block_patterns", [])]
    removed = 0
    for d in docs:
        before = len(d["b"])
        d["b"] = [s for s in d["b"] if s not in common and not any(r.search(s) for r in drop)]
        removed += before - len(d["b"])
        # A block repeated inside one page (e.g. the offers carousel drawn twice) counts once.
        d["b"] = list(dict.fromkeys(d["b"]))
    return sorted(common), removed


def build(lang, pages, cfg):
    stats = {}
    docs = []
    for url, f, html, soup in pages:
        if lang_of(url) != lang:
            continue
        docs.append(extract(url, f, soup, cfg, lang, stats))
    common, removed = drop_boilerplate(docs, cfg)
    docs.sort(key=lambda d: d["u"])
    meta_docs = [{k: d[k] for k in ("u", "t", "c", "d", "h1", "h", "a", "k") if d[k]} for d in docs]
    body_docs = [{"u": d["u"], "b": "\n".join(d["b"])} for d in docs]
    products, brands = store_products(lang)
    conf = {"synonyms": cfg["synonyms"], "aliases": cfg["aliases"],
            "cues": cfg.get("intent_cues", {}).get(lang, {}), "pgeneric": cfg.get("product_generic", []),
            "service": cfg.get("service_categories", []), "store": cfg.get("store", {}),
            "attrs": cfg.get("frame_attributes", {}), "svc": cfg.get("service_terms", []),
            "features": cfg.get("features", {}),
            "identity": {"families": verified_families(docs, cfg, stats), "brands": brands,
                         "coatings": cfg.get("identity_coatings", [])}}
    src = hashlib.sha256(json.dumps([meta_docs, body_docs, conf, products], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    meta = {"v": FORMAT, "lang": lang, "src": src, "n": len(docs), "conf": conf, "docs": meta_docs, "p": products}
    body = {"v": FORMAT, "lang": lang, "src": src, "docs": body_docs}
    stats.update({"docs": len(docs), "boilerplate_blocks": len(common), "boilerplate_removed": removed,
                  "body_chars": sum(len(b["b"]) for b in body_docs)})
    return meta, body, stats


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"


def out_paths(lang):
    base = ROOT if lang == "vi" else ROOT / "en"
    return base / "search-index.json", base / "search-body.json"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="do not write; exit 1 if the committed index differs")
    ap.add_argument("--lang", choices=["vi", "en"], help="build one language only")
    ap.add_argument("--report", help="write a coverage report (JSON) to this path")
    a = ap.parse_args(argv)
    t0 = time.time()
    cfg = load_cfg()
    pages, report = discover(cfg)
    stale = []
    report["languages"] = {}
    for lang in ([a.lang] if a.lang else ["vi", "en"]):
        meta, body, stats = build(lang, pages, cfg)
        report["languages"][lang] = stats
        report["languages"][lang]["urls"] = [d["u"] for d in meta["docs"]]
        for path, obj in zip(out_paths(lang), (meta, body)):
            text = dump(obj)
            if a.check:
                old = path.read_text(encoding="utf-8") if path.exists() else ""
                if old != text:
                    stale.append(str(path.relative_to(ROOT)))
            else:
                path.write_text(text, encoding="utf-8")
                print("%s: %d pages, %d bytes" % (path.relative_to(ROOT), meta["n"], len(text.encode())))
    report["seconds"] = round(time.time() - t0, 2)
    if a.report:
        pathlib.Path(a.report).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.check:
        if stale:
            print("STALE search index (run python3 tools/search/build_search_index.py):", ", ".join(stale))
            return 1
        print("search index up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
