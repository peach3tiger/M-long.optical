#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Search V2.0: this file is kept so the documented command still works.

The index is now built by tools/search/build_search_index.py (full text, both languages,
two files per language). This wrapper builds the English files only:
  python3 tools/build-search-index-en.py
Prefer:  python3 tools/search/build_search_index.py && python3 tools/search/validate_search_index.py
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "search"))
import build_search_index  # noqa: E402

if __name__ == "__main__":
    sys.exit(build_search_index.main(["--lang", "en"] + sys.argv[1:]))
