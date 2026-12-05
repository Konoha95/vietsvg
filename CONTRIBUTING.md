# Contributing to VietSVG

Thanks for helping make AI-generated SVGs safe to ship.

## Good first contributions

- **A failing SVG**: attach a minimal SVG where the crop cuts content off, or where a broken Vietnamese word is *not* flagged (or a correct word is flagged `definite`). Minimal reproductions are the most valuable contribution.
- **Risk-tier data**: test results from other image-to-SVG models or other scripts with stacked diacritics.
- **Docs**: clearer examples, translations.

## Development

```bash
git clone https://github.com/Konoha95/vietsvg
cd vietsvg
python -m venv .venv && .venv/bin/pip install -e '.[render]'
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

## Ground rules

- Text fixes are never guessed in code. Scanners flag; humans (or a human-confirmed proofreader suggestion) fix.
- Keep the core dependency-free; rendering stays behind the `render` extra.
- Add a test for every behavior change, ideally with the exact SVG that exposed the issue.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md).
