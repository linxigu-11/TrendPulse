import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:webview_flutter/webview_flutter.dart'; // Import WebView

import '../../../widgets/key_points_carousel.dart';
import '../../../widgets/sentiment_gauge.dart';
import 'dashboard_controller.dart' as ctrl;
import '../../posts/posts_controller.dart';

class DashboardPage extends ConsumerWidget {
  const DashboardPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dashboardAsync = ref.watch(ctrl.dashboardProvider);
    final form = ref.watch(ctrl.searchControllerProvider);
    final controller = ref.read(ctrl.searchControllerProvider.notifier);
    final postsState = ref.watch(postsControllerProvider(form.lastTaskId));

    final hasRunSummary = form.lastTaskHeatScore != null ||
        (form.lastTaskSummary != null && form.lastTaskSummary!.trim().isNotEmpty) ||
        (form.lastTaskKeyPoints != null && form.lastTaskKeyPoints!.isNotEmpty);

    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: Row(
            children: [
              const Icon(Icons.monitor_heart, color: Color(0xFF38BDF8)),
              const SizedBox(width: 8),
              const Text(
                "TrendPulse",
                style: TextStyle(fontWeight: FontWeight.bold, letterSpacing: 1.2),
              ),
            ],
          ),
          bottom: const TabBar(
            tabs: [
              Tab(text: "监控大盘"),
              Tab(text: "思维导图"),
            ],
            indicatorColor: Color(0xFF38BDF8),
            labelColor: Color(0xFF38BDF8),
            unselectedLabelColor: Colors.grey,
          ),
          actions: [
            IconButton(
              icon: const Icon(Icons.notifications_outlined),
              tooltip: '订阅监控',
              onPressed: () {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('已订阅关键词：DeepSeek, ChatGPT (每6小时自动监控)')),
                );
              },
            ),
            IconButton(
              icon: const Icon(Icons.search),
              onPressed: () {
                showDialog(context: context, builder: (c) => _SearchDialog(
                  form: form,
                  controller: controller,
                ));
              },
            ),
            const SizedBox(width: 16),
          ],
        ),
        body: TabBarView(
          children: [
            // Tab 1: Dashboard
            SingleChildScrollView(
              padding: const EdgeInsets.all(16.0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // 1. 搜索状态区
                  if (form.keyword.isNotEmpty)
                    _SearchStatusHeader(
                      keyword: form.keyword,
                      isAnalyzing: form.isRunning,
                      hasResult: hasRunSummary,
                    ),
                  const SizedBox(height: 24),

                  // 2. 情感仪表盘 (核心指标)
                  dashboardAsync.when(
                    data: (dash) => _SentimentDashboard(
                      avgSentiment: dash.avgSentiment,
                      totalPosts: dash.totalPosts,
                      lastRunCount: dash.lastRunCount,
                      heatScore: form.lastTaskHeatScore ?? 0,
                    ),
                    loading: () => const Center(child: CircularProgressIndicator()),
                    error: (e, _) => Text('加载失败: $e'),
                  ),
                  const SizedBox(height: 24),

                  // 3. 核心观点卡片
                  if (hasRunSummary) ...[
                    const SectionTitle(title: "AI 核心观点 (Key Insights)"),
                    const SizedBox(height: 12),
                    _KeyInsightsList(points: form.lastTaskKeyPoints ?? []),
                    const SizedBox(height: 24),
                  ] else if (dashboardAsync.hasValue) ...[
                    const SectionTitle(title: "近期观点 (History)"),
                    const SizedBox(height: 12),
                    _KeyInsightsList(points: dashboardAsync.value!.latestKeyPoints),
                    const SizedBox(height: 24),
                  ],

                  // 4. 源数据流
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const SectionTitle(title: "实时数据流 (Live Feed)"),
                      TextButton(
                        onPressed: () {
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('点击底部“数据流”查看更多')),
                          );
                        },
                        child: const Text("查看更多"),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  _SourceDataList(items: postsState.items.take(5).toList()),
                ],
              ),
            ),
            
            // Tab 2: Mind Map
            dashboardAsync.when(
              data: (dash) => _MindMapTab(mermaidCode: dash.mermaidCode),
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (e, _) => Center(child: Text('加载失败: $e', style: const TextStyle(color: Colors.white))),
            ),
          ],
        ),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () {
            showDialog(context: context, builder: (c) => _SearchDialog(
              form: form,
              controller: controller,
            ));
          },
          icon: const Icon(Icons.add_chart),
          label: const Text("新分析"),
          backgroundColor: const Color(0xFF38BDF8),
          foregroundColor: Colors.black,
        ),
      ),
    );
  }
}

