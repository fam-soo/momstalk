import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

/// 성향 노트 소개 — 아직 노트가 없는 자녀에게 보여주는 첫 화면.
class SajuIntroScreen extends StatelessWidget {
  final int childId;
  const SajuIntroScreen({super.key, required this.childId});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    const bullets = [
      '아이의 강점과 잘 맞는 학습 방식을 정리해요',
      '학원 추천 설문에는 참고 힌트로만 보여드려요',
      '생년월일과 태어난 시각은 계산 후 바로 지워요',
    ];
    return Scaffold(
      appBar: AppBar(title: const Text('성향 노트')),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Center(
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      for (final p in const [('시', '時'), ('일', '日'), ('월', '月'), ('년', '年')])
                        Container(
                          width: 62,
                          margin: const EdgeInsets.symmetric(horizontal: 5),
                          padding: const EdgeInsets.symmetric(vertical: 12),
                          decoration: BoxDecoration(
                            color: p.$1 == '일' ? cs.primaryContainer : Colors.white,
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                              color: p.$1 == '일' ? cs.primary : Colors.grey.shade300,
                              width: p.$1 == '일' ? 2 : 1,
                            ),
                          ),
                          child: Column(children: [
                            Text(p.$1, style: TextStyle(fontSize: 11, color: Colors.grey.shade600)),
                            const SizedBox(height: 4),
                            Text(p.$2, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
                          ]),
                        ),
                    ],
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                decoration: BoxDecoration(color: cs.primaryContainer, borderRadius: BorderRadius.circular(6)),
                child: Text('성향 노트', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: cs.primary)),
              ),
              const SizedBox(height: 10),
              const Text('생년월일로 아이의 학습 성향을 살펴보고, 학원 추천에 참고해 보세요.',
                  style: TextStyle(fontSize: 18, height: 1.45, fontWeight: FontWeight.w600)),
              const SizedBox(height: 14),
              for (final b in bullets)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('· ', style: TextStyle(color: cs.primary, fontWeight: FontWeight.bold)),
                    Expanded(child: Text(b, style: const TextStyle(fontSize: 14, height: 1.5))),
                  ]),
                ),
              const SizedBox(height: 12),
              SizedBox(
                width: double.infinity,
                height: 50,
                child: FilledButton(
                  onPressed: () => context.pushReplacement('/saju/$childId/register'),
                  child: const Text('성향 노트 만들기', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                ),
              ),
              const SizedBox(height: 10),
              Center(
                child: Text('간단한 규칙으로 계산한 사주 기반 참고용 콘텐츠이며 과학적으로 검증되지 않았어요.',
                    style: TextStyle(fontSize: 12, color: Colors.grey.shade600)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
