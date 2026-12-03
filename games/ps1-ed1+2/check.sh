#!/bin/sh
# 이 게임의 커밋 전 게이트 — 빌드 + 화면에 나가는 것들.
#
#   sh games/ps1-ed1+2/check.sh      (보통은 `sh scripts/check.sh` 가 부른다)
#
# ⚠ **빌드만으로는 절반이다.** 빌드는 구조(무변경 구간·창 수·인자·확정 락)를 보고,
#   조판·이름창·표기는 못 본다. 둘을 갈라 두면 한쪽만 돌리게 되므로 여기서 묶는다.
# ⚠ 빌드가 실패하면 산출물이 `*.failed` 로 무효화되고 여기서 멈춘다 — 뒤 검사는
#   낡은 이미지를 보게 되므로 이어서 돌리지 않는다.
# ⚠ 게이트는 **지금 고칠 수 있는 것**만 실패로 친다. 「할 일」을 실패로 세우면 늘 빨간불이
#   되고, 늘 빨간불이면 아무도 안 본다(루트 CLAUDE.md).
#
# ⚠ 단위·회귀 테스트(`scripts/test.sh`)와 브랜치 범위 검사는 **여기 없다** — 레포 전역이라
#   `scripts/check.sh` 가 맡는다.
set -eu

G=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$G/../.." && pwd)
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY=python3
T="$G/tools"

# 단계별 시간 — 끝에 큰 순서로 찍는다(다음 점검용, 11-27). 공용 sh(dash)라 $SECONDS 대신 date.
TIMES=$(mktemp)
_t0=$(date +%s)
_ts=$_t0
mark() { _now=$(date +%s); echo "$((_now - _ts)) $1" >> "$TIMES"; _ts=$_now; }
# 후보 순회(조판 포함) 캐시 — 검사기 스무 곳이 같은 순회를 각자 만들던 것을 한 번만 만든다.
# 입력 지문(소스·정본·파생·공용 조판·원본·ED_*)이 같을 때만 재사용 — reinsert_kr_pilot.iter_candidates.
ED_CAND_CACHE=$(mktemp -d)
export ED_CAND_CACHE
trap 'rm -rf "$ED_CAND_CACHE" "$TIMES"' EXIT

