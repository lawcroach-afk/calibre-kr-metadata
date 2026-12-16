"""Pure-Python core: no calibre imports, fully unit-testable.

Safety invariants
-----------------
* Original EPUB/PDF files are never opened for writing anywhere in this
  plugin; only the library metadata record and a separate cover are touched.
* Auto-apply happens ONLY on an exact ISBN match, and only into empty fields.
* Without an ISBN nothing is applied; candidates are returned for the user
  to choose from.
* API keys are passed in by the caller (plugin config) and are never logged.
"""
from __future__ import annotations

import hashlib
import re
import threading
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, asdict
from typing import Callable, Iterable, Optional


# ---------------------------------------------------------------- ISBN utils
def normalize_isbn(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = re.sub(r"[^0-9Xx]", "", str(raw)).upper()
    if len(s) == 13 and s.isdigit() and _isbn13_ok(s):
        return s
    if len(s) == 10 and _isbn10_ok(s):
        return _isbn10_to_13(s)
    return None


def _isbn13_ok(s: str) -> bool:
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(s[:12]))
    return (10 - total % 10) % 10 == int(s[12])


def _isbn10_ok(s: str) -> bool:
    if not re.fullmatch(r"\d{9}[\dX]", s):
        return False
    total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(s))
    return total % 11 == 0


def _isbn10_to_13(s: str) -> str:
    core = "978" + s[:9]
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(core))
    return core + str((10 - total % 10) % 10)


# ------------------------------------------------------------------ candidate
@dataclass
class Candidate:
    source: str                 # 'data4library' | 'nanet'
    title: str = ""
    authors: list = field(default_factory=list)
    publisher: str = ""
    year: Optional[int] = None
    isbn13: Optional[str] = None
    form: str = ""              # 판본/자료 형태: 종이책, 전자책, ...
    cover_url: str = ""

    def key(self):
        # Print and e-book stay separate candidates even with the same cover.
        return (self.source, self.isbn13 or "", self.form, self.title)

    def to_dict(self):
        return asdict(self)


