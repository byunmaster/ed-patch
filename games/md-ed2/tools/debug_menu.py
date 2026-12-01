"""디버그 메뉴 — 필드 시스템 메뉴 「기타」 맨 아래 「디버그」 한 줄 → 디버그 창(마스터 11-27 「pce 제외 디버그 진행하자」).

제품 롬에 늘 들어간다(마스터 11-27 「제품판으로 디버그」) — 시험 스위치(ED_DEBUG)는 걷었다.
창 항목·순서는 PCE I 을 따르지 않는다(마스터 11-27 「기종별로 맞게 처리」) — 우선순위 ① 전투 무시·벽 뚫기·워프 ② 경험치·돈·아이템 ③ 이동 속도.

기전(엔진 실측 11-27, emucap BP):
  · 메뉴는 **상태 기계**다 — 필드 메뉴 루프(`0x2B4C0~`)가 상태 번호로 `0x2B604` 의 상대 워드 표(32칸)를 불러 처리기를 `jsr (a4)` 하고, 처리기가 돌려준
    d0 가 다음 상태(`0xFE` = 한 단계 뒤로). 「기타」 목록 = 상태 6(`0x2C3C4`): 창 정의 0x48B 를 `$FFFE82` 로 복사 → `0x30AE6` 창 → `0x2D9E4`(d0 = 제목 라벨 번호)
    → `0x2F590`(선택 대기) → 고른 줄 번호 + 0xA 가 다음 상태(SAVE=10 · LOAD=11 · 시스템=12 · 전투 설정=13 · 삭제=14). **상태 15 는 빈 칸**(`0x2B644` 의 `moveq #0,d0;rts`)이다.
  · 창 정의 = 0x34B 머리(위치 x y w h · 줄 수 · 커서 변수 포인터 `+0x12` · 라벨 표 포인터 `+0x30`) + 목록(`N 01 0c <첫 줄 라벨>` + `07 0d <라벨>`… + `07 0d 00 00`).
    **줄 라벨은 `포인터 + 0x34 + 10 × 번호`** 의 10B 레코드(8B 글 + 00 00) — 창마다 자기 표를 가리킬 수 있어 디버그 창은 자기 표를 쓴다. 제목은 `0x2D9E4` 가 고정 표(`0x2EC8C`)에서 읽는다.
  · 그래서 새 상태 15 처리기 하나(= 디버그 창)와, 「기타」 창 정의를 6줄짜리로 바꿔 끼우는 것(`0x2C3C8` 의 `lea` 와 복사 길이 `0x2C3D4`)이 전부다.
  · 벽 통과: 원판은 `$FF01B2 == 0x62` 이고 **C 를 누른 채** 걸어야 막힘 검사(`0x1B3E4`)를 건너뛴다 — 그 `bne` 를 `bra` 로 바꿔 C 없이도 건너뛰게 한다(디버그 레벨이 0x62 일 때만 닿는 코드).
  · 전투 무시: `0x6734`(전투 시작) 머리를 스텁으로 바꾼다(옛 qa_debug 와 같은 기전). 필드 접촉 전투만 끈다 — 보스·스토리 전투는 이벤트 처리기(`0x672 jsr (a6)`)에서 오므로 복귀 주소가 0x674 인 호출은 그대로 통과(실측 11-27: 고드윈 2세 전투 = 복귀 0x674·객체 바이트1 0x3C(몬스터 꼴, 비트 7 없음) / 슬라임 = 복귀 0x678C).
"""

import struct

DATA_AT = 0x1F7400  # 제품 롬 꼬리 0xFF 채움(0x1F7302~) — 창 정의·라벨 표·처리기(0x1790E 칸은 자막 모듈이 0 으로 덮어 못 쓴다)
DATA_END = 0x1F8000

STATE15_WORD = 0x2B604 + 2 * 15  # 상태 표 15번 칸(빈 칸)
STATE_BASE = 0x2B604
STUB_AT = 0x2B8DA  # 표가 ±32K 라 멀리 못 간다 — 근처 0 패딩에 `jmp 처리기` 6B
KITA_LEA = 0x2C3C8  # lea $2EFB8.l,a0 (41F9 0002EFB8)
KITA_LEN = 0x2C3D4  # move.l #$48,d0 (203C 00000048)
KITA_DEF_OLD = 0x2EFB8
KITA_DEF_LEN_OLD = 0x48
WALL_BNE = 0x1B3E4  # bne.w $1B3F8 (6600 0012) — C 를 눌렀으면 막힘 검사를 건너뛴다
BATTLE_START = 0x6734
BATTLE_HEAD = bytes.fromhex("23c900ff3474")  # move.l a1,$ff3474.l
CHASE_RESUME = 0x673A
LABEL_TITLE = 14  # 고정 표(0x2EC8C) 14 번 = 원판 숨은 「워프」 — 우리 제품에도 안 쓰는 칸. 「디버그」 로 바꿔 쓴다(제목·기타 줄)

