/// 자녀 맵 공통 판정. 서버 응답에 is_verified가 없으면(구버전 응답) 인증 자녀로 본다.
/// 미인증 자녀는 사주 성향 노트·학원 추천에만 쓰이고 게시판/active-child 전환 대상이 아니다.
bool isChildVerified(Map c) => c['is_verified'] != false;

/// 게시판·전환 목록에 쓸 수 있는 자녀(인증 자녀)만 남긴다.
List<Map<String, dynamic>> verifiedChildren(Iterable<dynamic> children) => [
      for (final c in children)
        if (c is Map && isChildVerified(c)) Map<String, dynamic>.from(c),
    ];

/// 인증 전 자녀의 간단 라벨(학교급·학년·지역).
String unverifiedChildLabel(Map c) {
  const levels = {'preschool': '미취학', 'elementary': '초등', 'middle': '중등', 'high': '고등'};
  final level = levels[c['school_type']] ?? '자녀';
  final grade = c['grade'];
  final region = c['region'] as String?;
  final base = grade != null ? '$level $grade학년' : level;
  return (region != null && region.isNotEmpty) ? '$base · $region' : base;
}

/// 별칭(nickname)이 있으면 그 값, 없으면 null.
String? childNickname(Map c) {
  final n = c['nickname'] as String?;
  return (n != null && n.trim().isNotEmpty) ? n.trim() : null;
}

/// 하단 3번 탭 판정(라벨·아이콘·이동 경로·화면이 모두 이 함수를 쓴다).
/// 로그인했고 saju_enabled=false면 '인기', 그 외(비로그인·로딩·saju_enabled=true)는 '사주'.
/// [profile]이 null이면(비로그인·로딩·오류) 사주 탭으로 본다.
bool isSajuTab(Map<String, dynamic>? profile) => profile == null || profile['saju_enabled'] == true;
