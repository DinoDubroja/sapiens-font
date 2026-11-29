"""Build and verify the Sapiens v3 release from the checked-in v2.1 masters."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from string import ascii_lowercase
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo

from fontTools import subset
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
MASTERS = ROOT / "sources" / "v2.1"
APPROVED = ROOT / "fonts"
OUTPUT = ROOT / "build"
FAMILY = "Sapiens"
VERSION = "3.001"
WEIGHTS = {"Regular": 400, "Bold": 700}
SPACE_WIDTH = 300
C_GAIN = 80
GLYPH = "I.spearhead"
SET_NAME = "Spearhead I"
SPECIMEN = "Sapiens-Standard-Specimen-v3.svg"
TEMPLATE = MASTERS / "Sapiens-Standard-Specimen-v2.1.svg"
ARCHIVE = "Sapiens-Font.zip"
# This OpenType timestamp is part of the approved v3 binaries.
RELEASE_MODIFIED = 3_878_755_200
SVG = "{http://www.w3.org/2000/svg}"
INK = "{http://www.inkscape.org/namespaces/inkscape}"
ET.register_namespace("", SVG[1:-1])
ET.register_namespace("inkscape", INK[1:-1])


def recording(glyph):
    pen = RecordingPen()
    glyph.draw(pen)
    return pen.value


def glyph_remapping(cmap):
    return {cmap[ord(char)]: cmap[ord(char.upper())] for char in ascii_lowercase + "čćđšž"}


def write_svg(root, path):
    ET.indent(root)
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    # The approved SVG uses CRLF, independently of the build platform.
    path.write_bytes(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))


# Reconnect the surviving edge across each protrusion. Each replacement
# is a line endpoint or a cubic's two control points and endpoint.
TRIMS = {
    "Regular": {
        "A": [
            ((423, 262), [(420, 274, 416, 286, 413, 297)]),
            ((110, 257), [(106, 245, 102, 234, 98, 223)]),
        ],
        "B": [
            ((144, 592), [(135, 596, 126, 604, 118, 606),
                          (109, 608, 108, 601, 108, 591), (108, 569)]),
            ((87, 264), [(86, 247, 85, 229, 84, 213)]),
        ],
        "D": [((164, 626), [(151, 641, 137, 651, 127, 645),
                           (120, 641, 119, 630, 119, 618)])],
        "Đ": [((119, 618), [(119, 630, 120, 641, 127, 645),
                           (137, 651, 151, 641, 164, 626)])],
        "E": [((56, 328), [(56, 292)])],
        "F": [((76, 368), [(75, 348, 74, 328, 73, 308)])],
        "K": [((82, 320), [(82, 241)])],
        "P": [((130, 307), [(130, 295, 130, 283, 129, 271)])],
        "R": [((173, 334), [(171, 313, 169, 293, 167, 274)])],
    },
    "Bold": {
        "A": [
            ((439, 251), [(433, 271, 428, 291, 422, 311)]),
            ((101, 268), [(95, 252, 90, 235, 84, 219)]),
        ],
        "B": [
            ((156, 590), [(142, 596, 122, 613, 109, 609),
                          (98, 606, 96, 593, 96, 580), (95, 552)]),
            ((75, 276), [(74, 253, 72, 230, 71, 207)]),
        ],
        "D": [((173, 627), [(156, 648, 136, 661, 121, 653),
                           (111, 648, 106, 628, 106, 609)])],
        "Đ": [((106, 609), [(106, 628, 111, 648, 121, 653),
                           (136, 661, 156, 648, 173, 627)])],
        "E": [((44, 340), [(43, 321, 42, 301, 42, 282)])],
        "F": [((64, 368), [(63, 347, 61, 326, 59, 305)])],
        "K": [((70, 340), [(70, 239)])],
        "P": [((118, 321), [(118, 301, 117, 280, 116, 260)])],
        "R": [((161, 358), [(159, 329, 156, 298, 153, 267)])],
    },
}
# For stems exposed by trimming a left overhang, retain the right
# bearing and restore a similar left bearing with the same shift in both weights.
LEFT_SHIFT = {"B": 45, "D": 70, "E": 22, "F": 28, "K": 50, "P": 90, "R": 120}
C_LETTERS = "CČĆ"


def bounds(glyph):
    pen = BoundsPen(None)
    glyph.draw(pen)
    return pen.bounds


def contours(glyph):
    parts = []
    for op, args in recording(glyph):
        if op == "moveTo":
            parts.append([])
        parts[-1].append((op, args))
    return parts


def trim(outline, start, replacement):
    """Replace the outline arc from start to the replacement's final point."""
    first = outline[0][1][0]
    edges = outline[1:-1]
    if edges[-1][1][-1] != first:
        edges = [*edges, ("lineTo", (first,))]
    vertices = [args[-1] for _, args in edges]
    end = replacement[-1][-2:]
    assert vertices.count(start) == vertices.count(end) == 1, (start, end)
    start_index, end_index = vertices.index(start), vertices.index(end)
    if end_index < start_index:
        kept = edges[end_index + 1:start_index + 1]
    else:
        kept = edges[end_index + 1:] + edges[:start_index + 1]
    rebuilt = [("moveTo", (start,))]
    for coordinates in replacement:
        points = tuple(zip(coordinates[::2], coordinates[1::2]))
        rebuilt.append(("curveTo" if len(points) == 3 else "lineTo", points))
    return rebuilt + kept + [("closePath", ())]


