import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:intl/intl.dart';

import '../../../core/api_client.dart';
import '../../../core/board_search_app_bar.dart';
import '../../../core/child_switch_title.dart';
import '../../../core/constants.dart';
import '../../../core/kst_time.dart';
import '../../../core/notification_bell.dart';
import '../../../core/refresh_bus.dart';
import '../../../core/landing_variant.dart';
import '../../saju/saju_common.dart';
import '../../saju/widgets/saju_login_dialog.dart';
import 'post_list_widget.dart';

class RegionBoardScreen extends ConsumerStatefulWidget {
  const RegionBoardScreen({super.key});

  @override
  ConsumerState<RegionBoardScreen> createState() => _RegionBoardScreenState();
}

class _RegionBoardScreenState extends ConsumerState<RegionBoardScreen> {
  bool _loading = true;
  bool _isMember = false;
  bool _isLurker = false;
  String _region = '';
  List<Map<String, dynamic>> _previewPosts = [];
  Map<String, dynamic>? _popupNotice;
  int _previewTaps = 0;
  bool _searchActive = false;
  String _searchQuery = '';
  final _searchCtrl = TextEditingController();
  final _searchFocus = FocusNode();
  static const _tapLimit = 2;
  static const _prefKey = 'preview_taps_region';
  static const _seenNoticePref = 'seen_notice_id';
  static const _noticeSnoozeUntilPref = 'notice_snooze_until_ms';

  @override
  void initState() {
    super.initState();
    _init();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    _searchFocus.dispose();
    super.dispose();
  }

  void _openSearch() {
    setState(() => _searchActive = true);
    WidgetsBinding.instance.addPostFrameCallback((_) => _searchFocus.requestFocus());
  }

  void _closeSearch() {
    _searchCtrl.clear();
    setState(() { _searchActive = false; _searchQuery = ''; });
  }

  void _submitSearch() {
    setState(() => _searchQuery = _searchCtrl.text.trim());
  }

  Future<void> _loadNotices() async {
    // 게시판 상단 고정용 공지(지역별 학원가 안내 등)는 목록 조회 자체가
    // list_posts에서 서버가 알아서 붙여준다 — 여기서 부르는 /posts/popup은
    // 성격이 다른, 첫 진입 시 팝업 전용 콘텐츠(시스템 사용법·오픈 지역 현황).
    try {
      final dio = ref.read(dioProvider);
      final resp = await dio.get('/posts/popup');
      _popupNotice = resp.data == null ? null : Map<String, dynamic>.from(resp.data as Map);
    } catch (_) {}
  }

