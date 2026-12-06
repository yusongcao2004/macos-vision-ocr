"""Read local images with the native helper, or check a saved OCR result."""

import argparse
from decimal import Decimal
import json
import subprocess
import sys
import unicodedata
from pathlib import Path


def load_json(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def write_output(text):
    # Flush within the command so a failed redirect is reported to the caller.
    with open(sys.stdout.fileno(), "w", encoding="utf-8", closefd=False) as stream:
        print(text, file=stream)


def pages_by_key(document, *, expected=False):
    if not isinstance(document, dict) or not isinstance(document.get("pages"), list):
        raise ValueError("expected an object with a pages array")
    if not document["pages"]:
        raise ValueError("pages array is empty")
    indexed = {}
    for page in document["pages"]:
        if not isinstance(page, dict):
            raise ValueError("invalid page object")
        name, number = page.get("source"), page.get("page")
        if not isinstance(name, str) or not name or type(number) is not int or number < 1:
            raise ValueError("invalid page identity")
        key = (name, number)
        if key in indexed:
            raise ValueError(f"{name} page {number}: duplicate page")
        if not expected and any(type(page.get(k)) is not int or page[k] < 1
                                for k in ("width", "height")):
            raise ValueError(f"{name} page {number}: invalid pixel dimensions")
        if not isinstance(page.get("lines"), list):
            raise ValueError(f"{name} page {number}: missing lines array")
        field = "region" if expected else "box"
        for i, line in enumerate(page["lines"], 1):
            where = f"{name} page {number} line {i}"
            if not isinstance(line, dict) or not isinstance(line.get("text"), str):
                raise ValueError(f"{where}: missing line text")
            rect = line.get(field)
            if (not isinstance(rect, list) or len(rect) != 4 or
                    any(type(v) not in (int, float) or not 0 <= v <= 1 for v in rect)):
                raise ValueError(f"{where}: invalid {field}")
            x, y, a, b = rect
            # Floating point sums of Vision's origin and extent can round up by one ulp.
            if expected:
                fits = x < a and y < b
            else:
                fits = a > 0 and b > 0 and x + a <= 1 + 1e-12 and y + b <= 1 + 1e-12
            if not fits:
                raise ValueError(f"{where}: invalid {field} bounds")
        indexed[key] = page
    return indexed


def center(box):
    # Keep decimal ties intact when testing an edge or sorting two centers.
    x, y, width, height = (Decimal(str(value)) for value in box)
    return x + width / 2, y + height / 2


def order_pages(actual, split=None):
    if split is not None:
        split = Decimal(str(split))

    def reading_key(line):
        x, y = center(line["box"])
        return (split is not None and x >= split, y, line["box"][0])

    for page in pages_by_key(actual).values():
        page["lines"].sort(key=reading_key)
    return actual


def compare(expected, actual):
    references = pages_by_key(expected, expected=True)
    results = pages_by_key(actual)
    for name, number in results:
        if (name, number) not in references:
            yield f"{name} page {number}: unexpected page"
    for key, reference in references.items():
        where = f"{key[0]} page {key[1]}"
        if key not in results:
            yield f"{where}: missing page"
            continue
        wanted, found = reference["lines"], results[key]["lines"]
        if len(found) != len(wanted):
            yield f"{where}: expected {len(wanted)} lines, found {len(found)}"
        for i, (target, observed) in enumerate(zip(wanted, found), 1):
            text = target["text"]
            if unicodedata.normalize("NFC", text) != unicodedata.normalize("NFC", observed["text"]):
                yield f"{where} line {i}: expected {text!r}, got {observed['text']!r}"
            x, y = center(observed["box"])
            left, top, right, bottom = (Decimal(str(value)) for value in target["region"])
            if not (left <= x <= right and top <= y <= bottom):
                yield (f"{where} line {i} {text!r}: center ({x:.3f}, {y:.3f}) "
                       f"outside {target['region']}")


def split_position(value):
    split = float(value)
    if not 0 < split < 1:
        raise argparse.ArgumentTypeError("split must be between 0 and 1 (exclusive)")
    return split


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    read = commands.add_parser("read", help="recognize and order lines; write JSON to stdout")
    read.add_argument("--engine", type=Path, default=Path(__file__).resolve().with_name("ocr_pages"))
    read.add_argument("--languages", help="comma-separated Vision language preferences")
    read.add_argument("--split", type=split_position, help="horizontal position dividing two columns")
    read.add_argument("files", nargs="+")
    check = commands.add_parser("check", help="compare saved lines with an expected page layout")
    check.add_argument("expected", type=Path)
    check.add_argument("actual", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "check":
            expected = load_json(args.expected)
            errors = list(compare(expected, load_json(args.actual)))
            if errors:
                print("\n".join(errors), file=sys.stderr)
                return 1
            write_output(f"PASS: {len(expected['pages'])} page(s) matched")
            return 0

        command = [str(args.engine.absolute())]
        if args.languages is not None:
            command.extend(["--languages", args.languages])
        run = subprocess.run(command + ["--"] + args.files,
                             stdout=subprocess.PIPE)
        if run.returncode:
            return run.returncode if run.returncode > 0 else 1
        actual = order_pages(json.loads(run.stdout), args.split)
        write_output(json.dumps(actual, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RecursionError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
