import 'package:sdga_icons/sdga_icons.dart';

/// Makes sure both icon fonts get tree-shaken in release builds.
///
/// Flutter only tree-shakes a font when it finds a const reference to one of
/// its icons. An app that uses only Stroke icons would otherwise ship the whole
/// Solid font (and the other way round). This function references both fonts,
/// and the `vm:entry-point` pragma keeps it from being removed even though
/// nothing calls it.
@pragma('vm:entry-point')
void forceSDGAIconsCompileTimeTreeShaking() {
  // These must be `var`, not `const`, or tree shaking isn't triggered.

  // ignore: unused_local_variable
  var forceSolidTreeShake = SDGAIconsSolid.home01;
  // ignore: unused_local_variable
  var forceStrokeTreeShake = SDGAIconsStroke.home01;
}
