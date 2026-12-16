# Search V3.0 Lite (homepage search box)

Full-text, bilingual search that runs in the visitor's browser. No external service, no
cookies, no tracking, nothing sent anywhere. V3.0 Lite replaced the V2.x engine (history below)
with three independent modules in one file of about 680 engine lines plus the dropdown UI.

| File | Role |
|---|---|
| `assets/site-search.js` | Engine (modules A/B/C) + search box behaviour. Loaded only when a visitor touches the search box. |
| `index.html`, `en/index.html` | Small loader (inline) + styles. Markup of the box is unchanged. |
| `search-index.json`, `en/search-index.json` | Title, H1, headings, description, keywords, category of each page, the store frames, and the small configuration the browser needs (format `v: 3`). |
| `search-body.json`, `en/search-body.json` | Full text in three fields: `b` paragraphs and lists, `tb` table rows (cells joined by " \| "), `fq` FAQ questions and answers. |
| `tools/search/build_search_index.py` | Generator (both languages). |
| `tools/search/store-catalog.js` | Reads the published frames of `cua-hang.html` (rendered in the browser) for the index. |
| `tools/search/search-config.json` | Excluded page parts, boilerplate rules, curated keywords, stopwords, synonym groups, aliases, lens names, frame attribute words, service topics. |
| `tools/search/validate_search_index.py` | Pre-publish checks (coverage, freshness, duplicates, broken URLs, engine stamp). |
| `tools/search/tests/coverage_v3.py` | Deterministic coverage test (see below). Uses `extract_pagetext.py` (independent page-text extractor) and `query-batch.js`. |
| `tools/search/tests/` | Earlier query sets (development data now) and the frozen held-out sets of S10 (242), S11 (220) with their runners. |
| `tools/search/ci/search-index.yml`, `ci/search-index-autogen.yml` | Proposed CI: validation only, and automatic generation via a PR. Not active. |

## V3.0 Lite architecture

Three modules; none can remove another module's results. They are merged at the end into groups.

- **A. Articles**: BM25F over title (weight 8), H1 (6), keywords (5), headings (3), description (2.5),
  URL words (2), FAQ (2), table rows (1.5), paragraphs (1), image alt (0.5). Accents are optional
  (one-to-one folding, so highlights land on the original text). A query word is matched exactly,
  then as a synonym/alias (0.8 / 1.0), by prefix only if it does not exist as typed (or is the last
  word and 3 letters or less), and by a spelling mistake (1-2 letters, swaps included) only if nothing
  else matches; never for numbers. Ranking factors, all multiplicative: share of query words on the
  page (0.25 + 0.75 x coverage); neighbouring query words standing together on the page; share of the
  query in the title/H1; share of the title that is the query; the query word for word in the text; the
  query equal to / contained in / starting the title. Off-topic: a query of up to four words with a word
  that is nowhere on the site gives no results; in Vietnamese, a page must also show evidence for half
  the words (two query words together, a multi-word term, or a word that is rare on the site).
- **B. Products**: store frames by brand and model (the whole model code typed, glued or word by word,
  beats a frame that only shares a number; without the brand only codes of 3+ characters). Published
  attributes (shape, material, sunglasses) order the frames and produce a note when the query
  contradicts them; rim and colour never reject a frame. A brand with a number it does not have gives
  "no exact match" with that brand's frames as alternatives. Lens names with a specification (index,
  generation, a number or a short tail after the name) are checked conservatively: a table cell, the
  title/H1 or a heading naming them together = verified; the same words in running text, or the index
  elsewhere on a page about the lens = informational ("no price table or page title lists ..."); neither =
  no exact match. Numbers are never changed: a number found nowhere on the site means no exact match.
- **C. Services**: `service_topics` in the config, each topic with Vietnamese and English words and its
  destination pages. The generator keeps a page only if its text uses one of the topic's words; both
  languages' words count on both homepages. Service pages come first when the query is about the service
  and no article is named in the query itself.
- **Integration**: groups in this order: frames (when the product module matched), then services or
  articles. Group headings appear only when more than one group is shown. Up to 7 results, then "show all".

## Release switches (V3.0 Core)

