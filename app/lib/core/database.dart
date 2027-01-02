import 'package:drift/drift.dart';
import 'package:drift_flutter/drift_flutter.dart';

part 'database.g.dart';

/// What the server has told us, plus local edits that are not sent yet.
class CachedEntities extends Table {
  TextColumn get entity => text()();
  TextColumn get id => text()();
  TextColumn get data => text()();

  /// The server version this content is based on; null if it has none yet.
  IntColumn get seq => integer().nullable()();

  @override
  Set<Column> get primaryKey => {entity, id};
}

/// Edits on their way to the server (ADR-0002, section 6).
///
/// An entity has at most one waiting edit and one edit in flight.
@DataClassName('Edit')
class Edits extends Table {
  IntColumn get position => integer().autoIncrement()();
  TextColumn get entity => text()();
  TextColumn get id => text()();
  BoolColumn get inFlight => boolean().withDefault(const Constant(false))();
  TextColumn get opId => text()();

  /// The whole new content as JSON; null deletes the entity.
  TextColumn get data => text().nullable()();
  IntColumn get baseSeq => integer().nullable()();

  @override
  List<Set<Column>> get uniqueKeys => [
    {entity, id, inFlight},
  ];
}

/// Connection, sync position and preferences of this device.
class Settings extends Table {
  TextColumn get key => text()();
  TextColumn get value => text()();

  @override
  Set<Column> get primaryKey => {key};
}

@DriftDatabase(tables: [CachedEntities, Edits, Settings])
class AppDatabase extends _$AppDatabase {
  AppDatabase([QueryExecutor? executor])
    : super(executor ?? driftDatabase(name: 'grovelet'));

  @override
  int get schemaVersion => 1;
}
