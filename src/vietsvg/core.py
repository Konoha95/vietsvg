"""Core SVG finishing logic for VietSVG.

Born from a real workflow (December 2026): image-to-SVG models such as
Baidu's Unlimited-SVG produce editable SVG with real <text> nodes, but
they shrink content into the middle of a large canvas and mangle
Vietnamese stacked diacritics (vowel mark + tone, e.g. the ằ ầ ề ồ ờ ừ
families). In our full-diacritics test nearly every stacked instance
broke, ê-family tones drifted, and the caron ǎ appeared even though it
never occurs in Vietnamese.

This module therefore:
  1. validates the XML,
  2. computes the content bounding box (ignoring a full-canvas
     background),
  3. rewrites the root viewBox to crop tightly around the content,
  4. lists every <text> node and flags suspicious Vietnamese
     diacritics by risk tier,
  5. applies only human-confirmed text fixes (never guessed).
"""
from __future__ import annotations

import re
import unicodedata
from xml.etree import ElementTree

PAD = 12.0
NUM = re.compile(r"-?\d*\.?\d+(?:[eE][-+]?\d+)?")

# Diacritic risk tiers from the 2026-12-05 full-diacritics test:
# caron/ë never occur in Vietnamese; stacked diacritics (vowel mark +
# tone) broke in nearly every instance; single tones and đ mostly held.
DEFINITE_BAD = set("ǎǐǒǔǍǏǑǓëË")
STACKED = set(
    "ằắẳẵặầấẩẫậềếểễệồốổỗộờớởỡợừứửữự"
    "ẰẮẲẴẶẦẤẨẪẬỀẾỂỄỆỒỐỔỖỘỜỚỞỠỢỪỨỬỮỰ"
)


def fnum(v, default=0.0):
    try:
        return float(str(v).strip().rstrip("px"))
    except Exception:
        return default


def _tag(el) -> str:
    return el.tag.rsplit("}", 1)[-1]


def parse_transform(t):
    """Return (tx, ty, sx, sy) for translate/scale/matrix transforms."""
    tx = ty = 0.0
    sx = sy = 1.0
    if not t:
        return tx, ty, sx, sy
    m = re.search(r"translate\(\s*([^)]+)\)", t)
    if m:
        parts = [fnum(x) for x in NUM.findall(m.group(1))]
        tx = parts[0] if parts else 0.0
        ty = parts[1] if len(parts) > 1 else 0.0
    m = re.search(r"scale\(\s*([^)]+)\)", t)
    if m:
        parts = [fnum(x) for x in NUM.findall(m.group(1))]
        sx = parts[0] if parts else 1.0
        sy = parts[1] if len(parts) > 1 else sx
    m = re.search(r"matrix\(\s*([^)]+)\)", t)
    if m:
        p = [fnum(x) for x in NUM.findall(m.group(1))]
        if len(p) == 6:
            sx, sy, tx, ty = p[0], p[3], p[4], p[5]
    return tx, ty, sx, sy


def path_points(d):
    """Collect coordinate points from path data, honouring commands.

    Endpoints and control points are collected; arcs also add a point
    expanded by their radii around the chord midpoint (a safe
    overestimate).
    """
    tokens = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d*\.?\d+(?:[eE][-+]?\d+)?", d)
    pts = []
    i = 0
    cx = cy = 0.0
    sx = sy = 0.0
    cmd = None
    arity = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}

    def take(n):
        nonlocal i
        vals = [fnum(x) for x in tokens[i:i + n]]
        i += n
        return vals

    while i < len(tokens):
        tok = tokens[i]
        if re.fullmatch(r"[A-Za-z]", tok):
            cmd = tok
            i += 1
            if cmd in "Zz":
                cx, cy = sx, sy
                pts.append((cx, cy))
                cmd = None
            continue
        if cmd is None:
            i += 1
            continue
        rel = cmd.islower()
        up = cmd.upper()
        if up == "H":
            (v,) = take(1)
            cx = cx + v if rel else v
            pts.append((cx, cy))
        elif up == "V":
            (v,) = take(1)
            cy = cy + v if rel else v
            pts.append((cx, cy))
        elif up == "A":
            rx, ry, _rot, _la, _sw, x, y = take(7)
            nx, ny = (cx + x, cy + y) if rel else (x, y)
            mx, my = (cx + nx) / 2, (cy + ny) / 2
            pts += [(cx, cy), (nx, ny), (mx - rx, my - ry), (mx + rx, my + ry)]
            cx, cy = nx, ny
        else:
            vals = take(arity[up])
            for j in range(0, len(vals) - 1, 2):
                x, y = vals[j], vals[j + 1]
                pts.append((cx + x, cy + y) if rel else (x, y))
            x, y = vals[-2], vals[-1]
            cx, cy = (cx + x, cy + y) if rel else (x, y)
            if up == "M":
                sx, sy = cx, cy
                cmd = "l" if rel else "L"
    return pts


