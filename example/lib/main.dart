import 'package:flutter/services.dart';
// Kept on package:flutter/material.dart so the example runs on every Flutter
// version this package supports.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:sdga_icons/sdga_icons.dart';

import 'header_delegate.dart';
import 'icon_catalog.g.dart';
import 'icon_entry.dart';

void main() {
  runApp(const MainApp());
}

enum IconStyle { stroke, solid }

class MainApp extends StatelessWidget {
  const MainApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'SDGA Icons',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: const Color(0xFF1B8354),
        scaffoldBackgroundColor: Colors.white,
      ),
      home: const IconBrowser(),
    );
  }
}

class IconBrowser extends StatefulWidget {
  const IconBrowser({super.key});

  @override
  State<IconBrowser> createState() => _IconBrowserState();
}

class _IconBrowserState extends State<IconBrowser> {
  IconStyle _style = IconStyle.stroke;
  Map<String, List<IconEntry>> _sections = _group(iconCatalog);

  static Map<String, List<IconEntry>> _group(Iterable<IconEntry> icons) {
    final sections = {for (final c in iconCategories) c: <IconEntry>[]};
    for (final icon in icons) {
      (sections[icon.category] ??= []).add(icon);
    }
    return sections..removeWhere((_, icons) => icons.isEmpty);
  }

  void _search(String text) {
    final words =
        text.toLowerCase().split(RegExp(r'\s+')).where((w) => w.isNotEmpty);
    setState(() {
      _sections = _group(words.isEmpty
          ? iconCatalog
          : iconCatalog.where((icon) => icon.matches(words.toList())));
    });
  }

  String get _className =>
      _style == IconStyle.stroke ? 'SDGAIconsStroke' : 'SDGAIconsSolid';

  void _copy(IconEntry icon) {
    final code = '$_className.${icon.dartName}';
    Clipboard.setData(ClipboardData(text: code));
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text('Copied $code')));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('SDGA Icons'),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        actions: [
          Padding(
            padding: const EdgeInsetsDirectional.only(end: 12),
            child: SegmentedButton<IconStyle>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(
                  value: IconStyle.stroke,
                  icon: Icon(SDGAIconsStroke.star),
                  label: Text('Stroke'),
                ),
                ButtonSegment(
                  value: IconStyle.solid,
                  icon: Icon(SDGAIconsSolid.star),
                  label: Text('Solid'),
                ),
              ],
              selected: {_style},
              onSelectionChanged: (s) => setState(() => _style = s.first),
            ),
          ),
        ],
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(64),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
            child: TextField(
              onChanged: _search,
              decoration: InputDecoration(
                prefixIcon: const Icon(SDGAIconsStroke.search01),
                hintText: 'Search ${iconCatalog.length} icons',
                border: const OutlineInputBorder(),
                isDense: true,
              ),
            ),
          ),
        ),
      ),
      body: _sections.isEmpty
          ? const Center(child: Text('No icons found'))
          : CustomScrollView(
              slivers: [
                for (final MapEntry(key: category, value: icons)
                    in _sections.entries)
                  SliverMainAxisGroup(
                    slivers: [
                      _buildHeader(category, icons.length),
                      SliverGrid.builder(
                        itemCount: icons.length,
                        gridDelegate:
                            const SliverGridDelegateWithMaxCrossAxisExtent(
                          maxCrossAxisExtent: 128,
                        ),
                        itemBuilder: (context, index) =>
                            _buildIcon(icons[index]),
                      ),
                    ],
                  ),
              ],
            ),
    );
  }

  Widget _buildHeader(String category, int count) {
    return SliverPersistentHeader(
      pinned: true,
      delegate: HeaderDelegate(
        minHeight: 48,
        maxHeight: 48,
        child: Container(
          color: Colors.white,
          alignment: AlignmentDirectional.centerStart,
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Text(
            '$category ($count)',
            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
          ),
        ),
      ),
    );
  }

  Widget _buildIcon(IconEntry icon) {
    return Tooltip(
      message: icon.keywords.isEmpty ? icon.name : icon.keywords,
      waitDuration: const Duration(milliseconds: 600),
      child: InkWell(
        onTap: () => _copy(icon),
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(
                _style == IconStyle.stroke ? icon.stroke : icon.solid,
                size: 40,
                color: const Color(0xFF161616),
              ),
              const SizedBox(height: 8),
              Text(
                icon.name,
                textAlign: TextAlign.center,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 12),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
