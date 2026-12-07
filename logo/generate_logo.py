"""Regenerate the Catwing logos that include the wordmark.

Run with Pillow (with libraqm), FontTools and CairoSVG installed. The existing
SVG contains the full-resolution wing artwork and Outfit font. Output defaults
to logo/output/. Run with --output-dir logo from the repo root to refresh the kit.
"""

import argparse
import base64
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

from cairosvg import svg2png
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageFont

LOGO_DIR = Path(__file__).resolve().parent
SVG_NS = "{http://www.w3.org/2000/svg}"
WORDMARK = "Catwing"
WEIGHT = 700
CHARCOAL = "#1a1a2e"
WHITE = "#ffffff"
DARK = "#0f1923"


def wordmark_path(font_bytes):
    """Build a kerned Outfit Bold outline and return its actual ink bounds."""
    font = TTFont(BytesIO(font_bytes))
    units = font["head"].unitsPerEm
    layout = ImageFont.truetype(BytesIO(font_bytes), units, layout_engine=ImageFont.Layout.RAQM)
    layout.set_variation_by_axes([WEIGHT])
    glyphs = font.getGlyphSet(location={"wght": WEIGHT})
    character_map = font.getBestCmap()
    outline = SVGPathPen(glyphs)
    bounds = BoundsPen(glyphs)
    for index, character in enumerate(WORDMARK, start=1):
        advance = layout.getlength(WORDMARK[:index]) - layout.getlength(character)
        glyph = glyphs[character_map[ord(character)]]
        transform = (1, 0, 0, -1, advance, 0)
        glyph.draw(TransformPen(outline, transform))
        glyph.draw(TransformPen(bounds, transform))
    return outline.getCommands(), bounds.bounds


def stacked_layout(canvas, wing_ratio, word_ratio):
    wing_height = 830
    wing_width = wing_height * wing_ratio
    word_height = wing_width / word_ratio
    gap = wing_height * 11 / 160
    left = (canvas[0] - wing_width) / 2
    top = (canvas[1] - wing_height - gap - word_height) / 2
    return (left, top, wing_width, wing_height), (
        left, top + wing_height + gap, wing_width, word_height,
    )


def horizontal_layout(canvas, wing_ratio, word_ratio):
    # The approved header sample uses 150 px of artwork in a 160 px logo slot.
    scale = (canvas[0] * 150 / 160) / (132 * wing_ratio + 42 + 78 * word_ratio)
    wing_height = 132 * scale
    wing_width = wing_height * wing_ratio
    word_height = 78 * scale
    left = canvas[0] * 5 / 160
    center = canvas[1] / 2
    return (left, center - wing_height / 2, wing_width, wing_height), (
        left + wing_width + 42 * scale,
        center - word_height / 2 + 3 * scale,
        word_height * word_ratio,
        word_height,
    )


def render_svg(canvas, wordmark, word_box, color, wing=None, background=None, font_data=None):
    width, height = canvas
    outline, (left, top, right, bottom) = wordmark
    word_x, word_y, word_width, word_height = word_box
    shapes = []
    if font_data:
        shapes.append(f'<metadata id="outfit-font">{font_data}</metadata>')
    if background:
        shapes.append(f'<rect width="{width}" height="{height}" fill="{background}"/>')
    if wing:
        wing_uri, source_size, crop, box = wing
        x, y, box_width, box_height = box
        crop_x, crop_y, crop_right, crop_bottom = crop
        source_width, source_height = source_size
        shapes.append(
            f'<svg x="{x:.6f}" y="{y:.6f}" width="{box_width:.6f}" height="{box_height:.6f}" '
            f'viewBox="{crop_x} {crop_y} {crop_right - crop_x} {crop_bottom - crop_y}" '
            'overflow="hidden">'
            f'<image width="{source_width}" height="{source_height}" href="{wing_uri}"/>'
            '</svg>'
        )
    scale_x = word_width / (right - left)
    scale_y = word_height / (bottom - top)
    shapes.append(
        f'<path fill="{color}" d="{outline}" '
        f'transform="translate({word_x - left * scale_x:.6f} {word_y - top * scale_y:.6f}) '
        f'scale({scale_x:.8f} {scale_y:.8f})"/>'
    )
    shapes_xml = "\n  ".join(shapes)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="{SVG_NS[1:-1]}" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{WORDMARK}">\n'
        f'  {shapes_xml}\n</svg>\n'
    )


def generate(output_dir):
    master = ET.parse(LOGO_DIR / "catwing_full.svg")
    wing_uri = master.find(f".//{SVG_NS}image").attrib["href"]
    font_data = master.find(f".//{SVG_NS}metadata[@id='outfit-font']").text
    wordmark = wordmark_path(base64.b64decode(font_data))
    left, top, right, bottom = wordmark[1]
    word_ratio = (right - left) / (bottom - top)

    with Image.open(BytesIO(base64.b64decode(wing_uri.split(",", 1)[1]))) as image:
        source_size = image.size
        # Measure the emblem without nearly transparent edge pixels.
        crop = image.getchannel("A").point(lambda opacity: 255 if opacity > 64 else 0).getbbox()
    wing_ratio = (crop[2] - crop[0]) / (crop[3] - crop[1])

    output_dir.mkdir(parents=True, exist_ok=True)
    for suffix, color, background in (("", CHARCOAL, None), ("_dark", WHITE, DARK)):
        canvas = (936, 1165)
        wing_box, word_box = stacked_layout(canvas, wing_ratio, word_ratio)
        wing = (wing_uri, source_size, crop, wing_box)
        stacked = render_svg(canvas, wordmark, word_box, color, wing, background)
        with Image.open(BytesIO(svg2png(bytestring=stacked.encode()))) as rendered:
            for size, dimensions in ((1200, canvas), (600, (468, 582)), (300, (234, 291))):
                rendered.resize(dimensions, Image.Resampling.LANCZOS).save(
                    output_dir / f"catwing_full{suffix}_{size}.png", optimize=True,
                )
        if background is None:
            master_svg = render_svg(canvas, wordmark, word_box, color, wing, font_data=font_data)
            (output_dir / "catwing_full.svg").write_text(master_svg, encoding="utf-8")

        canvas = (800, 400)
        wing_box, word_box = horizontal_layout(canvas, wing_ratio, word_ratio)
        wing = (wing_uri, source_size, crop, wing_box)
        horizontal = render_svg(canvas, wordmark, word_box, color, wing, background)
        svg2png(bytestring=horizontal.encode(), write_to=str(output_dir / f"catwing_horiz{suffix}_800x400.png"))

    canvas = (583, 205)
    word_width = 462
    word_height = word_width / word_ratio
    word_box = ((canvas[0] - word_width) / 2, (canvas[1] - word_height) / 2, word_width, word_height)
    standalone = render_svg(canvas, wordmark, word_box, CHARCOAL)
    svg2png(bytestring=standalone.encode(), write_to=str(output_dir / "catwing_wordmark_600.png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=LOGO_DIR / "output")
    generate(parser.parse_args().output_dir)