def bbox_of(el):
    """Bounding box of one element in local coords, or None."""
    tag = _tag(el)
    a = el.attrib
    if tag in ("rect", "image"):
        x, y = fnum(a.get("x")), fnum(a.get("y"))
        w, h = fnum(a.get("width")), fnum(a.get("height"))
        return (x, y, x + w, y + h) if w > 0 and h > 0 else None
    if tag == "circle":
        cx, cy, r = fnum(a.get("cx")), fnum(a.get("cy")), fnum(a.get("r"))
        return (cx - r, cy - r, cx + r, cy + r)
    if tag == "ellipse":
        cx, cy = fnum(a.get("cx")), fnum(a.get("cy"))
        rx, ry = fnum(a.get("rx")), fnum(a.get("ry"))
        return (cx - rx, cy - ry, cx + rx, cy + ry)
    if tag == "line":
        xs = [fnum(a.get("x1")), fnum(a.get("x2"))]
        ys = [fnum(a.get("y1")), fnum(a.get("y2"))]
        return (min(xs), min(ys), max(xs), max(ys))
    if tag in ("polyline", "polygon"):
        nums = [fnum(x) for x in NUM.findall(a.get("points", ""))]
        if len(nums) < 4:
            return None
        xs, ys = nums[0::2], nums[1::2]
        return (min(xs), min(ys), max(xs), max(ys))
    if tag == "path":
        pts = path_points(a.get("d", ""))
        if len(pts) < 2:
            return None
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return (min(xs), min(ys), max(xs), max(ys))
    if tag == "text":
        x, y = fnum(a.get("x")), fnum(a.get("y"))
        fs = fnum(a.get("font-size"), 16.0)
        txt = "".join(el.itertext()).strip()
        # Count base characters only: combining marks (NFD text) add no
        # advance width, so len() would inflate the estimate by ~50%.
        n = sum(1 for c in txt if not unicodedata.combining(c))
        w = max(n, 1) * 0.62 * fs
        anchor = a.get("text-anchor", "start")
        x0 = x - w / 2 if anchor == "middle" else (x - w if anchor == "end" else x)
        return (x0, y - fs, x0 + w, y + 0.25 * fs)
    return None


# Explicit white-ish fills only. A missing fill attribute renders black
# in SVG, so "" must not count as white — otherwise any wide element
# with default fill (e.g. a long headline) is misread as background.
WHITE = {"#fff", "#ffffff", "white", "none"}


def _walk(el, ctx, boxes, canvas):
    if _tag(el) in ("defs", "clipPath", "mask", "pattern", "symbol"):
        return
    tx, ty, sx, sy = parse_transform(el.attrib.get("transform"))
    ctx = (ctx[0] + tx * ctx[2], ctx[1] + ty * ctx[3], ctx[2] * sx, ctx[3] * sy)
    b = bbox_of(el)
    if b:
        x0 = ctx[0] + b[0] * ctx[2]
        y0 = ctx[1] + b[1] * ctx[3]
        x1 = ctx[0] + b[2] * ctx[2]
        y1 = ctx[1] + b[3] * ctx[3]
        cw, ch = canvas[2] - canvas[0], canvas[3] - canvas[1]
        fill = el.attrib.get("fill", "").strip().lower()
        # Text is content, never background, however wide the line is.
        is_bg = _tag(el) != "text" and (
            ((x1 - x0) > 0.92 * cw and (y1 - y0) > 0.92 * ch)
            or ((x1 - x0) > 0.95 * cw and (y1 - y0) > 0.5 * ch and fill in WHITE))
        if not is_bg:
            boxes.append((x0, y0, x1, y1))
    for child in el:
        _walk(child, ctx, boxes, canvas)


