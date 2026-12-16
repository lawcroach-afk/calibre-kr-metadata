"""Calibre KR Metadata plugin.

FileTypePlugin postadd/postimport hook -> background lookup.
Original ebook files are never opened for writing; only the library
metadata record and a separate cover image are updated.
"""
__license__ = "GPL v3"
__copyright__ = "2026, lawcroach-afk"
__docformat__ = "restructuredtext en"

import threading

from calibre.customize import FileTypePlugin, InterfaceActionBase

try:
    from calibre.utils.config import JSONConfig
    prefs = JSONConfig("plugins/calibre_kr_metadata")
    prefs.defaults["data4library_key"] = ""
    prefs.defaults["nanet_key"] = ""
    prefs.defaults["enabled"] = True
except Exception:  # pragma: no cover - outside calibre
    prefs = {"data4library_key": "", "nanet_key": "", "enabled": True}

_tracker = None


def _get_tracker():
    global _tracker
    if _tracker is None:
        from calibre_plugins.calibre_kr_metadata.core import JobTracker
        _tracker = JobTracker()
    return _tracker


class KrMetadataHook(FileTypePlugin):
    name = "KR Metadata (국내 서지 자동 조회)"
    description = ("EPUB/PDF 추가 시 정보나루 ISBN 상세조회로 빈 서지 항목만 "
                   "채우고, ISBN이 없으면 후보만 제시합니다. 원본 파일은 "
                   "수정하지 않습니다.")
    supported_platforms = ["windows", "osx", "linux"]
    author = "lawcroach-afk"
    version = (0, 1, 0)
    minimum_calibre_version = (6, 0, 0)
    file_types = {"epub", "pdf"}
    on_postimport = True

    def is_customizable(self):
        return True

    def config_widget(self):
        from calibre_plugins.calibre_kr_metadata.config import ConfigWidget
        return ConfigWidget()

    def save_settings(self, config_widget):
        config_widget.save_settings()

    # -- hooks ------------------------------------------------------------
    def postadd(self, book_id, fmt_map, db):
        self._enqueue(book_id, db)

    def postimport(self, book_id, book_format, db):
        # Format added to an existing record: tracker dedupes repeats.
        self._enqueue(book_id, db)

    def _enqueue(self, book_id, db):
        if not prefs["enabled"] or not prefs["data4library_key"]:
            return
        t = threading.Thread(target=self._work, args=(book_id, db),
                             name=f"kr-metadata-{book_id}", daemon=True)
        t.start()

    def _work(self, book_id, db):
        try:
            from calibre_plugins.calibre_kr_metadata.clients import (
                Data4Library, Nanet)
            from calibre_plugins.calibre_kr_metadata.core import process_book
            api = db.new_api
            mi = api.get_metadata(book_id)
            existing = {
                "title": mi.title or "",
                "authors": list(mi.authors or []),
                "publisher": mi.publisher or "",
                "year": mi.pubdate.year if mi.pubdate else None,
                "isbn": (mi.identifiers or {}).get("isbn", ""),
                "cover": bool(api.cover(book_id, as_path=False))
                if hasattr(api, "cover") else False,
            }
            d4l = Data4Library(prefs["data4library_key"])
            nanet = Nanet(prefs["nanet_key"]) if prefs["nanet_key"] else None
            result = process_book(
                existing,
                detail_by_isbn=d4l.detail_by_isbn,
                search_title_author=d4l.search_title_author,
                search_nanet_title=(nanet.search_title if nanet
                                    else lambda title: []),
                tracker=_get_tracker(),
                book_key=str(book_id))
            if result.status == "applied" and result.updates:
                self._apply(api, book_id, mi, result.updates)
            elif result.status == "candidates" and result.candidates:
                self._stash_candidates(book_id, result.candidates)
        except Exception:
            pass  # never break book adding; keys/exceptions are not logged

    def _apply(self, api, book_id, mi, updates):
        from datetime import datetime, timezone
        if "title" in updates:
            mi.title = updates["title"]
        if "authors" in updates:
            mi.authors = updates["authors"]
        if "publisher" in updates:
            mi.publisher = updates["publisher"]
        if "year" in updates:
            mi.pubdate = datetime(updates["year"], 1, 1, tzinfo=timezone.utc)
        api.set_metadata(book_id, mi)
        cover_url = updates.get("cover_url")
        if cover_url:
            import urllib.request
            with urllib.request.urlopen(cover_url, timeout=20) as r:
                data = r.read()
            if data:
                api.set_cover({book_id: data})

    def _stash_candidates(self, book_id, candidates):
        """Candidates wait for explicit user choice in the review dialog;
        nothing is applied here."""
        from calibre_plugins.calibre_kr_metadata import pending
        pending.put(book_id, [c.to_dict() for c in candidates])


class KrMetadataReviewBase(InterfaceActionBase):
    name = "KR Metadata 후보 검토"
    description = "ISBN 없는 책의 서지 후보를 검토해 선택 적용합니다."
    supported_platforms = ["windows", "osx", "linux"]
    author = "lawcroach-afk"
    version = (0, 1, 0)
    minimum_calibre_version = (6, 0, 0)
    actual_plugin = "calibre_plugins.calibre_kr_metadata.ui:KrMetadataReview"

    def is_customizable(self):
        return True

    def config_widget(self):
        from calibre_plugins.calibre_kr_metadata.config import ConfigWidget
        return ConfigWidget()

    def save_settings(self, config_widget):
        config_widget.save_settings()
