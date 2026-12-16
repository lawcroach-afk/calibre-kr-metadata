"""Calibre integration driver, executed by calibre-debug (not pytest).

Run by tests/test_calibre_integration.py against a throwaway config
directory where the built plugin ZIP has been installed, and a
throwaway library.  It exercises the installed plugin through the
real paths a user hits:

  plugin registration (hook + menu on one class)
  -> api.add_books(run_hooks=True)  [Calibre itself calls
     postimport/postadd; this driver never calls the hooks]
     -> background lookup (API client replaced with a
        recorded-shape fake; no network, no real keys)
     -> empty fields filled in the DB, cover saved, existing kept
  -> no-ISBN book -> candidates stashed, nothing applied
  -> load_actual_plugin + do_genesis -> real QAction on a QToolBar
     -> toolbar button click -> candidate dialog (offscreen Qt)
     -> apply button click -> metadata + cover written to the DB

IMPORTANT: Portable calibre-debug runs Python optimized (-O), which
strips ``assert`` statements entirely.  Every check here therefore
goes through check(), which raises explicitly, and main() returns a
non-zero exit code on any failure.  Do not reintroduce bare asserts.

Original sample files are only read; the pytest side compares their
SHA-256 before/after.

Usage: calibre-debug -e integration_driver.py -- EPUB PDF NOISBN_EPUB
       COVER_PNG LIBRARY_DIR
Prints one JSON line with the verified facts on success.
"""
import os
import sys

# Must be set before any Qt import so the candidate dialog can be
# created without a display (Portable/headless runs).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
import struct
import time
import traceback
import zlib
from pathlib import Path

ISBN = "9791190090018"
TITLE = "합성 회귀 도서"
AUTHOR = "합성 저자"
PUBLISHER = "합성출판"
YEAR = 2020


class CheckFailed(Exception):
    pass


def check(condition, message):
    """Explicit check: survives python -O, unlike assert."""
    if not condition:
        raise CheckFailed(message)


