import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/api_client.dart';
import '../../../core/user_profile_provider.dart';
import '../saju_common.dart';

/// 기질 노트 입력 + 동의(만 14세 미만 법정대리인 / 이상 자녀 본인). 생년월일·시각은 화면 State에만 두고 서버 계산 후 버린다(로그·저장 금지).
class SajuRegisterScreen extends ConsumerStatefulWidget {
  /// null이면 '새 자녀' 모드 — 만들기를 누를 때 미인증 자녀를 먼저 등록한 뒤 노트를 저장한다.
  final int? childId;
  final String? nickname;
  const SajuRegisterScreen({super.key, this.childId, this.nickname});

  @override
  ConsumerState<SajuRegisterScreen> createState() => _SajuRegisterScreenState();
}

class _SajuRegisterScreenState extends ConsumerState<SajuRegisterScreen> {
  final _dateCtrl = TextEditingController();
  bool _lunar = false;
  bool _leap = false;
  TimeOfDay? _time;
  bool _timeUnknown = true;
  String? _province;
  bool _agree1 = false;
  bool _agree2 = false;
  bool _loading = false;
  String? _error;
  // 서버가 needs_time_period=true로 답했을 때만 노출
  bool _askPeriod = false;
  String? _period; // am / pm / unknown
  int? _createdChildId; // 새 자녀 모드에서 1단계(등록) 성공 후 재시도 때 중복 등록 방지
  // 서버가 다른 동의 유형을 요구했을 때(음력 경계 등 앱 추정이 틀린 경우) 그 유형으로 고정
  String? _basisOverride;

  @override
  void dispose() {
    _dateCtrl.dispose();
    super.dispose();
  }

  /// "2018. 05. 15" / "2018-5-15" / "20180515" 모두 허용.
  (int, int, int)? _parseDate() {
    final text = _dateCtrl.text.trim();
    final parts = text.split(RegExp(r'\D+')).where((s) => s.isNotEmpty).toList();
    if (parts.length == 3) {
      final y = int.tryParse(parts[0]), m = int.tryParse(parts[1]), d = int.tryParse(parts[2]);
      if (y != null && m != null && d != null) return (y, m, d);
    } else if (parts.length == 1 && parts[0].length == 8) {
      final s = parts[0];
      return (int.parse(s.substring(0, 4)), int.parse(s.substring(4, 6)), int.parse(s.substring(6, 8)));
    }
    return null;
  }

  /// 한국 학제 추정: 출생연도 Y → Y+7년 3월 초1(3월 1일 학년 시작). 7세 미만은 미취학,
  /// 고3 초과는 (null, null)로 보내지 않는다. 생년월일 자체는 저장하지 않고 학교급·학년만 쓴다.
  (String?, int?) _estimateSchool(int birthYear) {
    // 음력 12월생은 양력으로 다음 해 1~2월일 수 있어 출생연도를 +1로 추정한다(음력 1월생은 그대로).
    if (_lunar && _parseDate()?.$2 == 12) birthYear += 1;
    final now = DateTime.now();
    final schoolYear = now.month >= 3 ? now.year : now.year - 1;
    final g = schoolYear - (birthYear + 7) + 1;
    if (g <= 0) return ('preschool', null);
    if (g <= 6) return ('elementary', g);
    if (g <= 9) return ('middle', g - 6);
    if (g <= 12) return ('high', g - 9);
    return (null, null);
  }

  /// 새 자녀 등록 전 앱 쪽 사전 검사. 문제가 있으면 오류 문구, 없으면 null.
  /// 음력은 양력 변환 라이브러리가 없어 입력한 숫자를 그대로 비교한다 — 최종 판단은 서버가 한다.
  String? _validateBirth((int, int, int) d) {
    final (y, m, day) = d;
    if (_lunar) {
      if (m < 1 || m > 12 || day < 1 || day > 30) return '존재하지 않는 날짜예요. 생년월일을 다시 확인해 주세요.';
    } else {
      final dt = DateTime(y, m, day);
      if (y < 1 || dt.year != y || dt.month != m || dt.day != day) return '존재하지 않는 날짜예요. 생년월일을 다시 확인해 주세요.';
    }
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    if (DateTime(y, m, day.clamp(1, 31)).isAfter(today)) return '미래 날짜는 입력할 수 없어요.';
    return null;
  }

