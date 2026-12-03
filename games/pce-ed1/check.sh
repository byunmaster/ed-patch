#!/bin/sh
# pce-ed1 커밋 전 게이트 — scripts/check.sh 가 부른다.
#
# 보는 것: **입력 지문 · 분모(씬 컨테이너 · 전투 컨테이너) · 빌드**.
# 빌드가 곧 절반이다 — 무변경 구간 대조 · 되읽기 · EDC/ECC 자기검증을 build.py 가 안에서 돌린다.
# 게이트는 **지금 고칠 수 있는 것**만 실패로 친다(루트 CLAUDE.md).
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY=python3
T="$ROOT/games/pce-ed1/tools"

echo "== pce-ed1 =="

# ⏱ 단계마다 걸린 초를 찍고(11-27 마스터 「조판공유」 — 느려진 단계가 보이게) 끝에 합계. set -e 라 실패는 그대로 게이트를 멈춘다.
GATE_T0=$(date +%s)
run() {
  _s=$(date +%s)
  "$@" && _r=0 || _r=$?
  printf '   ⏱ %ss  %s\n' "$(( $(date +%s) - _s ))" "$(basename "$2")"
  return "$_r"
}
trap 'printf "== pce-ed1 게이트 합계 %ss ==\n" "$(( $(date +%s) - GATE_T0 ))"' EXIT

# 1. 원본 지문 + IPL + 트랙 22 복제 — 소장본이나 섹터 모델이 바뀌면 여기서 죽는다
run "$PY" "$T/common.py"

# 2. 시나리오 컨테이너 — 24개 · 332블록 · 고유 220 · 13.3만 자 (+ 참조표 분모). 스캐너·디코더가 흔들리면 운다
run "$PY" "$T/containers.py" --check

# 3. 전투 컨테이너 — 6개 · 100블록 · 레코드 259 · 이름 224. 이름칸 파서가 흔들리면 운다
run "$PY" "$T/battle.py" --check

# 4. 조사 일치 — 주입 토큰(이름·아이템) 뒤에 고정 조사를 쓴 자리(P2 를 닫는 게이트)
run "$PY" "$T/check_josa.py"

# 4-a2. 정본 이름 뒤 조사 받침 — 명사 목록 기반 전수(우리 문안 전체 × 정본 이름 × 이/가·은/는·과/와·을/를, 10-18)
run "$PY" "$T/check_josa_names.py"
run "$PY" "$T/check_pua.py"

# 4-b. 사전 대조 — 원문의 정본 이름이 우리 줄에 정본 표기로 있나(라운드⑥ 닫힘 조건 「다른 표기 잔존 0」)
run "$PY" "$T/check_glossary.py"

# 4-c. 화면 일본어 0 — 대사 외 자리(메뉴·시스템·전투·HUD·배너)에 가나·한자가 남지 않았나
run "$PY" "$T/check_jp_left.py"

# 4-c2. 씬 번역 전체 재검증 — 일본어 잔존 · 글리프 · 조판 여섯 규칙(고아 부호 · 첫 칸 공백 · 빈 줄 · 낱말 가운데 끊김). 장 끝 카드는 verbatim 이라 ④ 를 안 댄다
run "$PY" "$T/scene_check.py"

# 4-c3. 포인터 목표 — 씬 블록 안 포인터(모든 16비트 값 후보)가 가리키는 글이 번역 단위 목록 밖이면 실패(10-18). 점프 피연산자와 붙은 런을 통째로 버리던 파서 구멍(대사 68개)이 이걸로 드러났다
run "$PY" "$T/check_ptr_targets.py"

# 4-d. 나레이션 싱크 — 음성 토막마다 자막 시간이 음성 길이 ±1.5초 안(늘린 뒤). 미해결은 OPEN_RUNS 에 사유와 함께
run "$PY" "$T/voice_sync.py" --check

# 4-d2. 부호 규칙 — 공통 번역 규칙 2-11(… 뒤 공백)·1-7(～ 뒤 마침표 금지)
run "$PY" "$T/typeset_check.py" --punct

