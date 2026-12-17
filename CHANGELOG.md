## 1.1.1
* **Fix**: The 54 Saudi icons (Saudi Culture, plus Hegra, At-Turaif, Masmak, dallah, mubkhara, nakhlah and khuzama
  in Community Icons) had an arrow's search keywords copied from the DGA Figma file. They now have their own
  (e.g. `makkah`: Makkah, Mecca, Kaaba, Masjid al-Haram, Hajj, Umrah). This shows in doc comments and in the
  example app's search.

## 1.1.0
* **New**: Directional icons mirror in right-to-left text again (`matchTextDirection: true`), as in 0.x and in
  Flutter's Material Icons. This covers horizontal and diagonal arrows and chevrons, undo/redo, reply, send,
  help, text indent, lists and a few others; see "Right-to-left" in the README. Icons with a physical direction
  (`mouseLeftClick01`, `rotateLeft01`, `textAlignLeft`, `leftToRightListBullet`, gestures, …) no longer mirror,
  unlike 0.x. If you picked the left or right icon from `Directionality` yourself, use one icon instead.

## 1.0.0
Moves the package to DGA's new icon library ("Icons - Platforms Code (Community)"). See "Migrating from 0.x" in the README.

* **Breaking Change**: `SDGAIconsStroke` and `SDGAIconsSolid` constants are plain `IconData`; use them with Flutter's `Icon` widget.
* **Breaking Change**: Stroke and Solid icons are regenerated from the new DGA library. Most icons were redesigned by DGA, so they look different.
* **New**: 4,407 icons (about 400 new, including Saudi Culture icons).
* **New**: Doc comments show each icon's preview, DGA category and search keywords.
* **Breaking Change**: Removed `SDGAIconsBulk`, `SDGAIconsDuotone`, `SDGAIconsTwotone`, `SDGAIconsSharpSolid` and `SDGAIconsSharpStroke` (DGA no longer provides these styles), and `SDGAIcon`, `SDGAIconData` and `SDGAToneIconData`. Stay on 0.1.1 if you need them.
* **Breaking Change**: Removed 23 Stroke/Solid icons that are no longer in the DGA library (e.g. `church`, `dirham`, `piggyBank`; full list in the README). Every other 0.x name is kept.
* **Example**: Rewritten for Stroke/Solid, grouped by DGA category, with keyword search.

## 0.1.1
* **Fix**: Fixed an issue where tone icons were not rendering correctly.

## 0.1.0
* **Breaking Change**: Updated the minimum Dart SDK version requirement to `>=3.0.0`.
* **Breaking Change**: Refactored `SDGAIconData` to encapsulate Flutter's `IconData` rather than inheriting from it, preventing issues with Flutter's final `IconData` class and ensuring type safety.
* **Refactor**: Updated all generated icon classes (`SDGAIconsBulk`, etc.) to utilize the new `SDGAIconData` and `SDGAToneIconData` architecture.

## 0.0.2
* Updated readme.

## 0.0.1
* Initial release of the `sdga_icons` package.