`features` in `search-config.json` turns parts of module B off without touching the engine code:
`products` (frame cards, model matching, attribute notes, brand lists; the generator then leaves the
frame records out of the index), `lens_checks` (lens name + specification verification and its notes)
and `spec_notices` ("no exact product match" when a number is nowhere on the site). Missing or `true` =
on (V3.0 Lite); `false` = off. **V3.0 Core ships with all three off**: articles (module A) and services
(module C) only. Frames stay findable through the store page and the frame collection pages, which the
full-text index covers; on the English box, a frame query with no English result falls back to the
Vietnamese store page, like any other query.

## Deterministic coverage test

`python3 tools/search/tests/coverage_v3.py` checks: every eligible page indexed; up to two phrases per
page that occur only in its paragraphs / table rows / FAQ (and on no other page) are retrieved; every
exact title (as published and typed without accents) is first; English optical terms; product rules do
not hide pages named after a lens or frame brand; every frame model returns that frame first and every
product link points to a real frame. Retrieval is reported apart from ranking.

## After adding, editing, renaming or removing a page

```bash
pip install -r tools/search/requirements.txt      # once (BeautifulSoup + lxml); Node.js is also needed
python3 tools/search/build_search_index.py         # rebuild both languages (≈3 s)
python3 tools/search/validate_search_index.py      # freshness, coverage, duplicates, canonical URLs, engine stamp
python3 tools/search/tests/coverage_v3.py           # V3.0 Core acceptance checks (pages, 555 phrases, 196 titles)
```

Commit the four JSON files together with the page change. The old commands
`python3 tools/build-search-index.py` and `python3 tools/build-search-index-en.py` still work
(they call the new generator for one language).

After changing `assets/site-search.js`, run `python3 tools/search/validate_search_index.py --stamp`
so both homepages load the new version (`?v=` changes, browsers fetch the new file).

## What gets indexed

Every URL in `sitemap.xml` that is not `noindex`, not a meta-refresh redirect and whose canonical
points to itself. Pages outside the sitemap (drafts, `/khuyen-mai.html`, `/trang-chu-moi.html`,
the Google verification file) are never indexed. Inside a page, `nav`, `header`, `footer`, forms,
scripts, styles, cookie banner, breadcrumbs, related-article lists, source lists, CTA and author
boxes are dropped, and so is any text block repeated on 5+ pages of the same language.

## Synonyms

Edit `synonyms` in `search-config.json`. A group must only hold words that mean the same thing
(đa tròng / progressive / multifocal / lũy tiến). Never group distinct lens products,
technologies or eye conditions. Rebuild and run the regression after any change.

## Rollback

See the release notes of the Search V2.0 change: revert the commit (all files above are
new or replaced together), or restore `index.html`, `en/index.html`, the two `search-index.json`
files and the two old generator scripts from the previous commit.


---

# Engine reference

Everything below describes the code as it is in this repository. Nothing here is a plan.

# History: V2.0 to V2.2 engine (replaced by V3.0 Lite; kept for reference)

## Architecture

```
sitemap.xml ──► build_search_index.py ──► search-index.json  (metadata, loaded first)
 *.html            (BeautifulSoup+lxml)     search-body.json   (full text, loaded second)
 cua-hang.html ──► store-catalog.js (Node)  en/ pair of both files
                                                │
visitor touches the search box ─► loader in index.html / en/index.html (inline, tiny)
                                                │  fetches assets/site-search.js?v=<hash>
                                                ▼
                                   MLSearch.Engine (client side only, no network after the 2 JSON files)
```

The engine is one file (`assets/site-search.js`, 63 KB raw / 20 KB gzip in V2.1) with three parts: text
normalisation, `Engine` (index, scoring, query processing) and the search box UI. The generator,
the validator and the tests live in `tools/search/` and are not shipped to visitors.

Download size (gzip, V2.1): VI index 27 KB + body 169 KB, EN index 24 KB + body 171 KB (the index now also carries the 177 store frames, about 3 KB gzip). A visitor loads
the pair for the language of the homepage; the other language loads only for the cross-language
fallback shown when a query has no result in the current language.

## Index schema (format version `v` in both files)

`search-index.json`: `{v, lang, src, n, conf, docs[]}`. Each doc: `u` URL, `t` title, `c` category label,
`d` meta description, `h1`, `h` headings, `a` image alt text, `k` keywords (curated in
`search-config.json` `page_keywords`, plus page keywords). `search-body.json`: `{v, lang, src, docs[]}`
with `u` and `b` (full text: paragraphs, lists, tables, FAQ answers, store catalogue lines).
`src` is a hash of the metadata file; the loader requests `search-body.json?v=<src>`, so a body file
is never paired with a different generation of the metadata.

