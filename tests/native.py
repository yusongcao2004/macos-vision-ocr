"""Exercise the native helper in the temporary directory supplied by run.sh."""

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEADLINE = time.monotonic() + 140


def run(*args, timeout=140):
    remaining = max(0.1, min(timeout, DEADLINE - time.monotonic()))
    return subprocess.run(args, capture_output=True, encoding="utf-8", timeout=remaining)


def require(result, code=0, message=None):
    if result.returncode != code or (message and message not in result.stderr):
        raise ValueError(f"{Path(result.args[0]).name} exited {result.returncode} "
                         f"(expected {code}). stderr: {result.stderr.strip()}")
    return result.stdout


def skip(reason):
    print(f"SKIP: {reason}")
    return 77


def write_scaled_pdf(path):
    # A 50 x 100 crop, rotated 90 degrees, with three points per coordinate unit.
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Count 1/Kids[3 0 R]>>",
               b"<</Type/Page/Parent 2 0 R/Resources<<>>/MediaBox[0 0 300 300]"
               b"/CropBox[10 20 60 120]/Rotate 90/UserUnit 3>>"]
    with path.open("wb") as stream:
        stream.write(b"%PDF-1.6\n")
        offsets = []
        for i, contents in enumerate(objects, 1):
            offsets.append(stream.tell())
            stream.write(b"%d 0 obj\n" % i + contents + b"\nendobj\n")
        xref = stream.tell()
        stream.write(b"xref\n0 4\n0000000000 65535 f \n")
        for offset in offsets:
            stream.write(b"%010d 00000 n \n" % offset)
        stream.write(b"trailer\n<</Size 4/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % xref)


def main(work):
    if sys.platform != "darwin":
        return skip("native Vision OCR requires macOS")
    mac_version = tuple(map(int, platform.mac_ver()[0].split(".")[:2]))
    if mac_version < (10, 15):
        return skip("the text recognition API requires macOS 10.15 or later")
    if not shutil.which("xcrun"):
        return skip("the macOS developer tools are unavailable")
    compiler = run("xcrun", "--find", "clang")
    sdk = run("xcrun", "--show-sdk-path")
    if compiler.returncode or sdk.returncode:
        return skip("clang or the macOS SDK is unavailable")
    header = "System/Library/Frameworks/Vision.framework/Headers/VNRecognizeTextRequest.h"
    if not (Path(sdk.stdout.strip()) / header).is_file():
        return skip("the installed SDK lacks the Vision text recognition interface")

    def build(source, executable):
        require(run(compiler.stdout.strip(), "-fobjc-arc", "-Wall", "-Wextra", source,
                    "-framework", "Foundation", "-framework", "CoreGraphics",
                    "-framework", "ImageIO", "-framework", "Vision", "-o", executable))

    engine = work / "ocr_pages"
    build(ROOT / "ocr_pages.m", engine)
    require(run(engine), 2, "Usage:")
    require(run(engine, "--help"))
    require(run(engine, "--", ""), 2, "Usage:")
    require(run(engine, "--", b"bad\xff.png"), 2, "UTF-8")
    require(run(engine, "--languages", "en-US,", "test.png"), 2, "Usage:")
    require(run(engine, "--languages", "en-US,  ", "test.png"), 2, "Usage:")
    require(run(engine, "--languages", "en-US,-tag", "test.png"), 2, "Usage:")
    require(run(engine, "a/test.png", "b/test.png"), 2, "duplicate input filename")
    require(run(engine, work / "absent.png"), 1, "cannot read input")
    pipe = work / "pipe.pdf"
    os.mkfifo(pipe)
    require(run(engine, pipe, timeout=3), 1, "expected a regular file")
    broken = work / "broken.png"
    broken.write_bytes(b"synthetic invalid image")
    require(run(engine, broken), 1, "cannot decode")
    print("PASS: native argument, missing-file and malformed-image checks")

    try:
        from PIL import Image, ImageChops
    except ImportError:
        return skip("Pillow is unavailable for fixture generation")
    good, bad = work / "good", work / "bad"
    draw = (sys.executable, "-B", ROOT / "fixtures" / "make.py")
    require(run(sys.executable, "-I", "-S", "-B", ROOT / "fixtures" / "make.py", good),
            1, "fixture generator requires Pillow")
    generated = run(*draw, good)
    if generated.returncode == 1 and generated.stderr.strip().startswith("fixture font unavailable"):
        return skip("the fixture font is unavailable")
    require(generated)
    blocked = work / "blocked"
    blocked.mkdir()
    (blocked / "cover.pdf").mkdir()
    require(run(*draw, blocked), 1, "cannot write fixture")
    if (blocked / "columns.png").exists():
        raise ValueError("failed generation left a partial PNG")
    require(run(*draw, bad, "--wrong"))
    png = (good / "columns.png").read_bytes()
    for ending in (b"", png[-12:]):
        broken.write_bytes(png[:len(png) // 2] + ending)
        require(run(engine, broken), 1, "cannot decode")
    with Image.open(good / "columns.png") as original, Image.open(bad / "columns.png") as wrong:
        difference = ImageChops.difference(original, wrong).getbbox()
    if not difference or not (difference[0] >= 90 and difference[2] < 500 and
                              difference[1] >= 320 and difference[3] < 420):
        raise ValueError(f"the intentional edit was not confined to the second left line: {difference}")
    if (good / "cover.pdf").read_bytes() != (bad / "cover.pdf").read_bytes():
        raise ValueError("the intentional edit changed the cover PDF")
    raster = work / "raster"
    build(ROOT / "tests" / "raster.m", raster)
    scaled = work / "rotated crop.pdf"
    write_scaled_pdf(scaled)
    require(run(raster, good / "columns.png", good / "cover.pdf", scaled))
    print("PASS: PNG edit and truncation, PDF cover pixels and rotated crop dimensions")
    if mac_version < (11, 0):
        return skip("the bilingual OCR fixture needs macOS 11 or later")

    front = (sys.executable, "-B", ROOT / "ocr_image.py")

    def read(directory):
        return run(*front, "read", "--engine", engine, "--languages", "en-US,de-DE",
                   "--split", "0.5", directory / "columns.png", directory / "cover.pdf")

    first = read(good)
    # Only the known-good PNG may trigger this skip. A blank successful result,
    # a PDF failure or a text mismatch must reach the assertions below.
    device_errors = ("columns.png: Vision failed (com.apple.Vision 17):",  # data unavailable
                     "columns.png: Vision failed (com.apple.Vision 19):",  # unsupported request
                     "columns.png: Vision failed (com.apple.Vision 22):")  # unsupported device
    if first.returncode == 1:
        for line in first.stderr.splitlines():
            if (line == "columns.png: Vision returned failure without an NSError" or
                    line.startswith(device_errors)):
                return skip("Vision could not process the known-good PNG: " + line)

    def check_result(content):
        path = work / "result.json"
        path.write_text(content, encoding="utf-8")
        return run(*front, "check", ROOT / "expected.json", path)

    actual = require(first)
    require(check_result(actual))
    for page in json.loads(actual)["pages"]:
        if (page["width"], page["height"]) != (1200, 600):
            raise ValueError(f"{page['source']}: wrong displayed size")
    print("PASS: live English and German fixture lines, regions, order and PDF cover")
    require(check_result(require(read(bad))), 1, "expected 'Glass jars', got 'Glass lids'")
    print("PASS: live OCR caught the deliberately changed label")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(Path(sys.argv[1]).resolve()))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(f"FAIL: {error}")
