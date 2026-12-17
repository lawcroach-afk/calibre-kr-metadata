# Upstream registration checklist (kovidgoyal/calibre)

Files in this branch are laid out at their upstream paths.

## 1. New file

- `src/calibre/ebooks/metadata/sources/korea.py` — the `Korea` Source
  plugin (identify + cover, API keys as config `Option`s,
  `is_configured()` returns False until a key is set).

## 2. Register the built-in source

In `src/calibre/customize/builtins.py`, next to the other metadata
sources (currently around line 923):

```diff
 from calibre.ebooks.metadata.sources.amazon import Amazon
 from calibre.ebooks.metadata.sources.edelweiss import Edelweiss
 from calibre.ebooks.metadata.sources.google import GoogleBooks
 from calibre.ebooks.metadata.sources.google_images import GoogleImages
+from calibre.ebooks.metadata.sources.korea import Korea
 from calibre.ebooks.metadata.sources.openlibrary import OpenLibrary

-plugins += [GoogleBooks, GoogleImages, Amazon, Edelweiss, OpenLibrary]
+plugins += [GoogleBooks, GoogleImages, Amazon, Edelweiss, OpenLibrary, Korea]
```

## 3. Optional follow-ups for upstream

- Manual: mention the source and key setup in
  `manual/metadata.rst` (metadata download section).
- Translations: user-visible strings already go through `_()`.
- Live test block at the bottom of `korea.py` runs with
  `calibre-debug src/calibre/ebooks/metadata/sources/korea.py` once
  keys are configured; offline fixture tests live in
  `tests/test_korea_source.py` in this branch (not an upstream path —
  move or drop when submitting, per maintainer preference).

## 4. Submitting (not done yet — needs user approval)

1. Fork `kovidgoyal/calibre`, copy `korea.py` to the path above, apply
   the `builtins.py` change.
2. Run calibre from source, configure keys, verify identify/cover on a
   few Korean books (ISBN and title-only).
3. Open the PR with the body in `upstream/PR_BODY.md`.
4. Alternative if upstream declines a key-requiring built-in: publish
   as a third-party plugin via the MobileRead plugin index (the source
   class works unchanged as a metadata source plugin ZIP).
