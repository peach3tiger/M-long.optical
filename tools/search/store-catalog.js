#!/usr/bin/env node
/* Search V2.0: print the published frames of the store page (cua-hang.html) as JSON.
   The store page renders its collection in the browser from the CATALOG object inside
   its <script data-dc-script>. This reads that same object, so the index only lists what
   the page itself shows. Nothing is invented: name, shape and material come straight from
   CATALOG and are translated with the page's own PD helper. Prices are not exported. The id is the store page's own product route (#/product/<id>).
   Usage: node tools/search/store-catalog.js cua-hang.html [vi|en] */
"use strict";
const fs = require("fs"), vm = require("vm");
const file = process.argv[2] || "cua-hang.html";
const lang = process.argv[3] === "en" ? "en" : "vi";
const html = fs.readFileSync(file, "utf8");
const m = /<script[^>]*data-dc-script[^>]*>([\s\S]*?)<\/script>/.exec(html);
if (!m) { console.error("store-catalog: no data-dc-script in " + file); process.exit(2); }
const js = m[1].replace(/&quot;/g, '"');
const cut = js.indexOf("\nconst TXT");
if (cut < 0) { console.error("store-catalog: CATALOG block not found (const TXT marker missing)"); process.exit(2); }
const ctx = {};
vm.createContext(ctx);
vm.runInContext(js.slice(0, cut) + "\n;this.__o={CATALOG:CATALOG,PD:PD,isPlaceholderProduct:isPlaceholderProduct,isSun:isSun};", ctx, { timeout: 2000 });
const o = ctx.__o, out = [];
for (const key of Object.keys(o.CATALOG)) {
  const c = o.CATALOG[key];
  for (const p of c.items || []) {
    if (o.isPlaceholderProduct(p)) continue;
    out.push({
      id: p.id,
      season: c.label || key,
      name: o.PD.name(p, lang),
      shape: o.PD.shape(p, lang),
      material: o.PD.material(p, lang),
      sun: !!o.isSun(p)
    });
  }
}
process.stdout.write(JSON.stringify(out));
