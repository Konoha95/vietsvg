# VietSVG

**Vietnamese-safe finishing toolkit for AI-generated SVGs.**

Image-to-SVG models (such as Baidu's [Unlimited-SVG](https://github.com/baidu/Unlimited-SVG)) can turn a logo, diagram, or infographic into an editable SVG with real `<text>` nodes. Two things reliably go wrong for Vietnamese content:

1. **The canvas is mostly empty.** Some demos shrink the artwork into the middle of a 1024×1024 canvas, so the SVG looks tiny everywhere you use it.
2. **Vietnamese diacritics break.** Stacked diacritics (vowel mark + tone: the `ằ ầ ề ồ ờ ừ` families) are mangled, `ê`-family tones drift, and characters that never occur in Vietnamese (caron `ǎ`, `ë`) show up — we have seen `Chiuë` and `Chéu` where the source said `Chiêu`.

VietSVG finishes those files for real use:

- **Tight auto-crop** — computes the true content bounding box (paths, shapes, text, transforms; full-canvas backgrounds ignored) and rewrites the root `viewBox`. In our verification runs the auto-crop matched a hand crop within 1 unit on a logo (`244 244 536 536` vs `244 244 535 535`).
- **Diacritic risk scan** — lists every `<text>` node and flags risks by tier: `definite` (character never occurs in Vietnamese), `stacked` (vowel mark + tone — check every word), `ocr` (`data-ocr` disagrees), `digits` (verify numbers), `review` (has Vietnamese diacritics — proofread by eye).
- **Confirmed fixes only** — applies a `{wrong: right}` JSON mapping a human confirmed. VietSVG never guesses text.
- **Optional AI proofreader (Grok or Gemini)** — with your own `XAI_API_KEY` or `GEMINI_API_KEY`, asks the model to suggest fixes for flagged strings. Suggestions land in a JSON file for you to confirm; nothing is auto-applied.
- **Render proof** — optional PNG render so you can eyeball the finished file against the source image.

## Quick start

```bash
pip install vietsvg
# or from source:
git clone https://github.com/Konoha95/vietsvg && cd vietsvg && pip install -e .

vietsvg check examples/broken-vietnamese.svg
vietsvg finish examples/broken-vietnamese.svg --render
vietsvg finish logo.svg --fix fixes.json --render
XAI_API_KEY=... vietsvg finish logo.svg --grok-proofread
GEMINI_API_KEY=... vietsvg finish logo.svg --gemini-proofread   # GEMINI_MODEL overrides the default model
```

`fixes.json` is a plain mapping of confirmed corrections:

```json
{"Chiuë": "Chiêu"}
```

## Why this exists

VietSVG was born from a real workflow in December 2026: converting Vietnamese logos and diagrams with Unlimited-SVG demos, then discovering that every conversion needed the same manual finishing — crop the canvas, hunt broken diacritics word by word, fix, re-render, compare. The first version of this tool caught `Xin chao Chiuë` automatically and, with one confirmed mapping, produced a clean, correctly cropped `Xin chao Chiêu`. The full-diacritics test behind the risk tiers is documented in the code: stacked diacritics broke in nearly every instance, single tones and `đ` mostly held.

Vietnamese is spoken by ~90 million people, and AI design tools keep shipping text that is *almost* right. Almost-right text in a logo is wrong text. VietSVG is the small, honest finishing step between "the model made an SVG" and "you can ship it".

## Built with Grok

This project is developed with [Grok Build](https://grok.com/product/build) and uses the Grok API (bring your own key) for its optional proofreader; a Gemini proofreader with the same conservative prompt is available as an alternative backend. The proofreader prompt encodes the same diacritic risk tiers as the scanner, so model suggestions stay conservative: confident errors only, names never guessed.

## Web demo

Drop an SVG into the browser demo and see the tight crop plus the diacritic
risk report — everything runs locally in your browser, nothing is uploaded:
**https://konoha95.github.io/vietsvg/** · **https://vietsvg.netlify.app/**
(source in [`docs/`](docs/); the Netlify deployment is powered by
[Netlify](https://www.netlify.com)).

## Roadmap

- [x] Web demo: drop an SVG, see the crop + risk report in the browser
- [ ] Side-by-side compare view (source image vs finished SVG render)
- [ ] MCP server + Agent Skill so coding agents can finish SVGs themselves
- [ ] More scripts with stacked diacritics (Thai, Devanagari) via pluggable risk tiers
- [ ] Batch mode for folders of generated assets

## Tiếng Việt

VietSVG là công cụ hoàn thiện file SVG do AI tạo ra, chuyên cho nội dung tiếng Việt: tự cắt khung `viewBox` ôm sát nội dung, quét mọi chữ `<text>` và cảnh báo chỗ nghi sai dấu (dấu chồng như `ằ ầ ề` là nhóm rủi ro cao nhất; ký tự `ǎ`, `ë` là chắc chắn sai), áp dụng bảng sửa chữ đã được người soát xác nhận — công cụ không tự đoán chữ. Có thể bật thêm bộ soát lỗi bằng Grok hoặc Gemini (dùng API key của bạn) để nhận gợi ý sửa, vẫn phải xác nhận tay trước khi áp dụng.

## Contributing

Bug reports with a minimal SVG that crops or flags wrong are gold. See [CONTRIBUTING.md](CONTRIBUTING.md). Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE)
