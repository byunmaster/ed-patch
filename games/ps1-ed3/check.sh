#!/bin/sh
# 이 게임의 커밋 전 게이트 — [kr] PS1 영웅전설 III·IV.
#
#   sh games/ps1-ed3/check.sh      (보통은 `sh scripts/check.sh` 가 부른다)
#
# ⚠ 아직 **이미지를 굽지 않는다**(정적 분석 단계). 그래서 1급 검사는 「빌드가 되나」가
#   아니라 **「대본을 읽는 전제가 그대로인가」**다 — 원본 지문 · 아카이브 규격 · 코드표.
#
# 🔴 이 게임의 뿌리 전제는 **문자 코드표**다. 표가 한 칸이라도 밀리면 빌드도 검사도 다
#    통과하고 **화면에서만** 드러난다(2026-09-03: 주인공이 「ジヤラオ」로 읽혔다).
set -eu

G=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$G/../.." && pwd)
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY=python3

fail=0
_gate_t0=$(date +%s)

# ⚠ 파이프는 종료 코드를 먹는다 — 출력을 먼저 받고 종료 코드를 따로 본다(ss-ed3 게이트와 같은 이유).
_run() {
  _gate=$1; _tail=$2; shift 2
  _t0=$(date +%s)
  _out=$("$@" 2>&1) && _rc=0 || _rc=$?
  _dt=$(( $(date +%s) - _t0 ))
  if [ "$_tail" -gt 0 ]; then
    # 🔴 `tail` 이 잘라 낸 앞부분의 🔴 줄은 **따로 올린다** — ss-ed1+2 에서 합계 줄이 가려져
    #    일본어가 남은 빌드가 초록으로 보였다(09-27 관리자 공통 점검).
    _n=$(printf '%s\n' "$_out" | wc -l)
    if [ "$_n" -gt "$_tail" ]; then
      printf '%s\n' "$_out" | head -n $((_n - _tail)) | grep '🔴' | sed 's/^/   /' || true
    fi
    printf '%s\n' "$_out" | tail -"$_tail" | sed 's/^/   /'
  else printf '%s\n' "$_out" | sed 's/^/   /'; fi
  # ⏱ 단계마다 걸린 시간(다음 점검용, 마스터 11-27) — 3초 미만은 소음이라 안 찍는다. 한 프로세스 러너는 안에서 따로 찍는다.
  [ "$_dt" -lt 3 ] || echo "   ⏱ ${_dt}s"
  [ "$_rc" -eq 0 ] || [ "$_gate" = warn ] || fail=1
}
run()  { _run gate "$@"; }
warn() { _run warn "$@"; }

# 원본이 없어도 도는 검사부터 — **여기가 늘 돌아야 하는 자리다.**
# (코드표·아카이브 규격의 회귀는 합성 입력으로 잡는다, 체크리스트 7)
echo "  ── 회귀 (원본 없이 돈다)"
run 0 "$PY" -m unittest discover -s "$G/tools/tests" -p "test_*.py"

if [ ! -d "$ROOT/originals/jp/ps1-ed3" ]; then
  echo "  ⏭ originals/jp/ps1-ed3 가 없다 — 원본이 필요한 검사는 건너뛴다"
  [ "$fail" -eq 0 ] && echo "  ✅ 통과(부분)" || echo "  🔴 실패"
  exit "$fail"
fi

echo "  ── 원본 지문 (오프셋이 결박된 그 덤프인가)"
run 0 "$PY" -c "
import sys; sys.path.insert(0, '$G/tools')
import common
for d in common.DISC_NAMES:
    common.verify_source(d)
    print(f'  {d}: 지문 ✓ · 파일 {len(common.iso_files(d)):,}')
"

echo "  ── 코드표가 대본을 얼마나 읽나"
# 🔴 게이트다 — 커버리지가 떨어졌다는 건 표가 밀렸거나 덤프 경계가 어긋났다는 뜻이다.
run 0 "$PY" "$G/tools/check_coverage.py" --disc ed3 --min 99.0

# ED4 는 활자 로제타로 표가 섰다(2026-09-03). ED3 보다 낮은 건 ED3 에 없는 한자 때문이다.
run 0 "$PY" "$G/tools/check_coverage.py" --disc ed4 --min 98.0

echo "  ── 폰트 레이아웃 (모양이 계산되는 글자로 검산)"
# 🔴 게이트다 — 저장 규약을 빠뜨리면 한자는 읽히는데 **한글이 무너진다**(실측).
#    ⚠ 규약이 **디스크마다 다르다**(`font.LAYOUT`) — 그래서 둘 다 잰다. ED3 규약으로 ED4 를
#      읽던 동안 「카나를 폰트 렌더로 확인했다」고 적혀 있었다(2026-09-03에 바로잡음).
run 0 "$PY" "$G/tools/check_font.py" --disc ed3
run 0 "$PY" "$G/tools/check_font.py" --disc ed4