## Extraction

Pages come from `sitemap.xml` and must not be `noindex`, not a meta-refresh redirect and must
have a canonical pointing to themselves; `exclude_files` and pages outside the sitemap are never
indexed. `nav`, `header`, `footer`, forms, scripts, cookie banner, breadcrumbs, related lists,
sources, CTA and author boxes (`exclude_selectors`) are dropped, as are `drop_block_patterns` and any text
block repeated on 5 or more pages of one language (`boilerplate`). Output is deterministic: same
pages, same bytes (`build_search_index.py --check` relies on it).

## Unicode normalisation

NFD, strip combining marks, `đ`→`d`, lower case, kept character-aligned with the original so
highlighting maps back. Consequence: queries with and without Vietnamese accents are equal.

## Query processing

1. Normalise, split into tokens; decimals like `1.67` stay one token; thousands like `1.850.000` are indexed both with and without separators.
2. Expand `aliases` (glued/split forms such as BlueGuard / Blue Guard, `magicform` → `magic form`)
   and `synonyms` groups.
3. Each token is a concept with alternatives (exact, prefix, English word forms such as lens/lenses,
   synonym, fuzzy, glued/split). Words in the STOP lists (VI and EN) are optional: they never count as required when the
   query has more than one concept.
4. A page matches in mode `all` when every required concept is found. If nothing matches, mode
   `partial` accepts pages that cover at least 0.6 of the query weight (idf weighted) with at
   least 2 required matches. Results that cover most but not all words can be appended after
   full matches as "near" items, flagged `near` and introduced by one note in the UI.
5. Vietnamese adjacency rule for 3+ plain-word queries: at least half of the adjacent word pairs must
   appear together inside one field of a page, unless a distinctive concept appears as a phrase in
   its title, H1 or keywords. This stops scattered-word coincidences on long natural-language queries.
6. Cross-language fallback: when the current language has no result, up to 5 results from the
   other language's index are shown under a note.

## Ranking

BM25F with field weights title 10, H1 8, keywords 6, headings 4, description 3, address words 2 (V2.1), body 1, image alt 0.5
(`K1 = 1.2`), plus bonuses for: exact title or H1, phrase match, dedicated page (the topic is the
page), slug focus and title bigram. Order: near items last; in `partial` mode more matched required concepts first; then score; then index order.

## Typo tolerance

The first letter must match (V2.1), and no token with a digit is ever corrected (V2.1). Edit distance 1 for words of 5-7 letters, 2 for 8 or more, and only when the word has no exact, prefix or
English word-form match. Words of 4 letters or fewer never go fuzzy, a 5-letter word never goes fuzzy
toward a word found on more than 35% of pages, and tokens starting with a digit never go fuzzy
(`xang` is not `xanh`, `1.67` is not `1.56`). When every shown result is fuzzy the UI adds a note.

## Product (store catalogue) indexing

`store-catalog.js` evaluates the same `CATALOG` object the store page renders and prints one line per
published frame: `name · shape · material`. Placeholder products are skipped (4 of 181 records).
Not indexed on purpose: prices (the page itself shows none since 11/09/2026: `price()` returns an empty
string), colours (every record carries `waysSynthetic: true`, i.e. placeholder swatches), size, weight
and fit. No attribute is ever invented; a field that is empty in `CATALOG` stays empty in the index.

## Cache invalidation

`assets/site-search.js?v=<hash>` in both homepages is stamped by `validate_search_index.py --stamp`;
the validator fails when the stamp does not match the file. JSON files are fetched with
`cache: "no-cache"` for the metadata and `?v=<src>` for the body.

## Error handling

If a JSON file fails to load or parse, the search box shows its normal "no result" state and the page
keeps working; a corrupt body triggers one reload with `cache: "reload"`. The engine never throws into
the page and never blocks the main thread on load (everything is lazy: V2.1 starts the engine and the small index when the pointer enters the search box or it is touched; the full text waits for focus or typing; nothing downloads before that, until the
visitor touches the search box).

## Performance (measured on the local test machine, Node, not on a phone)

