import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

/// 비로그인 상태에서 기질 알아보기를 누르면 보여주는 안내. 확인 시 로그인 화면으로 이동한다.
Future<void> showSajuLoginRequiredDialog(BuildContext context) async {
  final go = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      icon: const Icon(Icons.lock_outline),
      title: const Text('로그인 후 이용할 수 있어요'),
      content: const Text(
        '우리 아이 기질 알아보기는 카카오 로그인 후에 이용할 수 있어요.\n로그인하면 바로 아이 정보를 입력해 볼 수 있어요.',
        style: TextStyle(height: 1.5),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('취소')),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('확인')),
      ],
    ),
  );
  if (go == true && context.mounted) context.go('/auth/login');
}