  /// 동의 유형 추정: 만 14세 미만 'guardian'(법정대리인), 이상 'subject'(자녀 본인). 최종 판단은 서버.
  /// 음력은 입력 숫자 그대로 비교한다(경계에서 틀리면 서버 응답으로 _basisOverride가 바로잡는다).
  String get _consentBasis {
    if (_basisOverride != null) return _basisOverride!;
    final d = _parseDate();
    if (d == null) return 'guardian';
    final (y, m, day) = d;
    final now = DateTime.now();
    var age = now.year - y;
    if (now.month < m || (now.month == m && now.day < day)) age -= 1;
    return age >= 14 ? 'subject' : 'guardian';
  }

  bool get _ready => _agree1 && _agree2 && !_loading;

  Future<void> _pickTime() async {
    final t = await showTimePicker(context: context, initialTime: _time ?? const TimeOfDay(hour: 9, minute: 0));
    if (t != null) setState(() { _time = t; _timeUnknown = false; });
  }

  Future<void> _submit() async {
    final date = _parseDate();
    if (date == null) {
      setState(() => _error = '생년월일을 "2018. 05. 15"처럼 입력해 주세요.');
      return;
    }
    if (_askPeriod && _period == null) {
      setState(() => _error = '오전·오후 중 하나를 골라 주세요. 모르면 "모르겠어요"를 눌러 주세요.');
      return;
    }
    if (widget.childId == null && _createdChildId == null) {
      final err = _validateBirth(date);
      if (err != null) {
        setState(() => _error = err);
        return;
      }
    }
    setState(() { _loading = true; _error = null; });
    try {
      final hasTime = !_timeUnknown && _time != null;
      final body = <String, dynamic>{
        'year': date.$1, 'month': date.$2, 'day': date.$3,
        'is_lunar': _lunar,
        'is_leap_month': _lunar && _leap,
        if (hasTime) 'hour': _time!.hour,
        if (hasTime) 'minute': _time!.minute,
        if (!hasTime && _period != null) 'time_period': _period,
        if (_province != null) 'province': _province,
        'agree_collection': _agree1,
        'consent_basis': _consentBasis,
        'consent_confirmed': _agree2,
      };
      var childId = widget.childId ?? _createdChildId;
      if (childId == null) {
        final (type, grade) = _estimateSchool(date.$1);
        final created = await ref.read(dioProvider).post('/auth/me/children/unverified', data: {
          'nickname': widget.nickname,
          if (type != null) 'school_type': type,
          if (type != null) 'grade': grade,
        });
        childId = (created.data as Map)['id'] as int;
        _createdChildId = childId;
        ref.invalidate(userProfileProvider);
      }
      final resp = await ref.read(dioProvider).post('/saju/children/$childId/profile', data: body);
      final data = Map<String, dynamic>.from(resp.data as Map);
      if (data['needs_time_period'] == true) {
        if (mounted) setState(() { _askPeriod = true; _loading = false; });
        return;
      }
      if (!mounted) return;
      context.pushReplacement('/saju/$childId/note', extra: Map<String, dynamic>.from(data['profile'] as Map));
    } catch (e) {
      if (!mounted) return;
      final msg = sajuErrorMessage(e);
      // 서버가 다른 동의 유형을 요구하면 체크박스를 그 유형으로 바꾸고 다시 체크하게 한다
      final required = msg.contains('자녀 본인의 동의') ? 'subject' : msg.contains('법정대리인 동의가 필요') ? 'guardian' : null;
      setState(() {
        if (required != null && required != _consentBasis) {
          _basisOverride = required;
          _agree2 = false;
        }
        _error = msg;
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: const Text('우리 아이 기질 알아보기')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 20, 16, 32),
          children: [
            const Text('아이의 생년월일을 알려 주세요', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            const SizedBox(height: 6),
            Text('$temperamentMyeongriNotice. 생년월일과 태어난 시각은 계산 후 바로 지워요.',
                style: TextStyle(fontSize: 13, height: 1.55, color: Colors.grey.shade700)),
            const SizedBox(height: 20),
            const Text('생년월일', style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            SegmentedButton<bool>(
              segments: const [
                ButtonSegment(value: false, label: Text('양력')),
                ButtonSegment(value: true, label: Text('음력')),
              ],
              selected: {_lunar},
              onSelectionChanged: (s) => setState(() { _lunar = s.first; if (!_lunar) _leap = false; }),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _dateCtrl,
              keyboardType: TextInputType.number,
              // 생년월일이 바뀌면 동의 유형(법정대리인/자녀 본인)이 바뀔 수 있어 다시 그린다.
              // 유형이 바뀌면 이전 체크는 다른 문구에 대한 것이라 해제한다
              onChanged: (_) {
                final before = _consentBasis;
                setState(() {
                  _basisOverride = null;
                  if (_consentBasis != before) _agree2 = false;
                });
              },
              decoration: const InputDecoration(
                hintText: '예: 2018. 05. 15',
                border: OutlineInputBorder(),
                labelText: '생년월일',
              ),
            ),
            if (_lunar)
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                controlAffinity: ListTileControlAffinity.leading,
                title: const Text('윤달이에요', style: TextStyle(fontSize: 14)),
                value: _leap,
                onChanged: (v) => setState(() => _leap = v ?? false),
              ),
            const SizedBox(height: 18),
            Text.rich(TextSpan(children: [
              const TextSpan(text: '태어난 시각 ', style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
              TextSpan(text: '(선택)', style: TextStyle(fontSize: 14, color: Colors.grey.shade600)),
            ])),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: _timeUnknown ? null : _pickTime,
              icon: const Icon(Icons.schedule, size: 18),
              label: Text(_time == null || _timeUnknown ? '시각 선택' : _time!.format(context)),
              style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(46), alignment: Alignment.centerLeft),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              title: const Text('시각을 몰라요', style: TextStyle(fontSize: 14)),
              value: _timeUnknown,
              onChanged: (v) => setState(() {
                _timeUnknown = v ?? false;
                if (!_timeUnknown && _time == null) _pickTime();
                if (!_timeUnknown) { _askPeriod = false; _period = null; }
              }),
            ),
            if (_askPeriod && _timeUnknown)
              Container(
                margin: const EdgeInsets.only(top: 4),
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: const Color(0xFFFFF6E8),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: const Color(0xFFF2D9AE)),
                ),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Text('이날은 절기가 바뀌는 날이라 태어난 시간대에 따라 결과가 달라질 수 있어요. 오전·오후만 알려 주셔도 더 정확해져요.',
                      style: TextStyle(fontSize: 13, height: 1.55, color: Color(0xFF5A3A00))),
                  const SizedBox(height: 10),
                  Wrap(spacing: 6, children: [
                    for (final p in const [('am', '오전'), ('pm', '오후'), ('unknown', '모르겠어요')])
                      ChoiceChip(
                        label: Text(p.$2),
                        selected: _period == p.$1,
                        onSelected: (_) => setState(() => _period = _period == p.$1 ? null : p.$1),
                      ),
                  ]),
                ]),
              ),
            const SizedBox(height: 18),
            Text.rich(TextSpan(children: [
              const TextSpan(text: '태어난 시·도 ', style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
              TextSpan(text: '(선택)', style: TextStyle(fontSize: 14, color: Colors.grey.shade600)),
            ])),
            const SizedBox(height: 8),
            DropdownButtonFormField<String?>(
              value: _province,
              isExpanded: true,
              decoration: const InputDecoration(border: OutlineInputBorder()),
              items: [
                const DropdownMenuItem<String?>(value: null, child: Text('모름 (서울 기준으로 계산)')),
                for (final p in sajuProvinces) DropdownMenuItem<String?>(value: p, child: Text(p)),
              ],
              onChanged: (v) => setState(() => _province = v),
            ),
            const SizedBox(height: 4),
            Text('태어난 지역의 경도로 시각을 보정해요. 모르면 서울 기준으로 계산해요.',
                style: TextStyle(fontSize: 12, color: Colors.grey.shade600)),
            const SizedBox(height: 22),
            _ConsentCard(
              basis: _consentBasis,
              agree1: _agree1,
              agree2: _agree2,
              onAgree1: (v) => setState(() => _agree1 = v),
              onAgree2: (v) => setState(() => _agree2 = v),
            ),
            if (_error != null) ...[
              const SizedBox(height: 14),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(color: cs.errorContainer, borderRadius: BorderRadius.circular(8)),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Icon(Icons.error_outline, size: 18, color: cs.onErrorContainer),
                  const SizedBox(width: 8),
                  Expanded(child: Text(_error!, style: TextStyle(fontSize: 13, height: 1.45, color: cs.onErrorContainer))),
                ]),
              ),
            ],
            const SizedBox(height: 16),
            SizedBox(
              height: 50,
              child: FilledButton(
                onPressed: _ready ? _submit : null,
                child: _loading
                    ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : Text(_agree1 && _agree2 ? (_askPeriod ? '다시 계산하기' : '우리 아이 기질 보기') : '필수 동의 후 만들 수 있어요',
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
              ),
            ),
            const SizedBox(height: 10),
            Center(
              child: Text('동의하지 않아도 다른 맘스토크 서비스는 그대로 이용할 수 있어요.',
                  textAlign: TextAlign.center, style: TextStyle(fontSize: 12, color: Colors.grey.shade600)),
            ),
          ],
        ),
      ),
    );
  }
}

