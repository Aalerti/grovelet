import 'dart:convert';

import 'package:drift/drift.dart';
import 'package:uuid/uuid.dart';

import 'database.dart';

typedef Json = Map<String, dynamic>;

class Cached {
  const Cached(this.id, this.data);

  final String id;
  final Json data;
}

/// The local copy of everything. Screens read and write only here, so they work
/// the same with and without a network.
class Store {
  Store(this.db);

  final AppDatabase db;

  Stream<List<Cached>> watch(String entity) {
    final query = db.select(db.cachedEntities)
      ..where((row) => row.entity.equals(entity))
      ..orderBy([(row) => OrderingTerm(expression: row.id)]);
    return query.watch().map(
      (rows) => [for (final row in rows) Cached(row.id, jsonDecode(row.data) as Json)],
    );
  }

  Future<Json?> read(String entity, String id) async {
    final row = await _cached(entity, id);
    return row == null ? null : jsonDecode(row.data) as Json;
  }

  /// How many entities have edits the server has not confirmed.
  Stream<int> watchPending() => db
      .customSelect(
        "SELECT COUNT(DISTINCT entity || ' ' || id) AS n FROM edits",
        readsFrom: {db.edits},
      )
      .watchSingle()
      .map((row) => row.read<int>('n'));

  /// Change the cache and the queue together. Null [data] deletes the entity.
  ///
  /// With [unseen] the edit does not claim to be based on the cached version.
  /// The server then keeps a different text as a conflict copy.
  Future<void> edit(String entity, String id, Json? data, {bool unseen = false}) =>
      db.transaction(() async {
        final cached = await _cached(entity, id);
        final json = data == null ? null : jsonEncode(data);
        if (json == null) {
          await _deleteCached(entity, id);
        } else {
          await db
              .into(db.cachedEntities)
              .insertOnConflictUpdate(
                CachedEntitiesCompanion.insert(
                  entity: entity,
                  id: id,
                  data: json,
                  seq: Value(cached?.seq),
                ),
              );
        }
        final waiting =
            await (db.update(db.edits)..where(
                  (row) =>
                      row.entity.equals(entity) &
                      row.id.equals(id) &
                      row.inFlight.equals(false),
                ))
                .write(EditsCompanion(data: Value(json)));
        if (waiting == 0) {
          await db
              .into(db.edits)
              .insert(
                EditsCompanion.insert(
                  entity: entity,
                  id: id,
                  opId: const Uuid().v4(),
                  data: Value(json),
                  baseSeq: Value(unseen ? null : cached?.seq),
                ),
              );
        }
      });

  Future<String?> setting(String key) async {
    final query = db.select(db.settings)..where((row) => row.key.equals(key));
    return (await query.getSingleOrNull())?.value;
  }

  Stream<String?> watchSetting(String key) {
    final query = db.select(db.settings)..where((row) => row.key.equals(key));
    return query.watchSingleOrNull().map((row) => row?.value);
  }

  Future<void> setSetting(String key, String? value) async {
    if (value == null) {
      await (db.delete(db.settings)..where((row) => row.key.equals(key))).go();
    } else {
      await db
          .into(db.settings)
          .insertOnConflictUpdate(SettingsCompanion.insert(key: key, value: value));
    }
  }

  /// Forget the server and everything that came from it.
  Future<void> clear() => db.transaction(() async {
    for (final table in db.allTables) {
      await db.delete(table).go();
    }
  });

  Future<CachedEntity?> _cached(String entity, String id) => (db.select(
    db.cachedEntities,
  )..where((row) => row.entity.equals(entity) & row.id.equals(id))).getSingleOrNull();

  Future<void> _deleteCached(String entity, String id) => (db.delete(
    db.cachedEntities,
  )..where((row) => row.entity.equals(entity) & row.id.equals(id))).go();
}