Latency per query, 207-query regression: under 17 ms for every query. 152-query independent benchmark:
p50 0.89 ms, p95 4.01 ms, max 6.95 ms. 130-query final held-out benchmark (fixed engine): p50 1.01 ms,
p95 2.85 ms, max 9.49 ms. V2.1 (S10 release candidate): 207-query regression p95 7.5 ms, max 12.9 ms; S10 held-out (242) p50 2.1 ms, p95 13.8 ms, max 21.3 ms (Node; product identity and accent checks add work). Result list is capped at 7 shown items per page of results (`MAX`); typing is
debounced by 60 ms.

## Regression and release commands

```bash
python3 tools/search/build_search_index.py --check          # committed indexes equal a fresh build
python3 tools/search/validate_search_index.py               # stale, duplicates, coverage, canonicals, engine stamp
python3 tools/search/tests/coverage_v3.py                    # V3.0 Core release gate
node tools/search/tests/run-regression.js                   # report only, not a release gate: V2-era 207-query suite (88 exact #1, 193 top-5, 8 negatives)
                                                            # V3.0 Core measured 87/88, 192/193, 6/8 and exits 1 on 3 known cases:
                                                            # "Essilor" ranks 3rd (not 1st); "bảo hiểm xe máy" and "car insurance" return results
                                                            # (off-topic limitation, owner-accepted). Recorded in the V3.0 Core release evidence.
node tools/search/tests/run-regression.js --cases tools/search/tests/search-holdout.json
node tools/search/tests/run-independent.js --data tools/search/tests/search-heldout3-s10.json   # S10 held-out, frozen; run once per release candidate
ML_ENGINE=/path/to/other/site-search.js node tools/search/tests/run-independent.js   # compare engine versions
```

Datasets are frozen by SHA-256 (recorded in the release notes). A dataset used to tune the engine is
development data from then on: never report it as independent; write a new one.

## Search V2.1 (S10) additions

- **Question words** (`intent_cues` in `search-config.json`, per language: comparison, price, time,
  info, stock, filler) are optional and steer the ranking: comparison pages (`vs`, `so sánh`), pages
  about price or free services, service and policy pages for time and stock questions.
- **Vietnamese accents**: when the visitor types accents, the vowel itself must match the page
  (tones ignored): "vé" does not match "về", "mắt" does not match "mất". Unaccented typing works as before.
- **Vietnamese spelling swaps** (s/x, ch/tr, d/gi/r, l/n) for a word pair that appears nowhere on the
  site but does in a title or heading with one initial consonant swapped ("chiet xuat" -> "chiết suất").
- **Product identity**: `identity_families` (checked against the published text at build time; a name
  not on the site is dropped) and the store's frame brands. A family or brand followed by a model,
  generation, number or variant ("ZEISS Individual 4", "Transitions Gen 9", "BEETHOVEN 9999") must be
  published as such; otherwise the result is the **no-exact-match** state: a message, related results
  in a separate labelled section, and a contact link (internal page, not a tracked button). Numbers are
  bound to the word before them (Gen 8, Individual 3); refractive indexes only to the same page.
- **Store frames** (`p` in the index): an exact frame model returns the frame itself first, linking to
  the store page's own route `/cua-hang.html#/product/<id>` (`?lang=en` for English). A brand returns
  the store page then a few of its frames. Generic searches (titanium frames) keep guides first.
- **Confidence**: when no top result has two neighbouring query words close together (and none is
  named after the query), the list is labelled as related pages, not as a match. Partial matches must
  carry a matched word in their title, headings or keywords.

Known limits found by the S10 held-out benchmark were worked on in S11 (below).

## Search V2.2 (S11) additions

- **Frame attributes** (`frame_attributes` in `search-config.json`): shape, rim, material and
  category words in Vietnamese and English. They are read only from what the store page publishes
  (the frame name, its shape and material lines, and the sunglasses flag); nothing is added to the
  catalogue. An exact model still wins over extra words ("HUMARS 90163 rimless titanium frame").
  When a typed attribute contradicts the frame ("BEETHOVEN 1077 tròn" for a square frame), the frame is
  still shown with a note in the visitor's words ("this frame is listed as square, not “round”").
  Rim and colour are never used to reject a frame, because they are not recorded for every frame.
- **Model binding**: without a brand, a frame matches only an exact model number of three or more
  characters; a brand typed in the query that differs from the frame's brand is not an exact match.
- **Lens identity**: lens model names are in `identity_families`, coatings in `identity_coatings`.
  A refractive index counts only when it is written one or two words after the model name on the
  same page (for a coating, anywhere on the same page). A word that already exists on the site is
  not completed as a prefix ("Pro" is not "progressive"). A product named in an article with no
  price nearby is shown as "mentioned" (these pages mention it but list no price or availability),
  not as available for sale; this never says the shop does not have it.