LEVEL = 0xFF01B2
IGN = 0xFF1A33  # 몬스터 무시 플래그(코드 어디서도 안 쓰는 칸 — qa_debug 와 같다)
CURSOR = 0xFF1A38  # 디버그 창 커서 줄 번호
RAMDEF = 0xFFFE82
SND = 0xFF2024

# (라벨 번호 → 글). 디버그 창 자기 표(10B × n). 토글 줄은 끔·켬 두 라벨.
# 워프 목적지 21곳 = 월드맵 문 레코드(warp.TOWN_RECORDS)의 마을. 구역(맵 id 윗 두 자리)별 한 창 — 창은 6줄까지(「기타」 창과 같은 크기).
# 표기는 필드 HUD 지명 칸에 뜨는 마을 이름 그대로(헤드리스 실화면 11-27). 7140 은 HUD 지명이 없고 들어가면 다음 워프가 멈춰 뺐다.
WARP_REGIONS = [
    [(0x7010, "루디아"), (0x7020, "크루즈"), (0x7030, "베르가"), (0x7040, "네리아")],
    [(0x7100, "론도"), (0x7110, "랄파"), (0x7120, "시리카"), (0x7130, "마스쿤")],
    [
        (0x7200, "요르도"),
        (0x7210, "세리스"),
        (0x7220, "낫슈"),
        (0x7240, "스엘"),
        (0x7250, "암다"),
        (0x7260, "세달"),
    ],
    [(0x7300, "루드라"), (0x7310, "카울"), (0x7320, "바즈눈")],
    [(0x7400, "리셸"), (0x7410, "나슬"), (0x7420, "파에토"), (0x7430, "콜크스")],
]
CURSOR2 = 0xFF1A39  # 구역 창 커서
CURSOR3 = 0xFF1A3A  # 마을 창 커서
REGION = 0xFF1A3B  # 고른 구역
DOOR_BUF = 0xFF208C  # 문 이동 처리기(0x195DC)가 읽는 35B 목적지 기록 — qa_debug 와 같은 기전(devlog 「워프 해결」)
TOWN_DEF_LEN = 0x34 + 8 + 3 * 5  # 마을 창 정의 최대(6줄) — 모두 이 길이로 맞춰 복사한다

LABELS = {
    # 켜고 끄는 값 표기는 그 게임 시스템 설정 창을 따른다(마스터 11-27) — 이 게임은 전각 ＯＮ/ＯＦＦ.
    # 전각 값이 붙은 라벨은 12~16B 라 번호 두 칸(20B)을 차지한다 — 켬/끔 라벨 번호는 둘 간격(처리기가 상태×2 를 더한다).
    # 번호 7·8 은 시작 번호로 쓰지 않는다(위 주석).
    0: "벽통과       ＯＦＦ",
    2: "벽통과         ＯＮ",
    4: "전투없음     ＯＦＦ",
    6: "전투없음       ＯＮ",
    9: "고속이동     ＯＦＦ",
    11: "고속이동       ＯＮ",
    13: "워프",
    14: "소지금 １만",
    16: "경험치 UP",
}
WIDE = (0, 2, 4, 6, 9, 11, 14)  # 두 칸을 쓰는 라벨 번호
SUBL = (0, 2, 4, 6, 9, 11)  # 구역·마을 창 줄별 라벨 번호(두 칸씩, 7·8 은 시작 번호로 안 쓴다)
DBG_WIDTH = 0x88  # 디버그 창 폭 — 라벨 16B(128px) + 여백
SPD = 0xFF1A3D  # 고속 이동 플래그(켜면 C 없이도 방향키만으로 `$FF00E2`=1 — 원판 개발용 고속 이동, `0x188A6`)
SPEED_AT = 0x188A6  # cmpi.b #$62,$FF01B2 (0C39 0062 00FF01B2) — 머리 6B 를 스텁으로
SPEED_OLD = bytes.fromhex("0c39006200ff01b2")
SPEED_ORIG = 0x188B2  # 원 흐름 이어 가기(디버그 레벨 0x62 + C 를 눌렀나 보는 곳)
SPEED_OUT = 0x188E4
MONEY = 0xFF1B2C  # 돈(BE 롱) — qa_debug 와 같은 칸(실측 10-24)
MONEY_STEP = 10_000
MONEY_MAX = 999_999
PARTY = 0xFF1DBC  # 파티 레코드 4칸 × 0x40 — +0xC 경험치(롱)
EXP_STEP = 1000
EXP_MAX = 9_999_999
# 창마다 자기 라벨 표를 쓴다 — 줄 라벨 위치 계산이 바이트 연산(번호×10 이 255 를 넘으면 돈다)이라 한 표에 25개 넘게 못 담고, 번호 7·8 은 실측에서 엉뚱한 글이 떴다(원인 미확인).
# 표마다 번호를 0~5 로 쓰면 둘 다 피한다.
REGION_NAMES = {k: r[0][1] for k, r in enumerate(WARP_REGIONS)}  # 구역 창 줄 = 각 구역 첫 마을 이름
TITLE = "디버그"