class _MindMapTab extends StatefulWidget {
  final String? mermaidCode;
  const _MindMapTab({this.mermaidCode});

  @override
  State<_MindMapTab> createState() => _MindMapTabState();
}

class _MindMapTabState extends State<_MindMapTab> {
  WebViewController? _controller;
  TabController? _tabController;
  bool _loaded = false;

  String _buildHtmlContent(String code) {
    return '''
<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <style>
    body { background-color: #0F172A; color: white; margin: 0; padding: 20px; display: flex; justify-content: center; align-items: center; height: 100vh; }
    .mermaid { width: 100%; text-align: center; }
  </style>
</head>
<body>
  <div class="mermaid">
    $code
  </div>
  <script type="module">
    import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs';
    mermaid.initialize({ startOnLoad: true, theme: 'dark' });
  </script>
</body>
</html>
    ''';
  }

  Future<void> _loadMermaidCode(String? mermaidCode) async {
    final code = mermaidCode ?? "graph TD; A[暂无数据] --> B[请运行新分析];";
    await Future<void>.delayed(const Duration(milliseconds: 200));
    await _controller?.loadHtmlString(_buildHtmlContent(code));
  }

  void _ensureInitAndLoad() {
    if (_loaded) return;
    _controller = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(const Color(0xFF0F172A));
    _loaded = true;
    _loadMermaidCode(widget.mermaidCode);
    setState(() {});
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final tc = DefaultTabController.of(context);
    if (_tabController != tc) {
      _tabController?.removeListener(_onTabChanged);
      _tabController = tc;
      _tabController?.addListener(_onTabChanged);
    }
    if (_tabController?.index == 1) {
      _ensureInitAndLoad();
    }
  }

  void _onTabChanged() {
    if (_tabController?.index == 1) {
      _ensureInitAndLoad();
    }
  }

  @override
  void dispose() {
    _tabController?.removeListener(_onTabChanged);
    super.dispose();
  }

  @override
  void didUpdateWidget(covariant _MindMapTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.mermaidCode != widget.mermaidCode) {
      _loadMermaidCode(widget.mermaidCode);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!_loaded) {
      return const Center(child: Text("切到“思维导图”后再加载", style: TextStyle(color: Colors.grey)));
    }
    if (widget.mermaidCode == null) {
      return const Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.hub, size: 64, color: Colors.grey),
            SizedBox(height: 16),
            Text("暂无思维导图数据", style: TextStyle(color: Colors.grey)),
            Text("请运行一次新分析以生成", style: TextStyle(color: Colors.grey, fontSize: 12)),
          ],
        ),
      );
    }
    return SizedBox.expand(child: WebViewWidget(controller: _controller!));
  }
}

// 1. 顶部搜索状态
class _SearchStatusHeader extends StatelessWidget {
  final String keyword;
  final bool isAnalyzing;
  final bool hasResult;

  const _SearchStatusHeader({
    required this.keyword,
    required this.isAnalyzing,
    required this.hasResult,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white10),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text("当前分析对象", style: TextStyle(color: Colors.grey[400], fontSize: 12)),
              const SizedBox(height: 4),
              Text(keyword, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold, color: Colors.white)),
            ],
          ),
          if (isAnalyzing)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.blue.withValues(alpha: 0.2),
                borderRadius: BorderRadius.circular(20),
              ),
              child: const Row(
                children: [
                  SizedBox(width: 14, height: 14, child: CircularProgressIndicator(strokeWidth: 2)),
                  SizedBox(width: 6),
                  Text("分析中...", style: TextStyle(color: Colors.blue, fontWeight: FontWeight.bold, fontSize: 12)),
                ],
              ),
            )
          else if (hasResult)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.green.withValues(alpha: 0.2),
                borderRadius: BorderRadius.circular(20),
              ),
              child: const Row(
                children: [
                  Icon(Icons.check_circle, size: 14, color: Colors.green),
                  SizedBox(width: 6),
                  Text("分析完成", style: TextStyle(color: Colors.green, fontWeight: FontWeight.bold, fontSize: 12)),
                ],
              ),
            )
        ],
      ),
    );
  }
}

