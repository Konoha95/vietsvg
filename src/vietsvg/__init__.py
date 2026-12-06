"""VietSVG — Vietnamese-safe finishing for AI-generated SVGs."""

from .core import analyze_svg_text, finish_svg_text, scan_texts

__version__ = "0.2.1"
__all__ = ["analyze_svg_text", "finish_svg_text", "scan_texts", "__version__"]
