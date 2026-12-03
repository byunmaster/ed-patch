"""sfc-ed1 렌더러 훅 — 대사 엔진이 대본 바이트를 읽는 **한 자리**를 가로채 한글을 그린다.

설계 근거는 `docs/status.md` 13.5(실기 특정). 요지:
  · `$02:DE0B  JSR $E784` 가 「대본에서 다음 바이트를 읽어 A 로」다 — 40군데 중 **여기 하나만** 바꾼다
  · 우리가 돌려준 바이트를 엔진이 칸 배열 `$0305,X` 에 넣고 `JSL $02B07B` 로 타일로 바꾼다.
    한 자 = 타일 `t` + `t+$10` 이고 **우리 글리프 규약이 정확히 그것**이라 그리기 루프는 안 고친다
  · 한글은 2바이트(`[선두][색인]`)다. 훅이 색인을 **슬롯 코드 한 바이트**로 바꿔 준다 —
    슬롯 = 「타일을 덮어써도 되는 글자 코드」(`tools/tiles.py`), 글리프는 NMI 에서 그 타일에 올린다

세 조각이다:
  1. `$02:FE52` 트램펄린 — `JSL` 로 확장 뱅크의 훅을 부르고 `RTS`(원본 `JSR` 과 크기가 같다)
  2. 확장 뱅크 `$3F:8000` — 훅 본체 + 표(선두·슬롯·조사·받침) + NMI 큐 비우기
  3. `$00:FF20` — NMI 의 `JSR $ACA9` 를 감싸 큐 비우기를 덧붙인다(빈 자리 160B)

글리프는 `$3D:8000` 에 **2bpp 32B/자**(위 타일 16B + 아래 16B, 평면1 = $FF — 원본 적재 규약)로
색인 순서대로 눕는다. VRAM 워드 = `$1000 + 8×타일`($00:91F5 실측).

⚠ VRAM 쓰기는 NMI 안에서만 한다(그 시점엔 강제 블랭크가 켜져 있다 — `$00:A9EC`).
⚠ 큐가 넘치면 **가장 오래된 것을 덮는다** — 한 프레임에 16자를 넘겨 그리는 경로는 없다.

**오프닝(D1)은 네 번째 문이다**(`docs/status.md` 13절, 2026-09-15/16 실기 특정) — 대사 엔진과
**완전히 다른 경로**(`$1E:DF44`, 인라인 `LDA [$23],y`)라 트램펄린 없이 `JSL open_fetch` 로
직접 간다. 같은 코드→타일 표(`$03:F3EC`)·같은 `JSL $02:B07B` 변환을 쓰지만 **패턴 메모리가
워드 `$3000`**(인게임은 `$1000`)이라 완전히 딴 자리다 — 그래서 슬롯 코드는 **공유**하되 큐
항목마다 컨텍스트 한 바이트(`Q_CTX`)를 더 실어 `upload()` 가 베이스를 가른다. NMI 큐 비우기도
같은 것 하나를 그대로 쓴다(오프닝·인게임은 동시에 안 돌아 충돌하지 않는다).
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import text  # noqa: I001  (common 보다 먼저 — shared/text 와 이름이 겹친다)
import common
import encode
import hook_vwf
import tiles
from asm65816 import Asm

BUF_VWF = hook_vwf.BUF  # 합성 칸 버퍼(WRAM `$7E:E100~`)
HOOK_BANK = 0x3F  # 훅 코드 + 표
GLYPH_BANK = 0x3D  # 글리프 2bpp 32B/자
DICT_BANK = 0x3E  # 사전·전투 UI 문자열(`tools/dicts.py`·`battle_ui.py`)
GLYPH_BASE = (GLYPH_BANK << 16) | 0x8000
GLYPH_BANK2 = 0x3C  # 둘째 글리프 뱅크 — 색인 1,024~2,047(마스터 10-11: 1,024 에 닿으면 둘째 뱅크로)
GLYPH_BASE2 = (GLYPH_BANK2 << 16) | 0x8000
GLYPH_BASE2_X = GLYPH_BANK2 << 16  # X(=색인×32 ≥ $8000)를 더하면 뱅크 안 $8000~ 으로 떨어진다
GLYPH_MAX = 2048  # 뱅크 둘
HOOK_ORG = 0x8000
TRAMPOLINE = 0x02FE52  # 뱅크 $02 빈 자리 430B
CALL_SITE = 0x02DE0B  # JSR $E784 → JSR $FE52
# 🔴 **빠름·멈춤(과 A 연타 skip)에선 엔진이 글자마다 창을 화면에 올리지 않는다**(`$02:DF4A` — 속도 ≥2 거나 `$1772`≠0 이면
#    `JSR $F1AD`(→ `$00:960B` DMA)를 건너뛰고 `JMP $DF74`). 쪽이 넘어가면 엔진은 칸 배열(`$0305`)만 비우고, **화면(타일맵)엔
#    앞 쪽이 그대로 남은 채** 새 글자를 친다 — 글자마다 `$02:B07B` 가 칸 배열 전체를 타일 표(`$010C`)로 다시 바꾸지만 그걸 VRAM 에
#    올리는 건 쪽 끝 플러시뿐이다. 원판은 글꼴 타일이 정적이라 그동안 앞 쪽이 멀쩡히 보였지만, 우리 동적 슬롯은 새 글자가 올라올
#    때마다 **화면에 보이는 앞 쪽의 타일을 덮는다**(2026-10-12 실측: 인트로 라이아스 쪽 넘김 — 열 글자째에서 「라이아스」→「라 ㅇ 아스」).
# ❌ 첫 번째 해법(10-12) — **쪽의 첫 글자를 친 직후 한 번 플러시**(`$02:DF56` 트램펄린)는 앞 쪽을 지웠지만 **「빈 창 + 첫 글자」가 쪽
#    끝 플러시까지 화면에 남았다**(마스터 10-17 「빠름이면 첫글자가 먼저 나오고 딜레이 뒤 문장이 노출, 원본은 안 그랬다」 — 5% 속도로
#    프레임 단위 실측: 새 쪽에서 「잠」 한 글자만 뜬 채 ~6프레임). 원판은 앞 쪽이 그대로 있다가 새 쪽이 한꺼번에 뜬다. **걷었다.**
# ✅ 지금 해법(10-17) — **쪽 지우기 직전 스냅**: `$02:E327`(`LDA $1777 / BNE` — 칸 배열을 `$10` 으로 지우는 쪽 시작 처리)의 `LDA $1777`
#    을 `JSR $FE80`(스텁 `JSL pagesnap / LDA $1777 / RTS`)으로 돌려, 지우기 **직전** 칸 배열(= 아직 화면에 있는 앞 쪽)을 `V_PREV` 로
#    복사한다. 슬롯 배정(`alloc`·`vwf_newslot`)이 `vwf_live` 로 `V_PREV` 의 슬롯을 건너뛰므로 새 글자가 앞 쪽 타일을 덮지 않는다.
#    플러시가 필요 없다. (슬롯이 모자라면 한 바퀴 뒤 **앞 쪽** 보호만 포기한다(`V_LM`) — 앞 쪽 끝 글자가 잠깐 깨질 수 있다. 지금 쪽 칸은 끝까지 지킨다.)
INVAL_SITE = 0x00AB85  # `$00:AB54`(VRAM 블록 전송) 안 `LDX $1026 / STX $2116`(6B) → `JSL inval_blk` + NOP×2
INVAL_ORIG = bytes.fromhex("ae2610" "8e1621")
TABLESEL_SITE = 0x02B08A  # `$02:B07B`(칸 배열 → 타일 워드 표) 안: `LDA #$03 / STA $08 / ASL $06 / ROL $07 / LDA $06 / CLC / ADC #$EC / STA $06 / LDA $07 / ADC #$F3 / STA $07`(28B)
TABLESEL_ORIG = bytes.fromhex("a9038d0800" "0e060 02e0700".replace(" ","") + "ad06001869ec8d0600ad070069f38d0700")
SNAP_SITE = 0x02E327
SNAP_SITE_ORIG = bytes([0xAD, 0x77, 0x17])  # LDA $1777
# 🔴 쪽 첫머리의 개행(10-18 전투 일괄에서 발견): 원판 개행 핸들러(`$02:DE4C`)는 `$173B` 로 줄 번호를 **나눗셈**으로 구하는데 쪽을 막 지운 뒤 값이 `$FF`(=255)
#    라 줄 15 로 읽혀 다음 칸이 16(첫 줄 맨 끝)이 된다 → 「↵{이름}…」으로 시작하는 문안(6004 「…에게 N의 피해!」·6026)이 이름 첫 글자를 윗줄 끝에 떨군다
#    (「로 / 우에게 39의 피해!」). 원판 가나도 같은 자리라 원판 결함이지만 한글에선 이름이 쪼개져 눈에 띈다. `LDA $173B` 를 스텁으로 돌려 `$FF` 면 0 을 준다 → 개행이 둘째 줄 머리로.
NL_SITE = 0x02DE55
NL_SITE_ORIG = bytes([0xAD, 0x3B, 0x17])  # LDA $173B
NL_STUB = 0x02FE88  # LDA $173B / CMP #$FF / BNE +2 / LDA #$00 / RTS (10B)
NL_STUB_BYTES = bytes([0xAD, 0x3B, 0x17, 0xC9, 0xFF, 0xD0, 0x02, 0xA9, 0x00, 0x60])
# 🔴 **파티 치환 `{D8}` 은 엔진이 이름 뒤에 가나 「たち」 코드 `$20 $21` 을 직접 붙인다**(`$02:E081` — 사전 버퍼에 이름을 옮긴 뒤 두 바이트 + `$FF`). 가나 코드라
#    우리 글꼴 슬롯 자리가 돼 「세리오스ㅅ다는」 으로 깨졌다(qa 10-19, 강제 전투 m208A 실화면). 그 자리를 **한글 「 일행」(공백 + 2바이트 둘)** 으로 갈아 끼운다
#    — 빈 자리(`$02:FF00`)의 스텁이 같은 바이트들을 쓰고 `$E0C3` 으로 돌아간다. 글리프 색인은 빌드 때 `rep` 에서 읽는다.
SUFFIX_SITE = 0x02E081
SUFFIX_ORIG = bytes.fromhex("a9209d4c17a9219d4d17a9ff9d4e178031")  # 17B: たち 둘 + FF + BRA $E0C3
SUFFIX_STUB = 0x02FF00
SUFFIX_TEXT = " 일행"
SNAP_STUB = 0x02FE80  # JSL pagesnap / LDA $1777 / RTS (8B) — 원래 자리가 돌려주던 플래그(Z)를 그대로 돌려준다
# 🔴 **글자가 들어오는 문은 둘이다**(2026-09-07 실측). `$02:DDEE` 가 사전 버퍼가 켜져 있으면
# 대본 대신 **버퍼**에서 한 바이트를 집어 같은 `$173A` 로 보낸다:
#     $DDF9  LDA $174C,X / CMP #$FF / BNE $DE0E     ← 두 번째 문
#     $DE0B  JSR $E784   / STA $173A                ← 첫 번째 문(위)
# 대본만 훅하면 **사전 문자열(이름·아이템·시스템 문장)의 한글이 통째로 안 풀린다** — 색인 바이트가
# 그대로 제어코드로 읽혀 인트로가 멈췄다. 크기가 같아 `JSR` 로 갈아 끼울 수 있다.
BUF_TRAMPOLINE = 0x02FE57
BUF_CALL_SITE = 0x02DDF9  # LDA $174C,X → JSR $FE57 (셋 다 3바이트)
BUF_CURSOR = 0x176B  # 사전 버퍼 읽기 커서($02:DDF3 이 올린다)
BUF_BASE = 0x174C  # 사전 문자열 버퍼 — `$176A` 가 켜져 있는 동안만 읽는다
# 🔴 **넷째 문 — 메뉴는 사전을 아예 안 거친다**(2026-09-07 실측: 사전 뱅크에 읽기 BP 를 걸고
# 도구 목록을 열었는데 **한 번도 안 걸렸다**). 아이템·장비 이름을 그리는 세 창은 아이템 표
# `$03:EF73` 을 **직접 long,X 로 읽어** 문자열을 **칸 배열 `$0305,Y` 에 그대로 복사한다** —
# `$173A` 를 안 거치므로 앞의 두 훅이 닿지 않는다. 셋 다 **똑같은 33바이트 덩이**다:
#     LDA $03EF73,X → $06 / LDA $03EF74,X → $07 / LDA #$03 → $08
#     LDY #$00 : LDA [$06],Y : CMP #$FF : BEQ 끝 : STA $0305,Y : INY : BRA
# ⚠ 끝나면 **Y 가 채운 칸 수**여야 한다 — 뒤에 오는 `CPY #$09/$0A/$0F` 패딩 루프가 그걸 쓴다.
# ⇒ 덩이를 통째로 우리 루틴 호출로 갈아 끼운다(`JSR` + `JMP 패딩`). 한글은 두 바이트를 한 칸으로 접는다.
NAME_TRAMPOLINE = 0x02FE5C
NAME_SITES = [  # (덩이 시작, 패딩 루프 = 끝난 뒤 갈 자리)
    (0x02B10F, 0x02B132),
    (0x02B18C, 0x02B1AD),
    (0x02B387, 0x02B3A8),
]
NAME_BLOCK = 33  # 세 자리 모두 같은 길이
# 🔴 **다섯째 문 — `MVN`.** 전투 커맨드·파티 이름 여덟(13칸 고정)은 바이트를 훑는 자리가 아예
# 없다. `$02:A2DB` 가 `LDX $0006 / LDY #$0305 / LDA #$000C / MVN $02,$00` 로 **13바이트를 칸
# 배열에 통째로 옮긴다** — 한 바이트 = 한 칸이 전제라 두 바이트 한글이 못 산다.
# ⇒ 전송 자체를 우리 루프로 갈아 끼운다. ⚠ 끝나고 **DB = $00**(원본 MVN 이 남기는 값)이어야 한다.
# 자리가 **둘**이다(2026-09-07 실측) — 파티 이름 여덟(13칸)과 **타이틀 메뉴 세 줄(12칸)**.
# 둘 다 `LDX $0006 / LDY #$0305 / LDA #길이−1 / MVN $02,$00` 로 똑같이 생겼다.
# ⇒ **`MVN` 세 바이트만** `JSR` 로 갈아 끼운다(크기가 같다). 칸 수는 **호출자가 이미 A 에 넣어 준다**
#   (`LDA #$000C` / `#$000B`) — 그래서 자리마다 상수를 안 든다.
MVN_SITES = [
    (0x02A2E4, 0x02A2DE),  # 전투 커맨드·파티 이름 (13칸)
    (0x02A620, 0x02A61A),  # 타이틀 메뉴 세 줄 (12칸)
    (0x02A3A8, 0x02A3A2),  # 메시지 속도 창 サクサク/ドキドキ (4칸) — 2026-09-08
    (0x02A400, 0x02A3FA),  # 확인 창 はい/いいえ (3칸) — 2026-09-08
    (0x02A456, 0x02A450),  # 자동 전투 취소 창 にげる/せってい (4칸) — 2026-10-08
    (0x02A4AE, 0x02A4A8),  # 패배 뒤 선택 창 さいごにでた…/たたかいの… (15칸) — 2026-10-10
    (0x02ADFA, 0x02ADF4),  # A4 전투 설정 창 라벨 (6줄×10칸) — 2026-09-15, 라이브 BP 로 확인
    (
        0x02AF3C,
        0x02AF36,
    ),  # A3 시스템 설정 창 값 (8옵션, 스트라이드 ASM ×4 확장과 함께) — 2026-09-15
]  # (MVN, 앞의 `LDY #$0305`)
MVN_LEN = 3
A4V_MVN = 0x02ADD7  # A4 값 MVN(목적지 `LDY #$030F`) → `JSR A4V_TRAMPOLINE` → `name13_v`
A4V_LDY = 0x02ADD1
A4V_TRAMPOLINE = 0x02FE75
NAME13_TRAMPOLINE = 0x02FE61
# 🔴 **여섯째 문 — 지명.** `$02:A67F`(표 `$A793`)·`$02:A6DB`(표 `$A8B1` — **필드 HUD 지명**, 2026-09-27 실행 BP 로
#    확인: 로드 뒤 HUD 를 그리는 건 `placecopy_b` 다. 처음엔 거꾸로 적었다)이 맵ID 로 지명 포인터를 집어 10칸을
# **바이트 그대로** `$0305` 에 옮긴다(A5 「운겠다터저속태사」·A6③). 포인터를 집는 `LDA 표,X` 부터 복사 루프
# 끝까지를 `JSR 트램펄린`(→ `placecopy_*`) + `SEP #$30`(원래 루프가 8비트 색인으로 끝난다) + `JMP 패딩`으로.
PLACE_SITES = [  # (덩이 시작 = `LDA 표,X`, 패딩 루프, 트램펄린, 라벨, 원본 첫 4바이트)
    (0x02A68D, 0x02A6B0, 0x02FE66, "placecopy_a", bytes([0xBF, 0x93, 0xA7, 0x02])),
    (0x02A6E9, 0x02A70C, 0x02FE6B, "placecopy_b", bytes([0xBF, 0xB1, 0xA8, 0x02])),
    # 로드 메뉴 슬롯 목록(A5) — 같은 표(`$A8B1`)를 칸 `$030B` 에(공백은 건너뛰며) 쓴다. 패딩 루프가 없어
    # 곧장 `JSL $02:B07B` 로 간다.
    (0x02A5A8, 0x02A5CF, 0x02FE70, "placecopy_c", bytes([0xBF, 0xB1, 0xA8, 0x02])),
    # 필드 주문 목록(B2) — 주문 표 `$03:EEDD` 를 같은 꼴로 `$0305` 에 옮기고 레벨 숫자를 붙여 5칸으로 채운다
    # (2026-09-26 실기, 칸 배열 쓰기 BP). 한글 표는 `dicts.bake_runtime` 이 만든다.
    # 필드 「워프의 날개」 도착지 목록 — 맵 번호 → 문자열 표 `$02:AA3E`(48) 를 `$0305` 에 옮긴다(원판 가나 이름이 한글 시트로 뭉개져 목록이 깨졌다, 마스터 11-28). 왼쪽 맞춤 표 e
    (0x02A745, 0x02A766, 0x02FE97, "placecopy_e", bytes([0xBF, 0x3E, 0xAA, 0x02])),
    (0x02AFCC, 0x02AFED, 0x02FE7A, "spellcopy", bytes([0xBF, 0xDD, 0xEE, 0x03])),
    # 상점 주문 목록(오레아 `$0B:FE88` → `JSL $02:8038` 창 0x18) — `$02:A1CD` 는 위와 **글자까지 같은 복사 덩이**다(주문 표 `$03:EEDD` → `$0305`).
    # 이걸 안 고쳐 원판 가나 이름이 한글 시트로 그려져 반폭 조각으로 뭉개졌다(2026-10-21 qa 「에가2·회비1」). 같은 트램펄린·같은 훅을 쓴다.
    (0x02A1CD, 0x02A1EE, 0x02FE7A, "spellcopy", bytes([0xBF, 0xDD, 0xEE, 0x03])),
]
PLACE_D_TRAMP = 0x02FE92  # 뱅크 $02 빈 자리(NL_STUB 뒤 110B) 5B — 다른 트램펄린(FE52~FE88·A4V FE75)과 겹치지 않는다
CELL_BASE = 0x000305  # `LDY #$0305` — 패치할 때 자리마다 확인한다
CELLS = 0x000305  # 칸 배열(WRAM 미러) — long 으로 써서 DB 에 안 기댄다
NMI_CALL = 0x00AA00  # NMI 의 JSR $ACA9 → JSR (우리 스텁)
NMI_STUB = 0x00FF20  # 뱅크 $00 빈 자리 160B
NMI_ORIG = 0xACA9
QN = 16  # 글리프 큐 칸 수(2의 거듭제곱)
DRAIN_MAX = 8  # 한 프레임에 올릴 글리프 수 — 32B×2 씩이라 여유 있다
# 🔴 슬롯 한도(2026-10-20 qa 「기다 . 주시옵소서」): 한 쪽이 쓰는 슬롯은 합성 칸 수(칸 배열 17×4 = 68)가 상한이고, 거기에 고정 칸(HUD 지명·파티 이름 — 실측 최대 2, 메뉴에선 더)을
#    예산으로 얹은 값이 슬롯 수 안에 들어야 **지금 쪽은 반드시 자기 슬롯을 갖는다**(앞 쪽 사본 보호는 `V_LM` 2단계로 양보). 넘으면 빌드가 선다.
PAGE_CELLS = 68
LIST_N = 48  # 목록 이름 글자 링 길이(`V_LIST`). 11-29 에 76 으로 늘려 봤으나 링이 풀(150)을 영구히 잠가 모드 0 배정이 더 자주 실패한다고 보아 되돌렸다
PIN_BUDGET = 32
PHASE2 = os.environ.get("ED_NO_PHASE2") != "1"  # 조사용: 2단계 배정을 끄고 옛 동작(한 바퀴 실패 시 그냥 뺏기)과 대조한다 — 시험 빌드 전용


def slot_budget_problems(nslot: int) -> list[str]:
    need = PAGE_CELLS + PIN_BUDGET
    return [f"슬롯 {nslot}개 < 쪽 칸 {PAGE_CELLS} + 고정 칸 예산 {PIN_BUDGET} = {need} — 지금 쪽이 슬롯을 뺏긴다"] if nslot < need else []


REALLOC_MARGIN = 20  # 캐시 히트인데 남은 수명이 이만큼 미만이면 새 슬롯으로 옮긴다(`alloc` 주석)

# 🔴 **여섯째 문 — 오프닝(D1)은 인게임과 완전히 다른 경로다**(2026-09-15 실기 확정, status 13절).
# `$1E:DF44 LDA [$23],y / INY / STY $1B44`(6B, 인라인 — JSR 을 거치지 않는다)가 대본에서 다음
# 바이트를 읽는 자리다. 검사 셋(`$CF`/`$E0`/`$FF`)만 알아서 우리 2바이트 선두를 모른다.
# ⇒ 6바이트를 통째로 `JSL open_fetch` + `NOP`×2 로 갈아 끼운다(트램펄린이 필요 없다 — 원래도
# `JSR` 이 아니라 인라인 코드였다). `$1E:DF41`(패치 전 줄)이 이미 `LDY $1B44` 를 해 뒀으므로
# 진입 시 Y 는 그대로 커서다.
# 글리프·슬롯 코드는 **인게임과 공유한다** — 같은 `$03:F3EC` 표를 오프닝도 그대로 쓰고(같은
# `$02:B07B` 변환 호출, 실측), 오프닝의 타일 패턴 메모리는 **워드 `$3000`**(인게임은 `$1000`)로
# 완전히 별도 자리라 겹치지 않는다(status 13절: `$1E:E6CC`·`$1E:F175` 가 시트를 그리로 따로
# 올린다). 그래서 큐 항목마다 **컨텍스트 한 바이트**(`Q_CTX`)만 더 들고 다니면 `upload()` 가
# 그 값으로 `$1000` 표/`$3000` 표를 갈라 쓸 수 있다 — 새 글리프 뱅크·새 NMI 훅이 필요 없다.
OPEN_CALL_SITE = 0x1EDF44  # LDA [$23],y / INY / STY $1B44 (6B) → JSL open_fetch + NOP×2
OPEN_PATCH_LEN = 6
OPEN_CURSOR = 0x001B44  # 오프닝 읽기 커서(뱅크 $00 고정 — `long` 으로 쓴다, DB 가 훅뱅크라서)
# 🔴 **오프닝은 타자기다 — 한 칸 그릴 때마다 줄 시작 커서를 「칸 수」만큼 올린다**(2026-09-20 실기,
# `$1B44` 를 훅 호출마다 찍어서 잡았다: 2번째 호출 Y=1→커서 3, 3번째 호출 Y=**2**). 한 줄은
# `$1B81`(줄 시작) → `$1B44`(읽기 커서)로 시작하고, 칸을 다 채우면 `$1E:E0BB` 가 `$1B81 += $1B83`
# (칸 수 — 크롤 1 · 인물 카드 $32) 한다. **바이트가 아니라 칸이다.** 한글은 한 칸이 2바이트라
# 다음 칸이 색인 바이트에서 시작해 「정상 글리프 + 쓰레기 한 칸」이 음절마다 붙었다(4배 화면의
# 「아。주요 먼민」이 정확히 그 모양). `$1B44` 는 그 사이 `$1E:DF97` 이 DMA 카운터로 덮어쓰므로
# 못 믿는다 — 훅이 **실제 소비한 바이트 커서**를 따로 남기고(`V_OCUR`), `$1E:E0BB` 의 증가
# 루프(11B)를 `JSL open_advance` 로 갈아 끼워 `$1B81 = V_OCUR` 로 세운다.
OPEN_LINE = 0x001B81  # 줄 시작 커서(워드) — `$1E:DF34 LDY $1B81 / STY $1B44`
# 🔴 **컨텍스트(글리프가 올라갈 VRAM 베이스)는 「어느 훅이 불렸나」가 아니라 「지금 화면 배치가
# 무엇이냐」다**(2026-09-20 실기). 인물 소개 카드는 오프닝 화면(BG3 베이스 워드 `$3000`) 위에서
# **인게임 메시지 엔진**(`$02:DCE0` 가 칸 배열을 채운다 — 쓰기 BP 로 잡았다)이 글자를 그린다.
# 인게임 훅이 진입마다 `V_CTX=0` 으로 되돌리니 글리프가 워드 `$1000` 에 올라가고 화면은 `$3000`
# 의 원본 가나를 보여 줬다(카드 글자가 가나 모양으로 깨진 정체 — 서명 검사: 슬롯 타일의 평면1 이
# `$FF` 가 아니었다). 롬에 PPU 베이스 그림자 변수가 없어(`STA $210C` 가 세 자리뿐, 전부 즉치)
# **그 세 자리를 가로채** `V_CTX` 를 세운다 — BG3 베이스가 `$3000`(`$210C=$03`)이면 1, 아니면 0.
PPU_CTX_SITES = [  # (`LDA #imm / STA $210C` 5B 자리, 즉치, 컨텍스트) → `JSL ctx_*` + NOP
    (0x008082, 0x22, 0),
    (0x00826C, 0x22, 0),
    (0x008294, 0x03, 1),
]
PPU_BG34NBA = 0x00210C
# 넷째 자리 — **엔딩** 화면 초기화(`$1E:EA94~` 가 BG 레지스터를 X 로 줄줄이 쓴다). 즉치 `LDA/STA`
# 가 아니라 `LDX #$03 / STX $210C` 라 09-20 의 「세 자리」 전수 검색에서 빠졌다(롬 전체 `$210C`
# 쓰기는 이 넷이 전부 — 09-26 재전수). 여기선 A 가 16비트이고 원본은 A 를 안 건드리므로
# A 를 보존하는 변종 `ctx_open_x` 를 부른다. 안 걸면 엔딩 전 구간이 가나로 깨진다(마스터 실기).
ENDING_CTX_SITE = 0x1EEAA8
ENDING_CTX_ORIG = bytes([0xA2, 0x03, 0x8E, 0x0C, 0x21])
OPEN_ADVANCE_SITE = (
    0x1EE0BB  # LDX $1B83 / DEX / BMI +5 / INC $1B81 / BRA -8 (11B) → JSL open_advance + NOP×7
)
OPEN_ADVANCE_LEN = 11
CREDITS_VRAM_DELTA = 0  # 스태프롤 — 글자는 BG1(글자 베이스 워드 $1000, 인게임과 같은 자리)에 찍힌다(2026-09-26 실기).
# 인게임(0)과 다른 건 **배경 투명**뿐이다(맵 위 검은 칸에 뜬다) — 그래서 컨텍스트를 따로 둔다.
OPEN_VRAM_DELTA = 0x2000  # 오프닝 패턴 베이스 워드 $3000 — **확정됨**(09-17(6), 화면을
# 확정 번역과 줄 단위 대조해 구조가 완전히 일치함을 확인했다). 09-16(2)·09-17(5)의 "베이스가
# 틀렸다"는 전제는 오진이었다 — 다시 건드리지 않는다. 진짜 범인은 아래 `FONT_*`(09-17(6)(7)).

# 🔴 **일곱째 문 — 폰트 벌크카피가 오프닝 진입 시 우리 글리프를 도로 덮는다**(09-17(6)(7)
# 실기+정적 확정). `$1E:E6B3`(호출 자리 셋 — `$1E:D2CB`·`D508`·`EBCA`)가 WRAM `$7F:A028`
# 스테이징을 거쳐 **정확히 워드 `$3000`, 타일 0~0x17F(384장)**를 원본 가나로 채운다 —
# 우리 동적 슬롯의 타일 상한(`tiles.py` 의 `UPLOADED=0x180`)과 **완전히 겹친다**(옮겨 갈
# 자리가 없다, devlog 09-17(7)). 세 자리 모두 `JSR $E6B3`(3B, 뱅크 안 호출) 이라 트램펄린이
# 하나 더 필요하다 — 원본 호출을 그대로 하고 **직후 오너 표를 비우는** 트램펄린을
# `$1E:FAF4`(빈 자리, `$FF` 런 1,292B 확인)에 둔다.
FONT_CALL_SITES = [0x1ED2CB, 0x1ED508, 0x1EEBCA]  # `JSR $E6B3` 세 자리 — 전부 같은 패치
FONT_TRAMPOLINE = 0x1EFAF4  # `JSR $E6B3` + `JSL font_reset` + `RTS`(뱅크 안이라 JSR 로 부른다)

# ── WRAM 변수 ($7E:4625, 741B 무손상 확인 — status 13.8) ────────────────────────────────
VAR = 0x7E4625
V_MAGIC, V_HEAD, V_TAIL, V_NEXT = VAR + 0, VAR + 1, VAR + 2, VAR + 3
V_IDX = VAR + 4  # 워드: 글리프 색인 조립 + 돌려줄 바이트
V_PEND_N, V_PEND = VAR + 6, VAR + 7  # 조사가 두 글자일 때 남은 것(3칸)
V_LAST = VAR + 10  # 워드: 마지막 글리프 색인(조사 받침 판정)
# 🔴 **본체 임시와 NMI 임시를 가른다** — 훅(alloc·josa)은 아무 때나 NMI 에 끊긴다.
#    한 칸을 같이 쓰면 글자를 그리는 도중 슬롯 번호가 바뀌어 **가끔** 엉뚱한 글자가 나온다
#    (재현이 안 되는 종류의 사고라 처음부터 가른다).
V_T0 = VAR + 12  # 워드: 본체 임시(조사 — 마지막 글리프 사본)
V_T1 = VAR + 14  # 본체 임시(슬롯 번호 · 조사 k)
V_RES, V_TMP = VAR + 15, VAR + 16
V_CNT = VAR + 17  # NMI: 이번 프레임에 남은 장수
V_N13 = VAR + 24  # 워드: 고정 칸 문자열의 칸 수(호출자가 A 에 넣어 준다)
# 🔴 선두 표를 조회하면 **A 가 표 값으로 덮인다** — 선두가 아닌 글자는 원본 바이트를 되찾아야 한다.
#    안 그러면 공백·숫자 자리에 표의 `$FF` 가 들어가 **칸이 깨진다**(2026-09-07 타이틀 메뉴에서 드러났다).
V_RAW = VAR + 26  # 방금 읽은 원본 바이트
# 조사 받침 덮어쓰기 — $FF = 마지막 글리프(`V_LAST`)로 판정, 0 = 받침 없음, 1 = 받침 있음.
# 글리프를 내면 $FF, 한글이 아닌 1바이트 글자(숫자·영문·부호)를 내면 `raw_jb` 표 값으로 세운다(2026-09-26 —
# 「레스1를」이던 것: 끝 숫자를 건너뛰고 앞 한글로 골랐다. 마스터 확정: 숫자는 읽는 소리대로, 영문·부호는 받침 없음).
V_JB = VAR + 29
V_OVERFLOW = (
    VAR + 23
)  # 슬롯 풀이 한 바퀴 다 돌아 재사용됐다(= 그 사이 화면에 남은 글자가 덮일 수 있다)
V_CTX = (
    VAR + 27
)  # 다음 alloc() 큐잉의 컨텍스트(0=인게임 워드 $1000 · 1=오프닝·엔딩 워드 $3000 · 2=스태프롤 워드 $1000·투명)
V_UCTX = VAR + 28  # NMI: upload 중 큐 항목의 컨텍스트 사본
V_OCUR = (
    VAR + 30
)  # 워드: 오프닝 — 훅이 실제로 소비한 바이트 커서(`$1B44` 사본, `open_advance` 가 읽는다)
V_U0 = VAR + 18  # 워드: NMI 임시(글리프 색인)
V_U1 = VAR + 20  # NMI 임시(슬롯 번호)
V_UV = VAR + 21  # 워드: NMI 임시(VRAM 워드 주소)
Q_SLOT, Q_LO, Q_HI, Q_CTX = VAR + 32, VAR + 48, VAR + 64, VAR + 80
# 🔴 화면 기준 슬롯 수명(설계 1, 12-01) — NMI `live_scan` 이 BG1 타일맵(VRAM 워드 `$0000`, 32×32)을 훑어 「지금 화면이 가리키는 슬롯」 비트표를 만든다.
#    변수 구간(741B)이 모자라 **따로** 둔다: WRAM `$7E:F800~$F849` — (12-01 옮김: `$4F00`→`$F100`→`$F200`→`$F800` — 상점 안에서 원판이 `$F080~$F3AF` 를 쓴다; 옛 `$7E:4F00~$4F43` 는 게임이 맵 디코드 때 쓰는 구간 `$4EB3~$5109` 안이라 필드 지도에 검은 띠가 났다) 전 장면(필드·메뉴·전투·엔딩·오프닝·월드맵 걷기, `vram_poll.lua` `VM_WWATCH`)에서
#    게임이 한 번도 안 쓴 `$7E:F3B0~$FFFF`(3,152B — 12-01 전수 쓰기 감시, 상점 포함) 안이다. LIVE = 완성된 표(19B), TMP = 훑는 중인 표, CUR = 훑은 칸 수(워드), T = 임시.
LIVE_BASE = 0x7EF800
LIVE_TMP = 0x7EF820
LIVE_CUR = 0x7EF840
LIVE_T = 0x7EF842  # 바이트: 비트 마스크 임시(`vwf_live`)
LIVE_T2 = 0x7EF843  # 바이트: 타일 하위 임시(`live_scan`)
INVAL_D = 0x7EF844  # 워드: VRAM 블록 전송 시작 워드
INVAL_E = 0x7EF846  # 워드: 끝 워드(배타)
INVAL_V = 0x7EF848  # 워드: 슬롯 VRAM 워드 임시
PEND_D = 0x7EF84A  # 워드: 미룬 슬롯 비우기 — 전송 구간 시작(큰 전송은 한 NMI 에 슬롯 150칸을 훑으면 NMI 가 프레임을 넘겨 화면 위쪽이 검게 깜빡였다, 마스터 12-02)
PEND_E = 0x7EF84C  # 워드: 끝(배타)
PEND_I = 0x7EF84E  # 바이트: 다음에 볼 슬롯
PEND_F = 0x7EF84F  # 바이트: 1 = 미룬 일이 있다
V_SKIPN = 0x7EF850  # 바이트: NMI 맨 앞 시간 보호로 **연달아** 건너뛴 횟수 — 2 번 건너뛰면 세 번째는 건너뛰지 않는다(건너뛰는 동안 `live_scan` 도 멈춰 화면에 쓰이는 슬롯을 재배정해 글자가 반쪽씩 섞였다, 12-02 오프닝 캡처·`MR_FSKIP` 재현)
INVAL_STEP_N = 25  # 미룬 슬롯 비우기 NMI 당 칸 수(칸당 ~100 사이클 → ~11 스캔라인)
LIVE_PER_NMI = 32  # NMI 한 번에 훑는 타일맵 칸 수(32칸 × 32프레임 = 한 바퀴 ≈ 0.5초) — 강제 블랭크가 화면 안으로 번지지 않게 작게 둔다
OWNER_BASE = VAR + 96  # 슬롯별 「지금 이 슬롯이 담은 글리프」 — nslot 만큼(build_payload 가 정한다)
MAGIC = 0x5A


def josa_rows() -> list[tuple[int, str]]:
    """색인 `k*2 + b`(b=0 받침 있음 · 1 없음) → (길이, 표기). 길이 0 = **아무것도 안 낸다**."""
    rows = []
    for pair in encode.JOSA_PAIRS:
        for tail in ("각", "가"):  # 받침 있음/없음 표본
            rows.append(encode.pick_josa(tail, pair))
    return [(len(s), s) for s in rows]


def josa_chars() -> str:
    return "".join(s for _n, s in josa_rows())


# 영문·숫자는 원판 시트 그림(마스터 10-11) — 진행 폭 = 잉크 폭 + 2(원판 8px 칸의 좌우 여백 1열씩).
ORIG_PAD = 2


def glyph_rows(ch: str | None, font) -> tuple[list[int], int]:
    """(16행 그림, 진행 폭 px). 좁은 글리프는 잉크를 왼쪽 끝으로 붙인다."""
    import hangul_font

    if ch is None:
        return [0] * 16, 8
    rows = hangul_font.render(ch, font)
    # 정본 전각 ＥＰ·ＨＰ·ＭＰ 는 Condensed 전각 글리프 그대로(마스터 10-10 「mp hp ep 콘덴스드 전각」 · 10-11 PS1 에서도 「전각으로 두는 게 일관」) — 영문·숫자의 원판 전환에서 제외
    if ch == encode.DOT:
        return rows, 3  # 점 글리프 — 「…」 한 글자 = 이 셋(9px, 점 사이 틈 1px 균일)
    return rows, (5 if ch in "『』" else 8)  # 『』 반각 — 진행 5px(「」 와 같다, `hook_vwf.KAGI_ADV`)


def glyph_widths(rep: list[str | None]) -> bytes:
    """글리프 색인 → 진행 폭(px). 훅이 읽는다(`gw`)."""
    import hangul_font

    font = hangul_font.load_font()
    return bytes(glyph_rows(ch, font)[1] for ch in rep)


def glyph_bytes(rep: list[str | None]) -> bytes:
    """색인 순 2bpp 32B/자 — 위 타일 8행 + 아래 8행, 평면1 = $FF.
    ⚠ 비워 둔 자리(`None`, `encode.bad_index`)도 **32B 를 차지한다** — 색인이 곧 자리여야 한다."""
    import hangul_font

    if hangul_font.CELL_W != 8:
        raise SystemExit("훅은 반각 글리프(D1=B)만 다룬다")
    font = hangul_font.load_font()
    out = bytearray()
    for ch in rep:
        rows = glyph_rows(ch, font)[0]
        for half in (0, 8):
            for r in range(8):
                out += bytes([rows[half + r], 0xFF])
    return bytes(out)


DIGIT_BATCHIM = set("013678")  # 영·일·삼·육·칠·팔 — 읽은 소리에 받침(마스터 확정 09-26, PS1 정본)


def has_batchim(ch: str) -> bool:
    """조사 받침 판정 — 한글은 종성, **숫자는 읽는 소리**, 영문·부호는 받침 없음."""
    sys.path.insert(0, str(common.ROOT))
    from shared.text import josa as josa_mod

    if ch.isdigit():
        return ch in DIGIT_BATCHIM
    return bool(josa_mod.batchim(ch))


def batchim_bits(rep: list[str | None]) -> bytes:
    """글리프 색인 → 받침 있음 1비트. 조사 훅이 읽는다."""
    n = (len(rep) + 7) // 8
    bits = bytearray(n)
    for i, ch in enumerate(rep):
        if ch is not None and has_batchim(ch):
            bits[i >> 3] |= 1 << (i & 7)
    return bytes(bits)


def raw_jb() -> bytes:
    """원본 1바이트 글자 코드 → 조사 받침(0/1), $FE = 판정을 건드리지 않는다(제어·공백·빈 코드)."""
    t = bytearray([0xFE]) * 256
    for c, ch in text.TABLE.items():
        if c > 0xFF or len(ch) != 1 or ch in " \u3000" or encode.is_glyph(ch):
            continue
        if ch.isdigit() or (ch.isascii() and not ch.isspace()):
            t[c] = 1 if has_batchim(ch) else 0
    return bytes(t)


def name_width_tables() -> tuple[bytes, bytes]:
    """행위자·대상 이름({D6}·{D7})의 렌더 폭(px) 표 — 어절 개행 어림이 읽는다. 몬스터 128(색인 = 사전 D3 색인, 원판 표 `$02:E7E0` 과 같은 차례),
    파티·인물 128(`$02:E902` 차례 = 사전 D0). 한글·글자 8px, 공백·`.,?!` 4px. 표에 없는 자리는 4칸(32px)."""
    import namesrc

    dm = namesrc.dict_map()

    def w(kr: str) -> int:
        return sum(4 if c in " .,?!" else 8 for c in kr)

    mon = bytearray([32] * 128)
    for i in range(128):
        kr = dm.get(f"D3:{i:02X}", {}).get("kr")
        if kr:
            mon[i] = min(255, w(kr))
    pty = bytearray([32] * 128)
    for i in range(128):
        kr = dm.get(f"D0:{i:02X}", {}).get("kr")
        if kr:
            pty[i] = min(255, w(kr))
    return bytes(mon), bytes(pty)


def spell_width_table() -> bytes:
    """주문 번호(`$0F45` 하위 5비트, 32칸)별 표기 폭(px) — 엔진 `{DB}` 가 읽는 원본 표 `$03:EEDD` 를 사전 D4 의 한글 표기에 이은 것(`dicts.bake_runtime` 과 같은
    대응). 어절 개행이 읽는다(`vwf_wrapchk` `wk_db`). 빈 칸은 0."""
    import namesrc

    rom = common.rom_bytes()
    dm = namesrc.dict_map()
    d4 = {bytes(b): j for j, b in enumerate(text.dict_entries(0xD4))}
    base = common.snes2off(0x03EEDD)
    out = bytearray(32)
    for i in range(32):
        p = rom[base + 2 * i] | (rom[base + 2 * i + 1] << 8)
        if p < 0x8000:
            continue
        so = common.snes2off((0x03EEDD & 0xFF0000) | p)
        j = d4.get(bytes(rom[so : rom.index(b"\xff", so)]))
        kr = dm.get(f"D4:{j:02X}", {}).get("kr") if j is not None else None
        if kr:
            out[i] = min(255, sum(4 if c in " .,?!" else 8 for c in kr))
    return bytes(out)


def dict_width_tables() -> list[bytes]:
    """사전 토큰 `$D0`~`$D5` 의 표기 폭(px) 표 여섯 — 색인 하위 7비트로 읽는다(어절 개행 어림). 표기 없는 자리는 16."""
    import namesrc

    dm = namesrc.dict_map()

    def w(kr: str) -> int:
        return sum(4 if c in " .,?!" else 8 for c in kr)

    out = []
    for code in range(0xD0, 0xD6):
        t = bytearray([16] * 128)
        for i in range(128):
            kr = dm.get(f"{code:02X}:{i:02X}", {}).get("kr")
            if kr:
                t[i] = min(255, w(kr))
        out.append(bytes(t))
    return out


def check_crawl_digit_gap() -> None:
    """크롤(오프닝·엔딩) 숫자 게이트 — 「잉크 열 < 진행 폭」. 같으면 숫자 사이가 0px 라 「10여」가 「100」처럼 읽힌다(마스터 10-13). 11-16 부터 크롤도 원판 숫자 그림(`numtab`) + 8px."""
    import hangul_font

    for c in "0123456789":
        rows = hangul_font.render_latin_orig(c)
        cols = [x for x in range(8) if any(r >> (7 - x) & 1 for r in rows)]
        ink = max(cols) + 1
        if ink >= hook_vwf.CRAWL_DIGIT_ADV:
            raise SystemExit(f"크롤 숫자 「{c}」 잉크 {ink}열 ≥ 진행 폭 {hook_vwf.CRAWL_DIGIT_ADV}px — 간격이 없다")


def num_glyph_table() -> tuple[bytes, bytes]:
    """원판 시트의 숫자 0~9 그림(1bpp 16행) → (그림 160B, 진행 폭 10B).

    🔴 **원판 그대로**(마스터 10-19 「굵은걸로 통일하자」): 그림은 시트 그대로(잉크 1~6열 — 「1」만 2~5열, 앞뒤 여백 1px)이고 진행 폭은 8px 다.
    원판 대사 렌더러가 숫자를 시트 타일 하나(8px 전진)로 찍는다 — 원판 JP 캡처(v0891 「ゲイル3せい」)의 숫자 타일이 시트 그림과 픽셀 단위로 일치한다.
    예전엔 그림을 왼쪽 끝으로 붙이고 진행 = 잉크+2 로 둬 {DC} 숫자만 앞 글자에 붙고 뒤가 벌어졌다(왼쪽 쏠림)."""
    import hangul_font

    out = bytearray()
    adv = bytearray()
    for c in range(10):
        out += bytes(hangul_font.render_latin_orig(str(c)))
        adv.append(8)
    return bytes(out), bytes(adv)


def raw_glyph_tables() -> tuple[bytes, bytes]:
    """원본 1바이트 코드의 8×16 그림(1bpp) — 합성 칸이 쓴다. 인코더가 내는 코드만 그림이 있다(나머지는 `rawvalid`=0)."""
    import hangul_font

    font = hangul_font.load_font()
    letters = set("ABCDGOLM!?")  # `!` `?` 도 원판 시트 그림(마스터 11-06 — 칸 중간 합성이 Condensed 글꼴 그림으로 가늘게 나왔다) ·  같은 몬스터 A~D · 「GOLD」의 G·O·L(D 는 A~D 와 같다) · 「1000M」의 M(마스터 10-27 「라틴은 원본 글꼴」) — 원판 시트 그림, 진행 폭 = 잉크+2(숫자와 같은 규칙). 크롤의 다른 글자는 본문 Condensed 그대로

    def ink_adv(ch: str) -> int:
        rows = hangul_font.render_latin_orig(ch)
        cols = [x for x in range(8) if any(r >> (7 - x) & 1 for r in rows)]
        return 8  # 원판 그대로 — 영문도 시트 타일 하나(8px 전진, 마스터 10-19 「숫자 영문은 원문 그대로」)

    return hook_vwf.rawtab(
        encode.KR_TABLE,
        lambda ch: hangul_font.render_latin_orig(ch) if ch in letters else hangul_font.render(ch, font),
        {ch: ink_adv(ch) for ch in letters},
    )


def build_payload(
    rep: list[str | None],
    slots: list[int],
    vram: list[int],
    item_table: int = 0x3E8000,
    place_tables: tuple[int, int, int, int] = (0x3E8000, 0x3E8000, 0x3E8000, 0x3E8000),
    spell_table: int = 0x3E8000,
    vwf: bool | None = None,
    xfrom: int | None = None,
    vram_crawl: list[int] | None = None,
    tile2: bytes | None = None,
) -> tuple[bytes, dict]:
    """훅 뱅크 하나를 통째로 만든다 — 코드가 앞, 표가 뒤. **원본을 안 읽는다**(테스트가 돌 수 있게)."""
    if vwf is None:
        vwf = common.VWF
    if vwf:
        check_crawl_digit_gap()
    rep_index = encode.index_map(rep)
    nslot = len(slots)
    if xfrom is None:
        xfrom = nslot  # 크롤 전용 슬롯이 없다
    owner_lo, owner_hi = OWNER_BASE, OWNER_BASE + nslot  # 슬롯마다 word 하나 — 캐시 표
    # 🔴 **고정 칸**(2026-09-27 마스터 인게임 — 메뉴를 여럿 열자 HUD 지명이 「마번로드 하갈」로 바뀌었다).
    #    칸은 라운드로빈이라 새 글자가 nslot 만큼 오면 **한 번 그리고 계속 화면에 남는** HUD 지명 칸을 덮는다
    #    (값: 칸 79 · 부팅 뒤 51칸까지 씀). HUD 지명을 그릴 때 그 글자 칸을 고정하고, 할당기는 고정 칸을 건너뛴다.
    pin = OWNER_BASE + 2 * nslot
    var_end = pin + nslot
    # 대사창 가변 폭(VWF) 변수 — `hook_vwf.py` 머리말. 슬롯 표 바로 뒤.
    vb = var_end
    kv = {
        "V_VX": vb,  # 워드: px 커서(다음 글자가 놓일 자리)
        "V_VX_HI": vb + 1,
        "V_VS": vb + 2,  # 지금 칸(합성 중인 칸)의 슬롯
        "V_VD": vb + 3,  # 지금 칸이 바뀌었다 = 나갈 때 큐에 올린다
        "V_VW": vb + 4,  # 이번 글자 폭(4|8)
        "V_VO": vb + 5,  # 칸 안 위치(0|4)
        "V_VCELL": vb + 6,  # 커서가 가리키는 칸
        "V_VT": vb + 7,  # 엔진이 다음에 쓸 칸
        "V_VNC": vb + 8,  # 이번에 새로 만든 칸 번호
        "V_VR": vb + 9,  # 원본 1바이트 코드
        "V_VCODE": vb + 10,  # 돌려줄 코드(임시)
        "V_VRSLOT": vb + 11,  # 그림을 얹을 슬롯
        "V_OPEN": vb + 12,  # 1 = 지금 오프닝·엔딩 크롤(`open_fetch`)이 부른 중 — 칸 번호를 `V_OCELL` 에서 읽는다
        "V_NLF": vb + 14,  # 1 = 방금 명시 개행(`\n`)을 받았다 — 줄 첫 공백을 **건너뛰지 않는다**(들여쓰기 의도, 마스터 10-08)
        "V_OCELL": vb + 13,  # 크롤: 이번 줄에서 만든 마지막 칸 번호(`$FF` = 줄 시작) — 대사 엔진의 `$173B` 에 해당
        "V_SH": vb + 15,  # 그림 시프트 칸수(0~7) — `vwf_blitR/L` 가 읽는다
        "V_G": vb + 16,  # 16B: 글자 그림(1bpp)
        "V_SPX": vb + 32,  # (안 씀 — 혼합 팔레트가 공백 틈 분산을 없앴다)
        "V_PS": vb + 33,  # 1 = 방금 조각이 끝났다($E0·$E4) — 다음 조각 첫머리에서 문장이 남은 칸에 드는지 본다(`vwf_fitchk`)
        "V_WM": vb + 34,  # 1 = `vwf_wrapchk` 의 낱말 폭 재기를 **문장 끝까지**(공백을 넘어) 한다
        "V_CUR": vb + 35,  # 지금 글 색 바이트(`$176C`: 0 흰 · 4 · $C) — `vwf_put` 이 세운다. 대사 엔진 밖은 0
        "V_MXD": vb + 36,  # 1 = 혼합 팔레트 칸을 만들었다 — 조각 끝에서 타일맵을 다시 만든다(`vwf_refresh`)
        "V_SCR": vb + 37,  # 글자 그림 한 줄 임시(blit 루프)
        "V_PALD": vb + 38,  # 남은 프레임 수 — 0 이 아니면 NMI 마다 칸 팔레트 5·6 을 CGRAM 에 쓴다(혼합 칸을 만질 때마다 255)
        "V_PT": vb + 39,  # 8B: NMI 팔레트 임시(배경·흰·하늘·노랑 각 2B)
        "V_WK": vb + 47,  # 1 = 지금 그림이 얹히는 칸이 혼합 칸 — 흰 글자면 흰 잉크 마스크에도 쓴다
        "V_PREV": vb + 48,  # 68B: 고정 칸 창(name13)이 칸 배열을 덮기 직전의 사본 — 아직 화면에 있는 앞 창의 슬롯을 `vwf_live` 가 지킨다
        # 🔴 슬롯 배정 2단계(2026-10-20 qa 「기다 . 주시옵소서」 — 글리프 누락): 0 = 지금 쪽 칸 **과** 앞 쪽 사본(`V_PREV`)을 지킨다 · 1 = **지금 쪽 칸만** 지킨다.
        #    쪽이 가득(칸 68)이고 앞 쪽도 가득이면 150 슬롯 중 고정 칸을 뺀 나머지가 모자라 한 바퀴 돌아도 빈 슬롯이 없었고, 옛 코드는 그때 **지금 쪽 칸의 슬롯을 그냥 뺏었다**
        #    (앞 줄 글자가 뒷 글자 그림으로 바뀜 — 빠른 속도에서 앞 쪽이 화면에 남아 보호가 필요한 경로라 쪽 사이 직전 대사 순서에 따라 **가끔** 터졌다).
        #    앞 쪽 보호는 포기할 수 있어도(앞 쪽 끝 글자가 잠깐 깨질 뿐) 지금 쪽은 못 포기한다 — 한 바퀴 실패하면 모드 1 로 다시 돈다.
        "V_LM": vb + 116,
        # 🔴 목록 줄 이름 글자 보호(2026-11-07 상점 「?」): 목록 창(아이템·주문 이름)은 칸 배열을 질문 창이 덮은 뒤에도 화면에 남는데, 그 칸은 `vwf_live`(지금 칸 배열 + 앞 창 사본)에
        #    안 들어 다음 글자(질문 끝 「?」)가 그 슬롯을 재사용해 이름 첫 글자가 「?」로 보인다(원판은 정적 글꼴이라 안 일어난다). 이름 복사(`namecopy`·`spellcopy`)가 잡은 글자 코드를
        #    최근 48개 링에 남기고 `vwf_live` 가 모드 0 에서 같이 지킨다 — 닫는 시점을 몰라도 링이라 알아서 비켜 간다(고정 칸과 달리 풀을 영구히 안 먹는다).
        "V_LIST": vb + 117,  # LIST_N B 링: 최근 목록 이름 글자의 슬롯 코드 — 목록 한 쪽 = 이름 여섯 줄이 칸 배열을 줄마다 덮어 쓰므로 쪽 전체(줄 6 × 칸 ≤ 12)를 지켜야 한다
        "V_LIDX": vb + 117 + LIST_N,  # 링 쓰기 위치(0~LIST_N-1)
    }
    var_end = vb + 118 + LIST_N
    if var_end - VAR >= 741:
        raise SystemExit(f"WRAM 무손상 구간(741B)을 넘는다: {var_end - VAR}B (슬롯 {nslot}개)")
    assert len(vram) == nslot
    josa_ord = encode.LEADS.index(encode.JOSA_LEAD)
    a = Asm(HOOK_ORG, bank=HOOK_BANK)
    if tile2 is not None:  # 인게임 전용 코드→타일 표(원판 `$03:F3EC` 사본 + 확장 슬롯 재배치) — 뱅크 맨 앞이라 주소가 `HOOK_ORG` 로 정해진다
        a.label("tile2")
        a.raw(tile2)

    # ── 훅 본체 ($02:FE52 에서 JSL) ────────────────────────────────────────────────
    a.label("hook")
    a.php()
    a.phb()
    a.sep(imm=0x20)
    a.rep(imm=0x10)
    a.phx()
    a.phy()
    a.lda(imm=HOOK_BANK)
    a.pha()
    a.plb()
    if vwf:
        a.lda(imm=0x00)
        a.op("sta", addr=kv["V_OPEN"], mode="long")  # 대사 엔진 — 칸 번호는 `$173B`
    a.op("lda", addr=V_PEND_N, mode="long")
    a.beq(label="h_ps")
    if vwf:  # 둘째 조사 글리프 — 슬롯 코드가 아니라 글리프 색인(두 바이트)을 들고 있다
        a.op("lda", addr=V_PEND + 0, mode="long")
        a.op("sta", addr=V_IDX, mode="long")
        a.op("lda", addr=V_PEND + 1, mode="long")
        a.op("sta", addr=V_IDX + 1, mode="long")
        a.lda(imm=0x00)
        a.op("sta", addr=V_PEND_N, mode="long")
        a.jmp(addr="h_gl_v", mode="abs")
    else:
        a.op("lda", addr=V_PEND + 0, mode="long")
        a.op("sta", addr=V_IDX, mode="long")
        a.op("lda", addr=V_PEND + 1, mode="long")
        a.op("sta", addr=V_PEND + 0, mode="long")
        a.op("lda", addr=V_PEND + 2, mode="long")
        a.op("sta", addr=V_PEND + 1, mode="long")
        a.op("lda", addr=V_PEND_N, mode="long")
        a.dec()
        a.op("sta", addr=V_PEND_N, mode="long")
        a.jmp(addr="h_done", mode="abs")

    a.label("h_ps")  # 조각 첫머리 — 앞 조각 뒤에 이어 쓸 때 이 문장이 줄 남은 칸에 안 들면 새 줄에서 시작한다(번역 규칙 2-10)
    if vwf:
        a.op("lda", addr=kv["V_PS"], mode="long")
        a.beq(label="h_fetch")
        a.lda(imm=0x00)
        a.op("sta", addr=kv["V_PS"], mode="long")
        a.jsr(addr="vwf_fitchk", mode="abs")
        a.bcc(label="h_fetch")
        a.ldx(imm=0x00CF, m16=True)
        a.lda(imm=0xCF)
        a.op("sta", addr=V_IDX, mode="long")
        a.jmp(addr="h_nl", mode="abs")
    a.label("h_fetch")
    a.jsr(addr="fetch", mode="abs")
    a.op("sta", addr=V_IDX, mode="long")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr="lead_tab", mode="absx")
    a.cmp(imm=0xFF)
    a.beq(label="h_raw")
    a.op("sta", addr=V_IDX + 1, mode="long")  # 선두 서수
    a.jsr(addr="fetch", mode="abs")
    a.op("sta", addr=V_IDX, mode="long")  # 색인 하위
    a.op("lda", addr=V_IDX + 1, mode="long")
    a.cmp(imm=josa_ord)
    a.bne(label="h_glyph")
    a.op("lda", addr=V_IDX, mode="long")
    a.cmp(imm=encode.JOSA_BASE)
    a.bcc(label="h_glyph")
    a.op("and", imm=0x0F)
    a.jsr(addr="josa", mode="abs")
    if not vwf:
        a.op("sta", addr=V_IDX, mode="long")
    a.op("lda", addr=V_TMP, mode="long")
    a.beq(label="h_again")
    if vwf:
        a.jmp(addr="h_gl_v", mode="abs")  # `josa` 가 V_IDX 에 첫 글리프 색인을 남겼다
    else:
        a.jmp(addr="h_done", mode="abs")
    a.label("h_again")
    a.jmp(addr="h_fetch", mode="abs")

    a.label("h_glyph")
    a.rep(imm=0x20)
    a.op("lda", addr=V_IDX, mode="long")
    a.op("sta", addr=V_LAST, mode="long")
    a.sep(imm=0x20)
    a.lda(imm=0xFF)
    a.op("sta", addr=V_JB, mode="long")
    if vwf:
        a.label("h_gl_v")
        a.jsr(addr="vwf_glyph", mode="abs")
        a.bcs(label="h_swallow")
        a.op("sta", addr=V_IDX, mode="long")
        a.jmp(addr="h_done", mode="abs")
        a.label("h_swallow")
        a.jmp(addr="h_fetch", mode="abs")
    else:
        a.jsr(addr="alloc", mode="abs")
        a.op("sta", addr=V_IDX, mode="long")
        a.jmp(addr="h_done", mode="abs")

    a.label("h_raw")  # 한글이 아닌 1바이트 — X = 그 바이트
    if vwf:
        a.cpx(imm=0x00CF, m16=True)
        a.bcc(label="h_prn")
        a.beq(label="h_nl")
        a.cpx(imm=0x00DC, m16=True)  # 숫자 치환 토큰 — 숫자는 엔진이 노랑을 먼저 밀어 넣고 찍으니 앞 공백 칸과 색이 섞이지 않게 칸 경계로 올린다
        a.beq(label="h_cs")
        a.cpx(imm=0x00E1, m16=True)  # 색 끝 — 이름 뒤 반각 글자로 칸이 반쯤 찼으면 조사가 칸을 나눠 쓰지 않게(조사 쪽을 칸 경계로)
        a.bne(label="h_ce")
        a.jsr(addr="vwf_cend", mode="abs")
        a.jmp(addr="h_done", mode="abs")
        a.label("h_ce")
        a.cpx(imm=0x00E0, m16=True)  # 조각 끝 — 다음 조각 첫머리에서 줄 남은 칸을 본다
        a.beq(label="h_pse")
        a.cpx(imm=0x00E4, m16=True)
        a.bne(label="h_pse2")
        a.label("h_pse")
        a.lda(imm=0x01)
        a.op("sta", addr=kv["V_PS"], mode="long")
        a.op("lda", addr=kv["V_MXD"], mode="long")  # 혼합 팔레트 칸이 생겼으면 타일맵을 다시 만든다
        a.beq(label="h_pse3")
        a.lda(imm=0x00)
        a.op("sta", addr=kv["V_MXD"], mode="long")
        a.jsr(addr="vwf_refresh", mode="abs")
        a.label("h_pse3")
        a.jmp(addr="h_done", mode="abs")
        a.label("h_pse2")
        a.cpx(imm=0x00E2, m16=True)  # 색 시작 토큰($E2~$E3) — 팔레트는 8px 칸 단위라 색이 시작하는 자리(앞은 이미 공백이 있다)에서 칸 경계로 올린다(한 칸에 두 색이 섞이던 「슬」). 색 끝($E1)에는 틈을 넣지 않는다 — 조사가 떨어진다
        a.bcc(label="h_ctl")
        a.cpx(imm=0x00E4, m16=True)
        a.bcs(label="h_ctl")
        a.label("h_cs")
        a.jsr(addr="vwf_cstart", mode="abs")
        a.label("h_ctl")
        a.jmp(addr="h_done", mode="abs")  # 제어 — 그대로
        a.label("h_nl")  # 개행: 칸 안 중간이던 줄을 마감한다(다음 글자는 새 줄 첫 칸)
        a.rep(imm=0x20)
        a.op("lda", addr=kv["V_VX"], mode="long")
        a.clc()
        a.op("adc", imm=7, m16=True)
        a.op("and", imm=0xFFF8, m16=True)
        a.op("sta", addr=kv["V_VX"], mode="long")
        a.sep(imm=0x20)
        a.lda(imm=0x01)
        a.op("sta", addr=kv["V_NLF"], mode="long")
        a.jmp(addr="h_done", mode="abs")
        a.label("h_prn")
        a.cpx(imm=0x0010, m16=True)  # 공백 — 뒤따르는 낱말이 줄에 안 들어가면 공백 대신 개행(런타임 어절 줄바꿈)
        a.bne(label="h_prn2")
        a.jsr(addr="vwf_wrapchk", mode="abs")
        a.bcc(label="h_sp")
        a.ldx(imm=0x00CF, m16=True)
        a.lda(imm=0xCF)
        a.op("sta", addr=V_IDX, mode="long")
        a.jmp(addr="h_nl", mode="abs")
        a.label("h_sp")
        a.ldx(imm=0x0010, m16=True)  # 호출이 X 를 건드리지 않는다지만 공백 코드를 다시 못 박는다
        a.label("h_prn2")
        a.op("lda", addr="raw_jb", mode="absx")
        a.cmp(imm=0xFE)
        a.beq(label="h_nojb")
        a.op("sta", addr=V_JB, mode="long")
        a.label("h_nojb")
        a.jsr(addr="vwf_raw", mode="abs")
        a.bcc(label="h_rawok")
        a.jmp(addr="h_swallow", mode="abs")  # 징검다리 — 분기가 멀다
        a.label("h_rawok")
        a.op("sta", addr=V_IDX, mode="long")
        a.jmp(addr="h_done", mode="abs")
    # (예전 길 — vwf 가 꺼졌을 때만 쓴다)
    if not vwf:
        a.op("lda", addr="raw_jb", mode="absx")
        a.cmp(imm=0xFE)
        a.beq(label="h_done")  # 제어·공백 — 판정을 그대로 둔다
        a.op("sta", addr=V_JB, mode="long")
        a.cpx(imm=0x0010, m16=True)
        a.beq(label="h_kspace")
        a.cpx(imm=0x0083, m16=True)
        a.beq(label="h_kpunct")
        a.cpx(imm=0x0084, m16=True)
        a.beq(label="h_kpunct")
        a.cpx(imm=0x000C, m16=True)
        a.beq(label="h_kpunct")
        a.cpx(imm=0x000F, m16=True)
        a.beq(label="h_kpunct")
        a.cpx(imm=0x0086, m16=True)
        a.beq(label="h_kpunct")
        a.jmp(addr="h_done", mode="abs")
        a.label("h_kspace")  # 마스터 판정 2026-09-27④ — 줄 첫 칸 공백은 건너뛰고 다음을 곧장 낸다
        a.op("lda", addr=0x00173B, mode="long")
        a.cmp(imm=0xFF)
        a.beq(label="h_skipsp")
        a.cmp(imm=16)
        a.beq(label="h_skipsp")
        a.cmp(imm=33)
        a.beq(label="h_skipsp")
        a.cmp(imm=50)
        a.beq(label="h_skipsp")
        a.jmp(addr="h_done", mode="abs")
        a.label("h_skipsp")
        a.jmp(addr="h_fetch", mode="abs")
        a.label("h_kpunct")  # 고아 부호 — 앞 글자와 함께 다음 줄로(겹쳐 그리기 없이)
        a.jsr(addr="kinsoku_carry", mode="abs")
        a.jmp(addr="h_done", mode="abs")

    a.label("h_done")
    a.sep(imm=0x20)
    if vwf:
        a.jsr(addr="vwf_flush", mode="abs")
    a.op("lda", addr=V_IDX, mode="long")
    a.ply()
    a.plx()
    a.plb()
    a.plp()
    a.rtl()

    # ── 사전 버퍼에서 한 바이트 ($02:DDF9 에서 JSL) ─────────────────────────────────
    a.label("hookbuf")
    a.php()
    a.phb()
    a.sep(imm=0x20)
    a.rep(imm=0x10)
    a.phx()
    a.phy()
    a.lda(imm=HOOK_BANK)
    a.pha()
    a.plb()
    if vwf:
        a.lda(imm=0x00)
        a.op("sta", addr=kv["V_OPEN"], mode="long")
    a.label("hb_fetch")
    a.op("lda", addr=BUF_CURSOR, mode="abs")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr=BUF_BASE, mode="absx")
    a.op("sta", addr=V_IDX, mode="long")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr="lead_tab", mode="absx")
    a.cmp(imm=0xFF)
    a.beq(label="hb_raw")
    a.op("sta", addr=V_IDX + 1, mode="long")
    a.op("lda", addr=BUF_CURSOR, mode="abs")  # 둘째 바이트 — 커서를 우리가 올린다
    a.inc()
    a.op("sta", addr=BUF_CURSOR, mode="abs")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr=BUF_BASE, mode="absx")
    a.op("sta", addr=V_IDX, mode="long")
    a.rep(imm=0x20)
    a.op("lda", addr=V_IDX, mode="long")
    a.op("sta", addr=V_LAST, mode="long")
    a.sep(imm=0x20)
    a.lda(imm=0xFF)
    a.op("sta", addr=V_JB, mode="long")
    if vwf:
        a.jsr(addr="vwf_glyph", mode="abs")
        a.bcs(label="hb_swallow")
        a.op("sta", addr=V_IDX, mode="long")
        a.jmp(addr="hb_done", mode="abs")
        a.label("hb_swallow")  # 삼켰다 — 버퍼 커서를 우리가 올리고 다음 바이트로
        a.op("lda", addr=BUF_CURSOR, mode="abs")
        a.inc()
        a.op("sta", addr=BUF_CURSOR, mode="abs")
        a.jmp(addr="hb_fetch", mode="abs")
    else:
        a.jsr(addr="alloc", mode="abs")
        a.op("sta", addr=V_IDX, mode="long")
        a.jmp(addr="hb_done", mode="abs")
    a.label("hb_raw")  # X = 그 바이트
    if vwf:
        a.cpx(imm=0x00CF, m16=True)
        a.bcc(label="hb_prn")
        a.beq(label="hb_nl")
        a.jmp(addr="hb_done", mode="abs")
        a.label("hb_nl")
        a.rep(imm=0x20)
        a.op("lda", addr=kv["V_VX"], mode="long")
        a.clc()
        a.op("adc", imm=7, m16=True)
        a.op("and", imm=0xFFF8, m16=True)
        a.op("sta", addr=kv["V_VX"], mode="long")
        a.sep(imm=0x20)
        a.lda(imm=0x01)
        a.op("sta", addr=kv["V_NLF"], mode="long")
        a.jmp(addr="hb_done", mode="abs")
        a.label("hb_prn")
        a.op("lda", addr="raw_jb", mode="absx")
        a.cmp(imm=0xFE)
        a.beq(label="hb_nojb")
        a.op("sta", addr=V_JB, mode="long")
        a.label("hb_nojb")
        a.jsr(addr="vwf_raw", mode="abs")
        a.bcs(label="hb_swallow")
        a.op("sta", addr=V_IDX, mode="long")
        a.jmp(addr="hb_done", mode="abs")
    if not vwf:
        a.op("lda", addr="raw_jb", mode="absx")
        a.cmp(imm=0xFE)
        a.beq(label="hb_done")
        a.op("sta", addr=V_JB, mode="long")
        a.cpx(imm=0x0010, m16=True)
        a.beq(label="hb_kspace")
        a.cpx(imm=0x0083, m16=True)
        a.beq(label="hb_kpunct")
        a.cpx(imm=0x0084, m16=True)
        a.beq(label="hb_kpunct")
        a.cpx(imm=0x000C, m16=True)
        a.beq(label="hb_kpunct")
        a.cpx(imm=0x000F, m16=True)
        a.beq(label="hb_kpunct")
        a.cpx(imm=0x0086, m16=True)
        a.beq(label="hb_kpunct")
        a.jmp(addr="hb_done", mode="abs")
        a.label("hb_kspace")
        a.op("lda", addr=0x00173B, mode="long")
        a.cmp(imm=0xFF)
        a.beq(label="hb_skipsp")
        a.cmp(imm=16)
        a.beq(label="hb_skipsp")
        a.cmp(imm=33)
        a.beq(label="hb_skipsp")
        a.cmp(imm=50)
        a.beq(label="hb_skipsp")
        a.jmp(addr="hb_done", mode="abs")
        a.label("hb_skipsp")
        a.jmp(addr="hb_fetch", mode="abs")
        a.label("hb_kpunct")
        a.jsr(addr="kinsoku_carry", mode="abs")
        a.jmp(addr="hb_done", mode="abs")
    a.label("hb_done")
    a.sep(imm=0x20)
    if vwf:
        a.jsr(addr="vwf_flush", mode="abs")
    a.op("lda", addr=V_IDX, mode="long")
    a.ply()
    a.plx()
    a.plb()
    a.plp()
    a.rtl()

    # ── 고아 부호 「함께 넘기기」(마스터 판정 2026-09-27④) ──────────────────────────
    # `h_raw`/`hb_raw` 가 지금 낼 글자가 부호(`.,!?」`)이고 그 자리가 줄 첫 칸이면 부른다.
    # 겹쳐 그리기(칸 하나에 두 글자) 없이 — **앞 글자를 지우고 새 줄 첫 칸으로 옮긴 뒤**, 커서를
    # 그 칸으로 세워 **호출자가 정상적으로 돌아가 부호를 그 다음 칸에 쓰게** 한다. 칸·색 버퍼는
    # `$0305`/`$0349`(WRAM 미러라 뱅크 무관, `long` 으로 쓴다) — 임시는 이 시점에 안 쓰는
    # `V_T0`(칸 번호)·`V_T1`(글자)·`V_RES`(색) 를 빌린다. `$02:B07B` 호출 전후로 DBR 을
    # `$02`(원 호출부와 같은 뱅크)로 잠깐 바꿨다 되돌린다 — 그 루틴이 무슨 DBR 을 기대하는지
    # 확실치 않아 **가장 가까운 안전값**으로 맞춘다(실기로 검산).
    if not vwf:
        a.label("kinsoku_carry")
        a.op("lda", addr=0x00173B, mode="long")
        a.cmp(imm=0xFF)
        a.bne(label="kc_chk16")  # 메시지 첫 글자 — 앞 칸이 없다, 손대지 않는다(먼 goto 라 반대로 짧게)
        a.jmp(addr="kc_ret", mode="abs")
        a.label("kc_chk16")
        a.cmp(imm=16)
        a.beq(label="kc_go")
        a.cmp(imm=33)
        a.beq(label="kc_go")
        a.cmp(imm=50)
        a.beq(label="kc_go")
        a.jmp(addr="kc_ret", mode="abs")
        a.label("kc_go")
        a.op("sta", addr=V_T0, mode="long")  # V_T0 = CUR(줄의 마지막 칸)
        a.rep(imm=0x20)
        a.op("and", imm=0x00FF, m16=True)
        a.tax()
        a.sep(imm=0x20)
        a.op("lda", addr=CELL_BASE, mode="longx")  # 앞 글자 보존
        a.op("sta", addr=V_T1, mode="long")
        a.op("lda", addr=0x000349, mode="longx")
        a.op("sta", addr=V_RES, mode="long")
        a.lda(imm=0x10)  # CUR 을 지운다(공백 코드)
        a.op("sta", addr=CELL_BASE, mode="longx")
        a.op("lda", addr=V_RES, mode="long")
        a.op("sta", addr=0x000349, mode="longx")
        a.op("lda", addr=V_T0, mode="long")
        a.op("sta", addr=0x001713, mode="long")
        a.lda(imm=0x02)
        a.pha()
        a.plb()
        a.jsl(addr=0x02B07B, mode="long")
        a.lda(imm=HOOK_BANK)
        a.pha()
        a.plb()
        a.op("lda", addr=V_T0, mode="long")
        a.clc()
        a.adc(imm=1)
        a.op("sta", addr=V_T0, mode="long")  # V_T0 = CUR+1(새 줄 첫 칸)
        a.rep(imm=0x20)
        a.op("and", imm=0x00FF, m16=True)
        a.tax()
        a.sep(imm=0x20)
        a.op("lda", addr=V_T1, mode="long")  # 앞 글자를 새 줄 첫 칸으로
        a.op("sta", addr=CELL_BASE, mode="longx")
        a.op("lda", addr=V_RES, mode="long")
        a.op("sta", addr=0x000349, mode="longx")
        a.op("lda", addr=V_T0, mode="long")
        a.op("sta", addr=0x001713, mode="long")
        a.lda(imm=0x02)
        a.pha()
        a.plb()
        a.jsl(addr=0x02B07B, mode="long")
        a.lda(imm=HOOK_BANK)
        a.pha()
        a.plb()
        a.op("lda", addr=V_T0, mode="long")  # 커서를 그 칸으로 — 호출자의 INC 가 그 다음 칸에 부호를 쓴다
        a.op("sta", addr=0x00173B, mode="long")
        a.label("kc_ret")
        a.rts()

    # ── 메뉴 이름 한 줄을 칸 배열에 채운다 (아이템 표 → $0305) ──────────────────────
    # 들어올 때: A/X/Y 8비트 · X = 표 색인(×2). 나갈 때: **Y = 채운 칸 수**(패딩 루프가 쓴다).
    # 지명(HUD·로드 메뉴)도 같은 꼴 — 표만 다르다(`places.py`). X = 색인×2, 표는 사전 뱅크의 2바이트 포인터.
    for name, pre, table, dest in (
        ("namecopy", "nc", item_table, CELLS),
        ("placecopy_a", "pa", place_tables[0], CELLS),
        ("placecopy_b", "pb", place_tables[1], CELLS),
        ("placecopy_e", "pe", place_tables[3], CELLS),
        ("placecopy_d", "pd", place_tables[2], CELLS),  # 디버그 창 워프 목록 전용 — 표는 c(맵 번호 색인·왼쪽 맞춤 — 마스터 11-28), 고정을 풀지 않고 글자 코드를 링에 남긴다(11-28)
        (
            "placecopy_c",
            "pc",
            place_tables[2],
            CELLS + 6,
        ),  # 로드 메뉴 슬롯 줄 — `$030B` 부터(번호·레벨 뒤)
        ("spellcopy", "sc", spell_table, CELLS),  # 필드 주문 목록
    ):
        a.label(name)
        a.php()
        a.phb()
        a.sep(imm=0x20)
        a.rep(imm=0x10)
        a.lda(imm=HOOK_BANK)
        a.pha()
        a.plb()
        if pre == "pb":  # HUD 지명을 새로 그린다 — 앞 지명의 고정을 푼다(X = 표 색인, 지킨다)
            a.phx()
            a.lda(imm=0x00)
            a.ldx(imm=0x0000, m16=True)
            a.label("pb_unpin")
            a.op("sta", addr=pin, mode="longx")
            a.inx()
            a.cpx(imm=nslot, m16=True)
            a.bne(label="pb_unpin")
            a.plx()
        a.op("lda", addr=table, mode="longx")
        a.op("sta", addr=0x000006, mode="long")
        a.op("lda", addr=table + 1, mode="longx")
        a.op("sta", addr=0x000007, mode="long")
        a.lda(imm=table >> 16)
        a.op("sta", addr=0x000008, mode="long")
        a.ldy(imm=0x0000, m16=True)
        a.ldx(imm=0x0000, m16=True)
        a.label(f"{pre}_loop")
        a.op(
            "lda", dp=0x06, mode="indlongy"
        )  # ⚠ `[dp],Y` 다 — `[dp]`($A7) 로 쓰면 첫 글자만 읽는다  # LDA [$06],Y — ⚠ 뱅크는 $08 이 정한다
        a.cmp(imm=0xFF)
        a.beq(label=f"{pre}_end")
        # 선두가 아니면 아래서 `V_RAW` 를 쓴다 — 이 루프가 먼저 넣어야 한다(안 넣으면 다른 경로가 남긴
        # 묵은 바이트가 찍힌다: HUD 지명 앞 공백이 「オオ」로 나왔다, 2026-09-26)
        a.op("sta", addr=V_RAW, mode="long")
        a.phx()
        a.rep(imm=0x20)
        a.op("and", imm=0x00FF, m16=True)
        a.tax()
        a.sep(imm=0x20)
        a.op("lda", addr="lead_tab", mode="longx")
        a.plx()
        a.cmp(imm=0xFF)
        a.bne(label=f"{pre}_lead")
        a.op("lda", addr=V_RAW, mode="long")  # 🔴 선두가 아니다 — **원본 바이트**를 되찾는다
        a.bra(label=f"{pre}_plain")
        a.label(f"{pre}_lead")
        a.op("sta", addr=V_IDX + 1, mode="long")  # 선두 서수
        a.iny()
        a.op(
            "lda", dp=0x06, mode="indlongy"
        )  # ⚠ `[dp],Y` 다 — `[dp]`($A7) 로 쓰면 첫 글자만 읽는다
        a.op("sta", addr=V_IDX, mode="long")  # 색인 하위
        a.phx()
        a.phy()
        a.jsr(addr="alloc", mode="abs")
        if pre == "pb":  # HUD 지명 — 이 칸을 고정한다(alloc 은 잡은 칸을 V_T1 에 남긴다)
            a.pha()
            a.op("lda", addr=V_T1, mode="long")
            a.rep(imm=0x20)
            a.op("and", imm=0x00FF, m16=True)
            a.tax()
            a.sep(imm=0x20)
            a.lda(imm=0x01)
            a.op("sta", addr=pin, mode="longx")
            a.pla()
        if vwf and pre in ("nc", "sc", "pd", "pe"):  # 목록 줄 이름(pd = 디버그 창 워프 목록의 지명 줄 — HUD 복사(pb)와 달리 줄마다 고정을 풀지 않고 링으로 지킨다, 11-28) — 잡은 글자 코드를 링에 남긴다(`vwf_live` 가 지킨다)
            a.pha()
            a.op("lda", addr=kv["V_LIDX"], mode="long")
            a.rep(imm=0x20)
            a.op("and", imm=0x00FF, m16=True)
            a.tax()
            a.sep(imm=0x20)
            a.pla()
            a.op("sta", addr=kv["V_LIST"], mode="longx")
            a.pha()
            a.op("lda", addr=kv["V_LIDX"], mode="long")
            a.inc()
            a.cmp(imm=LIST_N)
            a.bcc(label=f"{pre}_lok")
            a.lda(imm=0x00)
            a.label(f"{pre}_lok")
            a.op("sta", addr=kv["V_LIDX"], mode="long")
            a.pla()
        a.ply()
        a.plx()
        a.label(f"{pre}_plain")
        a.op("sta", addr=dest, mode="longx")
        a.inx()
        a.iny()
        a.bra(label=f"{pre}_loop")
        a.label(f"{pre}_end")
        a.txy()  # Y = 채운 칸 수
        a.plb()
        a.plp()
        a.rtl()

    # ── 쪽 지우기 직전 스냅 ($02:E327 → JSR $FE80 → JSL 여기) ─────────────────────────
    # `$1777`≠0 이면 엔진이 안 지우니 복사하지 않는다. 진입은 8비트(엔진 `SEP #$30`), 돌아갈 땐 상태를 그대로.
    a.label("pagesnap")
    if vwf:
        a.php()
        a.rep(imm=0x30)
        a.pha()
        a.phx()
        a.sep(imm=0x20)
        a.op("lda", addr=0x001777, mode="long")
        a.bne(label="ps_done")
        a.rep(imm=0x10)
        a.ldx(imm=0x0000, m16=True)
        a.label("ps_l")
        a.op("lda", addr=CELL_BASE, mode="longx")
        a.op("sta", addr=kv["V_PREV"], mode="longx")
        a.inx()
        a.cpx(imm=68, m16=True)
        a.bne(label="ps_l")
        a.label("ps_done")
        a.rep(imm=0x30)
        a.plx()
        a.pla()
        a.plp()
    a.rtl()

    # ── 13칸 고정 문자열 한 줄 (전투 커맨드·파티 이름) ─────────────────────────────
    # A4 값(`$02:ADD7`, 목적지 `$030F`)도 같은 꼴 — 목적지만 다르다.
    for name, pre, dest in (("name13", "n13", CELL_BASE), ("name13_v", "n13v", CELL_BASE + 10)):
        a.label(name)
        a.php()
        if vwf:  # 앞 창(로그)이 화면에 남은 채 이 창이 칸 배열을 덮는다 — 슬롯을 지키려고 덮기 전 사본을 둔다
            a.rep(imm=0x30)
            a.pha()
            a.phx()
            a.ldx(imm=0x0000, m16=True)
            a.sep(imm=0x20)
            a.label(f"{pre}_sv")
            a.op("lda", addr=CELL_BASE, mode="longx")
            a.op("sta", addr=kv["V_PREV"], mode="longx")
            a.inx()
            a.cpx(imm=68, m16=True)
            a.bne(label=f"{pre}_sv")
            a.rep(imm=0x30)
            a.plx()
            a.pla()
        a.rep(imm=0x30)
        a.inc()  # A = 길이−1 → **칸 수**
        a.op("sta", addr=V_N13, mode="long")
        a.sep(imm=0x20)
        a.lda(imm=HOOK_BANK)
        a.pha()
        a.plb()
        a.lda(imm=DICT_BANK)
        a.op("sta", addr=0x000008, mode="long")  # [$06] 의 뱅크 — 문자열은 우리 뱅크에 있다
        a.ldy(imm=0x0000, m16=True)  # 소스 커서
        a.ldx(imm=0x0000, m16=True)  # 칸 커서
        a.label(f"{pre}_loop")
        a.rep(imm=0x20)
        a.txa()
        a.op("cmp", addr=V_N13, mode="long")
        a.sep(imm=0x20)
        a.bcs(label=f"{pre}_end")
        a.op("lda", dp=0x06, mode="indlongy")
        a.cmp(imm=0xFF)
        a.beq(label=f"{pre}_pad")
        a.op("sta", addr=V_RAW, mode="long")  # 표 조회가 A 를 덮으므로 미리 보관한다
        a.phx()
        a.rep(imm=0x20)
        a.op("and", imm=0x00FF, m16=True)
        a.tax()
        a.sep(imm=0x20)
        a.op("lda", addr="lead_tab", mode="longx")
        a.plx()
        a.cmp(imm=0xFF)
        a.bne(label=f"{pre}_lead")
        a.op("lda", addr=V_RAW, mode="long")  # 🔴 선두가 아니다 — **원본 바이트**를 되찾는다
        a.bra(label=f"{pre}_put")
        a.label(f"{pre}_lead")
        a.op("sta", addr=V_IDX + 1, mode="long")
        a.iny()
        a.op("lda", dp=0x06, mode="indlongy")
        a.op("sta", addr=V_IDX, mode="long")
        a.phx()
        a.phy()
        a.jsr(addr="alloc", mode="abs")
        a.ply()
        a.plx()
        a.label(f"{pre}_put")
        a.op("sta", addr=dest, mode="longx")
        a.inx()
        a.iny()
        a.bra(label=f"{pre}_loop")
        a.label(f"{pre}_pad")
        a.label(f"{pre}_padloop")
        # 남은 칸은 공백으로 — ⚠ 매번 다시 싣는다. 아래 비교의 `TXA` 가 A 를 덮어 둘째 칸부터 칸 번호가
        # 찍혔다(A4 값 「안 함 4」, 2026-09-26 — 라벨은 데이터가 이미 공백으로 차 있어 안 드러났다)
        a.lda(imm=0x10)
        a.op("sta", addr=dest, mode="longx")
        a.inx()
        a.rep(imm=0x20)
        a.txa()
        a.op("cmp", addr=V_N13, mode="long")
        a.sep(imm=0x20)
        a.bcc(label=f"{pre}_padloop")
        a.label(f"{pre}_end")
        a.lda(imm=0x00)
        a.pha()
        a.plb()  # ⚠ 원본 MVN 처럼 DB = $00 으로 남긴다
        a.plp()
        a.rtl()

    # ── 오프닝(D1) 대본 다음 바이트 ($1E:DF44 에서 JSL, 인라인 코드를 통째로 갈아 끼운다) ──
    # `h_fetch`(위 `hook`)와 뼈대가 같다 — 다른 건 **fetch 방식뿐**이다. 인게임은 `$3F/$40`
    # 포인터 + `JSR $E784` 지만, 오프닝은 `[$23],y`(Y 는 `$1B44`, 호출 직전 `$1E:DF41` 이 이미
    # 채워 뒀다) — 그래서 `fetch` 를 호출하는 대신 이 자리에서 직접 읽는다. 조사·2음절 대기
    # (`V_PEND*`)까지 인게임과 **같은 전역**을 그대로 쓴다(오프닝·인게임은 동시에 안 돈다).
    a.label("open_fetch")
    a.php()
    a.phb()  # 🔴 원래 DBR 을 먼저 실어 둔다 — 안 그러면 끝의 plb() 가 엉뚱한 바이트를 집어 탈선한다
    a.sep(imm=0x20)
    a.rep(imm=0x10)
    a.phx()
    a.phy()
    a.lda(imm=HOOK_BANK)
    a.pha()
    a.plb()
    # 크롤은 오프닝·엔딩(`$210C=$03`, 컨텍스트 1 → 워드 $3000)과 **스태프롤**(`$210C=$22`, 인게임
    # 배치 그대로 — 글자는 BG1, 베이스 워드 $1000)에서 돈다. 인게임 배치(0)에서 크롤이 돌면 스태프롤이다
    # ⇒ 컨텍스트 2. 예전엔 여기서 늘 1 로 박아 스태프롤 글리프가 $3000 으로 가 가나가 보였다(2026-09-26).
    a.op("lda", addr=V_CTX, mode="long")
    a.bne(label="o_ctx_ok")
    a.lda(imm=0x02)
    a.op("sta", addr=V_CTX, mode="long")
    a.jsr(addr="cache_reset", mode="abs")  # 다른 베이스에 올린 글리프를 「있음」으로 치지 않게
    a.label("o_ctx_ok")
    if vwf:  # 가변 폭은 컨텍스트 1(오프닝·엔딩)에서만 — 스태프롤(2)은 전각 유지(마스터 10-08)
        a.op("lda", addr=V_CTX, mode="long")
        a.cmp(imm=0x01)
        a.bne(label="o_ctx_no")
        a.lda(imm=0x01)
        a.bra(label="o_ctx_set")
        a.label("o_ctx_no")
        a.lda(imm=0x00)
        a.label("o_ctx_set")
        a.op("sta", addr=kv["V_OPEN"], mode="long")
    a.op("lda", addr=V_PEND_N, mode="long")
    a.beq(label="o_fetch")
    a.op("lda", addr=V_PEND + 0, mode="long")
    a.op("sta", addr=V_IDX, mode="long")
    a.op("lda", addr=V_PEND + 1, mode="long")
    a.op("sta", addr=V_PEND + 0, mode="long")
    a.op("lda", addr=V_PEND + 2, mode="long")
    a.op("sta", addr=V_PEND + 1, mode="long")
    a.op("lda", addr=V_PEND_N, mode="long")
    a.dec()
    a.op("sta", addr=V_PEND_N, mode="long")
    a.jmp(addr="o_done", mode="abs")  # 커서 사본(`V_OCUR`)이 붙어 `bra` 로는 안 닿는다

    a.label("o_fetch")
    a.op("lda", dp=0x23, mode="indlongy")
    a.pha()  # STY 엔 long 이 없다(65816 명세) — 커서는 A 로 옮겨 stz long 대신 sta long 으로 쓴다
    a.iny()
    a.rep(imm=0x20)
    a.tya()
    a.op("sta", addr=OPEN_CURSOR, mode="long")
    a.op("sta", addr=V_OCUR, mode="long")  # 줄 끝에 `open_advance` 가 `$1B81` 로 되돌려 준다
    a.sep(imm=0x20)
    a.pla()
    a.op("sta", addr=V_IDX, mode="long")
    # 🔴 **페이지 경계(`$FF`)·메시지 끝(`$E0`/`$E4`)에서 캐시를 비운다**(관리자 제안,
    # 2026-09-17 — 박스 클리어 자리를 찾는 대신, 이미 가로채는 바이트 흐름 안의 페이지
    # 제어 코드를 그대로 쓴다). 화면이 어차피 지워지는 자리라 지금 보이는 글자를 갈아칠
    # 위험이 없다 — 한 페이지 고유 음절 최대 64 < 슬롯 80 이니 **페이지마다 비우면 몇
    # 바퀴를 돌아도 풀이 안 터진다**(무한 반복되는 오프닝 실측 — devlog 09-17).
    a.cmp(imm=0xFF)
    a.beq(label="o_pagebreak")
    a.cmp(imm=0xE0)
    a.beq(label="o_pagebreak")
    a.cmp(imm=0xE4)
    a.bne(label="o_notpage")
    a.label("o_pagebreak")
    a.jsr(addr="cache_reset", mode="abs")
    if vwf:
        a.jsr(addr="vwf_crawl_nl", mode="abs")  # 쪽이 바뀌면 칸·px 커서를 처음으로
    a.label("o_notpage")
    a.op("lda", addr=V_IDX, mode="long")  # cache_reset 이 A/X 를 비운다 — 원본 바이트를 되찾는다
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr="lead_tab", mode="absx")
    a.cmp(imm=0xFF)
    if vwf:
        a.bne(label="o_lead")
        a.jmp(addr="o_raw", mode="abs")  # `beq` 로는 안 닿는다
        a.label("o_lead")
    else:
        a.beq(label="o_done")
    a.op("sta", addr=V_IDX + 1, mode="long")  # 선두 서수
    a.op("lda", dp=0x23, mode="indlongy")
    a.pha()
    a.iny()
    a.rep(imm=0x20)
    a.tya()
    a.op("sta", addr=OPEN_CURSOR, mode="long")
    a.op("sta", addr=V_OCUR, mode="long")
    a.sep(imm=0x20)
    a.pla()
    a.op("sta", addr=V_IDX, mode="long")  # 색인 하위
    a.op("lda", addr=V_IDX + 1, mode="long")
    a.cmp(imm=josa_ord)
    a.bne(label="o_glyph")
    a.op("lda", addr=V_IDX, mode="long")
    a.cmp(imm=encode.JOSA_BASE)
    a.bcc(label="o_glyph")
    a.op("and", imm=0x0F)
    a.jsr(addr="josa", mode="abs")
    a.op("sta", addr=V_IDX, mode="long")
    a.op("lda", addr=V_TMP, mode="long")
    a.beq(label="o_fetch")
    a.bra(label="o_done")

    a.label("o_glyph")
    a.rep(imm=0x20)
    a.op("lda", addr=V_IDX, mode="long")
    a.op("sta", addr=V_LAST, mode="long")
    a.sep(imm=0x20)
    if vwf:
        a.op("lda", addr=kv["V_OPEN"], mode="long")
        a.beq(label="o_alloc")
        a.jsr(addr="vwf_glyph", mode="abs")
        a.bcs(label="o_swallow")
        a.op("sta", addr=V_IDX, mode="long")
        a.op("lda", addr=kv["V_OCELL"], mode="long")
        a.inc()
        a.op("sta", addr=kv["V_OCELL"], mode="long")
        a.bra(label="o_done")
        a.label("o_alloc")
    a.jsr(addr="alloc", mode="abs")
    a.op("sta", addr=V_IDX, mode="long")
    a.label("o_done")
    a.sep(imm=0x20)
    if vwf:
        a.jsr(addr="vwf_flush", mode="abs")
    a.op("lda", addr=V_IDX, mode="long")
    a.ply()
    a.plx()
    a.plb()
    a.plp()
    a.rtl()

    if vwf:
        a.label("o_swallow")  # 삼켰다 — 합성 루틴이 Y 를 썼으니 소비한 바이트 커서(`V_OCUR`)로 Y 를 되살려 다음 글자로
        a.rep(imm=0x20)
        a.op("lda", addr=V_OCUR, mode="long", m16=True)
        a.tay()
        a.sep(imm=0x20)
        a.jmp(addr="o_fetch", mode="abs")
        a.label("o_raw")  # X = 원본 1바이트
        a.op("lda", addr=kv["V_OPEN"], mode="long")
        a.beq(label="o_done")
        a.cpx(imm=0x00CF, m16=True)
        a.bcc(label="o_prn")
        a.bne(label="o_done")  # $CF 가 아닌 제어 — 그대로
        a.jsr(addr="vwf_crawl_nl", mode="abs")  # 줄바꿈
        a.jmp(addr="o_done", mode="abs")
        a.label("o_prn")
        a.jsr(addr="vwf_raw", mode="abs")
        a.bcs(label="o_swallow")
        a.op("sta", addr=V_IDX, mode="long")
        a.op("lda", addr=kv["V_OCELL"], mode="long")
        a.inc()
        a.op("sta", addr=kv["V_OCELL"], mode="long")
        a.jmp(addr="o_done", mode="abs")


    # ── 오너 표를 비운다(페이지 경계) — A/X 를 자유롭게 쓴다, 호출부가 원본 바이트를 되찾는다 ──
    a.label("cache_reset")
    a.sep(imm=0x20)
    a.lda(imm=0x00)  # 화면 기준 비트표(LIVE·TMP·CUR) — 컨텍스트가 바뀌면 옛 타일맵 기준이 무의미하다
    a.ldx(imm=0x0000, m16=True)
    a.label("cr_live")
    a.op("sta", addr=LIVE_BASE, mode="longx")
    a.inx()
    a.cpx(imm=0x0044, m16=True)
    a.bne(label="cr_live")
    a.lda(imm=0xFF)  # 캐시 표 — 실제 글리프 색인(최대 $08FF)은 절대 안 되는 값으로 비운다
    a.ldx(imm=0x0000, m16=True)
    a.label("cr_loop")
    a.op("sta", addr=owner_lo, mode="longx")
    a.op("sta", addr=owner_hi, mode="longx")
    a.inx()
    a.cpx(imm=nslot, m16=True)
    a.bne(label="cr_loop")
    a.lda(imm=0x00)
    a.op("sta", addr=V_NEXT, mode="long")
    # 고정 칸은 인게임(컨텍스트 0)에선 둔다 — HUD 가 계속 떠 있다. 오프닝·엔딩·스태프롤로 가면 푼다(풀 전체를 쓴다).
    a.op("lda", addr=V_CTX, mode="long")
    a.beq(label="cr_keep")
    a.lda(imm=0x00)
    a.ldx(imm=0x0000, m16=True)
    a.label("cr_pinclr")
    a.op("sta", addr=pin, mode="longx")
    a.inx()
    a.cpx(imm=nslot, m16=True)
    a.bne(label="cr_pinclr")
    a.label("cr_keep")
    a.rts()

    # ── 폰트 벌크카피 트램펄린의 착지점 — `JSL` 로 불려 `cache_reset`(근접 호출 규약)을
    #    감싼다. 원 호출부(`$1E:D2CB` 등)의 A/X/Y 폭을 모르므로 여기서 강제로 맞춘다 ──
    a.label("font_reset")
    a.php()
    a.sep(imm=0x20)
    a.rep(imm=0x10)
    a.jsr(addr="cache_reset", mode="abs")
    a.plp()
    a.rtl()

    # ── 오프닝 줄 끝(`$1E:E0BB`) — 줄 시작 커서를 「칸 수」가 아니라 **소비한 바이트**로 올린다.
    #    호출부의 A 폭이 경로마다 다르다(8/16) — php/plp 로 감싸 16비트로 고정하고 A 만 쓴다.
    #    ⚠ `$1B81` 은 DBR 에 기대지 않고 long 으로 쓴다(뱅크 $00 WRAM 미러).
    a.label("open_advance")
    a.php()
    a.rep(imm=0x20)
    a.op("lda", addr=V_OCUR, mode="long", m16=True)
    a.op("sta", addr=OPEN_LINE, mode="long", m16=True)
    a.plp()
    a.rtl()

    # ── PPU 배치 자리(`$00:8082` 류) — 원본의 `LDA #imm / STA $210C` 를 대신하고 컨텍스트를 세운다.
    #    호출부는 A 8비트(직전이 `LDA #$0C / STA $210A`). 뱅크 $00 코드지만 DBR 에 안 기댄다.
    #    🔴 컨텍스트가 **바뀌면 글리프 캐시를 비운다** — 캐시는 글리프 색인만 보고 베이스는 안 본다.
    #    안 비우면 $3000 에 올린 글리프가 $2000 화면에서 「이미 있음」으로 히트해 가나가 보인다.
    for name, imm, ctx in (("ctx_game", 0x22, 0), ("ctx_open", 0x03, 1)):
        a.label(name)
        a.php()
        a.sep(imm=0x20)
        a.rep(imm=0x10)
        a.phx()
        a.lda(imm=imm)
        a.op("sta", addr=PPU_BG34NBA, mode="long")
        a.lda(imm=ctx)
        a.op("cmp", addr=V_CTX, mode="long")
        a.beq(label=f"{name}_same")
        a.op("sta", addr=V_CTX, mode="long")
        a.jsr(addr="cache_reset", mode="abs")
        a.label(f"{name}_same")
        a.plx()
        a.plp()
        a.sep(imm=0x20)  # 호출부는 A 8비트 — 원본처럼 A = 즉치로 돌려준다
        a.lda(imm=imm)
        a.rtl()
    a.label("ctx_open_x")
    a.op("php")
    a.sep(imm=0x20)
    a.rep(imm=0x10)
    a.op("pha")
    a.phx()
    a.lda(imm=0x03)
    a.op("sta", addr=PPU_BG34NBA, mode="long")
    a.lda(imm=1)
    a.op("cmp", addr=V_CTX, mode="long")
    a.beq(label="ctx_open_x_same")
    a.op("sta", addr=V_CTX, mode="long")
    a.jsr(addr="cache_reset", mode="abs")
    a.label("ctx_open_x_same")
    a.plx()
    a.op("pla")
    a.op("plp")
    a.rtl()

    # ── 대본 다음 바이트 (원본 $02:E784 과 같은 동작) ────────────────────────────────
    a.label("fetch")
    a.op("lda", addr=0x003F, mode="abs")
    a.clc()
    a.adc(imm=0x01)
    a.op("sta", addr=0x003F, mode="abs")
    a.op("lda", addr=0x0040, mode="abs")
    a.adc(imm=0x00)
    a.op("sta", addr=0x0040, mode="abs")
    a.op("lda", dp=0x3F, mode="indlong")
    a.rts()

    # ── 슬롯 하나를 잡고 글리프를 큐에 넣는다 (색인 = V_IDX) ─────────────────────────
    # 🔴 **먼저 캐시를 본다**(status 13.5 원 설계 — 구현에서 빠져 있던 검사). 이미 어느
    # 슬롯이 이 글리프를 담고 있으면 **그 슬롯을 그대로 돌려준다** — 새로 안 뺏는다. 캐시가
    # 없으면 같은 화면 안에서 슬롯 수(nslot)보다 글자 **인스턴스**가 많을 때(반복 포함) 라운드
    # 로빈이 이미 그려진 앞 글자의 타일을 뒤 글자가 덮어쓴다(오프닝 첫 페이지 실기로 확인,
    # 2026-09-16 — 대사창은 68 < 80 이라 우연히 안 터졌을 뿐이다).
    a.label("alloc")
    a.sep(imm=0x20)
    a.ldx(imm=0x0000, m16=True)
    a.label("ac_scan")
    a.op("lda", addr=owner_lo, mode="longx")
    a.op("cmp", addr=V_IDX, mode="long")
    a.bne(label="ac_next")
    a.op("lda", addr=owner_hi, mode="longx")
    a.op("cmp", addr=V_IDX + 1, mode="long")
    a.beq(label="ac_hit")
    a.label("ac_next")
    a.inx()
    a.cpx(imm=nslot, m16=True)
    a.bne(label="ac_scan")
    a.bra(label="al_miss")
    # 🔴 **늙은 히트는 다시 올린다**(2026-09-20 실기 — 소니아 카드의 「다루는」이 「다성는」으로).
    #    라운드로빈은 히트해도 나이를 안 되돌리므로, 60여 할당 전에 올린 글리프(로우 카드의 「크루스」)를
    #    지금 화면이 다시 쓰면 그 슬롯이 몇 글자 뒤 「성」에게 밀려 **화면에 남은 글자가 바뀐다.**
    #    남은 수명이 `REALLOC_AGE` 미만이면 오너 표를 비우고 새 슬롯으로 옮긴다(재업로드 한 번이 비용).
    a.label("ac_hit")
    a.txa()
    a.op("sta", addr=V_T1, mode="long")
    a.op("lda", addr=pin, mode="longx")  # 고정 칸은 나이와 상관없이 그대로 쓴다
    a.beq(label="ac_unpinned")
    a.jmp(addr="ac_fresh", mode="abs")
    a.label("ac_unpinned")
    a.op("lda", addr=V_NEXT, mode="long")
    a.clc()
    a.op("sbc", addr=V_T1, mode="long")  # 나이 = V_NEXT - slot - 1 (빌림이 나면 한 바퀴 보정) — 부호가 아니라 **빌림**으로 본다(슬롯이 128개를 넘는다)
    a.bcs(label="ac_age")
    a.clc()
    a.adc(imm=nslot)
    a.label("ac_age")
    a.cmp(imm=nslot - REALLOC_MARGIN)
    a.bcc(label="ac_fresh")
    a.lda(imm=0xFF)
    a.op("sta", addr=owner_lo, mode="longx")
    a.op("sta", addr=owner_hi, mode="longx")
    a.bra(label="al_miss")
    a.label("ac_fresh")
    a.op("lda", addr="slot_code", mode="absx")
    a.jmp(addr="al_ret", mode="abs")  # `bra` 로는 안 닿을 수 있다 — 아래 al_miss 본문이 길다

    a.label("al_miss")
    if vwf:
        a.lda(imm=0x00)
        a.op("sta", addr=kv["V_LM"], mode="long")  # 모드 0: 지금 쪽 + 앞 쪽 보호(`vwf_live`)
    a.lda(imm=nslot)
    a.op("sta", addr=V_T0, mode="long")  # 한 바퀴 넘게 돌지 않게(전부 고정일 리는 없지만)
    a.label("al_try")
    a.op("lda", addr=V_NEXT, mode="long")
    a.cmp(imm=nslot)
    a.bcc(label="al_t0")
    a.lda(imm=0x00)
    a.op("sta", addr=V_NEXT, mode="long")
    a.label("al_t0")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    if xfrom < nslot:  # 크롤 전용 슬롯(오프닝·엔딩)은 인게임에서 건너뛴다 — 메뉴 라벨이 그 타일을 쓴다
        a.cpx(imm=xfrom, m16=True)
        a.bcc(label="al_nx")
        a.op("lda", addr=V_CTX, mode="long")
        a.cmp(imm=0x01)
        a.bne(label="al_skip")
        a.label("al_nx")
    a.op("lda", addr=pin, mode="longx")
    if vwf:
        a.bne(label="al_skip")
        a.jsr(addr="vwf_live", mode="abs")  # 화면에 살아 있는 칸은 건너뛴다(`hook_vwf.vwf_live`)
        a.bcc(label="al_take")
    else:
        a.beq(label="al_take")
    a.label("al_skip")
    a.op("lda", addr=V_NEXT, mode="long")
    a.inc()
    a.op("sta", addr=V_NEXT, mode="long")
    a.op("lda", addr=V_T0, mode="long")
    a.dec()
    a.op("sta", addr=V_T0, mode="long")
    a.bne(label="al_try")
    if vwf and PHASE2:  # 한 바퀴 다 보호 대상 — 앞 쪽 보호를 포기하고 **지금 쪽 칸만** 지키며 한 바퀴 더(모드 1). 모드 1 에서도 실패하면(지금 쪽이 슬롯 전부 — 불가능에 가깝다) 그냥 쓴다
        a.op("lda", addr=kv["V_LM"], mode="long")
        a.cmp(imm=0x02)  # 🔴 3단계(12-01): 0 = 칸 배열+앞 쪽+목록 링+화면(LIVE) · 1 = 칸 배열+화면 · 2 = 칸 배열만 · 그래도 실패면 그냥 쓴다
        a.bcs(label="al_take")
        a.inc()
        a.op("sta", addr=kv["V_LM"], mode="long")
        a.lda(imm=nslot)
        a.op("sta", addr=V_T0, mode="long")
        a.jmp(addr="al_try", mode="abs")
    a.label("al_take")
    a.op("lda", addr=V_NEXT, mode="long")
    a.cmp(imm=nslot)
    a.bcc(label="al0")
    a.lda(imm=0x00)  # 표 밖으로 새지 않게 가둔다
    a.label("al0")
    a.op("sta", addr=V_T1, mode="long")
    a.inc()
    a.cmp(imm=nslot)
    a.bcc(label="al1")
    a.lda(imm=0x01)  # 한 바퀴 다 돌았다 — 화면에 남은 글자가 덮일 수 있다(계측, 조용히 안 넘긴다)
    a.op("sta", addr=V_OVERFLOW, mode="long")
    a.lda(imm=0x00)
    a.label("al1")
    a.op("sta", addr=V_NEXT, mode="long")
    a.jsr(addr="q_wait", mode="abs")  # 큐가 가득이면 NMI 가 비울 때까지 기다린다(넘치면 앞 항목이 통째로 사라진다)
    a.op("lda", addr=V_HEAD, mode="long")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr=V_T1, mode="long")
    a.op("sta", addr=Q_SLOT, mode="longx")
    a.op("lda", addr=V_IDX, mode="long")
    a.op("sta", addr=Q_LO, mode="longx")
    a.op("lda", addr=V_IDX + 1, mode="long")
    a.op("sta", addr=Q_HI, mode="longx")
    a.op("lda", addr=V_CTX, mode="long")  # 이 큐 항목이 인게임/오프닝 어느 쪽인지 같이 싣는다
    a.op("sta", addr=Q_CTX, mode="longx")
    a.op("lda", addr=V_HEAD, mode="long")
    a.inc()
    a.op("and", imm=QN - 1)
    a.op("sta", addr=V_HEAD, mode="long")
    a.op("lda", addr=V_T1, mode="long")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr=V_IDX, mode="long")  # 캐시 갱신 — 이 슬롯이 이제 이 글리프를 담는다
    a.op("sta", addr=owner_lo, mode="longx")
    a.op("lda", addr=V_IDX + 1, mode="long")
    a.op("sta", addr=owner_hi, mode="longx")
    if vwf:
        a.lda(imm=0x00)
        a.op("sta", addr=kv["V_LM"], mode="long")
    a.op("lda", addr="slot_code", mode="absx")
    a.label("al_ret")
    a.rts()

    # ── 런타임 조사 (A = k) ─────────────────────────────────────────────────────────
    a.label("josa")
    a.op("sta", addr=V_T1, mode="long")
    a.op("lda", addr=V_JB, mode="long")
    a.cmp(imm=0xFF)
    a.beq(label="j_glyph")
    a.op("eor", imm=0x01)  # 1(받침 있음) → b=0 · 0(없음) → b=1
    a.bra(label="j_e")
    a.label("j_glyph")
    a.rep(imm=0x30)
    a.op("lda", addr=V_LAST, mode="long")
    a.op("sta", addr=V_T0, mode="long")
    a.lsr()
    a.lsr()
    a.lsr()
    a.tax()
    a.op("lda", addr=V_T0, mode="long")
    a.op("and", imm=0x0007, m16=True)
    a.tay()
    a.sep(imm=0x20)
    a.op("lda", addr="batchim", mode="absx")
    a.op("and", addr="bitmask", mode="absy")
    a.beq(label="j_no")
    a.lda(imm=0x00)
    a.bra(label="j_e")
    a.label("j_no")
    a.lda(imm=0x01)
    a.label("j_e")
    a.op("sta", addr=V_TMP, mode="long")
    a.op("lda", addr=V_T1, mode="long")
    a.asl()
    a.clc()
    a.op("adc", addr=V_TMP, mode="long")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr="josa_len", mode="absx")
    a.op("sta", addr=V_TMP, mode="long")
    a.beq(label="j_done")
    a.op("lda", addr="josa_i0lo", mode="absx")
    a.op("sta", addr=V_IDX, mode="long")
    a.op("lda", addr="josa_i0hi", mode="absx")
    a.op("sta", addr=V_IDX + 1, mode="long")
    if not vwf:
        a.phx()
        a.jsr(addr="alloc", mode="abs")
        a.plx()
        a.op("sta", addr=V_RES, mode="long")
    a.op("lda", addr=V_TMP, mode="long")
    a.cmp(imm=0x02)
    a.bcc(label="j_done")
    if vwf:  # 첫 글리프 색인은 V_IDX 에 두고, 둘째는 색인 두 바이트로 대기시킨다(그리는 건 VWF 가)
        a.op("lda", addr="josa_i1lo", mode="absx")
        a.op("sta", addr=V_PEND + 0, mode="long")
        a.op("lda", addr="josa_i1hi", mode="absx")
        a.op("sta", addr=V_PEND + 1, mode="long")
    else:
        a.op("lda", addr="josa_i1lo", mode="absx")
        a.op("sta", addr=V_IDX, mode="long")
        a.op("lda", addr="josa_i1hi", mode="absx")
        a.op("sta", addr=V_IDX + 1, mode="long")
        a.jsr(addr="alloc", mode="abs")
        a.op("sta", addr=V_PEND + 0, mode="long")
    a.lda(imm=0x01)
    a.op("sta", addr=V_PEND_N, mode="long")
    a.label("j_done")
    a.op("lda", addr=V_RES, mode="long")
    a.rts()

    # ── NMI 에서 큐를 비운다 ($00:FF20 에서 JSL) ─────────────────────────────────────
    a.label("drain")
    a.php()
    a.phb()
    a.sep(imm=0x20)
    a.rep(imm=0x10)
    a.phx()
    a.phy()
    a.lda(imm=HOOK_BANK)
    a.pha()
    a.plb()
    a.op("lda", addr=V_MAGIC, mode="long")
    a.cmp(imm=MAGIC)
    a.bne(label="d_init")  # 초기화 덩이가 길어져 `beq d_go` 가 안 닿는다 — 같은 뜻으로 뒤집어 `jmp`
    a.jmp(addr="d_go", mode="abs")
    a.label("d_init")
    a.lda(imm=0x00)
    a.op("sta", addr=PEND_F, mode="long")
    a.ldx(imm=0x0000, m16=True)
    a.label("d_liveclr")
    a.op("sta", addr=LIVE_BASE, mode="longx")
    a.inx()
    a.cpx(imm=0x0044, m16=True)
    a.bne(label="d_liveclr")
    a.lda(imm=0x00)
    for v in (V_HEAD, V_TAIL, V_NEXT, V_PEND_N, V_OVERFLOW, V_SKIPN):
        a.op("sta", addr=v, mode="long")
    a.lda(imm=0xFF)
    a.op("sta", addr=V_JB, mode="long")  # 조사: 글리프로 판정
    a.lda(imm=0xFF)  # 캐시 표 — 실제 글리프 색인(최대 $08FF)은 절대 안 되는 값으로 비운다
    a.ldx(imm=0x0000, m16=True)
    a.label("d_ownerclr")
    a.op("sta", addr=owner_lo, mode="longx")
    a.op("sta", addr=owner_hi, mode="longx")
    a.inx()
    a.cpx(imm=nslot, m16=True)
    a.bne(label="d_ownerclr")
    a.lda(imm=0x00)
    a.ldx(imm=0x0000, m16=True)
    a.label("d_pinclr")
    a.op("sta", addr=pin, mode="longx")
    a.inx()
    a.cpx(imm=nslot, m16=True)
    a.bne(label="d_pinclr")
    if vwf:
        a.lda(imm=0xFF)  # 목록 링 비움(슬롯 코드로 안 쓰이는 값)
        a.ldx(imm=0x0000, m16=True)
        a.label("d_listclr")
        a.op("sta", addr=kv["V_LIST"], mode="longx")
        a.inx()
        a.cpx(imm=LIST_N, m16=True)
        a.bne(label="d_listclr")
        a.lda(imm=0x00)
        a.op("sta", addr=kv["V_LIDX"], mode="long")
    if vwf:
        a.lda(imm=0x00)
        for v in ("V_VX", "V_VX_HI", "V_VS", "V_VD", "V_VO", "V_PS", "V_WM", "V_CUR", "V_MXD", "V_PALD", "V_WK"):
            a.op("sta", addr=kv[v], mode="long")
    a.lda(imm=MAGIC)
    a.op("sta", addr=V_MAGIC, mode="long")
    a.jmp(addr="d_end", mode="abs")
    a.label("d_go")
    #    🔴 12-02 맨 앞 시간 보호: 게임 자신의 VRAM 전송(`$00:AB54`)이 시간을 거의 다 썼으면(V ≥ 250 이거나 다음 프레임으로 넘어감 V < 225) 우리 일(팔레트·글리프 업로드·화면 훑기)을 이번 NMI 엔 통째로 건너뛴다 —
    #    우리 일이 ~10 스캔라인이라 원판 전송이 V=255 에 끝나는 프레임(전투 진입·맵 이동·로드)에서 NMI 가 프레임을 넘겨 화면 위쪽이 검게 깜빡였다(마스터 12-02, 원판 JP 는 0 회). 밀린 일은 다음 NMI 가 한다.
    a.op("lda", addr=0x002137, mode="long")
    a.op("lda", addr=0x00213D, mode="long")
    a.xba()
    a.op("lda", addr=0x00213D, mode="long")
    a.op("and", imm=0x01)
    a.beq(label="d_g1")
    a.jmp(addr="d_sk1", mode="abs")
    a.label("d_g1")
    a.xba()
    a.cmp(imm=225)
    a.bcs(label="d_g2")
    a.jmp(addr="d_sk1", mode="abs")
    a.label("d_g2")
    a.cmp(imm=250)
    a.bcc(label="d_g3")
    a.jmp(addr="d_sk1", mode="abs")
    a.label("d_g3")
    if vwf:
        a.op("lda", addr=kv["V_PALD"], mode="long")
        a.beq(label="d_np")
        a.dec()
        a.op("sta", addr=kv["V_PALD"], mode="long")
        a.jsr(addr="vwf_nmi_pal", mode="abs")
        a.label("d_np")
    #    🔴 12-02 시간 초과 보호: 게임 자신의 VRAM 전송(`$00:AB54`)이 이미 프레임을 넘겼으면(NMI 시작 V=225 인데 지금 V<225 = 다음 프레임 안) 글리프 업로드·화면 훑기를 이번엔 건너뛴다
    #    (다음 NMI 가 한다). 팔레트는 위에서 끝냈다. 로드 때 화면 위 한두 줄이 잘리던 것(마스터 12-02) — V 카운터는 `$2137` 래치 후 `$213D` 두 번(하위·상위).
    a.op("lda", addr=0x002137, mode="long")
    a.op("lda", addr=0x00213D, mode="long")
    a.xba()
    a.op("lda", addr=0x00213D, mode="long")
    a.op("and", imm=0x01)
    a.bne(label="d_vok")
    a.xba()
    a.cmp(imm=225)
    a.bcs(label="d_vok")
    a.jmp(addr="d_sk2", mode="abs")
    a.label("d_vok")
    a.lda(imm=0x00)
    a.op("sta", addr=V_SKIPN, mode="long")  # 건너뛰지 않았다 — 연속 횟수 처음부터
    a.jsr(addr="inval_step", mode="abs")  # 미룬 슬롯 비우기(큰 VRAM 전송 뒤) — 한 NMI 에 몇 칸씩
    a.lda(imm=0x80)
    a.op("sta", addr=0x2115, mode="abs")  # VMAIN — $2119 뒤 +1 워드
    a.lda(imm=DRAIN_MAX)
    a.op("sta", addr=V_CNT, mode="long")
    a.label("d_loop")
    a.op("lda", addr=V_TAIL, mode="long")
    a.op("cmp", addr=V_HEAD, mode="long")
    a.beq(label="d_end")
    a.op("and", imm=QN - 1)
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.jsr(addr="upload", mode="abs")
    a.op("lda", addr=V_TAIL, mode="long")
    a.inc()
    a.op("and", imm=QN - 1)
    a.op("sta", addr=V_TAIL, mode="long")
    a.op("lda", addr=V_CNT, mode="long")
    a.dec()
    a.op("sta", addr=V_CNT, mode="long")
    a.bne(label="d_loop")
    a.label("d_end")
    a.jsr(addr="live_scan", mode="abs")
    # 건너뛰기(시간 보호) — 연달아 두 번까지만. 세 번째는 시간이 빠듯해도 한다(안 그러면 `live_scan`·글리프 업로드·슬롯 비우기가 멈춰 화면 슬롯이 재배정되어 글자가 섞인다)
    a.label("d_sk1")
    a.op("lda", addr=V_SKIPN, mode="long")
    a.cmp(imm=0x02)
    a.bcs(label="d_f1")
    a.inc()
    a.op("sta", addr=V_SKIPN, mode="long")
    a.jmp(addr="d_fin", mode="abs")
    a.label("d_f1")
    a.jmp(addr="d_g3", mode="abs")
    a.label("d_sk2")
    a.op("lda", addr=V_SKIPN, mode="long")
    a.cmp(imm=0x02)
    a.bcs(label="d_f2")
    a.inc()
    a.op("sta", addr=V_SKIPN, mode="long")
    a.jmp(addr="d_fin", mode="abs")
    a.label("d_f2")
    a.jmp(addr="d_vok", mode="abs")
    a.label("d_fin")
    a.ply()
    a.plx()
    a.plb()
    a.plp()
    a.rtl()  # ⚠ NMI 스텁이 **JSL** 로 부른다 — RTS 로 닫으면 프레임마다 스택이 2바이트씩 어긋난다

    if tile2 is not None:
        # ── `$02:B07B` 의 코드→타일 표 포인터 만들기(원본 28B 를 이 JSL 이 대신한다) — **인게임(V_CTX=0)** 이면 확장 슬롯이 재배치된 표(`tile2`, 뱅크 `$3F`),
        #    오프닝·엔딩(컨텍스트 1·2)이면 원판 표(`$03:F3EC`)를 쓴다. 호출 때 `$0006` = 코드, `$0007` = 0 이고 A 8비트·X 16비트. 끝나면 `$0006/07` = 코드×2 + 표 주소, `$0008` = 표 뱅크.
        a.label("tablesel")
        a.php()
        a.sep(imm=0x20)
        a.op("lda", addr=V_CTX, mode="long")
        a.bne(label="ts_o")
        a.rep(imm=0x20)
        a.op("lda", addr=0x000006, mode="long", m16=True)
        a.asl()
        a.clc()
        a.op("adc", imm=HOOK_ORG, m16=True)
        a.op("sta", addr=0x000006, mode="long", m16=True)
        a.sep(imm=0x20)
        a.lda(imm=HOOK_BANK)
        a.op("sta", addr=0x000008, mode="long")
        a.plp()
        a.rtl()
        a.label("ts_o")
        a.rep(imm=0x20)
        a.op("lda", addr=0x000006, mode="long", m16=True)
        a.asl()
        a.clc()
        a.op("adc", imm=0xF3EC, m16=True)
        a.op("sta", addr=0x000006, mode="long", m16=True)
        a.sep(imm=0x20)
        a.lda(imm=0x03)
        a.op("sta", addr=0x000008, mode="long")
        a.plp()
        a.rtl()

    # ── VRAM 블록 전송(`$00:AB54` — 장면의 글자판·그림을 올리는 한 곳) 직전: **글리프 슬롯 타일을 덮는 전송이면 그 슬롯의 오너를 비운다** ───────────────────────
    #    원판 장면 로드(필드↔전투 따위)가 글꼴 시트·배경 그림을 워드 `$1000~`에 통째로 다시 올린다 — 슬롯이 담았다던 글리프는 사라졌는데 오너 표는 그대로여서
    #    「한 번 깨지면 계속」(오너≠VRAM)이 됐다(12-01 검사기 BAD). 대체한 원본 6B(`LDX $1026 / STX $2116`)를 그대로 하고 덧붙인다. 오프닝·엔딩(컨텍스트≠0)은 오너를 통째로 비운다.
    a.label("inval_blk")
    a.php()
    a.phb()
    a.sep(imm=0x20)
    a.lda(imm=HOOK_BANK)
    a.pha()
    a.plb()
    a.rep(imm=0x30)
    a.op("lda", addr=0x001028, mode="long", m16=True)
    a.op("cmp", imm=0x1000, m16=True)
    a.bcc(label="iv_k")
    a.op("lda", imm=0x1000, m16=True)
    a.label("iv_k")
    a.lsr()
    a.op("sta", addr=INVAL_E, mode="long", m16=True)
    a.op("lda", addr=0x001026, mode="long", m16=True)
    a.op("sta", addr=INVAL_D, mode="long", m16=True)
    a.op("sta", addr=0x002116, mode="long", m16=True)  # 원본 `LDX $1026 / STX $2116` 그대로
    a.clc()
    a.op("adc", addr=INVAL_E, mode="long", m16=True)
    a.op("sta", addr=INVAL_E, mode="long", m16=True)
    a.sep(imm=0x20)
    a.op("lda", addr=V_CTX, mode="long")
    a.beq(label="iv_ig")
    a.jsr(addr="cache_reset", mode="abs")
    a.op("jmp", addr="iv_end", mode="abs")
    a.label("iv_ig")
    a.rep(imm=0x30)
    #    🔴 12-02 조기 탈출: 슬롯 타일은 VRAM 워드 `$1000~$2FFF`(위 타일 t = `$1000 + 8t`, t ≤ 1023 + 아래 +16) 안에만 있다. 전송 구간 [D,E) 가 그 밖(BG 타일맵 `$0000~$0FFF`·`$3000~`
    #    따위 — 평소 프레임마다 오는 작은 전송)이면 슬롯 150칸을 훑지 않는다. 훑는 데 ~60 스캔라인이 걸려 NMI 가 프레임을 넘기고 화면 위쪽이 검게 깜빡였다(마스터 12-02, 원판 JP 는 0 회).
    a.op("lda", addr=INVAL_E, mode="long", m16=True)
    a.op("cmp", imm=0x1001, m16=True)
    a.bcs(label="iv_c1")
    a.op("jmp", addr="iv_end", mode="abs")
    a.label("iv_c1")
    a.op("lda", addr=INVAL_D, mode="long", m16=True)
    a.op("cmp", imm=0x3000, m16=True)
    a.bcc(label="iv_c2")
    a.op("jmp", addr="iv_end", mode="abs")
    a.label("iv_c2")
    #    짧은 전송(타일 24장 이하)은 슬롯 150칸 대신 **전송이 덮는 타일마다 t2s(타일 → 슬롯)를 한 번씩** 본다(슬롯 훑기 ~74 스캔라인 → 몇 라인). 긴 전송은 아래 슬롯 훑기 그대로.
    a.op("lda", addr=INVAL_D, mode="long", m16=True)
    a.sec()
    a.op("sbc", imm=0x1000, m16=True)
    a.bcs(label="iv_u0")
    a.op("lda", imm=0, m16=True)
    a.label("iv_u0")
    a.lsr()
    a.lsr()
    a.lsr()
    a.tax()  # X = 전송 첫 타일
    a.op("lda", addr=INVAL_E, mode="long", m16=True)
    a.sec()
    a.op("sbc", imm=0x1001, m16=True)
    a.lsr()
    a.lsr()
    a.lsr()
    a.op("cmp", imm=1024, m16=True)
    a.bcc(label="iv_u1")
    a.op("lda", imm=1023, m16=True)
    a.label("iv_u1")
    a.op("sta", addr=INVAL_V, mode="long", m16=True)  # 마지막 타일
    a.txa()
    a.clc()
    a.op("adc", imm=24, m16=True)
    a.op("cmp", addr=INVAL_V, mode="long", m16=True)
    a.bcc(label="iv_sl")
    a.label("iv_tl")
    a.sep(imm=0x20)
    a.op("lda", addr="t2s", mode="absx")
    a.op("cmp", imm=0xFF)
    a.beq(label="iv_tn")
    a.phx()
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.lda(imm=0xFF)
    a.op("sta", addr=owner_lo, mode="longx")
    a.op("sta", addr=owner_hi, mode="longx")
    a.plx()
    a.label("iv_tn")
    a.rep(imm=0x20)
    a.inx()
    a.txa()
    a.op("cmp", addr=INVAL_V, mode="long", m16=True)
    a.bcc(label="iv_tl")
    a.beq(label="iv_tl")
    a.op("jmp", addr="iv_end", mode="abs")
    a.label("iv_sl")
    a.sep(imm=0x20)
    a.op("lda", addr=PEND_F, mode="long")
    a.bne(label="iv_mg")
    a.rep(imm=0x20)
    a.op("lda", addr=INVAL_D, mode="long", m16=True)
    a.op("sta", addr=PEND_D, mode="long", m16=True)
    a.op("lda", addr=INVAL_E, mode="long", m16=True)
    a.op("sta", addr=PEND_E, mode="long", m16=True)
    a.sep(imm=0x20)
    a.lda(imm=0x01)
    a.op("sta", addr=PEND_F, mode="long")
    a.bra(label="iv_pz")
    a.label("iv_mg")  # 이미 미뤄 둔 게 있으면 구간을 합친다
    a.rep(imm=0x20)
    a.op("lda", addr=INVAL_D, mode="long", m16=True)
    a.op("cmp", addr=PEND_D, mode="long", m16=True)
    a.bcs(label="iv_m1")
    a.op("sta", addr=PEND_D, mode="long", m16=True)
    a.label("iv_m1")
    a.op("lda", addr=INVAL_E, mode="long", m16=True)
    a.op("cmp", addr=PEND_E, mode="long", m16=True)
    a.bcc(label="iv_m2")
    a.op("sta", addr=PEND_E, mode="long", m16=True)
    a.label("iv_m2")
    a.sep(imm=0x20)
    a.label("iv_pz")
    a.lda(imm=0x00)
    a.op("sta", addr=PEND_I, mode="long")
    a.jmp(addr="iv_end", mode="abs")
    a.label("iv_end")
    a.plb()
    a.plp()
    a.rtl()

    # ── 미룬 슬롯 비우기: NMI 마다 `INVAL_STEP_N` 칸씩(전송 때 한꺼번에 훑으면 NMI 가 프레임을 넘긴다). 진입·퇴장: A 8 · X/Y 16. 레지스터는 부르는 쪽이 이미 저장했다.
    a.label("inval_step")
    a.sep(imm=0x20)
    a.op("lda", addr=PEND_F, mode="long")
    a.bne(label="is_go")
    a.rts()
    a.label("is_go")
    a.rep(imm=0x30)
    a.op("lda", addr=PEND_I, mode="long", m16=True)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.op("ldy", imm=INVAL_STEP_N, m16=True)
    a.label("is_l")
    a.sep(imm=0x20)
    a.op("lda", addr="slot_vlo", mode="absx")
    a.op("sta", addr=LIVE_T2, mode="long")
    a.op("lda", addr="slot_vhi", mode="absx")
    a.xba()
    a.op("lda", addr=LIVE_T2, mode="long")
    a.rep(imm=0x20)
    a.op("sta", addr=INVAL_V, mode="long", m16=True)
    a.op("cmp", addr=PEND_E, mode="long", m16=True)
    a.bcs(label="is_bot")
    a.clc()
    a.op("adc", imm=0x0008, m16=True)
    a.op("cmp", addr=PEND_D, mode="long", m16=True)
    a.beq(label="is_bot")
    a.bcc(label="is_bot")
    a.bra(label="is_hit")
    a.label("is_bot")
    a.op("lda", addr=INVAL_V, mode="long", m16=True)
    a.clc()
    a.op("adc", imm=0x0080, m16=True)
    a.op("cmp", addr=PEND_E, mode="long", m16=True)
    a.bcs(label="is_nx")
    a.clc()
    a.op("adc", imm=0x0008, m16=True)
    a.op("cmp", addr=PEND_D, mode="long", m16=True)
    a.beq(label="is_nx")
    a.bcc(label="is_nx")
    a.label("is_hit")
    a.sep(imm=0x20)
    a.lda(imm=0xFF)
    a.op("sta", addr=owner_lo, mode="longx")
    a.op("sta", addr=owner_hi, mode="longx")
    a.rep(imm=0x20)
    a.label("is_nx")
    a.inx()
    a.cpx(imm=nslot, m16=True)
    a.beq(label="is_fin")
    a.dey()
    a.bne(label="is_l")
    a.sep(imm=0x20)
    a.txa()
    a.op("sta", addr=PEND_I, mode="long")
    a.rep(imm=0x10)
    a.rts()
    a.label("is_fin")
    a.sep(imm=0x20)
    a.lda(imm=0x00)
    a.op("sta", addr=PEND_F, mode="long")
    a.rep(imm=0x10)
    a.rts()

    # ── 화면 기준 슬롯 수명: BG1 타일맵을 NMI 마다 `LIVE_PER_NMI` 칸씩 읽어 「화면이 가리키는 슬롯」 비트표를 만든다 ───────────────────
    #    (VRAM 읽기는 강제 블랭크인 NMI 안에서만 안전하다.) 한 바퀴(1024칸)가 끝나면 TMP → LIVE 로 통째 바꾼다 — 훑는 도중 LIVE 는 안 건드린다.
    #    타일 번호 → 슬롯은 표 `t2s`(1024B, 위 타일 t 와 아래 타일 t+16 둘 다). 오프닝(컨텍스트 1)은 패턴 베이스가 달라 건너뛴다.
    #    진입: A 8·X/Y 16 가정 안 함(스스로 맞춘다), 나갈 때 A 8·X/Y 16.
    a.label("live_scan")
    a.sep(imm=0x20)
    a.rep(imm=0x10)
    a.op("lda", addr=V_CTX, mode="long")
    a.cmp(imm=0x01)
    a.bne(label="ls_go")
    a.rts()
    a.label("ls_go")
    a.rep(imm=0x20)
    a.op("lda", addr=LIVE_CUR, mode="long")
    a.op("cmp", imm=1024, m16=True)
    a.bcc(label="ls_ok")
    a.op("lda", imm=0, m16=True)
    a.op("sta", addr=LIVE_CUR, mode="long")
    a.label("ls_ok")
    a.op("lda", addr=LIVE_CUR, mode="long")
    a.bne(label="ls_nz")
    a.sep(imm=0x20)  # 새 바퀴 — TMP(19B) 를 비운다
    a.lda(imm=0x00)
    a.ldx(imm=0x0012, m16=True)
    a.label("ls_tc")
    a.op("sta", addr=LIVE_TMP, mode="longx")
    a.dex()
    a.bpl(label="ls_tc")
    a.rep(imm=0x20)
    a.op("lda", addr=LIVE_CUR, mode="long")
    a.label("ls_nz")
    a.op("sta", addr=0x2116, mode="abs")  # VRAM 워드 주소 = 칸 번호(BG1 타일맵 베이스 워드 0)
    a.sep(imm=0x20)
    a.lda(imm=0x80)
    a.op("sta", addr=0x2115, mode="abs")  # 높은 바이트 읽은 뒤 +1
    a.ldy(imm=LIVE_PER_NMI, m16=True)
    a.label("ls_l")
    a.op("lda", addr=0x2139, mode="abs")  # 낮은 바이트
    a.op("sta", addr=LIVE_T2, mode="long")
    a.op("lda", addr=0x213A, mode="abs")  # 높은 바이트(+1 워드)
    a.op("and", imm=0x03)
    a.xba()
    a.op("lda", addr=LIVE_T2, mode="long")
    a.rep(imm=0x20)
    a.tax()  # X = 타일 번호(10비트)
    a.sep(imm=0x20)
    a.op("lda", addr="t2s", mode="absx")
    a.cmp(imm=0xFF)
    a.beq(label="ls_n")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()  # X = 슬롯
    a.sep(imm=0x20)
    a.op("lda", addr="slot_lmask", mode="absx")
    a.op("sta", addr=LIVE_T, mode="long")
    a.op("lda", addr="slot_lbyte", mode="absx")
    a.rep(imm=0x20)
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr=LIVE_TMP, mode="longx")
    a.op("ora", addr=LIVE_T, mode="long")
    a.op("sta", addr=LIVE_TMP, mode="longx")
    a.label("ls_n")
    a.dey()
    a.bne(label="ls_l")
    a.rep(imm=0x20)
    a.op("lda", addr=LIVE_CUR, mode="long")
    a.clc()
    a.op("adc", imm=LIVE_PER_NMI, m16=True)
    a.op("sta", addr=LIVE_CUR, mode="long")
    a.op("cmp", imm=1024, m16=True)
    a.bcs(label="ls_sw")
    a.sep(imm=0x20)
    a.rts()
    a.label("ls_sw")  # 한 바퀴 끝 — TMP → LIVE
    a.op("lda", imm=0, m16=True)
    a.op("sta", addr=LIVE_CUR, mode="long")
    a.sep(imm=0x20)
    a.ldx(imm=0x0012, m16=True)
    a.label("ls_cp")
    a.op("lda", addr=LIVE_TMP, mode="longx")
    a.op("sta", addr=LIVE_BASE, mode="longx")
    a.dex()
    a.bpl(label="ls_cp")
    a.rts()

    # ── 업로드 큐가 가득이면 기다린다 ────────────────────────────────────────────────
    # 🔴 큐는 16칸이고 NMI 가 프레임당 DRAIN_MAX 장씩 비운다. 엔진이 한 프레임에 그보다 빨리 글자를 내면(빠른 메시지 속도)
    #    머리가 꼬리를 따라잡아 **큐가 비어 보이고 앞 항목이 통째로 사라진다** — 그 칸들은 올라가지 않아 줄 머리가
    #    쓰레기 글자로 남았다(2026-10-09 C5 레벨업 쪽 첫 줄). 가득이면(다음 머리 == 꼬리) 꼬리가 움직일 때까지 돈다.
    #    NMI 가 막힌 때(강제 블랭크)를 대비해 횟수를 한정한다(넘으면 그냥 쓴다 — 예전 동작).
    #    A·X·플래그를 지킨다.
    #    🔴 12-02: 한계를 **프레임 몇 장 → 약 100프레임**(안쪽 0x4000 × 바깥 16)으로 늘렸다 — NMI 맨 앞 시간 보호(`d_go` 의 V≥250 건너뛰기)가 자주 걸리는 에뮬레이터·장면(오프닝의 큰 VRAM 전송)에서는
    #    NMI 가 몇 프레임씩 큐를 못 비우고, 안쪽 한계(≈7프레임)가 먼저 넘으면 「그냥 쓴다」 로 앞 항목이 사라져 **캐시(owner)는 올렸다고 하는데 VRAM 은 옛 글자**가 된다(반쪽 섞인 글자 — 마스터 12-02 오프닝 캡처,
    #    `MR_FSKIP` 로 건너뛰기를 40프레임에 한 번만 통과시키면 재현). NMI 가 영영 안 도는 경우(강제 블랭크)만 한계로 빠져나간다.
    a.label("q_wait")
    a.php()
    a.sep(imm=0x20)
    a.rep(imm=0x10)
    a.phx()
    a.phy()
    a.ldy(imm=0x0010, m16=True)
    a.label("qw_o")
    a.ldx(imm=0x4000, m16=True)
    a.label("qw_l")
    a.op("lda", addr=V_HEAD, mode="long")
    a.inc()
    a.op("and", imm=QN - 1)
    a.op("cmp", addr=V_TAIL, mode="long")
    a.bne(label="qw_ok")
    a.dex()
    a.bne(label="qw_l")
    a.dey()
    a.bne(label="qw_o")
    a.label("qw_ok")
    a.ply()
    a.plx()
    a.plp()
    a.rts()

    # ── 글리프 한 자를 VRAM 으로 (X = 큐 칸) ────────────────────────────────────────
    a.label("upload")
    a.sep(imm=0x20)
    a.op(
        "lda", addr=Q_CTX, mode="longx"
    )  # X 가 아직 **큐 칸**일 때 먼저 챙긴다(곧 슬롯 번호로 바뀐다)
    a.op("sta", addr=V_UCTX, mode="long")
    a.op("lda", addr=Q_SLOT, mode="longx")
    a.op("sta", addr=V_U1, mode="long")
    a.op("lda", addr=Q_LO, mode="longx")
    a.op("sta", addr=V_U0, mode="long")
    a.op("lda", addr=Q_HI, mode="longx")
    a.op("sta", addr=V_U0 + 1, mode="long")
    a.rep(imm=0x30)
    a.op("lda", addr=V_U1, mode="long")
    a.op("and", imm=0x00FF, m16=True)
    a.tax()
    a.sep(imm=0x20)
    a.op("lda", addr=V_UCTX, mode="long")
    a.beq(label="u_ig")
    a.op("cmp", imm=0x02)
    a.bne(label="u_op")
    a.op("lda", addr="slot_cvlo", mode="absx")  # 스태프롤 — 패턴 베이스 워드 $1000(배경 투명)
    a.op("sta", addr=V_UV, mode="long")
    a.op("lda", addr="slot_cvhi", mode="absx")
    a.op("sta", addr=V_UV + 1, mode="long")
    a.bra(label="u_vd")
    a.label("u_op")
    a.op("lda", addr="slot_ovlo", mode="absx")  # 오프닝 — 패턴 베이스 워드 $3000
    a.op("sta", addr=V_UV, mode="long")
    a.op("lda", addr="slot_ovhi", mode="absx")
    a.op("sta", addr=V_UV + 1, mode="long")
    a.bra(label="u_vd")
    a.label("u_ig")
    a.op("lda", addr="slot_vlo", mode="absx")  # 인게임 — 패턴 베이스 워드 $1000
    a.op("sta", addr=V_UV, mode="long")
    a.op("lda", addr="slot_vhi", mode="absx")
    a.op("sta", addr=V_UV + 1, mode="long")
    a.label("u_vd")
    if vwf:
        a.op("lda", addr=V_U0 + 1, mode="long")
        a.cmp(imm=0xFF)  # 글리프 색인 상위로는 안 나오는 값 = RAM 원본(합성 칸)
        a.bne(label="u_glyph")
        a.jmp(addr="u_ram", mode="abs")
        a.label("u_glyph")
    a.rep(imm=0x30)
    a.op("lda", addr=V_U0, mode="long")
    for _ in range(5):
        a.asl()
    a.tax()
    a.op("lda", addr=V_UV, mode="long")
    a.op("sta", addr=0x2116, mode="abs")
    # 🔴 **배경 투명(마스터 지시 2026-09-20)** — `glyph_bytes()`는 평면1을 늘 `$FF`로 굽는다
    #    (인게임 대사창은 그게 맞다 — 칸이 불투명한 박스로 보여야 읽힌다). 하지만 **오프닝
    #    크롤은 별이 비치는 배경 위에 글자만 떠야 한다** — 원본도 그렇게 그린다(실기 확인,
    #    원본 가나 시트는 평면0=평면1 중복이라 꺼진 픽셀이 색인 0=투명이다). 그래서 여기,
    #    VRAM 에 실제로 쓰는 시점에 **컨텍스트별로 평면1을 다시 만든다** — 오프닝(V_UCTX=1)
    #    이면 평면1 을 평면0 으로 덮어써 꺼진 픽셀이 색인 0(투명)이 되게 하고, 인게임(=0)
    #    이면 원본 그대로(평면1=`$FF`, 불투명 박스)를 둔다. 소스 뱅크(`$3D`)는 그대로 —
    #    "서명"(평면1=`$FF`)은 여기 오프닝 분기를 타지 않는 인게임 타일에서는 계속 유효하다.
    # 🔴 글리프 색인 1,024 이상은 **둘째 뱅크**(`GLYPH_BASE2`) — X(=색인×32)가 `$8000` 이상이면 둘째 뱅크
    #    루프를 탄다. 한 뱅크가 32KB 라 24비트 주소가 이어지지 않는다(마스터 10-11). 뱅크마다 루프를 따로
    #    둬서 반복 안에는 분기가 없다(NMI 드레인 시간 불변). 둘째 반 타일에서도 X 는 `$8000` 을 안 넘나든다.
    def glyph_pass(tag: str, ig_first: bool):
        """한 타일(8워드)을 VRAM 으로. 오프닝/스태프롤(평면1 복제)과 인게임(원본), 낮은/높은 뱅크 네 루프."""
        base_lo, base_hi = GLYPH_BASE, GLYPH_BASE2_X

        def loop(lbl, base, opening):
            a.ldy(imm=0x0008, m16=True)
            a.label(lbl)
            a.op("lda", addr=base, mode="longx")
            if opening:
                a.op("and", imm=0x00FF, m16=True)  # 평면1 을 비우고
                a.op("sta", addr=V_U0, mode="long")
                a.xba()  # 평면0 을 상위 바이트로 옮겨
                a.op("ora", addr=V_U0, mode="long")  # 평면1 자리에 평면0 을 복제 — 꺼진 칸 = 색인 0(투명)
            a.op("sta", addr=0x2118, mode="abs")
            a.inx()
            a.inx()
            a.dey()
            a.bne(label=lbl)

        a.sep(imm=0x20)
        a.op("lda", addr=V_UCTX, mode="long")
        a.rep(imm=0x30)
        a.beq(label=f"{tag}_ig")
        a.op("cpx", imm=0x8000, m16=True)
        a.bcs(label=f"{tag}_ohi")
        loop(f"{tag}", base_lo, True)
        a.bra(label=f"{tag}_done")
        a.label(f"{tag}_ig")
        a.op("cpx", imm=0x8000, m16=True)
        a.bcs(label=f"{tag}_ihi")
        loop(f"{tag}i", base_lo, False)
        a.bra(label=f"{tag}_done")
        a.label(f"{tag}_ohi")
        loop(f"{tag}oh", base_hi, True)
        a.bra(label=f"{tag}_done")
        a.label(f"{tag}_ihi")
        loop(f"{tag}ih", base_hi, False)
        a.label(f"{tag}_done")

    glyph_pass("u1", True)
    a.op("lda", addr=V_UV, mode="long")
    a.clc()
    a.adc(imm=0x0080, m16=True)
    a.op("sta", addr=0x2116, mode="abs")
    glyph_pass("u2", False)
    a.sep(imm=0x20)
    a.rts()
    if vwf:
        # 합성 칸: 슬롯 버퍼(1bpp 16행)를 VRAM 의 슬롯 타일 둘(위·아래)로. 평면1 = $FF(인게임) 또는 평면0 복제(오프닝·스태프롤).
        a.label("u_ram")
        a.sep(imm=0x20)
        a.rep(imm=0x10)
        a.op("lda", addr=V_U0, mode="long")  # 슬롯 번호(Q_LO)
        a.rep(imm=0x20)
        a.op("and", imm=0x00FF, m16=True)
        a.asl()
        a.asl()
        a.asl()
        a.asl()
        a.tax()
        a.sep(imm=0x20)
        a.op("lda", addr=V_UV, mode="long")
        a.op("sta", addr=0x2116, mode="abs")
        a.op("lda", addr=V_UV + 1, mode="long")
        a.op("sta", addr=0x2117, mode="abs")
        a.ldy(imm=0x0010, m16=True)
        a.label("ur_l")
        a.op("lda", addr=BUF_VWF, mode="longx")
        a.op("sta", addr=0x2118, mode="abs")
        a.op("lda", addr=V_UCTX, mode="long")
        a.bne(label="ur_dup")
        a.op("lda", addr=BUF_VWF + nslot * 16, mode="longx")  # 흰 잉크 마스크 — 혼합 칸은 흰 잉크만 평면1 = 0(색인 1)
        a.op("eor", imm=0xFF)
        a.bra(label="ur_hi")
        a.label("ur_dup")
        a.op("lda", addr=BUF_VWF, mode="longx")
        a.label("ur_hi")
        a.op("sta", addr=0x2119, mode="abs")
        a.inx()
        a.dey()
        a.cpy(imm=0x0008, m16=True)  # 위 타일 8행을 다 썼으면 아래 타일 주소로
        a.bne(label="ur_nx")
        a.rep(imm=0x20)
        a.op("lda", addr=V_UV, mode="long")
        a.clc()
        a.op("adc", imm=0x0080, m16=True)
        a.op("sta", addr=0x2116, mode="abs")
        a.sep(imm=0x20)
        a.label("ur_nx")
        a.cpy(imm=0x0000, m16=True)
        a.bne(label="ur_l")
        a.rts()

    if vwf:
        hook_vwf.emit(
            a,
            {
                **kv,
                "V_T0": V_T0,
                "V_T1": V_T1,
                "V_NEXT": V_NEXT,
                "V_HEAD": V_HEAD,
                "V_CTX": V_CTX,
                "V_OVERFLOW": V_OVERFLOW,
                "V_IDX": V_IDX,
                "owner_lo": owner_lo,
                "owner_hi": owner_hi,
                "pin": pin,
                "Q_SLOT": Q_SLOT,
                "Q_LO": Q_LO,
                "Q_HI": Q_HI,
                "Q_CTX": Q_CTX,
                "nslot": nslot,
                "PHASE2": PHASE2,
                "xfrom": xfrom,
                "LIST_N": LIST_N,
                "QN": QN,
                "GLYPH_BASE": GLYPH_BASE,
                "GLYPH_BASE2_X": GLYPH_BASE2_X,
                "LIVE_BASE": LIVE_BASE,
                "LIVE_T": LIVE_T,
            },
        )
    code_end = a.pos
    # ── 표 ────────────────────────────────────────────────────────────────────────
    lead = bytearray(b"\xff" * 256)
    for i, c in enumerate(encode.LEADS):
        lead[c] = i
    a.label("lead_tab")
    a.raw(bytes(lead))
    a.label("slot_code")
    a.raw(bytes(slots))
    a.label("slot_lmask")  # 화면 기준 비트표(`LIVE_BASE`)에서 슬롯 s 의 비트 = 바이트 s>>3 의 마스크 1<<(s&7)
    a.raw(bytes(1 << (i & 7) for i in range(nslot)))
    a.label("slot_lbyte")
    a.raw(bytes(i >> 3 for i in range(nslot)))
    t2s = bytearray(b"\xff" * 1024)  # BG1 타일 번호 → 슬롯(위 타일 t, 아래 타일 t+16 — 둘 다)
    for i, w in enumerate(vram):
        t = (w - 0x1000) // 8
        if 0 <= t < 1008:
            t2s[t] = i
            t2s[t + 16] = i
    a.label("t2s")
    a.raw(bytes(t2s))
    a.label("slot_vlo")
    a.raw(bytes(v & 0xFF for v in vram))
    a.label("slot_vhi")
    a.raw(bytes(v >> 8 for v in vram))
    crawl_v = vram_crawl if vram_crawl is not None else vram
    ovram = [v + OPEN_VRAM_DELTA for v in crawl_v]  # 같은 슬롯 코드, 오프닝 패턴 베이스(워드 $3000)
    a.label("slot_ovlo")
    a.raw(bytes(v & 0xFF for v in ovram))
    a.label("slot_ovhi")
    a.raw(bytes(v >> 8 for v in ovram))
    cvram = [v + CREDITS_VRAM_DELTA for v in crawl_v]  # 스태프롤 패턴 베이스(워드 $1000)
    a.label("slot_cvlo")
    a.raw(bytes(v & 0xFF for v in cvram))
    a.label("slot_cvhi")
    a.raw(bytes(v >> 8 for v in cvram))
    rows = josa_rows()
    a.label("josa_len")
    a.raw(bytes(n for n, _s in rows))
    for k in (0, 1):
        idx = [rep_index[s[k]] if len(s) > k else 0 for _n, s in rows]
        a.label(f"josa_i{k}lo")
        a.raw(bytes(i & 0xFF for i in idx))
        a.label(f"josa_i{k}hi")
        a.raw(bytes(i >> 8 for i in idx))
    a.label("bitmask")
    a.raw(bytes(1 << i for i in range(8)))
    a.label("batchim")
    a.raw(batchim_bits(rep))
    a.label("raw_jb")
    a.raw(raw_jb())
    if vwf:
        rt, rv = raw_glyph_tables()
        a.label("rawtab")
        a.raw(rt)
        a.label("rawvalid")
        a.raw(rv)
        tw_mon, tw_pty = name_width_tables()
        a.label("tw_mon")
        a.raw(tw_mon)
        a.label("tw_pty")
        a.raw(tw_pty)
        for i, tb in enumerate(dict_width_tables()):
            a.label(f"tw_d{i}")
            a.raw(tb)
        a.label("tw_sp")
        a.raw(spell_width_table())
        ntab, nadv = num_glyph_table()
        a.label("numtab")
        a.raw(ntab)
        a.label("numadv")
        a.raw(nadv)
        a.label("gw")
        a.raw(glyph_widths(rep))
    blob = a.assemble()
    if len(blob) > 0x8000:
        raise SystemExit(f"훅 뱅크가 넘친다: {len(blob):,}B")
    info = {
        "code_bytes": code_end - HOOK_ORG,
        "table_bytes": len(blob) - (code_end - HOOK_ORG),
        "slots": nslot,
        "glyphs": len(rep),
        "hook": common.fmt((HOOK_BANK << 16) | a.labels["hook"]),
        "drain": common.fmt((HOOK_BANK << 16) | a.labels["drain"]),
        "open_fetch": common.fmt((HOOK_BANK << 16) | a.labels["open_fetch"]),
        "open_advance": common.fmt((HOOK_BANK << 16) | a.labels["open_advance"]),
        "var_end": var_end,
        # 라이브 디버깅(emucap BP)용 — 라벨 주소와 가변 폭 변수 주소. 롬 바이트에는 안 들어간다.
        "labels_dbg": {k: common.fmt((HOOK_BANK << 16) | v) for k, v in a.labels.items()},
        "vwf_vars_dbg": {k: f"${v:06X}" for k, v in kv.items()} if vwf else {},
    }
    return blob, info | {"labels": a.labels}


def apply(
    out: bytearray,
    rom: bytes,
    rep: list[str | None],
    slots: list[int],
    item_table: int = 0x3E8000,
    place_tables: tuple[int, int, int, int] | None = None,
    spell_table: int = 0x3E8000,
    xfrom: int | None = None,
    remap: dict[int, int] | None = None,
) -> dict:
    """훅 뱅크·글리프 뱅크를 놓고 **글자가 들어오는 문 셋**을 갈아 끼운다(대본 · 사전 버퍼 · 메뉴 이름)."""
    if len(rep) > GLYPH_MAX:
        raise SystemExit(
            f"글리프 {len(rep)} > 뱅크 둘 {GLYPH_MAX} — 셋째 뱅크가 필요하다"
        )
    if not slots:
        raise SystemExit("동적 슬롯이 하나도 없다")
    if (bad := slot_budget_problems(len(slots))):  # 실제 빌드에서만 — 단위 테스트는 슬롯 40개짜리 작은 페이로드를 쓴다
        raise SystemExit("; ".join(bad))
    tile = tiles.code_tile(rom)
    tile_ing = dict(tile)
    tile2 = None
    if remap:  # 🔴 인게임 전용 코드→타일 표 사본(`tile2`) — 원판 표(`$03:F3EC`)는 오프닝·엔딩이 그대로 읽는다(그쪽 VRAM 은 인게임과 달라 옮긴 타일이 겹친다)
        tb = common.snes2off(text.TILE_TABLE)
        t2 = bytearray(rom[tb : tb + 2 * 0xD0])
        for c, t in remap.items():
            assert 0x180 <= t < 1008, (c, t)
            t2[2 * c] = t & 0xFF
            t2[2 * c + 1] = (t2[2 * c + 1] & ~3) | (t >> 8)
            tile_ing[c] = t
        tile2 = bytes(t2)
    blob, info = build_payload(
        rep,
        slots,
        [tiles.vram_word(tile_ing[c]) for c in slots],
        item_table,
        place_tables or (0x3E8000, 0x3E8000, 0x3E8000, 0x3E8000),
        spell_table,
        xfrom=xfrom,
        vram_crawl=[tiles.vram_word(tile[c]) for c in slots],
        tile2=tile2,
    )
    o = common.snes2off((HOOK_BANK << 16) | HOOK_ORG)
    out[o : o + len(blob)] = blob
    g = glyph_bytes(rep)
    go = common.snes2off(GLYPH_BASE)
    out[go : go + min(len(g), 0x8000)] = g[:0x8000]
    if len(g) > 0x8000:  # 색인 1,024~ 은 둘째 뱅크
        go2 = common.snes2off(GLYPH_BASE2)
        out[go2 : go2 + len(g) - 0x8000] = g[0x8000:]
    hook_addr = (HOOK_BANK << 16) | info["labels"]["hook"]
    buf_addr = (HOOK_BANK << 16) | info["labels"]["hookbuf"]
    drain_addr = (HOOK_BANK << 16) | info["labels"]["drain"]
    iv = (HOOK_BANK << 16) | info["labels"]["inval_blk"]
    ivo = common.snes2off(INVAL_SITE)
    if bytes(rom[ivo : ivo + len(INVAL_ORIG)]) != INVAL_ORIG:
        raise SystemExit(f"VRAM 블록 전송 자리가 예상과 다르다: {rom[ivo : ivo + 6].hex()}")
    out[ivo : ivo + len(INVAL_ORIG)] = bytes([0x22, iv & 0xFF, (iv >> 8) & 0xFF, HOOK_BANK, 0xEA, 0xEA])
    if tile2 is not None:  # `$02:B08A` 의 표 포인터 만들기 28B → `JSL tablesel` + NOP
        ts = (HOOK_BANK << 16) | info["labels"]["tablesel"]
        po = common.snes2off(TABLESEL_SITE)
        if bytes(rom[po : po + len(TABLESEL_ORIG)]) != TABLESEL_ORIG:
            raise SystemExit(f"코드→타일 표 포인터 자리가 예상과 다르다: {rom[po : po + 28].hex()}")
        out[po : po + len(TABLESEL_ORIG)] = bytes([0x22, ts & 0xFF, (ts >> 8) & 0xFF, HOOK_BANK]) + b"\xea" * (len(TABLESEL_ORIG) - 4)

    # 1. 트램펄린: JSL 훅 + RTS (원본 JSR 과 자리를 맞춘다)
    t = common.snes2off(TRAMPOLINE)
    out[t : t + 5] = bytes([0x22, hook_addr & 0xFF, (hook_addr >> 8) & 0xFF, HOOK_BANK, 0x60])
    if common.VWF:
        sn = (HOOK_BANK << 16) | info["labels"]["pagesnap"]
        st = common.snes2off(SNAP_STUB)
        stub = bytes([0x22, sn & 0xFF, (sn >> 8) & 0xFF, HOOK_BANK, 0xAD, 0x77, 0x17, 0x60])
        if bytes(rom[st : st + len(stub)]) != b"\xff" * len(stub):
            raise SystemExit(f"쪽 스냅 스텁 자리가 비어 있지 않다 {common.fmt(SNAP_STUB)}")
        out[st : st + len(stub)] = stub
        ss = common.snes2off(SNAP_SITE)
        if bytes(rom[ss : ss + 3]) != SNAP_SITE_ORIG:
            raise SystemExit(f"쪽 지우기 자리가 예상과 다르다: {rom[ss : ss + 3].hex()}")
        out[ss : ss + 3] = bytes([0x20, SNAP_STUB & 0xFF, (SNAP_STUB >> 8) & 0xFF])  # JSR $FE80
        ns = common.snes2off(NL_STUB)
        if bytes(rom[ns : ns + len(NL_STUB_BYTES)]) != b"\xff" * len(NL_STUB_BYTES):
            raise SystemExit(f"개행 스텁 자리가 비어 있지 않다 {common.fmt(NL_STUB)}")
        out[ns : ns + len(NL_STUB_BYTES)] = NL_STUB_BYTES
        nl = common.snes2off(NL_SITE)
        if bytes(rom[nl : nl + 3]) != NL_SITE_ORIG:
            raise SystemExit(f"개행 핸들러 자리가 예상과 다르다: {rom[nl : nl + 3].hex()}")
        out[nl : nl + 3] = bytes([0x20, NL_STUB & 0xFF, (NL_STUB >> 8) & 0xFF])  # JSR $FE88
    # 1b. `{D8}` 뒤 「たち」 → 「 일행」 (위 SUFFIX_*)
    suf = bytearray()
    for ch in SUFFIX_TEXT:
        if ch == " ":
            suf.append(0x10)
        else:
            if ch not in rep:
                raise SystemExit(f"글리프 뱅크에 {ch!r} 가 없다 — `{{D8}}` 뒤 「{SUFFIX_TEXT}」 를 못 쓴다")
            suf += encode.glyph_code(rep.index(ch))
    suf.append(0xFF)
    stub = bytearray()
    for i, b in enumerate(suf):
        stub += bytes([0xA9, b, 0x9D, (0x174C + i) & 0xFF, (0x174C + i) >> 8])
    stub += bytes([0x4C, 0xC3, 0xE0])  # JMP $E0C3 — 원래 BRA 의 도착점
    so = common.snes2off(SUFFIX_STUB)
    if bytes(rom[so : so + len(stub)]) != b"\xff" * len(stub):
        raise SystemExit(f"{{D8}} 접미 스텁 자리가 비어 있지 않다 {common.fmt(SUFFIX_STUB)}")
    out[so : so + len(stub)] = stub
    sx = common.snes2off(SUFFIX_SITE)
    if bytes(rom[sx : sx + len(SUFFIX_ORIG)]) != SUFFIX_ORIG:
        raise SystemExit(f"{{D8}} 접미 자리가 예상과 다르다: {rom[sx : sx + 17].hex()}")
    out[sx : sx + len(SUFFIX_ORIG)] = bytes([0x4C, SUFFIX_STUB & 0xFF, (SUFFIX_STUB >> 8) & 0xFF]) + b"\xea" * (
        len(SUFFIX_ORIG) - 3
    )
    # 2. 소비 지점: JSR $E784 → JSR $FE52
    c = common.snes2off(CALL_SITE)
    if bytes(rom[c : c + 3]) != bytes([0x20, 0x84, 0xE7]):
        raise SystemExit(f"소비 지점이 예상과 다르다: {rom[c : c + 3].hex()}")
    out[c : c + 3] = bytes([0x20, TRAMPOLINE & 0xFF, (TRAMPOLINE >> 8) & 0xFF])
    # 2b. 사전 버퍼 소비 지점: LDA $174C,X → JSR $FE57
    t2 = common.snes2off(BUF_TRAMPOLINE)
    out[t2 : t2 + 5] = bytes([0x22, buf_addr & 0xFF, (buf_addr >> 8) & 0xFF, HOOK_BANK, 0x60])
    cb = common.snes2off(BUF_CALL_SITE)
    if bytes(rom[cb : cb + 3]) != bytes([0xBD, BUF_BASE & 0xFF, BUF_BASE >> 8]):
        raise SystemExit(f"사전 버퍼 소비 지점이 예상과 다르다: {rom[cb : cb + 3].hex()}")
    out[cb : cb + 3] = bytes([0x20, BUF_TRAMPOLINE & 0xFF, (BUF_TRAMPOLINE >> 8) & 0xFF])
    # 3. NMI: JSR $ACA9 → JSR 스텁(원래 것을 부르고 큐를 비운다)
    n = common.snes2off(NMI_CALL)
    if bytes(rom[n : n + 3]) != bytes([0x20, NMI_ORIG & 0xFF, NMI_ORIG >> 8]):
        raise SystemExit(f"NMI 자리가 예상과 다르다: {rom[n : n + 3].hex()}")
    out[n : n + 3] = bytes([0x20, NMI_STUB & 0xFF, NMI_STUB >> 8])
    s = common.snes2off(NMI_STUB)
    out[s : s + 8] = bytes(
        [
            0x20,
            NMI_ORIG & 0xFF,
            NMI_ORIG >> 8,
            0x22,
            drain_addr & 0xFF,
            (drain_addr >> 8) & 0xFF,
            HOOK_BANK,
            0x60,
        ]
    )
    # 3. 메뉴 이름 세 자리: 33바이트 덩이 → `JSR 우리것` + `JMP 패딩`
    name_addr = (HOOK_BANK << 16) | info["labels"]["namecopy"]
    t3 = common.snes2off(NAME_TRAMPOLINE)
    out[t3 : t3 + 5] = bytes([0x22, name_addr & 0xFF, (name_addr >> 8) & 0xFF, HOOK_BANK, 0x60])
    for site, join in NAME_SITES:
        so = common.snes2off(site)
        if bytes(rom[so : so + 4]) != bytes([0xBF, 0x73, 0xEF, 0x03]):
            raise SystemExit(
                f"메뉴 이름 자리가 예상과 다르다 {common.fmt(site)}: {rom[so : so + 4].hex()}"
            )
        if rom[so + NAME_BLOCK - 2 : so + NAME_BLOCK] != bytes([0x80, 0xF4]):
            raise SystemExit(f"메뉴 이름 덩이 끝이 BRA 가 아니다 {common.fmt(site)}")
        blk = bytearray([0xEA]) * NAME_BLOCK  # 안 닿는 자리는 NOP 로 둔다(디스어셈블이 안 튄다)
        blk[0:3] = bytes([0x20, NAME_TRAMPOLINE & 0xFF, (NAME_TRAMPOLINE >> 8) & 0xFF])
        blk[3:6] = bytes([0x4C, join & 0xFF, (join >> 8) & 0xFF])
        out[so : so + NAME_BLOCK] = bytes(blk)
    # 3b. 지명 두 자리(HUD · 로드 메뉴): `LDA 표,X`~복사 루프 → `JSR 트램펄린` + `SEP #$30` + `JMP 패딩`
    if place_tables is not None:
        for site, join, tramp, label, head in PLACE_SITES:
            so = common.snes2off(site)
            if bytes(rom[so : so + 4]) != head:
                raise SystemExit(
                    f"지명 자리가 예상과 다르다 {common.fmt(site)}: {rom[so : so + 4].hex()}"
                )
            pa = (HOOK_BANK << 16) | info["labels"][label]
            to = common.snes2off(tramp)
            tr = bytes([0x22, pa & 0xFF, (pa >> 8) & 0xFF, HOOK_BANK, 0x60])
            if bytes(out[to : to + 5]) != tr:  # 같은 트램펄린을 여러 자리가 나눠 쓴다(주문 목록 둘) — 두 번째부터는 이미 같은 값이다
                if bytes(rom[to : to + 5]) != b"\xff" * 5:
                    raise SystemExit(f"지명 트램펄린 자리가 비어 있지 않다 {common.fmt(tramp)}")
                out[to : to + 5] = tr
            n = join - site
            blk = bytearray([0xEA]) * n
            blk[0:3] = bytes([0x20, tramp & 0xFF, (tramp >> 8) & 0xFF])
            blk[3:5] = bytes([0xE2, 0x30])
            blk[5:8] = bytes([0x4C, join & 0xFF, (join >> 8) & 0xFF])
            out[so : so + n] = bytes(blk)
    if place_tables is not None:  # 디버그 창 워프 목록용 트램펄린(`JSL placecopy_d ; RTS`) — 디버그 창이 훅보다 먼저 구워져 고정 자리를 거친다
        pd_ = (HOOK_BANK << 16) | info["labels"]["placecopy_d"]
        to = common.snes2off(PLACE_D_TRAMP)
        if bytes(rom[to : to + 5]) != b"\xff" * 5:
            raise SystemExit(f"지명 트램펄린(d) 자리가 비어 있지 않다 {common.fmt(PLACE_D_TRAMP)}")
        out[to : to + 5] = bytes([0x22, pd_ & 0xFF, (pd_ >> 8) & 0xFF, HOOK_BANK, 0x60])
    # 4. 고정 칸 문자열(파티 이름 · 타이틀 메뉴): **`MVN` 세 바이트만** JSR 로
    n13 = (HOOK_BANK << 16) | info["labels"]["name13"]
    t4 = common.snes2off(NAME13_TRAMPOLINE)
    out[t4 : t4 + 5] = bytes([0x22, n13 & 0xFF, (n13 >> 8) & 0xFF, HOOK_BANK, 0x60])
    for mvn, ldy in MVN_SITES:
        mo, lo = common.snes2off(mvn), common.snes2off(ldy)
        if rom[mo] != 0x54:
            raise SystemExit(f"MVN 자리가 아니다 {common.fmt(mvn)}: {rom[mo : mo + 3].hex()}")
        # ⚠ 우리 루틴은 목적지를 `$0305` 로 **고정**한다 — 자리마다 그게 맞는지 확인한다
        want = bytes([0xA0, CELL_BASE & 0xFF, (CELL_BASE >> 8) & 0xFF])
        if bytes(rom[lo : lo + 3]) != want:
            raise SystemExit(
                f"목적지가 $0305 가 아니다 {common.fmt(ldy)}: {rom[lo : lo + 3].hex()}"
            )
        out[mo : mo + MVN_LEN] = bytes(
            [0x20, NAME13_TRAMPOLINE & 0xFF, (NAME13_TRAMPOLINE >> 8) & 0xFF]
        )
    # 4b. A4 값 MVN(목적지 `$030F`) → `name13_v`
    nv = (HOOK_BANK << 16) | info["labels"]["name13_v"]
    tv = common.snes2off(A4V_TRAMPOLINE)
    if bytes(rom[tv : tv + 5]) != b"\xff" * 5:
        raise SystemExit("A4 값 트램펄린 자리가 비어 있지 않다")
    out[tv : tv + 5] = bytes([0x22, nv & 0xFF, (nv >> 8) & 0xFF, HOOK_BANK, 0x60])
    mo, lo = common.snes2off(A4V_MVN), common.snes2off(A4V_LDY)
    if bytes(rom[mo : mo + 3]) != bytes([0x54, 0x00, 0x02]) or bytes(rom[lo : lo + 3]) != bytes(
        [0xA0, 0x0F, 0x03]
    ):
        raise SystemExit("A4 값 MVN 자리가 예상과 다르다")
    out[mo : mo + 3] = bytes([0x20, A4V_TRAMPOLINE & 0xFF, (A4V_TRAMPOLINE >> 8) & 0xFF])
    # 5. 오프닝(D1) 소비 지점: 인라인 6바이트 → `JSL open_fetch` + NOP×2(트램펄린이 필요 없다 —
    #    원래도 JSR 이 아니었다). `apply()` 밖(=$1E:DF41)이 이미 Y 를 채워 두므로 손 안 댄다.
    open_addr = (HOOK_BANK << 16) | info["labels"]["open_fetch"]
    oc = common.snes2off(OPEN_CALL_SITE)
    want_open = bytes([0xB7, 0x23, 0xC8, 0x8C, 0x44, 0x1B])
    if bytes(rom[oc : oc + OPEN_PATCH_LEN]) != want_open:
        raise SystemExit(f"오프닝 소비 지점이 예상과 다르다: {rom[oc : oc + OPEN_PATCH_LEN].hex()}")
    out[oc : oc + OPEN_PATCH_LEN] = bytes(
        [0x22, open_addr & 0xFF, (open_addr >> 8) & 0xFF, HOOK_BANK, 0xEA, 0xEA]
    )
    # 5b. 오프닝 줄 끝: `$1B81 += $1B83`(칸 수) 루프 11B → `JSL open_advance`($1B81 = 소비한 바이트)
    #     + NOP×7. 뒤이은 `$1E:E0C6`(스택 복원·RTS)로 그대로 떨어진다.
    adv_addr = (HOOK_BANK << 16) | info["labels"]["open_advance"]
    oa = common.snes2off(OPEN_ADVANCE_SITE)
    want_adv = bytes([0xAE, 0x83, 0x1B, 0xCA, 0x30, 0x05, 0xEE, 0x81, 0x1B, 0x80, 0xF8])
    if bytes(rom[oa : oa + OPEN_ADVANCE_LEN]) != want_adv:
        raise SystemExit(
            f"오프닝 줄 끝 자리가 예상과 다르다: {rom[oa : oa + OPEN_ADVANCE_LEN].hex()}"
        )
    out[oa : oa + OPEN_ADVANCE_LEN] = bytes(
        [0x22, adv_addr & 0xFF, (adv_addr >> 8) & 0xFF, HOOK_BANK] + [0xEA] * 7
    )
    # 5c. PPU 배치 세 자리: `LDA #imm / STA $210C`(5B) → `JSL ctx_*` + NOP. 컨텍스트의 정본.
    for site, imm, ctx in PPU_CTX_SITES:
        so = common.snes2off(site)
        if bytes(rom[so : so + 5]) != bytes([0xA9, imm, 0x8D, 0x0C, 0x21]):
            raise SystemExit(
                f"PPU 배치 자리가 예상과 다르다 {common.fmt(site)}: {rom[so : so + 5].hex()}"
            )
        ctx_addr = (HOOK_BANK << 16) | info["labels"]["ctx_open" if ctx else "ctx_game"]
        out[so : so + 5] = bytes([0x22, ctx_addr & 0xFF, (ctx_addr >> 8) & 0xFF, HOOK_BANK, 0xEA])
    so = common.snes2off(ENDING_CTX_SITE)
    if bytes(rom[so : so + 5]) != ENDING_CTX_ORIG:
        raise SystemExit(f"엔딩 PPU 배치 자리가 예상과 다르다: {rom[so : so + 5].hex()}")
    ctx_addr = (HOOK_BANK << 16) | info["labels"]["ctx_open_x"]
    out[so : so + 5] = bytes([0x22, ctx_addr & 0xFF, (ctx_addr >> 8) & 0xFF, HOOK_BANK, 0xEA])
    # 6. 폰트 벌크카피 세 자리: `JSR $E6B3` → `JSR <뱅크 $1E 트램펄린>`(같은 3바이트).
    #    트램펄린은 원 호출을 그대로 하고 `JSL font_reset` 으로 오너 표를 비운 뒤 돌아온다.
    reset_addr = (HOOK_BANK << 16) | info["labels"]["font_reset"]
    ft = common.snes2off(FONT_TRAMPOLINE)
    if rom[ft : ft + 8] != b"\xff" * 8:
        raise SystemExit(f"폰트 트램펄린 자리가 비어 있지 않다: {rom[ft : ft + 8].hex()}")
    out[ft : ft + 8] = bytes(
        [
            0x20,
            0xB3,
            0xE6,  # JSR $E6B3 (원본 그대로)
            0x22,
            reset_addr & 0xFF,
            (reset_addr >> 8) & 0xFF,
            HOOK_BANK,  # JSL font_reset
            0x60,  # RTS
        ]
    )
    for site in FONT_CALL_SITES:
        so = common.snes2off(site)
        if bytes(rom[so : so + 3]) != bytes([0x20, 0xB3, 0xE6]):
            raise SystemExit(
                f"폰트 벌크카피 호출 자리가 예상과 다르다 {common.fmt(site)}: {rom[so : so + 3].hex()}"
            )
        out[so : so + 3] = bytes([0x20, FONT_TRAMPOLINE & 0xFF, (FONT_TRAMPOLINE >> 8) & 0xFF])
    info.pop("labels")
    info["glyph_bytes"] = len(g)
    info["hook_bytes"] = len(blob)
    return info


def patch_ranges() -> list[tuple[int, int]]:
    """원본 1MB 안에서 우리가 바꾸는 자리(무변경 구간 검사용)."""
    return [
        (common.snes2off(CALL_SITE), common.snes2off(CALL_SITE) + 3),
        (common.snes2off(TABLESEL_SITE), common.snes2off(TABLESEL_SITE) + len(TABLESEL_ORIG)),
        (common.snes2off(INVAL_SITE), common.snes2off(INVAL_SITE) + len(INVAL_ORIG)),
        (common.snes2off(TRAMPOLINE), common.snes2off(TRAMPOLINE) + 5),
        (common.snes2off(BUF_CALL_SITE), common.snes2off(BUF_CALL_SITE) + 3),
        (common.snes2off(BUF_TRAMPOLINE), common.snes2off(BUF_TRAMPOLINE) + 5),
        (common.snes2off(NAME_TRAMPOLINE), common.snes2off(NAME_TRAMPOLINE) + 5),
        (common.snes2off(NAME13_TRAMPOLINE), common.snes2off(NAME13_TRAMPOLINE) + 5),
        *[(common.snes2off(m), common.snes2off(m) + MVN_LEN) for m, _l in MVN_SITES],
        (common.snes2off(A4V_MVN), common.snes2off(A4V_MVN) + MVN_LEN),
        (common.snes2off(A4V_TRAMPOLINE), common.snes2off(A4V_TRAMPOLINE) + 5),
        *[(common.snes2off(s_), common.snes2off(s_) + NAME_BLOCK) for s_, _j in NAME_SITES],
        *[(common.snes2off(s_), common.snes2off(j_)) for s_, j_, _t, _l, _h in PLACE_SITES],
        *[(common.snes2off(t_), common.snes2off(t_) + 5) for _s, _j, t_, _l, _h in PLACE_SITES],
        (common.snes2off(PLACE_D_TRAMP), common.snes2off(PLACE_D_TRAMP) + 5),
        (common.snes2off(NMI_CALL), common.snes2off(NMI_CALL) + 3),
        (common.snes2off(NMI_STUB), common.snes2off(NMI_STUB) + 8),
        (common.snes2off(OPEN_CALL_SITE), common.snes2off(OPEN_CALL_SITE) + OPEN_PATCH_LEN),
        (common.snes2off(OPEN_ADVANCE_SITE), common.snes2off(OPEN_ADVANCE_SITE) + OPEN_ADVANCE_LEN),
        *[(common.snes2off(s_), common.snes2off(s_) + 5) for s_, _i, _c in PPU_CTX_SITES],
        (common.snes2off(ENDING_CTX_SITE), common.snes2off(ENDING_CTX_SITE) + 5),
        *[(common.snes2off(s_), common.snes2off(s_) + 3) for s_ in FONT_CALL_SITES],
        (common.snes2off(FONT_TRAMPOLINE), common.snes2off(FONT_TRAMPOLINE) + 8),
        (common.snes2off(SUFFIX_SITE), common.snes2off(SUFFIX_SITE) + len(SUFFIX_ORIG)),
        (common.snes2off(SUFFIX_STUB), common.snes2off(SUFFIX_STUB) + 5 * (len(SUFFIX_TEXT) * 2 - 1 + 1) + 3),
        *(
            [
                (common.snes2off(SNAP_STUB), common.snes2off(SNAP_STUB) + 8),
                (common.snes2off(SNAP_SITE), common.snes2off(SNAP_SITE) + 3),
                (common.snes2off(NL_STUB), common.snes2off(NL_STUB) + len(NL_STUB_BYTES)),
                (common.snes2off(NL_SITE), common.snes2off(NL_SITE) + 3),
            ]
            if common.VWF
            else []
        ),
    ]

