#!/bin/sh
# sfc-ed2 커밋 전 게이트 — scripts/check.sh 가 부른다.
#
# ⚠ 아직 빌드·번역이 없다(기계 작업 라운드 — 조사 단계). 지킬 수 있는 것만 본다:
#   원본 지문·내부 헤더 · 글꼴 표 추출 · 대본 후보 스캐너 재현. 게이트는 지금 고칠 수 있는 것만 실패로 친다.
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || PY=python3
T="$ROOT/games/sfc-ed2/tools"

echo "== sfc-ed2 =="

# ⏱ 단계별 걸린 시간(초) — 느린 단계를 눈으로 보려고 찍는다
T0=$(date +%s)
tick() { _n=$(date +%s); echo "  ⏱ $1 $((_n - T0))s"; T0=$_n; }

# 1. 원본 지문 + 내부 헤더(HiROM) + 체크섬 합
"$PY" "$T/common.py"
tick "common"

# 2. 글꼴 — 12×12 전각 글리프 색인 $9C 가 읽히는가(좌표·배열이 틀리면 형태가 깨진다)
"$PY" "$T/font.py" 0x9c >/dev/null
tick "font"

# 3. 대본 후보 스캐너 — 덩이 수가 흔들리면(코드 규칙·상한 변경) 운다
"$PY" "$T/scan_text.py" | head -1 | grep -q "덩이 2335개 · 글자 137,975"
tick "scan_text"

# 4. 대사 문법 — 메시지 단위 수·글자 수가 흔들리면(토큰 규칙 변경) 운다. 문법 밖에서 끊긴 덩이는 17(UI·코드 섞인 자리)
"$PY" "$T/script.py" | grep -q "메시지 단위 3,141개 · 전각 글자 137,035 · 문법 밖에서 끊긴 덩이 17"
tick "script"
"$PY" "$T/segs.py" | grep -q "글자 구간 4,051개"
tick "segs"

# 5. 빌드 — textmap 번역을 얹은 2MB 롬: 코드 패치 단언 · 무변경 구간 대조 · 헤더 체크섬 · 결정성(두 번 빌드 sha1 대조). 일본어·글리프 모자람은 실패(2026-10-12 부터 --strict 가 기본, 시험용은 --lenient)
"$PY" "$T/build.py" --twice | grep -q "sha1="
tick "build"

# 5a. 구조 대조 + 재배치 장부 — 원본·빌드의 모든 대사 구간에서 엔진이 밟는 제어 코드 열을 맞대고(어긋나면 다음 블록 호출이 막혀 대사가 빠진다 — ss-ed3 10-21), 빌드가 뽑은 장부(relocations.tsv)와 롬에서 따라간 재배치가 같은지·장부 밖 쓰기가 없는지 본다
"$PY" "$T/check_structure.py" | grep -q "어긋남 0 "
tick "check_structure"

# 5a2. 몬스터 이름 군 구조 — 4마리 미만 군의 빈 슬롯이 빈 이름으로 끝나는가(원판은 길이 0 칸을 채운다. 빠지면 다음 군 이름이 복사돼 군82 전투가 멈춘다 — 10-24)
MON=$("$PY" "$T/check_monsters.py")
printf '%s\n' "$MON" | grep -q "어긋남 0"
tick "check_monsters"
# 5a3. 몬스터 이름 번역 — 원판 바이트 그대로 남은 이름 0 · 제어 토큰 꼬리(「ガードD」 + `0C 80 7E 80`)가 붙은 이름도 번역되고 꼬리가 보존됐는가(일본어 런 검사·이름 검사가 못 보던 자리 — 10-24)
printf '%s\n' "$MON" | grep -q "원판 그대로 남은 이름 0 · 꼬리 잃은 이름 0"

# 5b. (제거 11-27) 번역 규칙 2-11·2-12 — 5c check_rules 가 같은 `check_ellipsis.walk` 를 부르므로 따로 돌리지 않는다

# 5c. 번역 규칙 항목별 정적 검사(1-1·1-3·1-7·2-1~2-5·2-11·2-12·3-5 + 조판 결과) — 「안 잰」 항목은 출력 끝에 적힌다
"$PY" "$T/check_rules.py" | grep -q "규칙 위반 0"
tick "check_rules"

# 5d. 정본 고유명사 × 조사(이/가·은/는·과/와·을/를) 받침 대조 — 우리 문안 전량(기존 검사가 못 보는 축)
"$PY" "$T/check_josa_nouns.py" | grep -q "받침 불일치 0"
tick "check_josa_nouns"

# 5e. 조판 지표 래칫(규칙 2-16 a~e) — 쪽 끝 고아 · 문장 중간 한 낱말 쪽 · 고아 부호 · 첫 칸 공백/넘침 · 굳은 명사구 갈림이 기준선보다 늘면 운다
"$PY" "$T/check_layout.py" | grep -q "지표 악화 0"
tick "check_layout"

