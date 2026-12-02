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

DATA_AT = 0x1F7280  # 제품 롬 꼬리 0xFF 채움(0x1F7302~) — 창 정의·라벨 표·처리기(0x1790E 칸은 자막 모듈이 0 으로 덮어 못 쓴다)
DATA_END = 0x1FA000  # 대본 아카이브 끝 0xFF 채움 여유(13KB) 앞쪽 2KB 를 쓴다 — 칸이 모자라면 더 넓힌다(R5_AT=0x1FA886 까지)

STATE15_WORD = 0x2B604 + 2 * 15  # 상태 표 15번 칸(빈 칸)
STATE_BASE = 0x2B604
STUB_AT = 0x2B8DA  # 표가 ±32K 라 멀리 못 간다 — 근처 0 패딩에 `jmp 처리기` 6B
KITA_LEA = 0x2C3C8  # lea $2EFB8.l,a0 (41F9 0002EFB8)
KITA_LEN = 0x2C3D4  # move.l #$48,d0 (203C 00000048)
KITA_DEF_OLD = 0x2EFB8
KITA_DEF_LEN_OLD = 0x48
WALL_BNE = 0x1B3E4  # bne.w $1B3F8 (6600 0012) — C 를 눌렀으면 막힘 검사를 건너뛴다
WALL_SITE = 0x1B3DA  # move.w $FF1854,d7 / btst #5,d7 / bne.w $1B3F8 (14B) — 스텁으로 갈아 이벤트(자동 걸음) 중엔 벽 통과를 끈다(마스터 12-03)
WALL_OLD = bytes.fromhex("3e3900ff1854080700056600" "0012")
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
# 워프 목적지 — 월드 모듈(블록 37-1) 문 항목 표의 마을·동굴 + 다른 맵 모듈 안에서 찾은 문 레코드(원판 맵 id 표 356 전 모듈 스캔, 헤드리스 도착 확인 11-27). (이름, 맵 id, 레코드가 든 (블록, 모듈, 오프셋) — 월드 항목은 None = warp.TOWN_RECORDS)
# 순서 = 지역별 마을 → 그 밖 마을 → 동굴·던전. 이름은 필드 HUD 지명 표기 그대로(붙임).
WARP_PLACES = [
    ("엘아스타", 0x7000, None),
    ("루디아", 0x7010, None),
    ("크루즈", 0x7020, None),
    ("베르가", 0x7030, None),
    ("네리아", 0x7040, None),
    ("론도", 0x7100, None),
    ("랄파", 0x7110, None),
    ("시리카", 0x7120, None),
    ("마스쿤", 0x7130, None),
    ("리젤", 0x7140, None),
    ("요르도", 0x7200, None),
    ("세리스", 0x7210, None),
    ("낫슈", 0x7220, None),
    ("세레", 0x7230, None),
    ("스엘", 0x7240, None),
    ("암다", 0x7250, None),
    ("세달", 0x7260, None),
    ("루드라", 0x7300, None),
    ("카울", 0x7310, None),
    ("바즈눈", 0x7320, None),
    ("리셸", 0x7400, None),
    ("나슬", 0x7410, None),
    ("파에토", 0x7420, None),
    ("콜크스", 0x7430, None),
    ("이슈타", 0x7501, (77, 3, 0xCA4)),
    ("아훌", 0x7510, (38, 2, 0x854)),
    ("이즈", 0x7520, (81, 1, 0x1192)),
    ("큐베라", 0x7540, (38, 2, 0x8C6)),
    ("프로스", 0x7550, (85, 2, 0x8EC)),
    ("윌", 0x7560, (39, 1, 0x888)),
    ("베른", 0x7570, (39, 1, 0x8E8)),
    ("유이시스", 0x7530, (9, 3, 0xA7A)),
    ("곶의동굴", 0x1000, None),
    ("시련의동굴", 0x1110, None),
    ("왕가의묘", 0x1200, None),
    ("늑대의입", 0x1400, None),
    ("나락의입", 0x1410, (37, 1, 0x1E12)),
    ("네사의변토", 0x1115, (25, 2, 0xA60)),
    ("아네스의탑", 0x1520, (32, 1, 0x6BC)),
    ("사피아의호수", 0x1530, (34, 0, 0xF2A)),
    ("모건의집", 0x5500, (38, 2, 0x98E)),
    ("그로스토스성", 0x0500, (83, 0, 0xFEE)),
    ("안뜰", 0x0512, (12, 3, 0x1268)),
    ("용암로", 0x0630, (18, 1, 0x3B8)),
    ("테크니카", 0x0629, (20, 1, 0x346)),
    ("옥좌의방", 0x0734, (21, 2, 0xFB0)),
]
WARP_ROWS = 7  # 창 한 쪽 줄 수(MD I 목록과 같은 7줄 — 마스터 11-28 「줄 수 통일」, MD I 10줄이 막혀 MD II 를 맞춘다)
ITEM_TBL = 0x3A890  # 아이템 이름 표(14B 오른쪽 맞춤 + 06, 15B 간격) — 한글판 이름을 그대로 읽어 목록 라벨로 쓴다
ITEM_STRIDE = 15
ITEM_COUNT = 136  # 표 139 중 번호 0(없음)과 뒤 둘(빈 칸)을 뺀 번호 1~136
ITEM_PAGES = [list(range(k, min(k + WARP_ROWS, ITEM_COUNT))) for k in range(0, ITEM_COUNT, WARP_ROWS)]
WARP_PAGES = [WARP_PLACES[k : k + WARP_ROWS] for k in range(0, len(WARP_PLACES), WARP_ROWS)]
CURSOR3 = 0xFF1A3A  # 마을 창 커서
REGION = 0xFF1A3B  # 워프 목록의 현재 쪽
DOOR_BUF = 0xFF208C  # 문 이동 처리기(0x195DC)가 읽는 35B 목적지 기록 — qa_debug 와 같은 기전(devlog 「워프 해결」)
TOWN_DEF_LEN = 0x34 + 8 + 3 * (WARP_ROWS - 1)  # 워프 쪽 창 정의 최대 — 모두 이 길이로 맞춰 복사한다