# 🔴 핫픽스 대본(hotfix/script)이 있으면 **핫픽스를 덮은 빌드도 돈다**(11-12). 아래 빌드는 제품 태그라 오버레이를 안 읽는다 —
#   핫픽스 문안이 제어문자 센티널을 잃어 `fmt_drop` 으로 탈락해도(실측 11-12 ED1SCN4 도구점) 여기선 초록이었고, 핫픽스 롬을
#   굽는 순간에야 터졌다. 시험 꼬리표(`test-`)로 굽고(⚠ **제품 빌드보다 먼저** — 빌드가 `work/derived` 의 장부·중간물을 덮어써서, 핫픽스 빌드가 나중이면 아래 구조·되읽기 게이트가 제품 이미지를 핫픽스 상태의 중간물과 대조해 운다 11-12) 통과하면 칸을 지운다(실패 산출물은 `*.failed` 로 남아 원인을 본다).
if ls "$G"/hotfix/script/*.json >/dev/null 2>&1; then
  echo "  ── 핫픽스 덮은 빌드 (ED_HOTFIX=1 — 탈락 · 센티널 유실 · 구조 계약)"
  HFLOG=$(mktemp)
  if ED_HOTFIX=1 ED_BUILD_TAG=test-hotfix-gate "$PY" "$T/build.py" >"$HFLOG" 2>&1; then
    rm -rf "$G/work/build/test-hotfix-gate"
    echo "     ✅ 통과"
  else
    echo "  ❌ 핫픽스 덮은 빌드 실패 — ED_HOTFIX=1 ED_BUILD_TAG=test-hotfix-gate python3 games/ps1-ed1+2/tools/build.py — 끝 12줄:"
    grep -v '^[[:space:]]*$' "$HFLOG" | tail -12 | sed 's/^/        /'
    rm -f "$HFLOG"
    exit 1
  fi
  rm -f "$HFLOG"
  mark "핫픽스 빌드"
fi

echo "  ── 빌드 (구조 계약 · 무변경 구간 · 일본어 잔존 · 인자 센티널)"
"$PY" "$T/build.py" >/dev/null || { echo "  ❌ 빌드 실패 — python3 games/ps1-ed1+2/tools/build.py"; exit 1; }
echo "     ✅ 통과"
mark "제품 빌드"

# ⚠ **이름창·블록 경계는 정본으로 옮긴 씬만 본다.** 안 옮긴 씬은 아직 정발 배정이라 후보가
#   잔뜩 뜨는데, 그건 「실패」가 아니라 「할 일」이다.
SCN=$(ls "$G/script/" 2>/dev/null | sed -n 's/\(ED1SCN[0-9]*\)\.json/\1/p' | tr '\n' ' ')

fail=0
# 🔴 검사가 실패하면 **그 출력의 꼬리를 찍는다**(2026-10-07). 예전엔 `|| fail=1` 만 하고 요약 한 줄(`tail -1`)을 찍어서
#   검사기가 「✅ …」 요약으로 끝나면서 종료 코드만 1 인 경우(`check_speakers` 가 화자맵 어긋남 1건을 중간에 ❌ 로 찍고
#   끝줄은 ✅) 게이트가 **아무 이유도 없이** 빨간불이 됐다 — 盗賊 이름창 구멍이 그렇게 한참 가려졌다.
gate_fail() {
  fail=1
  echo "     ❌ $1 실패(종료 코드 ≠ 0) — 출력 끝 12줄:"
  printf '%s\n' "$2" | grep -v '^[[:space:]]*$' | tail -12 | sed 's/^/        /'
}
# 🔴 2026-09-12 까지 아래 다섯이 **있는데 게이트에 안 물려 있었다**(마스터 QA 로 발각).
#   초록불이 「없다」가 아니라 「아무도 안 본다」였다 — check_jp_left·check_scn_jp_left 는
#   화면·EXE 일본어 잔존, check_shop_verbs 는 매매 동사 뒤집힘, check_variants·
#   check_leader_variants 는 정발 변형이 한 창에 쏟아지는 자리. 다섯 다 지금 0이라
#   게이트로 세운다(루트 CLAUDE.md — 0 이 된 축을 보고로만 두면 다시 늘어도 안 보인다).
# 🔴 2026-09-14: check_window_frame 추가(040) — 온점 매달기가 창의 마지막 줄을 14.5슬롯
#   까지 늘렸는데 그 창이 이미 줄 수 리밋을 꽉 채운 자리(엔진이 부호만 다음 줄로 꺾어
#   창 틀이 갉힌다). 계측을 스크래치로 날리면 다음 사람이 또 잰다 — 늘 도는 축으로 남긴다.
# 🔴 2026-09-27: check_typeset_rules(씬 조판 ①~④) · check_prewrap_rules(런타임 줄넘김 ①~④·⑦·⑧,
#   ~90초 — 빌드 EXE 의 prewrap 을 통째로 실행한다) 추가. 둘 다 만들어 놓고 게이트에 안 물려 있었다.
# 🔴 2026-10-29: check_exe_ctrl_tokens 추가(마스터 「대사 색상코드 누락 점검」, pce-ed1 에서 색 전환 옵코드 누락 35메시지) — 실행파일 문자열의
#   %c(색 인자 자리)·%s·%d·제어 바이트 열을 원판과 짝지어 대조한다. 씬 블록은 아래 check_scn_structure 가 같은 일을 한다.
# 🔴 2026-10-22: check_scn_structure 추가(마스터 「재배치사고 막는 정적검사」) — 원본↔최종 이미지의 대사 블록을 글자 빼고
#   제어 코드 열로 짝지어 비교 + 포인터 착지 + 빈틈 + 재배치 장부(relocations.tsv) 일치. ss-ed3 에서 채움 바이트가
#   다음 블록 호출을 막아 첫 장면 대사가 빠진 사고(10-21)가 문안·조판 게이트로는 안 잡혀서다.
# 정발 한글 문장 대조 check_forbidden 은 게이트에서 뺐다(마스터 11-26) — 배포 전 docs/publishing.md 3번에서 한 번.
for t in check_own_tables check_ed2_sys_corpus check_ptr_target_coverage check_scn_structure check_exe_ctrl_tokens check_orig_breaks check_baked_typeset check_tail_cut check_register_alerts check_punct_marks check_terms check_spellings check_proper_nouns check_battle_wrap check_battle_grid_wrap check_punct check_ellipsis check_answer_aniyo check_name_echo check_onomatopoeia check_pointer_tables check_iso_layout check_readback check_movie_coverage check_card_centering check_window_nl check_log_register check_register_vs_jp check_jp_left check_scn_jp_left check_shop_verbs check_variants check_leader_variants check_window_frame check_scene_buf check_pointer_audit check_glyph_pairs check_jp_left_overlay check_hardcoded_ko check_ed2_stale_strcat check_battle_number_space check_typeset_rules check_prewrap_rules check_exe_data_tables check_blank_lines check_join_blocks check_hud_banner_centering check_card_lean check_orig_copies; do
  out=$("$PY" "$T/$t.py" 2>&1) || gate_fail "$t" "$out"
  echo "$out" | tail -3 | sed 's/^/     /'
  mark "$t"
done

# 마스터 판정 문안 잠금(10-30) — 공용 판정기(`scripts/check/master_rulings.py`) + 이 게임 말뭉치 어댑터(`tools/rulings_corpus.py`)
out=$("$PY" "$ROOT/scripts/check/master_rulings.py" --game ps1-ed1+2 2>&1) || gate_fail master_rulings "$out"
echo "$out" | tail -3 | sed 's/^/     /'
mark "master_rulings"

# 일본어 잔존 — ⚠ 탈락 없이도 원문이 남는 길이 **둘** 있다. ① 색 구간(`%c…%c`)을 못 채우면
# 그 구간이 원문 그대로 나간다(ED2 49블록 실측). ② **정본에 항목조차 없는 블록** — 순회가
# 번역표를 돌아 아예 안 보였다(8블록 실측 2026-08-19). 둘 다 구조 게이트는 초록이라 여기서만
# 잡힌다. ⚠ 요약은 검사기가 **맨 끝 한 줄**로 합쳐 낸다(중간에 진행 출력이 끼어든다).
out=$("$PY" "$T/check_jp_leak.py" 2>&1) || gate_fail check_jp_leak "$out"
echo "$out" | tail -1 | sed 's/^/     /'
mark "jp_leak ED1"
"$PY" "$T/check_jp_leak.py" --ed2 2>&1 | tail -1 | sed 's/^/     [ED2] /'
mark "jp_leak ED2"

# ED2 는 아직 재삽입 체인 밖이라 빌드가 문안을 안 본다 — 예행으로 대신 본다.
# ⚠ **게이트로 안 세운다**(exit 코드를 안 본다) — 제어런 재현 불가처럼 「지금 못 고치는」
# 자리가 섞여 있다. 수치가 나빠지면 사람이 본다. ED2 를 체인에 올리면 이 줄은 지운다.
"$PY" "$T/check_ed2_reinsert.py" -q 2>&1 | tail -1 | sed 's/^/     /'
mark "ed2_reinsert"

# 블록 경계 — 🔴 **ED2 도 게이트다**(2026-09-06). 예전엔 「ED2 를 체인에 올리자 붙음이
# 463곳 나왔고 그건 실패가 아니라 할 일」이라 보고만 했는데, **463곳은 08-17 에 다 닫혔고
# 지금 0이다.** 0 이 된 축을 보고로 두면 다시 늘어도 아무도 안 본다.
# shellcheck disable=SC2086
out=$("$PY" "$T/check_block_join.py" $SCN 2>&1) || gate_fail "check_block_join(ED1)" "$out"
echo "$out" | tail -1 | sed 's/^/     /'
mark "block_join ED1"
# shellcheck disable=SC2046
out=$("$PY" "$T/check_block_join.py" $(for i in $(seq 1 13); do echo -n "ED2SCN$i "; done) 2>&1) || gate_fail "check_block_join(ED2)" "$out"
echo "$out" | tail -1 | sed 's/^/     [ED2] /'
mark "block_join ED2"

# 조사 받침 일치 + 변수 뒤 병기. ⚠ **상주 게이트다** — 오타는 아직 화면에 안 나온 자리에
# 있다가 배정이 진행되며 하나씩 올라온다(실측 2026-08-17: 화면 코퍼스 0건인데 전량엔 3건).
out=$("$PY" "$T/check_josa_agreement.py" 2>&1) || gate_fail check_josa_agreement "$out"
echo "$out" | grep -E '✅|❌' | sed 's/^/     /'
mark "josa"

# line_dict.json 이름 층이 지금 사전과 갈렸나 — 🔴 **상주 게이트다**(2026-10-07, 새턴 세션).
# 사전이 바뀌어도 재수출을 안 돌리면 이 층은 안 따라오고, 새턴(유일한 소비자)에 옛 이름이
# 그대로 나간다(실측: 炎の剣·ガイド·バルアズス島·盗賊 판정 뒤에도 옛 값이 13자리씩 남아 있었다).
out=$("$PY" "$T/check_line_dict_names.py" 2>&1) || gate_fail check_line_dict_names "$out"
echo "$out" | sed 's/^/     /'
mark "line_dict_names"

# 같은 화자·같은 JP 인데 문안이 갈리는 자리 — ⚠ **게이트로 안 세운다**(늘 빨간불이 된다).
# 블록마다는 멀쩡하고 **블록 사이**만 깨지는 부류라 다른 게이트가 못 본다.
# 🔴 **--games 기본값이 ED1 하나라 이제까지 ED2 는 한 번도 안 봤다**(오늘의 여섯째 사례,
# 2026-09-13). 여기서 명시로 둘 다 준다.
"$PY" "$T/check_same_jp.py" --games ED1,ED2 2>&1 | grep -E '⚠|✅|ℹ' | sed 's/^/     /'
mark "same_jp"

# 조판 지문 — ⚠ **락도 관측 대장도 조판을 안 본다**(화자 + 창 본문만 해시). 줄바꿈 규칙을
# 건드리면 이미지는 바뀌는데 아무 알림도 안 뜬다. 플랫폼을 병행하면 그 구멍이 사고가 된다 —
# 다른 게임 작업 중 `shared/text/krwrap.py` 한 줄이 이 게임의 조판을 조용히 바꾼다.
# 게이트가 아니다(문안을 바꾸면 당연히 바뀐다) — **안 바꿨는데 뜨면 `shared/` 를 의심한다.**
# ⚠ **`tail -3` 로 헤드라인이 잘렸었다**(2026-09-15 관리자 지적) — 경보 첫 줄("⚠ 조판이
# 바뀐 씬 N")이 잘려 나가고 익명 해시 줄만 남아 "몇 씬이 바뀌었는지"가 안 보였다.
# 헤드라인 + 안내문(마지막 줄, 둘이 같은 줄이면 한 번만)만 남긴다 — `sed -n '1p;$p'` 는
# 성공 시(출력 1줄) 그 한 줄을 두 번 찍는다, awk 로 회피(중간 씬 목록은 직접 돌려서 본다).
"$PY" "$ROOT/scripts/check/typeset_fingerprint.py" 2>&1 \
  | awk 'NR==1{first=$0} {last=$0; n=NR} END{print first; if (n>1) print last}' \
  | sed 's/^/     /'
mark "typeset_fingerprint"

# 어투 혼용(존대↔해라체) — 게이트가 아니다(한 창에 두 상대가 섞이는 정당한 자리가 있다).
"$PY" "$T/check_speech_level.py" 2>&1 | head -2 | sed 's/^/     /'
mark "speech_level"

# 인물표 대조(말투 등급) — ⚠ **게이트가 아니다**(도구 자신의 설계: 등급은 상대·상황에 따라
# 정당하게 오르내린다, 사람이 본다). 그래도 매 커밋 보이게 배선한다 — 손으로만 돌리면
# 돌린 회차에만 보이고, 09-06 회차 뒤로 아무도 안 돌려 09-12 QA 까지 안 걸렸다.
"$PY" "$T/check_speaker_register.py" 2>&1 | tail -2 | sed 's/^/     /'
mark "speaker_register"

# 줄 갈림 잔여 — ⚠ **게이트가 아니다**(조판기가 못 고친 나머지라 「할 일」이지 「실패」가
# 아니다 — 폭 초과는 문안을 줄여야 하고, 하드개행 보호 블록은 사람이 다시 놓아야 한다).
# 늘어나는지만 매 커밋 본다.
"$PY" "$T/check_line_breaks.py" 2>&1 | tail -1 | sed 's/^/     /'
mark "line_breaks"

# 줄·쪽 나눔 지표(번역 규칙 2-16) — **래칫 게이트**: a·b·c·d 가 기준선(page_split_baseline.json)보다 늘면 실패.
out=$("$PY" "$T/check_page_split.py" 2>&1) || gate_fail check_page_split "$out"
echo "$out" | grep "줄·쪽 나눔 지표" | sed 's/^/     /'
mark "page_split"

if [ -n "$SCN" ]; then
  # shellcheck disable=SC2086
  out=$("$PY" "$T/check_speakers.py" $SCN 2>&1) || gate_fail check_speakers "$out"
mark "speakers"
  echo "$out" | tail -1 | sed 's/^/     /'
  echo "     (이름창은 정본 씬만: $SCN)"
fi

echo
"$PY" "$T/status.py"
mark status.py
echo "  ── 단계별 시간(큰 순 12) — 전체 $(( $(date +%s) - _t0 ))초"
sort -rn "$TIMES" | head -12 | sed 's/^/     /'
exit "$fail"
