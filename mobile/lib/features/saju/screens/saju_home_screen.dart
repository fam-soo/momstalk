import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/api_client.dart';
import '../../../core/child_utils.dart';
import '../../../core/constants.dart';
import '../../../core/refresh_bus.dart';
import '../../../core/school_display.dart';
import '../../../core/user_profile_provider.dart';
import '../saju_common.dart';
import '../widgets/saju_login_dialog.dart';

/// 성향 탭 홈(바깥 겹, HANDOFF 0-0). 자녀(인증·미인증)별 기질 노트 상태를 보여주고, 자녀 추가(별칭) → 입력+동의로 이어 준다.
/// 비로그인으로 열리면 로그인 안내만 보여준다. 효능·정확성 표현을 쓰지 않는다.
class SajuHomeScreen extends ConsumerStatefulWidget {
  const SajuHomeScreen({super.key});

  @override
  ConsumerState<SajuHomeScreen> createState() => _SajuHomeScreenState();
}

class _SajuHomeScreenState extends ConsumerState<SajuHomeScreen> with AutomaticKeepAliveClientMixin {
  bool _loading = true;
  bool _guest = false;
  String? _error;
  List<Map<String, dynamic>> _children = [];
  final Map<int, bool> _hasNote = {};
  bool _isMember = false;

  static const _maxChildren = 5;