# 4-d3. 줄·쪽 나눔 지표 — 공통 번역 규칙 2-16(a 쪽 끝 한 어절 고아 · b 문장 중간 한 낱말로 끝나는 쪽 · c 손 개행 · d 절째 내리면 들어가는데 쪼갠 줄 · e 띄어 쓴 이름이 갈림). 기준선(linebreak_baseline.json)보다 늘면 실패
run "$PY" "$T/linebreak_metrics.py" --check

# 4-d4. 글자색 옵코드 대조 — 원문의 색 켜기(1D)·되돌림(04)이 우리 조립에 같은 순서로 있나(10-30 마스터 QA — 켜기만 내고 끄기를 안 내서 해설 초록이 뒤 대사까지 번졌다)
run "$PY" "$T/check_style_ops.py"

# 4-d4b. 쪽 옵코드 중복 — 조립 결과에 글 없이 이어진 쪽 넘김(`05 05`)·원문에 없는 끝 쪽 넘김이 원문보다 많으면 실패(11-20 마스터 리버시 「아예 빈 대사창」 — 문안 끝 \\f 가 원문 옵코드와 겹쳐 ▽ 가 두 번)
run "$PY" "$T/check_page_ops.py"

# 4-d5. 원문 `01`(메시지 밖 줄바꿈)이 앞에 있는 화자 없는 창의 첫 쪽 줄 수 ≤ 원판 최대 — 「빈 줄 + 4줄」 넘침 방지(10-30)
run "$PY" "$T/check_ext_newline.py"

# 4-d6. 낫표 인용(『』·「」)이 원판 한 창이면 우리도 한 창 — 번역 문안에 원판의 쪽 나눔이 빠져 인용이 두 창에 걸치던 것(10-30)
run "$PY" "$T/check_quote_pages.py"

# 4-d7. 쪽 대기 종료 쌍 — 원문 메시지가 `05 06`·`05 07` 로 끝나면 우리 조립도 같은 쌍으로 끝나나(11-07 기능 투어: 상점 구매 확인이 키 대기 없이 지나갔다 — 번역문 끝 `\f` 없음 → 종료 앞 `05` 누락, 273 메시지)
run "$PY" "$T/check_page_waits.py"

# 4-d6a. 창 수 「적음」 — 우리 창 수 < 원문 창 수(번역이 원문 두 창을 한 창에 합친 것, 규칙 2-17·마스터 11-05). 「많음」(원문 한 창을 둘로)은 fit_one_scan 몫. 양성 대조가 먼저 돈다
run "$PY" "$T/check_window_count.py"
run "$PY" "$T/check_window_many.py"  # 창 수 「많음」 — 풀지 못한 메시지 기준선 래칫(script/window_many_baseline.json)
run "$PY" "$T/check_script_jumps.py"  # 스크립트 0F 가 메시지 한가운데로 드는 곳 — 래칫(기준선 script/jump_baseline.json)

# 4-d6b. 조판 전수(굽는 바이트) — 공통 번역 규칙 2-1~2-17·4-6 을 `translate.compose` 조립 바이트를 디코드한 쪽·줄에서 센다(씬 전 대사 · 전투 문구 · 시스템 조립 문장). 양성 대조(축마다 틀린 쪽 + 실제 글리프 표 종단)가
#       먼저 돈다 — 검출기가 죽으면 0 이 나오므로 실패. 기준선 `typeset_baked_baseline.json` 보다 늘면 실패(11-02)
run "$PY" "$T/check_baked_typeset.py"