def _clean(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip(" ;")


def _year(v) -> Optional[int]:
    m = re.search(r"(1[5-9]\d\d|20\d\d)", str(v or ""))
    return int(m.group(1)) if m else None


def _authors(v) -> list:
    s = _clean(v)
    s = re.sub(r"^(지은이|저자|글)\s*[:：]?\s*", "", s)
    parts = re.split(r"\s*;\s*|\s*,\s*(?=[^,]+$)", s)
    return [p.strip() for p in parts if p.strip()]


# ------------------------------------------------------- data4library parsing
def _d4l_candidate(doc: dict) -> Candidate:
    return Candidate(
        source="data4library",
        title=_clean(doc.get("bookname")),
        authors=_authors(doc.get("authors")),
        publisher=_clean(doc.get("publisher")),
        year=_year(doc.get("publication_year")),
        isbn13=normalize_isbn(doc.get("isbn13")),
        form=_clean(doc.get("vol") or doc.get("addition_symbol") and "" or ""),
        cover_url=_clean(doc.get("bookImageURL")),
    )


def parse_data4library_detail(payload: dict) -> list:
    """srchDtlList: response.detail[].book"""
    out = []
    try:
        for item in payload["response"]["detail"]:
            book = item.get("book", item)
            out.append(_d4l_candidate(book))
    except (KeyError, TypeError, AttributeError):
        return []
    return out


def parse_data4library_search(payload: dict) -> list:
    """srchBooks: response.docs[].doc"""
    out = []
    try:
        for item in payload["response"]["docs"]:
            out.append(_d4l_candidate(item.get("doc", item)))
    except (KeyError, TypeError, AttributeError):
        return []
    return out


# --------------------------------------------------------------- nanet parsing
_NANET_TAGS = {
    "title": ("title", "자료명", "서명", "bookname"),
    "authors": ("author", "저자", "authors"),
    "publisher": ("publisher", "발행처", "출판사"),
    "year": ("pubyear", "발행연도", "publication_year", "year"),
    "isbn": ("isbn", "isbn13"),
    "form": ("form", "자료형태", "매체", "type"),
    "cover": ("cover", "표지", "image", "bookImageURL"),
}


def parse_nanet_xml(text: str) -> list:
    """국회도서관 자료검색(basic) XML. Tag names vary by record type, so map
    tolerantly. ISBN here is only for cross-checking title-search results;
    never query this API by ISBN directly (trial: unrelated results)."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    out = []
    for rec in root.iter():
        if rec.tag.rsplit("}", 1)[-1].lower() not in ("item", "record", "doc", "result"):
            continue
        vals = {}
        for child in rec:
            tag = child.tag.rsplit("}", 1)[-1].lower()
            for field_name, aliases in _NANET_TAGS.items():
                if tag in aliases and child.text:
                    vals[field_name] = child.text
        if not vals.get("title"):
            continue
        out.append(Candidate(
            source="nanet",
            title=_clean(vals.get("title")),
            authors=_authors(vals.get("authors")),
            publisher=_clean(vals.get("publisher")),
            year=_year(vals.get("year")),
            isbn13=normalize_isbn(vals.get("isbn")),
            form=_clean(vals.get("form")),
            cover_url=_clean(vals.get("cover")),
        ))
    return out


# ------------------------------------------------------------------ merging
def _is_empty(v) -> bool:
    return v is None or v == "" or v == [] or v == 0


def merge_empty(existing: dict, cand: Candidate) -> dict:
    """Return only the updates that fill empty fields. Existing values and
    an existing cover are always preserved."""
    updates = {}
    wanted = {
        "title": cand.title,
        "authors": cand.authors,
        "publisher": cand.publisher,
        "year": cand.year,
    }
    for k, v in wanted.items():
        if _is_empty(existing.get(k)) and not _is_empty(v):
            updates[k] = v
    if _is_empty(existing.get("cover")) and cand.cover_url:
        updates["cover_url"] = cand.cover_url
    return updates


def dedupe_candidates(cands: Iterable[Candidate]) -> list:
    seen, out = set(), []
    for c in cands:
        if c.key() not in seen:
            seen.add(c.key())
            out.append(c)
    return out


# ------------------------------------------------------------- dedupe of jobs
class JobTracker:
    """Prevents duplicate lookup/apply on retry or format addition.
    Keyed by (book identity, isbn-or-title fingerprint)."""

    def __init__(self):
        self._done = set()
        self._lock = threading.Lock()

    def claim(self, book_key: str, fingerprint: str) -> bool:
        k = (book_key, fingerprint)
        with self._lock:
            if k in self._done:
                return False
            self._done.add(k)
            return True

    def release(self, book_key: str, fingerprint: str):
        with self._lock:
            self._done.discard((book_key, fingerprint))


def fingerprint(isbn13: Optional[str], title: str, authors: list) -> str:
    basis = isbn13 or (title + "|" + ",".join(authors)).lower()
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


# ------------------------------------------------------------------ workflow
@dataclass
class Result:
    status: str                 # applied | candidates | no_match | failed | duplicate
    updates: dict = field(default_factory=dict)
    candidates: list = field(default_factory=list)
    reason: str = ""


def process_book(existing: dict, *,
                 detail_by_isbn: Callable[[str], list],
                 search_title_author: Callable[[str, list], list],
                 search_nanet_title: Callable[[str], list],
                 tracker: Optional[JobTracker] = None,
                 book_key: str = "") -> Result:
    """existing: {title, authors, publisher, year, isbn, cover}
    Fetchers are injected; any exception => failed, existing untouched."""
    isbn13 = normalize_isbn(existing.get("isbn"))
    fp = fingerprint(isbn13, existing.get("title", ""), existing.get("authors", []))
    if tracker is not None and not tracker.claim(book_key, fp):
        return Result("duplicate")
    try:
        if isbn13:
            cands = detail_by_isbn(isbn13)
            exact = [c for c in cands if c.isbn13 == isbn13]
            if not exact:
                return Result("no_match", reason="isbn_mismatch_or_absent")
            return Result("applied", updates=merge_empty(existing, exact[0]),
                          candidates=exact[:1])
        # No ISBN: candidates only, never auto-apply (trial accuracy low).
        cands = dedupe_candidates(
            list(search_title_author(existing.get("title", ""),
                                     existing.get("authors", [])))
            + list(search_nanet_title(existing.get("title", ""))))
        return Result("candidates", candidates=cands)
    except Exception as exc:  # API failure: preserve existing values
        if tracker is not None:
            tracker.release(book_key, fp)  # allow a later retry
        return Result("failed", reason=type(exc).__name__)
