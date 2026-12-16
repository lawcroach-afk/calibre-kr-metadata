"""Candidate review dialog: shows source/title/author/publisher/year/ISBN/
form/cover preview; applies only after explicit user selection, and only
into empty fields (same merge rule as the ISBN path)."""
try:
    from qt.core import (QDialog, QHBoxLayout, QLabel, QListWidget,
                         QListWidgetItem, QPushButton, QVBoxLayout)
except ImportError:
    from PyQt5.Qt import (QDialog, QHBoxLayout, QLabel, QListWidget,
                          QListWidgetItem, QPushButton, QVBoxLayout)

from calibre.gui2.actions import InterfaceAction
from calibre_plugins.calibre_kr_metadata import pending
from calibre_plugins.calibre_kr_metadata.core import Candidate, merge_empty


class KrMetadataReview(InterfaceAction):
    name = "KR Metadata 후보 검토"
    action_spec = ("KR 서지 후보 검토", None,
                   "ISBN 없는 책의 후보를 검토해 선택 적용", None)

    def genesis(self):
        self.qaction.triggered.connect(self.show_dialog)

    def show_dialog(self):
        dlg = QDialog(self.gui)
        dlg.setWindowTitle("KR 서지 후보 검토")
        layout = QVBoxLayout(dlg)
        self.list = QListWidget()
        self.rows = []
        for book_id, cands in pending.all_pending().items():
            for c in cands:
                label = (f"[{c['source']}] {c['title']} / "
                         f"{', '.join(c['authors'])} / {c['publisher']} / "
                         f"{c['year'] or ''} / ISBN {c['isbn13'] or '-'} / "
                         f"{c['form'] or '형태 미상'}")
                item = QListWidgetItem(label)
                self.list.addItem(item)
                self.rows.append((book_id, c))
        layout.addWidget(self.list)
        self.preview = QLabel("후보를 선택하면 표지 미리보기 URL이 표시됩니다.")
        layout.addWidget(self.preview)
        self.list.currentRowChanged.connect(self._preview)
        buttons = QHBoxLayout()
        apply_btn = QPushButton("선택한 후보 적용 (빈 항목만)")
        apply_btn.clicked.connect(lambda: self._apply(dlg))
        close_btn = QPushButton("닫기")
        close_btn.clicked.connect(dlg.reject)
        buttons.addWidget(apply_btn)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)
        dlg.exec()

    def _preview(self, row):
        if 0 <= row < len(self.rows):
            url = self.rows[row][1].get("cover_url") or "(표지 없음)"
            self.preview.setText(f"표지: {url}")

    def _apply(self, dlg):
        row = self.list.currentRow()
        if not (0 <= row < len(self.rows)):
            return
        book_id, c = self.rows[row]
        api = self.gui.current_db.new_api
        mi = api.get_metadata(book_id)
        existing = {
            "title": mi.title or "", "authors": list(mi.authors or []),
            "publisher": mi.publisher or "",
            "year": mi.pubdate.year if mi.pubdate else None,
            "isbn": (mi.identifiers or {}).get("isbn", ""),
            "cover": bool(api.cover(book_id, as_path=False)),
        }
        updates = merge_empty(existing, Candidate(**c))
        if updates:
            from calibre_plugins.calibre_kr_metadata import KrMetadataHook
            KrMetadataHook()._apply(api, book_id, mi, updates)
        pending.clear(book_id)
        dlg.accept()
