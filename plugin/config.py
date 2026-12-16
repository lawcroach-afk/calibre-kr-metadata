try:
    from qt.core import QCheckBox, QLabel, QLineEdit, QVBoxLayout, QWidget
except ImportError:  # older calibre
    from PyQt5.Qt import QCheckBox, QLabel, QLineEdit, QVBoxLayout, QWidget

from calibre_plugins.calibre_kr_metadata import prefs


class ConfigWidget(QWidget):
    def __init__(self):
        QWidget.__init__(self)
        layout = QVBoxLayout(self)
        self.enabled = QCheckBox("책 추가 시 자동 조회 사용")
        self.enabled.setChecked(bool(prefs["enabled"]))
        layout.addWidget(self.enabled)
        layout.addWidget(QLabel("도서관 정보나루 인증키 (data4library.kr)"))
        self.d4l = QLineEdit(prefs["data4library_key"])
        self.d4l.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addWidget(self.d4l)
        layout.addWidget(QLabel("국회도서관 자료검색 서비스키 (data.go.kr, 선택)"))
        self.nanet = QLineEdit(prefs["nanet_key"])
        self.nanet.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addWidget(self.nanet)
        layout.addWidget(QLabel(
            "키는 Calibre 설정 폴더에만 저장되며 코드·ZIP·로그에 남지 않습니다."))

    def save_settings(self):
        prefs["enabled"] = self.enabled.isChecked()
        prefs["data4library_key"] = self.d4l.text().strip()
        prefs["nanet_key"] = self.nanet.text().strip()