  @override
  bool get wantKeepAlive => true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() { _loading = true; _error = null; });
    try {
      final token = await ref.read(tokenStorageProvider).read(AppConstants.tokenKey);
      if (token == null) {
        if (mounted) setState(() { _guest = true; _loading = false; });
        return;
      }
      final dio = ref.read(dioProvider);
      final me = Map<String, dynamic>.from((await dio.get('/auth/me')).data as Map);
      final children = [
        for (final c in (me['children'] as List? ?? [])) Map<String, dynamic>.from(c as Map),
      ];
      final grade = me['member_grade'] as String? ?? 'lurker';
      final isMember = grade == 'member' || (me['is_admin'] as bool? ?? false);
      final notes = <int, bool>{};
      await Future.wait(children.map((c) async {
        final id = c['id'] as int;
        try {
          await dio.get('/saju/children/$id/profile');
          notes[id] = true;
        } on DioException catch (e) {
          if (e.response?.statusCode == 404) {
            notes[id] = false;
          } else {
            rethrow;
          }
        }
      }));
      if (!mounted) return;
      setState(() {
        _guest = false;
        _children = children;
        _hasNote..clear()..addAll(notes);
        _isMember = isMember;
        _loading = false;
      });
    } catch (e) {
      if (mounted) setState(() { _error = sajuErrorMessage(e, fallback: '불러오지 못했어요. 잠시 후 다시 시도해 주세요.'); _loading = false; });
    }
  }

  Future<void> _openChild(Map<String, dynamic> c) async {
    final id = c['id'] as int;
    await context.push(_hasNote[id] == true ? '/saju/$id/note' : '/saju/$id/register');
    if (mounted) {
      ref.invalidate(userProfileProvider);
      _load();
    }
  }

  /// 별칭만 먼저 받고, 생년월일시 입력 화면에서 '만들기'를 누를 때 자녀가 실제로 등록된다.
  Future<void> _addChild() async {
    final nickname = await showDialog<String>(
      context: context,
      builder: (_) => const _NicknameDialog(),
    );
    if (nickname == null || !mounted) return;
    await context.push('/saju/new/register?nickname=${Uri.encodeQueryComponent(nickname)}');
    if (mounted) {
      ref.invalidate(userProfileProvider);
      bumpBoardRefresh(ref);
      _load();
    }
  }

  String _label(Map<String, dynamic> c) {
    final nick = childNickname(c);
    if (nick != null) return nick;
    if (!isChildVerified(c)) return unverifiedChildLabel(c);
    if (c['school_type'] == 'preschool') {
      final region = c['region'] as String?;
      return (region != null && region.isNotEmpty) ? '$region · 미취학' : '미취학';
    }
    final school = shortSchoolName(c['school_name'] as String?);
    final grade = c['grade'] as int?;
    return grade != null ? '$school $grade학년' : school;
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    ref.listen<int>(boardRefreshSignal, (prev, next) {
      if (prev != null && prev != next) _load();
    });
    return Scaffold(
      appBar: AppBar(
        centerTitle: true,
        title: const Text('기질 맞춤 학원 찾기'),
        actions: [
          if (!_guest) IconButton(icon: const Icon(Icons.refresh), onPressed: _loading ? null : _load),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _guest
              ? _buildGuest()
              : _error != null
                  ? _buildError()
                  : _buildBody(),
    );
  }

  Widget _buildError() => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Icon(Icons.error_outline, size: 40, color: Colors.grey.shade400),
            const SizedBox(height: 12),
            Text(_error!, textAlign: TextAlign.center, style: TextStyle(color: Colors.grey.shade600)),
            const SizedBox(height: 16),
            OutlinedButton(onPressed: _load, child: const Text('다시 시도')),
          ]),
        ),
      );

  Widget _buildGuest() => ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const _FlowCard(),
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: () => showSajuLoginRequiredDialog(context),
            icon: const Icon(Icons.auto_awesome),
            label: const Text('우리 아이 기질 알아보기', style: TextStyle(fontWeight: FontWeight.bold)),
            style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
          ),
          const SizedBox(height: 10),
          Center(child: Text('로그인 후 이용할 수 있어요', style: TextStyle(fontSize: 12, color: Colors.grey.shade600))),
        ],
      );

  Widget _buildBody() {
    final cs = Theme.of(context).colorScheme;
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const _FlowCard(),
          const SizedBox(height: 16),
          const Text('우리 아이', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          if (_children.isEmpty)
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: Colors.grey.shade300),
              ),
              child: Column(children: [
                const Text('아직 등록된 자녀가 없어요.\n별칭과 생년월일만 입력하면 바로 시작할 수 있어요.',
                    textAlign: TextAlign.center, style: TextStyle(fontSize: 13, height: 1.5)),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: _addChild,
                  icon: const Icon(Icons.add),
                  label: const Text('자녀 추가하고 시작하기'),
                ),
              ]),
            )
          else ...[
            for (final c in _children) _childCard(c, cs),
            if (_children.length < _maxChildren)
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  onPressed: _addChild,
                  icon: const Icon(Icons.add, size: 18),
                  label: const Text('자녀 추가'),
                ),
              ),
          ],
          const SizedBox(height: 12),
          FilledButton.tonalIcon(
            onPressed: () => context.push('/academy/recommend'),
            icon: const Icon(Icons.storefront_outlined),
            label: const Text('학원 추천 설문 시작하기'),
            style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
          ),
          if (!_isMember) ...[
            const SizedBox(height: 16),
            InkWell(
              onTap: () => context.push('/auth/pending'),
              borderRadius: BorderRadius.circular(8),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Row(children: [
                  Icon(Icons.verified_outlined, size: 18, color: cs.primary),
                  const SizedBox(width: 8),
                  const Expanded(
                    child: Text('게시판을 쓰려면 알림장 인증이 필요해요', style: TextStyle(fontSize: 13)),
                  ),
                  Icon(Icons.chevron_right, size: 18, color: Colors.grey.shade500),
                ]),
              ),
            ),
          ],
          const SizedBox(height: 16),
          Text(sajuDisclaimerFallback, style: TextStyle(fontSize: 11, height: 1.5, color: Colors.grey.shade600)),
        ],
      ),
    );
  }

  Widget _childCard(Map<String, dynamic> c, ColorScheme cs) {
    final id = c['id'] as int;
    final verified = isChildVerified(c);
    final has = _hasNote[id] == true;
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: Colors.grey.shade300),
      ),
      child: ListTile(
        onTap: () => _openChild(c),
        leading: Icon(Icons.child_care, color: cs.primary),
        title: Row(children: [
          Flexible(child: Text(_label(c), style: const TextStyle(fontWeight: FontWeight.w600))),
          if (!verified) ...[
            const SizedBox(width: 6),
            _Badge(text: '인증 전', color: Colors.orange.shade700),
          ],
        ]),
        subtitle: Text(has ? '기질 노트 있음' : '기질 노트 없음', style: const TextStyle(fontSize: 12)),
        trailing: Row(mainAxisSize: MainAxisSize.min, children: [
          Text(has ? '노트 보기' : '만들기', style: TextStyle(fontSize: 12, color: cs.primary, fontWeight: FontWeight.w600)),
          Icon(Icons.chevron_right, color: cs.primary),
        ]),
      ),
    );
  }
}

