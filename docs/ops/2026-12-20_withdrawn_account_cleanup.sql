-- 이미 탈퇴한 계정의 잔존 개인정보 일회성 정리 (PR #3 이전 탈퇴자 대상)
-- 작성: 2026-12-20 · 대상: Supabase SQL Editor (PostgreSQL)
--
-- 배경: PR #3 이전 탈퇴는 anon_id·닉네임·푸시 토큰만 지웠다. 그때 탈퇴한 계정에는
-- 자녀 정보, 알림장 캡처(이미지), DM, 알림, 차단·초대 기록, 학교 정보 등이 남아 있다.
-- 이 스크립트는 backend/app/services/account_deletion_service.py의 delete_account()와
-- 같은 처리를 SQL로 한 번에 적용한다.
--
-- 대상: users.anon_id가 'deleted_'로 시작하는 계정(탈퇴 표시)
-- 유지: 글·댓글·후기 본문, 좋아요·스크랩, 신고·경고 이력
--
-- 실행 순서
--   1) [1단계 미리보기]만 실행해 건수를 확인한다. (조회만, 변경 없음)
--   2) [2단계 정리]를 실행한다. 마지막 줄이 ROLLBACK이라 처음에는 아무것도 저장되지 않는다.
--      결과 건수가 1단계와 맞는지 확인한다.
--   3) 맞으면 마지막 ROLLBACK을 COMMIT으로 바꿔 다시 실행한다.
--   ※ 실행 전 Supabase 백업(Database → Backups) 시점을 확인해 둔다.

-- ============================================================
-- [1단계 미리보기] 조회만 한다
-- ============================================================
WITH w AS (SELECT id FROM users WHERE anon_id LIKE 'deleted\_%')
SELECT 'withdrawn_users'          AS item, count(*) FROM w
UNION ALL SELECT 'user_children',          count(*) FROM user_children          WHERE user_id IN (SELECT id FROM w)
UNION ALL SELECT 'auth_captures',          count(*) FROM auth_captures          WHERE user_id IN (SELECT id FROM w)
UNION ALL SELECT 'notifications(own)',     count(*) FROM notifications          WHERE user_id IN (SELECT id FROM w)
UNION ALL SELECT 'notification_prefs',     count(*) FROM notification_prefs     WHERE user_id IN (SELECT id FROM w)
UNION ALL SELECT 'user_fcm_tokens',        count(*) FROM user_fcm_tokens        WHERE user_id IN (SELECT id FROM w)
UNION ALL SELECT 'academy_review_unlocks', count(*) FROM academy_review_unlocks WHERE user_id IN (SELECT id FROM w)
UNION ALL SELECT 'conversations',          count(*) FROM conversations          WHERE user_a_id IN (SELECT id FROM w) OR user_b_id IN (SELECT id FROM w)
UNION ALL SELECT 'blocks',                 count(*) FROM blocks                 WHERE user_id IN (SELECT id FROM w) OR blocked_user_id IN (SELECT id FROM w)
UNION ALL SELECT 'invite_links(issued)',   count(*) FROM invite_links           WHERE issuer_id IN (SELECT id FROM w)
UNION ALL SELECT 'users_with_school_info', count(*) FROM users WHERE id IN (SELECT id FROM w)
                                             AND (school_code IS NOT NULL OR kakao_id IS NOT NULL OR region IS NOT NULL);

-- ============================================================
-- [2단계 정리] 처음엔 ROLLBACK 그대로 실행 → 건수 확인 후 COMMIT으로 바꿔 재실행
-- ============================================================
BEGIN;

CREATE TEMP TABLE w ON COMMIT DROP AS
  SELECT id FROM users WHERE anon_id LIKE 'deleted\_%';

-- FK(users.active_child_id → user_children) 먼저 끊기
UPDATE users SET active_child_id = NULL WHERE id IN (SELECT id FROM w);

