import 'package:dio/dio.dart';

/// 사주 성향 노트 화면 공통 헬퍼.

/// 서버 오류 응답(detail이 문자열이거나 [{msg: ...}] 목록)을 사용자 메시지로 바꾼다.
/// 요청 본문(생년월일)은 메시지에 넣지 않는다.
String sajuErrorMessage(Object e, {String fallback = '잠시 후 다시 시도해 주세요.'}) {
  if (e is DioException) {
    final data = e.response?.data;
    if (data is Map) {
      final detail = data['detail'];
      if (detail is String && detail.isNotEmpty) return detail;
      if (detail is List && detail.isNotEmpty) {
        final first = detail.first;
        if (first is Map && first['msg'] is String) {
          return (first['msg'] as String).replaceFirst('Value error, ', '');
        }
      }
    }
    if (e.response == null) return '네트워크 연결을 확인해 주세요.';
  }
  return fallback;
}

/// 출생 시·도 — 서버 PROVINCE_LONGITUDE 키와 동일해야 한다.
const sajuProvinces = [
  '서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기',
  '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주',
];

const sajuDisclaimerFallback =
    '태어난 날·시간을 동양 명리 방식에 따라 간단한 규칙으로 풀어 본 참고용 기질이며 과학적으로 검증되지 않았어요. 학습·진로 결정은 아이와 충분히 이야기해 정해 주세요.';

/// 두 겹 설계(HANDOFF 0-0): 바깥 겹(입력·결과 화면)에 한 줄씩 보여 주는 명리 고지.
/// 숨기지 않아야 나중에 기만으로 보이지 않는다(법률 검토 원칙).
const temperamentMyeongriNotice = '태어난 날·시간을 동양 명리 방식으로 풀어 본 참고용 기질이에요';

/// 안쪽 겹('사주 명리 관점으로 자세히 보기') 펼침 상태를 기기에 기억하는 키.
const myeongriExpandedPrefKey = 'saju_myeongri_expanded';
