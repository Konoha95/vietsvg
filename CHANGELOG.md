# Changelog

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