def enabled() -> bool:
    return True  # 제품에 늘 들어간다(마스터 11-27 「제품판으로 디버그」) — 스위치 없음


def patch_names(names: dict) -> None:
    """고정 표(menu_cmd) 14번의 우리 문안을 「디버그」 로 — 표 쓰기가 그대로 쓴다(별도 쓰기 없음)."""
    if enabled():
        names.setdefault("menu_cmd", {})["14"] = {"ours": TITLE}


def chars() -> set[str]:
    towns = "".join(n for r in WARP_REGIONS for _d, n in r)
    return set("".join(LABELS.values()) + TITLE + towns)


def allowed() -> dict[str, tuple[int, int]]:
    if not enabled():
        return {}
    return {
        "dbgmenu-data": (DATA_AT, DATA_END),
        "dbgmenu-state": (STATE15_WORD, STATE15_WORD + 2),
        "dbgmenu-stub": (STUB_AT, STUB_AT + 6),
        "dbgmenu-kita": (KITA_LEA, KITA_LEA + 6),
        "dbgmenu-kita-len": (KITA_LEN, KITA_LEN + 6),
        "dbgmenu-wall": (WALL_BNE, WALL_BNE + 2),
        "dbgmenu-battle": (BATTLE_START, BATTLE_START + 6),
        "dbgmenu-speed": (SPEED_AT, SPEED_AT + 6),
    }


def _label(cs, text: str) -> bytes:
    b = cs.encode(text)
    if len(b) > 9:
        raise SystemExit(f"[debug-menu] 라벨 {text!r} {len(b)}B > 9B")
    return b + b" " * (8 - len(b)) + bytes(10 - max(len(b), 8))


def _wide_label(cs, text: str) -> bytes:
    """두 칸(20B) 라벨 — 글 16B 까지 + 끝 0. 모자란 글은 공백으로 16B 를 채운다(앞 그림 지움)."""
    b = cs.encode(text)
    if len(b) > 19:
        raise SystemExit(f"[debug-menu] 라벨 {text!r} {len(b)}B > 19B")
    return b + b" " * (19 - len(b)) + bytes(20 - 19)


class _Asm:
    def __init__(self):
        self.out = bytearray()
        self.L: dict[str, int] = {}
        self.fix: list[tuple[int, str, int]] = []

    def e(self, hexs: str):
        self.out.extend(bytes.fromhex(hexs.replace(" ", "")))

    def lab(self, n: str):
        self.L[n] = len(self.out)

    def bs(self, op: str, label: str):  # 짧은 분기
        self.fix.append((len(self.out), label, 1))
        self.e(op + "00")

    def bw(self, op: str, label: str):  # 워드 분기
        self.e(op + "00")
        self.fix.append((len(self.out), label, 2))
        self.e("0000")

    def dbra(self, label: str, reg: int = 0):  # dbra d<reg>,label
        self.e(f"{0x51C8 + reg:04x}")
        self.fix.append((len(self.out), label, 2))
        self.e("0000")

    def finish(self, base: int) -> bytes:
        for at, name, sz in self.fix:
            if sz == 2:
                self.out[at : at + 2] = struct.pack(">h", self.L[name] - at)
            else:
                d = self.L[name] - (at + 2)  # at = 명령 시작, 변위는 명령 +2 기준
                if not 0 <= d < 128:
                    raise SystemExit(f"[debug-menu] 짧은 분기 범위 밖 {name}")
                self.out[at + 1] = d
        return bytes(self.out)


