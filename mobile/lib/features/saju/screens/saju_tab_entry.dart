import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/api_client.dart';
import '../../../core/child_utils.dart';
import '../../../core/constants.dart';
import '../../../core/user_profile_provider.dart';
import '../../board/screens/hot_board_screen.dart';
import 'saju_home_screen.dart';

/// 하단 3번 탭 진입점. isSajuTab 판정(로그인+saju_enabled=false만 인기, 그 외 사주 홈).
/// 비로그인으로 /saju를 열면 사주 홈이 로그인 안내 상태로 보인다.
class SajuTabEntry extends ConsumerWidget {
  const SajuTabEntry({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final profileAsync = ref.watch(userProfileProvider);
    return profileAsync.when(
      data: (p) => isSajuTab(p) ? const SajuHomeScreen() : const HotBoardScreen(),
      loading: () => const Scaffold(body: Center(child: CircularProgressIndicator())),
      error: (_, __) => const _GuestOrHot(),
    );
  }
}

/// /auth/me 실패 시: 토큰이 없으면 비로그인 안내, 있으면(네트워크 오류 등) 기존 인기 탭.
class _GuestOrHot extends ConsumerWidget {
  const _GuestOrHot();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return FutureBuilder<String?>(
      future: ref.read(tokenStorageProvider).read(AppConstants.tokenKey),
      builder: (ctx, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Scaffold(body: Center(child: CircularProgressIndicator()));
        }
        return snap.data == null ? const SajuHomeScreen() : const HotBoardScreen();
      },
    );
  }
}
