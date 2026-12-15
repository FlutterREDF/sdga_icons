#!/usr/bin/env python3
"""
Build Flutter icon fonts from the Figma export.

  python build_fonts.py --src path/to/unzipped-export --out out

Input  (from the Figma plugin ZIP):  stroke/*.svg, solid/*.svg, icons.json
Output (in --out):
  fonts/<Prefix><Variant>.ttf      one font per variant folder, same code point per icon in every font
  lib/<snake_prefix>.dart          const IconData classes (one class per variant)
  codepoints.json                  name -> code point. KEEP AND COMMIT THIS FILE: it keeps code points stable
  preview.html                     every icon in every font, to check by eye
  build-report.txt                 failures, missing variants, renames and suspicious icons
"""
import argparse
import json
import keyword
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
import pathops
from picosvg.svg import SVG

UPM = 1000
PUA_START, PUA_END = 0xE000, 0xF8FF

DART_RESERVED = {
    "abstract", "as", "assert", "async", "await", "base", "break", "case", "catch", "class", "const",
    "continue", "covariant", "default", "deferred", "do", "dynamic", "else", "enum", "export", "extends",
    "extension", "external", "factory", "false", "final", "finally", "for", "function", "get", "hide",
    "if", "implements", "import", "in", "interface", "is", "late", "library", "mixin", "new", "null",
    "of", "on", "operator", "part", "required", "rethrow", "return", "sealed", "set", "show", "static",
    "super", "switch", "sync", "this", "throw", "true", "try", "type", "typedef", "var", "void", "when",
    "while", "with", "yield",
    # Members every Dart class inherits from Object; a static with these names won't compile.
    "hashcode", "runtimetype", "tostring", "nosuchmethod",
    # Names used by the generated class itself.
    "fontfamily", "fontpackage",
}

WHITE = {"#fff", "#ffffff", "white", "rgb(255,255,255)"}


# ---------------------------------------------------------------- SVG -> outlines (runs in worker processes)

def strip_self_masks(text: str):
    """Figma draws 'inside' strokes as a stroke masked by the shape itself. That stroke lies inside the
    shape's own fill, so it adds nothing visible: drop such masks and the elements using them.
    Returns the new text, or None if the file has a mask of any other kind."""
    import xml.etree.ElementTree as ET
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    root = ET.fromstring(text)
    tag = lambda e: e.tag.rsplit("}", 1)[-1]
    href = lambda e: e.get("{http://www.w3.org/1999/xlink}href") or e.get("href") or ""
    drawn = {href(e) for e in root.iter() if tag(e) == "use"}
    parents = {c: p for p in root.iter() for c in p}
    masks = [e for e in root.iter() if tag(e) == "mask"]
    if not masks:
        return None
    for m in masks:
        kids = list(m)
        if not kids or any(tag(k) != "use" or href(k) not in drawn for k in kids):
            return None
    ids = {m.get("id") for m in masks}
    for e in list(root.iter()):
        ref = e.get("mask", "")
        if tag(e) == "mask" or any(ref == f"url(#{i})" for i in ids):
            parents[e].remove(e)
    return ET.tostring(root, encoding="unicode")


def svg_to_outline(path: str):
    """Return (view_box, [(d, fill)], error). Strokes become fills, transforms/clips are applied."""
    try:
        try:
            pico = SVG.parse(path).topicosvg()
        except ValueError as e:
            fixed = strip_self_masks(Path(path).read_text("utf-8")) if "mask" in str(e) else None
            if fixed is None:
                raise
            pico = SVG.fromstring(fixed).topicosvg()
        vb = pico.view_box()
        shapes = []
        for shape in pico.shapes():
            if not shape.d:
                continue
            shapes.append((shape.d, (shape.fill or "").lower().replace(" ", "")))
        return (vb.x, vb.y, vb.w, vb.h), shapes, None
    except Exception as e:  # noqa: BLE001
        return None, [], f"{type(e).__name__}: {e}"


