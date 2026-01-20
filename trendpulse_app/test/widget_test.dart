import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trendpulse_app/src/app.dart';

void main() {
  testWidgets('TrendPulse app smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(const ProviderScope(child: TrendPulseApp()));
    expect(find.text('TrendPulse'), findsOneWidget);
  });
}
