#!/usr/bin/env python3
"""Independent page-text extractor for the fifth reviewer (does NOT use the search generator).
Published pages = sitemap URLs that exist, are not noindex/redirect, canonical to themselves.
Parts: title, h1, desc, heads (h2-h6), tables (one string per table row), faq (from the page's FAQPage
JSON-LD, which the E4 audit verified equals the visible FAQ), paras (p, li, dd, dt, blockquote, figcaption
outside tables, nav, header, footer)."""
import json,re,sys,pathlib
from bs4 import BeautifulSoup
R=pathlib.Path(sys.argv[1]); SITE="https://manhlongoptical.com"
DROP=[re.compile(x) for x in json.loads((R/"tools/search/search-config.json").read_text(encoding="utf-8")).get("drop_block_patterns",[])]
urls=re.findall(r"<loc>\s*"+re.escape(SITE)+r"([^<\s]*)\s*</loc>",(R/"sitemap.xml").read_text(encoding="utf-8"))
def clean(s): return re.sub(r"\s+"," ",s.replace("\xa0"," ")).strip()
out={}
for u in dict.fromkeys(urls):
    p=u.lstrip("/"); p=p+"index.html" if p=="" or p.endswith("/") else p; f=R/p
    if not f.exists(): continue
    soup=BeautifulSoup(f.read_text(encoding="utf-8"),"lxml")
    rob=soup.find("meta",attrs={"name":"robots"})
    if rob and "noindex" in rob.get("content","").lower(): continue
    if soup.find("meta",attrs={"http-equiv":re.compile("refresh",re.I)}): continue
    can=soup.find("link",rel="canonical")
    if can and can.get("href","").replace(SITE,"") not in ("",u): continue
    faq=[]
    for s in soup.find_all("script",type="application/ld+json"):
        try: j=json.loads(s.string or "")
        except Exception: continue
        stack=[j]
        while stack:
            x=stack.pop()
            if isinstance(x,list): stack.extend(x); continue
            if not isinstance(x,dict): continue
            if x.get("@type")=="FAQPage":
                for q in x.get("mainEntity",[]):
                    faq.append(clean(BeautifulSoup(q.get("name",""),"lxml").get_text(" ")))
                    a=(q.get("acceptedAnswer") or {}).get("text","")
                    faq.append(clean(BeautifulSoup(a,"lxml").get_text(" ")))
            stack.extend(v for v in x.values() if isinstance(v,(dict,list)))
    title=clean(soup.title.get_text()) if soup.title else ""
    md=soup.find("meta",attrs={"name":"description"}); desc=clean(md.get("content","")) if md else ""
    for el in soup.select("script,style,noscript,template,nav,header,footer,form,svg,iframe,[hidden],[aria-hidden=true],"
                          "[aria-label*=readcrumb],[class*=crumb],[class*=related],[class*=toc],[class*=-more],[class*=-back],[class*=cookie],[class*=cky]"): el.decompose()
    main=soup.find("main") or soup.body or soup
    h1=main.find("h1"); h1=clean(h1.get_text(" ")) if h1 else ""
    heads=[clean(h.get_text(" ")) for h in main.find_all(["h2","h3","h4","h5","h6"]) if clean(h.get_text(" "))]
    tables=[]
    for t in main.find_all("table"):
        for tr in t.find_all("tr"):
            r=" | ".join(clean(c.get_text(" ")) for c in tr.find_all(["th","td"]) if clean(c.get_text(" ")))
            if r: tables.append(r)
        t.decompose()
    # text shown to visitors only: template placeholders ({{ ... }}) are filled in by the browser
    paras=[clean(x.get_text(" ")) for x in main.find_all(["p","li","dd","dt","blockquote","figcaption"]) if clean(x.get_text(" ")) and "{{" not in x.get_text()]
    # blocks the index generator drops on purpose (search-config.json "drop_block_patterns", e.g. "Written by Alvin ·"
    # bylines) are not searchable by design, so they must not be picked as unique phrases
    paras=[x for x in paras if not any(r.search(x) for r in DROP)]
    out[u]={"lang":"en" if u.startswith("/en/") else "vi","title":title,"h1":h1,"desc":desc,"heads":heads,"tables":tables,"faq":[x for x in faq if x],"paras":paras}
json.dump(out,open(sys.argv[2],"w"),ensure_ascii=False,indent=0)
print(len(out),"pages;",sum(1 for v in out.values() if v["faq"]),"with FAQ;",sum(1 for v in out.values() if v["tables"]),"with tables")
