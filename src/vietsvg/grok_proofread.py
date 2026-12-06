"""Optional Grok-powered Vietnamese proofreader for SVG text nodes.

Bring your own key: set XAI_API_KEY (and optionally XAI_MODEL).
Suggestions are returned as a {wrong: right} mapping for a human to
confirm — VietSVG never applies them automatically. Only strings the
model is confident are wrong (e.g. caron/ë substitutions, broken
stacked diacritics) should come back; when unsure it must return {}.
"""
from __future__ import annotations

import json
import os
import urllib.request

API_URL = "https://api.x.ai/v1/chat/completions"
DEFAULT_MODEL = "grok-4.7"

PROMPT = """You are a Vietnamese proofreader for text extracted from an AI-generated SVG.
Image-to-SVG models often break Vietnamese stacked diacritics (vowel mark + tone:
ằ ầ ề ồ ờ ừ families) and substitute characters that never occur in Vietnamese
(caron ǎ, ë). Given the list of text strings below, return ONLY a JSON object
mapping each definitely-wrong string to its corrected full string.
Rules: only include strings you are confident are wrong; never guess names;
if nothing is definitely wrong, return an empty JSON object.
Strings: {texts}"""


def parse_suggestions(content: str, texts: list[str]) -> dict:
    """Parse a proofreader model's reply into a {wrong: right} mapping.

    Tolerates markdown fences around the JSON object. Keeps only mappings
    whose key is one of the input strings and whose value is a string.
    """
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        content = content[content.find("{"):]
    suggestions = json.loads(content)
    if not isinstance(suggestions, dict):
        raise RuntimeError(f"Unexpected proofreader output: {content!r}")
    return {k: v for k, v in suggestions.items() if k in texts and isinstance(v, str)}


def suggest_fixes(texts: list[str], api_key: str | None = None,
                  model: str | None = None, timeout: int = 60) -> dict:
    """Ask Grok for confirmed-style fix suggestions for the given strings."""
    key = api_key or os.environ.get("XAI_API_KEY")
    if not key:
        raise RuntimeError(
            "XAI_API_KEY is not set. Create a key at console.x.ai and "
            "export XAI_API_KEY=... to enable --grok-proofread."
        )
    if not texts:
        return {}
    payload = {
        "model": model or os.environ.get("XAI_MODEL", DEFAULT_MODEL),
        "messages": [{"role": "user", "content": PROMPT.replace(
            "{texts}", json.dumps(texts, ensure_ascii=False))}],
        "temperature": 0,
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    return parse_suggestions(content, texts)