// 2. 情感仪表盘
class _SentimentDashboard extends StatelessWidget {
  final double avgSentiment;
  final int totalPosts;
  final int? lastRunCount;
  final double heatScore;

  const _SentimentDashboard({
    required this.avgSentiment,
    required this.totalPosts,
    this.lastRunCount,
    required this.heatScore,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        // 左侧：仪表盘
        Expanded(
          flex: 5,
          child: SentimentGauge(score: avgSentiment, wrapInCard: false),
        ),
        // 右侧：数据概览
        Expanded(
          flex: 6,
          child: Column(
            children: [
              // _StatRow(icon: Icons.local_fire_department, label: "互动热度", value: heatScore.toStringAsFixed(1)),
              // const SizedBox(height: 16),
              _StatRow(icon: Icons.download_done, label: "本次采集", value: "${lastRunCount ?? 0}"),
              const SizedBox(height: 16),
              _StatRow(icon: Icons.storage, label: "库内总量", value: "$totalPosts"),
            ],
          ),
        ),
      ],
    );
  }
}

class _StatRow extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;
  const _StatRow({required this.icon, required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(
          padding: const EdgeInsets.all(8),
          decoration: BoxDecoration(color: Colors.white10, borderRadius: BorderRadius.circular(8)),
          child: Icon(icon, size: 18, color: Colors.grey[400]),
        ),
        const SizedBox(width: 12),
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: TextStyle(color: Colors.grey[500], fontSize: 12)),
            Text(value, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Colors.white)),
          ],
        )
      ],
    );
  }
}

// 3. 核心观点卡片列表
class _KeyInsightsList extends StatelessWidget {
  final List<String> points;
  const _KeyInsightsList({required this.points});

  @override
  Widget build(BuildContext context) {
    if (points.isEmpty) {
      return const SizedBox(
        height: 100,
        child: Center(child: Text("暂无观点", style: TextStyle(color: Colors.grey))),
      );
    }

    return SizedBox(
      height: 140,
      child: KeyPointsCarousel(points: points),
    );
  }
}

// 4. 源数据流列表
class _SourceDataList extends StatelessWidget {
  final List items;
  const _SourceDataList({required this.items});

  @override
  Widget build(BuildContext context) {
    if (items.isEmpty) {
      return const Padding(
        padding: EdgeInsets.all(16.0),
        child: Text("暂无数据", style: TextStyle(color: Colors.grey)),
      );
    }

    return ListView.separated(
      physics: const NeverScrollableScrollPhysics(),
      shrinkWrap: true,
      itemCount: items.length,
      separatorBuilder: (_, __) => const Divider(color: Colors.white10),
      cacheExtent: 200, // 优化预加载
      itemBuilder: (context, index) {
        final item = items[index];
        final isReddit = item.platform == "Reddit";
        final score = item.sentimentScore ?? 0;
        
        return ListTile(
          onTap: () => _openUrl(context, item.url),
          contentPadding: EdgeInsets.zero,
          leading: CircleAvatar(
            backgroundColor: isReddit ? const Color(0xFFFF4500) : const Color(0xFFFF0000),
            child: Icon(
              isReddit ? Icons.reddit : Icons.play_arrow,
              color: Colors.white, size: 20
            ),
          ),
          title: Row(
            children: [
              if (item.hasTranscript)
                const Padding(
                  padding: EdgeInsets.only(right: 6),
                  child: Icon(Icons.subtitles, size: 16, color: Color(0xFF38BDF8)),
                ),
              Expanded(
                child: Text(
                  item.contentPreview.isNotEmpty ? item.contentPreview : item.url,
                  style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w500),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          subtitle: Text(
            "${item.platform} • #${item.id}",
            style: TextStyle(color: Colors.grey[500], fontSize: 12),
          ),
          trailing: Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
            decoration: BoxDecoration(
              color: score > 60
                  ? Colors.green.withValues(alpha: 0.2)
                  : (score > 40 ? Colors.orange.withValues(alpha: 0.2) : Colors.red.withValues(alpha: 0.2)),
              borderRadius: BorderRadius.circular(4),
            ),
            child: Text(
              "$score",
              style: TextStyle(
                color: score > 60 ? Colors.green : (score > 40 ? Colors.orange : Colors.red),
                fontWeight: FontWeight.bold,
              ),
            ),
          ),
        );
      },
    );
  }

  Future<void> _openUrl(BuildContext context, String url) async {
    final uri = Uri.tryParse(url);
    if (uri != null) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }
}

class SectionTitle extends StatelessWidget {
  final String title;
  const SectionTitle({required this.title, super.key});

  @override
  Widget build(BuildContext context) {
    return Text(
      title,
      style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Colors.white),
    );
  }
}

class _SearchDialog extends StatefulWidget {
  final ctrl.SearchFormState form;
  final ctrl.SearchController controller;

