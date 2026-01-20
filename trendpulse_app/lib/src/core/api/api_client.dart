import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/dashboard.dart';
import '../models/posts.dart';
import '../models/task_status.dart';

class ApiClient {
  ApiClient({required this.baseUrl, http.Client? httpClient})
      : _http = httpClient ?? http.Client();

  final String baseUrl;
  final http.Client _http;
  static const Duration _timeout = Duration(seconds: 30);

  Uri _uri(String path, [Map<String, String>? query]) {
    // 强制把 localhost 或 127.0.0.1 替换为 10.0.2.2 (如果需要)
    // 但既然我们用了 adb reverse, 127.0.0.1 应该也是通的。
    // 为了最稳妥，我们直接解析 baseUrl，不去动它，因为外部已经传入了正确的值。
    // 但是这里要注意，如果 path 是 /api/xxx，而 baseUrl 是 http://127.0.0.1:8000
    // Uri.parse 会正确处理。
    
    // 修复：Connection closed 问题可能是 Header 缺失 Connection: close 导致
    // 在 HTTP/1.1 中默认是 keep-alive，但有时模拟器网络栈处理不好
    return Uri.parse(baseUrl).replace(
      path: path,
      queryParameters: query,
    );
  }
  
  // 增加通用 Header
  Map<String, String> get _headers => {
    'Content-Type': 'application/json',
    'Connection': 'close', // 显式关闭连接，避免 Keep-Alive 问题
  };

  Future<String> search({
    required String keyword,
    required String platform,
    required String language,
    required int limit,
  }) async {
    final resp = await _http
        .post(
          _uri('/api/search'),
          headers: _headers,
          body: jsonEncode({
            'keyword': keyword,
            'platform': platform,
            'language': language,
            'limit': limit,
          }),
        )
        .timeout(_timeout);
    if (resp.statusCode < 200 || resp.statusCode >= 300) {
      throw ApiException(statusCode: resp.statusCode, body: resp.body);
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    return (data['task_id'] as String).trim();
  }

  Future<TaskStatus> getTask(String taskId) async {
    final resp = await _http
        .get(
          _uri('/api/task/$taskId'),
          headers: _headers,
        )
        .timeout(_timeout);
    if (resp.statusCode < 200 || resp.statusCode >= 300) {
      throw ApiException(statusCode: resp.statusCode, body: resp.body);
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    return TaskStatus.fromJson(data);
  }

  Future<Dashboard> getDashboard() async {
    final resp = await _http
        .get(
          _uri('/api/dashboard'),
          headers: _headers,
        )
        .timeout(_timeout);
    if (resp.statusCode < 200 || resp.statusCode >= 300) {
      throw ApiException(statusCode: resp.statusCode, body: resp.body);
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    return Dashboard.fromJson(data);
  }

  Future<PostsPage> getPosts({
    required int page,
    required int pageSize,
    String? taskId,
  }) async {
    final query = <String, String>{
      'page': '$page',
      'page_size': '$pageSize',
    };
    if (taskId != null && taskId.trim().isNotEmpty) {
      query['task_id'] = taskId.trim();
    }
    final resp = await _http
        .get(
          _uri('/api/posts', query),
          headers: _headers,
        )
        .timeout(_timeout);
    if (resp.statusCode < 200 || resp.statusCode >= 300) {
      throw ApiException(statusCode: resp.statusCode, body: resp.body);
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    return PostsPage.fromJson(data);
  }
}

class ApiException implements Exception {
  ApiException({required this.statusCode, required this.body});

  final int statusCode;
  final String body;

  @override
  String toString() => 'ApiException($statusCode): $body';
}
