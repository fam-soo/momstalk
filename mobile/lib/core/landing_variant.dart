/// 유입 채널별 문구(HANDOFF 0-0). 링크에 `?v=myeongri`가 붙어 들어오면 명리 친화 채널로 보고
/// 로그인 전 히어로를 "사주 명리로 보는 우리 아이 기질"로 바꾼다. 기본은 기질 문구.
///
/// 해시 URL 전략이라 쿼리가 `/?v=myeongri#/region` 또는 `/#/region?v=myeongri` 두 곳에 올 수 있다.
/// 라우터가 첫 화면으로 보내면서 주소가 바뀌기 전에 [captureLandingVariant]를 main()에서 한 번 부른다.
library;

String? _variant;

/// 지원하는 값만 받는다(임의 문자열은 무시).
const _knownVariants = {'myeongri'};

void captureLandingVariant([Uri? uri]) {
  final base = uri ?? Uri.base;
  String? v = base.queryParameters['v'];
  if (v == null && base.fragment.contains('?')) {
    v = Uri.splitQueryString(base.fragment.substring(base.fragment.indexOf('?') + 1))['v'];
  }
  _variant = _knownVariants.contains(v) ? v : null;
}

bool get isMyeongriChannel => _variant == 'myeongri';
