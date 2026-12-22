import 'package:flutter/material.dart';

/// 개인정보처리방침. 문안 원본·근거: docs/SAJU_CONSENT_DRAFT.md 3장, docs/SAJU_LEGAL_REVIEW_v1.md A1·A2.
/// 실제 처리 구조(카카오 로그인, 단일 DB, 위탁·국외 이전)가 바뀌면 이 화면도 함께 고친다.
class PrivacyScreen extends StatelessWidget {
  const PrivacyScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('개인정보처리방침')),
      body: const SingleChildScrollView(
        padding: EdgeInsets.all(20),
        child: _PrivacyContent(),
      ),
    );
  }
}

const _sections = <(String, String)>[
  (
    '1. 수집하는 개인정보',
    '【회원 가입·로그인】\n'
        '• 카카오 회원번호: 로그인 식별용. 게시판 등 서비스 안에서는 익명 식별자로 바꿔 쓰고, 원래 회원번호는 운영(관리자 조회·부정 이용 대응)을 위해 따로 보관합니다.\n'
        '• 닉네임(자동 생성 또는 직접 변경)\n\n'
        '【자녀 정보】\n'
        '• 자녀 별칭(실명을 받지 않습니다), 학교급·학년\n'
        '• 알림장 인증을 한 경우: 학교명, 학년·반, 지역, 입학 예정 연도\n'
        '• 학원 추천을 위해 입력한 학습 정보(과목, 학습 목표, 희망 분위기 등)\n\n'
        '【알림장 인증】\n'
        '• 알림장 사진: 학부모 인증 심사에만 사용하며, 승인·반려 즉시 삭제합니다.\n\n'
        '【자녀 기질 노트(사주 명리 방식, 선택 서비스)】\n'
        '• 자녀 생년월일(양력·음력), 태어난 시각 또는 오전·오후(선택), 태어난 시·도(선택): 계산에만 쓰고 계산 직후 파기합니다.\n'
        '• 계산 결과(사주 네 기둥, 오행 분포, 기질 결과)와 동의 기록(법정대리인 또는 자녀 본인 동의 확인)\n'
        '• AI 해설 문장과 국외 이전 동의 기록(AI 해설을 연 경우)\n'
        '• 계산 결과만으로도 생년월일을 알 수 있어 생년월일과 같은 수준으로 보호하며, 다른 회원에게 공개하지 않습니다.\n\n'
        '【서비스 이용】\n'
        '• 게시글, 댓글, 학원 후기, 1:1 대화, 좋아요·스크랩·신고·차단 기록\n'
        '• 기질 노트 의견(도움됐어요/불편해요와 선택한 사유). 계정·자녀 정보와 연결하지 않고 익명으로 저장\n'
        '• 푸시 알림 토큰\n'
        '• 접속 IP 주소(과도한 요청 차단용)\n'
        '• 서버 기록(로그): 오류·요청 차단 시 IP 주소, 카카오 회원번호, 요청 시각이 남을 수 있습니다.',
  ),
  (
    '2. 이용 목적',
    '• 회원 식별, 학부모 인증, 게시판·대화 서비스 제공\n'
        '• 학원 정보·후기 제공과 학원 추천\n'
        '• 자녀 기질 노트(사주 명리 방식의 참고용 해설), 학원 추천 설문 참고 힌트와 학원 비교 설명 제공\n'
        '• 부정 이용 방지(요청 제한, 신고 처리)',
  ),
  (
    '3. 보유 및 이용 기간',
    '• 자녀 생년월일·시각·시·도: 계산 직후 즉시 파기\n'
        '• 알림장 사진: 인증 승인·반려 즉시 삭제\n'
        '• 사주 계산 결과·기질 노트·동의 기록: 기질 노트 삭제(동의 철회), 자녀 정보 삭제 또는 회원 탈퇴 시 즉시 삭제\n'
        '• 회원 탈퇴 시: 자녀 정보, 알림장 사진, 푸시 토큰, 알림, 1:1 대화, 차단·초대 기록 등 개인정보를 즉시 삭제합니다. '
        '작성한 게시글·댓글·후기는 작성자 정보 없이 "탈퇴한 사용자"로 남습니다. 신고·경고 이력은 운영 기록으로 보관합니다.\n'
        '• 접속 IP 주소(요청 제한): 제한 구간(최대 1시간)이 지나면 자동 삭제. 단, 서버 기록(로그)에 남은 내용은 호스팅사(Render)의 로그 보관 기간이 지나면 삭제\n'
        '• 법령에 따라 보관이 필요한 정보: 관련 법령에서 정한 기간',
  ),
  (
    '4. 개인정보 제3자 제공',
    '개인정보를 제3자에게 제공하지 않습니다. 다만 이용자가 사전에 동의했거나 법령에 따른 적법한 요청이 있는 경우는 예외로 합니다.',
  ),
  (
    '5. 개인정보 처리 위탁 및 국외 이전',
    '서비스 제공을 위해 아래와 같이 처리를 위탁하며, 일부는 국외에서 처리됩니다. '
        '정보는 서비스 이용 시 암호화된 네트워크(HTTPS)로 전송됩니다. '
        '서비스 제공에 꼭 필요한 처리라 거부하시면 서비스를 이용할 수 없으며, 회원 탈퇴로 중단할 수 있습니다.\n\n'
        '• Render Services, Inc. — 싱가포르\n'
        '  서버 운영·요청 처리·사주 계산. 서비스 이용 중 전송되는 정보(자녀 생년월일 포함, 계산 직후 파기)\n\n'
        '• Upstash, Inc. — 싱가포르\n'
        '  과도한 요청 차단. 접속 IP 주소, 카카오 회원번호(로그인 시도 제한), 요청 시각. 제한 구간이 지나면 자동 삭제\n\n'
        '• Supabase, Inc. — 싱가포르\n'
        '  데이터베이스 보관. 회원·자녀 정보, 게시글·대화, 사주 계산 결과·동의 기록. 탈퇴 또는 삭제 시까지\n\n'
        '• Vercel, Inc. — 싱가포르\n'
        '  웹 앱 제공. 접속 기록(IP 등)\n\n'
        '• Google LLC (Firebase Cloud Messaging) — 싱가포르\n'
        '  푸시 알림 발송. 푸시 알림 토큰, 알림 내용\n\n'
        '• Google LLC (Gemini API, 유료) — 싱가포르 등 Google 데이터센터 소재국\n'
        '  학원 추천 비교 설명 생성. 학교급과 학원 추천 설문 답변(과목, 학습 목표, 희망 분위기 등), '
        '기질 노트가 있으면 기질 이름(예: 깊이 파는 심화형)만 보내며, '
        '이름·별칭·생년월일·사주 계산 결과(네 기둥 등)·학교명은 보내지 않습니다. 유료 API 약관에 따라 AI 학습에 쓰이지 않습니다.\n'
        '  기질 노트 AI 해설 생성(보호자가 해설을 열 때 별도 동의를 받은 경우에만). 아이 기질 문장, 잘 맞을 수 있는 학습 방법, 학습 방식 이름, 학교급만 보내며 '
        '생년월일·계산 결과·이름·별칭·학교명은 보내지 않습니다. 정책 위반 감지를 위해 Google이 제한된 기간 보관할 수 있습니다.',
  ),
  (
    '6. 자녀(아동·청소년)의 개인정보',
    '자녀 정보는 보호자 계정에서만 등록할 수 있습니다. 자녀 기질 노트를 만들 때 만 14세 미만 자녀는 보호자(법정대리인)의 동의를, '
        '만 14세 이상 자녀는 정보 주체인 자녀 본인의 동의를 받았음을 보호자가 확인합니다. '
        '보호자는 언제든 앱에서 자녀 정보와 기질 노트를 직접 삭제하거나 열람·정정·삭제를 요청할 수 있습니다.',
  ),
  (
    '7. 이용자의 권리',
    '이용자는 언제든지 다음 권리를 행사할 수 있습니다.\n'
        '• 개인정보 열람·정정·삭제 요청\n'
        '• 자녀 기질 노트 삭제(동의 철회): 기질 노트 화면 → 기질 노트 삭제\n'
        '• 회원 탈퇴: 내정보 → 탈퇴하기',
  ),
  (
    '8. 개인정보 보호책임자',
    '• 이메일: privacy@momstalk.kr\n'
        '• 응답 기한: 7영업일 이내',
  ),
];

class _PrivacyContent extends StatelessWidget {
  const _PrivacyContent();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final headStyle = theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold);
    const bodyStyle = TextStyle(height: 1.7, fontSize: 14);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('개인정보처리방침', style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        Text('시행일: 2026년 12월 21일', style: theme.textTheme.bodySmall?.copyWith(color: Colors.grey)),
        const SizedBox(height: 24),
        for (final (title, body) in _sections) ...[
          Text(title, style: headStyle),
          const SizedBox(height: 8),
          Text(body, style: bodyStyle),
          const SizedBox(height: 16),
        ],
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: Colors.grey.shade100,
            borderRadius: BorderRadius.circular(8),
          ),
          child: const Text(
            '본 방침은 법령 변경 또는 서비스 정책 변경에 따라 개정될 수 있습니다.\n'
            '변경 시 앱 내 공지로 사전 고지합니다.',
            style: TextStyle(fontSize: 12, color: Colors.black54, height: 1.6),
          ),
        ),
        const SizedBox(height: 20),
      ],
    );
  }
}