echo "  ── 고유명사 정본이 원본과 맞나"
# 🔴 게이트다 — 「원본에 없는 항목」과 「한 표기가 원문 둘에」는 판단이 안 드는 사고다.
#    ⚠ 아직 안 옮긴 낱말은 **실패로 안 친다**(할 일이지 실패가 아니다).
run 0 "$PY" "$G/tools/check_glossary.py" --disc ed3
# ED4 정본 대조는 ps1-ed4 게이트로 옮김(10-24, 정본이 씬 대본 이름까지 담게 됨)

echo "  ── 정적 전수 한 프로세스 (조사 · 일본어 잔존 · 재조판 · 줄·쪽 지표 · 한 줄 문장 · 가운데 맞춤 · 이름 메아리 · 조판 규칙 · 변수 간격 · 말투 경보 · 문장부호 · 구운 조판 · 번역 정본 · 멤버 예산)"
# 🔴 게이트다 — 검사 열넷이 각자 정본 전량을 읽고 같은 창을 다시 조판하던 것(합 약 90초)을 **한 프로세스**에서 돌려 순수 함수 둘
#    (`typeset.reflow` · `script.load_effective`)을 기억한다(마스터 11-27 「조판 공유」). 디스크 캐시가 아니라 낡은 결과 재사용이 없다.
#    각 검사는 예전과 같은 코드·인자라 출력·종료 코드가 같다(단계 목록 `tools/gate_static.py:STEPS`). 단계마다 ⏱ 시간을 찍는다.
run 0 "$PY" "$G/tools/gate_static.py"
# 🔴 문안에 사용자 영역(PUA) 글자가 섞이면 실패 — 다른 기종 문안을 가져오다 딸려 온 자리표시 글자가 다른 글리프로 구워진다(10-18 md-ed2). 일부러 쓰는 것은 허용 목록.
run 0 "$PY" "$G/tools/check_pua.py"



echo "  ── 월드맵 패널 넘침(칸 수 안에 드는가)"
# 🔴 게이트다 — 패널 줄이 원판 칸을 넘으면 그 항목은 일본어로 남는다. (제어 열 보존은 build 가 서서 지킨다.)
run 0 "$PY" "$G/tools/check_panel.py" --disc ed3

echo "  ── 자기 표 0 (게임 폴더에 JP→KR 이름·라벨 표가 남았나)"
# 🔴 게이트다 — 사전·정본이 유일한 출처다(마스터 10-08). 스태프롤만 예외(게임마다 제작진이 다르다).
run 0 "$PY" "$G/tools/check_own_tables.py"


echo "  ── 마스터 판정 문안 (되돌림 방지 — master_rulings.json)"
# 🔴 게이트다 — 검수·재조판이 마스터 판정을 원문만 보고 되돌린 사고(ss-ed3 10-29: 「로그 씨」 세 번 · 「폐하」)를 막는다. 판정을 받으면 json 에 한 줄 더한다.
run 0 "$PY" scripts/check/master_rulings.py --game ps1-ed3

echo "  ── 재삽입 구조 (포인터가 다 풀리고 항등 재구축이 바이트 동일한가)"
# 🔴 게이트다 — 항등 재구축이 깨지면 우리 파서가 구조를 잘못 읽는 것이고,
#    그 상태로 문안을 넣으면 **조용히** 깨진다.
run 4 "$PY" "$G/tools/check_script.py" --disc ed3
# ED4 는 규격이 다르다 — 오프셋 표를 낀다(`scriptmap.LAYOUT_TABLE`). 색인이 그대로라
# **표만 다시 계산**하면 되고, 그래서 규격 멤버 전부가 길이 자유다.
run 4 "$PY" "$G/tools/check_script.py" --disc ed4

echo "  ── 대사 VM opcode 표"
# 🔴 게이트다 — 표가 달라졌다는 건 원본이 그 덤프가 아니거나 트리 해독이 바뀌었다는 뜻이다.
#    ⚠ 이건 **메시지 VM** 이다. 스크립트 구간의 데이터를 가진 **이벤트 VM** 은 아직 미지다.
run 3 "$PY" "$G/tools/opcodes.py" --disc ed3 --check

echo "  ── 조판 상수가 원본을 담나"
# 🔴 게이트다 — 상한이 원본보다 좁으면 우리 문안도 창 밖으로 나간다.
run 0 "$PY" "$G/tools/typeset.py" --disc ed3 --check
run 0 "$PY" "$G/tools/typeset.py" --disc ed4 --check

run 4 "$PY" "$G/tools/check_member_budget.py" --disc ed3
run 6 "$PY" "$G/tools/script.py" --disc ed4 --check

