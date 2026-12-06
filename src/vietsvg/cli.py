"""VietSVG command-line interface.

Usage:
    vietsvg check <file.svg>
    vietsvg finish <file.svg> [--fix fixes.json] [--render]
                             [--grok-proofread | --gemini-proofread]

`check` prints the diacritic risk report without modifying anything.
`finish` writes <stem>-finished.svg next to the input: tightly cropped,
with confirmed fixes applied. --grok-proofread / --gemini-proofread
additionally ask Grok (BYOK via XAI_API_KEY) or Gemini (BYOK via
GEMINI_API_KEY) for fix suggestions and write them to
<stem>-fixes.suggested.json for human confirmation; suggestions are
never applied automatically.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import analyze_svg_text, finish_svg_text


def _print_report(report: dict) -> None:
    if not report["valid"]:
        print(f"XML: INVALID - {report['error']}")
        return
    print("XML: valid")
    print(f"viewBox: {report['viewBox_before']} -> suggested {report['viewBox_suggested']}")
    print(f"Text nodes ({len(report['texts'])}):")
    for item in report["texts"]:
        print(f"  - {item['text']!r}")
        for flag in item["flags"]:
            print(f"      ! {flag}")


def cmd_check(args) -> int:
    raw = Path(args.file).read_text(encoding="utf-8")
    report = analyze_svg_text(raw)
    _print_report(report)
    return 0 if report["valid"] else 1


def _run_proofread(name: str, suggest_fixes, src: Path, report: dict) -> int:
    texts = [t["text"] for t in report["texts"]]
    try:
        suggestions = suggest_fixes(texts)
    except Exception as e:  # noqa: BLE001 - surface any proofreader failure plainly
        print(f"{name} proofread failed: {e}", file=sys.stderr)
        return 1
    sug = src.with_name(src.stem + "-fixes.suggested.json")
    sug.write_text(json.dumps(suggestions, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{name} suggestions ({len(suggestions)}): {sug}")
    print("Review them, then re-run with --fix on the confirmed subset.")
    return 0


def cmd_finish(args) -> int:
    src = Path(args.file)
    raw = src.read_text(encoding="utf-8")
    fixes = {}
    if args.fix:
        fixes = json.loads(Path(args.fix).read_text(encoding="utf-8"))
    out_raw, report = finish_svg_text(raw, fixes)
    _print_report(report)
    if not report["valid"]:
        return 1
    for wrong, right in report.get("fixes_applied", {}).items():
        print(f"fix: {wrong!r} -> {right!r}")
    for wrong in report.get("fixes_not_found", []):
        print(f"WARNING: fix not found in file, not applied: {wrong!r}",
              file=sys.stderr)
    out = src.with_name(src.stem + "-finished.svg")
    out.write_text(out_raw, encoding="utf-8")
    print(f"Wrote: {out} ({len(out_raw.encode('utf-8')):,} bytes)")
    rc = 1 if report.get("fixes_not_found") else 0

    if args.grok_proofread:
        from .grok_proofread import suggest_fixes
        if _run_proofread("Grok", suggest_fixes, src, report):
            return 1

    if args.gemini_proofread:
        from .gemini_proofread import suggest_fixes
        if _run_proofread("Gemini", suggest_fixes, src, report):
            return 1

    if args.render:
        try:
            import cairosvg
        except ImportError:
            print("Render needs cairosvg: pip install 'vietsvg[render]'", file=sys.stderr)
            return 1
        png = src.with_name(src.stem + "-finished.png")
        cairosvg.svg2png(bytestring=out_raw.encode("utf-8"), write_to=str(png),
                         output_width=1024, background_color="white")
        print(f"Rendered: {png}")
    return rc


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="vietsvg", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_check = sub.add_parser("check", help="report diacritic risks, change nothing")
    p_check.add_argument("file")
    p_check.set_defaults(func=cmd_check)
    p_finish = sub.add_parser("finish", help="crop tightly and apply confirmed fixes")
    p_finish.add_argument("file")
    p_finish.add_argument("--fix", help="JSON mapping of confirmed {wrong: right} fixes")
    p_finish.add_argument("--render", action="store_true", help="also render a PNG proof")
    proofread = p_finish.add_mutually_exclusive_group()
    proofread.add_argument("--grok-proofread", action="store_true",
                           help="ask Grok (XAI_API_KEY) for fix suggestions to confirm")
    proofread.add_argument("--gemini-proofread", action="store_true",
                           help="ask Gemini (GEMINI_API_KEY) for fix suggestions to confirm")
    p_finish.set_defaults(func=cmd_finish)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
