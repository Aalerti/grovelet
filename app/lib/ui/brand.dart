import 'package:material_ui/material_ui.dart';

import 'theme.dart';

/// "Grovelet" and a red dot, like the ITea mark.
class Brand extends StatelessWidget {
  const Brand({super.key, this.size = 22});

  /// The dot keeps its colour in both themes, as the logo does.
  static const dot = Color(0xFFD7261B);

  final double size;

  @override
  Widget build(BuildContext context) => Semantics(
    label: 'Grovelet',
    excludeSemantics: true,
    child: Text.rich(
      TextSpan(
        text: 'Grovelet',
        children: [
          WidgetSpan(
            // Stands on the line like a full stop.
            alignment: PlaceholderAlignment.aboveBaseline,
            baseline: TextBaseline.alphabetic,
            child: Container(
              width: size * 0.27,
              height: size * 0.27,
              margin: EdgeInsets.only(left: size * 0.09),
              decoration: const BoxDecoration(color: dot, shape: BoxShape.circle),
            ),
          ),
        ],
      ),
      style: TextStyle(
        fontSize: size,
        height: 1.3,
        fontWeight: FontWeight.w600,
        letterSpacing: -0.02 * size,
        color: context.palette.ink,
      ),
    ),
  );
}