def draw_operations(operations, pen):
    for op, args in operations:
        getattr(pen, op)(*args)


def charstring(font, width):
    cff = font["CFF "].cff
    top = cff.topDictIndex[0]
    private = top.Private
    delta = None if width == private.defaultWidthX else width - private.nominalWidthX
    pen = T2CharStringPen(delta, None, roundTolerance=0)
    return pen, top, cff


def finish_glyph(font, glyph_name, width, pen, top, cff):
    result = pen.getCharString(private=top.Private, globalSubrs=cff.GlobalSubrs)
    outline = BoundsPen(None)
    result.draw(outline)
    assert result.width == width
    top.CharStrings[glyph_name] = result
    lsb = round(outline.bounds[0]) if outline.bounds else 0
    font["hmtx"][glyph_name] = (width, lsb)


def repair_capitals(font, style):
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    for char, edits in TRIMS[style].items():
        name = cmap[ord(char)]
        glyph = glyphs[name]
        outer, *counters = contours(glyph)
        for start, replacement in edits:
            outer = trim(outer, start, replacement)
        shift = LEFT_SHIFT.get(char, 0)
        width = glyph.width - shift
        pen, top, cff = charstring(font, width)
        shifted = TransformPen(pen, (1, 0, 0, 1, -shift, 0))
        for part in (outer, *counters):
            draw_operations(part, shifted)
        finish_glyph(font, name, width, pen, top, cff)

    cap = glyphs[cmap[ord("C")]]
    reference_body, = contours(cap)
    _, bottom, _, top = bounds(cap)
    scale = 1 + C_GAIN / (top - bottom)
    for char in C_LETTERS:
        name = cmap[ord(char)]
        glyph = glyphs[name]
        body, *accents = contours(glyph)
        assert body == reference_body
        pen, top, cff = charstring(font, glyph.width)
        draw_operations(body, TransformPen(pen, (1, 0, 0, scale, 0, (1 - scale) * bottom)))
        for accent in accents:
            draw_operations(accent, TransformPen(pen, (1, 0, 0, 1, 0, C_GAIN)))
        finish_glyph(font, name, glyph.width, pen, top, cff)


def make_all_caps(font):
    remap = glyph_remapping(font.getBestCmap())
    for table in font["cmap"].tables:
        table.cmap = {code: remap.get(name, name) for code, name in table.cmap.items()}
    remapped_tables = deepcopy(font["cmap"].tables)

    pen, top, cff = charstring(font, SPACE_WIDTH)
    finish_glyph(font, "space", SPACE_WIDTH, pen, top, cff)
    font["OS/2"].sxHeight = 0

    options = subset.Options()
    options.glyph_names = True
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.name_legacy = True
    options.notdef_outline = True
    options.recalc_average_width = True
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(glyphs=[name for name in font.getGlyphOrder() if name not in remap])
    subsetter.subset(font)
    font["cmap"].tables = remapped_tables


def filename(style):
    return f"Sapiens-{style}.otf"


