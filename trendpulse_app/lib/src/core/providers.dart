import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api/api_client.dart';

const _defaultBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://10.0.2.2:8000',
);

final apiClientProvider = Provider<ApiClient>((ref) {
  return ApiClient(baseUrl: _defaultBaseUrl);
});
