#!/usr/bin/env node
/* Search V2.0 regression runner.
   node tools/search/tests/run-regression.js [--cases file.json] [--before vi.json en.json] [--json out.json] [--md out.md]
   Runs every case of search-regression.json against the committed index files with the
   engine in assets/site-search.js (AFTER). With --before it also replays the old V1 homepage
   ranking (copied verbatim from index.html before V2) on the old index files (BEFORE).
   Exit code 1 if an exact case misses #1, the top-5 rate is under 95%, or a negative case
   returns results. */
"use strict";
/* S10: a store frame result (/cua-hang.html#/product/<id>) lands on the store page; URLs are compared without ?query and #hash. */
const base = u => String(u).split(/[?#]/)[0];
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "../../..");
const S = require(process.env.ML_ENGINE || path.join(ROOT, "assets/site-search.js"));
const args = process.argv.slice(2);
const opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : null; };
const cases = JSON.parse(fs.readFileSync(opt("--cases") || path.join(__dirname, "search-regression.json"), "utf8")).cases;

function engine(lang) {
  const base = lang === "en" ? path.join(ROOT, "en") : ROOT;
  const t0 = process.hrtime.bigint();
  const meta = JSON.parse(fs.readFileSync(path.join(base, "search-index.json"), "utf8"));
  const e = new S.Engine(meta);
  e.addBody(JSON.parse(fs.readFileSync(path.join(base, "search-body.json"), "utf8")));
  e.buildMs = Number(process.hrtime.bigint() - t0) / 1e6;
  return e;
}

/* ---- V1 (production before V2): verbatim logic of tim() in index.html ---- */
function boDau(s) { return s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase(); }
function timV1(data, qRaw) {
  const q = boDau(qRaw.trim());
  if (q.length < 2) return [];
  var tu = q.split(/\s+/).filter(Boolean), ra = [];
  for (var i = 0; i < data.length; i++) {
    var m = data[i], k = m.k, nt = boDau(m.t), d = 0, du = true;
    for (var j = 0; j < tu.length; j++) {
      if (k.indexOf(tu[j]) < 0) { du = false; break; }
      d += 1;
      var vt = nt.indexOf(tu[j]);
      if (vt >= 0) {
        d += 10;
        if (vt === 0 || /[^a-z0-9]/.test(nt.charAt(vt - 1))) d += 4;
        var sau = nt.charAt(vt + tu[j].length);
        if (sau === "" || /[^a-z0-9]/.test(sau)) d += 4;
      }
    }
    if (!du) continue;
    if (nt.indexOf(q) >= 0) d += 12;
    if (nt.indexOf(q) === 0) d += 20;
    ra.push({ m: m, d: d });
  }
  ra.sort(function (a, b) { return b.d - a.d; });
  return ra.slice(0, 7).map(function (x) { return x.m.u; });
}

/* Does any published page contain the query words? (for CONTENT GAP) */
function present(e, q) {
  /* The query as a phrase (accents, case and punctuation ignored) in any field of any page. */
  const P = e.parse(q);
  if (!P.toks.length) return false;
  /* V3 keeps the folded text per page in e.cmp (one entry per field); V2 kept it on each doc. */
  const phrase = P.phrase || (" " + P.toks.join(" ") + " ");
  const pages = e.cmp || e.docs.map(d => d.cmp);
  return pages.some(c => Object.values(c || {}).some(x => x.indexOf(phrase) >= 0));
}

function judge(c, urls, total) {
  const rank = urls.findIndex(u => c.expect.includes(u)) + 1;
  if (c.type === "negative") return { pass: total === 0, rank: 0 };
  if (c.type === "gap") return { pass: null, rank };
  if (c.type === "exact") return { pass: rank === 1, rank };
  return { pass: rank >= 1 && rank <= 5, rank };
}