def _def_bytes(rom: bytes, rows: int, ptr_labels: int, cursor: int) -> bytes:
    """원판 「기타」 창 정의(0x48B)를 바탕으로 줄 수·높이·커서·라벨 표 포인터를 바꾼 정의. 목록은 호출 쪽이 이어 붙인다."""
    d = bytearray(rom[KITA_DEF_OLD : KITA_DEF_OLD + 0x34])
    h = struct.unpack(">H", d[6:8])[0]
    d[6:8] = struct.pack(">H", 0x10 * (rows + 1))
    d[0x0C] = d[0x0D] = rows
    d[0x12:0x16] = struct.pack(">I", cursor)
    d[0x30:0x34] = struct.pack(">I", ptr_labels)
    return bytes(d), h


def _list(rows: list[int]) -> bytes:
    """목록 — `N 01 0c <첫 라벨>` + 나머지 `07 0d <라벨>` + 꼬리 `07 0d 00 00`."""
    out = bytes([len(rows), 0x01, 0x0C, rows[0]])
    for r in rows[1:]:
        out += bytes([0x07, 0x0D, r])
    return out + bytes([0x07, 0x0D, 0x00, 0x00])


def _row_label_off(k: int) -> int:
    """RAM 정의 안에서 k 번째 줄 라벨 바이트의 위치."""
    return 0x34 + 3 if k == 0 else 0x34 + 4 + 3 * (k - 1) + 2


