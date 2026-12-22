import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/api_client.dart';
import '../../../core/refresh_bus.dart';
import '../saju_common.dart';

/// 기질 노트 결과(두 겹 설계, HANDOFF 0-0).
/// 바깥 겹: 기질·학습 방식·진로 참고(가능성 표현). 안쪽 겹: '사주 명리 관점으로 자세히 보기'를 눌렀을 때만
/// 명식 4기둥·오행·십성 이름·근거를 보여 주고, 펼친 상태는 기기에 기억한다.
/// 등록 직후에는 [initialProfile]로 바로 그리고, 아니면 GET으로 조회한다(없으면 소개 화면으로).
class SajuNoteScreen extends ConsumerStatefulWidget {
  final int childId;
  final Map<String, dynamic>? initialProfile;
  const SajuNoteScreen({super.key, required this.childId, this.initialProfile});

  @override
  ConsumerState<SajuNoteScreen> createState() => _SajuNoteScreenState();
}

class _SajuNoteScreenState extends ConsumerState<SajuNoteScreen> {
  Map<String, dynamic>? _profile;
  bool _loading = true;
  String? _error;
  bool _deleting = false;
  bool _detailLoading = false;
  bool _myeongriOpen = false;

  static const _elementColors = {
    '목': Color(0xFF3F8F5B), '화': Color(0xFFCC4B5C), '토': Color(0xFFB8862E),
    '금': Color(0xFF8A94A6), '수': Color(0xFF2F5F9E),
  };
  static const _stemElement = {
    '甲': '목', '乙': '목', '丙': '화', '丁': '화', '戊': '토', '己': '토',
    '庚': '금', '辛': '금', '壬': '수', '癸': '수',
  };
  static const _hintLabels = {
    'management_need': '관리 방식',
    'desired_style': '선호 분위기',
    'goals': '이번 목표',
  };

  @override
  void initState() {
    super.initState();
    _loadMyeongriPref();
    if (widget.initialProfile != null) {
      _profile = widget.initialProfile;
      _loading = false;
    } else {
      _load();
    }
  }

  Future<void> _loadMyeongriPref() async {
    final prefs = await SharedPreferences.getInstance();
    final open = prefs.getBool(myeongriExpandedPrefKey) ?? false;
    if (mounted && open != _myeongriOpen) setState(() => _myeongriOpen = open);
  }

  Future<void> _toggleMyeongri() async {
    final open = !_myeongriOpen;
    setState(() => _myeongriOpen = open);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(myeongriExpandedPrefKey, open);
  }

  /// 규칙표 문장은 '~하는 편'으로 끝난다. 바깥 겹에서는 단정하지 않도록 '~편일 수 있어요'로 보여 준다.
  static String _possibly(String text) => text.endsWith('편') ? '$text일 수 있어요' : text;

  Future<void> _load() async {
    setState(() { _loading = true; _error = null; });
    try {
      final resp = await ref.read(dioProvider).get('/saju/children/${widget.childId}/profile');
      if (!mounted) return;
      setState(() { _profile = Map<String, dynamic>.from(resp.data as Map); _loading = false; });
    } on DioException catch (e) {
      if (!mounted) return;
      if (e.response?.statusCode == 404) {
        // 노트가 아직 없으면(자녀가 없는 경우 포함) 소개 화면에서 시작한다.
        context.pushReplacement('/saju/${widget.childId}/intro');
        return;
      }
      setState(() { _error = sajuErrorMessage(e, fallback: '기질 노트를 불러오지 못했어요.'); _loading = false; });
    } catch (e) {
      if (mounted) setState(() { _error = '기질 노트를 불러오지 못했어요.'; _loading = false; });
    }
  }