  Future<void> _maybeShowNoticePopup() async {
    final latest = _popupNotice;
    if (latest == null || !mounted) return;
    final latestId = latest['id'] as int? ?? 0;
    final prefs = await SharedPreferences.getInstance();

    final snoozeUntil = prefs.getInt(_noticeSnoozeUntilPref) ?? 0;
    if (DateTime.now().millisecondsSinceEpoch < snoozeUntil) return;

    final seenId = prefs.getInt(_seenNoticePref) ?? 0;
    if (latestId <= seenId) return;
    await prefs.setInt(_seenNoticePref, latestId);
    if (!mounted) return;
    await showDialog<void>(
      context: context,
      barrierDismissible: true,
      builder: (ctx) => AlertDialog(
        title: Row(children: [
          const Icon(Icons.campaign_outlined, color: Color(0xFF4A90D9)),
          const SizedBox(width: 8),
          Expanded(
            child: Text(latest['title'] as String? ?? '공지사항',
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
          ),
        ]),
        content: SingleChildScrollView(
          child: Text(latest['content'] as String? ?? '',
              style: const TextStyle(height: 1.6, fontSize: 14)),
        ),
        actions: [
          TextButton(
            onPressed: () async {
              final until = DateTime.now().add(const Duration(days: 7)).millisecondsSinceEpoch;
              await prefs.setInt(_noticeSnoozeUntilPref, until);
              if (ctx.mounted) Navigator.pop(ctx);
            },
            child: const Text('7일간 보지 않기'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('닫기'),
          ),
        ],
      ),
    );
  }

  Future<void> _init() async {
    final prefs = await SharedPreferences.getInstance();
    _previewTaps = prefs.getInt(_prefKey) ?? 0;

    await _loadNotices();

    try {
      final storage = ref.read(tokenStorageProvider);
      final token = await storage.read(AppConstants.tokenKey);
      if (token == null) {
        await _loadPreview();
        return;
      }
      final dio = ref.read(dioProvider);
      final resp = await dio.get('/auth/me');
      final profile = Map<String, dynamic>.from(resp.data as Map);
      final isMember = (profile['member_grade'] as String? ?? 'lurker') == 'member';
      final isAdmin = profile['is_admin'] as bool? ?? false;
      if (mounted) {
        setState(() {
          _isMember = isMember || isAdmin;
          _isLurker = !isMember && !isAdmin;
          _region = (profile['region'] as String?)?.isNotEmpty == true
              ? profile['region'] as String
              : '양천구';
          _loading = false;
        });
        if (_isMember) {
          WidgetsBinding.instance.addPostFrameCallback((_) => _maybeShowNoticePopup());
        }
      }
    } catch (_) {
      await _loadPreview();
    }
  }

  Future<void> _loadPreview() async {
    try {
      final dio = ref.read(dioProvider);
      final resp = await dio.get('/posts/preview', queryParameters: {'board_type': 'region'});
      final posts = (resp.data as List).map((e) => Map<String, dynamic>.from(e as Map)).toList();
      if (mounted) setState(() { _previewPosts = posts; _loading = false; });
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _onPreviewTap(int postId) async {
    if (_isLurker) {
      if (!mounted) return;
      context.go('/auth/pending');
      return;
    }
    _previewTaps++;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setInt(_prefKey, _previewTaps);
    if (!mounted) return;
    if (_previewTaps >= _tapLimit) {
      context.go('/auth/login');
    } else {
      context.push('/board/$postId');
    }
  }

  @override
  Widget build(BuildContext context) {
    // 지역 변경 등으로 프로필이 바뀐 뒤 이 화면으로 돌아오거나, 이미 선택된
    // 탭을 다시 탭했을 때 다시 불러온다.
    ref.listen<int>(boardRefreshSignal, (prev, next) {
      if (prev != null && prev != next) _init();
    });
    if (_loading) return const Scaffold(body: Center(child: CircularProgressIndicator()));

    if (_isMember) {
      return Scaffold(
        appBar: _searchActive
            ? BoardSearchAppBar(
                controller: _searchCtrl,
                focusNode: _searchFocus,
                hintText: '지역 게시판 검색',
                onSubmitted: _submitSearch,
                onClose: _closeSearch,
              )
            : AppBar(
                leading: const NotificationBellButton(),
                centerTitle: true,
                title: ChildSwitchTitle(
                  labelBuilder: (active) {
                    final region = (active?['region'] as String?)?.isNotEmpty == true
                        ? active!['region'] as String
                        : _region;
                    return region.isNotEmpty ? '$region 게시판' : '지역 게시판';
                  },
                ),
                actions: [
                  IconButton(icon: const Icon(Icons.search), onPressed: _openSearch),
                ],
              ),
        // 공지는 PostListWidget 안에서 게시글 목록 최상단에 이미 고정
        // 표시된다(📌공지 배지). 예전엔 여기 별도 배너 바까지 있어서 같은
        // 공지가 배너(접힌 줄+펼친 줄)와 피드 카드로 최대 3중 중복 노출됐다.
        body: PostListWidget(
          boardType: 'region',
          searchQuery: _searchQuery,
          hotAsPopular: true,
        ),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () => context.push('/board/write?board_type=region'),
          icon: const Icon(Icons.edit_outlined),
          label: const Text('글쓰기'),
        ),
      );
    }

    // lurker: 로그인은 됐으나 학부모 인증 미완료
    if (_isLurker) {
      return Scaffold(
        appBar: AppBar(
          leading: const NotificationBellButton(),
          centerTitle: true,
          title: const Text('지역 게시판', style: TextStyle(fontWeight: FontWeight.bold)),
        ),
        body: _LurkerGate(onVerify: () => context.go('/auth/pending')),
      );
    }

    // 비회원 미리보기
    return Scaffold(
      appBar: AppBar(
        leading: const NotificationBellButton(),
        centerTitle: true,
        title: const Text('지역 게시판', style: TextStyle(fontWeight: FontWeight.bold)),
        actions: [
          TextButton(
            onPressed: () => context.go('/auth/login'),
            child: const Text('로그인'),
          ),
        ],
      ),
      body: Column(
        children: [
          _SajuHero(onTap: _onSajuTap),
          Expanded(
            child: _PreviewBoard(
              posts: _previewPosts,
              boardLabel: '지역',
              onTap: _onPreviewTap,
              onJoin: () => context.go('/auth/login'),
            ),
          ),
        ],
      ),
    );
  }

  /// 로그인 전이면 안내 후 로그인 화면으로, 로그인 상태면 성향 탭으로.
  Future<void> _onSajuTap() async {
    final token = await ref.read(tokenStorageProvider).read(AppConstants.tokenKey);
    if (!mounted) return;
    if (token == null) {
      await showSajuLoginRequiredDialog(context);
    } else {
      context.go('/saju');
    }
  }
}

/// 로그인 전 메인 상단 히어로(두 겹 설계 바깥 겹). 기본은 기질 문구, `?v=myeongri` 유입이면 명리 문구.
/// 효능·정확성 표현 없음. 명리 고지 한 줄은 항상 보인다.
class _SajuHero extends StatelessWidget {
  final VoidCallback onTap;
  const _SajuHero({required this.onTap});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final myeongri = isMyeongriChannel;
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.fromLTRB(16, 12, 16, 4),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(16),
        gradient: LinearGradient(colors: [cs.primaryContainer, cs.primaryContainer.withOpacity(0.5)]),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Icon(Icons.auto_awesome, size: 18, color: cs.primary),
          const SizedBox(width: 6),
          Text('기질 맞춤 학원 찾기', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: cs.primary)),
        ]),
        const SizedBox(height: 8),
        Text(myeongri ? '사주 명리로 보는\n우리 아이 기질' : '우리 아이 기질에 맞는\n학원 찾기',
            style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, height: 1.3)),
        const SizedBox(height: 6),
        Text('아이 기질을 살펴보고, 학부모 후기에서 잘 맞을 수 있는 학원을 골라 드려요.',
            style: TextStyle(fontSize: 12.5, height: 1.5, color: Colors.grey.shade800)),
        const SizedBox(height: 4),
        Text('$temperamentMyeongriNotice.', style: TextStyle(fontSize: 11.5, height: 1.5, color: Colors.grey.shade700)),
        const SizedBox(height: 14),
        SizedBox(
          width: double.infinity,
          child: FilledButton.icon(
            onPressed: onTap,
            icon: const Icon(Icons.auto_awesome, size: 18),
            label: const Text('우리 아이 기질 알아보기', style: TextStyle(fontWeight: FontWeight.bold)),
            style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 13)),
          ),
        ),
      ]),
    );
  }
}

