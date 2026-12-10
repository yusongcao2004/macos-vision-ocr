# macos-vision-ocr

[English](README.md) · 简体中文 · [Deutsch](README.de.md)

我用这个工具检查文字是否出现在页面上的正确位置。在 macOS 上，`read` 会让 Vision 识别一张 PNG 或一个 PDF 的第一页。它输出 UTF-8 编码的 JSON，包含文件名、页码、显示尺寸，以及每一行的边框。保存下来的结果可以用 Python 3.9 或更高版本检查。

## 检查一行放错位置的文字

我附带了一份手写的结果，这样不需要 OCR 模型也能测试版面。我在仓库根目录运行

```sh
python3 ocr_image.py check expected.json fixtures/misplaced.json
```

这个例子应该以状态 1 退出。我把第二行的中心放在页面高度的 48% 处。预期的区间从 55% 开始，而文字本身是一致的。

```text
columns.png page 1 line 2 'Glass jars': center (0.165, 0.480) outside [0.1, 0.55, 0.32, 0.69]
```

## 运行示例和测试

我在仓库根目录运行

```sh
tests/run.sh
```

测试套件会把放错的那一行移到预期区间里，并检查两页都通过。它使用 `PYTHON` 指定的解释器，在 macOS 上默认是 `/usr/bin/python3`，其他系统上是 `python3`。

在装有 Command Line Tools 的 Mac 上，测试套件还会构建读取程序。如果装了 Pillow 和补充的 Arial 字体，它会在临时目录里画一张两栏的 PNG 和一个两页的 PDF。我给 PDF 第二页用了不同的标签，这样读错页能被发现。这个双语示例需要 macOS 11 或更高版本，以及能正常工作的英语和德语识别。测试套件把两个文件交给 `read`，检查文字和位置，然后把一个标签从 `Glass jars` 改成 `Glass lids` 再读一次。

在我测试的 arm64 Mac 上，版面检查和 PDF 像素检查都通过了。Vision 在那张已知正确的 PNG 上失败了，并且没有返回错误详情。测试套件对实时 OCR 输出了 `SKIP`。识别出的英语或德语文字我还没有验证。

## 在 macOS 上读取我自己的文件

我用 Command Line Tools 里的 clang 把读取程序构建在 Python 脚本旁边。我在仓库根目录运行

```sh
clang -fobjc-arc ocr_pages.m -framework Foundation -framework CoreGraphics \
  -framework ImageIO -framework Vision -o ocr_pages
python3 ocr_image.py read --help
```

我使用 `read` 子命令，把输入路径放在 `--` 之后，并把标准输出重定向到一个 JSON 文件。同一批里我使用互不相同的文件名。要按从上到下的顺序读取，我就不加 `--split`；要在每一页先读左栏，就传 `--split 0.5`。对于示例，我用 `--languages en-US,de-DE` 请求英语和德语。`check` 的两个位置参数依次是预期版面和保存的结果。[边框坐标和阅读顺序](coordinates.md)
