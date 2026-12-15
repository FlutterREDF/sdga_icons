import 'package:flutter/widgets.dart';

/// One icon of the DGA library, in both styles.
@immutable
class IconEntry {
  const IconEntry(
    this.name,
    this.dartName,
    this.category,
    this.keywords,
    this.stroke,
    this.solid,
  );

  /// The name in the DGA Figma file, e.g. `home-01`.
  final String name;

  /// The constant's name in `SDGAIconsStroke` / `SDGAIconsSolid`, e.g. `home01`.
  final String dartName;

  /// The section of the DGA Figma file the icon belongs to.
  final String category;

  /// Comma-separated search keywords from the DGA Figma file (may be empty).
  final String keywords;

  final IconData stroke;
  final IconData solid;

  /// Whether every word of [query] (lower case) appears in the name, Dart
  /// name, category or keywords.
  bool matches(List<String> query) {
    final text = '$name $dartName $category $keywords'.toLowerCase();
    return query.every(text.contains);
  }
}