def rename(font, style):
    ps_name = Path(filename(style)).stem
    full_name = f"{FAMILY} {style}"
    values = {1: FAMILY, 3: f"{VERSION};SPNS;{ps_name}", 4: full_name,
              5: f"Version {VERSION}", 6: ps_name, 16: FAMILY}
    for name in font["name"].names:
        if name.nameID in values:
            name.string = values[name.nameID]
    cff = font["CFF "].cff
    cff.fontNames[0] = ps_name
    top = cff.topDictIndex[0]
    top.FamilyName, top.FullName, top.version = FAMILY, full_name, VERSION
    font["head"].fontRevision = float(VERSION)


def verify(original, revised, style):
    with TTFont(original) as old, TTFont(revised, checkChecksums=2) as new:
        new.ensureDecompiled()
        old_cmap, new_cmap = old.getBestCmap(), new.getBestCmap()
        remap = glyph_remapping(old_cmap)
        table_key = lambda t: (t.platformID, t.platEncID, t.language)
        assert {table_key(t): t.cmap for t in new["cmap"].tables} == {
            table_key(t): {cp: remap.get(name, name) for cp, name in t.cmap.items()}
            for t in old["cmap"].tables
        }
        assert set(new_cmap) == set(old_cmap)
        old_glyphs, new_glyphs = old.getGlyphSet(), new.getGlyphSet()
        assert set(new_glyphs) == set(old_glyphs) - remap.keys()
        modified = {old_cmap[ord(ch)] for ch in (*TRIMS[style], *C_LETTERS)}
        for name in new_glyphs:
            before, after = old_glyphs[name], new_glyphs[name]
            if name not in modified:
                assert recording(before) == recording(after), name
                if name != "space":
                    assert old["hmtx"][name] == new["hmtx"][name]
            else:
                assert recording(before) != recording(after), name
                assert len(contours(before)) == len(contours(after)), name
        for char in C_LETTERS:
            name = new_cmap[ord(char)]
            a = bounds(old_glyphs[name])
            b = bounds(new_glyphs[name])
            assert abs(a[0] - b[0]) < 0.02 and abs(a[2] - b[2]) < 0.02
            assert abs(a[1] - b[1]) < 0.02 and abs(a[3] + C_GAIN - b[3]) < 0.02
            assert old_glyphs[name].width == new_glyphs[name].width
        assert new["OS/2"].usWinAscent >= new["head"].yMax

        feature, = new["GSUB"].table.FeatureList.FeatureRecord
        assert feature.FeatureTag == "ss01"
        assert new["name"].getDebugName(feature.Feature.FeatureParams.UINameID) == SET_NAME
        lookup, = [new["GSUB"].table.LookupList.Lookup[x] for x in feature.Feature.LookupListIndex]
        subtable, = lookup.SubTable
        assert subtable.mapping == {"I": GLYPH}
        assert new_glyphs["I"].width == new_glyphs[GLYPH].width == 404
        assert GLYPH not in new_cmap.values()
        assert new_glyphs["space"].width == SPACE_WIDTH
        names = new["name"]
        assert names.getDebugName(1) == names.getDebugName(16) == FAMILY
        assert names.getDebugName(2) == names.getDebugName(17) == style
        assert names.getDebugName(5) == f"Version {VERSION}"
        assert names.getDebugName(6) == revised.stem
        cff = new["CFF "].cff
        assert cff.fontNames == [revised.stem]
        assert cff.topDictIndex[0].FamilyName == FAMILY
        assert new["OS/2"].usWeightClass == WEIGHTS[style]
        c_height = bounds(new_glyphs["C"])[3] - bounds(new_glyphs["C"])[1]
        print(f"{style}: 31 capital pairs, C height {c_height:.1f}, 300-unit space and ss01 verified.")