- **Result states** (`res.state`): `exact`, `info`, `related`, `noexact`; `res.availability`: `priced`
  or `mentioned`.
- **Customer-service vocabulary** (`service_terms`): bilingual topic groups (hours, holidays,
  appointment, payment and cards, delivery and abroad, collection, repair, warranty, returns). A page
  whose title, H1 or URL carries the topic is offered; a query with a word that appears nowhere on the
  site ("pizza delivery") is not rescued.
- **Price formats** in queries: 580k, 580000, 580,000, 580.000đ, 580,000 VND, 1.5 million, 1,500,000
  VND, 1.5 triệu, 1tr5. Only the query is rewritten; a price matches only where the page prints it.
  Index numbers, prescriptions, generations and model numbers are not read as prices.
- **Switches** (`features`): `brand_list`, `attribute_notes`, `availability_notes`. Turning all three
  off gives the reduced "Option B" behaviour (article full-text search plus exact frame/lens identity).
- Targeted tests: `tests/make_targeted.py` writes `tests/search-targeted-s11.json` (development tests,
  not independent evidence). Run with
  `node tools/search/tests/run-independent.js --data tools/search/tests/search-targeted-s11.json`.

## How to add things

- **A new article or page**: add the page and its `sitemap.xml` entry (and the `/en/` twin if it exists),
  then run the three commands under "After adding, editing...". A page that is not in the sitemap is not
  indexed and appears as `not_in_sitemap` in the generator report.
- **A new lens family**: add it to `identity_families` (or a coating to `identity_coatings`); the generator keeps it only if the site publishes it.
- **A new brand or lens model**: no code change. Make sure the page title, H1 or a heading names it.
  If people type it glued or split (`CrizalRock` / `Crizal Rock`), add one entry to `aliases` in
  `search-config.json`. If a page should answer to a name it does not contain, add it to that page's
  `page_keywords`.
- **A new synonym**: add a group to `synonyms` (accent-free, lower case). Only words that mean the same
  thing; never group distinct lens lines (Magic Form ST / Indoor / Outdoor are different products).
- **A new store frame**: edit `CATALOG` on the store page as usual; the generator picks it up. Do not add
  price or colour data to the index. Renaming or removing a frame works the same way: rebuild, and the
  validator reports the index as stale until you do.
- **A new service wording**: add the word to the right topic in `service_topics` only if the site's own
  service or policy page covers that topic; if it does not, it is a content gap, not a synonym. A new
  service page: add it to the topic's `pages`; the generator drops it if its text does not use the topic's words.
- After any of these: rebuild, `validate_search_index.py`, `tests/coverage_v3.py`, and add 2-3 labelled queries for
  the new item to `tests/search-regression.json` so it stays covered.

## Automatic indexing: three different things

| Step | What it does | Who does it | File |
|---|---|---|---|
| Generation | rewrites the four JSON files from the pages | `build_search_index.py` (by hand in the content PR, or by the bot after merge) | `.github/workflows/search-index-autogen.yml` (opens one Draft PR; never pushes to main) |
| Freshness validation | fails on content defects found on a fresh build (sitemap URL without a file, duplicate URLs, broken result URLs, engine stamp, coverage test); a stale committed index fails only when the PR itself commits index files, otherwise it is a warning | `validate_search_index.py` + `tests/coverage_v3.py` | `.github/workflows/search-index.yml` (validation only, read-only) |
| Deployment | GitHub Pages publishes `main` as it is | unchanged | none (nothing new is deployed by these files) |

Both workflows are revision 2 (final review: `WORKFLOW-REVIEW.md` of the release package). The copies in
`tools/search/ci/` are the reference and must stay identical to `.github/workflows/`.

Publishing (Path A, recommended): rebuild the index in the same PR as the article, so search is current the moment
the PR is merged. Path B (safety net): if the index was not rebuilt, the check warns, and after merge the bot opens a
Draft PR `bot/search-index-<sha>`; the owner marks it Ready for review (the check then runs), and merges it. Merging
is the deployment step. Only one bot PR is open at a time; an older one is closed as superseded.

Turning it off: GitHub → Actions → the workflow → Disable workflow (reversible), or revert the activation commit.
