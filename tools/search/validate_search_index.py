#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Search index validator (V3.0 Lite, format 3). Exit 0 = the committed search files are safe to publish.

  python3 tools/search/validate_search_index.py               # all checks
  python3 tools/search/validate_search_index.py --stamp       # also write the site-search.js
                                                              # version into both homepages
  python3 tools/search/validate_search_index.py --regression  # also run the query regression

Checks: valid JSON and format version; index and body files belong together (same "src");
no duplicate URLs; every URL is a published, canonical, indexable page that exists; every
published page of the language is in the index (100% coverage); no stale index (a fresh
build is byte-identical); titles and categories present; size budget; both homepages load
the current /assets/site-search.js version.
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import build_search_index as B  # noqa: E402

BUDGET = {"meta": 160_000, "body": 1_200_000}  # raw bytes per language
HOMEPAGES = [ROOT / "index.html", ROOT / "en" / "index.html"]
ENGINE = ROOT / "assets" / "site-search.js"


def engine_version():
    return hashlib.sha256(ENGINE.read_bytes()).hexdigest()[:10]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stamp", action="store_true")
    ap.add_argument("--regression", action="store_true")
    a = ap.parse_args(argv)
    errors, warns, info = [], [], []
    cfg = B.load_cfg()
    pages, report = B.discover(cfg)
    eligible = {lang: {u for u, f, h, s in pages if B.lang_of(u) == lang} for lang in ("vi", "en")}
    for sk in report["skipped"]:
        if sk[1] == "missing file":
            # A sitemap URL with no file behind it is a broken URL: never let it reach main.
            errors.append("sitemap URL has no file (deleted or renamed page?): %s" % sk[0])
        else:
            warns.append("sitemap URL not indexed: %s (%s)" % tuple(sk))
    for u in report["duplicates_in_sitemap"]:
        errors.append("duplicate URL in sitemap.xml: " + u)

    for lang in ("vi", "en"):
        mp, bp = B.out_paths(lang)
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
            body = json.loads(bp.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            errors.append("%s: cannot read/parse index: %s" % (lang, e))
            continue
        if meta.get("v") != B.FORMAT or body.get("v") != B.FORMAT:
            errors.append("%s: wrong format version" % lang)
        if meta.get("lang") != lang or body.get("lang") != lang:
            errors.append("%s: language field mismatch" % lang)
        if meta.get("src") != body.get("src"):
            errors.append("%s: search-index.json and search-body.json come from different builds" % lang)
        docs = meta.get("docs", [])
        if meta.get("n") != len(docs):
            errors.append("%s: n=%s but %d docs" % (lang, meta.get("n"), len(docs)))
        urls = [d.get("u") for d in docs]
        dup = sorted({u for u in urls if urls.count(u) > 1})
        if dup:
            errors.append("%s: duplicate URLs: %s" % (lang, ", ".join(dup)))
        burls = [d.get("u") for d in body.get("docs", [])]
        if sorted(burls) != sorted(urls):
            errors.append("%s: body and index list different pages" % lang)
        for d in docs:
            u = d.get("u", "")
            if u not in eligible[lang]:
                errors.append("%s: %s is not a published canonical page (obsolete or non-canonical entry)" % (lang, u))
            if not B.file_for(u).exists():
                errors.append("%s: %s has no file (broken result URL)" % (lang, u))
            if not d.get("t"):
                errors.append("%s: %s has no title" % (lang, u))
            if not d.get("c"):
                warns.append("%s: %s has no category label" % (lang, u))
        for d in body.get("docs", []):
            if len(d.get("b", "")) < 200:
                warns.append("%s: %s has only %d characters of body text" % (lang, d.get("u"), len(d.get("b", ""))))
        missing = sorted(eligible[lang] - set(urls))
        if missing:
            errors.append("%s: published pages missing from the index: %s" % (lang, ", ".join(missing)))
        cov = 100.0 * len(set(urls) & eligible[lang]) / max(1, len(eligible[lang]))
        info.append("%s: %d pages indexed, coverage %.1f%% of %d eligible" % (lang, len(urls), cov, len(eligible[lang])))
        for kind, path in (("meta", mp), ("body", bp)):
            size = path.stat().st_size
            if size > BUDGET[kind]:
                warns.append("%s: %s is %d bytes (budget %d)" % (lang, path.name, size, BUDGET[kind]))

    if B.main(["--check"]) != 0:
        errors.append("index is stale: run python3 tools/search/build_search_index.py")

    ver = engine_version()
    for hp in HOMEPAGES:
        s = hp.read_text(encoding="utf-8")
        m = re.search(r'/assets/site-search\.js\?v=([A-Za-z0-9_]+)', s)
        if not m:
            errors.append("%s does not load /assets/site-search.js" % hp.relative_to(ROOT))
        elif m.group(1) != ver:
            if a.stamp:
                hp.write_text(s.replace(m.group(0), "/assets/site-search.js?v=" + ver), encoding="utf-8")
                info.append("stamped %s with site-search.js v=%s" % (hp.relative_to(ROOT), ver))
            else:
                errors.append("%s loads site-search.js?v=%s, current file is v=%s (run with --stamp)" % (hp.relative_to(ROOT), m.group(1), ver))

    if a.regression:
        r = subprocess.run(["node", str(HERE / "tests" / "run-regression.js")], capture_output=True, text=True)
        tail = r.stdout.strip().splitlines()
        info.append("regression: " + ("PASS" if r.returncode == 0 else "FAIL"))
        if r.returncode != 0:
            errors.append("regression failed:\n" + "\n".join(tail[-15:]))

    for x in info:
        print("INFO ", x)
    for x in warns:
        print("WARN ", x)
    for x in errors:
        print("ERROR", x)
    print("RESULT", "FAIL" if errors else "PASS")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
