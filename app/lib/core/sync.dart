import 'dart:async';
import 'dart:convert';

import 'package:drift/drift.dart';
import 'package:flutter/foundation.dart';
import 'package:uuid/uuid.dart';

import 'api.dart';
import 'database.dart';
import 'store.dart';

enum SyncStatus { idle, offline, unauthorized, failed }

/// Sends local edits and receives changes, following ADR-0002, section 6.
///
/// backend/tests/sync_client.py is the same algorithm as a reference.
class SyncEngine {
  SyncEngine(this._store, this._api, {this.pageSize = 200});

  final Store _store;
  final Api _api;
  final int pageSize;

  final ValueNotifier<SyncStatus> status = ValueNotifier(SyncStatus.idle);

  AppDatabase get _db => _store.db;

  static const _maxOperations = 100;

  /// Well under the server's 10 MB, because JSON escapes make text longer.
  static const _maxChars = 2000000;

  Future<void>? _running;
  bool _again = false;
  bool _disposed = false;

  /// Synchronize now. A call during a run makes one more run after it.
  Future<void> sync() {
    if (_running case final running?) {
      _again = true;
      return running;
    }
    return _running = _loop().whenComplete(() => _running = null);
  }

  Future<void> _loop() async {
    do {
      _again = false;
      final result = await _attempt();
      if (_disposed) return;
      status.value = result;
    } while (_again && status.value == SyncStatus.idle);
  }

  Future<SyncStatus> _attempt() async {
    try {
      await syncOnce();
      return SyncStatus.idle;
    } on Offline {
      return SyncStatus.offline;
    } on ApiError catch (error) {
      if (error.status == 401) return SyncStatus.unauthorized;
      await _store.setSetting('syncError', error.message);
      return SyncStatus.failed;
    }
  }

  void dispose() {
    _disposed = true;
    status.dispose();
  }

  /// One round; errors are left to the caller.
  @visibleForTesting
  Future<void> syncOnce() async {
    try {
      if (await _store.setting('epoch') == null) await _pull();
      while (await _push()) {}
      await _pull();
    } on ApiError catch (error) {
      if (error.status != 410) rethrow;
      await _startOver();
      await _pull();
      while (await _push()) {}
      await _pull();
    }
  }

  /// Send one batch. True if there may be more to send.
  Future<bool> _push() async {
    final batch = await _takeBatch();
    if (batch.isEmpty) return false;
    final results = await _api.send('POST', 'sync/operations', {
      'epoch': await _store.setting('epoch'),
      'operations': [
        for (final edit in batch)
          {
            'op_id': edit.opId,
            'entity': edit.entity,
            'id': edit.id,
            'action': edit.data == null ? 'delete' : 'put',
            'base_seq': edit.baseSeq,
            'data': edit.data == null ? null : jsonDecode(edit.data!),
          },
      ],
    }) as List;
    await _db.transaction(() async {
      for (final (index, edit) in batch.indexed) {
        await _confirm(edit, results[index] as Json);
      }
    });
    return true;
  }

  /// Edits in flight never change. New ones join only when those are confirmed.
  Future<List<Edit>> _takeBatch() => _db.transaction(() async {
    final inFlight = await _edits(inFlight: true);
    if (inFlight.isNotEmpty) return inFlight;
    final batch = <Edit>[];
    var chars = 0;
    for (final edit in await _edits(inFlight: false)) {
      chars += edit.data?.length ?? 0;
      if (batch.length == _maxOperations || (batch.isNotEmpty && chars > _maxChars)) {
        break;
      }
      batch.add(edit);
    }
    await (_db.update(
          _db.edits,
        )..where((row) => row.position.isIn([for (final edit in batch) edit.position])))
        .write(const EditsCompanion(inFlight: Value(true)));
    return batch;
  });

  Future<List<Edit>> _edits({required bool inFlight}) =>
      (_db.select(_db.edits)
            ..where((row) => row.inFlight.equals(inFlight))
            ..orderBy([(row) => OrderingTerm(expression: row.position)]))
          .get();

