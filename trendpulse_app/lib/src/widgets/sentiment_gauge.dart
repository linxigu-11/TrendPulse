import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';

class SentimentGauge extends StatelessWidget {
  final double score;
  final bool wrapInCard;

  const SentimentGauge({
    super.key,
    required this.score,
    this.wrapInCard = true,
  });

  @override
  Widget build(BuildContext context) {
    // 0-40: 负面 (Red)
    // 40-60: 中性 (Orange)
    // 60-100: 正面 (Green)
    final Color color;
    final String label;

    if (score < 40) {
      color = const Color(0xFFEF4444);
      label = '负面';
    } else if (score < 60) {
      color = const Color(0xFFF59E0B);
      label = '中性';
    } else {
      color = const Color(0xFF34D399);
      label = '积极';
    }

    final chart = SizedBox(
      height: 120,
      child: Stack(
        alignment: Alignment.center,
        children: [
          PieChart(
            PieChartData(
              startDegreeOffset: 180,
              sectionsSpace: 0,
              centerSpaceRadius: 40,
              sections: [
                // 实际分数部分
                PieChartSectionData(
                  color: color,
                  value: score,
                  title: '',
                  radius: 12,
                  showTitle: false,
                ),
                // 剩余部分
                PieChartSectionData(
                  color: Colors.white10,
                  value: 100 - score,
                  title: '',
                  radius: 12,
                  showTitle: false,
                ),
                // 底部半圆隐藏部分 (占100，让上面两个占100凑成200总数，从而只显示上半圆)
                PieChartSectionData(
                  color: Colors.transparent,
                  value: 100,
                  title: '',
                  radius: 12,
                  showTitle: false,
                ),
              ],
            ),
          ),
          Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                score.toStringAsFixed(1),
                style: const TextStyle(
                  fontSize: 32,
                  fontWeight: FontWeight.bold,
                  color: Colors.white,
                ),
              ),
              Text(
                label,
                style: TextStyle(
                  fontSize: 12,
                  color: color,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          )
        ],
      ),
    );

    if (wrapInCard) {
      return Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              Text(
                '平均情感',
                style: Theme.of(context).textTheme.titleSmall,
              ),
              const SizedBox(height: 16),
              chart,
            ],
          ),
        ),
      );
    }

    return chart;
  }
}
