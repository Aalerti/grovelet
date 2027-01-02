@Tags(['server'])
library;

import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:drift/drift.dart' show driftRuntimeOptions;
import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:grovelet/core/api.dart';
import 'package:grovelet/core/database.dart';
import 'package:grovelet/core/store.dart';
import 'package:grovelet/core/sync.dart';
import 'package:http/http.dart' as http;

/// Loses requests, or loses answers after the server has done its work.
class LossyClient extends http.BaseClient {
  LossyClient(this._random);

  final Random _random;
  final _inner = http.Client();
  double loss = 0;

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    if (_random.nextDouble() < loss / 2) throw http.ClientException('request lost');
    final response = await http.Response.fromStream(await _inner.send(request));
    if (_random.nextDouble() < loss / 2) throw http.ClientException('answer lost');
    return http.StreamedResponse(
      Stream.value(response.bodyBytes),
      response.statusCode,
      headers: response.headers,
    );
  }
}

class Device {
  Device(Uri url, String token, Random random) : client = LossyClient(random) {
    engine = SyncEngine(store, Api(url, token, client: client), pageSize: 50);
  }

  final LossyClient client;
  final store = Store(AppDatabase(NativeDatabase.memory()));
  late final SyncEngine engine;

  Future<Map<String, String>> notes() async => {
    for (final note in await store.watch('note').first)
      note.id: note.data['content'] as String,
  };

  /// Everything in the cache, in a form that can be compared.
  Future<Map<String, String>> snapshot() async => {
    for (final row in await store.db.select(store.db.cachedEntities).get())
      '${row.entity} ${row.id}': jsonEncode(
        {...jsonDecode(row.data) as Json}..remove('starts_at'),
      ),
  };
}

void main() {
  final url = Platform.environment['GROVELET_URL'];
  final token = Platform.environment['GROVELET_TOKEN'] ?? '';
  driftRuntimeOptions.dontWarnAboutMultipleDatabases = true;

  for (var seed = 0; seed < 15; seed++) {
    test('devices converge and no text is lost, seed $seed', () async {
      // flutter_test replaces HttpClient with one that answers 400.
      HttpOverrides.global = null;
      final random = Random(seed);
      final server = Uri.parse(url!);
      final devices = [for (var i = 0; i < 3; i++) Device(server, token, random)];
      final written = <String>{}, replaced = <String>{};
      final run = '${DateTime.now().microsecondsSinceEpoch}';
      final paths = [for (final name in 'abc'.split('')) 'test/$run/$name.md'];

      for (final device in devices) {
        device.client.loss = 0.4;
      }
      for (var step = 0; step < 60; step++) {
        final device = devices[random.nextInt(3)];
        final action = random.nextDouble();
        if (action < 0.45) {
          final known = await device.notes();
          final all = {...paths, ...known.keys.where((path) => path.contains(run))};
          final path = all.elementAt(random.nextInt(all.length));
          if (known[path] case final seen?) replaced.add(seen);
          if (known.containsKey(path) && random.nextDouble() < 0.3) {
            await device.store.edit('note', path, null);
          } else {
            final text = 'text $run ${written.length}';
            written.add(text);
            await device.store.edit('note', path, {'content': text});
          }
        } else if (action < 0.6) {
          await device.store.edit('event', '$run-${random.nextInt(3)}', {
            'title': 'event ${random.nextInt(1000)}',
            'starts_at': '2026-12-06T12:00:00Z',
            'ends_at': null,
            'remind_minutes': 15,
            'done': false,
          });
        } else {
          await device.engine.sync();
        }
      }

      for (final device in devices) {
        device.client.loss = 0;
      }
      for (var round = 0; round < 3; round++) {
        for (final device in devices) {
          await device.engine.syncOnce();
        }
      }
      final newcomer = Device(server, token, random);
      await newcomer.engine.syncOnce();
      final truth = await newcomer.snapshot();
      for (final device in devices) {
        expect(await device.store.watchPending().first, 0);
        expect(await device.snapshot(), truth);
      }
      final texts = (await newcomer.notes()).values.toSet();
      expect(written.difference(replaced).difference(texts), isEmpty);
    }, skip: url == null ? 'GROVELET_URL is not set' : false);
  }
}
