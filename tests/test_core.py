import io
import json
import unicodedata
import unittest
from unittest import mock

from vietsvg.core import analyze_svg_text, finish_svg_text
from vietsvg.gemini_proofread import suggest_fixes as gemini_suggest_fixes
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


class TestGeminiProofread(unittest.TestCase):
    def test_requires_key(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(RuntimeError):
                gemini_suggest_fixes(["Xin chao Chiuë"], api_key="")

    def test_empty_texts_short_circuits_with_key(self):
        self.assertEqual(gemini_suggest_fixes([], api_key="test-key"), {})

    def test_generate_content_round_trip(self):
        body = json.dumps({
            "candidates": [{"content": {"parts": [
                {"text": '{"Xin chao Chiuë": "Xin chào Chiêu"}'}]}}],
        }).encode("utf-8")
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["key_header"] = req.headers.get("X-goog-api-key")
            captured["payload"] = json.loads(req.data.decode("utf-8"))
            return _FakeResponse(body)

        with mock.patch("vietsvg.gemini_proofread.urllib.request.urlopen", fake_urlopen):
            out = gemini_suggest_fixes(["Xin chao Chiuë"], api_key="test-key",
                                       model="gemini-test")
        self.assertEqual(out, {"Xin chao Chiuë": "Xin chào Chiêu"})
        self.assertIn("models/gemini-test:generateContent", captured["url"])
        self.assertNotIn("test-key", captured["url"])
        self.assertEqual(captured["key_header"], "test-key")
        self.assertEqual(captured["payload"]["generationConfig"]["temperature"], 0)


if __name__ == "__main__":
    unittest.main()
