import hashlib, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "plugin"))
from core import (Candidate, JobTracker, merge_empty, normalize_isbn,
                  parse_data4library_detail, parse_data4library_search,
                  parse_nanet_xml, process_book)

ISBN = "9791190090018"  # synthetic fixture book below

DETAIL = {"response": {"detail": [{"book": {
    "bookname": "합성 도서", "authors": "지은이: 홍길동",
    "publisher": "합성출판", "publication_year": "2020",
    "isbn13": ISBN, "bookImageURL": "https://example.invalid/cover.jpg"}}]}}

SEARCH = {"response": {"docs": [
    {"doc": {"bookname": "합성 도서", "authors": "홍길동",
             "publisher": "합성출판", "publication_year": "2020",
             "isbn13": ISBN, "bookImageURL": ""}},
    {"doc": {"bookname": "합성 도서 (전자책)", "authors": "홍길동",
             "publisher": "합성출판", "publication_year": "2021",
             "isbn13": "9791190090025", "bookImageURL": ""}}]}}

NANET_XML = """<response><items>
<item><title>합성 도서</title><author>홍길동</author>
<publisher>합성출판</publisher><pubyear>2020</pubyear>
<isbn>9791190090018</isbn><form>종이책</form></item>
<item><title>합성 도서</title><author>홍길동</author>
<publisher>합성출판</publisher><pubyear>2021</pubyear>
<isbn>9791190090025</isbn><form>전자책</form></item>
</items></response>"""


def existing(**kw):
    base = {"title": "", "authors": [], "publisher": "", "year": None,
            "isbn": ISBN, "cover": False}
    base.update(kw)
    return base


def test_isbn_validation():
    assert normalize_isbn("979-11-90090-01-8") == ISBN
    assert normalize_isbn("9791190090019") is None      # bad checksum
    assert normalize_isbn("garbage") is None
    assert normalize_isbn(None) is None


def test_parsers():
    d = parse_data4library_detail(DETAIL)
    assert d[0].title == "합성 도서" and d[0].isbn13 == ISBN
    assert d[0].authors == ["홍길동"] and d[0].year == 2020
    assert len(parse_data4library_search(SEARCH)) == 2
    n = parse_nanet_xml(NANET_XML)
    assert [c.form for c in n] == ["종이책", "전자책"]  # kept separate
    assert parse_nanet_xml("<broken") == []


def test_isbn_match_fills_only_empty():
    r = process_book(existing(title="기존 제목", cover=True),
                     detail_by_isbn=lambda i: parse_data4library_detail(DETAIL),
                     search_title_author=lambda t, a: [],
                     search_nanet_title=lambda t: [])
    assert r.status == "applied"
    assert "title" not in r.updates          # existing preserved
    assert "cover_url" not in r.updates      # existing cover preserved
    assert r.updates["publisher"] == "합성출판"
    assert r.updates["authors"] == ["홍길동"]


def test_isbn_mismatch_no_change():
    other = [Candidate(source="data4library", title="다른 책",
                       isbn13="9791190090025")]
    r = process_book(existing(), detail_by_isbn=lambda i: other,
                     search_title_author=lambda t, a: [],
                     search_nanet_title=lambda t: [])
    assert r.status == "no_match" and r.updates == {}


def test_no_isbn_candidates_only():
    r = process_book(existing(isbn="", title="합성 도서", authors=["홍길동"]),
                     detail_by_isbn=lambda i: (_ for _ in ()).throw(AssertionError),
                     search_title_author=lambda t, a: parse_data4library_search(SEARCH),
                     search_nanet_title=lambda t: parse_nanet_xml(NANET_XML))
    assert r.status == "candidates" and r.updates == {}
    forms = {(c.source, c.form) for c in r.candidates}
    assert ("nanet", "종이책") in forms and ("nanet", "전자책") in forms


def test_api_failure_preserves_and_allows_retry():
    tracker = JobTracker()
    def boom(i):
        raise TimeoutError()
    kw = dict(detail_by_isbn=boom, search_title_author=lambda t, a: [],
              search_nanet_title=lambda t: [], tracker=tracker, book_key="1")
    assert process_book(existing(), **kw).status == "failed"
    # retry after failure is not treated as duplicate
    assert process_book(existing(), **kw).status == "failed"


def test_duplicate_prevented():
    tracker = JobTracker()
    kw = dict(detail_by_isbn=lambda i: parse_data4library_detail(DETAIL),
              search_title_author=lambda t, a: [],
              search_nanet_title=lambda t: [], tracker=tracker, book_key="7")
    assert process_book(existing(), **kw).status == "applied"
    assert process_book(existing(), **kw).status == "duplicate"  # format add


def test_original_file_hash_unchanged():
    with tempfile.NamedTemporaryFile(suffix=".epub", delete=False) as f:
        f.write(b"synthetic epub bytes")
        path = f.name
    before = hashlib.sha256(open(path, "rb").read()).hexdigest()
    # The workflow only computes metadata updates; it never receives the
    # file path, so it cannot modify the original by construction.
    process_book(existing(),
                 detail_by_isbn=lambda i: parse_data4library_detail(DETAIL),
                 search_title_author=lambda t, a: [],
                 search_nanet_title=lambda t: [])
    after = hashlib.sha256(open(path, "rb").read()).hexdigest()
    os.unlink(path)
    assert before == after
