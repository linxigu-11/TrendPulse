import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/models/post_item.dart';

class PostsState {
  PostsState({
    required this.items,
    required this.total,
    required this.page,
    required this.pageSize,
    required this.isLoading,
    required this.errorMessage,
  });

  final List<PostItem> items;
  final int total;
  final int page;
  final int pageSize;
  final bool isLoading;
  final String? errorMessage;

  PostsState copyWith({
    List<PostItem>? items,
    int? total,
    int? page,
    int? pageSize,
    bool? isLoading,
    String? errorMessage,
  }) {
    return PostsState(
      items: items ?? this.items,
      total: total ?? this.total,
      page: page ?? this.page,
      pageSize: pageSize ?? this.pageSize,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: errorMessage,
    );
  }

  factory PostsState.initial() {
    return PostsState(
      items: const [],
      total: 0,
      page: 0,
      pageSize: 20,
      isLoading: false,
      errorMessage: null,
    );
  }

  bool get hasMore => items.length < total;
}

class PostsController extends StateNotifier<PostsState> {
  PostsController(this._ref, {required this.taskId}) : super(PostsState.initial()) {
    loadFirstPage();
  }

  final Ref _ref;
  final String? taskId;

  Future<void> loadFirstPage() async {
    state = state.copyWith(items: const [], total: 0, page: 0, isLoading: true, errorMessage: null);
    await _loadPage(1, silent: false);
  }

  Future<void> loadNextPage() async {
    if (state.isLoading) return;
    if (state.total != 0 && !state.hasMore) return;
    await _loadPage(state.page + 1, silent: false);
  }

  Future<void> refreshFirstPage({bool silent = true}) async {
    await _loadPage(1, silent: silent);
  }

  Future<void> _loadPage(int page, {required bool silent}) async {
    final shouldShowLoading = !silent || (page == 1 && state.items.isEmpty);
    if (shouldShowLoading) {
      state = state.copyWith(isLoading: true, errorMessage: null);
    } else {
      state = state.copyWith(errorMessage: null);
    }

    final api = _ref.read(apiClientProvider);
    try {
      final resp = await api.getPosts(page: page, pageSize: state.pageSize, taskId: taskId);
      
      final merged = page == 1 ? resp.items : [...state.items, ...resp.items];
      
      state = state.copyWith(
        items: merged,
        total: resp.total,
        page: resp.page,
        pageSize: resp.pageSize,
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
    }
  }
}

final postsControllerProvider =
    StateNotifierProvider.autoDispose.family<PostsController, PostsState, String?>((ref, taskId) {
  return PostsController(ref, taskId: taskId);
});