# ---------------------------------------------------------------- helpers

def dart_name(name: str) -> str:
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", name) if p]
    if not parts:
        parts = ["icon"]
    ident = parts[0].lower() + "".join(p[:1].upper() + p[1:].lower() for p in parts[1:])
    if ident[0].isdigit():
        ident = "icon" + ident[0].upper() + ident[1:]
    if ident.lower() in DART_RESERVED or keyword.iskeyword(ident):
        ident += "Icon"
    return ident


def pascal(s: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in re.split(r"[^A-Za-z0-9]+", s) if p)


def snake(s: str) -> str:
    s = re.sub(r"(?<!^)(?=[A-Z])", "_", s)
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")



class _FlattenPen:
    """Collects outlines as polygons, flattening curves finely (tol in drawing units)."""

    def __init__(self, tol):
        self.tol, self.polys, self.cur = tol, [], None

    def moveTo(self, p):
        self._close()
        self.cur = [p]

    def lineTo(self, p):
        self.cur.append(p)

    def curveTo(self, *pts):
        p0 = self.cur[-1]
        c1, c2, p3 = pts if len(pts) == 3 else (pts[0], pts[0], pts[-1])
        n = max(2, int(((abs(p3[0] - p0[0]) + abs(p3[1] - p0[1]) + abs(c1[0] - p0[0]) + abs(c2[1] - p3[1])) / self.tol) ** 0.5 * 2))
        for i in range(1, n + 1):
            t = i / n
            mt = 1 - t
            self.cur.append(tuple(mt**3 * a + 3 * mt * mt * t * b + 3 * mt * t * t * c + t**3 * d
                                  for a, b, c, d in zip(p0, c1, c2, p3)))

    def qCurveTo(self, *pts):
        p0 = self.cur[-1]
        # expand implied on-curve points, then each quadratic as a cubic
        offs, end = list(pts[:-1]), pts[-1]
        for i, c in enumerate(offs):
            e = end if i == len(offs) - 1 else ((c[0] + offs[i + 1][0]) / 2, (c[1] + offs[i + 1][1]) / 2)
            s0 = self.cur[-1]
            self.curveTo((s0[0] + 2 / 3 * (c[0] - s0[0]), s0[1] + 2 / 3 * (c[1] - s0[1])),
                         (e[0] + 2 / 3 * (c[0] - e[0]), e[1] + 2 / 3 * (c[1] - e[1])), e)
        if not offs:
            self.lineTo(end)

    def closePath(self):
        self._close()

    endPath = closePath

    def _close(self):
        if self.cur and len(self.cur) > 2:
            self.polys.append(self.cur)
        self.cur = None


def clipper_merge(shapes, size):
    """Painter's-order merge with Clipper: dark shapes add (nonzero), white shapes subtract."""
    import pyclipper
    k = 1 << 16  # fixed-point scale for Clipper's integer coordinates
    acc = []
    for d, fill in shapes:
        pen = _FlattenPen(size / 2400)
        parse_path(d, pen)
        polys = [[(round(x * k), round(y * k)) for x, y in poly] for poly in pen.polys]
        if not polys:
            continue
        pc = pyclipper.Pyclipper()
        if acc:
            pc.AddPaths(acc, pyclipper.PT_SUBJECT, True)
        pc.AddPaths(polys, pyclipper.PT_CLIP, True)
        op = pyclipper.CT_DIFFERENCE if fill in WHITE else pyclipper.CT_UNION
        acc = pc.Execute(op, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO) if acc or op == pyclipper.CT_UNION else []
    return [[(x / k, y / k) for x, y in poly] for poly in acc if len(poly) > 2]


