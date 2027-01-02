import 'package:flutter_test/flutter_test.dart';
import 'package:grovelet/main.dart';
import 'package:grovelet/ui/brand.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  testWidgets('the name ends with a red dot on the text baseline', (tester) async {
    await tester.pumpWidget(const GroveletApp());

    final dot = tester.getRect(
      find.byWidgetPredicate(
        (widget) =>
            widget is DecoratedBox &&
            widget.decoration ==
                const BoxDecoration(color: Brand.dot, shape: BoxShape.circle),
      ),
    );
    final text = find.byType(RichText);
    final name = tester.getRect(text);
    final baseline = tester
        .renderObject<RenderBox>(text)
        .getDryBaseline(const BoxConstraints(), TextBaseline.alphabetic)!;
    expect(dot.width, closeTo(dot.height, 0.01));
    expect(dot.right, closeTo(name.right, 1));
    expect(dot.bottom, closeTo(name.top + baseline, 0.5));
  });
}
