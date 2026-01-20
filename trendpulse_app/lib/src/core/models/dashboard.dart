class Dashboard {
  Dashboard({
    required this.avgSentiment,
    required this.totalPosts,
    required this.latestKeyPoints,
    required this.lastRunLimit,
    required this.lastRunCount,
    this.mermaidCode,
  });

  final double avgSentiment;
  final int totalPosts;
  final List<String> latestKeyPoints;
  final int? lastRunLimit;
  final int? lastRunCount;
  final String? mermaidCode;

  factory Dashboard.fromJson(Map<String, dynamic> json) {
    return Dashboard(
      avgSentiment: (json['avg_sentiment'] as num).toDouble(),
      totalPosts: json['total_posts'] as int,
      latestKeyPoints: (json['latest_key_points'] as List<dynamic>)
          .map((e) => e.toString())
          .toList(growable: false),
      lastRunLimit: json['last_run_limit'] as int?,
      lastRunCount: json['last_run_count'] as int?,
      mermaidCode: json['mermaid_code'] as String?,
    );
  }
}
