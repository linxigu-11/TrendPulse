class TaskStatus {
  TaskStatus({
    required this.taskId,
    required this.status,
    required this.message,
    required this.requestedLimit,
    required this.selectedCount,
    required this.analyzedCount,
    required this.avgSentiment,
    required this.heatScore,
    required this.summary,
    required this.keyPoints,
  });

  final String taskId;
  final String status;
  final String? message;
  final int? requestedLimit;
  final int? selectedCount;
  final int? analyzedCount;
  final double? avgSentiment;
  final double? heatScore;
  final String? summary;
  final List<String>? keyPoints;

  factory TaskStatus.fromJson(Map<String, dynamic> json) {
    return TaskStatus(
      taskId: (json['task_id'] as String).trim(),
      status: (json['status'] as String).trim(),
      message: json['message'] as String?,
      requestedLimit: json['requested_limit'] as int?,
      selectedCount: json['selected_count'] as int?,
      analyzedCount: json['analyzed_count'] as int?,
      avgSentiment: (json['avg_sentiment'] as num?)?.toDouble(),
      heatScore: (json['heat_score'] as num?)?.toDouble(),
      summary: json['summary'] as String?,
      keyPoints: (json['key_points'] as List<dynamic>?)
          ?.map((e) => e.toString())
          .toList(growable: false),
    );
  }

  bool get isDone => status == 'done';
  bool get isFailed => status == 'failed';
}
