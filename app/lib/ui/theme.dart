import 'package:material_ui/material_ui.dart';

/// The palette of itea.best: a grey scale and one colour.
///
/// [signal] means "now" and nothing else. Links, buttons and selection stay grey.
@immutable
class Palette extends ThemeExtension<Palette> {
  const Palette({
    required this.ground,
    required this.ink,
    required this.muted,
    required this.line,
    required this.fill,
    required this.block,
    required this.signal,
    required this.error,
  });

  static const light = Palette(
    ground: Color(0xFFFFFFFF),
    ink: Color(0xFF16171A),
    muted: Color(0xFF5B5D63),
    line: Color(0xFFE3E3E0),
    fill: Color(0xFFF3F3F1),
    block: Color(0xFFE9E9E6),
    signal: Color(0xFFB53B05),
    error: Color(0xFFB3261E),
  );

  static const dark = Palette(
    ground: Color(0xFF141517),
    ink: Color(0xFFF1F1EF),
    muted: Color(0xFFADAFB4),
    line: Color(0xFF2B2C30),
    fill: Color(0xFF1F2023),
    block: Color(0xFF2A2B2F),
    signal: Color(0xFFFF8A4C),
    error: Color(0xFFF07A6E),
  );

  final Color ground;
  final Color ink;
  final Color muted;
  final Color line;
  final Color fill;
  final Color block;
  final Color signal;
  final Color error;

  @override
  Palette copyWith() => this;

  @override
  Palette lerp(Palette? other, double t) => other == null || t < 0.5 ? this : other;
}

extension PaletteContext on BuildContext {
  Palette get palette => Theme.of(this).extension<Palette>()!;
}

/// Below this width the app uses its phone layout.
const phoneWidth = 720.0;

extension LayoutContext on BuildContext {
  bool get isPhone => MediaQuery.sizeOf(this).width < phoneWidth;
}

ThemeData buildTheme(Palette palette, Brightness brightness) {
  final scheme = ColorScheme(
    brightness: brightness,
    primary: palette.ink,
    onPrimary: palette.ground,
    secondary: palette.ink,
    onSecondary: palette.ground,
    error: palette.error,
    onError: palette.ground,
    surface: palette.ground,
    onSurface: palette.ink,
    onSurfaceVariant: palette.muted,
    outline: palette.line,
    outlineVariant: palette.line,
    surfaceContainerHigh: palette.ground,
    surfaceContainerHighest: palette.fill,
  );
  final button = ButtonStyle(
    minimumSize: const WidgetStatePropertyAll(Size(0, 44)),
    textStyle: const WidgetStatePropertyAll(
      TextStyle(fontFamily: 'Golos Text', fontSize: 16, fontWeight: FontWeight.w600),
    ),
    shape: WidgetStatePropertyAll(
      RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
    ),
  );
  return ThemeData(
    colorScheme: scheme,
    scaffoldBackgroundColor: palette.ground,
    fontFamily: 'Golos Text',
    splashFactory: NoSplash.splashFactory,
    hoverColor: palette.fill,
    focusColor: palette.block,
    highlightColor: palette.block,
    dividerTheme: DividerThemeData(color: palette.line, space: 1, thickness: 1),
    textTheme: const TextTheme(
      bodyLarge: TextStyle(fontSize: 16, height: 1.5),
      bodyMedium: TextStyle(fontSize: 16, height: 1.5),
    ).apply(bodyColor: palette.ink, displayColor: palette.ink),
    textSelectionTheme: TextSelectionThemeData(
      cursorColor: palette.ink,
      selectionColor: palette.ink.withValues(alpha: 0.18),
      selectionHandleColor: palette.ink,
    ),
    filledButtonTheme: FilledButtonThemeData(style: button),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: palette.fill,
      hintStyle: TextStyle(color: palette.muted),
      labelStyle: TextStyle(color: palette.muted),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: BorderSide.none,
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: BorderSide(color: palette.muted),
      ),
    ),
    extensions: [palette],
  );
}
