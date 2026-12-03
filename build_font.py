#!/usr/bin/env python3
"""Draw the editable sources and build all three OpenType outputs."""

import argparse
from base64 import b64encode
import json
from pathlib import Path
import re
import unicodedata

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.misc.roundTools import otRound
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
import pathops

ROOT = Path(__file__).resolve().parent
FAMILY = "Al-Khatt Al-Munfasil"
ARABIC_FAMILY = "الخط المنفصل"
POSTSCRIPT = "AlKhattAlMunfasil-Regular"
UPM = 1000
STROKE = 80
SIDE_BEARING = 30
SPACE = 240
DOT_GAP = 43
MARK_GAP = 32
MARK_SIDE_CLEARANCE = 21
ASCENT = 1360
DESCENT = -540
TIMESTAMP = 3847392000  # Fixed OpenType timestamp for reproducible binaries.


def load_source(name):
    return json.loads((ROOT / "src" / name).read_text(encoding="utf-8"))


def name(char):
    if char == " ":
        return "space"
    if len(char) == 1:
        return f"uni{ord(char):04X}"
    return char


def circle(path, x, y, r, reverse=False):
    k = r * 0.5522847498307936
    sign = -1 if reverse else 1
    path.moveTo(x + r, y)
    path.cubicTo(x + r, y + sign * k, x + k, y + sign * r, x, y + sign * r)
    path.cubicTo(x - k, y + sign * r, x - r, y + sign * k, x - r, y)
    path.cubicTo(x - r, y - sign * k, x - k, y - sign * r, x, y - sign * r)
    path.cubicTo(x + k, y - sign * r, x + r, y - sign * k, x + r, y)
    path.close()


def draw(spec):
    path = pathops.Path()
    if "fill" in spec:
        parse_path(spec["fill"], path.getPen())
    if "stroke" in spec:
        stroke = pathops.Path()
        parse_path(spec["stroke"], stroke.getPen())
        stroke.stroke(spec.get("width", STROKE), pathops.LineCap.BUTT_CAP,
                      pathops.LineJoin.ROUND_JOIN, 4)
        stroke.convertConicsToQuads(0.15)
        path.addPath(stroke)
    for x, y, r in spec.get("circles", []):
        circle(path, x, y, r)
    for x, y, outer, inner in spec.get("rings", []):
        circle(path, x, y, outer)
        circle(path, x, y, inner, reverse=True)
    return pathops.simplify(path)


def add_dots(path, anchor, dots, edge):
    radius = STROKE / 2
    two = ((-60, 0), (60, 0))
    layout = {1: ((0, 0),), 2: two, 3: (*two, (0, 104))}
    side = 1 if dots > 0 else -1
    for x, y in layout[abs(dots)]:
        circle(path, anchor + x, edge + side * (DOT_GAP + radius + y), radius)


def bounds(path):
    return tuple(map(otRound, path.bounds))


