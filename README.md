# sdga_icons

The icon library of the Saudi Digital Government Authority (DGA) for Flutter: more than 4,400 icons, each in
a **Stroke** and a **Solid** style, generated from DGA's Figma library
["Icons - Platforms Code (Community)"](https://design.dga.gov.sa/guidelines/foundations/iconography).

## Screenshots

![Stroke icons](https://raw.githubusercontent.com/FlutterREDF/sdga_icons/main/screens/screenshot_stroke.png)
![Solid icons](https://raw.githubusercontent.com/FlutterREDF/sdga_icons/main/screens/screenshot_solid.png)

## Installation

```yaml
dependencies:
  sdga_icons: ^1.2.0
```

## Usage

Every icon is a plain `IconData`, so use it with Flutter's own `Icon` widget, or anywhere that takes an `IconData`:

```dart
import 'package:sdga_icons/sdga_icons.dart';

const Icon(SDGAIconsStroke.home01, semanticLabel: 'Home');
const Icon(SDGAIconsSolid.home01, color: Color(0xFF1B8354), size: 32);

IconButton(icon: const Icon(SDGAIconsStroke.search01), onPressed: search);
```

Both classes have the same names, so switching style is a class swap.

### Finding an icon

- Names follow the Figma file: `home-01` is `home01`, `arrow-left-01` is `arrowLeft01`. A leading number is
  spelled out: `3d-move` is `threeDMove`, `7z-01` is `sevenZ01`.
- Each constant's doc comment shows a preview of the icon, its DGA category and its search keywords, so your IDE's
  hover and autocomplete help you pick.
- The [example app](#example-app) lists every icon by DGA category, with search. Tap an icon to copy its name.

### Right-to-left

Icons whose direction stands for reading order are mirrored in right-to-left text, as Flutter's Material
Icons are (`matchTextDirection: true`). In Arabic, `arrowLeft01` points right, so it always means "back" or
"start":

```dart
// Points left in English and right in Arabic.
IconButton(icon: const Icon(SDGAIconsStroke.arrowLeft01), onPressed: back);
```

This covers horizontal and diagonal arrows and chevrons, login/logout, import/export, undo/redo, reply, send,
incoming/outgoing calls and messages, help, text indent, lists and a few others; the doc comment of each mirrored
icon says so. Icons with a physical direction (map turns, gestures, rotation, `textAlignLeft`), media controls
and icons with an explicit pair (`leftToRightListBullet`/`rightToLeftListBullet`) don't mirror. The full list is in
[`tool/mirrored.txt`](tool/mirrored.txt).

Don't pick the left or right icon from `Directionality` yourself for these icons, or they flip twice.

### Tree shaking

Icon fonts are tree-shaken in release builds (`flutter build apk`, `ios`, `web`, …): only the icons you
reference ship with your app. For that, refer to icons as constants (`SDGAIconsStroke.home01`), not through
dynamic lookups.

## Migrating from 0.x

1.0.0 moves the package to DGA's new icon library. Most apps only need the first step.

1. **The icon constants are `IconData` now.** Use Flutter's `Icon` instead of `SDGAIcon`, and drop `.data`:

   ```dart
   // 0.x
   SDGAIcon(SDGAIconsStroke.home01)
   Icon(SDGAIconsStroke.home01.data)

   // 1.0.0
   Icon(SDGAIconsStroke.home01)
   ```

   `SDGAIcon`, `SDGAIconData` and `SDGAToneIconData` are removed: replace `SDGAIcon(...)` with `Icon(...)`,
   remove `.data`, and change variables typed `SDGAIconData` to `IconData`.

2. **Icons look different.** DGA redesigned most icons in the new library, so expect visual changes even where
   the name is the same. Check your screens (and update golden files).

3. **Bulk, Duotone, Twotone, Sharp Solid and Sharp Stroke are removed.** DGA no longer provides these styles.
   Move to `SDGAIconsStroke` or `SDGAIconsSolid`.

4. **23 icons were removed** because they are no longer in the DGA library: `angryBird`, `bedug01`,
   `bedug02`, `bitcoinPiggyBank`, `boxer`, `burjAlArab`, `church`, `diaper`, `dirham`, `ketupat`,
   `mailDownload02`, `piggyBank`, `poop`, `sheriff02`, `shortsPants`, `tankTop`, `tinder`, `tinderSquare`,
   `underpants01`, `underpants02`, `underpants03`, `webflowEllipse`, `webflowRectangle`.
   Pick a replacement in the [example app](#example-app). Every other 0.x name still exists.

5. **About 400 new icons**, including a Saudi Culture category.

If you need the old designs or styles, stay on `sdga_icons: ^0.1.1`.

## Example app

```bash
git clone https://github.com/FlutterREDF/sdga_icons.git
cd sdga_icons/example
flutter run
```

## Regenerating the icons

The fonts and classes are generated from the DGA Figma export. See
[tool/README.md](https://github.com/FlutterREDF/sdga_icons/blob/main/tool/README.md) in the repository.