# 4-d7. 마스터 판정 문안 잠금 — 검수·재번역이 판정을 되돌리지 못하게(master_rulings.json, 10-30 ss-ed3 「로그 씨」 세 번째 재발에서 전 게임 전수 대조)
run "$PY" "$T/check_master_rulings.py"
# 4-d7a. 말투·분량 경보 래칫(11-13) — 반말 줄에 듣는 이 높임 「-시-」 섞임 · 원문 대비 길이 급감(그대 금지는 master_rulings 가 건다). 새 경보는 검토해 고치거나 기준선에
run "$PY" "$T/check_register_alerts.py"
run "$PY" "$T/check_jp_punct.py"
# 4-d7b. 문장부호 전수(11-13) — ASCII/일본식 점·전각 ！？·ASCII ~·～.·… … …·문장 앞 … 뒤 공백·… 길이=round(원문 점/3). 음성 자막 줄은 고치지 않고 보류 목록(punct_voice_pending.json)만 — 새로 생기면 실패. 양성 대조 자가 시험
run "$PY" "$T/check_punct.py"

# 4-e. 자기 표 0 — 게임 폴더에 일본어 열쇠→한글 값 표가 새로 생기지 않았나(사전·정본에서 읽는다, 마스터 10-08)
run "$PY" "$T/check_own_tables.py"

# 5. 글리프 정본 — 코드가 세이브(BRAM)에 남으므로 순서를 못 흔든다. 새 글자는 덧붙이기만
run "$PY" "$T/freeze_glyphs.py" --check

# 6. 빌드 — 코드 패치 사전조건 · 시스템 문구 자리 · 컨테이너 재조립 · 무변경 대조 · 되읽기
run "$PY" "$T/build.py"

# 6-0. 낀 옵코드 점프 17곳 — 구운 롬의 블록을 실제로 풀어 점프를 따라 읽은 글이 정상 흐름의 꼬리와 같은가(정본 모델로는 롬 바이트에서만 깨지는 꼴을 놓친다, 11-06)
run "$PY" "$T/jump_readout.py"

# 6-0a. 🔴 메시지 밖 바이트 보존 — 구운 롬 씬 블록의 스크립트·코드 자리(메시지 밖) 바이트가 원판과 같은가. 번역 패치가 3바이트 옵코드(깃발 세트 `14` 등)의 피연산자를 바꾸면 실패
#       (11-22 마스터 「요르도 어부가 돌아오지 않아」 — 씬 106 `14 07 01` 의 `01` 이 빈 행 제거 패치에 걸려 `18` 이 됐다. 빌드·단위 시험은 통과했다)
run "$PY" "$T/check_gap_bytes.py"

# 6-0b. 🔴 공유 이름 호출(`10 lo hi`) 바로 뒤 한 글자 조사(を·の…)가 메시지로 열렸나 — 안 열리면 원판 가나가 우리 글리프로 엉뚱하게 그려진다(11-24 마스터 「아그니쟈 뒤에 일본어」, 씬 181)
run "$PY" "$T/check_name_kana.py"

# 6-0b2. 🔴 엔진이 숫자를 끼우는 조각 앞뒤 띄어쓰기(「그럼 452855 Gold만」, 규칙 1-5 · 마스터 11-25) — 수치 옵코드 뒤 「Gold…」 조각은 앞 공백, 그 앞 한글 낱말은 끝 공백
run "$PY" "$T/check_gold_space.py"

# 6-0b3. 🔴 공백 든 고유명사(울프 빌·모레스톤 공화국…)가 줄 끝에서 갈리지 않는가 — 조판기 TIE(마스터 11-25 「울프 빌 한 줄」)
run "$PY" "$T/check_tie_names.py"

# 6-0c. 🔴 캐시 15칸 씬 조각 뱅크 수 — 원판이 캐시 15칸을 요구하는 씬(120·123·126·130·131·144~154·156·166·168)이 든 컨테이너 조각은 3뱅크 이하여야 한다
#       (11-22 마스터 「바람의 탑 입장 안 됨 · 바즈눈 검은 화면」 — 제자리 쪽 4뱅크라 짝 적재가 조용히 실패했다. 빌드·단위 시험은 통과했다)
run "$PY" "$T/check_cache_pieces.py"