class _Badge extends StatelessWidget {
  final String text;
  final Color color;
  const _Badge({required this.text, required this.color});

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
        decoration: BoxDecoration(color: color.withOpacity(0.12), borderRadius: BorderRadius.circular(4)),
        child: Text(text, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: color)),
      );
}

/// 상단 흐름 안내: 기질 알아보기 → 학원 추천 설문.
class _FlowCard extends StatelessWidget {
  const _FlowCard();

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    Widget step(String n, String title, String desc) => Expanded(
          child: Column(children: [
            CircleAvatar(
              radius: 13,
              backgroundColor: cs.primary,
              child: Text(n, style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.bold)),
            ),
            const SizedBox(height: 6),
            Text(title, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold)),
            const SizedBox(height: 2),
            Text(desc, textAlign: TextAlign.center, style: TextStyle(fontSize: 11, height: 1.4, color: Colors.grey.shade700)),
          ]),
        );
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(color: cs.primaryContainer.withOpacity(0.5), borderRadius: BorderRadius.circular(14)),
      child: Column(children: [
        const Text('우리 아이 기질에 맞는 학원 찾기', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        Text('아이 기질을 참고해 학원 후기에서 골라 드려요', style: TextStyle(fontSize: 12, color: Colors.grey.shade700)),
        const SizedBox(height: 14),
        Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          step('1', '우리 아이 기질', '태어난 날·시간으로\n기질 살펴보기'),
          Padding(padding: const EdgeInsets.only(top: 4), child: Icon(Icons.arrow_forward, size: 16, color: cs.primary)),
          step('2', '학원 추천 설문', '기질 힌트를 참고해\n학원 추천받기'),
        ]),
      ]),
    );
  }
}

/// 별칭 입력(1~10자). 확인 시 trim된 별칭을 pop.
class _NicknameDialog extends StatefulWidget {
  const _NicknameDialog();

  @override
  State<_NicknameDialog> createState() => _NicknameDialogState();
}

class _NicknameDialogState extends State<_NicknameDialog> {
  final _ctrl = TextEditingController();

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final ok = _ctrl.text.trim().isNotEmpty;
    return AlertDialog(
      title: const Text('자녀 별칭'),
      content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('실명 대신 부르는 이름(별칭)만 입력해 주세요.', style: TextStyle(fontSize: 12, color: Colors.grey.shade600)),
        const SizedBox(height: 12),
        TextField(
          controller: _ctrl,
          autofocus: true,
          maxLength: 10,
          decoration: const InputDecoration(hintText: '예: 첫째, 하늘이', border: OutlineInputBorder()),
          onChanged: (_) => setState(() {}),
          onSubmitted: (_) {
            if (ok) Navigator.pop(context, _ctrl.text.trim());
          },
        ),
      ]),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('취소')),
        FilledButton(
          onPressed: ok ? () => Navigator.pop(context, _ctrl.text.trim()) : null,
          child: const Text('다음'),
        ),
      ],
    );
  }
}
