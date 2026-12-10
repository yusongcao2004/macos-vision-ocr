# macos-vision-ocr

English · [简体中文](README.zh-CN.md) · [Deutsch](README.de.md)

I use this tool to check whether text appears in the right place on a page. On macOS, `read` asks Vision to recognize a PNG or the first page of a PDF. It writes UTF-8 JSON with the filename, page number, displayed dimensions and a box for each line. I can check a saved result with Python 3.9 or later.

## Check a misplaced line

I included a hand-written result so I can test the layout without an OCR model. From the repository root I run

```sh
python3 ocr_image.py check expected.json fixtures/misplaced.json
```

This example should exit with status 1. I placed the center of the second line at 48% of the page height. The expected band starts at 55%, and the words themselves match.

```text
columns.png page 1 line 2 'Glass jars': center (0.165, 0.480) outside [0.1, 0.55, 0.32, 0.69]
```

## Run the sample and tests

From the repository root I run

```sh
tests/run.sh
```

The suite moves the misplaced line into its expected band and checks that both pages pass. It uses the interpreter named by `PYTHON`, defaulting to `/usr/bin/python3` on macOS and `python3` elsewhere.

On a Mac with the Command Line Tools, the suite also builds the reader. With Pillow and the supplemental Arial font installed, it draws a two-column PNG and a two-page PDF in a temporary directory. I gave the second PDF page a different label so a wrong-page read is detectable. The bilingual example needs macOS 11 or later and working English and German recognition. The suite passes both files to `read`, checks the text and positions, then repeats the read with one label changed from `Glass jars` to `Glass lids`.

On the arm64 Mac I tested, the layout checks and PDF pixel checks passed. Vision failed on the known-good PNG and returned no error details. The suite printed `SKIP` for live OCR. I have yet to verify the recognized English or German text.

## Read my own files on macOS

I build the reader alongside the Python script with clang from the Command Line Tools. From the repository root I run

```sh
clang -fobjc-arc ocr_pages.m -framework Foundation -framework CoreGraphics \
  -framework ImageIO -framework Vision -o ocr_pages
python3 ocr_image.py read --help
```

I use the `read` subcommand with my input paths after `--` and redirect its standard output to a JSON file. Within a batch I use distinct filenames. I omit `--split` for top-to-bottom order or pass `--split 0.5` to read the left column first on every page. For the sample I request English and German with `--languages en-US,de-DE`. The two positional arguments to `check` are the expected layout and the saved result, in that order. [Box coordinates and reading order](coordinates.md)
