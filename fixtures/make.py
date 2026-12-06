"""Draw the OCR inputs. The expected regions are recorded independently."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from time import gmtime


def fixture_font():
    from PIL import ImageFont

    paths = (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )
    for path in paths:
        if Path(path).is_file():
            return ImageFont.truetype(path, 48)
    raise SystemExit("fixture font unavailable (requires Arial or DejaVu Sans)")


def draw_sheet(font, labels):
    from PIL import Image, ImageDraw

    sheet = Image.new("RGB", (1200, 600), "white")
    drawing = ImageDraw.Draw(sheet)
    for x, y, label in labels:
        drawing.text((x, y), label, font=font, anchor="lm", fill="black")
    return sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--wrong", action="store_true", help="change the second left label")
    args = parser.parse_args()
    font = fixture_font()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    left_label = "Glass lids" if args.wrong else "Glass jars"
    columns = draw_sheet(font, [
        (90, 150, "Paper boats"),
        (90, 370, left_label),
        (715, 210, "Grüne Töpfe"),
        (715, 445, "Zwölf Gläser"),
    ])
    cover = draw_sheet(font, [(96, 130, "Copper tray"), (96, 450, "Blue handle")])
    next_page = draw_sheet(font, [(96, 210, "Silent latch")])
    stamp = gmtime(0)
    png = args.output_dir / "columns.png"
    pdf = args.output_dir / "cover.pdf"
    for path in (png, pdf):
        if path.exists() and not path.is_file():
            raise OSError(f"{path}: expected a regular file")
    with TemporaryDirectory(dir=args.output_dir) as pending:
        staged_png = Path(pending) / png.name
        staged_pdf = Path(pending) / pdf.name
        columns.save(staged_png)
        with staged_pdf.open("wb") as stream:
            cover.save(stream, format="PDF", resolution=144.0, save_all=True,
                       append_images=[next_page], title="Synthetic cover",
                       creationDate=stamp, modDate=stamp)
        staged_pdf.replace(pdf)
        staged_png.replace(png)


if __name__ == "__main__":
    try:
        main()
    except ImportError as error:
        raise SystemExit(f"fixture generator requires Pillow: {error}")
    except OSError as error:
        raise SystemExit(f"cannot write fixture: {error}")
