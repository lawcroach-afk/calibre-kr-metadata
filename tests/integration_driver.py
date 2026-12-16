"""Calibre integration driver, executed by calibre-debug (not pytest).

Run by tests/test_calibre_integration.py against a throwaway config
directory where the built plugin ZIP has been installed, and a
throwaway library.  It exercises the installed plugin end to end:

  plugin registration (hook + menu on one class)
  -> add EPUB/PDF books -> postadd hook -> background lookup
     (API client replaced with a recorded-shape fake; no network,
      no real keys)
  -> empty fields filled in the DB, cover saved, existing preserved
  -> no-ISBN book -> candidates stashed, nothing applied
  -> candidate dialog opens (offscreen Qt), rows listed
  -> applying a candidate writes metadata + cover to the DB

Each step asserts, so disabling the hook, the menu wiring, or cover
saving makes this driver fail.  Original sample files are only read;
the pytest side compares their SHA-256 before/after.

Usage: calibre-debug -e integration_driver.py -- EPUB PDF NOISBN_EPUB
       COVER_PNG LIBRARY_DIR
Prints one JSON line with the verified facts on success.
"""
import json
import sys
import time
from types import SimpleNamespace

ISBN = "9791190090018"
TITLE = "합성 회귀 도서"
AUTHOR = "합성 저자"
PUBLISHER = "합성출판"
YEAR = 2020


def wait_for(predicate, what, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError("timed out waiting for: " + what)


def main(argv):
    epub, pdf, noisbn_epub, cover_png, library_dir = argv[1:6]
    cover_uri = "file://" + cover_png

    # --- installed plugin registration ---------------------------------
    from calibre.customize import FileTypePlugin, InterfaceActionBase
    from calibre.customize.ui import find_plugin
    plugin = find_plugin("KR Metadata (국내 서지 자동 조회)")
    assert plugin is not None, "plugin not registered after ZIP install"
    assert isinstance(plugin, FileTypePlugin), "hook role not registered"
    assert isinstance(plugin, InterfaceActionBase), "menu role not registered"
    assert callable(getattr(plugin, "postadd", None)), "postadd hook missing"
    assert callable(getattr(plugin, "postimport", None))
    assert plugin.actual_plugin.endswith("ui:KrMetadataReview")

    import calibre_plugins.calibre_kr_metadata as pkg
    from calibre_plugins.calibre_kr_metadata import clients, pending, ui
    from calibre_plugins.calibre_kr_metadata.core import Candidate

    def fake_candidate():
        return Candidate(source="data4library", title=TITLE,
                         authors=[AUTHOR], publisher=PUBLISHER, year=YEAR,
                         isbn13=ISBN, form="종이책", cover_url=cover_uri)

    class FakeData4Library:
        def __init__(self, key):
            assert key, "hook must pass the configured key to the client"

        def detail_by_isbn(self, isbn):
            assert isbn == ISBN, isbn
            return [fake_candidate()]

        def search_title_author(self, title, author):
            return [fake_candidate()]

    clients.Data4Library = FakeData4Library
    pkg.prefs["enabled"] = True
    pkg.prefs["data4library_key"] = "integration-test-key"
    pkg.prefs["nanet_key"] = ""

    # --- throwaway library ---------------------------------------------
    from calibre.db.legacy import LibraryDatabase
    from calibre.ebooks.metadata.book.base import Metadata
    db = LibraryDatabase(library_dir)
    api = db.new_api

    def add_book(path, fmt, with_isbn=True, publisher=""):
        mi = Metadata(TITLE, ["알 수 없음"])
        mi.publisher = publisher
        if with_isbn:
            mi.identifiers = {"isbn": ISBN}
        added, _dups = api.add_books([(mi, {fmt: path})],
                                     add_duplicates=True)
        assert added, "add_books returned no id for " + path
        return added[0]

    facts = {}

    # --- ISBN EPUB: hook fills empty fields + saves cover --------------
    epub_id = add_book(epub, "EPUB")
    plugin.postadd(epub_id, {"EPUB": epub}, db)
    wait_for(lambda: api.get_metadata(epub_id).publisher == PUBLISHER,
             "postadd hook to fill publisher from ISBN lookup")
    mi = api.get_metadata(epub_id)
    assert mi.authors == [AUTHOR], mi.authors       # placeholder replaced
    assert mi.pubdate.year == YEAR, mi.pubdate
    assert api.cover(epub_id, as_path=False), "cover not saved to DB"
    facts["epub_applied"] = True

    # --- ISBN PDF: same hook path --------------------------------------
    pdf_id = add_book(pdf, "PDF")
    plugin.postadd(pdf_id, {"PDF": pdf}, db)
    wait_for(lambda: api.get_metadata(pdf_id).publisher == PUBLISHER,
             "postadd hook for PDF")
    assert api.cover(pdf_id, as_path=False), "PDF cover not saved"
    facts["pdf_applied"] = True

    # --- existing metadata/cover preserved -----------------------------
    keep_id = add_book(epub, "EPUB", publisher="기존출판")
    api.set_cover({keep_id: open(cover_png, "rb").read()})
    cover_before = api.cover(keep_id, as_path=False)
    plugin.postadd(keep_id, {"EPUB": epub}, db)
    time.sleep(1.0)  # let the background job run; nothing may change
    assert api.get_metadata(keep_id).publisher == "기존출판"
    assert api.cover(keep_id, as_path=False) == cover_before
    facts["existing_preserved"] = True

    # --- no ISBN: candidates only, nothing applied ---------------------
    cand_id = add_book(noisbn_epub, "EPUB", with_isbn=False)
    plugin.postadd(cand_id, {"EPUB": noisbn_epub}, db)
    wait_for(lambda: bool(pending.all_pending().get(cand_id)),
             "candidates to be stashed for no-ISBN book")
    assert not api.get_metadata(cand_id).publisher, \
        "metadata changed before candidate selection"
    assert not api.cover(cand_id, as_path=False), \
        "cover changed before candidate selection"
    facts["candidates_stashed"] = len(pending.all_pending()[cand_id])

    # --- candidate dialog: menu wiring + open + apply ------------------
    try:
        from qt.core import QApplication
    except ImportError:
        from PyQt5.Qt import QApplication
    app = QApplication.instance() or QApplication([])  # noqa: F841

    review = object.__new__(ui.KrMetadataReview)
    review.gui = SimpleNamespace(current_db=db)
    connected = []
    review.qaction = SimpleNamespace(triggered=SimpleNamespace(
        connect=lambda handler: connected.append(handler)))
    review.genesis()
    assert connected and connected[0] == review.show_dialog, \
        "candidate menu action is not wired to show_dialog"

    class HeadlessDialog(ui.QDialog):
        def exec(self):
            return 0

    ui.QDialog = HeadlessDialog
    review.show_dialog()
    assert review.list.count() >= 1, "candidate dialog listed no rows"
    assert any(book_id == cand_id for book_id, _c in review.rows)
    facts["dialog_rows"] = review.list.count()

    row = next(i for i, (book_id, _c) in enumerate(review.rows)
               if book_id == cand_id)
    review.list.setCurrentRow(row)
    review._apply(SimpleNamespace(accept=lambda: None, reject=lambda: None))
    mi = api.get_metadata(cand_id)
    assert mi.publisher == PUBLISHER, mi.publisher
    assert api.cover(cand_id, as_path=False), \
        "candidate apply did not save cover to DB"
    assert not pending.all_pending().get(cand_id), "pending not cleared"
    facts["candidate_applied"] = True

    print(json.dumps(facts, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
