import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/constants.dart';
import '../../../core/user_profile_provider.dart';

/// 메인 상단 성향 노트 배너. 정식 출시 전에는 꺼 둔다 —
/// [AppConstants.sajuBannerEnabled]와 서버의 saju_enabled가 모두 true일 때만 보인다.
/// 문구에 효능·정확성 표현을 쓰지 않는다.
class SajuBanner extends ConsumerWidget {
  const SajuBanner({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!AppConstants.sajuBannerEnabled) return const SizedBox.shrink();
    final profile = ref.watch(userProfileProvider).valueOrNull;
    if (profile == null || profile['saju_enabled'] != true) return const SizedBox.shrink();
    final children = (profile['children'] as List?) ?? [];
    if (children.isEmpty) return const SizedBox.shrink();
    final activeId = profile['active_child_id'] as int?;
    final child = children.firstWhere((c) => (c as Map)['id'] == activeId, orElse: () => children.first) as Map;
    final cs = Theme.of(context).colorScheme;
    return Material(
      color: cs.primaryContainer,
      child: InkWell(
        onTap: () => context.push('/saju/${child['id']}/note'),
        child: SafeArea(
          bottom: false,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            child: Row(children: [
              Icon(Icons.auto_stories_outlined, size: 18, color: cs.primary),
              const SizedBox(width: 8),
              const Expanded(
                child: Text('새 기능 · 자녀 성향 노트를 만들어 보세요', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
              ),
              Icon(Icons.chevron_right, size: 18, color: cs.primary),
            ]),
          ),
        ),
      ),
    );
  }
}
