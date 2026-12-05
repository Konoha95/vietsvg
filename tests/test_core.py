import unittest

from vietsvg.core import analyze_svg_text, finish_svg_text
from vietsvg.grok_proofread import suggest_fixes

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


if __name__ == "__main__":
    unittest.main()