def compute_viewbox(root, pad=PAD):
    """Return a tight viewBox string around the content, or None."""
    vb = [fnum(x) for x in NUM.findall(root.attrib.get("viewBox", "0 0 1024 1024"))]
    canvas = (vb[0], vb[1], vb[0] + vb[2], vb[1] + vb[3]) if len(vb) == 4 else (0, 0, 1024, 1024)
    boxes = []
    _walk(root, (0.0, 0.0, 1.0, 1.0), boxes, canvas)
    if not boxes:
        return None
    x0 = max(canvas[0], min(b[0] for b in boxes) - pad)
    y0 = max(canvas[1], min(b[1] for b in boxes) - pad)
    x1 = min(canvas[2], max(b[2] for b in boxes) + pad)
    y1 = min(canvas[3], max(b[3] for b in boxes) + pad)
    return f"{x0:.0f} {y0:.0f} {x1 - x0:.0f} {y1 - y0:.0f}"


def scan_texts(root):
    """Scan <text> nodes for Vietnamese diacritic risks.

    Returns a list of {"text": str, "flags": [str, ...]} where each flag
    is prefixed with a tier: "definite" (character never occurs in
    Vietnamese), "stacked" (vowel mark + tone — check every word),
    "ocr" (data-ocr disagrees), "digits" (verify against source), or
    "review" (has Vietnamese diacritics — proofread by eye).
    """
    results = []
    for el in root.iter():
        if _tag(el) != "text":
            continue
        # AI generators may emit NFD (base + combining marks). The tier
        # sets hold precomposed codepoints, so scan the NFC form or
        # stacked/definite risks silently downgrade to "review".
        t = unicodedata.normalize("NFC", "".join(el.itertext()).strip())
        if not t:
            continue
        flags = []
        bad = sorted({c for c in t if c in DEFINITE_BAD})
        risky = sorted({c for c in t if c in STACKED})
        if bad:
            flags.append(f"definite: {''.join(bad)} never occurs in Vietnamese")
        if risky:
            flags.append(f"stacked: {''.join(risky)} — vowel mark + tone, check every word")
        ocr = unicodedata.normalize("NFC", (el.attrib.get("data-ocr") or "").strip())
        if ocr and ocr != t:
            flags.append(f"ocr: data-ocr reads {ocr!r}")
        if any(c.isdigit() for c in t):
            flags.append("digits: verify numbers against the source image")
        if not bad and not risky and any(ord(c) > 127 for c in t):
            flags.append("review: has Vietnamese diacritics — proofread by eye")
        results.append({"text": t, "flags": flags})
    return results


def analyze_svg_text(raw: str) -> dict:
    """Validate and analyze SVG source text. Returns a report dict."""
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as e:
        return {"valid": False, "error": str(e)}
    return {
        "valid": True,
        "viewBox_before": root.attrib.get("viewBox"),
        "viewBox_suggested": compute_viewbox(root),
        "texts": scan_texts(root),
    }


def finish_svg_text(raw: str, fixes: dict | None = None) -> tuple[str, dict]:
    """Crop tightly and apply confirmed fixes. Returns (svg, report).

    Fixes are a {wrong: right} mapping confirmed by a human (or by a
    proofreader suggestion the human accepted). They are never guessed.
    """
    report = analyze_svg_text(raw)
    if not report["valid"]:
        return raw, report
    out = raw
    applied = {}
    not_found = []
    for wrong, right in (fixes or {}).items():
        # The file may store the broken word in NFD while the confirmed
        # fix is typed in NFC (or vice versa). Match every normalization
        # form, write the replacement in NFC, and report misses instead
        # of silently claiming success.
        forms = {wrong, unicodedata.normalize("NFC", wrong),
                 unicodedata.normalize("NFD", wrong)}
        hit = next((f for f in forms if f and f in out), None)
        if hit is not None:
            out = out.replace(hit, unicodedata.normalize("NFC", right))
            applied[wrong] = right
        else:
            not_found.append(wrong)
    report["fixes_applied"] = applied
    report["fixes_not_found"] = not_found
    new_vb = report["viewBox_suggested"]
    if new_vb:
        out, n = re.subn(r'viewBox="[^"]*"', f'viewBox="{new_vb}"', out, count=1)
        report["viewBox_after"] = new_vb if n == 1 else report["viewBox_before"]
    else:
        report["viewBox_after"] = report["viewBox_before"]
    return out, report