echo "  ── 그림 자리표 (글자가 박힌 그림이 그 자리인가)"
# 🔴 게이트다 — 자리는 「멤버 안 몇 번째 TIM 인가」라 `gmfz`·`tim` 을 고치면 밀린다.
#    밀린 채로 그리면 **엉뚱한 그림에 한글이 박힌다.** 크기까지 대조한다.
run 3 "$PY" "$G/tools/dump_tim.py" --disc ed3 --catalog

echo "  ── UI 문안 (원문 지문 · 길이)"
# 🔴 게이트다 — 표가 없는 자리는 **길이 고정**이라, 넘치면 그 문안이 통째로 안 들어간다.
#    ⚠ 진행률은 실패로 안 친다.
run 6 "$PY" "$G/tools/uitext.py" --disc ed3 --check
run 6 "$PY" "$G/tools/uitext.py" --disc ed4 --check

echo "  ── 글리프 자리 정본이 원본과 부딪히나"
# 🔴 게이트다 — 배정한 자리를 원본도 쓰면 **그 글자가 화면에서 바뀐다.**
#    ⚠ 「지금 계산한 배정과 정본이 다르다」는 경고지 실패가 아니다 — 다시 박으려면
#      이미 넣은 문안을 다시 구워야 하므로 사람이 판단한다.
run 4 "$PY" "$G/tools/hangul_map.py" --disc ed3 --check
run 4 "$PY" "$G/tools/hangul_map.py" --disc ed4 --check

echo "  ── 실행파일 낱말 표 (항등 재구축이 바이트 동일한가)"
# 🔴 게이트다 — 이 표는 **이름·메뉴·아이템이 사는 자리**다. 파서가 구조를 잘못 읽으면
#    문안을 넣는 순간 조용히 깨진다. 빈틈(표가 안 가리키는 문자열)을 넘어 움직이지 않는지도
#    여기서 같이 본다.
run 6 "$PY" "$G/tools/exetext.py" --disc ed3 --check
run 6 "$PY" "$G/tools/exetext.py" --disc ed4 --check

