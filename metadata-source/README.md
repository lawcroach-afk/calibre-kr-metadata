# Korea — calibre metadata source plugin for Korean books

Version 1.0.0 · Minimum calibre version: 6.0.0 · Author: lawcroach-afk · License: GPLv3

## Installation

1. Download `Korea_metadata_source.zip` (do not extract it).
2. In calibre: Preferences > Plugins > Load plugin from file, select the ZIP, and restart calibre.
3. Once listed in calibre's plugin index, it can also be installed via Preferences > Plugins > Get new plugins by searching for “Korea”.
4. Configure your API keys under Preferences > Metadata download > Korea > Configure (see below), then use calibre's normal Download metadata workflow.

A calibre metadata source plugin for Korean books, built on two Korean
public APIs. Each user supplies their own free API keys; no key is
bundled, and keys are stored only in the user's calibre configuration
and never logged.

- **도서관 정보나루 (data4library.kr)**, run by the National Library of
  Korea — ISBN detail lookup, title/author search, cover images.
- **국회도서관 자료검색 (National Assembly Library)**, via the public
  data portal (data.go.kr) — title search used to cross-check results.
  Its ISBN field is used only for cross-checking; querying it by ISBN
  directly was observed to return unrelated records, so the source
  never does that.

## Getting API keys

### 도서관 정보나루 (required for ISBN lookup and covers)

1. Sign up at <https://www.data4library.kr>.
2. Log in and go to **마이페이지 > 인증키 신청** (My page > request
   authentication key), choose a purpose of use, agree, and submit.
3. After approval (usually the next business day), copy the key from
   the same page. The free tier has a daily call limit; registering a
   server IP raises it, but is not needed for personal use.

### 국회도서관 (optional, title-search cross-check)

1. Sign up at <https://www.data.go.kr>.
2. Search for **국회 국회도서관_자료검색 서비스** and click
   **활용신청** (apply for use); fill in the form and submit.
3. After approval, copy the service key (인증키) from
   **마이페이지 > 오픈 API 이용정보**.

## Configuring calibre

Preferences > Metadata download > select **Korea** > Configure, then
paste the key(s). With no key configured the source quietly does
nothing (one line in the download log), so it is safe to leave enabled.

## How it behaves

- **ISBN present:** the ISBN is normalised first (the Korean 5-digit
  addition symbol, 부가기호, e.g. `979-11-306-4650-3(05100)`, is
  stripped). 정보나루 detail lookup runs and only records whose ISBN
  matches exactly are returned.
- **No ISBN / no exact match:** title/author search on 정보나루 plus
  title search on 국회도서관; results are returned as candidates for
  the user to choose from. Print and e-book editions stay separate
  candidates even when they share a cover. When an ISBN is known,
  exact-ISBN candidates are ordered first.
- **Covers:** cover URLs from 정보나루 are cached by ISBN during
  identify and reused by cover download.
- Fields filled: title, authors, publisher, publication year,
  description (when present), ISBN, language (`kor`).

## Limitations

- Title-only matching is imprecise (in trials, the exact edition ranked
  first in only a minority of title/author searches), which is why
  title results are candidates, never auto-applied by this source
  beyond calibre's normal result selection.
- 국회도서관 records rarely carry cover images; covers effectively
  come from 정보나루.
- Daily API quotas apply per key; bulk metadata download for a large
  library can exhaust the free tier.
- Not yet verified against the live APIs from within calibre itself;
  parsers were verified against the real response shapes (including
  국회도서관's `recode/item/name+value` XML) in a separate personal
  plugin, and offline fixture tests are included.

---

# Korea — 칼리버 한국어 메타데이터 소스 플러그인

버전 1.0.0 · 최소 칼리버 버전 6.0.0 · 제작 lawcroach-afk · GPLv3

## 설치

1. `Korea_metadata_source.zip`을 내려받습니다(압축 해제하지 않음).
2. 칼리버 환경설정 > 플러그인 > 파일에서 플러그인 불러오기에서 ZIP을 선택하고 칼리버를 재시작합니다.
3. 플러그인 인덱스에 오르면 환경설정 > 플러그인 > 새 플러그인 받기에서 “Korea”로 검색해 설치할 수도 있습니다.
4. 아래 절차로 API 키를 발급받아 환경설정 > 메타데이터 다운로드 > Korea > 설정에 넣은 뒤, 평소 메타데이터 다운로드로 사용합니다.

한국어 책을 위한 칼리버 메타데이터 소스 플러그인입니다. 국내 공공
API 두 곳을 쓰며, 각 사용자가 자기 무료 API 키를 발급받아 넣습니다.
키는 코드에 포함되지 않고 칼리버 설정에만 저장되며 로그에 남지
않습니다.

- **도서관 정보나루 (data4library.kr)**: ISBN 상세조회, 제목·저자
  검색, 표지 이미지.
- **국회도서관 자료검색 (공공데이터포털)**: 제목 검색 교차확인용.
  ISBN 직접 조회는 무관한 결과가 나온 적이 있어 쓰지 않고, 결과에
  담긴 ISBN으로만 교차확인합니다.

## API 키 발급

### 도서관 정보나루 (ISBN 조회·표지에 필요)

1. <https://www.data4library.kr> 회원가입
2. 로그인 후 **마이페이지 > 인증키 신청**에서 이용목적 선택·동의 후 신청
3. 승인 후(보통 다음 영업일) 같은 화면에서 인증키 복사. 무료 등급은
   일일 호출 한도가 있으며, 개인 사용에는 서버 IP 등록까지는
   필요 없습니다.

### 국회도서관 (선택, 제목 검색 교차확인)

1. <https://www.data.go.kr> 회원가입
2. **국회 국회도서관_자료검색 서비스** 검색 후 **활용신청**
3. 승인 후 **마이페이지 > 오픈 API 이용정보**에서 인증키 복사

## 칼리버 설정

환경설정 > 메타데이터 다운로드 > **Korea** 선택 > 설정에서 키를
붙여넣습니다. 키가 없으면 조용히 건너뛰므로(다운로드 로그에 한 줄)
켜 둔 채로 둬도 됩니다.

## 동작 방식

- **ISBN이 있으면**: 부가기호(예: `979-11-306-4650-3(05100)`)를
  떼어 정규화한 뒤 정보나루 상세조회를 하고, ISBN이 정확히 일치하는
  기록만 돌려줍니다.
- **ISBN이 없거나 정확 일치가 없으면**: 정보나루 제목·저자 검색과
  국회도서관 제목 검색 결과를 후보로 제시합니다. 종이책과 전자책은
  표지가 같아도 별도 후보로 유지하고, ISBN을 알면 정확 일치 후보를
  앞에 둡니다.
- **표지**: 정보나루 표지 URL을 ISBN 기준으로 캐시해 표지 다운로드에
  재사용합니다.
- 채우는 항목: 제목, 저자, 출판사, 발행연도, 설명(있을 때), ISBN,
  언어(kor).

## 한계

- 제목만으로는 정확도가 낮아(시험에서 정확 판본이 1위인 경우가
  소수) 제목 결과는 후보 제시까지만 합니다.
- 국회도서관 기록에는 표지가 거의 없어 표지는 사실상 정보나루에서
  옵니다.
- 키별 일일 호출 한도가 있어 대량 일괄 조회 시 무료 등급을 소진할
  수 있습니다.
- 칼리버 안에서 실 API로 검증한 것은 아직 아니며, 파서는 실제 응답
  구조(국회도서관 `recode/item/name+value` XML 포함)로 개인용
  플러그인에서 검증했고 오프라인 fixture 테스트를 포함했습니다.