LABELS = {
    # 켜고 끄는 값 표기는 그 게임 시스템 설정 창을 따른다(마스터 11-27) — 이 게임은 전각 ＯＮ/ＯＦＦ.
    # 전각 값이 붙은 라벨은 12~16B 라 번호 두 칸(20B)을 차지한다 — 켬/끔 라벨 번호는 둘 간격(처리기가 상태×2 를 더한다).
    # 번호 7·8 은 시작 번호로 쓰지 않는다(위 주석).
    0: "벽통과       ＯＦＦ",
    2: "벽통과       ＯＮ  ",
    4: "전투없음     ＯＦＦ",
    6: "전투없음     ＯＮ  ",
    9: "고속이동     ＯＦＦ",
    11: "고속이동     ＯＮ  ",
    13: "워프",
    14: "소지금 １만 증가",
    16: "경험치 증가",
    18: "아이템",
}
WIDE = (0, 2, 4, 6, 9, 11, 14, 16)  # 두 칸을 쓰는 라벨 번호
SUBL = (0, 2, 4, 6, 9, 11, 13, 15, 17, 19)  # 구역·마을 창 줄별 라벨 번호(두 칸씩, 7·8 은 시작 번호로 안 쓴다)
DBG_WIDTH = 0x88  # 디버그 창 폭 — 라벨 16B(128px) + 여백
SPD = 0xFF1A3D  # 고속 이동 플래그(켜면 C 없이도 방향키만으로 `$FF00E2`=1 — 원판 개발용 고속 이동, `0x188A6`)
SPEED_AT = 0x188A6  # cmpi.b #$62,$FF01B2 (0C39 0062 00FF01B2) — 머리 6B 를 스텁으로
SPEED_OLD = bytes.fromhex("0c39006200ff01b2")
SPEED_ORIG = 0x188B2  # 원 흐름 이어 가기(디버그 레벨 0x62 + C 를 눌렀나 보는 곳)
SPEED_OUT = 0x188E4
# 카메라 추적(마스터 11-28 「화면이 따라오는 속도를 높여봐」) — `0x1C07A`: 목표를 따라가는 프레임당 px 를 정하는 서브루틴(기본 4, 보통이면 절반). 고속이 켜졌을 때만 한 프레임에 목표까지.
CAM_SITE = 0x1C07A  # btst.b #2,$FF185D.l (0839 0002 00FF185D) 8B → jmp(6)+nop(2)
CAM_ORIG = bytes.fromhex("0839000200ff185d")
CAM_RESUME = 0x1C082
# 목록 창 끝 줄 스크롤(마스터 11-28 「전체 목록으로 스크롤 + 빠른 커서」) — 창 엔진 키 처리 `0x2F668`(`and.w $22(a1),d1 / bne.w` 8B)을 스텁으로: 목록 창이 열려 있는 동안(표지 `$FF1A3F`)
# 맨 윗줄에서 위 · 맨 아랫줄에서 아래만 처리기로 돌려주고, 중간 줄은 원판 창이 직접 움직인다(빠르다).
EDGE_FLAG = 0xFF1A3F
EDGE_SITE = 0x2F668
EDGE_OLD = bytes.fromhex("c269002266000056")
EDGE_BNE = 0x2F6C4  # 원래 bne.w 의 목적지(= 0x2F66E + 0x56)
EDGE_NOGO = 0x2F670  # 원래 다음 명령
# 타일 패턴 DMA(`0x1E474`, 슬롯 16칸×512B 를 매 프레임 올림 — md-ed1 `0x1AF18` 과 같은 코드) — 고속이 켜졌을 때만 4프레임에 한 번(걸음 리듬 프레임 초과 완화, 마스터 11-28)
BK_SITE = 0x31E9C  # 주문서 사용(`0x31E30`) — 「어디에 익힐까요」 선택 뒤 `jsr $2E93E(pc)` · `move.w (a7)+,sr` · `bcs.b $31E44`(취소 → 「누가」 되묻기) 8B
BK_OLD = bytes.fromhex("4ebacaa046df65a0")
BKWHO_SITE = 0x31E5C  # jsr $300DE.l — 「누가」 선택(6B)
BKWHO_OLD = bytes.fromhex("4eb9000300de")
BKFLAG = 0xFF1A40  # 「어디에」 취소 → 「누가」 자동 취소 표지(ROM 어디서도 안 쓰는 칸)
TWO_SITE = 0x184C4  # jsr $1B1E6.l — 필드 메인 루프의 걸음 함수 호출(6B, MD I `0x16A46` 과 같은 자리) 바로 뒤가 카메라 갱신 `0x184CA jsr $1BCF2`
TWO_OLD = bytes.fromhex("4eb90001b1e6")
CAML_FN = 0x1BCF2
TAIL_FN = 0x1E268  # 프레임 꼬리(MD I `0x1AD0C` 과 같은 코드)
WORLD_SCENE = 0x002E  # 월드맵 씬(`$FF343C` 워드) — 월드맵은 원판 고속이 이미 듣는다
PAT_SITE = 0x12AA  # 걷기 그림 넘김(몸짓 비트 0x40·0x01 뒤집기) 머리 10B: movem.l d0,-(a7) ; move.w $FF1856.l,d0 → jmp+nop·nop. 고속(걸음 지연 1)에서 매 프레임 뒤집혀 좌우 방향이 깜빡인다(마스터 11-29) — 네 걸음에 한 번만 넘긴다
PAT_ORIG = bytes.fromhex("48e78000303900ff1856")
PAT_RESUME = 0x12B4
PAT_TOG = 0xFF1A3E  # 4프레임 카운터(ROM 어디서도 안 쓰는 칸)
MONEY = 0xFF1B2C  # 돈(BE 롱) — qa_debug 와 같은 칸(실측 10-24)
MONEY_STEP = 10_000
MONEY_MAX = 999_999
PARTY = 0xFF1DBC  # 파티 레코드 4칸 × 0x40 — +0xC 경험치(롱)
BAG = 0xFF1B10  # 가방 28칸(0 = 빈 칸). 🔴 예전 PARTY_ITEM0(=레코드 +0x1E)은 주문 슬롯이었다
# 창마다 자기 라벨 표를 쓴다 — 줄 라벨 위치 계산이 바이트 연산(번호×10 이 255 를 넘으면 돈다)이라 한 표에 25개 넘게 못 담고, 번호 7·8 은 실측에서 엉뚱한 글이 떴다(원인 미확인).
# 표마다 번호를 0~5 로 쓰면 둘 다 피한다.
TITLE = "디버그"


def enabled() -> bool:
    return True  # 제품에 늘 들어간다(마스터 11-27 「제품판으로 디버그」) — 스위치 없음


def patch_names(names: dict) -> None:
    """고정 표(menu_cmd) 14번의 우리 문안을 「디버그」 로 — 표 쓰기가 그대로 쓴다(별도 쓰기 없음)."""
    if enabled():
        names.setdefault("menu_cmd", {})["14"] = {"ours": TITLE}


def chars() -> set[str]:
    towns = "".join(n for n, _d, _s in WARP_PLACES)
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
        "dbgmenu-wall": (WALL_SITE, WALL_SITE + 14),
        "dbgmenu-speed": (SPEED_AT, SPEED_AT + 6),
        "dbgmenu-cam": (CAM_SITE, CAM_SITE + 8),
        "dbgmenu-edge": (EDGE_SITE, EDGE_SITE + 8),
        "dbgmenu-pat": (PAT_SITE, PAT_SITE + 10),
        "dbgmenu-two": (TWO_SITE, TWO_SITE + 6),
        "dbgmenu-bk": (BK_SITE, BK_SITE + 8),
        "dbgmenu-bkwho": (BKWHO_SITE, BKWHO_SITE + 6),
        "dbgmenu-battle": (BATTLE_START, BATTLE_START + 6),
    }