def build_outlines():
    arabic = load_source("arabic.json")
    symbols = load_source("symbols.json")
    outlines = {}
    advances = {}
    anchors = {}
    mark_edges = {}
    marks = {}

    for char, spec in arabic["marks"].items():
        path = draw(spec)
        x_min, _, x_max, _ = bounds(path)
        path = path.transform(translateX=-otRound((x_min + x_max) / 2))
        _, y_min, _, y_max = bounds(path)
        below = spec.get("below", False)
        mark_edges[char] = (below, y_max if below else y_min, y_min if below else y_max)
        marks[char] = path

    # Each base reserves enough side space for the widest mark at its anchor.
    # This keeps marks on neighboring narrow letters separate at zero advance.
    above_and_below = [bounds(path) for path in marks.values()]
    mark_left = min(extent[0] for extent in above_and_below)
    mark_right = max(extent[2] for extent in above_and_below)
    bodies = {}
    for char, spec in arabic["letters"].items():
        if "base" in spec:
            continue
        body_spec = arabic["bodies"][spec["body"]]
        path = draw(body_spec)
        left, bottom, right, top = bounds(path)
        anchor = body_spec.get("anchor", otRound((left + right) / 2))
        if "dots" in spec:
            dots = int(spec["dots"])
            add_dots(path, anchor, dots, spec.get("dot_edge", top if dots > 0 else bottom))
        bodies[char] = path, anchor

    for char, spec in arabic["letters"].items():
        path, anchor = bodies[spec.get("base", char)]
        left, bottom, right, top = bounds(path)
        box_left = min(left - SIDE_BEARING, anchor + mark_left - MARK_SIDE_CLEARANCE)
        box_right = max(right + SIDE_BEARING, anchor + mark_right + MARK_SIDE_CLEARANCE)
        path = path.transform(translateX=-box_left)
        anchor -= box_left
        if "mark" in spec:
            ornament = spec["mark"]
            below, near, far = mark_edges[ornament]
            y = bottom - MARK_GAP - near if below else top + MARK_GAP - near
            path.addPath(marks[ornament].transform(translateX=anchor, translateY=y))
            if below:
                bottom = far + y
            else:
                top = far + y
        outlines[char] = path
        advances[char] = box_right - box_left
        anchors[char] = (anchor, bottom - MARK_GAP, top + MARK_GAP)

    for char, path in marks.items():
        if len(char) == 1:
            outlines[char] = path
            advances[char] = 0

    for char, spec in symbols.items():
        if "mirror" in spec:
            path = draw(symbols[spec["mirror"]]).transform(scaleX=-1)
        else:
            path = draw(spec)
        left, _, right, _ = bounds(path)
        outlines[char] = path.transform(translateX=SIDE_BEARING - left)
        advances[char] = right - left + 2 * SIDE_BEARING

    for char in (" ", "\u00a0", "\u202f"):
        outlines[char] = pathops.Path()
        advances[char] = SPACE if char != "\u202f" else SPACE // 2

    return outlines, advances, anchors, mark_edges


def features(anchors, mark_edges):
    lines = ["languagesystem DFLT dflt;", "languagesystem arab dflt;"]
    combining = {char: info for char, info in mark_edges.items() if len(char) == 1}
    for char, (below, near, _) in combining.items():
        side = "Bottom" if below else "Top"
        lines.append(f"markClass {name(char)} <anchor 0 {near}> @Mark{side};")

    # ccmp composes Unicode-equivalent spellings in engines that pass the
    # decomposed characters through to OpenType. It never joins two letters.
    canonical = "آأؤإئ"
    modifiers = sorted({unicodedata.normalize("NFD", char)[1] for char in canonical})
    lines.append("@CompositionMarks = [" + " ".join(map(name, modifiers)) + "];")
    lines.extend(("feature ccmp {", "lookupflag UseMarkFilteringSet @CompositionMarks;"))
    for char in canonical:
        base, modifier = unicodedata.normalize("NFD", char)
        lines.append(f"sub {name(base)} {name(modifier)} by {name(char)};")
    lines.append("} ccmp;")

    lines.append("feature mark {")
    for char, (x, bottom, top) in anchors.items():
        lines.append(f"pos base {name(char)} <anchor {x} {top}> mark @MarkTop "
                     f"<anchor {x} {bottom}> mark @MarkBottom;")
    lines.append("} mark;")

    lines.append("feature mkmk {")
    for side, below in (("Top", False), ("Bottom", True)):
        members = [(char, far) for char, (is_below, _, far) in combining.items() if below == is_below]
        group = " ".join(name(char) for char, _ in members)
        lines.append(f"lookup Stack{side} {{")
        lines.append(f"lookupflag UseMarkFilteringSet [{group}];")
        for char, far in members:
            y = far - MARK_GAP if below else far + MARK_GAP
            lines.append(f"pos mark {name(char)} <anchor 0 {y}> mark @Mark{side};")
        lines.append(f"}} Stack{side};")
    lines.append("} mkmk;")
    return "\n".join(lines)