-- 다른 사람 알림함의 탈퇴자 흔적: DM 알림, 비익명 댓글 알림
DELETE FROM notifications n
 WHERE n.type = 'dm'
   AND n.data->>'conversation_id' IN (
     SELECT c.id::text FROM conversations c
      WHERE c.user_a_id IN (SELECT id FROM w) OR c.user_b_id IN (SELECT id FROM w));
DELETE FROM notifications n
 WHERE n.type = 'comment'
   AND n.data->>'comment_id' IN (
     SELECT cm.id::text FROM comments cm
      WHERE cm.author_id IN (SELECT id FROM w) AND cm.is_anonymous IS NOT TRUE);

-- DM·차단·초대
DELETE FROM direct_messages WHERE conversation_id IN (
  SELECT id FROM conversations WHERE user_a_id IN (SELECT id FROM w) OR user_b_id IN (SELECT id FROM w));
DELETE FROM conversations WHERE user_a_id IN (SELECT id FROM w) OR user_b_id IN (SELECT id FROM w);
DELETE FROM blocks WHERE user_id IN (SELECT id FROM w) OR blocked_user_id IN (SELECT id FROM w);
DELETE FROM invite_link_uses WHERE user_id IN (SELECT id FROM w)
   OR invite_link_id IN (SELECT id FROM invite_links WHERE issuer_id IN (SELECT id FROM w));
UPDATE invite_links SET used_by = NULL WHERE used_by IN (SELECT id FROM w);
DELETE FROM invite_links WHERE issuer_id IN (SELECT id FROM w);

-- 본인 데이터
DELETE FROM academy_review_unlocks WHERE user_id IN (SELECT id FROM w);
DELETE FROM auth_captures          WHERE user_id IN (SELECT id FROM w);
DELETE FROM notifications          WHERE user_id IN (SELECT id FROM w);
DELETE FROM notification_prefs     WHERE user_id IN (SELECT id FROM w);
DELETE FROM user_fcm_tokens        WHERE user_id IN (SELECT id FROM w);
DELETE FROM user_children          WHERE user_id IN (SELECT id FROM w);
-- parent_verifications는 기존 탈퇴 처리에서 이미 삭제됨(당시 anon_id 기준)

-- 남는 글의 표시 이름·자녀 배지 제거 (익명 글은 그대로 — 탈퇴 사실이 드러나지 않게)
UPDATE posts SET child_ids = NULL WHERE author_id IN (SELECT id FROM w);
UPDATE posts           SET nickname_snapshot = '탈퇴한 사용자' WHERE author_id IN (SELECT id FROM w) AND is_anonymous IS NOT TRUE;
UPDATE comments        SET nickname_snapshot = '탈퇴한 사용자' WHERE author_id IN (SELECT id FROM w) AND is_anonymous IS NOT TRUE;
UPDATE academy_reviews SET nickname_snapshot = '탈퇴한 사용자' WHERE author_id IN (SELECT id FROM w) AND is_anonymous IS NOT TRUE;

-- users 행 식별 정보 제거
UPDATE users SET
  nickname = '탈퇴한 사용자', kakao_id = NULL, certified_nickname = NULL, school_short_name = NULL,
  region = NULL, school_code = NULL, school_name = NULL, grade = NULL, class_num = NULL,
  school_type = NULL, fcm_token = NULL, admin_username = NULL, admin_password_hash = NULL,
  last_login_at = NULL, is_banned = TRUE
 WHERE id IN (SELECT id FROM w);

-- 확인: 0이어야 정상
SELECT
  (SELECT count(*) FROM user_children WHERE user_id IN (SELECT id FROM w)) AS children_left,
  (SELECT count(*) FROM auth_captures WHERE user_id IN (SELECT id FROM w)) AS captures_left,
  (SELECT count(*) FROM users WHERE id IN (SELECT id FROM w) AND (kakao_id IS NOT NULL OR school_code IS NOT NULL)) AS identifiable_left;

ROLLBACK;  -- 확인 후 COMMIT 으로 바꿔 다시 실행
