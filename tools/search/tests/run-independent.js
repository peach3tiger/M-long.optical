#!/usr/bin/env node
/* Search V2.0 independent benchmark runner (S9).
   node tools/search/tests/run-independent.js [--data search-independent-s9.json] [--json out.json] [--csv out.csv]
   Rules (frozen together with the dataset, see its "rules" block):
     exact        rank 1 must be an expected URL
     intent       an expected URL within the top 5
     negative     zero results
     nonexistent  zero results (strict) or a result flagged "partial" (lenient); never an all-words match
     gap          same as nonexistent, reported as CONTENT GAP, never as a search failure
   Also checks, for every query: duplicate URLs in one result list, hidden/noindex/redirect URLs, and that
   all results belong to the language of the index that was searched.
   Exit code 1 if exact < 100%, labelled top-5 < 95%, or any negative/nonexistent query is misleading. */
"use strict";
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "../../..");
const S = require(process.env.ML_ENGINE || path.join(ROOT, "assets/site-search.js"));
const args = process.argv.slice(2);
const opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; };
const dataFile = opt("--data") || path.join(__dirname, "search-independent-s9.json");
const data = JSON.parse(fs.readFileSync(dataFile, "utf8"));
const cfg = JSON.parse(fs.readFileSync(path.join(ROOT, "tools/search/search-config.json"), "utf8"));
const hidden = new Set((cfg.exclude_files || []).map(f => "/" + String(f).replace(/^\//, "")));

function engine(lang) {
  const base = lang === "en" ? path.join(ROOT, "en") : ROOT;
  const e = new S.Engine(JSON.parse(fs.readFileSync(path.join(base, "search-index.json"), "utf8")));
  e.addBody(JSON.parse(fs.readFileSync(path.join(base, "search-body.json"), "utf8")));
  return e;
}
const E = { vi: engine("vi"), en: engine("en") };

function judge(c, items, total, mode) {
  const urls = items.map(x => x.u), rank = urls.findIndex(u => c.expect.includes(u)) + 1;
  switch (c.type) {
    case "exact": return { pass: rank === 1, rank };
    case "intent": return { pass: rank >= 1 && rank <= 5, rank };
    case "negative": return { pass: total === 0, rank: 0, strict: total === 0 };
    default: return { pass: total === 0 || mode === "partial", rank: 0, strict: total === 0 };
  }
}
const rows = [];
for (const c of data.cases) {
  const t0 = process.hrtime.bigint(), r = E[c.lang].search(c.q), ms = Number(process.hrtime.bigint() - t0) / 1e6;
  const urls = r.items.map(x => x.u), j = judge(c, r.items, r.total, r.mode);
  const dup = urls.length !== new Set(urls).size;
  const hid = urls.filter(u => hidden.has(u) || /khuyen-mai\.html$/.test(u));
  const wrongLang = urls.filter(u => (c.lang === "en") !== u.startsWith("/en/"));
  rows.push({ id: c.id, lang: c.lang, q: c.q, type: c.type, cats: c.cats, expect: c.expect, top: urls.slice(0, 5), total: r.total, mode: r.mode, rank: j.rank, pass: j.pass, strictZero: j.strict, dup, hidden: hid, wrongLang, ms: +ms.toFixed(2) });
}
const rate = (sel) => { const s = rows.filter(sel), p = s.filter(r => r.pass).length; return { n: s.length, pass: p, pct: s.length ? +(100 * p / s.length).toFixed(1) : 0 }; };
const labelled = r => r.type === "exact" || r.type === "intent";
const byCat = {};
for (const r of rows) for (const k of r.cats) (byCat[k] = byCat[k] || []).push(r);
const summary = {
  dataset: path.basename(dataFile), cases: rows.length,
  exact_top1: rate(r => r.type === "exact"), labelled_top5: rate(labelled), intent_top5: rate(r => r.type === "intent"),
  negative: rate(r => r.type === "negative"),
  nonexistent_lenient: rate(r => r.type === "nonexistent"), nonexistent_strict: { n: rows.filter(r => r.type === "nonexistent").length, pass: rows.filter(r => r.type === "nonexistent" && r.strictZero).length },
  gap_lenient: rate(r => r.type === "gap"), gap_strict: { n: rows.filter(r => r.type === "gap").length, pass: rows.filter(r => r.type === "gap" && r.strictZero).length },
  duplicate_url_result_lists: rows.filter(r => r.dup).length, hidden_or_redirect_urls_returned: rows.filter(r => r.hidden.length).length, results_in_wrong_language: rows.filter(r => r.wrongLang.length).length,
  by_language: { vi: rate(r => r.lang === "vi" && labelled(r)), en: rate(r => r.lang === "en" && labelled(r)) },
  by_category: Object.fromEntries(Object.keys(byCat).sort().map(k => [k, (() => { const s = byCat[k], p = s.filter(r => r.pass).length; return { n: s.length, pass: p, pct: +(100 * p / s.length).toFixed(1) }; })()])),
  latency_ms: (a => ({ p50: a[Math.floor(a.length * .5)], p95: a[Math.floor(a.length * .95)], max: a[a.length - 1] }))(rows.map(r => r.ms).sort((x, y) => x - y))
};
if (opt("--json")) fs.writeFileSync(opt("--json"), JSON.stringify({ summary, rows }, null, 1));
if (opt("--csv")) {
  const q = s => '"' + String(s).replace(/"/g, '""') + '"';
  fs.writeFileSync(opt("--csv"), "id,lang,query,type,categories,expected,rank,result,total,mode,top1,top2,top3\n" + rows.map(r => [r.id, r.lang, q(r.q), r.type, q(r.cats.join("|")), q(r.expect.join(" ")), r.rank || "", r.type === "gap" ? (r.pass ? "CONTENT GAP (ok)" : "CONTENT GAP (misleading)") : r.pass ? "PASS" : "FAIL", r.total, r.mode, r.top[0] || "", r.top[1] || "", r.top[2] || ""].join(",")).join("\n"));
}
console.log(JSON.stringify(summary, null, 1));
rows.filter(r => !r.pass).forEach(r => console.log("FAIL", r.id, r.lang, JSON.stringify(r.q), r.type, "rank", r.rank, "total", r.total, r.mode, "top:", r.top.slice(0, 3).join(" ")));
const bad = rows.filter(r => (r.type === "negative" || r.type === "nonexistent") && !r.pass).length;
process.exit(summary.exact_top1.pct === 100 && summary.labelled_top5.pct >= 95 && !bad ? 0 : 1);