class _PreviewBoard extends StatelessWidget {
  final List<Map<String, dynamic>> posts;
  final String boardLabel;
  final Future<void> Function(int postId) onTap;
  final VoidCallback onJoin;

  const _PreviewBoard({
    required this.posts,
    required this.boardLabel,
    required this.onTap,
    required this.onJoin,
  });

  String _relativeTime(String? iso) {
    final kst = parseServerTimeToKst(iso);
    if (kst == null) return '';
    final nowKst = DateTime.now().toUtc().add(kstOffset);
    final diff = nowKst.difference(kst);
    if (diff.inMinutes < 1) return '방금';
    if (diff.inMinutes < 60) return '${diff.inMinutes}분';
    if (diff.inHours < 24) return '${diff.inHours}시간';
    return DateFormat('MM.dd').format(kst);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      children: [
        // 미리보기 배너
        Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          color: theme.colorScheme.primaryContainer.withOpacity(0.4),
          child: Row(children: [
            Icon(Icons.visibility_outlined, size: 16, color: theme.colorScheme.primary),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                '$boardLabel 게시판 인기글 미리보기 · 가입하면 모든 글을 볼 수 있어요',
                style: TextStyle(fontSize: 12, color: theme.colorScheme.primary, fontWeight: FontWeight.w500),
              ),
            ),
          ]),
        ),
        const Divider(height: 1),
        Expanded(
          child: posts.isEmpty
              ? Center(
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    Icon(Icons.article_outlined, size: 48, color: Colors.grey.shade300),
                    const SizedBox(height: 12),
                    Text('아직 게시글이 없어요', style: TextStyle(color: Colors.grey.shade500)),
                    const SizedBox(height: 20),
                    FilledButton.icon(
                      onPressed: onJoin,
                      icon: const Icon(Icons.person_add_outlined, size: 18),
                      label: const Text('가입하고 첫 글 쓰기'),
                    ),
                  ]),
                )
              : ListView.separated(
                  itemCount: posts.length + 1,
                  separatorBuilder: (_, __) => const Divider(height: 1),
                  itemBuilder: (ctx, i) {
                    if (i == posts.length) {
                      return _JoinCta(onJoin: onJoin);
                    }
                    final post = posts[i];
                    return InkWell(
                      onTap: () => onTap(post['id'] as int),
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(post['title'] as String? ?? '',
                                style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15),
                                maxLines: 2, overflow: TextOverflow.ellipsis),
                            const SizedBox(height: 8),
                            Row(children: [
                              Icon(Icons.favorite_outline, size: 13, color: Colors.grey[500]),
                              const SizedBox(width: 3),
                              Text('${post['like_count'] ?? 0}', style: TextStyle(fontSize: 12, color: Colors.grey[500])),
                              const SizedBox(width: 12),
                              Icon(Icons.remove_red_eye_outlined, size: 13, color: Colors.grey[500]),
                              const SizedBox(width: 3),
                              Text('${post['view_count'] ?? 0}', style: TextStyle(fontSize: 12, color: Colors.grey[500])),
                              const Spacer(),
                              Text(_relativeTime(post['created_at'] as String?),
                                  style: TextStyle(fontSize: 12, color: Colors.grey[500])),
                            ]),
                          ],
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }
}