  /// AI 해설 열기: 국외 이전 별도 동의(법률 검토 Q3) → 서버가 해금 조건 확인 후 생성·저장.
  Future<void> _openDetail() async {
    final agreed = await showDialog<bool>(context: context, builder: (_) => const _DetailConsentDialog());
    if (agreed != true || !mounted) return;
    setState(() => _detailLoading = true);
    try {
      final resp = await ref.read(dioProvider).post(
        '/saju/children/${widget.childId}/note/detail',
        data: {'agree_overseas_transfer': true},
      );
      if (!mounted) return;
      setState(() { _profile = Map<String, dynamic>.from(resp.data as Map); _detailLoading = false; });
    } catch (e) {
      if (!mounted) return;
      setState(() => _detailLoading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(sajuErrorMessage(e, fallback: 'AI 해설을 열지 못했어요. 잠시 후 다시 시도해 주세요.'))),
      );
    }
  }

  Widget _detailCard(Map<String, dynamic> p) {
    final cs = Theme.of(context).colorScheme;
    final text = p['detail_text'] as String?;
    final canUnlock = p['can_unlock_detail'] == true;
    final label = Row(children: [
      Icon(Icons.auto_awesome, size: 16, color: cs.primary),
      const SizedBox(width: 6),
      Text('AI 해설', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: cs.primary)),
    ]);
    if (text != null && text.isNotEmpty) {
      return _plainCard(Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        label,
        const SizedBox(height: 4),
        // AI 생성물 표시(법률 검토 Q6): 해설 영역 상단에 고정
        Text('AI가 작성한 참고용 해설이에요', style: TextStyle(fontSize: 11, color: Colors.grey.shade600)),
        const SizedBox(height: 10),
        Text(text, style: const TextStyle(fontSize: 14, height: 1.65)),
        const SizedBox(height: 8),
        _FeedbackBar(key: ValueKey('detail-${widget.childId}'), childId: widget.childId, target: 'detail', question: 'AI 해설이 도움이 됐나요?'),
      ]));
    }
    return _plainCard(Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      label,
      const SizedBox(height: 6),
      Text(
        canUnlock
            ? '학원 후기를 써 주셔서 AI 해설을 열 수 있어요. 기질을 조금 더 풀어서 설명해 드려요.'
            : '학원 후기를 1건(50자 이상) 쓰면 자녀 1명의 AI 해설을 열 수 있어요. 좋은 후기·아쉬운 후기 모두 같아요.',
        style: const TextStyle(fontSize: 13, height: 1.55),
      ),
      const SizedBox(height: 10),
      SizedBox(
        width: double.infinity,
        child: canUnlock
            ? FilledButton(
                onPressed: _detailLoading ? null : _openDetail,
                child: _detailLoading
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Text('AI 해설 열기'),
              )
            : OutlinedButton(
                onPressed: () => context.go('/academy'),
                child: const Text('학원 후기 쓰러 가기'),
              ),
      ),
    ]));
  }

  Future<void> _delete() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('기질 노트 삭제'),
        content: const Text('삭제하면 이 자녀의 기질 노트(사주 명식 계산 결과 포함)와 동의 기록이 함께 지워지고, 동의가 철회돼요. 다시 보려면 처음부터 다시 만들어야 해요.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('취소')),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: Colors.red),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('삭제'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => _deleting = true);
    try {
      await ref.read(dioProvider).delete('/saju/children/${widget.childId}/profile');
      bumpBoardRefresh(ref); // 학원 추천 설문 힌트 등 다른 화면도 다시 불러오게
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('기질 노트를 삭제했어요.')));
      context.pop();
    } catch (e) {
      if (mounted) {
        setState(() => _deleting = false);
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(sajuErrorMessage(e, fallback: '삭제하지 못했어요.'))));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('우리 아이 기질')),
      body: SafeArea(
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null
                ? Center(
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Text(_error!),
                      const SizedBox(height: 12),
                      OutlinedButton(onPressed: _load, child: const Text('다시 시도')),
                    ]),
                  )
                : _buildBody(_profile!),
      ),
    );
  }

  Widget _buildBody(Map<String, dynamic> p) {
    final traits = (p['traits'] as List? ?? []).map((t) => Map<String, dynamic>.from(t as Map)).toList();
    final hints = (p['survey_hints'] as List? ?? []).map((t) => Map<String, dynamic>.from(t as Map)).toList();
    final career = (p['career'] as List? ?? []).map((t) => Map<String, dynamic>.from(t as Map)).toList();
    final message = p['message'] as String?;
    final disclaimer = (p['disclaimer'] as String?) ?? sajuDisclaimerFallback;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Text('우리 아이 기질', style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        // 명리 고지 한 줄(숨기지 않음)
        Text('$temperamentMyeongriNotice.', style: TextStyle(fontSize: 13, color: Colors.grey.shade700)),
        const SizedBox(height: 16),
        if (traits.isEmpty)
          _plainCard(Text(message ?? '이번에는 뚜렷한 기질을 정하지 못했어요.', style: const TextStyle(fontSize: 14, height: 1.55)))
        else ...[
          for (var i = 0; i < traits.length; i++) _traitCard(i, traits[i]),
          if (message != null && message.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Text(message, style: TextStyle(fontSize: 13, height: 1.5, color: Colors.grey.shade700)),
            ),
        ],
        if (traits.isNotEmpty) ...[
          const SizedBox(height: 4),
          _detailCard(p),
        ],
        if (career.isNotEmpty) ...[
          const SizedBox(height: 16),
          const Text('진로 참고', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
          const SizedBox(height: 4),
          // 고지는 접지 않고 항상 표시
          Text((p['career_notice'] as String?) ?? '전통 명리 해석과 자체 기준으로 만든 참고 예시예요. 아이의 흥미와 대화로 정해 주세요.',
              style: TextStyle(fontSize: 12, height: 1.55, color: Colors.grey.shade700)),
          const SizedBox(height: 10),
          for (final c in career) _careerCard(c),
        ],
        if (hints.isNotEmpty) ...[
          const SizedBox(height: 16),
          _hintCard(hints),
        ],
        if (traits.isNotEmpty) ...[
          const SizedBox(height: 16),
          _plainCard(_FeedbackBar(key: ValueKey('note-${widget.childId}'), childId: widget.childId, target: 'note', question: '이 기질 노트가 도움이 됐나요?')),
        ],
        const SizedBox(height: 20),
        _myeongriSection(p, traits),
        const SizedBox(height: 20),
        // 고지는 항상 표시(접지 않음)
        Text(disclaimer, style: TextStyle(fontSize: 12, height: 1.6, color: Colors.grey.shade700)),
        const SizedBox(height: 6),
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton(
            onPressed: _deleting ? null : _delete,
            style: TextButton.styleFrom(foregroundColor: Colors.grey.shade700, padding: EdgeInsets.zero, minimumSize: const Size(0, 44)),
            child: Text(_deleting ? '삭제 중…' : '기질 노트 삭제 (동의 철회)',
                style: const TextStyle(fontSize: 13, decoration: TextDecoration.underline)),
          ),
        ),
      ],
    );
  }

  /// 안쪽 겹: 원하는 부모만 펼쳐 보는 명리 상세(명식·오행·십성·근거).
  Widget _myeongriSection(Map<String, dynamic> p, List<Map<String, dynamic>> traits) {
    final cs = Theme.of(context).colorScheme;
    final career = (p['career'] as List? ?? []).map((t) => Map<String, dynamic>.from(t as Map)).toList();
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      OutlinedButton.icon(
        onPressed: _toggleMyeongri,
        icon: Icon(_myeongriOpen ? Icons.expand_less : Icons.expand_more),
        label: Text(_myeongriOpen ? '사주 명리 관점 접기' : '사주 명리 관점으로 자세히 보기'),
        style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(46)),
      ),
      if (_myeongriOpen) ...[
        const SizedBox(height: 12),
        _pillarsCard(p),
        if (traits.isNotEmpty) ...[
          const SizedBox(height: 12),
          _plainCard(Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('기질을 이렇게 풀었어요', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
            const SizedBox(height: 10),
            for (final t in traits)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('${t['role'] == 'primary' ? '주된 기질' : '보조 기질'} · ${t['plain_name'] ?? ''}(${t['ten_god'] ?? ''})',
                      style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: cs.primary)),
                  const SizedBox(height: 4),
                  Text('${t['evidence'] ?? ''}', style: const TextStyle(fontSize: 13, height: 1.55)),
                ]),
              ),
          ])),
        ],
        if (career.isNotEmpty) ...[
          const SizedBox(height: 12),
          _plainCard(Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('진로 참고의 근거', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            for (final c in career)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Text('${c['role'] == 'primary' ? '주된 기질' : '보조 기질'} · ${c['evidence_type'] ?? ''}',
                    style: TextStyle(fontSize: 12, height: 1.5, color: Colors.grey.shade700)),
              ),
          ])),
        ],
      ],
    ]);
  }

  Widget _plainCard(Widget child) => Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: Colors.grey.shade300),
        ),
        child: child,
      );

  Widget _pillarsCard(Map<String, dynamic> p) {
    final cs = Theme.of(context).colorScheme;
    final pillars = Map<String, dynamic>.from(p['pillars'] as Map? ?? {});
    final day = pillars['day'] as String?;
    final dayStem = (day != null && day.isNotEmpty) ? day[0] : null;
    final dayElem = _stemElement[dayStem];
    final cells = [('시', 'hour'), ('일', 'day'), ('월', 'month'), ('년', 'year')];
    final elements = Map<String, dynamic>.from(p['five_elements'] as Map? ?? {});
    final total = elements.values.fold<int>(0, (a, b) => a + (b as int));
    final candidates = (p['year_month_candidates'] as List? ?? []);
    return _plainCard(Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
        const Text('사주 네 기둥', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
        if (dayStem != null)
          Text('일간(나) $dayStem${dayElem != null ? ' · $dayElem' : ''}', style: TextStyle(fontSize: 12, color: Colors.grey.shade700)),
      ]),
      const SizedBox(height: 14),
      Row(children: [
        for (final c in cells)
          Expanded(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 4),
              child: Column(children: [
                Text(c.$1, style: TextStyle(fontSize: 12, color: Colors.grey.shade700)),
                const SizedBox(height: 6),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  decoration: BoxDecoration(
                    color: c.$2 == 'day' ? cs.primaryContainer : const Color(0xFFFAFBFD),
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: c.$2 == 'day' ? cs.primary : Colors.grey.shade300, width: c.$2 == 'day' ? 2 : 1),
                  ),
                  child: Column(children: _pillarChars(pillars[c.$2] as String?)),
                ),
              ]),
            ),
          ),
      ]),
      if (p['month_undetermined'] == true) ...[
        const SizedBox(height: 10),
        Text(
          candidates.isEmpty
              ? '태어난 시각에 따라 달라질 수 있어 월주를 정하지 못했어요.'
              : '태어난 시각에 따라 달라질 수 있어 월주를 정하지 못했어요. 후보: ${candidates.map((c) => (c as List).join(' ')).join(' / ')}',
          style: TextStyle(fontSize: 12, height: 1.5, color: Colors.grey.shade700),
        ),
      ],
      if (total > 0) ...[
        const SizedBox(height: 16),
        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          const Text('오행 분포', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
          Text('지지는 본기 기준 표시', style: TextStyle(fontSize: 11, color: Colors.grey.shade700)),
        ]),
        const SizedBox(height: 8),
        ClipRRect(
          borderRadius: BorderRadius.circular(6),
          child: SizedBox(
            height: 12,
            child: Row(children: [
              for (final e in '목화토금수'.split(''))
                if (((elements[e] as int?) ?? 0) > 0)
                  Expanded(flex: elements[e] as int, child: Container(color: _elementColors[e])),
            ]),
          ),
        ),
        const SizedBox(height: 8),
        Wrap(spacing: 14, runSpacing: 4, children: [
          for (final e in '목화토금수'.split(''))
            Row(mainAxisSize: MainAxisSize.min, children: [
              Container(width: 9, height: 9, decoration: BoxDecoration(color: _elementColors[e], borderRadius: BorderRadius.circular(2))),
              const SizedBox(width: 5),
              Text('$e ${elements[e] ?? 0}', style: const TextStyle(fontSize: 12)),
            ]),
        ]),
      ],
    ]));
  }

  List<Widget> _pillarChars(String? pillar) {
    final s = (pillar == null || pillar.length < 2) ? '?' '?' : pillar;
    return [
      Text(s[0], style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold, height: 1.2)),
      Text(s[1], style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold, height: 1.2)),
    ];
  }

  Widget _traitCard(int i, Map<String, dynamic> t) {
    final cs = Theme.of(context).colorScheme;
    final primary = t['role'] == 'primary';
    final fields = (t['fields'] as List? ?? []).map((e) => e.toString()).toList();
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: _plainCard(Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
            decoration: BoxDecoration(color: primary ? cs.primary : cs.primaryContainer, borderRadius: BorderRadius.circular(6)),
            child: Text(primary ? '주된 기질' : '보조 기질',
                style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: primary ? cs.onPrimary : cs.primary)),
          ),
        ]),
        const SizedBox(height: 12),
        Text(_possibly('${t['text'] ?? ''}'), style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold, height: 1.45)),
        const SizedBox(height: 12),
        Text('잘 맞는 학습 방식', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Colors.grey.shade700)),
        const SizedBox(height: 4),
        Text('${t['method'] ?? ''}', style: const TextStyle(fontSize: 14, height: 1.5)),
        if (fields.isNotEmpty) ...[
          const SizedBox(height: 12),
          Text('참고 분야', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Colors.grey.shade700)),
          const SizedBox(height: 6),
          Wrap(spacing: 6, runSpacing: 6, children: [
            for (final f in fields)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(borderRadius: BorderRadius.circular(8), border: Border.all(color: Colors.grey.shade400)),
                child: Text(f, style: const TextStyle(fontSize: 12)),
              ),
          ]),
        ],
      ])),
    );
  }

  Widget _chipWrap(List<String> items) => Wrap(spacing: 6, runSpacing: 6, children: [
        for (final f in items)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(borderRadius: BorderRadius.circular(8), border: Border.all(color: Colors.grey.shade400)),
            child: Text(f, style: const TextStyle(fontSize: 12)),
          ),
      ]);

  Widget _careerCard(Map<String, dynamic> c) {
    final jobs = (c['job_groups'] as List? ?? []).map((e) => e.toString()).toList();
    final subjects = (c['subjects'] as List? ?? []).map((e) => e.toString()).toList();
    final ls = Map<String, dynamic>.from(c['learning_style'] as Map? ?? {});
    final label = TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Colors.grey.shade700);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: _plainCard(Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(c['role'] == 'primary' ? '주된 기질' : '보조 기질',
            style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
        const SizedBox(height: 12),
        Text('관심을 가져볼 만한 직업군', style: label),
        const SizedBox(height: 6),
        _chipWrap(jobs),
        const SizedBox(height: 12),
        Text('흥미를 보일 수 있는 과목', style: label),
        const SizedBox(height: 6),
        _chipWrap(subjects),
        const SizedBox(height: 12),
        Text('편하게 느낄 수 있는 학습 방식', style: label),
        const SizedBox(height: 4),
        Text('${ls['label'] ?? ''}', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
        const SizedBox(height: 2),
        Text('${ls['text'] ?? ''}', style: const TextStyle(fontSize: 13, height: 1.5)),
      ])),
    );
  }

  Widget _hintCard(List<Map<String, dynamic>> hints) {
    final cs = Theme.of(context).colorScheme;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: const Color(0xFFEEF3FF),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFFC9D8F5)),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('학원 추천받기에서 참고할 수 있어요', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
        const SizedBox(height: 8),
        const Text('설문에 \'기질 참고\' 힌트로 보여드려요. 눌러서 고른 값만 추천에 반영돼요.', style: TextStyle(fontSize: 13, height: 1.55)),
        const SizedBox(height: 10),
        for (final h in hints)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Row(children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(color: const Color(0xFFFFF1DC), borderRadius: BorderRadius.circular(6)),
                child: const Text('기질 참고', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Color(0xFF8A4B00))),
              ),
              const SizedBox(width: 8),
              Expanded(child: Text('${_hintLabels[h['field']] ?? h['field']} · ${(h['display_text'] is String && (h['display_text'] as String).isNotEmpty) ? h['display_text'] : h['value']}', style: const TextStyle(fontSize: 13))),
            ]),
          ),
        const SizedBox(height: 6),
        SizedBox(
          width: double.infinity,
          height: 46,
          child: FilledButton(
            style: FilledButton.styleFrom(backgroundColor: cs.primary),
            onPressed: () => context.push('/academy/recommend'),
            child: const Text('학원 추천받기', style: TextStyle(fontWeight: FontWeight.bold)),
          ),
        ),
      ]),
    );
  }
}


