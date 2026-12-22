import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../saju_common.dart';

/// 성향 노트 소개 — 아직 노트가 없는 자녀에게 보여주는 첫 화면.
class SajuIntroScreen extends StatelessWidget {
  final int childId;
  const SajuIntroScreen({super.key, required this.childId});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    const bullets = [
      '아이의 기질과 잘 맞는 학습 방식을 정리해요',
      '학원 추천 설문에는 참고 힌트로만 보여드려요',
      '생년월일과 태어난 시각은 계산 후 바로 지워요',
    ];
    return Scaffold(
      appBar: AppBar(title: const Text('우리 아이 기질')),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Center(
                  child: Icon(Icons.psychology_alt_outlined, size: 96, color: cs.primary),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                decoration: BoxDecoration(color: cs.primaryContainer, borderRadius: BorderRadius.circular(6)),
                child: Text('우리 아이 기질', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: cs.primary)),
              ),
              const SizedBox(height: 10),
              const Text('우리 아이 기질을 살펴보고, 기질에 맞는 학원을 찾아보세요.',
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
                  child: const Text('우리 아이 기질 알아보기', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                ),
              ),
              const SizedBox(height: 10),
              Center(
                child: Text('$temperamentMyeongriNotice. 과학적으로 검증되지 않았어요.',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 12, color: Colors.grey.shade600)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