def _label(cs, text: str) -> bytes:
    b = cs.encode(text)
    if len(b) > 9:
        raise SystemExit(f"[debug-menu] 라벨 {text!r} {len(b)}B > 9B")
    return b + b" " * (8 - len(b)) + bytes(10 - max(len(b), 8))


def _wide_label(cs, text: "str | bytes") -> bytes:
    """두 칸(20B) 라벨 — 글 16B 까지 + 끝 0. 모자란 글은 공백으로 16B 를 채운다(앞 그림 지움)."""
    b = text if isinstance(text, bytes) else cs.encode(text)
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


LIST_RAM_TBL = 0xFFF900  # 목록 창 라벨 표 램 복사본(한 줄씩 밀 때마다 7줄 라벨을 새로 채운다 — 0xF800~0xFDFF 는 늘 0 이었다, 헤드리스 실측 11-29)


def _list_code(a: "_Asm", P: str, lay: dict, ptr: str, cnt: str, npg: str, entry: str, kind: str) -> None:
    """목록 창 처리(워프·아이템 공용) — **한 줄씩 스크롤**(마스터 11-29). 창은 7줄 하나뿐이고 라벨 표를 램(`LIST_RAM_TBL`)에 두어
    맨 윗줄 번호 `REGION`(=top) 에서 7줄 라벨을 다시 채운다. 커서 줄 `CURSOR3`(0~6). 끝 줄에서 ↑↓ 를 처리기가 받아 한 줄씩 밀고(끝에서 돌아 이어짐), 좌우 = 7줄씩.
    kind = "warp"(확인 → 창을 닫고 문 이동) · "item"(확인 → 아이템 하나 주고 창은 그대로)."""
    def L(n: str) -> str:
        return P + n

    n_all = lay[kind + "_n"]
    mx = n_all - WARP_ROWS  # top 의 최댓값
    a.lab(entry)
    a.e("13fc0001" + f"{EDGE_FLAG:08x}")  # move.b #1,FLAG — 끝 줄에서 위·아래를 돌려받는다
    a.e("4239" + f"{REGION:08x}")  # clr.b top
    a.e("4239" + f"{CURSOR3:08x}")  # clr.b 줄
    a.lab(L("p"))
    a.e("41f9" + f"{lay[kind + '_tbl']:08x}")  # lea 라벨 표(원본),a0
    a.e("43f9" + f"{LIST_RAM_TBL:08x}")  # lea 램 표,a1
    a.e("303c" + f"{lay['tbl_len'] - 1:04x}")  # move.w #길이-1,d0
    a.lab(L("pl"))
    a.e("12d8")  # move.b (a0)+,(a1)+
    a.dbra(L("pl"), 0)
    a.e("7000")  # moveq #0,d0
    a.e("1039" + f"{REGION:08x}")  # move.b top,d0
    a.e("45f9" + f"{lay[kind + '_lab']:08x}")  # lea 라벨 글 전체,a2
    a.bw("61", "lfill")
    a.e("41f9" + f"{lay[kind + '_def']:08x}")  # lea 창 정의,a0
    a.e("323c" + f"{TOWN_DEF_LEN:04x}")
    a.bw("61", "cp")
    a.e("23fc" + f"{LIST_RAM_TBL:08x}" + f"{RAMDEF + 0x30:08x}")  # move.l #램 표,RAMDEF+0x30 — 정의의 라벨 표 포인터
    a.lab(L("p2"))  # 창을 닫지 않고 다시 그린다(커서 줄만 바뀐 경우)
    a.bw("61", "dw")
    a.e("363900fffea0")  # move.w $FFFEA0.l,d3 — 창 상태의 누른 키 워드
    a.e("0c0000ff")  # cmpi.b #$ff,d0 (취소)
    a.bw("67", L("can"))
    a.e("08030000")  # btst #0,d3 (위 — 끝 줄에서만 온다)
    a.bw("66", L("ue"))
    a.e("08030001")  # btst #1,d3 (아래 — 끝 줄에서만 온다)
    a.bw("66", L("dn"))
    a.e("08030002")  # btst #2,d3 (왼쪽) — 7줄 앞으로
    a.bw("66", L("lf"))
    a.e("08030003")  # btst #3,d3 (오른쪽) — 7줄 뒤로
    a.bw("66", L("rt"))
    if kind == "warp":
        a.bw("61", "cl")  # 확인 — 창을 닫고 d0 = 고른 줄
    a.e("7200")  # moveq #0,d1
    a.e("1239" + f"{REGION:08x}")  # move.b top,d1
    a.e("0280000000ff")  # andi.l #$ff,d0
    a.e("d081")  # add.l d1,d0 — 고른 번호 = top + 줄
    if kind == "warp":
        a.bw("60", "wrec")
    else:
        a.bw("61", "giveitem")
        a.bw("60", L("p2"))
    a.lab(L("can"))
    a.bw("61", "cl")
    a.bw("60", "wback")
    a.lab(L("ue"))  # 위 끝 줄에서 ↑ — 한 줄 위로(맨 위면 맨 아래로)
    a.bw("61", "snd")
    a.bw("61", "wrel")
    a.e("7000")
    a.e("1039" + f"{REGION:08x}")
    a.bw("67", L("uwr"))
    a.e("5300")  # subq.b #1,d0
    a.e("13c0" + f"{REGION:08x}")
    a.bw("60", L("p"))
    a.lab(L("uwr"))  # 맨 위 — 원판 목록처럼 끝에서 멈춘다(마스터 11-30 「루프는 막고 스크롤·페이징만」)
    a.bw("60", L("p"))
    a.lab(L("dn"))  # 아래 끝 줄에서 ↓ — 한 줄 아래로(맨 아래면 맨 위로)
    a.bw("61", "snd")
    a.bw("61", "wrel")
    a.e("7000")
    a.e("1039" + f"{REGION:08x}")
    a.e("0c00" + f"{mx:04x}")  # cmpi.b #최댓값,d0
    a.bw("64", L("dwr"))  # bcc
    a.e("5200")  # addq.b #1,d0
    a.e("13c0" + f"{REGION:08x}")
    a.bw("60", L("p"))
    a.lab(L("dwr"))  # 맨 아래 — 멈춘다
    a.bw("60", L("p"))
    a.lab(L("lf"))  # ← 7줄 앞(맨 위면 맨 아래 쪽으로)
    a.bw("61", "snd")
    a.bw("61", "wrel")
    a.e("7000")
    a.e("1039" + f"{REGION:08x}")
    a.bw("67", L("lfl"))
    a.e("0c000007")  # cmpi.b #7,d0
    a.bw("65", L("lf0"))  # bcs
    a.e("04000007")  # subi.b #7,d0
    a.bw("60", L("lfs"))
    a.lab(L("lf0"))
    a.e("7000")
    a.bw("60", L("lfs"))
    a.lab(L("lfl"))  # 첫 쪽 — 멈춘다
    a.bw("60", L("p"))
    a.lab(L("lfs"))
    a.e("13c0" + f"{REGION:08x}")
    a.e("4239" + f"{CURSOR3:08x}")
    a.bw("60", L("p"))
    a.lab(L("rt"))  # → 7줄 뒤(끝이면 맨 위로)
    a.bw("61", "snd")
    a.bw("61", "wrel")
    a.e("7000")
    a.e("1039" + f"{REGION:08x}")
    a.e("0c00" + f"{mx:04x}")
    a.bw("67", L("rtw"))  # 이미 끝이면 처음으로
    a.e("0600" + "0007")  # addi.b #7,d0
    a.e("0c00" + f"{mx:04x}")
    a.bw("63", L("rts"))  # bls
    a.e("103c" + f"{mx:04x}")
    a.bw("60", L("rts"))
    a.lab(L("rtw"))  # 마지막 쪽 — 멈춘다
    a.bw("60", L("p"))
    a.lab(L("rts"))
    a.e("13c0" + f"{REGION:08x}")
    a.e("4239" + f"{CURSOR3:08x}")
    a.bw("60", L("p"))


