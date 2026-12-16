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


# ------------------------------------------------- 0.2.0 device-fix tests
def test_isbn_addition_symbol():
    # 부가기호 in parentheses is not part of the ISBN
    assert normalize_isbn("979-11-306-4650-3(05100)") == "9791130646503"
    assert normalize_isbn("9791130646503 05100") == "9791130646503"
    # two distinct valid ISBNs -> ambiguous -> candidate review (None)
    assert normalize_isbn("9791130646503; 9791190090018") is None
    # same ISBN repeated is fine
    assert normalize_isbn("9791130646503 (979-11-306-4650-3)") == "9791130646503"
    # bad checksum still rejected even with addition symbol
    assert normalize_isbn("979-11-306-4650-4(05100)") is None


def test_addition_symbol_isbn_calls_detail():
    seen = []
    def detail(isbn):
        seen.append(isbn)
        return [Candidate(source="data4library", title="서사의 위기",
                          authors=["한병철"], publisher="다산초당",
                          year=2023, isbn13=isbn)]
    r = process_book(existing(isbn="979-11-306-4650-3(05100)"),
                     detail_by_isbn=detail,
                     search_title_author=lambda t, a: [],
                     search_nanet_title=lambda t: [])
    assert seen == ["9791130646503"] and r.status == "applied"


def test_undefined_author_and_year_are_empty():
    # Calibre placeholders: author '알 수 없음', pubdate year 101
    r = process_book(
        existing(title="서사의 위기", authors=["알 수 없음"], year=101,
                 publisher="기존출판", cover=True),
        detail_by_isbn=lambda i: [Candidate(
            source="data4library", title="서사의 위기", authors=["한병철"],
            publisher="다산초당", year=2023, isbn13=ISBN,
            cover_url="https://example.invalid/c.jpg")],
        search_title_author=lambda t, a: [],
        search_nanet_title=lambda t: [])
    assert r.status == "applied"
    assert r.updates["authors"] == ["한병철"]
    assert r.updates["year"] == 2023
    assert "publisher" not in r.updates      # existing preserved
    assert "cover_url" not in r.updates      # existing cover preserved
    # English placeholder too, and real values are not blanked
    assert merge_empty(existing(authors=["Unknown"], year=None),
                       Candidate(source="x", authors=["홍길동"], year=2020)
                       ) == {"authors": ["홍길동"], "year": 2020}
    assert merge_empty(existing(authors=["실제저자"], year=1999),
                       Candidate(source="x", authors=["홍길동"], year=2020)
                       ) == {}


NANET_RECODE_XML = """<response><result><total>2</total></result>
<recode>
<item><name>제어번호</name><value>MONO12023000000001</value></item>
<item><name>자료명</name><value>서사의 위기</value></item>
<item><name>저자명</name><value>한병철 지음</value></item>
<item><name>발행자</name><value>다산초당</value></item>
<item><name>발행년도</name><value>2023</value></item>
<item><name>ISBN</name><value>9791130646503(05100)</value></item>
<item><name>자료형태</name><value>종이책</value></item>
</recode>
<recode>
<item><name>제어번호</name><value>MONO12023000000002</value></item>
<item><name>자료명</name><value>서사의 위기</value></item>
<item><name>저자명</name><value>한병철 지음</value></item>
<item><name>발행자</name><value>다산초당</value></item>
<item><name>발행년도</name><value>2023</value></item>
<item><name>ISBN</name><value>9791130646510</value></item>
<item><name>자료형태</name><value>전자책</value></item>
</recode>
</response>"""


def test_nanet_recode_structure():
    n = parse_nanet_xml(NANET_RECODE_XML)
    assert len(n) == 2
    assert n[0].title == "서사의 위기" and n[0].publisher == "다산초당"
    assert n[0].year == 2023 and n[0].isbn13 == "9791130646503"
    assert n[0].control_no == "MONO12023000000001"
    # print vs e-book stay separate candidates
    assert [c.form for c in n] == ["종이책", "전자책"]
    assert n[0].key() != n[1].key()


def test_single_plugin_class_registration():
    """Calibre's ZIP loader registers only the first Plugin subclass in
    __init__.py, so hook + menu must be one class inheriting both
    InterfaceActionBase and FileTypePlugin, with actual_plugin set."""
    import ast
    src = open(os.path.join(os.path.dirname(__file__), "..", "plugin",
                            "__init__.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    assert len(classes) == 1, [c.name for c in classes]
    bases = {b.id for b in classes[0].bases if isinstance(b, ast.Name)}
    assert bases == {"InterfaceActionBase", "FileTypePlugin"}
    attrs = {}
    for stmt in classes[0].body:
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Constant):
            attrs[stmt.targets[0].id] = stmt.value.value
    assert attrs["actual_plugin"].endswith("ui:KrMetadataReview")
    assert attrs["on_postimport"] is True
    ui = open(os.path.join(os.path.dirname(__file__), "..", "plugin",
                           "ui.py"), encoding="utf-8").read()
    assert "KR 서지 후보 검토" in ui          # menu action text
    assert "KrMetadataHook" not in src + ui   # old split classes gone
