"""Offline tests for the third-party Korea metadata source plugin.

Loads metadata-source/__init__.py with minimal calibre
stubs, so no network and no calibre install are needed:
    pytest tests/test_korea_source.py -q
"""
import importlib.util
import queue
import sys
import threading
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'metadata-source' / '__init__.py'


class FakeMetadata:
    def __init__(self, title, authors):
        self.title = title
        self.authors = authors
        self.publisher = None
        self.pubdate = None
        self.comments = None
        self.language = None
        self.identifiers = {}
        self.source_relevance = 0

    def set_identifier(self, kind, value):
        self.identifiers[kind] = value


class FakeOption:
    def __init__(self, name, type_, default, label, desc, choices=None):
        self.name, self.type, self.default = name, type_, default
        self.label, self.desc, self.choices = label, desc, choices


class FakeSource:
    prefs = {}

    def __init__(self, *a, **k):
        self._cover_cache = {}
        self.prefs = {'data4library_key': '', 'nanet_key': '', 'max_results': 10}

    def cache_identifier_to_cover_url(self, id_, url):
        self._cover_cache[id_] = url

    def cached_identifier_to_cover_url(self, id_):
        return self._cover_cache.get(id_)

    def clean_downloaded_metadata(self, mi):
        pass

    def identify_results_keygen(self, title=None, authors=None, identifiers=None):
        return lambda mi: mi.source_relevance


def load_korea():
    mods = {}
    for name in ('calibre', 'calibre.ebooks', 'calibre.ebooks.metadata',
                 'calibre.ebooks.metadata.book',
                 'calibre.ebooks.metadata.sources', 'calibre.utils'):
        mods[name] = types.ModuleType(name)
    book_base = types.ModuleType('calibre.ebooks.metadata.book.base')
    book_base.Metadata = FakeMetadata
    src_base = types.ModuleType('calibre.ebooks.metadata.sources.base')
    src_base.Option = FakeOption
    src_base.Source = FakeSource
    loc = types.ModuleType('calibre.utils.localization')
    loc._ = lambda s: s
    mods.update({
        'calibre.ebooks.metadata.book.base': book_base,
        'calibre.ebooks.metadata.sources.base': src_base,
        'calibre.utils.localization': loc,
    })
    saved = {k: sys.modules.get(k) for k in mods}
    sys.modules.update(mods)
    try:
        spec = importlib.util.spec_from_file_location('korea_source', SRC)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


korea = load_korea()

D4L_DETAIL = {'response': {'detail': [{'book': {
    'bookname': '서사의 위기', 'authors': '한병철 지음',
    'publisher': '다산초당', 'publication_year': '2023',
    'isbn13': '9791130646503', 'bookImageURL': 'https://example.invalid/c.jpg',
    'description': '설명'}}]}}
D4L_SEARCH = {'response': {'docs': [{'doc': {
    'bookname': '서사의 위기', 'authors': '한병철', 'publisher': '다산초당',
    'publication_year': '2023', 'isbn13': '9791130646503',
    'bookImageURL': 'https://example.invalid/c.jpg'}}]}}
NANET_XML = """<?xml version="1.0" encoding="UTF-8"?>
<response><body><items>
<recode>
 <item><name>자료명</name><value>서사의 위기</value></item>
 <item><name>저자명</name><value>한병철</value></item>
 <item><name>발행자</name><value>다산초당</value></item>
 <item><name>발행년도</name><value>2023</value></item>
 <item><name>ISBN</name><value>9791130646503</value></item>
 <item><name>제어번호</name><value>MONO0000000001</value></item>
 <item><name>자료형태</name><value>단행본</value></item>
</recode>
<recode>
 <item><name>자료명</name><value>서사의 위기</value></item>
 <item><name>저자명</name><value>한병철</value></item>
 <item><name>ISBN</name><value>9791130646510</value></item>
 <item><name>제어번호</name><value>MONO0000000002</value></item>
 <item><name>자료형태</name><value>전자책</value></item>
</recode>
</items></body></response>"""


class Log:
    def __init__(self):
        self.lines = []

    def __call__(self, *a):
        self.lines.append(' '.join(str(x) for x in a))

    def info(self, *a):
        self(*a)

    def error(self, *a):
        self(*a)

    def exception(self, *a):
        self(*a)


def make_plugin(**prefs):
    p = korea.Korea()
    p.prefs.update(prefs)
    return p


def test_normalize_isbn_addition_symbol_and_ambiguity():
    assert korea.normalize_isbn('979-11-306-4650-3(05100)') == '9791130646503'
    assert korea.normalize_isbn('9791130646503 05100') == '9791130646503'
    assert korea.normalize_isbn('not an isbn') is None
    assert korea.normalize_isbn('9791130646503 9788936434120') is None


