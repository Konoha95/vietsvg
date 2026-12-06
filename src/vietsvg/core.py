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

import io
import math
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
    # Comment/PI nodes carry a function tag when the parser preserves
    # them; they have no element name and no geometry.
    if not isinstance(el.tag, str):
        return ""
    return el.tag.rsplit("}", 1)[-1]


IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _mat_mul(p, q):
    """Compose matrices (a,b,c,d,e,f): apply q first, then p."""
    a1, b1, c1, d1, e1, f1 = p
    a2, b2, c2, d2, e2, f2 = q
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def _apply(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def parse_transform(t):
    """Return the full (a,b,c,d,e,f) matrix for an SVG transform list.

    Handles translate/scale/rotate/skewX/skewY/matrix, composed in
    list order. Rotation and skew matter: approximating them away
    shrinks the crop box and clips transformed artwork.
    """
    m = IDENTITY
    if not t:
        return m
    for name, argstr in re.findall(r"(\w+)\(\s*([^)]*)\)", t):
        p = [fnum(x) for x in NUM.findall(argstr)]
        if name == "matrix" and len(p) == 6:
            fn = tuple(p)
        elif name == "translate" and p:
            fn = (1.0, 0.0, 0.0, 1.0, p[0], p[1] if len(p) > 1 else 0.0)
        elif name == "scale" and p:
            fn = (p[0], 0.0, 0.0, p[1] if len(p) > 1 else p[0], 0.0, 0.0)
        elif name == "rotate" and p:
            rad = math.radians(p[0])
            cosr, sinr = math.cos(rad), math.sin(rad)
            fn = (cosr, sinr, -sinr, cosr, 0.0, 0.0)
            if len(p) >= 3:
                fn = _mat_mul((1.0, 0.0, 0.0, 1.0, p[1], p[2]),
                              _mat_mul(fn, (1.0, 0.0, 0.0, 1.0, -p[1], -p[2])))
        elif name == "skewX" and p:
            fn = (1.0, 0.0, math.tan(math.radians(p[0])), 1.0, 0.0, 0.0)
        elif name == "skewY" and p:
            fn = (1.0, math.tan(math.radians(p[0])), 0.0, 1.0, 0.0, 0.0)
        else:
            continue
        m = _mat_mul(m, fn)
    return m


def _arc_points(x1, y1, rx, ry, rot, large, sweep, x2, y2):
    """Points bounding an elliptical arc (full-ellipse box: safe)."""
    pts = [(x1, y1), (x2, y2)]
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return pts
    phi = math.radians(rot % 360.0)
    cosr, sinr = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p = cosr * dx + sinr * dy
    y1p = -sinr * dx + cosr * dy
    lam = (x1p / rx) ** 2 + (y1p / ry) ** 2
    if lam > 1:  # radii too small for the chord: scale up per spec
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    co = math.sqrt(max(0.0, num / den)) if den else 0.0
    if bool(large) == bool(sweep):
        co = -co
    cxp = co * rx * y1p / ry
    cyp = -co * ry * x1p / rx
    cx = cosr * cxp - sinr * cyp + (x1 + x2) / 2
    cy = sinr * cxp + cosr * cyp + (y1 + y2) / 2
    ex = math.sqrt((rx * cosr) ** 2 + (ry * sinr) ** 2)
    ey = math.sqrt((rx * sinr) ** 2 + (ry * cosr) ** 2)
    pts += [(cx - ex, cy - ey), (cx + ex, cy + ey)]
    return pts


def path_points(d):
    """Collect coordinate points from path data, honouring commands.

    Endpoints and control points are collected; arcs contribute the
    bounding box of their full ellipse (a safe overestimate that
    honours radius rotation). Malformed trailing coordinates stop
    collection instead of raising: analysis must report, not crash.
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
        vals = tokens[i:i + n]
        if len(vals) < n or any(re.fullmatch(r"[A-Za-z]", v) for v in vals):
            i = len(tokens)
            return None
        i += n
        return [fnum(x) for x in vals]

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
            vals = take(1)
            if vals is None:
                break
            cx = cx + vals[0] if rel else vals[0]
            pts.append((cx, cy))
        elif up == "V":
            vals = take(1)
            if vals is None:
                break
            cy = cy + vals[0] if rel else vals[0]
            pts.append((cx, cy))
        elif up == "A":
            vals = take(7)
            if vals is None:
                break
            rx, ry, rot, la, sw, x, y = vals
            nx, ny = (cx + x, cy + y) if rel else (x, y)
            pts += _arc_points(cx, cy, rx, ry, rot, la, sw, nx, ny)
            cx, cy = nx, ny
        else:
            vals = take(arity[up])
            if vals is None:
                break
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
    ctx = _mat_mul(ctx, parse_transform(el.attrib.get("transform")))
    b = bbox_of(el)
    if b:
        corners = [_apply(ctx, b[0], b[1]), _apply(ctx, b[2], b[1]),
                   _apply(ctx, b[0], b[3]), _apply(ctx, b[2], b[3])]
        x0 = min(c[0] for c in corners)
        y0 = min(c[1] for c in corners)
        x1 = max(c[0] for c in corners)
        y1 = max(c[1] for c in corners)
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


def _fmt(v):
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def compute_viewbox(root, pad=PAD):
    """Return a tight viewBox string around the content, or None."""
    vb = [fnum(x) for x in NUM.findall(root.attrib.get("viewBox", "0 0 1024 1024"))]
    canvas = (vb[0], vb[1], vb[0] + vb[2], vb[1] + vb[3]) if len(vb) == 4 else (0, 0, 1024, 1024)
    boxes = []
    _walk(root, IDENTITY, boxes, canvas)
    if not boxes:
        return None
    x0 = max(canvas[0], min(b[0] for b in boxes) - pad)
    y0 = max(canvas[1], min(b[1] for b in boxes) - pad)
    x1 = min(canvas[2], max(b[2] for b in boxes) + pad)
    y1 = min(canvas[3], max(b[3] for b in boxes) + pad)
    # Keep sub-unit precision: rounding to whole numbers turns valid
    # small-canvas artwork into a zero-width/height viewBox.
    w = x1 - x0 if x1 > x0 else 0.001
    h = y1 - y0 if y1 > y0 else 0.001
    return f"{_fmt(x0)} {_fmt(y0)} {_fmt(w)} {_fmt(h)}"


# Vietnamese tone marks (combining): grave, acute, tilde, hook, dot.
TONES = {"̀", "́", "̃", "̉", "̣"}


def _ocr_equivalent(a, b):
    """True when a/b differ only in tone-mark placement (hòa vs hoà).

    Both placements are accepted Vietnamese spellings, so flagging
    them as OCR disagreements is noise. A real disagreement (má vs
    mà, ma vs má) still differs: compare per word the letters with
    tones removed plus the multiset of tones.
    """
    wa, wb = a.split(), b.split()
    if len(wa) != len(wb):
        return False
    for x, y in zip(wa, wb):
        dx = unicodedata.normalize("NFD", x)
        dy = unicodedata.normalize("NFD", y)
        sx = "".join(c for c in dx if c not in TONES)
        sy = "".join(c for c in dy if c not in TONES)
        tx = sorted(c for c in dx if c in TONES)
        ty = sorted(c for c in dy if c in TONES)
        if sx != sy or tx != ty:
            return False
    return True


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
        if ocr and not _ocr_equivalent(ocr, t):
            flags.append(f"ocr: data-ocr reads {ocr!r}")
        if any(c.isdigit() for c in t):
            flags.append("digits: verify numbers against the source image")
        if not bad and not risky and any(ord(c) > 127 for c in t):
            flags.append("review: has Vietnamese diacritics — proofread by eye")
        results.append({"text": t, "flags": flags})
    return results


def _parse(raw: str):
    """Parse SVG text, preserving comments/PIs and namespace prefixes."""
    data = raw.encode("utf-8")
    try:
        for _, (prefix, uri) in ElementTree.iterparse(
                io.BytesIO(data), events=("start-ns",)):
            try:
                ElementTree.register_namespace(prefix, uri)
            except ValueError:
                pass
    except ElementTree.ParseError:
        pass
    parser = ElementTree.XMLParser(
        target=ElementTree.TreeBuilder(insert_comments=True, insert_pis=True))
    return ElementTree.fromstring(data, parser=parser)


def _report_for(root) -> dict:
    return {
        "valid": True,
        "viewBox_before": root.attrib.get("viewBox"),
        "viewBox_suggested": compute_viewbox(root),
        "texts": scan_texts(root),
    }


def analyze_svg_text(raw: str) -> dict:
    """Validate and analyze SVG source text. Returns a report dict."""
    # DTD entities are an expansion (billion-laughs) vector and never
    # needed by generated SVGs; reject them instead of expanding.
    if "<!ENTITY" in raw:
        return {"valid": False,
                "error": "DTD entity declarations are not supported"}
    try:
        root = _parse(raw)
    except ElementTree.ParseError as e:
        return {"valid": False, "error": str(e)}
    return _report_for(root)


def finish_svg_text(raw: str, fixes: dict | None = None) -> tuple[str, dict]:
    """Crop tightly and apply confirmed fixes. Returns (svg, report).

    Fixes are a {wrong: right} mapping confirmed by a human (or by a
    proofreader suggestion the human accepted). They are never guessed.
    Fixes are applied to parsed text nodes (not raw source), so
    XML-escaped text matches, replacements containing & or < stay
    valid, attributes/comments are untouched, and a word stored in
    both NFC and NFD is corrected in every node.
    """
    if "<!ENTITY" in raw:
        return raw, {"valid": False,
                     "error": "DTD entity declarations are not supported"}
    try:
        root = _parse(raw)
    except ElementTree.ParseError as e:
        return raw, {"valid": False, "error": str(e)}
    report = _report_for(root)

    nfc_fixes = {unicodedata.normalize("NFC", k): unicodedata.normalize("NFC", v)
                 for k, v in (fixes or {}).items() if k}
    hits = set()
    if nfc_fixes:
        for el in root.iter():
            if _tag(el) in ("style", "script"):
                continue
            for attr in ("text", "tail"):
                val = getattr(el, attr)
                if not val:
                    continue
                new = unicodedata.normalize("NFC", val)
                changed = False
                for wrong, right in nfc_fixes.items():
                    if wrong in new:
                        new = new.replace(wrong, right)
                        hits.add(wrong)
                        changed = True
                if changed:
                    setattr(el, attr, new)
    report["fixes_applied"] = {
        k: v for k, v in (fixes or {}).items()
        if unicodedata.normalize("NFC", k) in hits}
    report["fixes_not_found"] = [
        k for k in (fixes or {})
        if unicodedata.normalize("NFC", k) not in hits]

    new_vb = report["viewBox_suggested"]
    if new_vb:
        root.set("viewBox", new_vb)
        report["viewBox_after"] = new_vb
    else:
        report["viewBox_after"] = report["viewBox_before"]

    out = ElementTree.tostring(root, encoding="unicode")
    # ElementTree drops comments/PIs outside the root element;
    # re-attach any that preceded it so finishing loses nothing.
    head = raw[:raw.find("<svg")] if "<svg" in raw else ""
    lead = re.findall(r"<!--.*?-->|<\?(?!xml\b).*?\?>", head, re.S)
    if lead:
        out = "\n".join(lead) + "\n" + out
    decl = re.match(r"\s*(<\?xml[^>]*\?>)", raw)
    if decl:
        out = decl.group(1) + "\n" + out
    return out, report