echo "  ── 실제 빌드 (시험 롬을 끝까지 굽는다 — 쓰기 단계에서만 나는 실패까지 잡는다)"
# 🔴 정적 검사기도 `--dry-run`(쓰기 직전에 돌려보낸다)도 **쓰기 단계에서만 나는 실패**는 못 본다(md-ed2 가 낡은 이미지를 초록으로 보고한 구멍,
#    10-18). 그래서 **낡은 이미지·`.failed`·`.part` 를 먼저 지우고** 시험 꼬리표(`test-gate`)로 실제로 굽는다. 종료 코드가 0 이 아니거나
#    · 산출물이 없거나 · 비었거나 · `.failed`/`.part` 가 남았으면 실패다. 이미지는 확인 뒤 지운다(칸을 안 채운다). 제품 롬은 글리프
#    정본이 아직 없어 못 굽는다(`--test` 가 가장 가까운 실빌드). 무거운 일이라 `heavy.sh` 로 줄을 선다. 약 2분.
_gd="$G/work/build/test-gate"
rm -rf "$_gd"
_bt0=$(date +%s)
_bout=$(ED_BUILD_TAG=test-gate sh "$ROOT/scripts/heavy.sh" "$PY" "$G/tools/build.py" --disc ed3 --test 2>&1) && _brc=0 || _brc=$?
printf '%s\n' "$_bout" | tail -3 | sed 's/^/   /'
echo "   ⏱ 실빌드 $(( $(date +%s) - _bt0 ))s (heavy 줄서기 포함)"
_bin=$(ls "$_gd"/*.bin 2>/dev/null | head -1 || true)
if [ "$_brc" -ne 0 ]; then echo "   🔴 빌드가 실패했다(rc $_brc)"; fail=1
elif [ -z "$_bin" ] || [ ! -s "$_bin" ]; then echo "   🔴 빌드가 성공했다는데 산출물이 없다"; fail=1
elif ls "$_gd"/*.failed "$_gd"/*.part >/dev/null 2>&1; then echo "   🔴 실패·미완 산출물이 남았다"; fail=1
else echo "   ✅ 실빌드 — $(sha1sum "$_bin" | cut -c1-12) · $(( $(wc -c < "$_bin") / 1048576 ))MB"
  # 구운 글꼴에서 서로 같은 그림인 글리프 쌍(쉼표=마침표 사고, ss-ed1+2 10-20) — 롬에서 읽어 센다
  "$PY" "$G/tools/check_glyph_dups.py" "$_bin" || fail=1
  # 🔴 구조 대조(마스터 10-22) — 원본과 구운 이미지의 대본 멤버를 **글자 바이트를 뺀 제어 구조**(스크립트 바이트·포인터 서수·조각 수·종결·꼬리 채움·숫자 표식)로
  #    한 블록씩 맞댄다. 재배치·채움이 다음 블록 호출을 막는 사고(ss-ed3 10-21 FF FF 채움)를 정적으로 잡는다. 장부 `relocations.tsv` 는 이 검사가 이미지에서 뽑는다
  #    (의도한 변화일 때만 `STRUCT_WRITE_LEDGER=1 sh scripts/check.sh` 로 다시 쓴다).
  "$PY" "$G/tools/check_structure.py" "$_bin" ${STRUCT_WRITE_LEDGER:+--write-ledger} || fail=1
  # 🔴 낱말 표 재삽입 대조(관리자 10-24, sfc-ed2 사고 — 이름 군의 길이 0 패딩을 빠뜨려 빈 슬롯이 다음 이름을 읽었다) — 실행파일 표를 원본과 항목마다 맞댄다(빈 항목·종결·별칭).
  "$PY" "$G/tools/check_table_padding.py" "$_bin" || fail=1
  # 🔴 구운 이미지 일본어 잔존(마스터 11-05 0.1.0 「화면 일본어 0」) — `check_jp_left` 는 정본(`script/`·`ui_*`·낱말)만 읽어 **이미지에 원문이 남았는지**를 못 본다.
  #    이미지에서 출발해 원본과 같은 5코드↑ 런을 센다(기준선 `image_residue_baseline.json` — 알려진 8곳). 늘면 실패.
  "$PY" "$G/tools/check_image_residue.py" --built "$_bin" || fail=1
  # 🔴 원문 사본(PCE I 사고, 관리자 11-17) — 대본 멤버 **밖**(다른 파일·덩어리)에 원판 대사 바이트가 그대로 남았나. 이미지 전체를 5코드 창으로 맞댄다(기준선 `image_copies_baseline.json` — 0).
  "$PY" "$G/tools/check_image_copies.py" --built "$_bin" || fail=1
  #    선택지 창 폭(마스터 11-06) — 이미지의 `3B` 열이 가장 긴 항목 폭에 맞는가.
  "$PY" "$G/tools/check_choice_cols.py" --built "$_bin" || fail=1
  "$PY" "$G/tools/check_free_refs.py" --built "$_bin" || fail=1
  "$PY" "$G/tools/check_exe_jp_left.py" --built "$_bin" || fail=1
fi
rm -rf "$_gd"

echo "  ── 조판 지문 (공용이 우리 줄바꿈을 조용히 흔들지 않나)"
# ⚠ **락도 관측 대장도 조판을 안 본다**(화자 + 창 본문만 해시). `tools/typeset.py` 가
#    `shared/text/krwrap.py` 를 직접 쓰므로, 같은 PS1 플랫폼인 ps1-ed1+2 를 흔든 공용
#    변경이 우리도 흔들 수 있다(실측 확인 2026-09-15 — krwrap 을 되돌리면 ed3 대사 구역
#    지문이 실제로 갈린다). 게이트가 아니다(문안을 바꾸면 당연히 뜬다) —
#    **안 바꿨는데 뜨면 `shared/` 를 의심한다.**
# ⚠ 헤드라인이 `tail -N` 에 잘리는 사고를 ps1-ed1+2 가 겪었다(2026-09-15) — 첫 줄 + 마지막
#    줄만 남긴다(성공 시 한 줄이라 awk 가 중복 없이 처리한다).
# 🔴 지문이 바뀌면 **rc 1** 이다(마스터 10-29 N4) — 파이프(`| awk`)가 rc 를 삼켜 경고로만 남던 것을 고쳤다.
#    출력을 파일로 받아 rc 를 따로 잡고, 실패면 `fail=1`.
_fpf=$(mktemp)
"$PY" "$ROOT/scripts/check/typeset_fingerprint.py" --game ps1-ed3 >"$_fpf" 2>&1 && _fprc=0 || _fprc=$?
awk 'NR==1{first=$0} {last=$0; n=NR} END{print first; if (n>1) print last}' "$_fpf" | sed 's/^/   /'
if [ "$_fprc" -ne 0 ]; then
  echo "   🔴 조판 지문이 바뀌었다(rc $_fprc) — 문안을 바꿨으면 --freeze, 안 바꿨으면 shared/ 를 의심한다"
  head -12 "$_fpf" | sed 's/^/   /'
  fail=1
fi
rm -f "$_fpf"

echo "  ⏱ 이 게임 게이트 합계 $(( $(date +%s) - _gate_t0 ))s"
if [ "$fail" -eq 0 ]; then echo "  ✅ 통과"; else echo "  🔴 실패"; fi
exit "$fail"
