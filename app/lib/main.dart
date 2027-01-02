import 'package:material_ui/material_ui.dart';

import 'ui/brand.dart';
import 'ui/theme.dart';

void main() => runApp(const GroveletApp());

class GroveletApp extends StatelessWidget {
  const GroveletApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Grovelet',
    debugShowCheckedModeBanner: false,
    theme: buildTheme(Palette.light, Brightness.light),
    darkTheme: buildTheme(Palette.dark, Brightness.dark),
    locale: const Locale('ru'),
    supportedLocales: const [Locale('ru')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    home: const Scaffold(body: Center(child: Brand(size: 40))),
  );
}
