"""HTTP clients. Keys come from plugin config; never logged, never in URLs
printed anywhere (URLs are built in memory only)."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

from calibre_plugins.calibre_kr_metadata.core import (
    parse_data4library_detail, parse_data4library_search, parse_nanet_xml)

UA = {"User-Agent": "calibre-kr-metadata/0.1"}


def _get(url, params, timeout=20):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Data4Library:
    BASE = "https://data4library.kr/api"

    def __init__(self, auth_key):
        self.key = auth_key

    def detail_by_isbn(self, isbn13):
        raw = _get(f"{self.BASE}/srchDtlList",
                   {"authKey": self.key, "isbn13": isbn13,
                    "loaninfoYN": "N", "format": "json"})
        return parse_data4library_detail(json.loads(raw.decode("utf-8")))

    def search_title_author(self, title, authors):
        params = {"authKey": self.key, "title": title, "pageNo": 1,
                  "pageSize": 10, "format": "json"}
        if authors:
            params["author"] = authors[0]
        raw = _get(f"{self.BASE}/srchBooks", params)
        return parse_data4library_search(json.loads(raw.decode("utf-8")))


class Nanet:
    """국회도서관 자료검색 서비스 (data.go.kr 9720000/searchservice/basic).
    Title search only; ISBN from results is used for cross-checking."""
    URL = "https://apis.data.go.kr/9720000/searchservice/basic"

    def __init__(self, service_key):
        self.key = service_key

    def search_title(self, title):
        raw = _get(self.URL, {"serviceKey": self.key, "pageno": 1,
                              "displaylines": 10,
                              "search": f"자료명,{title}"})
        return parse_nanet_xml(raw.decode("utf-8", "replace"))
