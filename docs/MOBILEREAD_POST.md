# MobileRead forum thread draft (do not post without user account)

**Where:** MobileRead Forums > calibre > Plugins subforum, new thread.
**Account needed:** Yes — posting a thread and attaching the ZIP requires a
MobileRead forum account. No account was created or used in preparing this.
**Attach:** `Korea_metadata_source.zip` to the first post (the plugin index
updater reads version/author/minimum calibre version from the plugin code
in the attached ZIP).

## Thread title

[Metadata Source Plugin] Korea

## First post body

**[Metadata Source Plugin] Korea**
Author: lawcroach-afk
Version: 1.0.0
Minimum calibre version: 6.0.0

Korea is a metadata source plugin for Korean books. Google Books and
Amazon frequently miss Korean editions or return romanised/incomplete
records; this plugin downloads metadata and covers from two Korean
public APIs instead:

- 도서관 정보나루 (data4library.kr, National Library of Korea) — ISBN
  detail lookup, title/author search, cover images.
- 국회도서관 자료검색 (National Assembly Library, via data.go.kr) —
  title search used to cross-check results.

Each user supplies their own free API keys (configured under
Preferences > Metadata download > Korea > Configure; setup instructions
are in the README included in the ZIP). No key is bundled, keys are
stored only in your calibre configuration and are never logged, and
the source does nothing until a key is set.

Behaviour:

- ISBN present: the ISBN is normalised (including stripping the Korean
  5-digit addition symbol, e.g. 979-11-306-4650-3(05100)) and only
  exact-ISBN records are returned.
- No ISBN / no exact match: title/author search results are returned
  as candidates; print and e-book editions stay separate.
- Covers come from 정보나루 and are cached by ISBN.

**Installation**
Download the attached ZIP file. In calibre, open Preferences > Plugins >
Load plugin from file, select the ZIP, and restart calibre. Once the
plugin is listed in calibre's plugin index, it can also be found
through Get new plugins by searching for "Korea".

For configuration and usage details, see the README included in the ZIP.

Source code and issues: https://github.com/lawcroach-afk/calibre-kr-metadata

Please report issues and suggestions in this thread.

**Version history**
- 1.0.0 — Initial release.

## Plugin index registration notes

- The index (Index of plugins sticky thread) is maintained by forum
  moderators; after the thread is posted, request inclusion in the
  Metadata Source Plugins section (the thread itself is the entry the
  Plugin Updater reads).
- Fields extracted from the plugin code: version (1.0.0), author
  (lawcroach-afk), minimum calibre version (6.0.0), platforms (all).
- Keep the attached ZIP filename stable across updates and bump
  `Korea.version` in `__init__.py` for each release so the updater
  offers the new version.
