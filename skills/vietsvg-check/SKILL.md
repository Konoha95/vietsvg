---
name: vietsvg-check
description: Finish an AI-generated SVG for real use — tight auto-crop plus a Vietnamese diacritic risk report. Use whenever a user provides an SVG produced by an image-to-SVG model (Unlimited-SVG, vectorizers, logo generators) or asks to check/fix Vietnamese text inside an SVG.
---

# VietSVG check

AI-generated SVGs usually need two finishing steps before they can ship:
the artwork sits in the middle of an oversized canvas, and Vietnamese
text may contain broken diacritics (stacked vowel-mark + tone characters
break first; caron `ǎ` and `ë` never occur in Vietnamese).

## Workflow

1. Run `vietsvg check <file.svg>` and read the report. Tiers:
   - `definite` — character never occurs in Vietnamese; the word is wrong.
   - `stacked` — vowel mark + tone; verify every such word against the source.
   - `ocr` — `data-ocr` disagrees with the text node.
   - `digits` — verify numbers against the source image.
   - `review` — has Vietnamese diacritics; proofread by eye.
2. Confirm corrections with the user (or with an AI proofread pass via
   `--grok-proofread` when `XAI_API_KEY` is available, or
   `--gemini-proofread` when `GEMINI_API_KEY` is available). Never guess
   a fix, especially names.
3. Write confirmed fixes to `fixes.json` as `{"wrong": "right"}` and run
   `vietsvg finish <file.svg> --fix fixes.json --render`.
4. Show the user the finished SVG and the PNG proof next to the source
   image, and list every fix applied.