/// 동의 문구는 docs/SAJU_CONSENT_DRAFT.md 2장 그대로(법률 자문 전 초안, consent_version saju-consent-v2-draft).
/// basis: 'guardian'(만 14세 미만, 법정대리인 동의) / 'subject'(만 14세 이상, 자녀 본인 동의).
class _ConsentCard extends StatelessWidget {
  final String basis;
  final bool agree1;
  final bool agree2;
  final ValueChanged<bool> onAgree1;
  final ValueChanged<bool> onAgree2;
  const _ConsentCard({required this.basis, required this.agree1, required this.agree2, required this.onAgree1, required this.onAgree2});

  static const _rows = [
    ('수집 항목', '자녀 생년월일(양력·음력), 태어난 시각 또는 오전·오후(선택), 태어난 시·도(선택)'),
    ('이용 목적', '사주 명식 계산, 자녀 기질 노트 제공, 학원 추천 설문의 참고 힌트와 학원 비교 설명 제공'),
    ('처리 장소', '계산은 싱가포르에 있는 맘스토크 서버(Render)에서 합니다. 학원 비교 설명을 만들 때는 기질 이름(예: 깊이 파는 심화형)만 Google Gemini(싱가포르 등)로 보내고, 생년월일·계산 결과·별칭은 보내지 않습니다. 자세한 내용은 개인정보처리방침의 \'처리 위탁 및 국외 이전\'에서 볼 수 있습니다.'),
    ('보유 기간', '생년월일·시각·시·도는 계산 직후 바로 파기합니다. 계산 결과(네 기둥 등)와 동의 기록은 기질 노트를 삭제하거나, 자녀 정보를 삭제하거나, 회원 탈퇴할 때까지 보관합니다.'),
    ('꼭 알아 두세요', '계산 결과(네 기둥)만으로도 생년월일을 알 수 있어서, 생년월일과 같은 수준으로 보호합니다. 다른 회원에게 공개되지 않습니다.'),
    ('거부할 권리', '동의하지 않을 수 있습니다. 동의하지 않으면 기질 노트만 이용할 수 없고, 다른 맘스토크 서비스는 그대로 이용할 수 있습니다.'),
  ];

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: Colors.grey.shade300),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('우리 아이 기질을 알아보기 전에 확인해 주세요', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        const Text('[필수] 자녀 정보 수집·이용 동의', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
        const SizedBox(height: 10),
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
          title: const Text('(필수) 위 내용을 확인했고 자녀 정보 수집·이용에 동의합니다.', style: TextStyle(fontSize: 14, height: 1.45)),
          value: agree1,
          onChanged: (v) => onAgree1(v ?? false),
        ),
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          title: Text(
              basis == 'subject'
                  ? '(필수) 정보 주체(자녀 본인)의 동의를 받았어요. 만 14세 이상 자녀의 정보는 자녀 본인의 동의로 처리합니다.'
                  : '(필수) 저는 이 자녀의 법정대리인(부모 등)입니다. 만 14세 미만 자녀의 정보는 법정대리인의 동의로 처리합니다.',
              style: const TextStyle(fontSize: 14, height: 1.45)),
          value: agree2,
          onChanged: (v) => onAgree2(v ?? false),
        ),
      ]),
    );
  }
}
