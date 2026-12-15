#!/usr/bin/env python3
"""Search V2.2 (S11) targeted regression tests: development tests, NOT independent evidence.

Generated from published data only (store frames via store-catalog.js, page text via the
committed search indexes). Writes tools/search/tests/search-targeted-s11.json.

  python3 tools/search/tests/make_targeted.py

Case types (scored by run-independent.js):
  product           the frame itself at rank 1 (id in expect_product)
  product_conflict  the frame at rank 1 AND its contradicting attribute shown (conflict note)
  intent            an expected page in the top 5
  nonexistent       nothing presented as an exact match
  negative          zero results
"""
import json, re, subprocess, unicodedata, pathlib, itertools

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def fold(s):
    s = unicodedata.normalize("NFD", str(s).lower().replace("đ", "d"))
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def frames(lang):
    out = subprocess.run(["node", str(ROOT / "tools/search/store-catalog.js"), str(ROOT / "cua-hang.html"), lang],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def pages(lang):
    base = ROOT if lang == "vi" else ROOT / "en"
    meta = json.load(open(base / "search-index.json", encoding="utf-8"))
    body = {d["u"]: d["b"] for d in json.load(open(base / "search-body.json", encoding="utf-8"))["docs"]}
    out = {}
    for d in meta["docs"]:
        txt = " ".join([d.get("t", ""), d.get("h1", ""), d.get("d", ""), " ".join(d.get("h", [])), body.get(d["u"], "")])
        out[d["u"]] = " " + " ".join(re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", fold(txt))) + " "
    return out


cases = []


def add(lang, q, typ, cats, expect=(), **kw):
    cases.append(dict(lang=lang, q=q, type=typ, cats=cats, expect=list(expect), **kw))


# ---- 1-4. frames: every published model, attribute combinations, contradictions, wrong numbers
SHAPE = {"vi": {"round": "tròn", "square": "vuông", "cateye": "mắt mèo", "oval": "oval", "rectangle": "chữ nhật"},
         "en": {"round": "round", "square": "square", "cateye": "cat-eye", "oval": "oval", "rectangle": "rectangle"}}
MAT = {"vi": {"titanium": "titan", "acetate": "acetate", "metal": "kim loại"}, "en": {"titanium": "titanium", "acetate": "acetate", "metal": "metal"}}


def shape_of(f, lang):
    s = fold(f["shape"].split(" · ")[0])
    for k, v in SHAPE[lang].items():
        if fold(v) == s:
            return k
    return None


def mat_of(f, lang):
    m = fold(f["shape"] + " " + f["material"])
    hits = [k for k, v in MAT[lang].items() if fold(v) in m]
    return hits


for lang in ("vi", "en"):
    fr = frames(lang)
    by_model = {}
    for f in fr:
        by_model.setdefault(f["name"].split(" · ")[0], []).append(f)
    seen_brand_nums = {}
    for model, fs in by_model.items():
        ids = [f["id"] for f in fs]
        words = model.split()
        same_first = [g.split() for g in by_model if g.split()[0] == words[0]]
        brand_len = 0
        while all(len(g) > brand_len and g[brand_len] == words[brand_len] if brand_len < len(words) else False for g in same_first):
            brand_len += 1
        if brand_len >= len(words):
            continue  # the name is only the brand (BEETHOVEN · không viền, JEAN PHILIPPE JOLY · trong suốt): a brand query
        add(lang, model, "product", ["frame-model"], ["/cua-hang.html"], expect_product=ids)
        f0 = fs[0]
        sh, mats = shape_of(f0, lang), mat_of(f0, lang)
        if sh and len(cases) % 3 == 0:
            add(lang, f"{model} {SHAPE[lang][sh]}", "product", ["frame-attribute"], ["/cua-hang.html"], expect_product=ids)
        if mats and len(cases) % 3 == 1:
            add(lang, f"{model} {MAT[lang][mats[0]]}", "product", ["frame-attribute"], ["/cua-hang.html"], expect_product=ids)
        if sh and all(shape_of(f, lang) == sh for f in fs) and len(cases) % 4 == 0:
            other = [k for k in SHAPE[lang] if k != sh][len(cases) % 4]
            add(lang, f"{model} {SHAPE[lang][other]}", "product_conflict", ["frame-conflict"], ["/cua-hang.html"], expect_product=ids)
        m = re.match(r"^(.*?)(\d{3,6})$", model)
        if m:
            seen_brand_nums.setdefault(m.group(1).strip(), set()).add(m.group(2))
    allnames = " ".join(fold(f["name"]) for f in fr)
    for brand, nums in sorted(seen_brand_nums.items())[:12]:
        n = str(int(sorted(nums)[0]) + 7)
        if f" {fold(n)}" not in " " + allnames:
            add(lang, f"{brand} {n}", "nonexistent", ["frame-wrong-number"], note="model number not published for this brand")

# ---- 5-6. lens generations and indexes: label from the page text (whole phrase present or not)
P = {"vi": pages("vi"), "en": pages("en")}


def published(lang, phrase):
    ph = " " + " ".join(re.findall(r"[a-z0-9]+(?:\.[0-9]+)*", fold(phrase))) + " "
    return [u for u, t in P[lang].items() if ph in t]


# Hand-checked against the page text (S11): True = the model/generation/index is published together.
LENS_LABEL = {"Transitions Gen 7": False, "Transitions Gen 8": True, "Transitions Gen 9": False, "Transitions Gen S": True,
              "ZEISS SmartLife Individual 2": False, "ZEISS SmartLife Individual 3": True, "ZEISS SmartLife Individual 4": False,
              "Varilux Comfort Max 2": False, "Varilux Physio 3.0": True, "Varilux Physio 4.0": False, "Tokai Lutina 1.67": True,
              "Tokai Lutina 1.74": False, "Tokai 1.76": True, "Lutina 1.60": False, "Stellest 1.59": True, "Stellest 1.74": False,
              "Magic Form ST": True, "Magic Form Pro": False, "Magic Form Indoor": True, "Comfort Max 1.74": True,
              "Crizal Rock 1.67": True, "Crizal Forte": False}
LENS = ["Transitions Gen 7", "Transitions Gen 8", "Transitions Gen 9", "Transitions Gen S", "ZEISS SmartLife Individual 2",
        "ZEISS SmartLife Individual 3", "ZEISS SmartLife Individual 4", "Varilux Comfort Max 2", "Varilux Physio 3.0",
        "Varilux Physio 4.0", "Tokai Lutina 1.67", "Tokai Lutina 1.74", "Tokai 1.76", "Lutina 1.60", "Stellest 1.59",
        "Stellest 1.74", "Magic Form ST", "Magic Form Pro", "Magic Form Indoor", "Eyezen 1.74", "Comfort Max 1.74",
        "Chemi 1.76", "Crizal Rock 1.67", "Crizal Forte"]
for lang in ("vi", "en"):
    for q in LENS:
        if q not in LENS_LABEL:
            continue
        if LENS_LABEL[q]:
            fam = q.split()[-2] if len(q.split()) > 1 else q
            hit = published(lang, q) or published(lang, " ".join(q.split()[:-1]))
            if hit:
                add(lang, q, "intent", ["lens-identity"], hit[:8], note="published (hand-checked)")
        else:
            # only a nonexistent case when the family itself is published (otherwise it is a gap)
            fam = " ".join(q.split()[:-1])
            if published(lang, fam):
                add(lang, q, "nonexistent", ["lens-mismatch"], note="family published, this model/index not written next to it")

# ---- 7. customer-service vocabulary (expected pages checked to contain the topic wording)
SVC = [
 ("vi", "mở cửa ngày lễ không", ["/kinh-mat-gan-day.html", "/", "/lookbook.html"], "ngay le"),
 ("vi", "cửa hàng mở mấy giờ", ["/kinh-mat-gan-day.html", "/", "/cau-hoi-thuong-gap.html", "/do-mat-mien-phi-tron-doi.html"], "mo cua"),
 ("vi", "có cần đặt hẹn trước không", ["/cat-kinh-can-lay-ngay.html", "/cau-hoi-thuong-gap.html", "/do-mat-mien-phi-tron-doi.html", "/kinh-mat-gan-day.html"], "hen"),
 ("vi", "thanh toán bằng thẻ được không", ["/chinh-sach-thanh-toan.html"], "the"),
 ("vi", "có nhận tiền mặt không", ["/chinh-sach-thanh-toan.html"], "tien mat"),
 ("vi", "gửi kính ra nước ngoài", ["/chinh-sach-giao-hang.html"], "nuoc ngoai"),
 ("vi", "giao kính tận nhà", ["/chinh-sach-giao-hang.html"], "giao"),
 ("vi", "chỉnh gọng miễn phí", ["/chinh-sach-bao-hanh.html", "/cau-hoi-thuong-gap.html", "/cat-kinh-can-lay-ngay.html"], "chinh gong"),
 ("vi", "bảo hành gọng bao lâu", ["/chinh-sach-bao-hanh.html", "/cat-kinh-can-lay-ngay.html", "/cau-hoi-thuong-gap.html"], "bao hanh"),
 ("vi", "đổi trả trong bao nhiêu ngày", ["/chinh-sach-doi-tra.html"], "doi tra"),
 ("vi", "hoàn tiền thế nào", ["/chinh-sach-doi-tra.html", "/chinh-sach-thanh-toan.html"], "hoan tien"),
 ("vi", "đo mắt mất bao lâu", ["/do-mat-mien-phi-tron-doi.html"], "do mat"),
 ("vi", "trả tiền trực tuyến được không", ["/chinh-sach-thanh-toan.html"], "truc tuyen"),
 ("vi", "giỏ hàng trên website", ["/chinh-sach-thanh-toan.html", "/chinh-sach-bao-mat.html"], "gio hang"),
 ("en", "are you open on public holidays", ["/en/faq.html", "/en/eye-test-hanoi.html", "/en/"], "holiday"),
 ("en", "opening hours", ["/en/faq.html", "/en/eye-test-hanoi.html", "/en/"], "21:30"),
 ("en", "do I need an appointment", ["/en/eye-test-hanoi.html", "/en/faq.html", "/en/frames.html"], "appointment"),
 ("en", "can I pay by credit card", ["/en/payment-policy.html", "/en/faq.html", "/en/"], "card"),
 ("en", "do you take mastercard", ["/en/payment-policy.html", "/en/faq.html", "/en/"], "card"),
 ("en", "ship my glasses overseas", ["/en/delivery-policy.html"], "abroad"),
 ("en", "collect glasses in store", ["/en/delivery-policy.html", "/en/same-day-glasses-hanoi.html"], "collect"),
 ("en", "frame repair", ["/en/warranty-policy.html", "/en/returns-policy.html"], "repair"),
 ("en", "warranty on frames", ["/en/warranty-policy.html"], "warranty"),
 ("en", "refund policy", ["/en/returns-policy.html", "/en/payment-policy.html"], "refund"),
 ("en", "how long does an eye test take", ["/en/eye-test-hanoi.html", "/en/faq.html"], "eye test"),
 ("en", "đo mắt eye test how long", ["/en/eye-test-hanoi.html", "/en/faq.html"], "eye test"),
 ("vi", "eye test có mất phí không", ["/do-mat-mien-phi-tron-doi.html"], "do mat"),
 ("en", "kính mát sunglasses price", ["/en/sunglasses-hanoi.html", "/en/offers.html"], "sunglasses"),
 ("vi", "warranty gọng kính", ["/chinh-sach-bao-hanh.html"], "bao hanh"),
]
for lang, q, exp, _ in SVC:
    add(lang, q, "intent", ["service"] + (["mixed-language"] if re.search(r"[a-z]{3,}", fold(q)) and lang == "vi" and any(w in fold(q) for w in ("eye test", "warranty")) or (lang == "en" and re.search(r"[đăâêôơư]", q.lower())) else []), exp)

# ---- 8. equivalent price formats (expected: pages that publish that price)
PRICES = [(580000, ["580k", "580000", "580,000", "580.000đ", "580,000 VND", "580 nghìn"]),
          (850000, ["850k", "850.000đ", "850,000 VND"]),
          (1850000, ["1.85 triệu", "1tr85", "1,850,000 VND", "1.850.000đ", "1.85 million"])]
for lang in ("vi", "en"):
    for val, forms in PRICES:
        tok = f" {val} "
        exp = [u for u, t in P[lang].items() if tok in " " + " ".join(re.findall(r"\d+", t.replace(".", "").replace(",", ""))) + " "]
        if not exp:
            continue
        for f in forms:
            kw = "combo" if val == 580000 and lang == "vi" else ("ưu đãi" if lang == "vi" else "offer")
            add(lang, f"{kw} {f}", "intent", ["price-format"], exp)

# ---- 9-10. negatives (off-topic) and nonexistent brands
for lang, q in [("vi", "mua vé máy bay đi Đà Lạt"), ("vi", "sửa xe máy gần đây"), ("vi", "giá vàng hôm nay"), ("vi", "học lái xe ô tô"),
                ("en", "pizza delivery near me"), ("en", "washing machine repair"), ("en", "cheap hotel Hanoi old quarter"), ("en", "phone screen replacement")]:
    add(lang, q, "negative", ["negative"])
for lang, q in [("vi", "tròng Hoya Nulux"), ("en", "Rodenstock Impression lens"), ("en", "Nikon SeeMax"), ("vi", "gọng Ray-Ban RB5154")]:
    add(lang, q, "nonexistent", ["unpublished-brand"], note="brand not published")

out = {"_comment": "S11 targeted regression tests (development only, generated from published data by make_targeted.py; never independent evidence).",
       "rules": {"product": "rank 1 = the frame", "product_conflict": "rank 1 = the frame and its conflicting attribute is shown",
                 "intent": "an expected page in the top 5", "nonexistent": "nothing presented as an exact match", "negative": "zero results"},
       "cases": [dict(id=f"t11-{i + 1:03d}", **c) for i, c in enumerate(cases)]}
json.dump(out, open(HERE / "search-targeted-s11.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
import collections
print(len(cases), collections.Counter(c["type"] for c in cases), collections.Counter(x for c in cases for x in c["cats"]))