const E = { vi: engine("vi"), en: engine("en") };
const before = opt("--before") ? { vi: JSON.parse(fs.readFileSync(args[args.indexOf("--before") + 1], "utf8")).muc, en: JSON.parse(fs.readFileSync(args[args.indexOf("--before") + 2], "utf8")).muc } : null;

const rows = [];
for (const c of cases) {
  const e = E[c.lang];
  const t0 = process.hrtime.bigint();
  const r = e.search(c.q);
  const ms = Number(process.hrtime.bigint() - t0) / 1e6;
  const urls = r.items.map(x => base(x.u));
  const a = judge(c, urls.slice(0, 7), r.total);
  const row = { id: c.id, lang: c.lang, q: c.q, type: c.type, group: c.group, expect: c.expect, after: { top: urls.slice(0, 5), total: r.total, mode: r.mode, rank: a.rank, pass: a.pass, ms: +ms.toFixed(2) }, inContent: present(e, c.q) };
  if (before) {
    const b = timV1(before[c.lang], c.q);
    const j = judge(c, b, b.length);
    row.before = { top: b.slice(0, 5), total: b.length, rank: j.rank, pass: j.pass };
  }
  if (c.type === "gap") row.status = row.inContent ? "CHECK: term found" : "CONTENT GAP";
  rows.push(row);
}

function rate(sel, k) {
  const s = rows.filter(sel), p = s.filter(r => r[k] && r[k].pass === true).length;
  return { n: s.length, pass: p, pct: s.length ? +(100 * p / s.length).toFixed(1) : 0 };
}
const labeled = r => r.type === "exact" || r.type === "intent";
const summary = {
  cases: rows.length,
  after: { exact: rate(r => r.type === "exact", "after"), top5: rate(labeled, "after"), negative: rate(r => r.type === "negative", "after"),
    p50ms: pct(rows.map(r => r.after.ms), 50), p95ms: pct(rows.map(r => r.after.ms), 95), maxms: Math.max.apply(null, rows.map(r => r.after.ms)),
    buildMs: { vi: +E.vi.buildMs.toFixed(1), en: +E.en.buildMs.toFixed(1) } },
  gaps: rows.filter(r => r.type === "gap").map(r => ({ id: r.id, q: r.q, status: r.status }))
};
if (before) summary.before = { exact: rate(r => r.type === "exact", "before"), top5: rate(labeled, "before"), negative: rate(r => r.type === "negative", "before") };
function pct(a, p) { const s = a.slice().sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(s.length * p / 100))]; }

if (opt("--json")) fs.writeFileSync(opt("--json"), JSON.stringify({ summary, rows }, null, 1));
if (opt("--md")) {
  const st = x => x == null ? "–" : x.pass === null ? "GAP" : x.pass ? "PASS" : "FAIL";
  let md = "| ID | Lang | Query | Type | Expected | BEFORE rank | BEFORE | AFTER rank | AFTER | AFTER top 3 |\n|---|---|---|---|---|---|---|---|---|---|\n";
  for (const r of rows) md += `| ${r.id} | ${r.lang} | ${r.q.replace(/\|/g, "/")} | ${r.type} | ${r.expect.slice(0, 2).join("<br>") || "—"} | ${r.before ? (r.before.rank || "–") : ""} | ${r.before ? (r.type === "gap" ? "GAP" : st(r.before)) : ""} | ${r.after.rank || "–"} | ${r.type === "gap" ? r.status : st(r.after)} | ${r.after.top.slice(0, 3).join("<br>")} |\n`;
  fs.writeFileSync(opt("--md"), md);
}
console.log(JSON.stringify(summary, null, 1));
const fails = rows.filter(r => r.after.pass === false);
fails.forEach(r => console.log("FAIL", r.id, r.lang, JSON.stringify(r.q), "rank", r.after.rank, "top:", r.after.top.slice(0, 3).join(" ")));
const ok = summary.after.exact.pct === 100 && summary.after.top5.pct >= 95 && summary.after.negative.pct === 100;
process.exit(ok ? 0 : 1);
