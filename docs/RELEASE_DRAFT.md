# GitHub release draft (not published)

**Tag:** `korea-metadata-source-v1.0.0`
**Title:** Korea metadata source plugin 1.0.0
**Asset:** `dist/Korea_metadata_source.zip` (build with
`python tools/build_metadata_source_zip.py`)

## Release notes

First public release of **Korea**, a third-party calibre metadata
source plugin for Korean books (minimum calibre 6.0.0, GPLv3).

Downloads metadata and covers from 도서관 정보나루 (data4library.kr)
and 국회도서관 자료검색 (National Assembly Library via data.go.kr).
Each user supplies their own free API keys — see the README in the ZIP
for key signup and configuration. With no key configured the source
quietly does nothing.

Install: Preferences > Plugins > Load plugin from file, select
`Korea_metadata_source.zip`, restart calibre, then configure keys
under Preferences > Metadata download > Korea.

Note: this is separate from the personal KR 서지 hook plugin in this
repository; the metadata source works through calibre's standard
Download metadata workflow.
