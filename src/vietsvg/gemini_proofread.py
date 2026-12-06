"""Optional Gemini-powered Vietnamese proofreader for SVG text nodes.

Bring your own key: set GEMINI_API_KEY (or GOOGLE_API_KEY), and
optionally GEMINI_MODEL. Suggestions are returned as a {wrong: right}
mapping for a human to confirm — VietSVG never applies them
automatically. Only strings the model is confident are wrong (e.g.
caron/ë substitutions, broken stacked diacritics) should come back;
when unsure it must return {}.

Uses the Gemini API `generateContent` endpoint with the key sent as
the `x-goog-api-key` header (never in the URL). Same prompt and same
conservative parsing as the Grok proofreader.
"""
from __future__ import annotations

import json
import os
import urllib.request

from .grok_proofread import PROMPT, parse_suggestions

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.8-flash"


def suggest_fixes(texts: list[str], api_key: str | None = None,
                  model: str | None = None, timeout: int = 60) -> dict:
    """Ask Gemini for confirmed-style fix suggestions for the given strings."""
    key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Create a key at aistudio.google.com and "
            "export GEMINI_API_KEY=... to enable --gemini-proofread."
        )
    if not texts:
        return {}
    chosen = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    payload = {
        "contents": [{"parts": [{"text": PROMPT.replace(
            "{texts}", json.dumps(texts, ensure_ascii=False))}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    req = urllib.request.Request(
        API_URL.format(model=chosen),
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    parts = data["candidates"][0]["content"]["parts"]
    content = "".join(part.get("text", "") for part in parts)
    return parse_suggestions(content, texts)
