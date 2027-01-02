import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'store.dart';

/// The server cannot be reached now. Work goes on with the local copy.
class Offline implements Exception {
  const Offline();
}

/// The server answered, but refused the request.
class ApiError implements Exception {
  const ApiError(this.status, this.message);

  final int status;
  final String message;

  @override
  String toString() => message;
}

/// Calls to the private REST API of one server.
class Api {
  Api(this.base, this.token, {http.Client? client}) : _client = client ?? http.Client();

  final Uri base;
  final String token;
  final http.Client _client;

  static const _timeout = Duration(seconds: 20);

  Map<String, String> get headers => {'Authorization': 'Bearer $token'};

  Uri uri(String path, [Map<String, String>? query]) => base.replace(
    pathSegments: [
      ...base.pathSegments.where((part) => part.isNotEmpty),
      'api',
      'v1',
      ...path.split('/'),
    ],
    queryParameters: query,
  );

  Future<dynamic> get(String path, [Map<String, String>? query]) =>
      _json('GET', uri(path, query));

  Future<dynamic> send(String method, String path, [Object? body]) => _json(
    method,
    uri(path),
    body: body == null ? null : utf8.encode(jsonEncode(body)),
  );

  Future<Uint8List> download(String path) async =>
      (await _request('GET', uri(path))).bodyBytes;

  Future<Json> upload(
    String path,
    Uint8List bytes, {
    Map<String, String>? query,
    String type = 'application/octet-stream',
  }) async => await _json('POST', uri(path, query), body: bytes, type: type) as Json;

  void close() => _client.close();

  Future<dynamic> _json(
    String method,
    Uri uri, {
    List<int>? body,
    String type = 'application/json',
  }) async {
    final response = await _request(method, uri, body: body, type: type);
    if (response.bodyBytes.isEmpty) return null;
    return jsonDecode(utf8.decode(response.bodyBytes));
  }

  Future<http.Response> _request(
    String method,
    Uri uri, {
    List<int>? body,
    String type = 'application/json',
  }) async {
    final request = http.Request(method, uri)..headers.addAll(headers);
    if (body != null) {
      request.headers['Content-Type'] = type;
      request.bodyBytes = body;
    }
    final http.Response response;
    try {
      response = await http.Response.fromStream(
        await _client.send(request).timeout(_timeout),
      ).timeout(_timeout);
    } on TimeoutException {
      throw const Offline();
    } on IOException {
      throw const Offline();
    } on http.ClientException {
      throw const Offline();
    }
    // A proxy in front of a stopped service answers with these.
    if (const {502, 504}.contains(response.statusCode)) throw const Offline();
    if (response.statusCode >= 400) {
      throw ApiError(response.statusCode, _detail(response));
    }
    return response;
  }

  static String _detail(http.Response response) {
    try {
      final detail = (jsonDecode(utf8.decode(response.bodyBytes)) as Json)['detail'];
      if (detail is String) return detail;
      if (detail is List && detail.isNotEmpty) return '${(detail.first as Map)['msg']}';
    } on Object {
      // Not the JSON we expect: the status is all there is to say.
    }
    return 'HTTP ${response.statusCode}';
  }
}
