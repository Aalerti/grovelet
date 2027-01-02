# Grovelet: приложение

Flutter-клиент для Linux, Windows, macOS и Android. Работает без сети: экраны
читают локальную базу, а правки ждут отправки в очереди
([ADR-0002](../docs/adr/ADR-0002-sync-protocol.md)).

## Где собирается

Flutter на своём компьютере не нужен. Каждый PR, который меняет `app/`, собирают
GitHub Actions: вкладка Actions → App → последний запуск → Artifacts. Там лежат
сборки для Linux, Windows, macOS и файл `.apk` для Android.

## Если всё-таки хочется собрать самому

```bash
cd app
flutter pub get
dart run build_runner build     # после изменения таблиц базы
flutter test
flutter run -d linux
```

Для Linux нужны `clang cmake ninja-build pkg-config libgtk-3-dev`.

## Шрифт

Golos Text, лицензия [OFL](assets/fonts/OFL.txt).
