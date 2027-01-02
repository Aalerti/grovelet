import 'dart:async';
import 'dart:convert';

import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:grovelet/core/api.dart';
import 'package:grovelet/core/database.dart';
import 'package:grovelet/core/store.dart';
import 'package:grovelet/core/sync.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// Answers pulls with the given pages and records pushed operations.
class FakeServer {
  final pages = <Json>[];
  final pushed = <List<Json>>[];
  FutureOr<List<Json>> Function(List<Json> operations)? onPush;
  int? status;

  late final client = MockClient((request) async {
    if (status case final status?) return http.Response('{"detail":"why"}', status);
    if (request.method == 'GET') {
      final page = pages.isEmpty ? pageOf([], 0) : pages.removeAt(0);
      return http.Response.bytes(utf8.encode(jsonEncode(page)), 200);
    }
    final body = jsonDecode(utf8.decode(request.bodyBytes)) as Json;
    final operations = (body['operations'] as List).cast<Json>();
    pushed.add(operations);
    final results =
        await onPush?.call(operations) ?? [for (final _ in operations) applied(9)];
    return http.Response.bytes(utf8.encode(jsonEncode(results)), 200);
  });
}

Json pageOf(List<Json> changes, int cursor) => {
  'epoch': 'e',
  'changes': changes,
  'cursor': cursor,
  'has_more': false,
};
Json note(String id, String? text, int seq) => {
  'seq': seq,
  'entity': 'note',
  'id': id,
  'deleted': text == null,
  'data': text == null ? null : {'content': text},
};
Json applied(int seq) => {'status': 'applied', 'seq': seq, 'error': null};

void main() {
  late AppDatabase db;
  late Store store;
  late FakeServer server;
  late SyncEngine engine;

  setUp(() {
    db = AppDatabase(NativeDatabase.memory());
    store = Store(db);
    server = FakeServer();
    engine = SyncEngine(
      store,
      Api(Uri.parse('https://x.test'), 't', client: server.client),
    );
  });
  tearDown(() => db.close());

  Future<String?> text(String id) async =>
      (await store.read('note', id))?['content'] as String?;

  test('an edit is visible at once and is sent with the version it saw', () async {
    server.pages.add(pageOf([note('a.md', 'old', 3)], 3));
    await engine.syncOnce();

    await store.edit('note', 'a.md', {'content': 'one'});
    await store.edit('note', 'a.md', {'content': 'two'});
    expect(await text('a.md'), 'two');
    expect(await store.watchPending().first, 1);
    await engine.syncOnce();

    final operation = server.pushed.single.single;
    expect(operation['data'], {'content': 'two'});
    expect(operation['base_seq'], 3);
    expect(await store.watchPending().first, 0);
  });

  test('a lost answer repeats the same operation, new edits wait', () async {
    await engine.syncOnce();
    await store.edit('note', 'a.md', {'content': 'one'});
    server.onPush = (_) => throw http.ClientException('lost');
    await expectLater(engine.syncOnce(), throwsA(isA<Offline>()));

    await store.edit('note', 'a.md', {'content': 'two'});
    var seq = 4;
    server.onPush = (operations) => [for (final _ in operations) applied(++seq)];
    await engine.syncOnce();

    final [lost, repeated, next] = [for (final batch in server.pushed) batch.single];
    expect(repeated, lost);
    expect(next['op_id'], isNot(lost['op_id']));
    expect(next['data'], {'content': 'two'});
    expect(next['base_seq'], 5);
  });

  test('a pull does not touch a note with an unsent edit', () async {
    await engine.syncOnce();
    await store.edit('note', 'a.md', {'content': 'mine'});
    server.onPush = (_) => throw const ApiError(500, 'down');
    await expectLater(engine.syncOnce(), throwsA(isA<ApiError>()));
    // The next pull comes first, because the position on the server is unknown.
    await store.setSetting('epoch', null);
    server.onPush = null;
    server.pages.add(pageOf([note('a.md', 'theirs', 6), note('b.md', 'b', 7)], 7));
    await engine.syncOnce();
    expect(await text('a.md'), 'mine');
    expect(await text('b.md'), 'b');
  });

  test('after "kept" the next edit admits it has not seen the text', () async {
    server.pages.add(pageOf([note('a.md', 'old', 3)], 3));
    await engine.syncOnce();
    await store.edit('note', 'a.md', null);
    server.onPush = (operations) async {
      server.onPush = null;
      // The user writes again while the deletion is on its way.
      await store.edit('note', 'a.md', {'content': 'again'});
      return [
        {'status': 'kept', 'seq': 8, 'error': null},
      ];
    };
    await engine.syncOnce();
    expect(server.pushed[1].single['data'], {'content': 'again'});
    expect(server.pushed[1].single['base_seq'], isNull);
  });

  test('a rejected edit is undone and explained', () async {
    await engine.syncOnce();
    await store.edit('note', 'a?.md', {'content': 'x'});
    server.onPush = (_) => [
      {'status': 'rejected', 'seq': null, 'error': 'bad name'},
    ];
    await engine.syncOnce();
    expect(await text('a?.md'), isNull);
    expect(await store.setting('syncError'), 'a?.md: bad name');
  });

  test('a replaced server database keeps local edits', () async {
    server.pages.add(pageOf([note('a.md', 'a', 3), note('b.md', 'b', 4)], 4));
    await engine.syncOnce();
    await store.edit('note', 'a.md', {'content': 'mine'});
    server.onPush = (_) {
      server
        ..onPush = null
        ..pages.add(pageOf([], 0));
      throw const ApiError(410, 'gone');
    };
    await engine.syncOnce();

    final [refused, sent] = [for (final batch in server.pushed) batch.single];
    expect(refused['base_seq'], 3);
    expect(sent['base_seq'], isNull);
    expect(await text('a.md'), 'mine');
    expect(await text('b.md'), isNull);
  });

  test('statuses tell why nothing is synchronized', () async {
    final statuses = {401: SyncStatus.unauthorized, 502: SyncStatus.offline};
    for (final MapEntry(key: code, value: expected) in statuses.entries) {
      server.status = code;
      await engine.sync();
      expect(engine.status.value, expected);
    }
    server.status = 503;
    await engine.sync();
    expect(engine.status.value, SyncStatus.failed);
    expect(await store.setting('syncError'), 'why');
    server.status = null;
    await engine.sync();
    expect(engine.status.value, SyncStatus.idle);
  });
}
