# Regenerating the icons

`SDGAIconsStroke` and `SDGAIconsSolid` (fonts and Dart classes) are generated from the DGA Figma library
"Icons - Platforms Code (Community)". Nothing in `lib/fonts/SDGAIcons{Stroke,Solid}.ttf`,
`lib/src/sdga_icons_{stroke,solid}.dart` or `example/lib/icon_catalog.g.dart` should be edited by hand.

## Setup (once)

```bash
python3 -m venv .venv-tool
.venv-tool/bin/pip install -r tool/requirements.txt
```

## Rebuild

```bash
.venv-tool/bin/python tool/generate.py
```

This reads `icons/` and writes the fonts, the Dart classes, the example's catalog and the hover previews
in `icons/preview/` (under a minute).
It also writes `build/icons/report.txt` and `build/icons/preview.html` (serve the repo root, e.g.
`python3 -m http.server`, and open `/build/icons/preview.html` to see every glyph of both fonts).

## Updating to a new DGA release

1. Export the Figma file with the "Icon Font Exporter" plugin (whole file, property `Style`). You get a folder
   with `stroke/`, `solid/` and `icons.json`.
2. Replace `icons/` with the export and rebuild:

   ```bash
   .venv-tool/bin/python tool/generate.py --clean --import path/to/export
   ```

   `--import` can be repeated; later exports add to or override earlier ones. That's how `google-lens` was
   added: its Figma property is misspelled `Styel`, so it came from a second export.
3. Read `build/icons/report.txt`:
   - `NEW`: icons that got a new code point.
   - `MISSING`: an icon without both styles; it is left out of both classes.
   - `CHECK`: the backup merge engine was used or white shapes were cut out. Look at these in the preview.
4. New arrows or other directional icons? Add the ones that should mirror in RTL to `tool/mirrored.txt`
   (the file explains which do) and rebuild.
4. If an icon disappeared from the library, its constant disappears too: that's a breaking change, so note it
   in the CHANGELOG. New icons always get code points above the highest one, so freed code points are never reused.
5. `flutter analyze`, run the example, commit `icons/`, `tool/codepoints.json` and the generated files.

## Files

| File | What it is |
|---|---|
| `build_fonts.py` | SVG → font glyph converter (strokes to fills, Figma masks, overlaps). Verified pixel by pixel against the SVGs; `generate.py` reuses its functions |
| `generate.py` | The pipeline: import, code points, Dart names, fonts, Dart files |
| `codepoints.json` | Icon name → code point. Keeps code points stable across releases; new icons are appended |
| `dart_names.json` | Dart names the automatic rule would get wrong. Only `trademark → trademarkSquare` (kept from 0.x) |
| `../icons/` | The SVGs and `icons.json` (category and keywords) |
| `../icons/preview/` | Generated 64×64 PNGs linked from the doc comments through jsDelivr. PNG because VS Code hovers don't display SVG images |

### Dart names

`home-01` → `home01`. A leading number is spelled out (`7z-01` → `sevenZ01`, `3d-move` → `threeDMove`,
`2nd-bracket` → `secondBracket`). Only real reserved words get an `Icon` suffix; `factory`, `function` and
`library` are valid member names and stay as they are. This rule reproduces every 0.x name except `trademark`.