def _handler(lay: dict) -> tuple[bytes, dict]:
    """처리기 셋(상태 15 디버그 · 16 구역 · 17 마을)과 전투 스텁. lay = 주소 모음. 돌려주는 값 = (코드, 라벨 위치)."""
    a = _Asm()
    R = f"{RAMDEF:08x}"

    # --- 공용 부품 ---
    a.lab("lfill")  # d0.w = top, a2 = 라벨 글 전체(항목당 20B) → 램 표의 7줄 라벨을 채운다
    a.e("48e770f0")  # movem.l d1-d3/a0-a3,-(a7)
    a.e("3200")  # move.w d0,d1
    a.e("c2fc0014")  # mulu #20,d1
    a.e("d5c1")  # adda.l d1,a2
    a.e("47f9" + f"{lay['offtab']:08x}")  # lea 줄별 램 표 자리,a3
    a.e("7406")  # moveq #6,d2
    a.lab("lfl1")
    a.e("321b")  # move.w (a3)+,d1
    a.e("43f9" + f"{LIST_RAM_TBL:08x}")  # lea 램 표,a1
    a.e("d2c1")  # adda.w d1,a1
    a.e("7604")  # moveq #4,d3
    a.lab("lfl2")
    a.e("22da")  # move.l (a2)+,(a1)+
    a.dbra("lfl2", 3)
    a.dbra("lfl1", 2)
    a.e("4cdf0f0e")  # movem.l (a7)+,d1-d3/a0-a3
    a.e("4e75")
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
    a.bs("67", "exp")
    a.e("0c000004")
    a.bs("67", "money")
    a.e("0c000005")
    a.bw("67", "r2")  # 줄 5 = 워프, 줄 6 = 아이템(마스터 11-28 「워프 아이템 순서」)
    a.e("0c000006")
    a.bw("67", "r3")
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
    a.bw("61", "hudref")  # HUD(파티·소지금) 바로 다시 그리기
    a.bw("60", "stay")
    a.lab("exp")  # 경험치 증가 — 파티 4칸 전부 「경험치가 닿은 레벨의 다음 레벨」 총량으로(누적, 99 상한). 레벨 판정 `$46EC`(경험치 → 레벨, a2 = 칸) · 필요량 `$4734`(레벨 → 다음 레벨 총량). 전투 정산(`0x4152` 루프)이 레벨이 경험치에 닿을 때까지 되풀이해 쌓인 만큼 한 번에 오른다(마스터 12-02)
    a.e("41f9" + f"{PARTY:08x}")  # lea PARTY,a0
    a.e("7403")  # moveq #3,d2
    a.lab("eloop")
    a.e("7000")  # moveq #0,d0
    a.e("10280003")  # move.b 3(a0),d0 — 레벨
    a.bs("67", "enext")  # 빈 칸
    a.e("48e760a0")  # movem.l d1-d2/a0/a2,-(a7)
    a.e("2200")  # move.l d0,d1 — 지금 레벨
    a.e("2448")  # movea.l a0,a2
    a.e("4eb9000046ec")  # jsr $46EC.l → d0 = 경험치로 본 레벨
    a.e("b280")  # cmp.l d0,d1
    a.bs("63", "emx")  # bls
    a.e("2001")  # move.l d1,d0
    a.lab("emx")
    a.e("b0bc00000063")  # cmp.l #99,d0
    a.bs("65", "elo")  # bcs — 99 미만만
    a.e("7000")  # moveq #0,d0 — 상한: 그대로
    a.bs("60", "est")
    a.lab("elo")
    a.e("4eb900004734")  # jsr $4734.l
    a.lab("est")
    a.e("4cdf0506")  # movem.l (a7)+,d1-d2/a0/a2
    a.e("2228000c")  # move.l $c(a0),d1
    a.e("b280")  # cmp.l d0,d1
    a.bs("64", "enext")  # bcc — 이미 이상이면 그대로
    a.e("2140000c")  # move.l d0,$c(a0)
    a.lab("enext")
    a.e("d1fc00000040")  # adda.l #$40,a0
    a.dbra("eloop", 2)
    a.bw("61", "hudref")
    a.bw("60", "stay")  # (확인음은 안 낸다 — $FF2024 는 메뉴에선 상태 스택 첫 칸이다)
    _list_code(a, "w", lay, "ptr_tbl", "cnt_tbl", "npages", "r2", "warp")  # 워프 — 장소 한 줄 목록(워프의 날개처럼). 메뉴 상태 스택이 3칸뿐이라 상태를 더 쌓지 않고 이 처리기 안에서 다 한다
    _list_code(a, "i", lay, "iptr_tbl", "icnt_tbl", "inpages", "r3", "item")  # 아이템 — 이름 목록에서 고르면 파티 첫 칸 빈 소지품에 하나
    a.lab("giveitem")  # d0 = 목록 번호(0 부터, 아이템 번호 − 1) → 가방(`$FF1B10` 28칸, 0 = 빈 칸 — MD I 과 같은 칸, 돈 `$FF1B2C` 바로 앞)의 빈 칸에 넣는다(꽉 찼으면 마지막 칸을 덮는다)
    # 🔴 예전엔 파티 첫 칸 레코드 +0x1E 의 「소지품 6칸(0xEF = 빈 칸)」에 넣었는데 그 칸은 **주문 슬롯**(+0x1D 부터 7칸 — 주문 얻기 코드 `0x45C6`·`0xA1C2` 가 쓰는 칸)이라 고른 아이템이 주문으로 들어갔다(마스터 11-29 「아이템 선택해도 소지아이템에 추가되지 않고 주문이 추가돼」).
    # d0 = 줄 번호 → 이름표 번호(`iid_tbl`) → 원판 변환(`0x6F78`)으로 지급 번호 — 원판은 번호 ≥ 100 을 이름표 −22 로 읽는다(`0x6F5E`)
    a.e("48e70040")  # movem.l a1,-(a7)
    a.e("43f9" + f"{lay['iid_tbl']:08x}")  # lea iid_tbl,a1
    a.e("0280000000ff")  # andi.l #$ff,d0
    a.e("10310000")  # move.b (a1,d0.w),d0
    a.e("4eb900006f78")  # jsr $6F78.l
    a.e("4cdf0200")  # movem.l (a7)+,a1
    a.e("41f9" + f"{BAG:08x}")  # lea BAG,a0
    a.e("741b")  # moveq #27,d2
    a.lab("gl")
    a.e("4a18")  # tst.b (a0)+
    a.bs("67", "gf")
    a.dbra("gl", 2)
    a.lab("gf")
    a.e("1140ffff")  # move.b d0,-1(a0) — 빈 칸(꽉 찼으면 마지막 칸)
    a.e("4e75")
    a.lab("snd")
    a.e("48e77000")  # movem.l d1-d3,-(a7)
    a.e("143c0001")  # move.b #1,d2
    a.e("7600")  # moveq #0,d3
    a.e("163c0005")  # move.b #5,d3 — 5 = 원판 커서 이동음(`0x283BE`), 4 는 「불가능」 소리(`0x285A4`)였다(마스터 11-28)
    a.e("4eb900007116")  # jsr $7116.l
    a.e("4cdf000e")  # movem.l (a7)+,d1-d3
    a.e("4e75")
    a.lab("wrel")  # 방향 입력이 3번 연속 비면 돌아온다 · 계속 눌려 있어도 12번(≈0.2초)이면 돌아온다(키 반복은 `jsr $C06` 안의 원판 반복이 한다 — 예전엔 6번 연속 비길 때까지 붙들려 꾹 눌러도 한 칸씩만 가고 반응이 굼떴다)
    a.e("48e77040")  # movem.l d1-d3/a1,-(a7)
    a.e("7402")  # moveq #2,d2
    a.e("760b")  # moveq #11,d3
    a.lab("wr1")
    a.e("43f900ff004c")  # lea $FF004C.l,a1
    a.e("4eb900000c06")  # jsr $C06.l
    a.e("0240000f")  # andi.w #$f,d0
    a.bs("67", "wr2")
    a.e("7402")  # 눌려 있다 — 빈 횟수 다시 셈
    a.bs("60", "wr3")
    a.lab("wr2")
    a.dbra("wr3", 2)  # 빈 채로 3번이면 끝
    a.bs("60", "wrx")
    a.lab("wr3")
    a.dbra("wr1", 3)  # 시간 상한
    a.lab("wrx")
    a.e("4cdf020e")  # movem.l (a7)+,d1-d3/a1
    a.e("4e75")
    a.lab("wrec")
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
    a.e("4239" + f"{EDGE_FLAG:08x}")  # clr.b FLAG — 목록 창 표지 끄기
    a.e("4eb90002e93e")
    a.e("4eb90002daf6")
    a.e("4e75")

    # 고속 이동 스텁(0x188A6 머리 대신) — 켜져 있으면 방향키만 눌러도 `$FF00E2`=1(C 불필요), 꺼져 있으면 원판 흐름
    if len(a.out) & 1:
        a.e("00")
    a.lab("spdstub")
    # (전투없음은 몬스터를 지우지 않는다 — 접촉 전투 진입만 무시한다, 마스터 11-29. 옛 심볼 지우기 `purge` 는 걷어냈다)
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
    # 전투 진입 무시 스텁(0x6734 머리 대신) — 디버그 레벨 켜짐 + 전투없음 켜짐이면 d7 = 0xFF(몬스터 접촉 — 월드맵·동굴·던전 몬스터가 스크립트(복귀 0x674)로 와도 같다)인 전투만 안 건다. 보스·스토리는 d7 이 조우 번호라 그대로 통과.
    # 접촉 경로 `0x10C8` 은 부르기 **전에** `$FF1852 |= 0x40` 을 세워 두므로(복귀 0x10E0) 그 비트를 지운다(MD I 와 같은 구멍 — 11-29 emucap).
    if len(a.out) & 1:
        a.e("00")
    a.lab("btlstub")
    # (LEVEL 은 보지 않는다 — LEVEL=0x62 는 「벽통과」 토글이라 전투없음만 켠 때도 듣게 한다. 11-29 emucap: 벽통과 끔 + 전투없음 켬인데 전투가 걸렸다)
    a.e("4a39" + f"{IGN:08x}")  # tst.b IGN
    a.bs("67", "bn")
    # 몬스터 접촉 전투만 막는다 — d7 = 조우 번호(0 = 스크립트 보스: 고드윈 II). 월드맵 슬라임은 0xFF, 던전 몬스터는 그 맵의 조우 번호(곶 계열 0x13 · 네사의 변토 0x11 …) — 0 이 아니면 막는다.
    # (처음엔 접촉 물체 종류로 가렸다 — 네사의 변토 몬스터가 종류 0x3c·0x3e 로 고드윈 II·말 거는 사람과 겹쳐 마스터 a7576ce9 에서 전투가 났다. 종류는 믿을 수 없고 d7 가 갈랐다, 11-29 임시 기록 롬 실측.)
    a.e("4a07")  # tst.b d7
    a.bs("67", "bn")
    a.e("0c97" + f"{0x10E0:08x}")  # cmpi.l #$10E0,(a7)
    a.bs("66", "bi2")
    a.e("0279ffbf00ff1852")  # andi.w #$FFBF,$FF1852.l
    a.lab("bi2")
    a.e("023c00fe")  # andi.b #$fe,ccr
    a.e("4e75")
    a.lab("bn")
    a.e(BATTLE_HEAD.hex())  # move.l a1,$FF3474.l
    a.e("4ef9" + f"{BATTLE_START + 6:08x}")
    # 카메라 추적 스텁 — 고속이 켜졌으면 d4 = |목표−현재|(x) · d5 = |목표−현재|(y)(호출한 쪽이 d0·d1 = 목표, d2·d3 = 현재로 둔다), 아니면 원 명령
    if len(a.out) & 1:
        a.e("00")
    a.lab("camstub")
    a.e(f"0c390062{LEVEL:08x}")  # cmpi.b #$62,LEVEL
    a.bs("66", "corig")
    a.e("4a39" + f"{SPD:08x}")  # tst.b SPD
    a.bs("67", "corig")
    a.e("38009842" + "6a024444")  # move.w d0,d4 / sub.w d2,d4 / bpl.s / neg.w d4
    a.e("3a019a43" + "6a024445")  # move.w d1,d5 / sub.w d3,d5 / bpl.s / neg.w d5
    a.e("4e75")
    a.lab("corig")
    a.e(CAM_ORIG.hex())
    a.e("4ef9" + f"{CAM_RESUME:08x}")
    # 걷기 그림 넘김 스텁 — 고속 중 네 걸음에 한 번만 넘긴다(옛 타일 패턴 DMA 건너뛰기는 걷어냈다)
    if len(a.out) & 1:
        a.e("00")
    a.lab("patstub")
    a.e(f"0c390062{LEVEL:08x}")  # cmpi.b #$62,LEVEL
    a.bs("66", "porig")
    a.e("4a39" + f"{SPD:08x}")  # tst.b SPD
    a.bs("67", "porig")
    a.e("5239" + f"{PAT_TOG:08x}")  # addq.b #1,TOG
    a.e("02390003" + f"{PAT_TOG:08x}")  # andi.b #3,TOG
    a.bs("66", "pskip")
    a.lab("porig")
    a.e(PAT_ORIG.hex())
    a.e("4ef9" + f"{PAT_RESUME:08x}")
    a.lab("pskip")
    a.e("4e75")
    # 주문서 「어디에 익힐까요」 취소(마스터 11-30 「레스의 책 등 주문을 익히고 취소키를 눌러도 아이템 목록으로 못 돌아가고 「누가 익힐까요」가 떴다 사라지고 「어디에 익힐까요」가 다시 뜬다」) — 원판 흐름:
    # 「누가」(`0x300DE`: 파티 활동 인원 < 2 이면 선택창 없이 첫 사람을 바로 고른다) → 「어디에」 → 취소하면 「누가」로 되돌아가는데 혼자일 때는 「누가」가 자동 통과라 같은 자리로 되돌아온다(빠져나갈 길이 없다).
    # 「어디에」 취소 때 파티 활동 인원이 2 미만이면 「누가」를 건너뛰고 바로 끝낸다(`0x31F40`). 둘 이상이면 원판대로 「누가」 선택창(거기서 취소하면 끝난다).
    if len(a.out) & 1:
        a.e("00")
    a.lab("bkstub")
    a.e("4eb90002e93e")  # jsr $2E93E.l — 원래(pc 상대) 호출
    a.e("46df")  # move.w (a7)+,sr
    a.bs("64", "bkcont")  # bcc → 취소 아님
    a.e("45f900ff1dbc")  # lea $FF1DBC.l,a2
    a.e("7000")  # moveq #0,d0
    a.e("7e03")  # moveq #3,d7
    a.lab("bkl")
    a.e("082a00070000")  # btst.b #7,0(a2)
    a.bs("66", "bks")
    a.e("5280")  # addq.l #1,d0
    a.lab("bks")
    a.e("d5fc00000040")  # adda.l #$40,a2
    a.dbra("bkl", 7)
    a.e("0c8000000002")  # cmpi.l #2,d0
    a.bs("64", "bkgo")  # bcc → 둘 이상: 원판대로
    a.e("13fc0001" + f"{BKFLAG:08x}")  # move.b #1,BKFLAG — 다음 「누가」를 취소로 돌려준다(원판 「누가」 취소와 똑같은 끝 길)
    a.lab("bkgo")
    a.e("4ef900031e44")  # jmp $31E44.l — 「누가」로
    a.lab("bkcont")
    a.e("4ef900031ea4")  # jmp $31EA4.l — 취소 아님: 원래 다음 명령
    if len(a.out) & 1:
        a.e("00")
    a.lab("bkwho")  # 0x31E5C 의 `jsr $300DE` 대신 — BKFLAG 가 서 있으면 선택창 없이 취소(캐리)로 돌려준다
    a.e("4a39" + f"{BKFLAG:08x}")  # tst.b BKFLAG
    a.bs("67", "bkw1")
    a.e("4239" + f"{BKFLAG:08x}")  # clr.b BKFLAG
    a.e("4eb9000300de")  # jsr $300DE.l — 한 명이면 자동 선택(a2 · `$FF1AE2` 를 제대로 채운다)
    a.e("003c0001")  # ori.b #1,ccr — 그리고 취소로 돌려준다
    a.e("4e75")  # rts
    a.lab("bkw1")
    a.e("4ef9000300de")  # jmp $300DE.l — 원래 「누가」 선택
    # 던전·필드 고속 두 걸음 + 카메라 따라붙기(마스터 11-30 「고속이동 때 카메라가 주인공을 따라오게」) — 던전은 메인 루프 한 바퀴의 연산이 걸음 지연보다 길어 지연을 1 로 줄여도 안 빨라진다.
    # 걸음 증분(d3·d4)을 2배로 하면 1칸 폭 복도 모서리에서 충돌·미끄러짐 보정이 안 맞아 멈추므로(MD I 헤드리스 실측) **걸음 함수(`0x1B1E6`)를 한 바퀴에 두 번** 부른다.
    # 걸음 둘이 줄 불러오기(한 바퀴 한 줄)를 건너뛰면 가로 줄무늬(11-30 캡처) → 걸음 → 카메라 → 프레임 꼬리(`0x1E268~0x1E44C` — 줄 불러오기·스크롤 그림자·현재값 맞춤, 스프라이트는 건너뜀) → 걸음 순서로
    # 8px 마다 한 줄씩 올린다. 꼬리는 프레임 루프 머리(`0x1E18C`)가 푸시한 `$FF017A` 를 끝에서 빼고 rts 하므로 [복귀 주소][$FF017A] 순서로 쌓아 jmp 한다. 고속 켬 · 월드맵 아님 · 맵 전환·메뉴·전투 아님일 때만.
    if len(a.out) & 1:
        a.e("00")
    a.lab("twostub")
    a.e(TWO_OLD.hex())  # jsr $1B1E6.l — 원래 걸음
    a.e(f"0c390062{LEVEL:08x}")  # cmpi.b #$62,LEVEL
    a.bs("66", "twn")
    a.e("4a39" + f"{SPD:08x}")  # tst.b SPD
    a.bs("67", "twn")
    a.e(f"0c7900{WORLD_SCENE:02x}00ff343c")  # cmpi.w #$2E,$FF343C — 월드맵
    a.bs("67", "twn")
    a.e("0c3900fd00ff343a")  # cmpi.b #$fd,$FF343A — 맵 전환 중
    a.bs("67", "twn")
    a.e("0c79000000ff1852")  # cmpi.w #0,$FF1852 — 전투·메뉴·이벤트 중이면 한 번만
    a.bs("66", "twn")
    a.e("48e7fffe")  # movem.l d0-d7/a0-a6,-(a7)
    a.e("4ab900ff206a")  # tst.l $FF206A.l — 이벤트 이동 스크립트 실행기(`0x1BC4`, MD I `0x19EE` 와 같은 꼴)가 도는 중이면 방향키를 눌러도 두 걸음 제외(마스터 11-30 「전기종 이벤트로 이동할땐 고속 적용 안되게」)
    a.bs("66", "twr")
    a.e("303900ff1854")  # move.w $FF1854.l,d0 — 패드 방향키(11-30 밤 마스터 「md2도 자동이동 이벤트일때 고속켜져있으면 동선이 꼬이네」): 자동 걸음은 `$FF1852`=0 인데 패드가 0 이라 방향키 걸음만 두 걸음으로 거른다
    a.e("0240000f")  # andi.w #$f,d0
    a.bs("67", "twr")  # 방향키 없음 = 자동 걸음 → 한 번만
    a.e("4eb9" + f"{CAML_FN:08x}")  # jsr $1BCF2.l — 첫 걸음 몫 카메라
    a.e("487a000e2f3900ff017a4ef9" + f"{TAIL_FN:08x}")  # pea ret(pc) / move.l $FF017A,-(a7) / jmp $1E268 — 프레임 꼬리
    a.e(TWO_OLD.hex())  # jsr $1B1E6.l — 둘째 걸음
    a.lab("twr")
    a.e("4cdf7fff")  # movem.l (a7)+,d0-d7/a0-a6
    a.lab("twn")
    a.e("4e75")
    # 벽 통과 스텁(`0x1B3DA`~ 14B 대신) — 디버그 벽통과가 켜진 채(앞에서 LEVEL=0x62 확인) 이벤트 이동 스크립트(`$FF206A`≠0)가 도는 중이면 원판 검사(C 키)로 간다(마스터 12-03)
    if len(a.out) & 1:
        a.e("00")
    a.lab("wallstub")
    a.e("3e3900ff1854")  # move.w $FF1854,d7
    a.e("4ab900ff206a")  # tst.l $FF206A.l
    a.bs("66", "wchk")
    a.e("4ef90001b3f8")  # jmp $1B3F8 — 막힘 검사 건너뜀(벽 통과)
    a.lab("wchk")
    a.e("08070005")  # btst #5,d7
    a.bs("67", "wno")
    a.e("4ef90001b3f8")  # jmp $1B3F8 (C 를 눌렀다)
    a.lab("wno")
    a.e("4ef90001b3e8")  # jmp $1B3E8 — 원판 다음 명령
    # 목록 창 끝 줄 스텁 — d0 = 눌린 키, a1 = 창, a2 = 커서 칸
    if len(a.out) & 1:
        a.e("00")
    a.lab("edgestub")
    a.e("3200")  # move.w d0,d1
    a.e("c2690022")  # and.w $22(a1),d1
    a.bs("66", "egoo")
    a.e("4a39" + f"{EDGE_FLAG:08x}")  # tst.b FLAG
    a.bs("67", "enogo")
    a.e("08000000")  # btst #0,d0 (위)
    a.bs("67", "echkd")
    a.e("4a12")  # tst.b (a2) — 맨 윗줄?
    a.bs("67", "egoo")
    a.lab("echkd")
    a.e("08000001")  # btst #1,d0 (아래)
    a.bs("67", "enogo")
    a.e("1429000d")  # move.b $d(a1),d2
    a.e("5302")  # subq.b #1,d2
    a.e("b412")  # cmp.b (a2),d2
    a.bs("67", "egoo")
    a.lab("enogo")
    a.e("4ef9" + f"{EDGE_NOGO:08x}")
    a.lab("egoo")
    a.e("4ef9" + f"{EDGE_BNE:08x}")
    # HUD 다시 그리기 — 파티 창(레벨·HP·MP·남은 경험치 `0x21692`)과 소지금(`0x23414`). 창 시스템 상태 블록(`$FF1FF0` 0x34B)을 스택에 백업했다 돌려놓는다(열려 있는 디버그 창 타일이 안 깨지게, md-ed1 과 같은 방식)
    if len(a.out) & 1:
        a.e("00")
    a.lab("hudref")
    a.e("48e780e0")  # movem.l d0/a0-a2,-(a7)
    a.e("41f900ff1ff0")  # lea $FF1FF0.l,a0
    a.e("9ffc00000034")  # suba.l #$34,a7
    a.e("224f")  # movea.l a7,a1
    a.e("303c0033")  # move.w #$33,d0
    a.lab("hs")
    a.e("12d8")  # move.b (a0)+,(a1)+
    a.dbra("hs", 0)
    a.e("45f900ff1fbc")  # lea $FF1FBC.l,a2 — 필드 HUD 상태
    a.e("157c0000002f")  # move.b #0,$2f(a2)
    a.e("4eb900021692")  # jsr $21692.l — 파티 창
    a.e("4eb900023414")  # jsr $23414.l — 소지금
    a.e("204f")  # movea.l a7,a0
    a.e("43f900ff1ff0")  # lea $FF1FF0.l,a1
    a.e("303c0033")
    a.lab("hr")
    a.e("12d8")
    a.dbra("hr", 0)
    a.e("dffc00000034")  # adda.l #$34,a7
    a.e("4cdf0701")  # movem.l (a7)+,d0/a0-a2
    a.e("4e75")
    return a.finish(0), a.L