def test_parse_data4library():
    detail = korea.parse_data4library_detail(D4L_DETAIL)
    assert len(detail) == 1
    c = detail[0]
    assert (c.title, c.publisher, c.year, c.isbn13) == (
        '서사의 위기', '다산초당', 2023, '9791130646503')
    assert c.cover_url.endswith('c.jpg')
    search = korea.parse_data4library_search(D4L_SEARCH)
    assert search[0].authors == ['한병철']
    assert korea.parse_data4library_detail({}) == []
    assert korea.parse_data4library_search({'response': {}}) == []


def test_parse_nanet_recode_structure():
    cands = korea.parse_nanet_xml(NANET_XML)
    assert len(cands) == 2  # print and e-book stay separate
    assert cands[0].control_no == 'MONO0000000001'
    assert cands[0].form == '단행본' and cands[1].form == '전자책'
    assert cands[0].year == 2023 and cands[0].isbn13 == '9791130646503'
    assert korea.parse_nanet_xml('<broken') == []


def test_candidate_to_metadata_mapping():
    cand = korea.parse_data4library_detail(D4L_DETAIL)[0]
    mi = korea.candidate_to_metadata(cand, relevance=3)
    assert mi.title == '서사의 위기'
    assert mi.publisher == '다산초당'
    assert mi.pubdate.year == 2023
    assert mi.identifiers == {'isbn': '9791130646503'}
    assert mi.language == 'kor'
    assert mi.source_relevance == 3


def test_identify_without_key_is_quiet_noop():
    p = make_plugin()
    assert p.is_configured() is False
    rq, log = queue.Queue(), Log()
    assert p.identify(log, rq, threading.Event(), title='서사의 위기') is None
    assert rq.empty()
    assert any('no API key' in line for line in log.lines)


def test_identify_isbn_exact_only_and_cover_cache():
    p = make_plugin(data4library_key='TESTKEY')
    p._d4l_detail = lambda isbn, timeout: (
        korea.parse_data4library_detail(D4L_DETAIL)
        + korea.parse_nanet_xml(NANET_XML)[1:])  # different ISBN: dropped
    rq, log = queue.Queue(), Log()
    err = p.identify(log, rq, threading.Event(),
                     identifiers={'isbn': '979-11-306-4650-3(05100)'})
    assert err is None
    results = list(rq.queue)
    assert len(results) == 1
    assert results[0].identifiers['isbn'] == '9791130646503'
    assert p.get_cached_cover_url(
        {'isbn': '9791130646503'}).endswith('c.jpg')
    assert 'TESTKEY' not in ' '.join(log.lines)


def test_identify_title_cross_check_dedupes():
    p = make_plugin(data4library_key='K1', nanet_key='K2')
    p._d4l_search = lambda t, a, timeout: korea.parse_data4library_search(D4L_SEARCH)
    p._nanet_search = lambda t, timeout: korea.parse_nanet_xml(NANET_XML)
    rq, log = queue.Queue(), Log()
    err = p.identify(log, rq, threading.Event(), title='서사의 위기',
                     authors=['한병철'],
                     identifiers={'isbn': '9791130646503'})
    assert err is None
    results = list(rq.queue)
    # data4library record + nanet print record share ISBN/form/title key
    # only if form matches; here forms differ ('' vs 단행본), so both plus
    # the e-book candidate remain, exact-ISBN ones first.
    assert len(results) == 3
    assert results[0].identifiers['isbn'] == '9791130646503'
    assert results[-1].identifiers['isbn'] != '9791130646503'


def test_download_cover_uses_cache():
    p = make_plugin(data4library_key='K')
    p.cache_identifier_to_cover_url('9791130646503',
                                    'https://example.invalid/c.jpg')

    class Resp:
        def read(self):
            return b'\xff\xd8jpeg-bytes'

    class Browser:
        def open_novisit(self, url, timeout=30):
            assert url.endswith('c.jpg')
            return Resp()

    p.browser = Browser()
    rq, log = queue.Queue(), Log()
    p.download_cover(log, rq, threading.Event(),
                     identifiers={'isbn': '9791130646503'})
    plugin, data = rq.get_nowait()
    assert plugin is p and data.startswith(b'\xff\xd8')


def test_plugin_metadata_and_zip_structure(tmp_path):
    assert korea.Korea.name == 'Korea'
    assert korea.Korea.version == (1, 0, 0)
    assert korea.Korea.minimum_calibre_version == (6, 0, 0)
    assert korea.Korea.capabilities == frozenset({'identify', 'cover'})
    opt_names = [o.name for o in korea.Korea.options]
    assert opt_names == ['data4library_key', 'nanet_key', 'max_results']
    import subprocess, zipfile
    subprocess.run([sys.executable,
                    str(ROOT / 'tools' / 'build_metadata_source_zip.py')],
                   check=True, capture_output=True)
    zpath = ROOT / 'dist' / 'Korea_metadata_source.zip'
    with zipfile.ZipFile(zpath) as z:
        assert z.namelist() == ['__init__.py', 'README.md']
        compile(z.read('__init__.py'), '__init__.py', 'exec')
