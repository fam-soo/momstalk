import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:kakao_flutter_sdk_user/kakao_flutter_sdk_user.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/api_client.dart' show dioProvider, tokenStorageProvider;
import '../../../core/constants.dart';
import '../../../core/kakao_login_helper.dart';
import '../../../core/saved_accounts.dart';
import '../../../core/user_profile_provider.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  bool _loading = false;
  bool _agreed = false;
  bool _isAdult = false;
  bool _hasLoggedInBefore = false;

  @override
  void initState() {
    super.initState();
    _checkReturningUser();
  }

  /// 이 기기에서 로그인한 적 있는지 확인 (약관 동의 UI 생략 + 카카오 로그인
  /// prompts 분기 판단용). 특정 계정을 기억하거나 닉네임으로 미리 선택하지는
  /// 않는다 — 어떤 계정으로 로그인할지는 항상 카카오 화면에서 직접 고른다.
  Future<void> _checkReturningUser() async {
    final hasLoggedIn = await SavedAccountsStorage.hasLoggedInBefore();
    if (mounted) setState(() => _hasLoggedInBefore = hasLoggedIn);
  }

  /// 카카오 로그인.
  /// - 이 기기에서 처음 로그인하는 경우: 카카오 자체 계정 선택 화면(Prompt.login)을
  ///   띄워 사용자가 명확히 계정을 고르게 한다 (여러 계정 중 일부만 보이는 문제 방지).
  /// - 이미 로그인해본 적 있는 기기: prompts를 생략해 카카오가 기존 세션을
  ///   재사용하도록 한다 — Prompt.login은 "사용자 재인증"을 강제하는 옵션이라
  ///   매번 2단계 인증까지 새로 요구되는 문제가 있었음.
  /// - [forceAccountSelect]가 true면(여러 계정을 쓰는 사용자가 다른 계정으로
  ///   전환하려는 경우) 기기 재방문 여부와 무관하게 Prompt.login을 강제해
  ///   카카오 계정 선택 화면을 띄운다 — 그동안은 버튼 라벨만 "계정 선택"이라고
  ///   되어 있고 실제로는 기존 세션을 그대로 재사용해 동일 계정으로만 재로그인
  ///   되던 문제가 있었다.
  Future<void> _kakaoLogin({bool forceAccountSelect = false}) async {
    if (!_hasLoggedInBefore) {
      if (!_agreed) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('이용약관 및 개인정보처리방침에 동의해주세요.')),
        );
        return;
      }
      if (!_isAdult) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('만 19세 이상 성인만 가입할 수 있습니다.')),
        );
        return;
      }
    }
    setState(() => _loading = true);
    try {
      OAuthToken token;
      if (!forceAccountSelect && !kIsWeb && await isKakaoTalkInstalled()) {
        token = await UserApi.instance.loginWithKakaoTalk();
      } else {
        token = await UserApi.instance.loginWithKakaoAccount(
          prompts: (forceAccountSelect || !_hasLoggedInBefore) ? [Prompt.login] : null,
        );
      }
      await _authenticateWithBackend(token);
    } catch (e) {
      if (mounted) _showKakaoError(e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _showKakaoError(String err) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(mapKakaoSdkError(err)), duration: const Duration(seconds: 5)),
    );
  }

  Future<void> _authenticateWithBackend(OAuthToken token) async {
    final dio = ref.read(dioProvider);
    try {
      final resp = await dio.post('/auth/kakao', data: {'kakao_access_token': token.accessToken});

      final storage = ref.read(tokenStorageProvider);
      await storage.write(AppConstants.tokenKey, resp.data['access_token'] as String);
      await storage.write(AppConstants.refreshTokenKey, resp.data['refresh_token'] as String);

      final meResp = await dio.get('/auth/me');
      final data = meResp.data as Map<String, dynamic>;
      final memberGrade = data['member_grade'] as String? ?? 'lurker';
      final isAdmin = data['is_admin'] as bool? ?? false;
      final sajuEnabled = data['saju_enabled'] == true;

      await SavedAccountsStorage.markLoggedIn();

      if (!mounted) return;
      ref.invalidate(userProfileProvider); // 비로그인 시 실패로 캐시된 프로필 폐기
      if (sajuEnabled) {
        // 사주 탭(브랜치 3)으로 — 미인증(lurker)도 사주·자녀 등록은 바로 쓸 수 있다.
        context.go('/saju');
      } else if (memberGrade == 'member' || isAdmin) {
        context.go('/region');
      } else {
        context.go('/auth/pending');
      }
    } on DioException catch (e) {
      final statusCode = e.response?.statusCode;
      if (statusCode == 403) {
        final detail = e.response?.data?['detail'] as String? ?? '가입이 제한된 계정입니다.';
        if (mounted) {
          showDialog(
            context: context,
            builder: (_) => AlertDialog(
              title: const Text('로그인 불가'),
              content: Text(detail),
              actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('확인'))],
            ),
          );
        }
        return;
      }
      if (statusCode == 429) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('잠시 후 다시 시도해주세요. (요청 횟수 초과)')),
          );
        }
        return;
      }
      rethrow;
    }
  }

  Future<void> _devLurkerLogin() async {
    setState(() => _loading = true);
    try {
      final dio = ref.read(dioProvider);
      final resp = await dio.post('/auth/dev/lurker-login');
      final storage = ref.read(tokenStorageProvider);
      await storage.write(AppConstants.tokenKey, resp.data['access_token'] as String);
      await storage.write(AppConstants.refreshTokenKey, resp.data['refresh_token'] as String);
      if (mounted) context.go('/board');
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('DEV 로그인 실패: $e\n(Docker 백엔드 실행 여부 확인)')),
        );
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFFFF9F0),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 32),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const SizedBox(height: 48),
              Icon(Icons.family_restroom, size: 64, color: Theme.of(context).colorScheme.primary),
              const SizedBox(height: 12),
              Text(
                'MomsTalk',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 4),
              const Text('학부모 전용 익명 커뮤니티', textAlign: TextAlign.center, style: TextStyle(color: Colors.grey)),
              const SizedBox(height: 36),

              // ── 약관 동의 (신규 가입자용) ─────────────────────
              if (!_hasLoggedInBefore) ...[
                _CheckRow(
                  value: _agreed,
                  onChanged: (v) => setState(() => _agreed = v ?? false),
                  child: RichText(
                    text: TextSpan(
                      style: const TextStyle(fontSize: 12, color: Colors.grey),
                      children: [
                        const TextSpan(text: '(필수) '),
                        TextSpan(
                          text: '이용약관',
                          style: const TextStyle(color: Color(0xFF4A90D9), decoration: TextDecoration.underline),
                          recognizer: TapGestureRecognizer()
                            ..onTap = () => launchUrl(Uri.parse(AppConstants.termsOfServiceUrl), mode: LaunchMode.externalApplication),
                        ),
                        const TextSpan(text: ' 및 '),
                        TextSpan(
                          text: '개인정보처리방침',
                          style: const TextStyle(color: Color(0xFF4A90D9), decoration: TextDecoration.underline),
                          recognizer: TapGestureRecognizer()
                            ..onTap = () => launchUrl(Uri.parse(AppConstants.privacyPolicyUrl), mode: LaunchMode.externalApplication),
                        ),
                        const TextSpan(text: '에 동의합니다.'),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 8),
                _CheckRow(
                  value: _isAdult,
                  onChanged: (v) => setState(() => _isAdult = v ?? false),
                  child: const Text('(필수) 본인은 만 19세 이상 성인입니다.', style: TextStyle(fontSize: 12, color: Colors.grey)),
                ),
                const SizedBox(height: 12),
              ],

              // ── 카카오 로그인 버튼 ────────────────────────────
              _loading
                  ? const Center(child: Padding(padding: EdgeInsets.symmetric(vertical: 14), child: CircularProgressIndicator()))
                  : GestureDetector(
                      onTap: _kakaoLogin,
                      child: Container(
                        height: 52,
                        decoration: BoxDecoration(
                          color: (!_hasLoggedInBefore && (!_agreed || !_isAdult))
                              ? Colors.grey.shade300
                              : const Color(0xFFFEE500),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(
                              Icons.chat_bubble,
                              size: 22,
                              color: (!_hasLoggedInBefore && (!_agreed || !_isAdult))
                                  ? Colors.grey
                                  : const Color(0xFF3C1E1E),
                            ),
                            const SizedBox(width: 8),
                            Text(
                              _hasLoggedInBefore ? '카카오로 로그인' : '카카오로 시작하기',
                              style: TextStyle(
                                fontSize: 16,
                                fontWeight: FontWeight.w600,
                                color: (!_hasLoggedInBefore && (!_agreed || !_isAdult))
                                    ? Colors.grey
                                    : const Color(0xFF3C1E1E),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),

              if (_hasLoggedInBefore && !_loading) ...[
                const SizedBox(height: 10),
                Center(
                  child: TextButton(
                    onPressed: () => _kakaoLogin(forceAccountSelect: true),
                    child: const Text('다른 카카오 계정으로 로그인', style: TextStyle(color: Colors.grey, fontSize: 13)),
                  ),
                ),
              ],
              const SizedBox(height: 16),
              if (AppConstants.devMode && !_loading)
                TextButton(
                  onPressed: _devLurkerLogin,
                  child: const Text('[DEV] 백엔드 연결 lurker 로그인', style: TextStyle(color: Colors.grey, fontSize: 12)),
                ),
              const SizedBox(height: 32),
            ],
          ),
        ),
      ),
    );
  }
}

// ── 체크박스 행 헬퍼 ─────────────────────────────────────────────

class _CheckRow extends StatelessWidget {
  final bool value;
  final ValueChanged<bool?> onChanged;
  final Widget child;

  const _CheckRow({required this.value, required this.onChanged, required this.child});

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Checkbox(value: value, onChanged: onChanged, visualDensity: VisualDensity.compact),
        Expanded(child: child),
      ],
    );
  }
}