def make_glyph(view_box, shapes):
    x0, y0, w, h = view_box
    scale = UPM / max(w, h)
    # center the drawing if the frame is not square
    dx = (UPM - w * scale) / 2
    dy = (UPM - h * scale) / 2
    tt = TTGlyphPen(None)
    cu = Cu2QuPen(tt, max_err=1.0, reverse_direction=True)
    # SVG is y-down from the top; fonts are y-up from the baseline (baseline = bottom of the em square).
    tp = TransformPen(cu, (scale, 0, 0, -scale, dx - x0 * scale, UPM - dy + y0 * scale))
    # Merge shapes in painter's order, each with its own fill rule, as a browser draws them:
    # dark shapes add, white shapes cut a hole in everything drawn before them. Without this, overlapping
    # shapes wound in opposite directions cancel out in the font and leave hollow areas.
    fallback = False
    try:
        acc = pathops.Path()
        for d, fill in shapes:
            p = pathops.Path()
            for sub in re.split(r"(?=M)", d):
                # Drop invisible slivers (far under a pixel); they make the merge fail or erase the icon.
                if sub.strip():
                    q = pathops.Path()
                    parse_path(sub, q.getPen())
                    if abs(q.area) >= 0.01 * (max(w, h) / 24) ** 2:
                        parse_path(sub, p.getPen())
            # Sanity check: merging a shape with itself must not change how much it covers.
            simple = pathops.simplify(p, fix_winding=True)
            if abs(abs(simple.area) - abs(p.area)) > 0.02 * max(abs(p.area), 1e-9) + 0.01:
                raise pathops.PathOpsError("merge changed the shape")
            op = pathops.PathOp.DIFFERENCE if fill in WHITE else pathops.PathOp.UNION
            acc = pathops.op(acc, simple, op, fix_winding=True)
    except pathops.PathOpsError:
        fallback = True
    if not fallback:
        acc.draw(tp)
    else:  # geometry Skia can't merge: merge with Clipper on finely flattened outlines instead
        for poly in clipper_merge(shapes, max(w, h)):
            tp.moveTo(poly[0])
            for pt in poly[1:]:
                tp.lineTo(pt)
            tp.closePath()
    return tt.glyph(), fallback