def specimen_row(text, group, glyphset, cmap, upem, column, *, page_height=1364):
    size = float(text.attrib["font-size"])
    x, y = float(text.attrib["x"]), float(text.attrib["y"])
    alignment = text.get("text-anchor")
    scale = size / upem
    glyphs = [glyphset[cmap[ord(char)]] for char in text.text]
    advance = sum(glyph.width for glyph in glyphs)
    start = x - scale * advance / 2 if alignment == "middle" else x
    group.set("transform", f"translate({start:.4f},{y:g}) scale({scale:.6f},{-scale:.6f})")

    for path in list(group.findall(SVG + "path")):
        group.remove(path)

    pos = 0
    for glyph in glyphs:
        pen = SVGPathPen(glyphset)
        glyph.draw(pen)
        path = pen.getCommands()
        if path:
            ET.SubElement(group, SVG + "path", {"d": path, "transform": f"translate({pos},0)"})
            bounds = BoundsPen(glyphset)
            glyph.draw(bounds)
            xmin, ymin, xmax, ymax = bounds.bounds
            assert column - 4 <= start + (pos + xmin) * scale <= start + (pos + xmax) * scale <= column + 540
            assert 0 < y - ymax * scale < y - ymin * scale < page_height
        pos += glyph.width


LOWER_INPUT_OFFSET = 6


def build_specimen():
    root = ET.parse(TEMPLATE).getroot()
    root.find(SVG + "title").text = f"{FAMILY} · All-caps Regular and Bold type specimen"
    desc = root.find(SVG + "desc")
    desc.text = ("Both uppercase and lowercase input display as capitals. "
                 "The comparison uses either ordinary I or Spearhead I via ss01. " + desc.text)
    layout = root.find(f"{SVG}g[@id='layout']")
    for item in layout.findall(SVG + "text"):
        if item.text == "Sapiens":
            item.text = FAMILY
        elif item.text and "v2.1" in item.text:
            item.text = item.text.replace("v2.1", f"v{VERSION}")

    outlines = root.find(f"{SVG}g[@id='outlines']")
    outlines.set(INK + "label", f"Reference outlines · {FAMILY}")
    editable = root.find(f"{SVG}g[@id='editable']")
    page_height = int(root.get("height"))
    for style, column, paths, texts in zip(WEIGHTS, (50, 650), outlines, editable, strict=True):
        texts.set("font-family", FAMILY)
        assert len(paths) == len(texts) == 75
        with TTFont(OUTPUT / filename(style)) as font:
            cmap, glyphs = font.getBestCmap(), font.getGlyphSet()
            upem = font["head"].unitsPerEm
            for path, text in zip(paths, texts, strict=True):
                full_text = "".join(text.itertext())
                assert full_text == path.get("aria-label")
                if text.get("data-sample") == "alphabet" and full_text.islower():
                    text.set("y", str(int(text.get("y")) + LOWER_INPUT_OFFSET))

                span = text.find(SVG + "tspan")
                active = span is not None and span.get("style") == 'font-feature-settings:"ss01" 1'
                path_cmap = {**cmap, ord("I"): GLYPH} if active else cmap
                sample = ET.Element(text.tag, text.attrib)
                sample.text = full_text
                specimen_row(sample, path, glyphs, path_cmap, upem, column, page_height=page_height)
    return root

def approved_match(generated):
    expected = APPROVED / generated.name
    payload = generated.read_bytes()
    digest = sha256(payload).hexdigest()
    if payload != expected.read_bytes():
        raise RuntimeError(f"{generated.name} differs from the approved baseline ({digest})")
    print(f"{digest}  {generated.name}")


def package(files, path):
    modified = datetime(1904, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=RELEASE_MODIFIED)
    stamp = modified.timetuple()[:6]
    # Stored entries keep the archive reproducible across compression libraries.
    with ZipFile(path, "w") as archive:
        for file in files:
            member = ZipInfo(file.name, stamp)
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, file.read_bytes())


def main():
    OUTPUT.mkdir(exist_ok=True)
    built = []
    for style in WEIGHTS:
        original = MASTERS / f"Sapiens-v2.1-{style}.otf"
        out = OUTPUT / filename(style)
        with TTFont(original, recalcTimestamp=False) as font:
            repair_capitals(font, style)
            make_all_caps(font)
            rename(font, style)
            font["head"].modified = RELEASE_MODIFIED
            font.save(out)
        verify(original, out, style)
        approved_match(out)
        built.append(out)

    specimen = OUTPUT / SPECIMEN
    write_svg(build_specimen(), specimen)
    approved_match(specimen)
    archive = OUTPUT / ARCHIVE
    package([*built, specimen, ROOT / "OFL.txt"], archive)
    print(f"{sha256(archive.read_bytes()).hexdigest()}  {archive.name}")


if __name__ == "__main__":
    main()
