import 'package:flutter/material.dart';
import 'dart:math' as math;

class KeyPointsCarousel extends StatelessWidget {
  final List<String> points;

  const KeyPointsCarousel({super.key, required this.points});

  @override
  Widget build(BuildContext context) {
    if (points.isEmpty) return const SizedBox.shrink();

    // 计算每个卡片的宽度，使其更适应屏幕
    // 假设屏幕宽度减去 padding 后，显示 1.2 个卡片，或者固定一个较合理的宽度
    final screenWidth = MediaQuery.of(context).size.width;
    // 减去两边 padding (16*2) 和间隔 (12)，让第二张卡片露出一部分引导滑动
    final safeScreenWidth = (screenWidth.isFinite && screenWidth > 0) ? screenWidth : 360.0;
    final availableWidth = math.max(0.0, safeScreenWidth - 32 - 12);
    final cardWidth = math.max(1.0, availableWidth * 0.85);

    return ListView.separated(
      scrollDirection: Axis.horizontal,
      itemCount: points.length,
      padding: const EdgeInsets.symmetric(horizontal: 4), // 微调 padding
      separatorBuilder: (_, __) => const SizedBox(width: 12),
      itemBuilder: (context, index) {
        final point = points[index];
        // 统一使用科技蓝/深紫色渐变，避免无依据的红绿正负面暗示
        final colors = [
          const Color(0xFF1E3A8A), // 深蓝
          const Color(0xFF1E293B), // 深灰蓝
        ];
        final iconColor = const Color(0xFF38BDF8); // 亮蓝
        final icon = Icons.lightbulb_outline; // 中性图标：观点/洞察

        return Container(
          width: cardWidth, // 使用计算后的宽度
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            gradient: LinearGradient(
              colors: colors,
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
            ),
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: Colors.white10),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(icon, color: iconColor, size: 20),
                  const SizedBox(width: 8),
                  Text(
                    '观点 ${index + 1}',
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Colors.white),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Expanded(
                child: Text(
                  point,
                  overflow: TextOverflow.fade,
                  style: TextStyle(color: Colors.grey[300], fontSize: 13, height: 1.4),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