def build_font(family: str, glyphs: dict, cmap: dict, out_path: Path):
    order = [".notdef"] + sorted(glyphs, key=lambda g: int(g[3:], 16))
    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    all_glyphs = {".notdef": TTGlyphPen(None).glyph(), **glyphs}
    fb.setupGlyf(all_glyphs)
    glyf = fb.font["glyf"]
    metrics = {}
    for g in order:
        glyf[g].recalcBounds(glyf)
        metrics[g] = (UPM, getattr(glyf[g], "xMin", 0))
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=UPM, descent=0)
    fb.setupNameTable({"familyName": family, "styleName": "Regular"})
    fb.setupOS2(sTypoAscender=UPM, sTypoDescender=0, sTypoLineGap=0, usWinAscent=UPM, usWinDescent=0,
                achVendID="NONE")
    fb.setupPost(keepGlyphNames=False)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fb.save(str(out_path))


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True, help="Unzipped Figma export (has stroke/, solid/, icons.json)")
    ap.add_argument("--out", default="out", help="Output folder")
    ap.add_argument("--prefix", default="AppIcons", help="Font family and Dart class prefix, e.g. AppIcons")
    ap.add_argument("--package", default="", help="Dart package name if the fonts live in a separate package")
    ap.add_argument("--variants", default="", help="Comma list of variant folders, default: every folder except _standalone")
    ap.add_argument("--codepoints", default="", help="Existing codepoints.json to keep (default: <out>/codepoints.json)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    args = ap.parse_args()

    src, out = Path(args.src), Path(args.out)
    if args.variants:
        variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    else:
        variants = sorted(p.name for p in src.iterdir()
                          if p.is_dir() and not p.name.startswith(("_", ".")) and p.resolve() != out.resolve()
                          and any(p.glob("*.svg")))
    if not variants:
        sys.exit(f"No variant folders found in {src}")

    meta = {}
    meta_file = src / "icons.json"
    if meta_file.exists():
        for icon in json.loads(meta_file.read_text("utf-8")).get("icons", []):
            meta[icon["name"]] = icon

    report = []

    # 1. Convert every SVG (in parallel).
    files = {v: sorted((src / v).glob("*.svg")) for v in variants}
    jobs = [(v, p) for v in variants for p in files[v]]
    print(f"Converting {len(jobs)} SVGs from {', '.join(f'{v} ({len(files[v])})' for v in variants)} …")
    outlines = {v: {} for v in variants}
    with ProcessPoolExecutor(max_workers=args.jobs) as ex:
        for i, ((v, p), res) in enumerate(zip(jobs, ex.map(svg_to_outline, [str(p) for _, p in jobs], chunksize=32))):
            vb, shapes, err = res
            if err:
                report.append(f"FAILED   {v}/{p.name}: {err}")
            elif not shapes:
                report.append(f"EMPTY    {v}/{p.name}: no visible shapes")
            else:
                outlines[v][p.stem] = (vb, shapes)
                if any(f in WHITE for _, f in shapes):
                    report.append(f"CHECK    {v}/{p.name}: white shapes were cut out as holes; check it in preview.html")
            if (i + 1) % 500 == 0:
                print(f"  {i + 1}/{len(jobs)}")

    # 2. Stable code points: keep existing ones, append new ones after the highest used.
    cp_file = Path(args.codepoints) if args.codepoints else out / "codepoints.json"
    codepoints = {}
    if cp_file.exists():
        codepoints = {k: int(v, 16) for k, v in json.loads(cp_file.read_text("utf-8")).items()}
    names = sorted(set().union(*(outlines[v].keys() for v in variants)))
    next_cp = max(codepoints.values(), default=PUA_START - 1) + 1
    for n in names:
        if n not in codepoints:
            codepoints[n] = next_cp
            next_cp += 1
    if next_cp - 1 > PUA_END:
        sys.exit(f"Too many icons for one Private Use Area font ({len(codepoints)} > {PUA_END - PUA_START + 1}).")
    for n in names:
        missing = [v for v in variants if n not in outlines[v]]
        if missing:
            report.append(f"MISSING  {n}: no {', '.join(missing)} variant")

    # 3. Dart identifiers (unique).
    idents, taken = {}, set()
    for n in names:
        base = dart_name(n)
        ident, i = base, 2
        while ident in taken:
            ident = f"{base}_{i}"
            i += 1
        if ident != base:
            report.append(f"RENAMED  {n} -> {ident} (Dart name clash)")
        taken.add(ident)
        idents[n] = ident

    # 4. Fonts.
    families = {}
    for v in variants:
        family = f"{args.prefix}{pascal(v)}"
        families[v] = family
        glyphs, cmap = {}, {}
        for n, (vb, shapes) in outlines[v].items():
            gname = f"uni{codepoints[n]:04X}"
            try:
                glyphs[gname], fell_back = make_glyph(vb, shapes)
                if fell_back:
                    report.append(f"CHECK    {v}/{n}.svg: merged with the backup engine; check it in preview.html")
                cmap[codepoints[n]] = gname
            except Exception as e:  # noqa: BLE001
                report.append(f"FAILED   {v}/{n}.svg while building glyph: {e}")
        ttf = out / "fonts" / f"{family}.ttf"
        print(f"Building {ttf} ({len(glyphs)} glyphs) …")
        build_font(family, glyphs, cmap, ttf)
        print(f"  {ttf.stat().st_size / 1048576:.2f} MB (Flutter's icon tree shaking strips unused glyphs in release builds)")

    # 5. Dart.
    pkg = f", fontPackage: '{args.package}'" if args.package else ""
    lines = [
        "// GENERATED by build_fonts.py — do not edit by hand.",
        "// ignore_for_file: constant_identifier_names, non_constant_identifier_names",
        "",
        "import 'package:flutter/widgets.dart';",
        "",
    ]
    for v in variants:
        family = families[v]
        lines += [f"/// {pascal(v)} icons. Same names as every other variant class, so switching style is a class swap.",
                  f"abstract final class {family} {{",
                  f"  static const String fontFamily = '{family}';"]
        if args.package:
            lines.append(f"  static const String fontPackage = '{args.package}';")
        lines.append("")
        for n in names:
            if n not in outlines[v]:
                continue
            m = meta.get(n, {})
            doc = " · ".join(x for x in [m.get("category", ""), re.sub(r"\s+", " ", m.get("description", "")).strip()] if x)
            lines.append(f"  /// `{n}`" + (f" — {doc}" if doc else ""))
            lines.append(f"  static const IconData {idents[n]} = IconData(0x{codepoints[n]:04x}, fontFamily: '{family}'{pkg});")
        lines += ["}", ""]
    dart_path = out / "lib" / f"{snake(args.prefix)}.dart"
    dart_path.parent.mkdir(parents=True, exist_ok=True)
    dart_path.write_text("\n".join(lines), "utf-8")

    # 6. codepoints.json, preview, report.
    cp_out = out / "codepoints.json"
    cp_out.write_text(json.dumps({k: f"{v:04x}" for k, v in sorted(codepoints.items(), key=lambda kv: kv[1])}, indent=1), "utf-8")
    write_preview(out, variants, families, names, codepoints, idents, outlines)
    (out / "build-report.txt").write_text("\n".join(sorted(report)) or "No problems.", "utf-8")

    print(f"\nDone: {len(names)} icons × {len(variants)} variants.")
    print(f"  Dart:    {dart_path}")
    print(f"  Preview: {out / 'preview.html'}")
    counts = {k: sum(1 for r in report if r.startswith(k)) for k in ("FAILED", "EMPTY", "MISSING", "CHECK", "RENAMED")}
    print("  Report:  " + ", ".join(f"{k.lower()} {c}" for k, c in counts.items()) + f"  ->  {out / 'build-report.txt'}")
    print("\npubspec.yaml:\n  flutter:\n    fonts:")
    for v in variants:
        print(f"      - family: {families[v]}\n        fonts:\n          - asset: fonts/{families[v]}.ttf")


def write_preview(out, variants, families, names, codepoints, idents, outlines):
    faces = "\n".join(f"@font-face{{font-family:'{f}';src:url('fonts/{f}.ttf')}}" for f in families.values())
    cells = []
    for n in names:
        glyphs = "".join(
            f"<span style=\"font-family:'{families[v]}'\">{'&#x%04x;' % codepoints[n] if n in outlines[v] else '<b>?</b>'}</span>"
            for v in variants)
        cells.append(f"<div class=c title=\"{n}\">{glyphs}<small>{idents[n]}</small></div>")
    html = f"""<!doctype html><meta charset=utf-8><title>Icon preview</title>
<style>{faces}
body{{font:12px system-ui,sans-serif;margin:16px}}
#g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:6px}}
.c{{border:1px solid #ddd;border-radius:6px;padding:8px;text-align:center}}
.c span{{font-size:var(--s,24px);line-height:1;margin:0 6px;display:inline-block}}
.c small{{display:block;margin-top:6px;color:#666;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
b{{color:#c00;font:bold 14px sans-serif}}</style>
<p>{len(names)} icons · columns: {' / '.join(variants)} ·
size <input type=range min=12 max=64 value=24 oninput="document.body.style.setProperty('--s',this.value+'px')">
· filter <input oninput="for(const c of document.querySelectorAll('.c'))c.hidden=!c.title.includes(this.value)"></p>
<div id=g>{''.join(cells)}</div>"""
    (out / "preview.html").write_text(html, "utf-8")


if __name__ == "__main__":
    main()