/// AI 해설 국외 이전 별도 동의(개인정보 보호법 제28조의8 제2항 고지 항목). 문구는 docs/SAJU_CONSENT_DRAFT.md 2장.
class _DetailConsentDialog extends StatefulWidget {
  const _DetailConsentDialog();

  @override
  State<_DetailConsentDialog> createState() => _DetailConsentDialogState();
}

class _DetailConsentDialogState extends State<_DetailConsentDialog> {
  bool _agree = false;

  static const _rows = [
    ('이전 항목', '아이 기질 문장, 잘 맞을 수 있는 학습 방법, 학습 방식 이름, 학교급(미취학·초·중·고). 생년월일·계산 결과(네 기둥)·이름·별칭·학교명은 보내지 않아요.'),
    ('이전받는 자', 'Google LLC (Gemini API, 유료)'),
    ('이전 국가·시기·방법', '싱가포르 등 Google 데이터센터 소재국. AI 해설을 열 때 암호화된 네트워크(HTTPS)로 전송해요.'),
    ('이용 목적·보유 기간', 'AI 해설 문장 생성. Google 유료 API 약관에 따라 AI 학습에 쓰이지 않으며, 정책 위반 감지를 위해 제한된 기간 보관될 수 있어요. 만든 해설은 맘스토크 서버에 저장되고 기질 노트를 삭제하면 함께 지워져요.'),
    ('거부할 권리', '동의하지 않을 수 있어요. 동의하지 않으면 AI 해설만 볼 수 없고, 기질 노트와 다른 서비스는 그대로 이용할 수 있어요.'),
  ];

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('AI 해설을 열기 전에 확인해 주세요'),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('AI 해설은 Google의 AI 서비스(Gemini)로 문장을 만들어요. 이때 아래 정보가 국외로 이전돼요.',
              style: TextStyle(fontSize: 13, height: 1.5)),
          const SizedBox(height: 12),
          for (final r in _rows)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(r.$1, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Colors.grey.shade700)),
                const SizedBox(height: 2),
                Text(r.$2, style: const TextStyle(fontSize: 13, height: 1.5)),
              ]),
            ),
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            title: const Text('(필수) 위 내용을 확인했고 국외 이전에 동의합니다.', style: TextStyle(fontSize: 14, height: 1.45)),
            value: _agree,
            onChanged: (v) => setState(() => _agree = v ?? false),
          ),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('취소')),
        FilledButton(onPressed: _agree ? () => Navigator.pop(context, true) : null, child: const Text('동의하고 열기')),
      ],
    );
  }
}