def _handler(lay: dict) -> tuple[bytes, dict]:
    """처리기 셋(상태 15 디버그 · 16 구역 · 17 마을)과 전투 스텁. lay = 주소 모음. 돌려주는 값 = (코드, 라벨 위치)."""
    a = _Asm()
    R = f"{RAMDEF:08x}"

    # --- 공용 부품 ---
    a.lab("cp")  # a0 = 정의, d1.w = 길이 → RAMDEF 로 복사
    a.e("3001")  # move.w d1,d0
    a.e("5340")  # subq.w #1,d0
    a.e("43f9" + R)  # lea RAMDEF,a1
    a.lab("cpl")
    a.e("12d8")  # move.b (a0)+,(a1)+
    a.dbra("cpl")
    a.e("4e75")
    a.lab("dw")  # 창 그리기 · 제목 · 선택 대기 → d0 = 고른 줄(취소면 0xFFFFFFFF)
    a.e("43f9" + R)
    a.e("4eb900030ae6")  # jsr $30AE6.l
    a.e("70" + f"{LABEL_TITLE:02x}")  # moveq #LABEL_TITLE,d0
    a.e("4eb90002d9e4")  # jsr $2D9E4.l
    a.e("43f9" + R)
    a.e("4eb90002f590")  # jsr $2F590.l
    a.e("43f9" + R)
    a.e("3029001e")  # move.w $1e(a1),d0
    a.e("08000004")  # btst #4,d0 (B = 취소)
    a.bs("66", "dwc")
    a.e("24690012")  # movea.l $12(a1),a2
    a.e("7000")
    a.e("1012")  # move.b (a2),d0
    a.e("4e75")
    a.lab("dwc")
    a.e("70ff")  # moveq #-1,d0
    a.e("4e75")
    a.lab("cancel")
    a.e("103c00fe")  # move.b #$FE,d0 — 한 단계 뒤로
    a.lab("tail")
    a.e("4eb90002e93e")  # jsr $2E93E.l
    a.e("4eb90002daf6")  # jsr $2DAF6.l
    a.e("4e75")

    # --- 상태 15: 디버그 창 ---
    # 라벨(켜고 끄는 값) 갱신 — 줄 0 고속이동 · 줄 1 벽 통과 · 줄 2 전투 없음. RAMDEF 안 라벨 번호 바이트만 고친다
    a.lab("lp")
    a.e("43f9" + R)
    a.e("7000")
    a.e("1039" + f"{SPD:08x}")  # move.b SPD,d0
    a.e("d000")  # add.b d0,d0 — 상태×2
    a.e("06000009")  # addi.b #9,d0 — 고속 라벨 9(끔)·11(켬)
    a.e("1340" + f"{_row_label_off(0):04x}")
    a.e("7000")
    a.e(f"0c390062{LEVEL:08x}")  # cmpi.b #$62,LEVEL
    a.bs("66", "w0")
    a.e("7001")
    a.lab("w0")
    a.e("d000")  # add.b d0,d0 — 벽 통과 라벨 0(끔)·2(켬)
    a.e("1340" + f"{_row_label_off(1):04x}")
    a.e("7000")
    a.e("1039" + f"{IGN:08x}")
    a.e("d000")
    a.e("5800")  # addq.b #4,d0 — 전투 없음 라벨 4(끔)·6(켬)
    a.e("1340" + f"{_row_label_off(2):04x}")
    a.e("4e75")

    # --- 상태 15: 디버그 창 ---
    a.lab("e15")
    a.e("41f9" + f"{lay['dbg_def']:08x}")
    a.e("323c" + f"{lay['dbg_len']:04x}")  # move.w #LEN,d1
    a.bw("61", "cp")
    a.lab("lp0")  # 창을 닫지 않고 값 칸만 다시 쓴다(깜빡임 없음) — 토글·돈·경험치·아이템은 여기로 돌아온다
    a.bw("61", "lp")
    a.bw("61", "dw")
    a.e("0c0000ff")  # cmpi.b #$ff,d0
    a.bw("67", "cancel")
    a.e("4a00")  # tst.b d0
    a.bs("66", "d1")
    a.bw("60", "spd")
    a.lab("d1")
    a.e("0c000001")
    a.bs("66", "d2")
    a.e(f"0c390062{LEVEL:08x}")
    a.bs("67", "wall_on")
    a.e(f"13fc0062{LEVEL:08x}")
    a.bw("60", "stay")
    a.lab("wall_on")
    a.e("4239" + f"{LEVEL:08x}")
    a.bw("60", "stay")
    a.lab("d2")
    a.e("0c000002")
    a.bs("66", "d3")
    a.e(f"0a390001{IGN:08x}")  # eori.b #1,IGN
    a.bw("60", "stay")
    a.lab("d3")
    a.e("0c000003")
    a.bw("67", "r2")
    a.e("0c000004")
    a.bs("67", "money")
    a.e("0c000005")
    a.bs("67", "exp")
    a.lab("stay")
    a.bw("60", "lp0")
    a.lab("money")  # 돈 +10000(상한 999,999)
    a.e("2439" + f"{MONEY:08x}")  # move.l MONEY,d2
    a.e("0682" + f"{MONEY_STEP:08x}")  # addi.l #STEP,d2
    a.e("0c82" + f"{MONEY_MAX:08x}")  # cmpi.l #MAX,d2
    a.bs("63", "mok")  # bls
    a.e("243c" + f"{MONEY_MAX:08x}")
    a.lab("mok")
    a.e("23c2" + f"{MONEY:08x}")  # move.l d2,MONEY
    a.e("2f3900ff1ff4")  # move.l $FF1FF4,-(a7) — 창 상태(그림 버퍼 포인터)는 HUD 갱신이 덮어쓴다
    a.e("4eb900023414")  # jsr $23414.l — HUD 소지금 칸 다시 그리기(메뉴를 닫지 않아도 바로 반영)
    a.e("23df00ff1ff4")  # move.l (a7)+,$FF1FF4
    a.bw("60", "stay")
    a.lab("exp")  # 경험치 +1000 — 파티 4칸 전부(상한 9,999,999)
    a.e("41f9" + f"{PARTY:08x}")  # lea PARTY,a0
    a.e("7403")  # moveq #3,d2
    a.lab("eloop")
    a.e("2228000c")  # move.l $c(a0),d1
    a.e("0681" + f"{EXP_STEP:08x}")
    a.e("0c81" + f"{EXP_MAX:08x}")
    a.bs("63", "eok")
    a.e("223c" + f"{EXP_MAX:08x}")
    a.lab("eok")
    a.e("2141000c")  # move.l d1,$c(a0)
    a.e("d1fc00000040")  # adda.l #$40,a0
    a.dbra("eloop", 2)
    a.bw("60", "stay")  # (확인음은 안 낸다 — $FF2024 는 메뉴에선 상태 스택 첫 칸이다)
    a.lab(
        "r2"
    )  # 워프 — 구역 창 → 마을 창을 이 처리기 안에서 잇는다(메뉴 상태 스택이 3칸뿐이라 상태를 더 쌓으면 깊이 변수를 덮는다)
    a.e("4239" + f"{CURSOR2:08x}")
    a.lab("wr1")
    a.e("4239" + f"{CURSOR3:08x}")
    a.e("41f9" + f"{lay['reg_def']:08x}")
    a.e("323c" + f"{lay['reg_len']:04x}")
    a.bw("61", "cp")
    a.bw("61", "dw")
    a.bw("61", "cl")
    a.e("0c0000ff")
    a.bw("67", "wback")
    a.e("13c0" + f"{REGION:08x}")  # move.b d0,REGION
    a.e("7000")
    a.e("1039" + f"{REGION:08x}")  # move.b REGION,d0
    a.e("e548")  # lsl.w #2,d0
    a.e("45f9" + f"{lay['ptr_tbl']:08x}")  # lea 정의 포인터 표,a2
    a.e("20720000")  # movea.l (a2,d0.w),a0
    a.e("323c" + f"{TOWN_DEF_LEN:04x}")
    a.bw("61", "cp")
    a.bw("61", "dw")
    a.bw("61", "cl")
    a.e("0c0000ff")
    a.bw("67", "wr1")  # 취소 = 구역 창으로
    a.e("7200")  # moveq #0,d1
    a.e("1239" + f"{REGION:08x}")  # move.b REGION,d1
    a.e("45f9" + f"{lay['base_tbl']:08x}")  # lea 구역 시작 색인 표,a2
    a.e("d0321000")  # add.b (a2,d1.w),d0
    a.e("0280000000ff")  # andi.l #$ff,d0
    a.e(f"c0fc{lay['nvar']:04x}")  # mulu #변하는 칸 수,d0
    a.e("41f9" + f"{lay['rec_tbl']:08x}")  # lea 기록 표,a0
    a.e("d1c0")  # adda.l d0,a0
    a.e("43f9" + f"{DOOR_BUF:08x}")
    a.e("45f9" + f"{lay['tmpl_tbl']:08x}")  # lea 공통 틀,a2
    a.e("7422")  # moveq #34,d2
    a.lab("wl0")
    a.e("12da")  # move.b (a2)+,(a1)+
    a.dbra("wl0", 2)
    a.e("43f9" + f"{DOOR_BUF:08x}")
    a.e("45f9" + f"{lay['idx_tbl']:08x}")  # lea 변하는 칸 위치 표,a2
    a.e("74" + f"{lay['nvar'] - 1:02x}")  # moveq #nvar-1,d2
    a.lab("wl")
    a.e("7600")  # moveq #0,d3
    a.e("161a")  # move.b (a2)+,d3
    a.e("13983000")  # move.b (a0)+,(a1,d3.w) — 이 마을만 다른 칸을 덮는다
    a.dbra("wl", 2)
    a.e("423900ff1851")  # clr.b $FF1851
    a.e("0039000400ff1853")  # ori.b #4,$FF1853 — 문 이동 요청(워드 $FF1852 의 낮은 바이트)
    a.e("103c00ff")  # move.b #$FF,d0 — 메뉴를 전부 닫는다(필드에서 문 이동이 일어난다)
    a.e("4e75")
    a.lab("spd")  # 고속 이동 토글
    a.e("0a390001" + f"{SPD:08x}")  # eori.b #1,SPD
    a.bw("60", "stay")
    a.lab("wback")
    a.e("103c000f")  # move.b #15,d0 — 디버그 창으로(창은 이미 닫았다)
    a.e("4e75")
    a.lab("cl")  # 창 닫기(꼬리와 같은 두 호출) — d0 보존
    a.e("4eb90002e93e")
    a.e("4eb90002daf6")
    a.e("4e75")

    # --- 전투 시작 스텁(0x6734 머리 대신) — 필드 접촉 몬스터만 무시 ---
    if len(a.out) & 1:
        a.e("00")
    a.lab("stub")
    a.e(f"4a39{IGN:08x}")  # tst.b IGN
    a.bs("67", "go")  # beq.s
    a.e(
        "0c9700000674"
    )  # cmpi.l #$674,(a7) — 이벤트 처리기(0x672 jsr (a6))에서 온 전투(보스·스토리)는 끄지 않는다
    a.bs("67", "go")
    for bit in (3, 4, 5):  # 객체 종류 `1(a1) & 0x38 == 0x38` = 몬스터
        a.e(f"0829{bit:04x}0001")  # btst #bit,1(a1)
        a.bs("67", "go")
    a.e("082900070001")  # btst #7,1(a1) — 보스 표지는 무시하지 않는다
    a.bs("66", "go")
    a.e("4e75")  # rts — 전투 시작 안 함
    a.lab("go")
    a.e("23c900ff3474")  # move.l a1,$ff3474.l — 덮어쓴 원판 첫 명령
    a.e(f"4ef9{CHASE_RESUME:08x}")  # jmp $673A
    # 고속 이동 스텁(0x188A6 머리 대신) — 켜져 있으면 방향키만 눌러도 `$FF00E2`=1(C 불필요), 꺼져 있으면 원판 흐름
    if len(a.out) & 1:
        a.e("00")
    a.lab("spdstub")
    a.e("4a39" + f"{SPD:08x}")  # tst.b SPD
    a.bs("67", "sorig")
    a.e("303900ff1854")  # move.w $FF1854,d0
    a.e("0240000f")  # andi.w #$f,d0 — 방향키
    a.bs("67", "sout")
    a.e("23fc0000000100ff00e2")  # move.l #1,$FF00E2
    a.lab("sout")
    a.e("4ef9" + f"{SPEED_OUT:08x}")
    a.lab("sorig")
    a.e(f"0c390062{LEVEL:08x}")  # cmpi.b #$62,LEVEL — 원 명령
    a.bs("66", "sout2")  # 원판 bne.w 188E4
    a.e("4ef9" + f"{SPEED_ORIG:08x}")
    a.lab("sout2")
    a.e("4ef9" + f"{SPEED_OUT:08x}")
    return a.finish(0), a.L