class _JoinCta extends StatelessWidget {
  final VoidCallback onJoin;
  const _JoinCta({required this.onJoin});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      margin: const EdgeInsets.all(16),
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: theme.colorScheme.primaryContainer.withOpacity(0.3),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: theme.colorScheme.primary.withOpacity(0.2)),
      ),
      child: Column(
        children: [
          Icon(Icons.lock_open_outlined, size: 36, color: theme.colorScheme.primary),
          const SizedBox(height: 12),
          const Text('더 많은 글을 보려면 가입하세요',
              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
          const SizedBox(height: 6),
          Text('우리 지역 학부모들의 이야기를 확인해보세요',
              style: TextStyle(fontSize: 13, color: Colors.grey.shade600)),
          const SizedBox(height: 16),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: onJoin,
              style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
              child: const Text('카카오로 시작하기', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
            ),
          ),
        ],
      ),
    );
  }
}

// ── 로그인은 됐으나 학부모 인증 미완료 ────────────────────────────────

class _LurkerGate extends StatelessWidget {
  final VoidCallback onVerify;
  const _LurkerGate({required this.onVerify});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.verified_outlined, size: 72, color: theme.colorScheme.primary),
            const SizedBox(height: 24),
            const Text(
              '학부모 인증이 필요해요',
              style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 12),
            const Text(
              '지역 게시판은 학부모 인증 후 이용할 수 있어요.\n알림장·가정통신문 캡처로 간편하게 인증할 수 있습니다.',
              textAlign: TextAlign.center,
              style: TextStyle(color: Colors.grey, height: 1.6),
            ),
            const SizedBox(height: 32),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                onPressed: onVerify,
                icon: const Icon(Icons.upload_outlined),
                label: const Text('학부모 인증하기', style: TextStyle(fontSize: 15)),
                style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