# 5f. 조판 지문 — 공용 krwrap 이 바뀌어 이 게임 줄바꿈이 조용히 달라지면 운다(롬에 굽는 조판기 결과를 구역별 sha1 로). 문안·규칙을 의도적으로 바꿨을 때만 `typeset_fingerprint.py --game sfc-ed2 --freeze`(자동 갱신 금지)
"$PY" "$ROOT/scripts/check/typeset_fingerprint.py" --game sfc-ed2
tick "typeset_fingerprint"

# 5g. 마스터 판정 문안(공용 판정기 `scripts/check/master_rulings.py` + 어댑터 `tools/rulings_corpus.py`) — `master_rulings.json` 의 금지·필수 꼴이 문안 지도에 지켜지나(검수·재조판이 판정을 되돌리지 못하게 — ss-ed3 「로그 씨」 세 번 재발 10-29, 이 게임 란도 「정리해 버리고 있잖아!」 되돌림 10-30). 판정을 받으면 거기 한 줄을 더한다
"$PY" "$ROOT/scripts/check/master_rulings.py" --game sfc-ed2
tick "master_rulings"

# 5h. 경계 점검 — 롬 짝 표에서 원판과 맞댄다: 끼워 넣는 칸(이름·아이템 토큰) 앞 공백 · 쪽 넘김이 줄어 두 문장이 한 쪽에 붙음 · 원판 끝 개행 누락(마스터 10-30 「보물상자처럼 띄어쓰기·개행이 안 된 곳」, pce-ed1 결함 셋과 같은 부류). 5 에서 구운 롬을 읽는다
"$PY" "$T/check_boundaries.py"
tick "check_boundaries"

# 5i. 구운 롬 조판 전수 — 짝 표 한글 칸 전량(대사·전투·시스템)을 줄·쪽으로 세어 첫 칸 공백 · 고아 부호 · 빈 줄 · 부호 뒤 공백 · 낱말 속 접힘 · 넘침은 0, 쪽 분배(마지막 쪽 한 어절 · 쪽 끝 한 어절 · 창 줄 수 치우침)는 래칫(`typeset_rom_baseline.json`). 원판과 같은 꼴은 뺀다(마스터 10-31)
"$PY" "$T/check_typeset_rom.py"
tick "check_typeset_rom"

# 5j. 색 제어 코드(규칙 4-6) — 구간마다 원판과 색 열기·닫기 개수·순서 · 빈 범위 · 원판에 없던 쪽 가로지름 · 낱말 가운데 열림(닫기가 빠져 뒤 대사까지 번지는 꼴)
"$PY" "$T/check_color.py"
tick "check_color"

# 5j2. 구운 롬 색 코드 전수(마스터 11-11 「대사창 색상 잘못 들어간 것」) — 원판·한글 롬을 같은 걷기로 읽어 메시지마다 `$04`·`$18~$1F` 열이 같은지(구간 밖 머리·닫기만 든 구간 포함). 다음 대사로 색이 번지는 꼴은 코드가 빠질 때만 생긴다
"$PY" "$T/check_color_rom.py"
tick "check_color_rom"

# 5k. 화면 몫이던 조판 규칙 셋의 정적 점검(마스터 11-02) — 2-8 가운데 맞춤(오프닝·기도문 실제 픽셀 폭, 패딩으로 고칠 수 있는 어긋남 0) · 2-10 한 줄 문장이 두 줄로 쪼개진 곳(한도) · 2-13 쉼표(⑨ 짧은 앞 절 쉼표 0 · 짧은 연결 어미 뒤 쉼표 한도). 5 에서 구운 롬을 읽는다
"$PY" "$T/check_rules_static.py"
tick "check_rules_static"

# 5l. 말투·길이 경보(마스터 11-13) — 반말 말끝 + 높임 「-시-」 · 원문 대비 번역 길이 급감(문장 누락). 양성 대조를 먼저 돈다
"$PY" "$T/check_register.py" | grep -q "위반 0 "
tick "check_register"

# 5m. 원판 텍스트 사본 — 번역한 구간·칸의 원판 바이트가 제품 롬 어딘가에 남았나(마스터 11-17, PCE I 「맵별 레코드 안 대사 사본을 정상 진행이 읽어 장면이 일본어」). 알려진 옛 사본은 `orig_copies_baseline.json`, 새로 생기면 운다(양성 대조는 손으로 했다)
"$PY" "$T/check_orig_copies.py"
tick "check_orig_copies"

# 6. 글리프표 — 1,284자 길이 불변식(한 글자라도 빠지면 이후 색인이 전부 밀린다)
"$PY" "$T/glyphmap.py" | grep -q "글리프표 1284자"
tick "glyphmap"

