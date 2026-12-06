import io
import json
import unicodedata
import unittest
from unittest import mock

from xml.etree import ElementTree

from vietsvg.core import analyze_svg_text, finish_svg_text, path_points
from vietsvg.grok_proofread import parse_suggestions, suggest_fixes

SAMPLE = """<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
<rect width="1024" height="1024" fill="white"/>
<rect x="400" y="400" width="200" height="200" fill="#1e3c78"/>
<text x="400" y="380" font-size="40" font-family="sans-serif">Xin chao Chiuë</text>
<text x="400" y="650" font-size="32" font-family="sans-serif">Hằng năm 2026</text>
</svg>"""


class TestAnalyze(unittest.TestCase):
    def test_valid_and_crop(self):
        report = analyze_svg_text(SAMPLE)
        self.assertTrue(report["valid"])
        # Content spans x 400..600 (text estimate widens it a little);
        # the crop must be far tighter than the 1024 canvas.
        vb = report["viewBox_suggested"]
        self.assertIsNotNone(vb)
        w = float(vb.split()[2])
        self.assertLess(w, 700)

    def test_definite_flag_for_e_umlaut(self):
        report = analyze_svg_text(SAMPLE)
        first = report["texts"][0]
        self.assertTrue(any(f.startswith("definite") for f in first["flags"]))

    def test_stacked_flag(self):
        report = analyze_svg_text(SAMPLE)
        second = report["texts"][1]
        self.assertTrue(any(f.startswith("stacked") for f in second["flags"]))
        self.assertTrue(any(f.startswith("digits") for f in second["flags"]))

    def test_invalid_xml(self):
        report = analyze_svg_text("<svg><unclosed>")
        self.assertFalse(report["valid"])


def _svg_with_text(text, x=100, y=100, fs=40):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
            f'<text x="{x}" y="{y}" font-size="{fs}">{text}</text></svg>')


class TestNormalization(unittest.TestCase):
    """Generators may emit NFD; tiers and fixes must not silently miss."""

    def test_nfd_stacked_still_flagged_stacked(self):
        nfd = unicodedata.normalize("NFD", "trường ằ ầ ề")
        report = analyze_svg_text(_svg_with_text(nfd))
        flags = report["texts"][0]["flags"]
        self.assertTrue(any(f.startswith("stacked") for f in flags), flags)

    def test_nfd_definite_still_flagged_definite(self):
        nfd = unicodedata.normalize("NFD", "Chiuë")
        report = analyze_svg_text(_svg_with_text(nfd))
        flags = report["texts"][0]["flags"]
        self.assertTrue(any(f.startswith("definite") for f in flags), flags)

    def test_nfd_text_still_crops(self):
        nfd = unicodedata.normalize("NFD", "Xin chào Chiêu, trường ằ ầ ề ồ ờ ừ")
        report = analyze_svg_text(_svg_with_text(nfd))
        self.assertIsNotNone(report["viewBox_suggested"])

    def test_wide_headline_is_not_background(self):
        headline = ("Chương trình khuyến mãi đặc biệt chào mừng năm mới "
                    "an khang thịnh vượng")
        report = analyze_svg_text(_svg_with_text(headline, x=20))
        self.assertIsNotNone(report["viewBox_suggested"])

    def test_nfc_fix_applies_to_nfd_file(self):
        nfd = unicodedata.normalize("NFD", "Xin chào Chiuë")
        out, report = finish_svg_text(_svg_with_text(nfd), {"Chiuë": "Chiêu"})
        self.assertIn("Chiêu", out)
        self.assertEqual(report["fixes_applied"], {"Chiuë": "Chiêu"})
        self.assertEqual(report["fixes_not_found"], [])

    def test_missing_fix_is_reported_not_silent(self):
        out, report = finish_svg_text(SAMPLE, {"KhongCo": "X"})
        self.assertEqual(report["fixes_applied"], {})
        self.assertEqual(report["fixes_not_found"], ["KhongCo"])


class TestFinish(unittest.TestCase):
    def test_applies_confirmed_fix_only(self):
        out, report = finish_svg_text(SAMPLE, {"Chiuë": "Chiêu", "KhongCo": "X"})
        self.assertIn("Xin chao Chiêu", out)
        self.assertEqual(report["fixes_applied"], {"Chiuë": "Chiêu"})

    def test_no_fix_no_guess(self):
        out, report = finish_svg_text(SAMPLE)
        self.assertIn("Chiuë", out)
        self.assertEqual(report["fixes_applied"], {})


class TestGrokProofread(unittest.TestCase):
    def test_requires_key(self):
        with self.assertRaises(RuntimeError):
            suggest_fixes(["Xin chao Chiuë"], api_key="")

    def test_empty_texts_short_circuits_with_key(self):
        self.assertEqual(suggest_fixes([], api_key="test-key"), {})

    def test_chat_completions_round_trip(self):
        body = json.dumps({
            "choices": [{"message": {"content": '{"Chiuë": "Chiêu"}'}}],
        }).encode("utf-8")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["payload"] = json.loads(req.data.decode("utf-8"))
            return _FakeResponse(body)

        with mock.patch("vietsvg.grok_proofread.urllib.request.urlopen", fake_urlopen):
            out = suggest_fixes(["Chiuë"], api_key="test-key")
        self.assertEqual(out, {"Chiuë": "Chiêu"})
        # The prompt must reach the model with the strings substituted in.
        self.assertIn('"Chiuë"', captured["payload"]["messages"][0]["content"])