/// 도움됐어요/불편해요 피드백. 불편해요면 사유 칩(자유 입력 없음)을 고른 뒤 보낸다.
/// 불쾌한 표현을 찾기 위한 용도이며 적중률을 묻지 않는다.
class _FeedbackBar extends ConsumerStatefulWidget {
  final int childId;
  final String target; // note | detail
  final String question;
  const _FeedbackBar({super.key, required this.childId, required this.target, required this.question});

  @override
  ConsumerState<_FeedbackBar> createState() => _FeedbackBarState();
}

class _FeedbackBarState extends ConsumerState<_FeedbackBar> {
  static const _reasons = [
    ('expression', '표현이 불편해요'),
    ('not_fit', '우리 아이와 안 맞아요'),
    ('hard_to_understand', '이해하기 어려워요'),
  ];
  bool _asking = false; // 불편해요를 눌러 사유를 고르는 중
  final Set<String> _picked = {};
  bool _sending = false;
  bool _done = false;

  Future<void> _send(String rating) async {
    setState(() => _sending = true);
    try {
      await ref.read(dioProvider).post('/saju/children/${widget.childId}/feedback', data: {
        'target': widget.target,
        'rating': rating,
        if (rating == 'uncomfortable') 'reasons': _picked.toList(),
      });
      if (mounted) setState(() { _done = true; _sending = false; });
    } catch (e) {
      if (!mounted) return;
      setState(() => _sending = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(sajuErrorMessage(e, fallback: '의견을 보내지 못했어요.'))),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final grey = TextStyle(fontSize: 13, color: Colors.grey.shade700);
    if (_done) return Text('의견 고마워요. 더 나은 문구를 만드는 데 쓸게요.', style: grey);
    if (_asking) {
      return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('어떤 점이 불편했나요? (여러 개 선택 가능)', style: grey),
        const SizedBox(height: 6),
        Wrap(spacing: 6, runSpacing: 6, children: [
          for (final r in _reasons)
            FilterChip(
              label: Text(r.$2, style: const TextStyle(fontSize: 12)),
              selected: _picked.contains(r.$1),
              onSelected: (on) => setState(() => on ? _picked.add(r.$1) : _picked.remove(r.$1)),
            ),
        ]),
        const SizedBox(height: 6),
        Row(children: [
          TextButton(onPressed: _sending ? null : () => setState(() { _asking = false; _picked.clear(); }), child: const Text('취소')),
          const Spacer(),
          FilledButton.tonal(onPressed: _sending ? null : () => _send('uncomfortable'), child: const Text('보내기')),
        ]),
      ]);
    }
    return Row(children: [
      Expanded(child: Text(widget.question, style: grey)),
      TextButton.icon(
        onPressed: _sending ? null : () => _send('helpful'),
        icon: const Icon(Icons.thumb_up_alt_outlined, size: 16),
        label: const Text('도움됐어요', style: TextStyle(fontSize: 12)),
      ),
      TextButton.icon(
        onPressed: _sending ? null : () => setState(() => _asking = true),
        icon: const Icon(Icons.thumb_down_alt_outlined, size: 16),
        label: const Text('불편해요', style: TextStyle(fontSize: 12)),
      ),
    ]);
  }
}
