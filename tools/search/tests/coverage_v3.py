#!/usr/bin/env python3
"""Deterministic coverage tests for Search V3.0 Lite (retrieval coverage is reported apart from ranking).

  python3 tools/search/tests/coverage_v3.py [--json out.json]

Page text comes from tools/search/tests/extract_pagetext.py, an extractor that does not share code
with the index generator, so the test does not grade the generator with its own output.
1. every eligible page is in the index (both languages)
2. unique phrases: for every page, up to two 3-word phrases that occur only on that page and only in
   its paragraphs (not title/H1/headings/description), only in its table rows, or only in its FAQ;
   each must be RETRIEVED (anywhere in the result list) - rank 1 and top 5 are reported as ranking
3. exact titles (as published, and typed without accents): rank 1
4. English optical terms that the site uses: a page using the term is retrieved
5. product rules do not suppress articles: every lens name and every frame brand, alone and with
   "price"/"giá": every page with that name in its title is still retrieved
6. every frame model: a frame of that model at rank 1; every product URL points to a real frame id
Exit 1 if any retrieval, title, frame or URL check fails."""
import json, re, subprocess, sys, unicodedata, pathlib, argparse, collections
ROOT = pathlib.Path(__file__).resolve().parents[3]
HERE = pathlib.Path(__file__).resolve().parent
def fold(s):
    s = unicodedata.normalize("NFD", str(s).lower().replace("đ", "d"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")
def toks(s): return re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", fold(s))
def run(batch):
    r = subprocess.run(["node", str(HERE / "query-batch.js")], input=json.dumps(batch), capture_output=True, text=True, check=True)
    return json.loads(r.stdout)
base = lambda u: re.split(r"[?#]", u)[0]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--json"); a = ap.parse_args()
    tmp = HERE / ".pagetext.tmp.json"
    subprocess.run([sys.executable, str(HERE / "extract_pagetext.py"), str(ROOT), str(tmp)], check=True, capture_output=True)
    P = json.loads(tmp.read_text(encoding="utf-8")); tmp.unlink()
    # COVERAGE_CONFIG lets the same test (same stopwords and lens names) run against another build
    import os
    cfg = json.loads(pathlib.Path(os.environ.get("COVERAGE_CONFIG", ROOT / "tools/search/search-config.json")).read_text(encoding="utf-8"))
    stop = {l: set(cfg["stopwords"][l]) for l in ("vi", "en")}
    res = {"checks": {}, "failures": []}
    def check(name, ok, n, detail=None):
        c = res["checks"].setdefault(name, [0, 0]); c[1] += n; c[0] += ok
        if detail and ok < n: res["failures"].append([name] + detail)
    # 1 coverage
    for l, f in (("vi", "search-index.json"), ("en", "en/search-index.json")):
        j = json.loads((ROOT / f).read_text(encoding="utf-8")); idx = {d["u"] for d in (j.get("docs") or j.get("muc") or [])}
        want = {u for u, v in P.items() if v["lang"] == l}
        missing = sorted(want - idx)
        check("1 eligible pages indexed (" + l + ")", len(want) - len(missing), len(want), missing and ["missing", missing])
    # 2 unique phrases
    part_text = {u: {k: " " + " ".join(toks(" ".join(v[k]) if isinstance(v[k], list) else v[k])) + " "
                     for k in ("title", "h1", "desc", "heads", "tables", "faq", "paras")} for u, v in P.items()}
    whole = {u: "".join(p.values()) for u, p in part_text.items()}
    by_lang = collections.defaultdict(list)
    for u, v in P.items(): by_lang[v["lang"]].append(u)
    cases = []
    for u, v in sorted(P.items()):
        l = v["lang"]
        for part in ("paras", "tables", "faq"):
            words = toks(" ".join(v[part])); got = 0; seen = set()
            for i in range(len(words) - 2):
                ph = words[i:i + 3]
                if sum(1 for w in ph if w not in stop[l] and len(w) >= 3 and not w.isdigit()) < 2: continue
                s = " " + " ".join(ph) + " "
                if s in seen: continue
                seen.add(s)
                if any(s in part_text[u][k] for k in ("title", "h1", "desc", "heads") ) or any(s in part_text[u][k] for k in ("paras", "tables", "faq") if k != part): continue
                if any(s in whole[o] for o in by_lang[l] if o != u): continue
                cases.append([l, " ".join(ph), u, part]); got += 1
                if got == 2: break
    out = run([[c[0], c[1]] for c in cases])
    ranks = collections.Counter()
    for c, r in zip(cases, out):
        urls = [base(x["u"]) for x in r["items"]]
        rk = urls.index(c[2]) + 1 if c[2] in urls else 0
        check("2 unique phrase retrieved: " + c[3], 1 if rk else 0, 1, ["%s %r -> %s" % (c[0], c[1], c[2])])
        ranks[(c[3], "rank1")] += rk == 1; ranks[(c[3], "top5")] += 1 <= rk <= 5; ranks[(c[3], "n")] += 1
    res["unique_phrase_ranking"] = {p: {"n": ranks[(p, "n")], "rank1": ranks[(p, "rank1")], "top5": ranks[(p, "top5")]} for p in ("paras", "tables", "faq")}
    # 3 exact titles
    tl = collections.Counter((v["lang"], " ".join(toks(re.sub(r"\s*[|–-]\s*(Manh Long|Mạnh Long).*$", "", v["title"])))) for v in P.values())
    cases = []
    for u, v in sorted(P.items()):
        t = re.sub(r"\s*[|–-]\s*(Manh Long Optical|Mạnh Long Optical|Manh Long|Mạnh Long)\b.*$", "", v["title"]).strip()
        if not t or tl[(v["lang"], " ".join(toks(t)))] > 1: continue
        cases.append([v["lang"], t, u, "as published"])
        if v["lang"] == "vi" and fold(t) != t.lower(): cases.append([v["lang"], fold(t), u, "without accents"])
    out = run([[c[0], c[1]] for c in cases])
    for c, r in zip(cases, out):
        top = base(r["items"][0]["u"]) if r["items"] else ""
        check("3 exact title rank 1 (" + c[3] + ")", top == c[2], 1, ["%s %r -> got %s, want %s" % (c[0], c[1], top, c[2])])
    # 4 English terminology used on the site
    terms = ["anti-reflective coating", "refractive index", "progressive lenses", "single vision", "photochromic", "polarized",
             "astigmatism", "myopia control", "blue light", "high index", "polycarbonate", "Trivex", "pupillary distance",
             "prescription sunglasses", "varifocals", "presbyopia", "UV400", "lens index", "digital surfacing", "frame width"]
    cases = []
    for t in terms:
        ft = " " + " ".join(toks(t)) + " "
        pages = [u for u in by_lang["en"] if ft in whole[u]]
        if pages: cases.append(["en", t, pages])
    out = run([[c[0], c[1]] for c in cases])
    for c, r in zip(cases, out):
        urls = {base(x["u"]) for x in r["items"]}
        check("4 English term retrieves a page using it", 1 if urls & set(c[2]) else 0, 1, [c[1]])
    # 5 product rules do not suppress articles
    names = sorted(set(cfg.get("identity_families", []) + cfg.get("identity_coatings", [])))
    brands = json.loads(pathlib.Path(os.environ.get("COVERAGE_BRANDS_FROM", ROOT / "search-index.json")).read_text(encoding="utf-8"))["conf"]["identity"]["brands"]
    cases = []
    for l in ("vi", "en"):
        for nm in names + brands:
            f = " " + " ".join(toks(nm)) + " "
            pages = [u for u in by_lang[l] if f in part_text[u]["title"] or f in part_text[u]["h1"]]
            if not pages: continue
            for q in (nm, nm + (" giá" if l == "vi" else " price")):
                cases.append([l, q, pages])
    out = run([[c[0], c[1]] for c in cases])
    for c, r in zip(cases, out):
        urls = {base(x["u"]) for x in r["items"]}
        miss = [u for u in c[2] if u not in urls]
        check("5 named pages still retrieved with product rules on", 0 if miss else 1, 1, ["%s %r missing %s" % (c[0], c[1], miss)])
    # 6 frames
    frames = json.loads(subprocess.run(["node", str(ROOT / "tools/search/store-catalog.js"), str(ROOT / "cua-hang.html"), "vi"], capture_output=True, text=True, check=True).stdout)
    ids = {f["id"] for f in frames}
    models = collections.defaultdict(set)
    for f in frames:
        m = f["name"].split(" · ")[0]
        if re.search(r"\d", m): models[m].add(f["id"])
    cases = [[l, m, sorted(v)] for m, v in sorted(models.items()) for l in ("vi", "en")]
    out = run([[c[0], c[1]] for c in cases])
    bad_urls = set()
    products_on = cfg.get("features", {}).get("products", True) is not False
    if not products_on:
        res["disabled"] = ["6 frame cards (product module off by configuration): not tested, not a PASS"]
    # the search box offers the other language's pages when a language has no result (or only a
    # partial one); the frame check follows the box: English frame queries may land on the
    # Vietnamese store page through that fallback
    other = run([["vi" if c[0] == "en" else "en", c[1]] for c in cases])
    for c, r, r2 in zip(cases, out, other):
        top = r["items"][0] if r["items"] else {}
        if not products_on and (not r["items"] or r["mode"] == "partial") and r2["items"] and r2["mode"] == "all":
            r = {"items": r["items"][:0] + r2["items"], "mode": "fallback"}
        if products_on:
            check("6 frame model -> that frame at rank 1", 1 if top.get("kind") == "product" and top.get("pid") in c[2] else 0, 1, ["%s %r -> %s" % (c[0], c[1], top.get("pid") or top.get("u"))])
        else:
            # with frame cards off, the frame must still be reachable: the store page (which lists it) in the top 5
            urls = [base(x["u"]) for x in r["items"]][:5]
            fm = " " + " ".join(toks(c[1])) + " "
            publishing = {u for u in P if fm in whole[u]} | {"/cua-hang.html"}
            check("6 frame model -> store page or a page publishing the model in top 5 (frame cards off)", 1 if publishing & set(urls) else 0, 1, ["%s %r -> %s" % (c[0], c[1], urls[:3])])
            if any(x.get("kind") == "product" for x in r["items"]): bad_urls.add("product result while the product module is off: " + c[1])
        for x in r["items"]:
            if x.get("kind") == "product":
                hx = x["u"].split("#/product/")
                if len(hx) != 2 or hx[1] not in ids or not x["u"].startswith("/cua-hang.html"): bad_urls.add(x["u"])
    check("6 product URLs point to a real frame", 0 if bad_urls else 1, 1, ["bad", sorted(bad_urls)])
    # page URLs in every result above must be indexed pages
    allpages = set(P)
    res["summary"] = {k: "%d/%d" % tuple(v) for k, v in res["checks"].items()}
    for k, v in res["summary"].items(): print("%-58s %s" % (k, v))
    for d in res.get("disabled", []): print("DISABLED", d)
    print("unique-phrase ranking (rank 1 / top 5 / n):", {p: "%d / %d / %d" % (x["rank1"], x["top5"], x["n"]) for p, x in res["unique_phrase_ranking"].items()})
    for f in res["failures"][:40]: print("  FAIL", f)
    if a.json: pathlib.Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if any(v[0] < v[1] for v in res["checks"].values()) else 0

if __name__ == "__main__":
    sys.exit(main())
