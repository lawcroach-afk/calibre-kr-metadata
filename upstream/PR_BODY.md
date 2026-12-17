# PR title

Add Korea metadata source (도서관 정보나루 + National Assembly Library)

# PR body (draft)

This adds a metadata source for Korean books, which calibre currently
has no good coverage for: Google Books/Amazon frequently miss Korean
editions or return romanised/incomplete records.

The source uses two Korean public APIs, each with the user's own free
API key (configured in the plugin options; no key is bundled, keys are
never logged, and the source is inert until a key is set —
`is_configured()` returns False):

- 도서관 정보나루 (data4library.kr, National Library of Korea):
  ISBN detail lookup (`srchDtlList`), title/author search
  (`srchBooks`), cover image URLs.
- 국회도서관 자료검색 (National Assembly Library via data.go.kr):
  title search used to cross-check candidates. Its ISBN field is used
  only for cross-checking — querying it by ISBN directly was observed
  to return unrelated records.

Behaviour notes:

- ISBNs are normalised before lookup, including stripping the Korean
  5-digit addition symbol (부가기호, e.g. `979-11-306-4650-3(05100)`),
  and only exact-ISBN records are returned on the ISBN path.
- Title search returns candidates (print/e-book editions kept
  separate); exact-ISBN candidates are ordered first when an ISBN is
  known.
- Cover URLs are cached by ISBN during identify.
- The 국회도서관 XML parser handles the real
  `recode/item/name+value` response shape (verified against the live
  API; a flat-tag parser reads 0 records from it).

Key setup instructions for users are in the plugin's config help
message. Parsers are covered by offline fixture tests; the live test
block at the end of `korea.py` runs under `calibre-debug` with keys
configured.

Happy to adjust naming/placement, or to publish this as a third-party
plugin instead if a key-requiring built-in source is not wanted.