  const _SearchDialog({required this.form, required this.controller});

  @override
  State<_SearchDialog> createState() => _SearchDialogState();
}

class _SearchDialogState extends State<_SearchDialog> {
  late TextEditingController _textController;
  late int _localLimit; // 本地状态，用于控制 Slider 滑动

  @override
  void initState() {
    super.initState();
    _textController = TextEditingController(text: widget.form.keyword);
    final limit = widget.form.limit;
    _localLimit = limit < 1 ? 1 : (limit > 3 ? 3 : limit);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      backgroundColor: const Color(0xFF1E293B),
      title: const Text('新分析', style: TextStyle(color: Colors.white)),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: _textController,
            style: const TextStyle(color: Colors.white),
            decoration: const InputDecoration(labelText: '关键词'),
            onChanged: widget.controller.setKeyword,
          ),
          const SizedBox(height: 16),
          // 采集数量 Slider
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Text("采集数量", style: TextStyle(color: Colors.white70)),
                  Text(
                    "$_localLimit条",
                    style: const TextStyle(color: Color(0xFF38BDF8), fontWeight: FontWeight.bold),
                  ),
                ],
              ),
              Slider(
                value: _localLimit.toDouble(),
                min: 1,
                max: 3,
                divisions: 2,
                activeColor: const Color(0xFF38BDF8),
                inactiveColor: Colors.white10,
                label: "$_localLimit",
                onChanged: (val) {
                  setState(() {
                    _localLimit = val.toInt();
                  });
                  // 实时同步到 Controller (如果需要) 或者只在点击“开始”时同步
                  widget.controller.setLimit(_localLimit);
                },
              ),
            ],
          ),
          const SizedBox(height: 16),
          DropdownButtonFormField<String>(
            initialValue: widget.form.platform,
            dropdownColor: const Color(0xFF1E293B),
            style: const TextStyle(color: Colors.white),
            decoration: const InputDecoration(labelText: '平台'),
            items: const [
              DropdownMenuItem(value: 'YouTube', child: Text('YouTube')),
              DropdownMenuItem(value: 'Reddit', child: Text('Reddit')),
            ],
            onChanged: (v) => widget.controller.setPlatform(v!),
          ),
          const SizedBox(height: 16),
          DropdownButtonFormField<String>(
            initialValue: widget.form.language,
            dropdownColor: const Color(0xFF1E293B),
            style: const TextStyle(color: Colors.white),
            decoration: const InputDecoration(labelText: '语言'),
            items: const [
              DropdownMenuItem(value: 'zh', child: Text('中文')),
              DropdownMenuItem(value: 'en', child: Text('英文')),
            ],
            onChanged: (v) => widget.controller.setLanguage(v!),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('取消'),
        ),
        FilledButton(
          onPressed: () {
            Navigator.pop(context);
            widget.controller.runSearch();
          },
          child: const Text('开始'),
        ),
      ],
    );
  }
}