  Future<void> _confirm(Edit edit, Json result) async {
    await (_db.delete(
      _db.edits,
    )..where((row) => row.position.equals(edit.position))).go();
    // A kept note has a text this device has not seen, so the next edit must not
    // claim to be based on it.
    final seq = result['status'] == 'applied' ? result['seq'] as int? : null;
    final next =
        await (_db.update(_db.edits)
              ..where((row) => row.entity.equals(edit.entity) & row.id.equals(edit.id)))
            .write(EditsCompanion(baseSeq: Value(seq)));
    final cached = _db.cachedEntities;
    if (result['status'] == 'rejected') {
      await _store.setSetting('syncError', '${edit.id}: ${result['error']}');
      if (next > 0) return; // a newer edit may be fine
      // Show the server's version again: read everything from the start.
      await (_db.delete(
        cached,
      )..where((row) => row.entity.equals(edit.entity) & row.id.equals(edit.id))).go();
      await _store.setSetting('cursor', '0');
    } else {
      await (_db.update(cached)
            ..where((row) => row.entity.equals(edit.entity) & row.id.equals(edit.id)))
          .write(CachedEntitiesCompanion(seq: Value(seq)));
    }
  }

  Future<void> _pull() async {
    var hasMore = true;
    while (hasMore) {
      final epoch = await _store.setting('epoch');
      final page = await _api.get('sync/changes', {
        'epoch': ?epoch,
        'cursor': await _store.setting('cursor') ?? '0',
        'limit': '$pageSize',
      }) as Json;
      await _db.transaction(() async {
        final pending = {
          for (final edit in await _db.select(_db.edits).get()) (edit.entity, edit.id),
        };
        for (final change in (page['changes'] as List).cast<Json>()) {
          final key = (change['entity'] as String, change['id'] as String);
          // The local edit will meet this change on the server.
          if (pending.contains(key)) continue;
          await _apply(key.$1, key.$2, change);
        }
        await _store.setSetting('epoch', page['epoch'] as String);
        await _store.setSetting('cursor', '${page['cursor']}');
      });
      hasMore = page['has_more'] as bool;
    }
  }

  Future<void> _apply(String entity, String id, Json change) async {
    if (change['deleted'] as bool) {
      await (_db.delete(
        _db.cachedEntities,
      )..where((row) => row.entity.equals(entity) & row.id.equals(id))).go();
    } else {
      await _db
          .into(_db.cachedEntities)
          .insertOnConflictUpdate(
            CachedEntitiesCompanion.insert(
              entity: entity,
              id: id,
              data: jsonEncode(change['data']),
              seq: Value(change['seq'] as int),
            ),
          );
    }
  }

  /// The server database was replaced: keep local edits, load the rest again.
  Future<void> _startOver() => _db.transaction(() async {
    final inFlight = await _edits(inFlight: true);
    final waiting = {
      for (final edit in await _edits(inFlight: false)) (edit.entity, edit.id),
    };
    for (final edit in inFlight) {
      final row = _db.update(_db.edits)
        ..where((row) => row.position.equals(edit.position));
      if (waiting.contains((edit.entity, edit.id))) {
        await (_db.delete(
          _db.edits,
        )..where((row) => row.position.equals(edit.position))).go();
      } else {
        await row.write(
          EditsCompanion(inFlight: const Value(false), opId: Value(const Uuid().v4())),
        );
      }
    }
    await _db.update(_db.edits).write(const EditsCompanion(baseSeq: Value(null)));
    await _db.customStatement(
      'DELETE FROM cached_entities WHERE NOT EXISTS (SELECT 1 FROM edits '
      'WHERE edits.entity = cached_entities.entity AND edits.id = cached_entities.id)',
    );
    await _db
        .update(_db.cachedEntities)
        .write(const CachedEntitiesCompanion(seq: Value(null)));
    await _store.setSetting('epoch', null);
    await _store.setSetting('cursor', null);
  });
}