def apply(rom, cs) -> int:
    """켜져 있을 때만 쓴다. 쓴 곳 수."""
    if not enabled():
        return 0
    buf = rom.buf
    for at, old in (
        (KITA_LEA, bytes.fromhex("41f90002efb8")),
        (KITA_LEN, bytes.fromhex("203c00000048")),
        (WALL_BNE, bytes.fromhex("66000012")),
        (BATTLE_START, BATTLE_HEAD),
        (SPEED_AT, SPEED_OLD[:6]),
    ):
        if bytes(buf[at : at + len(old)]) != old:
            raise SystemExit(
                f"[debug-menu] {at:#x} 의 원본 바이트가 기대와 다르다 — 엔진 주소가 밀렸나"
            )
    if bytes(buf[STUB_AT : STUB_AT + 6]) != bytes(6):
        raise SystemExit("[debug-menu] 상태 표 근처 패딩이 0 이 아니다")
    for k in (15,):
        if bytes(buf[STATE_BASE + 2 * k : STATE_BASE + 2 * k + 2]) != struct.pack(
            ">h", 0x2B644 - STATE_BASE
        ):
            raise SystemExit(f"[debug-menu] 상태 {k} 가 빈 칸이 아니다")
    # 1) 라벨 — 제목(고정 표 14번) · 디버그 창들이 함께 쓰는 자기 표
    words = bytes(buf[0x2EC58:0x2EC8C])  # 라벨 표 머리 52B(원판 그대로 — 지우거나 값을 바꾸면 줄 글자가 깨진다·창이 죽는다, 11-27 실측)

    def make_tbl(texts: dict[int, str], wide_all: bool = False) -> bytes:
        n = max(texts) + 1
        body = bytearray(10 * (n + 1))
        for i, t in texts.items():
            lab = _wide_label(cs, t) if (wide_all or i in WIDE) else _label(cs, t)
            body[10 * i : 10 * i + len(lab)] = lab
        return words + bytes(body)

    # 2) 창 정의 — 기타(6줄: 원판 5 + 디버그) · 디버그(3줄) · 구역(5줄) · 마을(구역마다, 모두 같은 길이로 채움)
    kita = bytearray(buf[KITA_DEF_OLD : KITA_DEF_OLD + 0x34])
    kita[6:8] = struct.pack(">H", 0x10 * 7)
    kita[0x0C] = kita[0x0D] = 6
    kita_def = bytes(kita) + _list([9, 10, 11, 12, 13, LABEL_TITLE])
    blobs: dict[str, bytes] = {"kita": kita_def}
    tables = {"tbl_dbg": make_tbl(LABELS), "tbl_reg": make_tbl({SUBL[i]: n for i, n in REGION_NAMES.items()}, True)}
    for k, r in enumerate(WARP_REGIONS):
        tables[f"tbl_town{k}"] = make_tbl({SUBL[i]: n for i, (_d, n) in enumerate(r)}, True)
    layout_defs = {"dbg": (6, CURSOR, [9, 0, 4, 13, 14, 16], "tbl_dbg")}
    layout_defs["reg"] = (len(WARP_REGIONS), CURSOR2, [SUBL[i] for i in range(len(WARP_REGIONS))], "tbl_reg")
    for k, r in enumerate(WARP_REGIONS):
        layout_defs[f"town{k}"] = (len(r), CURSOR3, [SUBL[i] for i in range(len(r))], f"tbl_town{k}")
    # 배치(주소 순서)
    at = DATA_AT
    pos: dict[str, int] = {}
    pos["kita"] = at
    at += (len(kita_def) + 1) & ~1
    for name, t in tables.items():
        blobs[name] = t
        pos[name] = at
        at += (len(t) + 1) & ~1
    for name, (rows, cur, lst, tn) in layout_defs.items():
        h, _ = _def_bytes(bytes(buf), rows, pos[tn], cur)
        h = h[:4] + struct.pack(">H", DBG_WIDTH) + h[6:]  # 하위 창도 같은 폭·높이 — 디버그 창을 가려 닫을 때 잔상이 안 남는다
        h = h[:0x28] + bytes([DBG_WIDTH - 12]) + h[0x29:]  # 커서 틀 폭 = 창 폭 − 12(시스템 창 0x90→0x84, 기타 창 0x48→0x3c) — 줄 전체를 감싼다
        if name != "dbg":
            h = h[:6] + struct.pack(">H", 0x10 * 7) + h[8:]
        d = h + _list(lst)
        if name.startswith("town"):
            d = d + bytes(TOWN_DEF_LEN - len(d))
        blobs[name] = d
        pos[name] = at
        at += (len(d) + 1) & ~1
    ptr_tbl = b"".join(struct.pack(">I", pos[f"town{k}"]) for k in range(len(WARP_REGIONS)))
    starts, c0 = [], 0
    for r in WARP_REGIONS:
        starts.append(c0)
        c0 += len(r)
    base_tbl = bytes(starts)
    import dialog
    import warp

    wd = dialog.module(*warp.WORLD_MOD).data
    full = [
        bytes(wd[warp.TOWN_RECORDS[m] : warp.TOWN_RECORDS[m] + 35])
        for r in WARP_REGIONS
        for m, _n in r
    ]
    var = [i for i in range(35) if len({f[i] for f in full}) > 1]  # 마을마다 다른 칸만 따로 둔다(공통 틀 + 다른 칸)
    tmpl = bytes(full[0])
    recs = b"".join(bytes(f[i] for i in var) for f in full)
    idx = bytes(var)
    for name, blob in (("ptr", ptr_tbl), ("base", base_tbl), ("rec", recs), ("tmpl", tmpl), ("idx", idx)):
        blobs[name] = blob
        pos[name] = at
        at += (len(blob) + 1) & ~1
    lay = {
        "dbg_def": pos["dbg"],
        "dbg_len": len(blobs["dbg"]),
        "reg_def": pos["reg"],
        "reg_len": len(blobs["reg"]),
        "ptr_tbl": pos["ptr"],
        "base_tbl": pos["base"],
        "rec_tbl": pos["rec"],
        "tmpl_tbl": pos["tmpl"],
        "idx_tbl": pos["idx"],
        "nvar": len(var),
    }
    if at > DATA_END:
        raise SystemExit(f"[debug-menu] 데이터 칸 초과 {at - DATA_END}B")
    region = bytearray(
        b"\xff" * (DATA_END - DATA_AT)
    )  # 칸 전체를 0xFF 로(아카이브가 비워 둔 자리) — 한 번에 쓴다
    for name, blob in blobs.items():
        region[pos[name] - DATA_AT : pos[name] - DATA_AT + len(blob)] = blob
    # 3) 처리기 + 스텁
    code, L = _handler(lay)
    code_at = at
    at += (len(code) + 1) & ~1
    if at > DATA_END:
        raise SystemExit(f"[debug-menu] 데이터·코드 칸 초과 {at - DATA_END}B")
    region[code_at - DATA_AT : code_at - DATA_AT + len(code)] = code
    kita_at = pos["kita"]
    rom.write("dbgmenu-data", DATA_AT, bytes(region))
    stubs = bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["e15"])
    rom.write("dbgmenu-stub", STUB_AT, stubs)
    rom.write(
        "dbgmenu-state",
        STATE15_WORD,
        struct.pack(">h", STUB_AT - STATE_BASE),
    )
    # 4) 기타 창을 6줄 정의로
    rom.write("dbgmenu-kita", KITA_LEA, bytes.fromhex("41f9") + struct.pack(">I", kita_at))
    rom.write(
        "dbgmenu-kita-len", KITA_LEN, bytes.fromhex("203c") + struct.pack(">I", len(kita_def))
    )
    # 5) 벽 통과 / 전투 무시
    rom.write(
        "dbgmenu-speed", SPEED_AT, bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["spdstub"])
    )
    rom.write("dbgmenu-wall", WALL_BNE, bytes.fromhex("6000"))  # bne.w → bra.w
    rom.write(
        "dbgmenu-battle",
        BATTLE_START,
        bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["stub"]),
    )
    return 9
