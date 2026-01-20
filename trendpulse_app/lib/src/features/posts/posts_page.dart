import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import 'posts_controller.dart';

class PostsPage extends ConsumerStatefulWidget {
  const PostsPage({super.key});

  @override
  ConsumerState<PostsPage> createState() => _PostsPageState();
}

class _PostsPageState extends ConsumerState<PostsPage> {
  final _scrollController = ScrollController();
  final _provider = postsControllerProvider(null);

  @override
  void initState() {
    super.initState();
    _scrollController.addListener(_onScroll);
  }

  @override
  void dispose() {
    _scrollController.removeListener(_onScroll);
    _scrollController.dispose();
    super.dispose();
  }

  void _onScroll() {
    if (!_scrollController.hasClients) return;
    final position = _scrollController.position;
    if (position.extentAfter < 400) {
      ref.read(_provider.notifier).loadNextPage();
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(_provider);
    final controller = ref.read(_provider.notifier);

    return Scaffold(
      appBar: AppBar(
        title: const Text('来源数据流'),
        actions: [
          IconButton(
            onPressed: state.isLoading ? null : controller.loadFirstPage,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          if (state.errorMessage != null)
            Padding(
              padding: const EdgeInsets.all(12),
              child: Text(
                state.errorMessage!,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            ),
          Expanded(
            child: ListView.separated(
              controller: _scrollController,
              itemCount: state.items.length + 1,
              separatorBuilder: (_, __) => const Divider(height: 1),
              cacheExtent: 500, // 增加预缓存区域，减少滚动时的实时构建
              itemBuilder: (context, index) {
                if (index >= state.items.length) {
                  if (state.isLoading) {
                    return const Padding(
                      padding: EdgeInsets.symmetric(vertical: 16),
                      child: Center(child: CircularProgressIndicator()),
                    );
                  }
                  if (!state.hasMore && state.total != 0) {
                    return const Padding(
                      padding: EdgeInsets.symmetric(vertical: 16),
                      child: Center(child: Text('没有更多了')),
                    );
                  }
                  return const SizedBox(height: 16);
                }

                final item = state.items[index];
                final score = item.sentimentScore;
                final summary = (item.summary ?? '').trim();
                final preview = item.contentPreview.trim();
                final created = _formatLocalTime(item.createdAt);

                final badgeColor = score == null
                    ? Theme.of(context).colorScheme.surfaceContainerHighest
                    : (score >= 70
                        ? Colors.green
                        : (score >= 40 ? Colors.orange : Colors.red));

                return Card(
                  elevation: 0, // 移除阴影，大幅提升模拟器渲染性能
                  margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                  shape: RoundedRectangleBorder(
                    side: BorderSide(color: Theme.of(context).colorScheme.outlineVariant),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: ListTile(
                    onTap: () => _openUrl(context, item.url),
                    leading: CircleAvatar(
                      backgroundColor: Theme.of(context).colorScheme.primaryContainer,
                      foregroundColor: Theme.of(context).colorScheme.onPrimaryContainer,
                      child: Text(item.platform.isNotEmpty ? item.platform[0] : '?'),
                    ),
                    title: Text(
                      '${item.platform} · #${item.id}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    subtitle: Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                decoration: BoxDecoration(
                                  color: badgeColor.withValues(alpha: 0.12),
                                  borderRadius: BorderRadius.circular(999),
                                ),
                                child: Text(
                                  score == null ? '未分析' : '情感分：$score',
                                  style: Theme.of(context)
                                      .textTheme
                                      .labelMedium
                                      ?.copyWith(color: badgeColor),
                                ),
                              ),
                              if (item.hasTranscript) ...[
                                const SizedBox(width: 8),
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                                  decoration: BoxDecoration(
                                    color: Theme.of(context).colorScheme.primary.withValues(alpha: 0.12),
                                    borderRadius: BorderRadius.circular(999),
                                  ),
                                  child: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Icon(Icons.subtitles,
                                          size: 14, color: Theme.of(context).colorScheme.primary),
                                      const SizedBox(width: 4),
                                      Text(
                                        '字幕/CC',
                                        style: Theme.of(context).textTheme.labelMedium?.copyWith(
                                              color: Theme.of(context).colorScheme.primary,
                                            ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                              const SizedBox(width: 8),
                              Text(
                                created,
                                style: Theme.of(context).textTheme.bodySmall,
                              ),
                            ],
                          ),
                          if (preview.isNotEmpty) ...[
                            const SizedBox(height: 8),
                            Text(preview, maxLines: 3, overflow: TextOverflow.ellipsis),
                          ] else if (summary.isNotEmpty) ...[
                            const SizedBox(height: 8),
                            Text(summary, maxLines: 2, overflow: TextOverflow.ellipsis),
                          ],
                          if (item.views != null || item.likes != null || item.comments != null) ...[
                            const SizedBox(height: 8),
                            Wrap(
                              spacing: 8,
                              runSpacing: 8,
                              children: [
                                if (item.views != null) _MetaChip(label: '播放', value: _compactNum(item.views!)),
                                if (item.likes != null) _MetaChip(label: '赞', value: _compactNum(item.likes!)),
                                if (item.comments != null)
                                  _MetaChip(label: '评论', value: _compactNum(item.comments!)),
                              ],
                            ),
                          ],
                          const SizedBox(height: 8),
                          Text(
                            item.url,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ],
                      ),
                    ),
                    trailing: const Icon(Icons.open_in_new),
                  ),
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  String _formatLocalTime(DateTime dt) {
    final d = dt.toLocal();
    String two(int v) => v.toString().padLeft(2, '0');
    return '${d.year}-${two(d.month)}-${two(d.day)} ${two(d.hour)}:${two(d.minute)}';
  }

  String _compactNum(int v) {
    if (v >= 1000000) return '${(v / 1000000).toStringAsFixed(1)}M';
    if (v >= 1000) return '${(v / 1000).toStringAsFixed(1)}K';
    return '$v';
  }

  Future<void> _openUrl(BuildContext context, String url) async {
    final raw = url.trim();
    if (raw.isEmpty) return;

    Uri? uri = Uri.tryParse(raw);
    if (uri == null) return;
    if (uri.scheme.isEmpty) {
      uri = Uri.tryParse('https://$raw');
    }
    if (uri == null || (uri.scheme != 'http' && uri.scheme != 'https')) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('链接无效')),
      );
      return;
    }

    final host = uri.host.toLowerCase();
    final isYouTube = host.contains('youtube.com') || host.contains('youtu.be');
    final preferredMode = isYouTube ? LaunchMode.inAppBrowserView : LaunchMode.platformDefault;

    final opened = await launchUrl(uri, mode: preferredMode);
    if (opened) return;

    final fallbackOpened = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (fallbackOpened) return;

    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('无法打开链接')),
    );
  }
}

class _MetaChip extends StatelessWidget {
  const _MetaChip({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        '$label：$value',
        style: Theme.of(context).textTheme.labelMedium,
      ),
    );
  }
}
