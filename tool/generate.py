#!/usr/bin/env python3
"""
Regenerate the SDGA icon fonts and Dart classes from the SVGs in icons/.

  python tool/generate.py                         # rebuild from icons/
  python tool/generate.py --import EXPORT_DIR     # first copy a Figma export into icons/, then rebuild
  python tool/generate.py --clean --import A --import B
                                                  # replace icons/ with exports A and B (B adds to / overrides A)

An export folder (from the Figma "Icon Font Exporter" plugin) has stroke/*.svg, solid/*.svg and icons.json.

Inputs (all committed):
  icons/{stroke,solid}/*.svg      the DGA library, one SVG per icon and style
  icons/icons.json                category and keywords per icon, in the order of the Figma file
  tool/codepoints.json            icon name -> code point. Keeps code points stable between releases
  tool/dart_names.json            icon name -> Dart name, for names the automatic rule would get wrong
  tool/mirrored.txt               icons that mirror in right-to-left text (matchTextDirection: true)

Outputs:
  lib/fonts/SDGAIcons{Stroke,Solid}.ttf
  lib/src/sdga_icons_{stroke,solid}.dart
  example/lib/icon_catalog.g.dart
  icons/preview/{stroke,solid}/*.png  doc-comment previews (VS Code hovers don't show SVG images)
  build/icons/preview.html, build/icons/report.txt   (not committed)
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_fonts import PUA_END, PUA_START, WHITE, build_font, make_glyph, svg_to_outline  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tool"
ICONS = ROOT / "icons"
STYLES = {"stroke": "SDGAIconsStroke", "solid": "SDGAIconsSolid"}
PACKAGE = "sdga_icons"
CDN = "https://cdn.jsdelivr.net/gh/FlutterREDF/sdga_icons@main/icons"

# Words Dart doesn't allow as a static member name. Built-in identifiers (factory, function, library,
# get, set, ...) are allowed and stay as they are, matching the 0.x API.
DART_RESERVED = {
    "assert", "break", "case", "catch", "class", "const", "continue", "default", "do", "else", "enum",
    "extends", "false", "final", "finally", "for", "if", "in", "is", "new", "null", "rethrow", "return",
    "super", "switch", "this", "throw", "true", "try", "var", "void", "while", "with",
    "hashCode", "runtimeType", "toString", "noSuchMethod",
}
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
       "sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
ORDINALS = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh",
            8: "eighth", 9: "ninth", 10: "tenth"}


def number_words(n: int) -> list[str]:
    if n < 20:
        return [ONES[n]]
    if n < 100:
        return [TENS[n // 10]] + ([ONES[n % 10]] if n % 10 else [])
    return [ONES[int(d)] for d in str(n)]


def dart_name(name: str) -> str:
    """kebab-case icon name -> camelCase Dart name. A leading number is spelled out (7z-01 -> sevenZ01,
    3d-move -> threeDMove, 2nd-bracket -> secondBracket)."""
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", name) if p]
    words = []
    for i, p in enumerate(parts):
        m = re.fullmatch(r"(\d+)(st|nd|rd|th)?(.*)", p, re.I) if i == 0 else None
        if m:
            n = int(m[1])
            words += [ORDINALS[n]] if m[2] and n in ORDINALS else number_words(n)
            if m[3]:
                words.append(m[3])
        else:
            words.append(p)
    ident = words[0].lower() + "".join(w[:1].upper() + w[1:].lower() for w in words[1:])
    return ident + "Icon" if ident in DART_RESERVED else ident


# ---------------------------------------------------------------- import

def import_export(src: Path, meta: dict):
    """Copy an export's SVGs into icons/ and merge its metadata into `meta` (name -> entry)."""
    entries = json.loads((src / "icons.json").read_text("utf-8")).get("icons", [])
    copied = 0
    for e in entries:
        found = {}
        for style in STYLES:
            rel = e.get("variants", {}).get(style) or f"{style}/{e['name'].strip()}.svg"
            if (src / rel).is_file():
                found[style] = src / rel
        if not found:
            continue  # partial exports list every icon but only ship some SVGs
        # The file name is the reliable name: duplicates in Figma are exported as e.g. camel-religion.svg.
        name = next(iter(found.values())).stem.strip()
        for style, path in found.items():
            (ICONS / style).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, ICONS / style / f"{name}.svg")
            copied += 1
        meta.pop(name, None)  # re-insert so the export's order wins
        meta[name] = {"name": name, "category": e.get("category", "").strip(),
                      "description": e.get("description", "")}
    print(f"Imported {copied} SVGs from {src}")


# ---------------------------------------------------------------- helpers

def keywords(description: str) -> str:
    s = re.sub(r"[\[\]<>`*_\\]", " ", description)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s*,[\s,]*", ", ", s)
    return s.strip(" ,")