def apply(rom, cs) -> int:
    """켜져 있을 때만 쓴다. 쓴 곳 수."""
    if not enabled():
        return 0
    buf = rom.buf
    for at, old in (
        (KITA_LEA, bytes.fromhex("41f90002efb8")),
        (KITA_LEN, bytes.fromhex("203c00000048")),
        (WALL_SITE, WALL_OLD),
        (BATTLE_START, BATTLE_HEAD),
        (SPEED_AT, SPEED_OLD[:6]),
        (CAM_SITE, CAM_ORIG),
        (EDGE_SITE, EDGE_OLD),
        (PAT_SITE, PAT_ORIG),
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
    tables = {"tbl_dbg": make_tbl(LABELS)}
    for k, pg in enumerate(WARP_PAGES[:1]):  # 한 줄 스크롤 — 창 정의·표는 맨 앞 7줄 하나만 두고 램에서 다시 채운다
        tables[f"tbl_town{k}"] = make_tbl({SUBL[i]: n for i, (n, _d, _s) in enumerate(pg)}, True)
    buf_ = bytes(buf)
    # 목록 줄 = 이름표 번호(1~136) 중 원판에 이름이 없는 칸(빈 칸 · 「？？…SIN」 더미 · 「ＭＧ…의 책」 자리표시)을 뺀 것 — 마스터 11-29 「빈칸을 고르면 길모아의 별」.
    # 지급 번호 = 이름표 번호를 원판 변환(`0x6F78`: 번호 ≥ 0x4E 면 +0x16)으로 되돌린 것 — 원판은 아이템 번호 ≥ 100 을 이름표 번호 −22 로 읽는다(`0x6F5E`).
    rows = []
    for i in range(1, ITEM_COUNT + 1):
        nm = buf_[ITEM_TBL + ITEM_STRIDE * i : ITEM_TBL + ITEM_STRIDE * i + 14].strip(b" ")
        if not nm or nm.startswith((b"\x81\x48", b"\x82\x6c")):
            continue
        rows.append(i)
    items = [buf_[ITEM_TBL + ITEM_STRIDE * i : ITEM_TBL + ITEM_STRIDE * i + 14].strip(b" ") for i in rows]
    iidx = bytes(rows)
    for k, pg in enumerate(ITEM_PAGES[:1]):
        tables[f"tbl_item{k}"] = make_tbl({SUBL[i]: items[n] for i, n in enumerate(pg)}, True)
    layout_defs = {"dbg": (7, CURSOR, [9, 0, 4, 16, 14, 13, 18], "tbl_dbg")}
    for k, pg in enumerate(ITEM_PAGES[:1]):
        layout_defs[f"item{k}"] = (len(pg), CURSOR3, [SUBL[i] for i in range(len(pg))], f"tbl_item{k}")
    for k, pg in enumerate(WARP_PAGES[:1]):
        layout_defs[f"town{k}"] = (len(pg), CURSOR3, [SUBL[i] for i in range(len(pg))], f"tbl_town{k}")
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
            h = h[:6] + struct.pack(">H", 0x10 * (WARP_ROWS + 1)) + h[8:]
            h = h[:0x20] + bytes([0, 0x33, 0, 0x3C]) + h[0x24:]  # 위·아래는 원판 창이 직접 옮기고(원판 메뉴와 같은 반응 — 예전엔 처리기가 받아 창을 다시 그려 한 칸에 0.7초씩 걸렸다) · 반환 마스크 = 좌·우·B·C — 좌우는 쪽 넘김을 처리기가 한다
        d = h + _list(lst)
        if name.startswith(("town", "item")):
            d = d + bytes(TOWN_DEF_LEN - len(d))
        blobs[name] = d
        pos[name] = at
        at += (len(d) + 1) & ~1
    ptr_tbl = struct.pack(">I", pos["town0"])
    cnt_tbl = bytes([WARP_ROWS])
    iptr_tbl = struct.pack(">I", pos["item0"])
    icnt_tbl = bytes([WARP_ROWS])
    # 한 줄 스크롤용 — 라벨 글 전체(항목당 두 칸 20B) · 줄별 램 표 자리(52 + 10×라벨 번호)
    ilab = b"".join(_wide_label(cs, items[i]) for i in range(len(items)))
    wlab = b"".join(_wide_label(cs, n) for n, _d, _s in WARP_PLACES)
    offtab = struct.pack(">7H", *[52 + 10 * SUBL[r] for r in range(WARP_ROWS)])
    import dialog
    import warp

    full = []
    for _n, m, src in WARP_PLACES:
        b_, mod_, off = src if src else (*warp.WORLD_MOD, warp.TOWN_RECORDS[m])
        full.append(bytes(dialog.module(b_, mod_).data[off : off + 35]))
    var = [i for i in range(35) if len({f[i] for f in full}) > 1]  # 마을마다 다른 칸만 따로 둔다(공통 틀 + 다른 칸)
    tmpl = bytes(full[0])
    recs = b"".join(bytes(f[i] for i in var) for f in full)
    idx = bytes(var)
    for name, blob in (("ptr", ptr_tbl), ("cnt", cnt_tbl), ("iptr", iptr_tbl), ("icnt", icnt_tbl), ("rec", recs), ("tmpl", tmpl), ("idx", idx), ("ilab", ilab), ("iid", iidx), ("wlab", wlab), ("offtab", offtab)):
        blobs[name] = blob
        pos[name] = at
        at += (len(blob) + 1) & ~1
    lay = {
        "dbg_def": pos["dbg"],
        "dbg_len": len(blobs["dbg"]),
        "ptr_tbl": pos["ptr"],
        "cnt_tbl": pos["cnt"],
        "npages": len(WARP_PAGES),
        "iptr_tbl": pos["iptr"],
        "icnt_tbl": pos["icnt"],
        "inpages": -(-len(items) // WARP_ROWS),
        "iid_tbl": pos["iid"],
        "rec_tbl": pos["rec"],
        "tmpl_tbl": pos["tmpl"],
        "idx_tbl": pos["idx"],
        "nvar": len(var),
        "warp_n": len(WARP_PLACES),
        "item_n": len(items),
        "warp_lab": pos["wlab"],
        "item_lab": pos["ilab"],
        "warp_tbl": pos["tbl_town0"],
        "item_tbl": pos["tbl_item0"],
        "warp_def": pos["town0"],
        "item_def": pos["item0"],
        "tbl_len": len(blobs["tbl_item0"]),
        "offtab": pos["offtab"],
    }
    assert len(blobs["tbl_town0"]) == len(blobs["tbl_item0"]), "라벨 표 길이가 다르다"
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
    rom.write(
        "dbgmenu-cam", CAM_SITE, bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["camstub"]) + b"\x4e\x71"
    )
    if rom.buf[TWO_SITE : TWO_SITE + 6] != TWO_OLD:
        raise SystemExit("[debug-menu] 고속 두 걸음: 0x184C4 걸음 호출 원본이 다르다")
    rom.write("dbgmenu-two", TWO_SITE, bytes.fromhex("4eb9") + struct.pack(">I", code_at + L["twostub"]))
    if rom.buf[BKWHO_SITE : BKWHO_SITE + 6] != BKWHO_OLD:
        raise SystemExit("[debug-menu] 주문서 취소: 0x31E5C 원본이 다르다")
    rom.write("dbgmenu-bkwho", BKWHO_SITE, bytes.fromhex("4eb9") + struct.pack(">I", code_at + L["bkwho"]))
    if rom.buf[BK_SITE : BK_SITE + 8] != BK_OLD:
        raise SystemExit("[debug-menu] 주문서 취소: 0x31E9C 원본이 다르다")
    rom.write("dbgmenu-bk", BK_SITE, bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["bkstub"]) + b"\x4e\x71")
    rom.write("dbgmenu-pat", PAT_SITE, bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["patstub"]) + b"\x4e\x71\x4e\x71")
    rom.write(
        "dbgmenu-edge", EDGE_SITE, bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["edgestub"]) + b"\x4e\x71"
    )
    rom.write("dbgmenu-battle", BATTLE_START, bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["btlstub"]))
    rom.write("dbgmenu-wall", WALL_SITE, bytes.fromhex("4ef9") + struct.pack(">I", code_at + L["wallstub"]) + b"\x4e\x71" * 4)
    return 9
