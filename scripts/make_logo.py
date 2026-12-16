#!/usr/bin/env python3
"""Generate the OTH logo and mark as SVG files.

The mark is a rounded square holding a cycle arrow (tests run again and again)
around a check mark (pass or fail). The logo is the mark beside the "OTH" and
"OLCF TEST HARNESS" wordmark.

The text is written as <text> elements. When Inkscape is installed, it is
converted to outlines so the logo looks the same on machines without the font.

    python scripts/make_logo.py [--output-dir DIR]
"""

import argparse
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Tuple

DEFAULT_OUTPUT_DIR = (
    Path(__file__).resolve().parent.parent / "doc-sphinx/source/_static/images"
)

DARK = "#007833"
BARK = "#585858"
CREAM = "#f8f8f8"
LIGHT = "#00cc99"
FONT = "DejaVu Sans, Liberation Sans, Arial, sans-serif"


def _point(angle: float, radius: float = 32, center: float = 60) -> Tuple[float, float]:
    """The point at ``angle`` degrees, clockwise from the right, on the ring."""
    rad = math.radians(angle)
    return center + radius * math.cos(rad), center + radius * math.sin(rad)


def mark_body() -> str:
    """The drawing of the mark, in a 120 x 120 box."""
    start_x, start_y = _point(-35)
    end_x, end_y = _point(265)
    return f"""<rect width="120" height="120" rx="28" fill="{DARK}"/>
<path d="M{start_x:.1f} {start_y:.1f} A32 32 0 1 1 {end_x:.1f} {end_y:.1f}" fill="none" stroke="{CREAM}" stroke-width="8" stroke-linecap="round"/>
<path d="M{end_x - 1:.1f} {end_y - 11:.1f} L{end_x + 14:.1f} {end_y:.1f} L{end_x - 1:.1f} {end_y + 11:.1f} Z" fill="{CREAM}" stroke="{CREAM}" stroke-width="3" stroke-linejoin="round"/>
<path d="M43 62 L55 74 L79 47" fill="none" stroke="{LIGHT}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>"""


def wordmark_body() -> str:
    return f"""<text x="132" y="68" font-family="{FONT}" font-weight="700" font-size="58" letter-spacing="2" fill="{DARK}">OTH</text>
<text x="134" y="98" font-family="{FONT}" font-weight="400" font-size="19" letter-spacing="1.5" fill="{BARK}">OLCF TEST HARNESS</text>"""


def svg(width: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 120" '
        f'width="{width}" height="120">{body}</svg>\n'
    )


def text_to_outlines(path: Path) -> None:
    """Convert the text of an SVG to paths, if Inkscape is available."""
    inkscape = shutil.which("inkscape")
    if inkscape is None:
        print(
            f"inkscape not found: the text in {path.name} still needs the font",
            file=sys.stderr,
        )
        return
    with tempfile.TemporaryDirectory() as tmp:
        converted = Path(tmp, path.name)
        subprocess.run(
            [
                inkscape,
                str(path),
                "--export-text-to-path",
                "--export-plain-svg",
                "-o",
                str(converted),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        path.write_text(converted.read_text())


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the OTH logo and mark.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="where to write oth_logo.svg and oth_mark.svg",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    mark = args.output_dir / "oth_mark.svg"
    mark.write_text(svg(120, mark_body()))

    logo = args.output_dir / "oth_logo.svg"
    logo.write_text(svg(440, mark_body() + wordmark_body()))
    text_to_outlines(logo)

    print(f"wrote {mark} and {logo}")


if __name__ == "__main__":
    main()
