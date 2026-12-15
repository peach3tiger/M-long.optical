#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Search V3.0 Lite index generator for manhlongoptical.com (Vietnamese and English).

Writes, per language, two static files read by /assets/site-search.js:
  search-index.json   small: title, H1, headings, description, keywords, category, store frames,
                      and the small configuration the browser needs (stopwords, synonyms,
                      service topics, verified lens names, frame attributes)
  search-body.json    full text in three fields: b = paragraphs and lists, tb = table rows
                      (one row per line, cells separated by " | "), fq = FAQ questions and answers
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
FORMAT = 3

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


FAQ_HEAD = re.compile(r"^(câu hỏi thường gặp|hỏi đáp|faq|frequently asked questions|questions? (and|&) answers?)\b", re.I)


def tables_of(root):
    """Every table as rows: caption first, then one line per row with its cells joined by " | ".
    Rows keep a product and its specification together (Lutina | 1.67 | price), which is the only
    place the browser accepts as proof that a lens model comes in a given index. Tables are then
    removed so their text is not counted again in the paragraphs."""
    rows = []
    for tb in root.find_all("table"):
        cap = tb.find("caption")
        if cap:
            c = clean(cap.get_text(" "))
            if c:
                rows.append(c)
        carry = {}  # column -> [text, rows left] for cells spanning several rows (rowspan)
        for tr in tb.find_all("tr"):
            cells, col = [], 0
            for td in tr.find_all(["th", "td"]):
                while col in carry:
                    cells.append(carry[col][0]); carry[col][1] -= 1
                    if carry[col][1] <= 0: del carry[col]
                    col += 1
                txt = clean(td.get_text(" "))
                try:
                    span = int(td.get("rowspan", 1))
                except ValueError:
                    span = 1
                if span > 1:
                    carry[col] = [txt, span - 1]
                cells.append(txt)
                col += 1
            while col in carry:
                cells.append(carry[col][0]); carry[col][1] -= 1
                if carry[col][1] <= 0: del carry[col]
                col += 1
            cells = [c for c in cells if c]
            if cells:
                rows.append(" | ".join(cells))
        tb.decompose()
    return rows


def faq_of(root):
    """FAQ questions and answers: blocks inside an element whose class names an FAQ (la-faq,
    faq-list...), or everything between a heading called FAQ / Câu hỏi thường gặp and the next
    heading of the same level. The FAQ heading itself stays a heading. Removed afterwards."""
    out, gone = [], []
    for el in root.find_all(class_=re.compile(r"faq", re.I)):
        if any(p in gone for p in el.parents):
            continue
        out.extend(s for _, s in blocks_of(el))
        gone.append(el)
    for h in root.find_all(["h2", "h3"]):
        if h in gone or any(p in gone for p in h.parents) or not FAQ_HEAD.match(clean(h.get_text(" "))):
            continue
        sib = h.find_next_sibling()
        while sib is not None and sib.name != h.name:
            if sib.name in ("h1", "h2") and h.name == "h3":
                break
            if getattr(sib, "name", None) and sib not in gone:
                out.extend(s for _, s in blocks_of(sib))
                gone.append(sib)
            sib = sib.find_next_sibling()
    for el in gone:
        el.decompose()
    return [x for x in out if x]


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
    text = "".join(_fold(" ".join([d["t"], d["d"], d["h1"], " ".join(d["h"]), " ".join(d["b"]), " ".join(d["tb"]), " ".join(d["fq"]), d["k"]])) for d in docs)
    keep, drop = [], []
    for f in cfg.get("identity_families", []):
        (keep if _fold(f) in text else drop).append(_fold(f).strip())
    stats["identity_families"] = len(keep)
    stats["identity_families_not_published"] = drop
    return keep


def service_topics(docs, body_docs, cfg, lang, stats):
    """Service vocabulary for this language: each topic keeps only destination pages that are
    indexed in this language and whose published text actually uses one of the topic's words.
    A topic with no such page is dropped and listed in the report (a content gap, not a synonym)."""
    text = {}
    for d, b in zip(docs, body_docs):
        text[d["u"]] = _fold(" ".join([d["t"], d["d"], d["h1"], " ".join(d["h"]), b["b"], b.get("tb", ""), b.get("fq", ""), d["k"]]))
    out, gaps = [], []
    for t in cfg.get("service_topics", []):
        # the visitor may type in either language on either homepage: both vocabularies count
        terms = list(dict.fromkeys(_fold(x).strip() for x in t[lang]["terms"] + t["en" if lang == "vi" else "vi"]["terms"]))
        pages = [u for u in t[lang]["pages"] if u in text and any(" " + w + " " in text[u] for w in terms)]
        if pages:
            out.append({"id": t["id"], "terms": terms, "pages": pages})
        else:
            gaps.append(t["id"])
        missing = [u for u in t[lang]["pages"] if u not in pages]
        if missing:
            stats.setdefault("service_pages_rejected", []).append([t["id"], missing])
    stats["service_topics"] = len(out)
    stats["service_topics_without_page"] = gaps
    return out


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
    tables = tables_of(root)
    faq = faq_of(root)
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
            "h": heads, "b": body, "a": alts, "tb": tables, "fq": faq,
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
    body_docs = []
    for d in docs:
        x = {"u": d["u"], "b": "\n".join(d["b"])}
        if d["tb"]:
            x["tb"] = "\n".join(d["tb"])
        if d["fq"]:
            x["fq"] = "\n".join(d["fq"])
        body_docs.append(x)
    products, brands = store_products(lang)
    conf = {"stop": cfg["stopwords"][lang], "synonyms": cfg["synonyms"], "aliases": cfg["aliases"],
            "store": cfg.get("store", {}), "attrs": cfg.get("frame_attributes", {}),
            "pgeneric": cfg.get("product_generic", []), "lensgeneric": cfg.get("lens_generic", []),
            "svc": service_topics(docs, body_docs, cfg, lang, stats),
            "identity": {"families": verified_families(docs, cfg, stats), "brands": brands,
                         "coatings": verified_families(docs, {"identity_families": cfg.get("identity_coatings", [])}, {})}}
    src = hashlib.sha256(json.dumps([meta_docs, body_docs, conf, products], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    # store frames for the product module; left out when the release turns that module off
    feats = cfg.get("features", {})
    conf["features"] = feats
    meta = {"v": FORMAT, "lang": lang, "src": src, "n": len(docs), "conf": conf, "docs": meta_docs,
            "p": products if feats.get("products", True) else []}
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