def dart_string(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'").replace("$", "\\$") + "'"


def write_previews(style, family, names, codepoints):
    """64×64 PNG per icon, dark on white, rendered from the font just built (so it shows what apps get).
    PNG because VS Code hovers don't display SVG; white background so it reads on dark themes too."""
    from PIL import Image, ImageDraw, ImageFont
    out = ICONS / "preview" / style
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    font = ImageFont.truetype(str(ROOT / "lib" / "fonts" / f"{family}.ttf"), 48)
    for n in names:
        im = Image.new("L", (64, 64), 255)
        ImageDraw.Draw(im).text((8, 8), chr(codepoints[n]), font=font, fill=0x16)
        im.save(out / f"{n}.png", optimize=True)


def read_mirrored() -> set[str]:
    lines = (TOOL / "mirrored.txt").read_text("utf-8").splitlines()
    return {s for s in (ln.split("#", 1)[0].strip() for ln in lines) if s}


def write_dart_class(style, family, names, idents, codepoints, meta, mirrored, out_path):
    lines = [
        "// GENERATED by tool/generate.py from the DGA icon library. Do not edit by hand.",
        "import 'package:flutter/widgets.dart';",
        "",
        f"/// The {style.title()} style of the DGA (Digital Government Authority) icon library.",
        "///",
        f"/// Use these with Flutter's [Icon] widget: `Icon({family}.home01)`.",
        "@staticIconProvider",
        f"class {family} {{",
        "",
        "  /// Not meant to be instantiated; use the static constants.",
        f"  const {family}();",
    ]
    for n in names:
        lines.append("")
        m = meta.get(n, {})
        doc = [f"Category: {m['category']}."] if m.get("category") else []
        kw = keywords(m.get("description", ""))
        if kw:
            doc.append(f"Keywords: {kw}.")
        # Text first: dartdoc's summary (and pana's doc coverage) skips a first paragraph that's only an image.
        lines += [f"  /// The `{n}` icon, {style.title()} style.", "  ///",
                  f"  /// ![{n}]({CDN}/preview/{style}/{n}.png)"]
        if doc:
            lines += ["  ///", f"  /// {' '.join(doc)}"]
        mirror = n in mirrored
        if mirror:
            lines += ["  ///", "  /// Mirrored in right-to-left text, like Flutter's `Icons.arrow_back`."]
        lines.append(f"  static const IconData {idents[n]} = IconData(0x{codepoints[n]:X}, "
                     f"fontFamily: '{family}', fontPackage: '{PACKAGE}'"
                     + (", matchTextDirection: true" if mirror else "") + ");")
    lines += ["}", ""]
    out_path.write_text("\n".join(lines), "utf-8")


def write_catalog(order, idents, meta, out_path):
    categories = list(dict.fromkeys(meta.get(n, {}).get("category") or "Other" for n in order))
    lines = [
        "// GENERATED by tool/generate.py. Do not edit by hand.",
        "import 'package:sdga_icons/sdga_icons.dart';",
        "",
        "import 'icon_entry.dart';",
        "",
        "/// Categories in the order of the DGA Figma file.",
        "const List<String> iconCategories = [",
        *[f"  {dart_string(c)}," for c in categories],
        "];",
        "",
        "/// Every icon, in the order of the DGA Figma file.",
        "const List<IconEntry> iconCatalog = [",
    ]
    for n in order:
        m = meta.get(n, {})
        lines.append(f"  IconEntry({dart_string(n)}, {dart_string(idents[n])}, "
                     f"{dart_string(m.get('category') or 'Other')}, {dart_string(keywords(m.get('description', '')))}, "
                     f"SDGAIconsStroke.{idents[n]}, SDGAIconsSolid.{idents[n]}),")
    lines += ["];", ""]
    out_path.write_text("\n".join(lines), "utf-8")


def write_preview(path, names, idents, codepoints):
    faces = "".join(f"@font-face{{font-family:'{f}';src:url('../../lib/fonts/{f}.ttf')}}" for f in STYLES.values())
    cells = "".join(
        f"<div class=c title=\"{n}\">" + "".join(
            f"<span style=\"font-family:'{f}'\">&#x{codepoints[n]:x};</span>" for f in STYLES.values())
        + f"<small>{idents[n]}</small></div>"
        for n in names)
    path.write_text(f"""<!doctype html><meta charset=utf-8><title>SDGA icons preview</title>
<style>{faces}body{{font:12px system-ui,sans-serif;margin:16px}}
#g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:6px}}
.c{{border:1px solid #ddd;border-radius:6px;padding:8px;text-align:center}}
.c span{{font-size:var(--s,24px);line-height:1;margin:0 6px;display:inline-block}}
.c small{{display:block;margin-top:6px;color:#666;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}</style>
<p>{len(names)} icons · stroke / solid ·
size <input type=range min=12 max=96 value=24 oninput="document.body.style.setProperty('--s',this.value+'px')">
· filter <input oninput="for(const c of document.querySelectorAll('.c'))c.hidden=!c.title.includes(this.value)"></p>
<div id=g>{cells}</div>""", "utf-8")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--import", dest="imports", action="append", default=[], type=Path,
                    help="Figma export folder to copy into icons/ first (repeatable, applied in order)")
    ap.add_argument("--clean", action="store_true", help="With --import: empty icons/ before importing")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    args = ap.parse_args()

    meta_file = ICONS / "icons.json"
    meta = {}
    if meta_file.exists() and not args.clean:
        meta = {e["name"]: e for e in json.loads(meta_file.read_text("utf-8"))["icons"]}
    if args.imports:
        if args.clean:
            for style in STYLES:
                shutil.rmtree(ICONS / style, ignore_errors=True)
        for src in args.imports:
            import_export(src, meta)
        meta_file.write_text(json.dumps({"icons": list(meta.values())}, indent=1, ensure_ascii=False) + "\n", "utf-8")

    report = []
    svgs = {s: {p.stem: p for p in sorted((ICONS / s).glob("*.svg"))} for s in STYLES}
    names = sorted(set().union(*svgs.values()))
    for n in names:
        missing = [s for s in STYLES if n not in svgs[s]]
        if missing:
            report.append(f"MISSING  {n}: no {', '.join(missing)} SVG (left out of every style)")
        if n not in meta:
            report.append(f"NO-META  {n}: not in icons/icons.json")
    names = [n for n in names if all(n in svgs[s] for s in STYLES)]

    # Code points: keep known ones, append new ones after the highest.
    cp_file = TOOL / "codepoints.json"
    codepoints = {k: int(v, 16) for k, v in json.loads(cp_file.read_text("utf-8")).items()}
    next_cp = max(codepoints.values(), default=PUA_START - 1) + 1
    for n in names:
        if n not in codepoints:
            codepoints[n] = next_cp
            next_cp += 1
            report.append(f"NEW      {n}: U+{codepoints[n]:04X}")
    if next_cp - 1 > PUA_END:
        sys.exit("Ran out of Private Use Area code points.")

    # Dart names: overrides, then the automatic rule. Must be unique.
    overrides = json.loads((TOOL / "dart_names.json").read_text("utf-8"))
    idents = {n: overrides.get(n) or dart_name(n) for n in names}
    seen = {}
    for n, ident in idents.items():
        if ident in seen:
            sys.exit(f"Dart name clash: '{n}' and '{seen[ident]}' both become '{ident}'. "
                     f"Add one of them to tool/dart_names.json.")
        seen[ident] = n

    mirrored = read_mirrored()
    unknown = sorted(mirrored - set(names))
    if unknown:
        sys.exit(f"tool/mirrored.txt lists icons that don't exist: {', '.join(unknown)}")

    # Fonts.
    jobs = [(s, n) for s in STYLES for n in names]
    print(f"Converting {len(jobs)} SVGs …")
    with ProcessPoolExecutor(max_workers=args.jobs) as ex:
        outlines = dict(zip(jobs, ex.map(svg_to_outline, [str(svgs[s][n]) for s, n in jobs], chunksize=32)))
    for style, family in STYLES.items():
        glyphs, cmap = {}, {}
        for n in names:
            vb, shapes, err = outlines[(style, n)]
            if err or not shapes:
                sys.exit(f"{style}/{n}.svg: {err or 'no visible shapes'}")
            if any(f in WHITE for _, f in shapes):
                report.append(f"CHECK    {style}/{n}.svg: white shapes were cut out as holes")
            gname = f"uni{codepoints[n]:04X}"
            glyphs[gname], fell_back = make_glyph(vb, shapes)
            if fell_back:
                report.append(f"CHECK    {style}/{n}.svg: merged with the backup engine")
            cmap[codepoints[n]] = gname
        ttf = ROOT / "lib" / "fonts" / f"{family}.ttf"
        build_font(family, glyphs, cmap, ttf)
        print(f"  {ttf.relative_to(ROOT)}: {len(glyphs)} glyphs, {ttf.stat().st_size / 1048576:.2f} MB")

        write_previews(style, family, names, codepoints)
        write_dart_class(style, family, names, idents, codepoints, meta, mirrored,
                         ROOT / "lib" / "src" / f"sdga_icons_{style}.dart")

    order = [n for n in meta if n in names] + [n for n in names if n not in meta]
    write_catalog(order, idents, meta, ROOT / "example" / "lib" / "icon_catalog.g.dart")

    # `// dart format off` needs language 3.7+, and this package supports 3.0: format the output instead.
    generated = [ROOT / "lib" / "src" / f"sdga_icons_{s}.dart" for s in STYLES]
    generated.append(ROOT / "example" / "lib" / "icon_catalog.g.dart")
    subprocess.run(["dart", "format", *map(str, generated)], check=True, stdout=subprocess.DEVNULL)

    cp_file.write_text(json.dumps({k: f"{v:04x}" for k, v in sorted(codepoints.items(), key=lambda kv: kv[1])},
                                  indent=1) + "\n", "utf-8")
    out = ROOT / "build" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    write_preview(out / "preview.html", names, idents, codepoints)
    (out / "report.txt").write_text("\n".join(sorted(report)) + "\n", "utf-8")
    print(f"\nDone: {len(names)} icons × {len(STYLES)} styles.")
    print(f"  Report:  {(out / 'report.txt').relative_to(ROOT)} ({len(report)} lines)")
    print(f"  Preview: {(out / 'preview.html').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