class TestParseSuggestions(unittest.TestCase):
    def test_keeps_only_input_keys(self):
        out = parse_suggestions(
            '{"Chiuë": "Chiêu", "KhongCo": "X", "Hằng năm 2026": 2026}',
            ["Chiuë", "Hằng năm 2026"],
        )
        self.assertEqual(out, {"Chiuë": "Chiêu"})

    def test_strips_markdown_fence(self):
        out = parse_suggestions('```json\n{"Chiuë": "Chiêu"}\n```', ["Chiuë"])
        self.assertEqual(out, {"Chiuë": "Chiêu"})

    def test_rejects_non_object(self):
        with self.assertRaises(RuntimeError):
            parse_suggestions('["Chiuë"]', ["Chiuë"])


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class TestSolReviewFixes(unittest.TestCase):
    """Regressions from the 2026-12-06 deep review (Sol)."""

    def test_rotated_shape_not_clipped(self):
        r = analyze_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
            '<rect x="0" y="0" width="500" height="20" '
            'transform="matrix(0 1 -1 0 100 100)"/></svg>')
        x, y, w, h = (float(v) for v in r["viewBox_suggested"].split())
        # Rotated rect occupies x 80-100, y 100-600.
        self.assertLessEqual(x, 80)
        self.assertGreaterEqual(y + h, 600)

    def test_rotate_transform(self):
        r = analyze_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
            '<rect x="100" y="100" width="200" height="20" '
            'transform="rotate(90 100 100)"/></svg>')
        x, y, w, h = (float(v) for v in r["viewBox_suggested"].split())
        self.assertGreater(h, 150)  # long axis now vertical

    def test_single_quoted_viewbox_rewritten(self):
        out, r = finish_svg_text(
            "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>"
            "<rect x='10' y='10' width='20' height='20'/></svg>")
        self.assertNotEqual(r["viewBox_after"], "0 0 100 100")

    def test_comment_viewbox_not_rewritten_root_is(self):
        out, r = finish_svg_text(
            '<!-- viewBox="old" --><svg xmlns="http://www.w3.org/2000/svg" '
            'viewBox="0 0 1024 1024"><rect x="300" y="300" width="100" '
            'height="100"/></svg>')
        self.assertIn('viewBox="old"', out)  # comment preserved
        self.assertEqual(r["viewBox_after"], "288 288 124 124")

    def test_missing_viewbox_added(self):
        out, r = finish_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<rect x="10" y="10" width="20" height="20"/></svg>')
        self.assertIn('viewBox="', out)

    def test_incomplete_path_does_not_crash(self):
        r = analyze_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg"><path d="M10 10 L20"/></svg>')
        self.assertTrue(r["valid"])

    def test_fix_with_ampersand_stays_valid_xml(self):
        out, r = finish_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
            '<text x="0" y="10">Chiuë</text></svg>', {"Chiuë": "Chiêu & phở"})
        ElementTree.fromstring(out)  # must parse
        self.assertIn("Chiêu &amp; phở", out)

    def test_fix_matches_escaped_text(self):
        out, r = finish_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
            '<text x="0" y="10">A &amp; B</text></svg>', {"A & B": "C"})
        self.assertEqual(r["fixes_applied"], {"A & B": "C"})

    def test_fix_applies_to_both_normalization_forms(self):
        nfd = unicodedata.normalize("NFD", "Chiuë")
        out, r = finish_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
            f'<text x="0" y="10">Chiuë</text><text x="0" y="30">{nfd}</text></svg>',
            {"Chiuë": "Chiêu"})
        self.assertNotIn("ë", unicodedata.normalize("NFC", out))

    def test_subunit_viewbox_stays_positive(self):
        r = analyze_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 0.1 0.1">'
            '<rect x="0.01" y="0.01" width="0.05" height="0.05"/></svg>')
        w, h = (float(v) for v in r["viewBox_suggested"].split()[2:])
        self.assertGreater(w, 0)
        self.assertGreater(h, 0)

    def test_ocr_tone_placement_variant_not_flagged(self):
        r = analyze_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<text data-ocr="hòa">hoà</text></svg>')
        self.assertFalse(any(f.startswith("ocr") for f in r["texts"][0]["flags"]))

    def test_ocr_real_tone_difference_flagged(self):
        r = analyze_svg_text(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<text data-ocr="má">mà</text></svg>')
        self.assertTrue(any(f.startswith("ocr") for f in r["texts"][0]["flags"]))

    def test_rotated_arc_bounds_cover_ellipse(self):
        pts = path_points("M0 0 A100 20 45 0 1 100 0")
        ys = [p[1] for p in pts]
        self.assertGreater(max(ys) - min(ys), 80)  # old bound gave 40

    def test_dtd_entities_rejected(self):
        r = analyze_svg_text(
            '<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x "hi">]>'
            '<svg xmlns="http://www.w3.org/2000/svg"><text>&x;</text></svg>')
        self.assertFalse(r["valid"])

    def test_proofread_sends_only_flagged_texts(self):
        from vietsvg import cli
        captured = {}

        def fake_suggest(texts):
            captured["texts"] = texts
            return {}

        report = {"texts": [
            {"text": "Xin chao Chiuë", "flags": ["definite: ë"]},
            {"text": "Hello world", "flags": []},
        ]}
        with mock.patch("vietsvg.grok_proofread.suggest_fixes", fake_suggest):
            import pathlib
            rc = cli._run_proofread("Grok", fake_suggest,
                                    pathlib.Path("/tmp/x.svg"), report)
        self.assertEqual(rc, 0)
        self.assertEqual(captured["texts"], ["Xin chao Chiuë"])


if __name__ == "__main__":
    unittest.main()