def wait_for(predicate, what, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise CheckFailed("timed out waiting for: " + what)


def make_png(width=8, height=8, rgb=(200, 30, 30)):
    """Minimal valid truecolor PNG, built chunk by chunk."""
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def main(argv):
    epub, pdf, noisbn_epub, cover_png, library_dir = argv[1:6]
    cover_uri = Path(cover_png).resolve().as_uri()

    # --- installed plugin registration ---------------------------------
    from calibre.customize import FileTypePlugin, InterfaceActionBase
    from calibre.customize.ui import find_plugin
    plugin = find_plugin("KR Metadata (국내 서지 자동 조회)")
    check(plugin is not None, "plugin not registered after ZIP install")
    check(isinstance(plugin, FileTypePlugin), "hook role not registered")
    check(isinstance(plugin, InterfaceActionBase),
          "menu role not registered")
    check(callable(getattr(plugin, "postadd", None)), "postadd missing")
    check(callable(getattr(plugin, "postimport", None)),
          "postimport missing")
    check(plugin.actual_plugin.endswith("ui:KrMetadataReview"),
          "actual_plugin does not point at the review action: %r"
          % (plugin.actual_plugin,))

    import calibre_plugins.calibre_kr_metadata as pkg
    from calibre_plugins.calibre_kr_metadata import clients, pending
    from calibre_plugins.calibre_kr_metadata.core import Candidate

    def fake_candidate():
        return Candidate(source="data4library", title=TITLE,
                         authors=[AUTHOR], publisher=PUBLISHER, year=YEAR,
                         isbn13=ISBN, form="종이책", cover_url=cover_uri)

    class FakeData4Library:
        def __init__(self, key):
            check(bool(key),
                  "hook must pass the configured key to the client")

        def detail_by_isbn(self, isbn):
            check(isbn == ISBN, "detail lookup ISBN mismatch: %r" % isbn)
            return [fake_candidate()]

        def search_title_author(self, title, author):
            return [fake_candidate()]

    clients.Data4Library = FakeData4Library
    pkg.prefs["enabled"] = True
    pkg.prefs["data4library_key"] = "integration-test-key"
    pkg.prefs["nanet_key"] = ""

    # --- throwaway library, real add path ------------------------------
    from calibre.db.legacy import LibraryDatabase
    from calibre.ebooks.metadata.book.base import Metadata
    db = LibraryDatabase(library_dir)
    api = db.new_api

    def add_book(path, fmt, with_isbn=True, publisher="",
                 authors=None, year=None, cover_bytes=None):
        mi = Metadata(TITLE, authors or ["알 수 없음"])
        mi.publisher = publisher
        if year:
            from datetime import datetime, timezone
            mi.pubdate = datetime(year, 1, 1, tzinfo=timezone.utc)
        if with_isbn:
            mi.identifiers = {"isbn": ISBN}
        if cover_bytes:
            mi.cover_data = ("png", cover_bytes)
        # run_hooks=True is Calibre's own add path: it invokes the
        # file-type plugins' postimport/postadd.  The driver must not
        # call plugin.postadd itself, or a broken hook registration
        # would go unnoticed.
        added, _dups = api.add_books([(mi, {fmt: path})],
                                     add_duplicates=True,
                                     run_hooks=True, dbapi=db)
        check(bool(added), "add_books returned no id for " + path)
        return added[0]

    facts = {}

    # --- ISBN EPUB: add_books hook fills empty fields + cover ----------
    epub_id = add_book(epub, "EPUB")
    wait_for(lambda: api.get_metadata(epub_id).publisher == PUBLISHER,
             "add_books hook to fill publisher from ISBN lookup")
    mi = api.get_metadata(epub_id)
    check(mi.authors == [AUTHOR],
          "placeholder author not replaced: %r" % (mi.authors,))
    check(mi.pubdate is not None and mi.pubdate.year == YEAR,
          "pubdate year not filled: %r" % (mi.pubdate,))
    check(bool(api.cover(epub_id, as_path=False)),
          "cover not saved to DB")
    facts["epub_applied"] = True

    # --- ISBN PDF: same real add path ----------------------------------
    pdf_id = add_book(pdf, "PDF")
    wait_for(lambda: api.get_metadata(pdf_id).publisher == PUBLISHER,
             "add_books hook for PDF")
    check(bool(api.cover(pdf_id, as_path=False)), "PDF cover not saved")
    facts["pdf_applied"] = True

    # --- existing metadata/cover preserved -----------------------------
    # Complete record with its own (different) cover, added through
    # the same hook path: nothing may be overwritten.
    keep_id = add_book(epub, "EPUB", publisher="기존출판",
                       authors=["기존 저자"], year=1999,
                       cover_bytes=make_png(rgb=(30, 30, 200)))
    cover_before = api.cover(keep_id, as_path=False)
    check(bool(cover_before), "existing cover missing right after add")
    time.sleep(2.0)  # let any background job run; nothing may change
    mi = api.get_metadata(keep_id)
    check(mi.publisher == "기존출판",
          "existing publisher overwritten: %r" % mi.publisher)
    check(mi.authors == ["기존 저자"],
          "existing author overwritten: %r" % (mi.authors,))
    check(api.cover(keep_id, as_path=False) == cover_before,
          "existing cover overwritten")
    facts["existing_preserved"] = True

    # --- no ISBN: candidates only, nothing applied ---------------------
    cand_id = add_book(noisbn_epub, "EPUB", with_isbn=False)
    wait_for(lambda: bool(pending.all_pending().get(cand_id)),
             "candidates to be stashed for no-ISBN book")
    check(not api.get_metadata(cand_id).publisher,
          "metadata changed before candidate selection")
    check(not api.cover(cand_id, as_path=False),
          "cover changed before candidate selection")
    facts["candidates_stashed"] = len(pending.all_pending()[cand_id])

    # --- candidate dialog via the real toolbar button ------------------
    try:
        from qt.core import (QApplication, QDialog, QListWidget,
                             QPushButton, QTimer, QToolBar, QWidget)
    except ImportError:
        from PyQt5.Qt import (QApplication, QDialog, QListWidget,
                              QPushButton, QTimer, QToolBar, QWidget)
    app = QApplication.instance() or QApplication([sys.argv[0]])

    class GuiStub(QWidget):
        """QWidget stand-in for Calibre's Main window: InterfaceAction
        parents itself to gui and QDialog(gui) needs a QWidget, so a
        plain namespace object cannot work here."""
        def __init__(self, current_db):
            QWidget.__init__(self)
            self.current_db = current_db

    gui = GuiStub(db)
    review = plugin.load_actual_plugin(gui)
    check(review is not None, "load_actual_plugin returned None")
    review.do_genesis()  # creates review.qaction, connects genesis()
    qaction = getattr(review, "qaction", None)
    check(qaction is not None, "genesis did not create the QAction")
    check("KR 서지 후보 검토" in qaction.text(),
          "unexpected action text: %r" % qaction.text())

    toolbar = QToolBar(gui)
    toolbar.addAction(qaction)
    button = toolbar.widgetForAction(qaction)
    check(button is not None, "no toolbar button for the action")

    outcome = {}

    def interact(attempts=[0]):
        # Runs inside the modal dialog's event loop.
        try:
            dlg = QApplication.activeModalWidget()
            if not isinstance(dlg, QDialog):
                attempts[0] += 1
                if attempts[0] > 50:
                    outcome["error"] = "candidate dialog never opened"
                    return
                QTimer.singleShot(100, interact)
                return
            lst = dlg.findChild(QListWidget)
            check(lst is not None, "dialog has no candidate list")
            outcome["dialog_rows"] = lst.count()
            check(lst.count() >= 1, "candidate dialog listed no rows")
            rows = getattr(review, "rows", [])
            check(any(book_id == cand_id for book_id, _c in rows),
                  "candidate book missing from dialog rows")
            row = next(i for i, (book_id, _c) in enumerate(rows)
                       if book_id == cand_id)
            lst.setCurrentRow(row)
            apply_btn = None
            for btn in dlg.findChildren(QPushButton):
                if btn.text().startswith("선택한 후보 적용"):
                    apply_btn = btn
                    break
            check(apply_btn is not None, "apply button not found")
            apply_btn.click()  # real button -> _apply -> dlg.accept()
        except Exception:
            outcome["error"] = traceback.format_exc()
            dlg = QApplication.activeModalWidget()
            if isinstance(dlg, QDialog):
                dlg.reject()

    QTimer.singleShot(200, interact)
    button.click()  # toolbar button -> qaction.triggered -> show_dialog
    check("error" not in outcome,
          "dialog interaction failed:\n" + outcome.get("error", ""))
    check(outcome.get("dialog_rows", 0) >= 1,
          "dialog rows not recorded")
    facts["dialog_rows"] = outcome["dialog_rows"]

    mi = api.get_metadata(cand_id)
    check(mi.publisher == PUBLISHER,
          "candidate apply did not write publisher: %r" % mi.publisher)
    check(bool(api.cover(cand_id, as_path=False)),
          "candidate apply did not save cover to DB")
    check(not pending.all_pending().get(cand_id),
          "pending candidates not cleared after apply")
    facts["candidate_applied"] = True

    print(json.dumps(facts, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