def build(destination):
    outlines, advances, anchors, mark_edges = build_outlines()
    order = [".notdef", " "] + sorted(char for char in outlines if char not in (".notdef", " "))
    destination.mkdir(parents=True, exist_ok=True)
    for truetype in (True, False):
        fb = FontBuilder(UPM, isTTF=truetype)
        fb.font.recalcTimestamp = False
        fb.font["head"].created = TIMESTAMP
        fb.font["head"].modified = TIMESTAMP
        fb.setupGlyphOrder([name(char) for char in order])
        fb.setupCharacterMap({ord(char): name(char) for char in order if len(char) == 1})
        fb.setupNameTable({
            "familyName": {"en": FAMILY, "ar": ARABIC_FAMILY},
            "styleName": {"en": "Regular", "ar": "عادي"},
            "fullName": {"en": FAMILY + " Regular", "ar": ARABIC_FAMILY + " عادي"},
            "uniqueFontIdentifier": "1.000;MUNF;" + POSTSCRIPT,
            "psName": POSTSCRIPT,
            "version": "Version 1.000",
            "description": "A non-cursive geometric Arabic typeface.",
            "sampleText": {"en": "0123456789", "ar": "الخط المنفصل"},
        })
        glyphs = {}
        metrics = {}
        for char in order:
            outline = outlines[char]
            if len(outline):
                outline = pathops.simplify(outline, clockwise=truetype)
            glyph = name(char)
            advance = advances[char]
            if truetype:
                pen = TTGlyphPen(None)
                outline.draw(Cu2QuPen(pen, max_err=0.35))
                glyphs[glyph] = pen.glyph()
                # setupGlyf computes the stored xMin, including off-curve points.
                x_min = 0
            else:
                pen = T2CharStringPen(advance, None)
                outline.draw(pen)
                glyphs[glyph] = pen.getCharString()
                x_min = bounds(outline)[0] if len(outline) else 0
            metrics[glyph] = advance, x_min
        if truetype:
            fb.setupGlyf(glyphs)
            # The left sidebearing equals xMin for TrueType outlines.
            metrics = {glyph: (advance, getattr(glyphs[glyph], "xMin", 0))
                       for glyph, (advance, _) in metrics.items()}
        else:
            fb.setupCFF(POSTSCRIPT, {"FullName": FAMILY + " Regular", "FamilyName": FAMILY,
                                    "Weight": "Regular", "version": "1.000"}, glyphs, {})
        fb.setupHorizontalMetrics(metrics)
        fb.setupHorizontalHeader(ascent=ASCENT, descent=DESCENT, lineGap=0)
        fb.setupOS2(version=4, sTypoAscender=ASCENT, sTypoDescender=DESCENT, sTypoLineGap=0,
                    usWinAscent=ASCENT, usWinDescent=-DESCENT, fsSelection=0xC0,
                    usWeightClass=400, usWidthClass=5, achVendID="MUNF", fsType=0,
                    sCapHeight=520, sxHeight=260)
        fb.setupPost(keepGlyphNames=True)
        addOpenTypeFeaturesFromString(fb.font, features(anchors, mark_edges))
        stem = destination / "Al-Khatt-Al-Munfasil-Regular"
        fb.save(stem.with_suffix(".ttf" if truetype else ".otf"))
        if truetype:
            fb.font.flavor = "woff2"
            fb.save(stem.with_suffix(".woff2"))


def embed_specimen_font(font_path):
    specimen = ROOT / "specimen.html"
    html = specimen.read_text(encoding="utf-8")
    payload = b64encode(font_path.read_bytes()).decode("ascii")
    pattern = r"/\* embedded-woff2 \*/ url\('[^']*'\)"
    replacement = f"/* embedded-woff2 */ url('data:font/woff2;base64,{payload}')"
    updated, count = re.subn(pattern, replacement, html)
    if count != 1:
        raise ValueError("Expected one embedded WOFF2 source in specimen.html")
    if updated != html:
        specimen.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Build fonts into a different directory.")
    args = parser.parse_args()
    destination = args.output or ROOT / "fonts"
    build(destination)
    if args.output is None:
        embed_specimen_font(destination / "Al-Khatt-Al-Munfasil-Regular.woff2")
