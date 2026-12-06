# Coordinates and line order

Each result page has a source filename, a one-based page number and the width and height of the displayed image in pixels. PNG dimensions account for the stored orientation. For a PDF, the reader renders the visible crop of page one on white, applies the page rotation and uses two pixels per point up to a 4096-pixel long edge.

A line's `box` is `[x, y, width, height]` in fractions of the displayed page. The origin is at the top left. Vision measures from the bottom left, so the reader converts its vertical coordinate with `y = 1 - (vision_y + height)`. Multiply horizontal values by the displayed width and vertical values by the displayed height to get pixels.

For example, on a 1200 by 600 image, a box of `[0.10, 0.20, 0.25, 0.10]` starts at pixel (120, 120), spans 300 by 60 pixels and has normalized center (0.225, 0.25).

The native helper returns Vision's observation order. The Python `read` command sorts by center height, using the left edge to break ties. With `--split 0.5`, it reads the left column first, then the right, and sorts within each column the same way. A center exactly on the split belongs to the right column. A heading across both columns receives the same treatment as any other line.

In `expected.json`, a `region` is `[left, top, right, bottom]` in the same top-left coordinate system. The check requires the line's center to fall inside that rectangle, including its edges. It compares lines in the supplied order and compares text after Unicode NFC normalization. Case, spaces and accents count. Missing or extra lines and pages also fail the check.
