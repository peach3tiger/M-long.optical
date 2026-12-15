#!/usr/bin/env node
/* Runs a batch of queries through the search engine: stdin = [[lang, query], ...];
   stdout = [{items:[{u,kind,pid}], mode, state, total}, ...]. Used by coverage_v3.py. */
"use strict";
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "../../..");
const S = require(process.env.ML_ENGINE || path.join(ROOT, "assets/site-search.js"));
const E = {};
for (const [l, b] of [["vi", ""], ["en", "en/"]]) {
  const e = new S.Engine(JSON.parse(fs.readFileSync(path.join(ROOT, b, "search-index.json"), "utf8")));
  e.addBody(JSON.parse(fs.readFileSync(path.join(ROOT, b, "search-body.json"), "utf8")));
  E[l] = e;
}
const qs = JSON.parse(fs.readFileSync(0, "utf8"));
const out = qs.map(([l, q]) => {
  const t0 = process.hrtime.bigint(), r = E[l].search(q), ms = Number(process.hrtime.bigint() - t0) / 1e6;
  return { items: r.items.map(x => ({ u: x.u, kind: x.kind, pid: x.pid })), mode: r.mode, state: r.state, total: r.total, ms };
});
process.stdout.write(JSON.stringify(out));
