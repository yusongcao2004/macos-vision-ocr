# macos-vision-ocr

[English](README.md) · [简体中文](README.zh-CN.md) · Deutsch

Ich nutze dieses Tool, um zu prüfen, ob Text an der richtigen Stelle einer Seite steht. Unter macOS lässt `read` Vision ein PNG oder die erste Seite eines PDFs erkennen. Es schreibt UTF-8-JSON mit Dateiname, Seitennummer, angezeigten Abmessungen und einer Box für jede Zeile. Ein gespeichertes Ergebnis kann ich mit Python 3.9 oder neuer prüfen.

## Eine falsch platzierte Zeile prüfen

Ich habe ein von Hand geschriebenes Ergebnis beigelegt, damit ich das Layout ohne OCR-Modell testen kann. Im Wurzelverzeichnis des Repositorys führe ich aus

```sh
python3 ocr_image.py check expected.json fixtures/misplaced.json
```

Dieses Beispiel sollte mit Status 1 enden. Ich habe die Mitte der zweiten Zeile auf 48 % der Seitenhöhe gesetzt. Der erwartete Bereich beginnt bei 55 %, und die Wörter selbst stimmen überein.

```text
columns.png page 1 line 2 'Glass jars': center (0.165, 0.480) outside [0.1, 0.55, 0.32, 0.69]
```

## Beispiel und Tests ausführen

Im Wurzelverzeichnis des Repositorys führe ich aus

```sh
tests/run.sh
```

Die Testsuite verschiebt die falsch platzierte Zeile in ihren erwarteten Bereich und prüft, dass beide Seiten bestehen. Sie nutzt den Interpreter aus `PYTHON`, standardmäßig `/usr/bin/python3` unter macOS und sonst `python3`.

Auf einem Mac mit den Command Line Tools baut die Testsuite außerdem das Leseprogramm. Mit installiertem Pillow und der zusätzlichen Schrift Arial zeichnet sie in einem temporären Verzeichnis ein zweispaltiges PNG und ein zweiseitiges PDF. Der zweiten PDF-Seite habe ich ein anderes Label gegeben, damit sich das Lesen der falschen Seite erkennen lässt. Das zweisprachige Beispiel braucht macOS 11 oder neuer und eine funktionierende Erkennung für Englisch und Deutsch. Die Testsuite übergibt beide Dateien an `read`, prüft Text und Positionen und wiederholt das Lesen dann mit einem Label, das von `Glass jars` auf `Glass lids` geändert wurde.

Auf dem arm64-Mac, auf dem ich getestet habe, haben die Layout-Checks und die Pixel-Checks für das PDF bestanden. Vision ist bei dem bekannt korrekten PNG fehlgeschlagen und hat keine Fehlerdetails zurückgegeben. Die Testsuite hat für Live-OCR `SKIP` ausgegeben. Den erkannten englischen oder deutschen Text muss ich noch prüfen.

## Eigene Dateien unter macOS lesen

Ich baue das Leseprogramm neben dem Python-Skript mit clang aus den Command Line Tools. Im Wurzelverzeichnis des Repositorys führe ich aus

```sh
clang -fobjc-arc ocr_pages.m -framework Foundation -framework CoreGraphics \
  -framework ImageIO -framework Vision -o ocr_pages
python3 ocr_image.py read --help
```

Ich nutze den Unterbefehl `read` mit meinen Eingabepfaden nach `--` und leite seine Standardausgabe in eine JSON-Datei um. Innerhalb eines Batches verwende ich unterschiedliche Dateinamen. Für die Reihenfolge von oben nach unten lasse ich `--split` weg, oder ich übergebe `--split 0.5`, um auf jeder Seite zuerst die linke Spalte zu lesen. Für das Beispiel fordere ich mit `--languages en-US,de-DE` Englisch und Deutsch an. Die beiden Positionsargumente von `check` sind in dieser Reihenfolge das erwartete Layout und das gespeicherte Ergebnis. [Box-Koordinaten und Lesereihenfolge](coordinates.md)
