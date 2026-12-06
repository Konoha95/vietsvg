# Changelog

## 0.3.0 — 2026-12-06

- Removed the Gemini proofreader backend (`--gemini-proofread`,
  added in 0.2.0). It never passed live verification — the provider
  returned overload errors throughout testing — so the proofreader
  surface now focuses on the Grok backend (`--grok-proofread`),
  which shares the same conservative prompt and parser.
- Deep-review fixes (each reproduced before fixing):
  - Transforms now use full matrix math (rotate/skew included), so
    rotated artwork is no longer clipped by the crop.
  - Arc bounds use the rotated ellipse box instead of unrotated
    radii around the chord midpoint.
  - Malformed path data (truncated coordinates) reports instead of
    crashing with `IndexError`.
  - Fixes are applied to parsed text nodes: XML-escaped text
    matches, `&`/`<` in replacements stay valid, attributes and
    comments are untouched, and a word stored in both NFC and NFD
    is corrected everywhere.
  - The root `viewBox` is set on the parsed root (single-quoted,
    absent, and comment-shadowed attributes all handled).
  - Sub-unit canvases keep positive viewBox dimensions instead of
    rounding to `0 0 0 0`.
  - OCR comparison treats tone-placement variants (hòa/hoà) as
    equivalent; real tone differences still flag.
  - DTD entity declarations are rejected (expansion risk).
  - `--grok-proofread` sends only flagged strings to the API.
  - Browser demo: SVG-derived text is escaped before rendering,
    active content is stripped before preview, and its crop/fix
    logic mirrors the Python fixes above.
- Test suite: 33 tests (Gemini round-trip tests removed with the
  backend; 15 review-regression tests added).

## 0.2.1 — 2026-12-06

- Fixed silent misses on NFD-encoded text (base letter + combining
  marks, which some generators emit): the diacritic scanner now
  normalizes to NFC before tier matching, so stacked/definite risks
  no longer downgrade to "review", and confirmed fixes match in any
  normalization form. A fix that matches nothing is now reported
  (`fixes_not_found`, CLI warning + exit 1) instead of silently
  shipping the broken word.
- Fixed the crop dropping wide text lines: text is never classified
  as background, a missing `fill` no longer counts as white, and the
  text-width estimate counts base characters only (combining marks
  add no width).
- Browser demo mirrors both fixes.
- `__version__` now matches the package version (it lagged at 0.1.0).
- Test suite grows from 15 to 21 tests (NFD scanning, NFD fixes,
  wide-headline crop, missing-fix reporting).

## 0.2.0 — 2026-12-06

- Gemini proofreader backend (`--gemini-proofread`, BYOK via
  `GEMINI_API_KEY`/`GOOGLE_API_KEY`, `GEMINI_MODEL` to override the
  model) alongside the Grok one; both share the same conservative
  prompt and parsing, and the two flags are mutually exclusive.
- Fixed a latent crash in the proofreader prompt assembly: the prompt
  text contained a literal `{}` that `str.format` would have rejected,
  so the first real proofread call would have failed. Prompt strings
  are now substituted by token replacement, covered by round-trip
  tests for both backends.
- Test suite grows from 8 to 15 tests (suggestion parsing, Gemini
  request shape and key handling, Grok round-trip).

## 0.1.0 — 2026-12-05

First public release, packaged from the finishing tool used daily since
2026-12-04 for Unlimited-SVG conversions.

- Tight `viewBox` auto-crop from the true content bounding box
  (paths, shapes, text, transforms; full-canvas backgrounds ignored).
- Vietnamese diacritic risk scan with five tiers (`definite`, `stacked`,
  `ocr`, `digits`, `review`), calibrated on a full-diacritics test.
- Confirmed-fix application from a JSON mapping — fixes are never guessed.
- Optional Grok proofreader (BYOK via `XAI_API_KEY`) that writes fix
  suggestions for human confirmation.
- Optional PNG render proof via the `render` extra (cairosvg).
- Agent Skill (`skills/vietsvg-check`) so coding agents can run the
  finishing workflow themselves.
- Static web demo (`docs/`): drop an SVG, see the tight crop and the
  diacritic risk report in the browser, download the finished file.
  Runs fully client-side; deployable to GitHub Pages or Netlify.
