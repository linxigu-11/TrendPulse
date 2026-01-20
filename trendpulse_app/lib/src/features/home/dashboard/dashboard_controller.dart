import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers.dart';
import '../../../core/models/dashboard.dart';
import '../../../core/models/task_status.dart';
import '../../posts/posts_controller.dart';

final dashboardProvider = FutureProvider<Dashboard>((ref) async {
  final api = ref.read(apiClientProvider);
  return api.getDashboard();
});

class SearchFormState {
  SearchFormState({
    required this.keyword,
    required this.platform,
    required this.language,
    required this.limit,
    required this.isRunning,
    required this.lastTaskId,
    required this.lastTaskHeatScore,
    required this.lastTaskSummary,
    required this.lastTaskKeyPoints,
    required this.errorMessage,
  });

  final String keyword;
  final String platform;
  final String language;
  final int limit;
  final bool isRunning;
  final String? lastTaskId;
  final double? lastTaskHeatScore;
  final String? lastTaskSummary;
  final List<String>? lastTaskKeyPoints;
  final String? errorMessage;

  SearchFormState copyWith({
    String? keyword,
    String? platform,
    String? language,
    int? limit,
    bool? isRunning,
    String? lastTaskId,
    double? lastTaskHeatScore,
    String? lastTaskSummary,
    List<String>? lastTaskKeyPoints,
    String? errorMessage,
  }) {
    return SearchFormState(
      keyword: keyword ?? this.keyword,
      platform: platform ?? this.platform,
      language: language ?? this.language,
      limit: limit ?? this.limit,
      isRunning: isRunning ?? this.isRunning,
      lastTaskId: lastTaskId ?? this.lastTaskId,
      lastTaskHeatScore: lastTaskHeatScore ?? this.lastTaskHeatScore,
      lastTaskSummary: lastTaskSummary ?? this.lastTaskSummary,
      lastTaskKeyPoints: lastTaskKeyPoints ?? this.lastTaskKeyPoints,
      errorMessage: errorMessage,
    );
  }

  factory SearchFormState.initial() {
    return SearchFormState(
      keyword: '',
      platform: 'YouTube',
      language: 'zh',
      limit: 1,
      isRunning: false,
      lastTaskId: null,
      lastTaskHeatScore: null,
      lastTaskSummary: null,
      lastTaskKeyPoints: null,
      errorMessage: null,
    );
  }
}

class SearchController extends StateNotifier<SearchFormState> {
  SearchController(this._ref) : super(SearchFormState.initial());

  final Ref _ref;

  void setKeyword(String value) => state = state.copyWith(keyword: value);
  void setPlatform(String value) => state = state.copyWith(platform: value);
  void setLanguage(String value) => state = state.copyWith(language: value);
  void setLimit(int value) => state = state.copyWith(limit: value);

  Future<void> runSearch() async {
    final keyword = state.keyword.trim();
    if (keyword.isEmpty) {
      state = state.copyWith(errorMessage: '请输入关键词');
      return;
    }

    state = state.copyWith(isRunning: true, errorMessage: null);
    final api = _ref.read(apiClientProvider);

    try {
      final taskId = await api.search(
        keyword: keyword,
        platform: state.platform,
        language: state.language,
        limit: state.limit,
      );
      state = state.copyWith(
        lastTaskId: taskId,
        lastTaskHeatScore: null,
        lastTaskSummary: null,
        lastTaskKeyPoints: null,
      );

      // 立即刷新 UI，让用户看到新任务已开始（此时后端已清库，显示应为空）
      _ref.invalidate(dashboardProvider);
      _ref.invalidate(postsControllerProvider(taskId));

      final startedAt = DateTime.now();
      late TaskStatus lastStatus;
      while (true) {
        final status = await api.getTask(taskId);
        lastStatus = status;
        
        // 轮询过程中同时刷新 Dashboard 和 Posts 列表
        // 这样底部的“实时数据流”列表也会跟着自动增加
        _ref.invalidate(dashboardProvider);
        await _ref.read(postsControllerProvider(taskId).notifier).refreshFirstPage(silent: true);
        
        if (status.isFailed) {
          state = state.copyWith(isRunning: false, errorMessage: status.message ?? '任务失败');
          return;
        }
        if (status.isDone) {
          break;
        }
        if (DateTime.now().difference(startedAt) > const Duration(minutes: 15)) {
          break;
        }
        await Future<void>.delayed(const Duration(milliseconds: 1500)); 
      }

      // 任务完成后再次刷新，确保显示最终结果
      _ref.invalidate(dashboardProvider);
      await _ref.read(postsControllerProvider(taskId).notifier).refreshFirstPage(silent: true);
      
      state = state.copyWith(
        isRunning: false,
        lastTaskHeatScore: lastStatus.heatScore,
        lastTaskSummary: lastStatus.summary,
        lastTaskKeyPoints: lastStatus.keyPoints,
      );
    } catch (e) {
      state = state.copyWith(isRunning: false, errorMessage: e.toString());
    }
  }
}

final searchControllerProvider =
    StateNotifierProvider<SearchController, SearchFormState>((ref) {
  return SearchController(ref);
});
