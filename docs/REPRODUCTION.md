# 실기 검증 재현 안내

Calibre Portable에서 플러그인을 실제로 검증하는 절차입니다.
자동 회귀 시험(`tests/test_device_regression.py`)이 같은 범위를
합성 표본으로 재구성하므로, 실기 검증은 아래 순서로 한 번씩만
확인하면 됩니다. **원본 EPUB·PDF는 읽기 전용**으로 취급하고,
시험용 라이브러리와 원본 사본을 따로 두세요. API 키는 플러그인
설정에만 입력하고 코드·ZIP·로그·이슈/PR에 남기지 마세요.

## 준비

- Calibre Portable (검증 기준 9.20), 빈 시험 라이브러리
- 도서관 정보나루 인증키 (필수), 국회도서관 자료검색 서비스키 (선택)
- 표본: ISBN이 있는 EPUB/PDF 1건, ISBN이 없는 책 1건,
  가능하면 ISBN에 부가기호가 붙은 표기(`979-…-…(05100)`) 1건
- 추가 전 원본 파일의 SHA-256 기록

## 절차

1. **새 ZIP 설치**
   ```sh
   python tools/build_zip.py   # dist/calibre_kr_metadata.zip
   ```
   Calibre → 환경설정 → 플러그인 → 파일에서 플러그인 불러오기 →
   ZIP 선택 → Calibre 재시작. 플러그인 목록에 이 플러그인이
   하나만 등록됐는지 확인합니다(훅과 메뉴는 단일 클래스).
   플러그인 사용자 정의에서 API 키를 입력합니다.
   환경설정 → 도구 모음·메뉴에서 **KR 서지 후보 검토**를
   원하는 위치에 추가합니다.

2. **ISBN 있는 책 추가**
   책을 추가하면 백그라운드 조회가 돕니다. 기대 결과:
   - 응답 ISBN이 정확히 일치할 때만 빈 제목·저자·출판사·
     발행연도가 채워짐 (저자 `알 수 없음`, 발행일 `0101-01-01`은
     빈 값으로 취급)
   - 기존 서지와 기존 표지는 그대로 유지
   - 표지가 비어 있을 때만 같은 ISBN의 표지가 적용됨
   - 부가기호 표기에서도 본 ISBN으로 상세조회가 호출됨
   - 조회 실패·ISBN 불일치 시 기존 값 유지

3. **ISBN 없는 책 추가 → 후보 메뉴 열기**
   자동 적용 없이 후보만 모입니다. **KR 서지 후보 검토** 메뉴를
   열어 후보마다 출처·제목·저자·출판사·발행연도·ISBN·
   판본/자료 형태·표지 미리보기가 보이는지 확인합니다.
   종이책과 전자책은 별개 후보여야 합니다.
   **후보를 선택해 적용하기 전에는 서지와 표지가 바뀌지
   않아야 합니다.**

4. **중복 방지**
   같은 책에 다른 형식(EPUB↔PDF)을 추가하거나 재시도해도
   조회·적용이 중복되지 않는지 확인합니다.

5. **원본 무결성**
   추가 전후 원본 EPUB·PDF의 SHA-256이 모두 일치하는지
   확인합니다. 변경은 라이브러리 서지 레코드와 별도 표지
   파일에만 있어야 합니다.

## 자동 회귀 시험

전체 검증 명령은 `pytest`입니다.

```sh
python -m pytest tests/ -q
```

`python -m unittest discover -s tests`는 unittest 스타일 클래스만
수집하므로 기존 pytest 스타일 시험(`tests/test_core.py`)이 빠집니다.
부분 실행으로만 쓰고, 전체 검증으로 대체하지 마세요.

- 합성 EPUB/PDF를 코드로 생성해 ISBN 일치 빈 항목 채움, 기존
  서지·표지 보존, 후보 선택 전 무변경, 부가기호 ISBN,
  국회도서관 `recode/item/name+value` 파싱, 원본 해시 불변을
  검증합니다. 표본 자체도 파싱해 EPUB의 ISBN·제목·저자와 PDF의
  한글 제목·저자가 그대로 읽히는지 확인합니다.
- Calibre 실기 자동화는 선택형 통합 시험이 맡습니다. 설치된
  플러그인으로 실제 책 추가(`add_books(run_hooks=True)`, 훅 직접
  호출 없음) → 도구 모음 버튼 클릭 → 후보 창 열기 → 적용 버튼
  클릭 → 표지·DB·원본 해시 대조까지 검사하므로, 훅·후보 버튼
  연결·표지 저장이 끊기면 실패합니다. 드라이버의 검사는
  `assert`가 아니라 명시적 `check()`라서, 최적화 모드로 도는
  Portable `calibre-debug`에서도 그대로 판정됩니다. 후보 창은
  오프스크린 Qt(`QT_QPA_PLATFORM=offscreen`)로 엽니다.
  Calibre 실행 파일이 있는 환경에서만 켜세요 (없으면 skip):
  ```sh
  CALIBRE_KR_INTEGRATION=1 python -m pytest \
      tests/test_calibre_integration.py -q
  # 실행 파일 위치가 PATH에 없으면 CALIBRE_BIN_DIR=/path/to/calibre
  ```
- 실 API 시험은 기본 skip입니다. 켜려면 키를 환경변수로만
  전달하세요(저장소에 넣지 마세요):
  ```sh
  CALIBRE_KR_LIVE=1 DATA4LIBRARY_API_KEY=... NANET_API_KEY=... \
  CALIBRE_KR_LIVE_ISBN=... CALIBRE_KR_LIVE_TITLE=... \
      python -m pytest tests/test_device_regression.py -q
  ```
  또는 저장소 밖 JSON 파일을 `CALIBRE_KR_TEST_CONFIG`로
  가리킬 수 있습니다: `{"data4library_key": "...", "nanet_key": "..."}`

## 체크리스트

- [ ] 새 ZIP 설치 후 플러그인 1개 등록, KR 서지 후보 검토 메뉴 추가 가능
- [ ] ISBN 일치: 빈 서지 항목만 채워짐, 기존 값 보존
- [ ] 빈 표지에만 표지 적용, 기존 표지 보존
- [ ] 부가기호 ISBN에서 상세조회 호출
- [ ] ISBN 없음: 후보만 표시, 선택 전 무변경, 종이책/전자책 분리
- [ ] 형식 추가·재시도 시 중복 조회·적용 없음
- [ ] 원본 EPUB·PDF SHA-256 전부 일치
- [ ] 자동 시험 전부 통과 (실 API 시험은 skip 또는 통과)
