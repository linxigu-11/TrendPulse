class PostItem {
  PostItem({
    required this.id,
    required this.platform,
    required this.url,
    required this.createdAt,
    required this.contentPreview,
    required this.likes,
    required this.comments,
    required this.views,
    required this.hasTranscript,
    required this.sentimentScore,
    required this.summary,
  });

  final int id;
  final String platform;
  final String url;
  final DateTime createdAt;
  final String contentPreview;
  final int? likes;
  final int? comments;
  final int? views;
  final bool hasTranscript;
  final int? sentimentScore;
  final String? summary;

  factory PostItem.fromJson(Map<String, dynamic> json) {
    return PostItem(
      id: json['id'] as int,
      platform: json['platform'] as String,
      url: json['url'] as String,
      createdAt: DateTime.parse(json['created_at'] as String),
      contentPreview: (json['content_preview'] as String?)?.trim() ?? '',
      likes: json['likes'] as int?,
      comments: json['comments'] as int?,
      views: json['views'] as int?,
      hasTranscript: (json['has_transcript'] as bool?) ?? false,
      sentimentScore: json['sentiment_score'] as int?,
      summary: json['summary'] as String?,
    );
  }
}