# 6-0b. 런타임 조립 글 — 구운 롬을 스크립트 VM(호출표 16·복귀 06·점프·조건)으로 따라가 **창 단위 글**을 뽑아 조각 경계 붙음(「으음.이건」·「어!?이」)·창/쪽 첫 칸 공백·이름반복을 센다.
#         조각 하나는 멀쩡하고 이은 글만 깨지는 꼴(11-18 마스터). 양성 대조가 먼저 돈다 · 기준선(script/runtime_text_baseline.json = 고칠 대상 목록)보다 늘면 실패
run "$PY" "$T/check_runtime_text.py"

# 6-a. 재배치 장부 — 빌드가 한 재배치(꼬리 이음·채움·스텁·이사 …)를 구조 대조(build.py → structure.py, 위반 = 빌드 실패)로 잡아 낸 장부와 커밋된
#       games/pce-ed1/relocations.tsv 를 비교한다. 장부에 없는 (블록, 종류)가 새로 생기면 실패(마스터 10-22 — 재배치 사고를 정적으로 막는다)
run "$PY" "$T/check_relocations.py"

# 6-a2. 컨테이너 밖 씬 블록 사본 — 원판 트랙에는 씬 블록 LZ 사본이 컨테이너 밖(맵 레코드 구역 등)에도 있고, 빌드가 그걸 안 고치면 그 길에서 미번역 장면이 뜬다(11-17 마스터: 2장 씬 54 — rel 1141).
#        기준선(`script/orphan_blocks_baseline.json`)은 **고칠 대상 목록**이다 — 새 사본이 생기면 실패, 고치면 목록을 줄이고(--freeze) 끝나면 --strict 로 올린다
run "$PY" "$T/check_orphan_blocks.py"

# 5-b. 바뀐 바이트 감사(밤샘 11, 11-08) — 원판 대비 바뀐 섹터를 구역별로 세어 기준선(`changed_bytes_baseline.json`)에 없던 구역이 바뀌거나 구역 변경이 10% 넘게 불어나면 실패.
#      의도한 변경이면 `check_changed_bytes.py --freeze` + devlog.
run "$PY" "$T/check_changed_bytes.py"

# 5-c. 음성 자막(비모달 ON) 쪽 시각 감사(11-08) — 제품 명세를 22씬 전부 뽑아 0.5초 미만 표시 쪽·앞 쪽보다 먼저 시작하는 쪽·마스터 열림 시각을 못 지키는 쪽이 있으면 실패.
run "$PY" "$T/check_on_pages.py"

# 6-b. 롬 전체 잔존 일본어 — 디스크를 직접 훑어 빌드가 안 바꾼 일본어 런(4자 이상)이 기준선(`script/coverage_baseline.json`) 밖에 생기면 실패(10-18).
#      기준선의 부류별 수는 `coverage_scan.py` 출력 — 「화면 문장 후보 — 미판정」 15런은 번역 대상일 수 있다
run "$PY" "$T/coverage_scan.py" --check

# 6-c. 구운 글리프 중복 — 롬에서 읽은 글리프 뱅크에 같은 비트맵 글자 쌍이 있으면 실패(10-20, 새턴에서 쉼표 꼬리 행이 잘려 쉼표 3,983곳이 마침표로 그려졌다)
run "$PY" "$T/check_glyph_dups.py"

# 6-d. 쓰이지 않는 글리프 — 정본 순서에 있는데 어느 문안·시스템·전투·이름·엔진 표에서도 안 쓰이는 글자가 있으면 실패(11-22 마스터 「!? 이건 합자야?」 — 합자 ‼ ⁉ 가 안 쓰이는데 구워지고 있었다)
run "$PY" "$T/check_dead_glyphs.py"

# 7. 조판 지문 — 공용(shared/text)이 이 게임의 줄바꿈을 흔들면 운다. 문안을 의도적으로 바꿨을 때만 --freeze
echo "-- 조판 지문 --"
run "$PY" "$ROOT/scripts/check/typeset_fingerprint.py" --game pce-ed1
