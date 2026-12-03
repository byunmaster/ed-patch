"""디버그 키 조합 — **제품 롬에 기본으로 들어간다**(마스터 11-27 「제품판으로 디버그할거여」).

    python3 tools/patch_debug_qa.py --apply     # 빌드 체인 끝(check.sh) 에서 제품 이미지에 직접 굽는다

옛 qa-debug 칸(제품 사본 위에 따로 굽던 길 · `ED_DEBUG_QA` · 꼬리표 강제)은 없앴다. 원본이 아니라 **제품 이미지**를 고치므로
제품 롬 sha1 이 이 단계 전과 다르다(래퍼·토글표는 원판 미호출 개발용 구역에만 들어간다 · 이미 들어 있으면 다시 굽지 않는다).

## 어떻게 붙나
- 진입: 게임의 패드 읽기 함수(`ED.BIN 0x060806EC`)를 가리키는 리터럴 풀 참조를 우리 래퍼로 돌린다(조사 훅과 같은 방식 —
  원 명령을 안 건드린다). 래퍼는 원 함수를 먼저 부르고, **원시 패드 워드**(`*0x0609CA1C + 2`, 눌림 = 0)에서
  X·Y·Z 가 **동시에 눌린 순간**(엣지)을 본다. 게임 코드는 X·Y·Z 를 안 읽으므로 평소 입력과 안 겹친다.
- 자리: 원판 **개발용 루틴 구역**(`0x06074BB4~0x06075280`, 아무도 안 부른다 — 뒤쪽 548B 가 이 래퍼, 앞쪽은 기타 메뉴 디버그 창. 셀 뷰어·폰트 테스트는 앞쪽에 그대로 둔다).
- 기능: 아래 `ACTIONS`. 값 자리는 헤드리스 하네스의 전투 전후 RAM diff 로 짚었다(NOTES · devlog 11-18).

ED2 는 X+Y+Z(소지금·경험치) · X+Z+L(속도) · Y+Z+R(벽 뚫기) · X+Z+R(조우 끄기: 접촉 조우 함수 넷 머리 토글 — 스크립트·보스 전투는 안 건너뜀: 장면 코드가 전투 시작 함수 0x0602F118 을 직접 부르고 이 넷은 ED2.BIN 풀에서만 불린다 · 정적 전수 11-27) — 워프 Y+Z+L = 방문 깃발 47개(0x060A0780) 전부 세움 — 목록 짓는 함수 0x0604C6D2.
벽 뚫기(Y+Z+R, 11-27) = 충돌 판정 함수 머리를 `mov #0,r0/rts/nop` 으로 토글(ED1 0x0603DCBC · ED2 0x0602EE1C).
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import common
import sh2

LOAD_BASE = 0x06028000


def _toggle(addr, orig_hex, new_hex):
    """바이트 토글표 — 새 값 = k − 옛 값(k = 옛+새 mod 256, 부호 있는 즉치). 쓸 때마다 옛↔새가 뒤바뀐다."""
    o, n = bytes.fromhex(orig_hex), bytes.fromhex(new_hex)
    assert len(o) == len(n)
    return tuple((addr + i, _s8((o[i] + n[i]) & 0xFF)) for i in range(len(o))), o


def _s8(v):
    return v - 256 if v >= 128 else v


# 벽 뚫기 = 충돌 판정 함수(걷기 함수가 부르고, 0 이 아니면 막힘)의 첫 세 명령을 `mov #0,r0 / rts / nop` 으로 — 11-27 실측:
#   ED1 0x0603DCBC(원 `2fe6 7ff0 6ef3`) 를 바꾸면 벽을 통과(헤드리스 걸음 추적). ED2 는 걷기 함수가 같은 코드라 짝 0x0602EE1C(원 `2f86 2f96 2fa6`).
WALL_NEW = "e000000b0009"
_W1 = _toggle(0x0603DCBC, "2fe67ff06ef3", WALL_NEW)
_W2 = _toggle(0x0602EE1C, "2f862f962fa6", WALL_NEW)
# 11-28: 위 함수는 **물체(NPC·울타리) 충돌**뿐이다. 산·바다·집 벽 같은 **타일 충돌**은 걷기 함수의 타일 속성 조회(인자 127) 결과 `exts.w r0,r10`(0x6A0F)을
#   `mov #0,r10`(0xEA00)으로 바꿔 「막힘 없음」으로 받는다(ED1 0x0602B540 · ED2 0x0604F43E). 파렌 월드맵 산이 안 뚫리는 걸 보고 다시 넣었다(T 없이 물체만 켠 판).
_T1 = _toggle(0x0602B540, "6a0f", "ea00")
_T2 = _toggle(0x0604F43E, "6a0f", "ea00")
# 11-28 핵심(write BP 로 잡음): 타일 함수(`0x0604E904`, ED1 `0x0602A9F4`)는 결과만 주는 게 아니라 인자로 받은 이동량(dx·dy 포인터)을 벽에 막히면 0 으로 깎는다
#   — 결과 r10=0(T) 만으로는 안 풀린다. 그래서 호출 풀을 맵 가장자리만 막는 감싸개(debug_window `dbg_wall`)로 바꾼다(`wall_pool`) — 호출을 통째로 nop 하면
#   맵 밖으로 나간다(ED1 크루즈마을 좌표 음수, 11-28 실측).

# ED2 조우 끄기(11-27) — 접촉 조우를 시작하는 함수 넷(`0x060667EC`·`0x06067AEC`·`0x0606878C`·`0x06069228`: 전투 시작 함수 0x0602F118 을 부르고 뒤처리까지 한다)의
#   머리 4B 를 `rts / nop` 으로 토글. 헤드리스: 켬 = 60걸음에도 접촉 전투 없음(필드 그대로), 끔 = 10걸음에 전투. 스크립트 전투는 이 넷을 안 거친다(ED2SCN* 14개 파일이 0x0602F118 을 직접 부르고 넷의 주소는 어느 장면 파일에도 없다 — 11-27 정적 전수).
# 11-28 고침: 머리를 통째로 막으면 닿은 개체가 안 지워지고 접촉 판정이 남아 프리징(마스터 실화면). 머리는 두고 ① 전투 대기 표지 `mov #1,r1`(+0xB)→`mov #0,r1`
#   ② 전투 시작 `jsr @r0`(+0x1E) → nop ③ 뒤처리 `jsr @r0`(+0x2E) → nop — 닿으면 개체 표(0x0609E410)에서 그 몬스터만 지워지고 전투는 안 난다. 첫 사이트 = +0xB(상태 판별용).
def _enc2(a):
    sites = (
        (a + 0xB, 1),  # 01 ↔ 00
        (a + 0x1E, 0x40),  # 400b ↔ 0009 (jsr @r0 → nop)
        (a + 0x1F, 0x14),
        (a + 0x2E, 0x40),
        (a + 0x2F, 0x14),
        (a + 0x1A, 0x02),  # 닿은 개체 지우기 `mov.b r1,@(r0,r2)`(0214) ↔ nop(0009) — 몬스터는 원판대로 남는다(마스터 11-29 새 방침)
        (a + 0x1B, 0x1D),
    )
    return sites, bytes([1])


_ED1_ENC = [_enc2(0x06083724)]  # ED1 접촉 조우 시작 함수 — ED2 넷 중 하나와 같은 꼴(11-28: 접촉 디스패치 jsr 를 nop 하면 ED1 은 프리징)
_ED2_ENC = [_enc2(a) for a in (0x060667EC, 0x06067AEC, 0x0606878C, 0x06069228)]

CONF = {
    "/ED.BIN": dict(
        combos=("gold", "warp", "speed", "enc", "wall"),
        wall_sites=(),
        speed_pool=(0x0602DA70, 0x0602B430),  # 필드 상태 0 처리기가 걷기 함수를 부르는 풀 — 고속이동은 상수 대신 이 풀을 감싸개(dbg_walk)로 바꿔 입력 이동에만 한 걸음 더(11-30)
        wall_pool=(0x0602B6B4, 0x0602A9F4),  # 걷기 함수가 부르는 타일 충돌 해소기 포인터(풀) — 켜면 감싸개(dbg_wall)로 바꾼다
        wall_orig=bytes.fromhex("F4"),
        obj_pool=(0x0602B6AC, 0x0603DCBC),
        # 조우 끄기 = 접촉 조우 시작 함수 0x06083724(ED2 넷 중 하나와 같은 꼴, _ED1_ENC) — 11-28: 디스패치 jsr 를 nop 하면 닿은 몬스터가 남아 프리징(마스터 실화면·ED1 emucap 재현)
        #   전투 시작 함수를 막는 것과 달리 전투 뒤 처리가 안 깨진다(11-21 emucap 쓰기 BP 로 호출 스택 확인 · 헤드리스 39걸음 무조우)
        enc_sites=_ED1_ENC[0][0],
        enc_orig=((_ED1_ENC[0][0][0][0], _ED1_ENC[0][1]),),
        pad_fn=0x060806EC,  # 패드 읽기 — 이 주소를 담은 풀 참조를 래퍼로 돌린다
        pad_sig="2fe6e7002472d33062326120601c88028d026ef3a04fe000",
        dead=(0x06074B90, 0x06075280),
        region=(
            0x0607505C,
            0x06075280,
        ),  # 미호출 개발용 루틴 구역의 **뒤쪽** 548B(앞쪽 0x06074BB4~0x0607505C 는 기타 메뉴 디버그 창 몫 — patch_debug_menu.py) — 사전조건: 원본 바이트 그대로
        padptr=0x0609CA1C,  # *ptr = 패드 구조 (+0 종류 2 = 디지털, +2 워드 = 원시 버튼 · 눌림 0)
        gold=0x060AC364,  # 소지금 (BE dword) — 실측 11-18
        party=(
            0x060B8820,
            0x060B8CA0,
        ),  # 세리오스 레코드 사본 (108B 칸 × 4 · +0x1C = 누적 EP · u16@+2 = 레벨)
        add_exp=1000,
        add_gold=10000,
        bag=0x060BC490,  # 소지품 = 아이템 번호 바이트 배열(0 = 빈 칸) — 파티원 사본 둘은 따로. 번호 = 이름표 0x060BE470+32×번호
        warp_flags=0x060BF31F,  # 방문 깃발 바이트 50개(+1.. = 장소 번호 0~47, 1 = 가 봄). 워프 목록 짓는 함수 0x0603EFCC 가 읽는다
        # 걷기 한 걸음 = 방향 키에서 ±8 을 정하는 `mov #±8,r1`(0xE1xx) 명령의 즉치 바이트(함수 0x0602B430 · 8 = 한 칸의 1/?)
        #   — 8 ↔ 16 을 서로 뒤집는다(새 값 = ±24 − 옛 값). 0x0602B4AC 의 `mov #8` 은 마스크라 건드리지 않는다.
        speed_sites=tuple(
            (0x0602B000 + a + 1, k)
            for a, k in (
                (0x456, -24),
                (0x464, 24),
                (0x46A, -24),
                (0x474, -24),
                (0x482, 24),
                (0x4AE, -24),
                (0x4BC, 24),
                (0x4CC, -24),
                (0x4DA, 24),
            )
        )
        + tuple(  # 카메라(스크롤) 추적 ±8 → ±16 — 주인공이 2배로 가면 화면도 같이(마스터 11-28 「이동속도에 맞춰 화면도」)
            (a + 1, k)
            for a, k in (
                (0x0602B5EC, -24),
                (0x0602B60A, 24),
                (0x0602B630, -24),
                (0x0602B656, 24),
                (0x0602B676, -24),
                (0x0602B6E4, 24),
                (0x0602B72A, -24),
                (0x0602B758, 24),
            )
        ),
        bag_items=(
            78,
            76,
            64,
            65,
            72,
            85,
            82,
            69,
            99,
            102,
            67,
            66,
            98,
            106,
            107,
            113,
            48,
            62,
            114,
            115,
        ),
    ),
    "/ED2.BIN": dict(
        combos=("gold", "warp", "speed", "wall", "enc"),
        # 워프 방문 깃발 = 목록 짓는 함수 0x0604C6D2~0x0604C70E 가 읽는 바이트 47개(장소 0~46, 1 = 가 봄) — 11-27 쓰기 BP 로 `-1` 채움 루프(0x60A0AA0)를 잡아 추적
        warp_flags=0x060A0780,
        warp_n=47,
        enc_sites=tuple(x for t in _ED2_ENC for x in t[0]),
        enc_orig=tuple((t[0][0][0], t[1]) for t in _ED2_ENC),
        wall_sites=(),
        speed_pool=(0x06051780, 0x0604F340),
        wall_pool=(0x0604F5B8, 0x0604E904),
        wall_orig=bytes.fromhex("04"),
        obj_pool=(0x0604F5B0, 0x0602EE1C),
        pad_fn=0x06064008,  # 바이트가 ED1 과 똑같다(같은 시그니처)
        pad_sig="2fe6e7002472d33062326120601c88028d026ef3a04fe000",
        region=(
            0x06063C18,
            0x06063FFC,
        ),  # 미호출 개발용 루틴 구역(996B) — 구역 안을 가리키는 풀은 구역 자신뿐
        padptr=0x06082718,  # *ptr = 패드 구조 0x06082954 (`0200ffbf…` — X 누름 실측 11-19, ED1 과 같은 거리 0x23C)
        gold=0x06091938,  # 소지금 (BE dword) — 전투 승리 0 → 10000 · HUD 10000 실측 11-19
        party=(
            0x0609E210,
            0x0609E690,
        ),  # 파티 레코드(+0x1C = 누적 EP · 살아 있는 쪽은 0x0609E690 — 전투 뒤 +10000 실측)
        add_exp=1000,
        add_gold=10000,
        bag=0x0609ECF0,  # 소지품 = 번호 바이트 20칸(전투 드롭 +0x45 이 `32 32` 뒤에 붙는 것으로 짚음 11-19, 정적 대조 0x060322D8↔ED1 0x06049348)
        bag_items=tuple(range(1, 21)),  # ED2 번호표는 미확인 — 1~20 을 채워 목록 화면에서 본다
        # 걷기 함수 = ED1 0x0602B430 과 같은 코드가 ED2 0x0604F340(+0x23F10) — 즉치 명령 9곳이 바이트까지 같다(정적 대조 11-19)
        speed_sites=tuple(
            (0x0604EF10 + a + 1, k)
            for a, k in (
                (0x456, -24),
                (0x464, 24),
                (0x46A, -24),
                (0x474, -24),
                (0x482, 24),
                (0x4AE, -24),
                (0x4BC, 24),
                (0x4CC, -24),
                (0x4DA, 24),
            )
        )
        + tuple(
            (a + 1, k)
            for a, k in (
                (0x0604F4F4, -24),
                (0x0604F512, 24),
                (0x0604F538, -24),
                (0x0604F55E, 24),
                (0x0604F57E, -24),
                (0x0604F5EC, 24),
                (0x0604F632, -24),
                (0x0604F660, 24),
            )
        ),
        # 워프 깃발·벽: ED2 주소 미실측 — 해당 조합은 ED2 에선 안 쓴다
    ),
}


class QAsm(sh2.Asm):
    """`sh2.Asm` 에 래퍼가 더 쓰는 명령만 얹는다(없는 걸 쓰면 이름 그대로 실패)."""

    def _jsr(self, s):
        self.emit(0x400B | (sh2._n(s[1:]) << 8))

    def _sts(self, s, d):  # sts pr,Rn
        assert s == "pr"
        self.emit(0x000A | (sh2._n(d) << 8))

    def _lds(self, s, d):  # lds Rm,pr
        assert d == "pr"
        self.emit(0x402A | (sh2._n(s) << 8))

    def _sts_l(self, s, d):  # sts.l pr,@-Rn
        assert s == "pr" and d.startswith("@-")
        self.emit(0x4022 | (sh2._n(d[2:]) << 8))

    def _lds_l(self, s, d):  # lds.l @Rn+,pr
        assert d == "pr" and s.startswith("@") and s.endswith("+")
        self.emit(0x4026 | (sh2._n(s[1:-1]) << 8))

    def _mov_l(self, s, d):
        if not s.startswith("@(") and not d.startswith("@-") and not s.endswith("+"):
            if s.startswith("@"):  # mov.l @Rm,Rn
                return self.emit(0x6002 | (sh2._n(d) << 8) | (sh2._n(s[1:]) << 4))
            if d.startswith("@"):  # mov.l Rm,@Rn
                return self.emit(0x2002 | (sh2._n(d[1:]) << 8) | (sh2._n(s) << 4))
        return super()._mov_l(s, d)

    def _mov_w(self, s, d):
        if s.startswith("@(") and d == "r0":  # mov.w @(disp,Rm),r0  (disp 는 바이트 단위·짝수)
            disp, rm = s[2:-1].split(",")
            v = int(disp, 0)
            assert v % 2 == 0 and 0 <= v <= 30
            return self.emit(0x8500 | (sh2._n(rm) << 4) | (v // 2))
        if s.startswith("@"):  # mov.w @Rm,Rn
            return self.emit(0x6001 | (sh2._n(d) << 8) | (sh2._n(s[1:]) << 4))
        raise AssertionError(f"mov.w 꼴 모름: {s},{d}")

    def _extu_w(self, s, d):
        self.emit(0x600D | (sh2._n(d) << 8) | (sh2._n(s) << 4))


def assemble(lines):
    a = QAsm()
    pend = []
    for ln in lines:
        ln = re.sub(r";.*$", "", ln).strip()
        if not ln:
            continue
        if ln.endswith(":"):
            a.label(ln[:-1])
        elif ln.startswith(".long"):
            _, name, val = ln.split(None, 2)
            pend.append((name, int(val, 0)))
        else:
            a.op(ln)
    for name, val in pend:
        a.long(name, val)
    return a.link(0)


# 진입 조합 — 원시 패드 워드 하위 바이트 & 0xF8(눌림 = 0). 게임이 안 읽는 다섯 버튼(Rt X Y Z Lt)만 쓴다.
#   바이트 비트: Rt 0x80 · X 0x40 · Y 0x20 · Z 0x10 · Lt 0x08. 값 = 0xF8 에서 누른 버튼 비트를 뺀 것(부호 있는 즉치로 적는다).
COMBOS = {
    "gold": 0x88,  # X+Y+Z
    "item": 0x90,  # X+Y+Lt
    "warp": 0xC0,  # Y+Z+Lt
    "speed": 0xA0,  # X+Z+Lt — 이동 속도 2배 토글
    "enc": 0x28,  # X+Z+Rt — 몬스터 접촉 조우 끄기 토글
    "wall": 0x48,  # Y+Z+Rt — 벽 통과 토글
}


def wrapper_src(c, state):
    """래퍼 — 원 함수를 부른 뒤 조합 엣지에서 액션을 돌린다. r0~r7 만 쓴다(r8~r14 는 호출자 몫)."""
    lines = [
        "dbg_pad:",
        "sts.l pr,@-r15",
        "mov.l r4,@-r15",
        "mov.l @(L_ORIG,pc),r0",
        "jsr @r0",
        "nop",
        "mov.l r0,@-r15  ; 원 함수 반환값",
        "mov.l @(L_PAD,pc),r1",
        "mov.l @r1,r1  ; 패드 구조",
        "mov.b @r1,r2",
        "extu.b r2,r2",
        "mov #2,r3",
        "cmp/eq r3,r2",
        "bt isdig",
        "bra done  ; 디지털 패드가 아니면 무동작",
        "nop",
        "isdig:",
        "mov.w @(2,r1),r0  ; 원시 버튼(눌림 = 0)",
        "and #0xF8,r0",
        "mov r0,r5  ; 지금",
        "mov.l @(L_STATE,pc),r6",
        "mov.b @r6,r7",
        "extu.b r7,r7  ; 지난 프레임",
        "mov.b r5,@r6",
        "cmp/eq r5,r7",
        "bf changed",
        "bra done  ; 바뀐 순간(엣지)만",
        "nop",
        "changed:",
    ]
    for name, v in COMBOS.items():
        if name not in c["combos"]:
            continue
        lines += [
            f"mov #{_s8(v)},r3",
            "extu.b r3,r3",
            "cmp/eq r3,r5",
            f"bf not_{name}",
            f"bra act_{name}",
            "nop",
            f"not_{name}:",
        ]
    lines += ["bra done", "nop"]
    # ── 액션: 소지금·경험치 ──
    lines += [
        "act_gold:",
        "mov.l @(L_GOLD,pc),r1",
        "mov.l @r1,r2",
        "mov.l @(L_AGOLD,pc),r3",
        "add r3,r2",
        "mov.l r2,@r1",
    ]
    for i, _ in enumerate(c["party"]):
        lines += [
            f"mov.l @(L_P{i},pc),r1  ; 레코드 사본 {i}",
            "mov #4,r5  ; 4칸",
            f"p{i}loop:",
            "mov r1,r0",
            "mov.w @(2,r1),r0  ; 레벨 (0 이면 빈 칸)",
            "tst r0,r0",
            f"bt p{i}skip",
            "mov.l @(L_AEXP,pc),r3",
            "mov #0x1C,r0",
            "mov r1,r2",
            "add r0,r2",
            "mov.l @r2,r4",
            "add r3,r4",
            "mov.l r4,@r2",
            f"p{i}skip:",
            "mov #108,r0",
            "add r0,r1",
            "mov #1,r0",
            "sub r0,r5",
            "tst r5,r5",
            f"bf p{i}loop",
        ]
    lines += ["bra done", "nop"]
    # ── 액션: 소지품 채우기(스무 칸을 덮어쓴다) ──
    nb = (len(c.get("bag_items", ())) + 3) // 4
    if "item" in c["combos"]:
        lines += ["act_item:", "mov.l @(L_BAG,pc),r1"]
        for k in range(nb):
            lines += [f"mov.l @(L_B{k},pc),r2", "mov.l r2,@r1", "add #4,r1"]
        lines += ["bra done", "nop"]
    # ── 액션: 워프 — 방문 깃발 전부 세움(워프의 날개 목록은 이 깃발로 짓는다) ──
    if "warp" in c["combos"]:
        lines += [
            "act_warp:",
            "mov.l @(L_FLAGS,pc),r1",
            f"mov #{c.get('warp_n', 50)},r5",
            "mov #1,r2",
            "wloop:",
            "mov.b r2,@r1",
            "add #1,r1",
            "add #-1,r5",
            "tst r5,r5",
            "bf wloop",
            "bra done",
            "nop",
        ]
    if "speed" in c["combos"]:
        lines.append("act_speed:")
    for i, (_a, k) in enumerate(c.get("speed_sites", ())):
        lines += [
            f"mov.l @(L_S{i},pc),r1",
            "mov.b @r1,r2",
            f"mov #{k},r3",
            "sub r2,r3",
            "mov.b r3,@r1",
        ]
    if "enc" in c["combos"]:
        lines += ["bra done", "nop", "act_enc:"]
        for i, (_a, k) in enumerate(c["enc_sites"]):
            lines += [
                f"mov.l @(L_E{i},pc),r1",
                "mov.b @r1,r2",
                f"mov #{k},r3",
                "sub r2,r3",
                "mov.b r3,@r1",
            ]
    if "wall" in c["combos"]:
        lines += ["bra done", "nop", "act_wall:"]
        for i, (_a, k) in enumerate(c["wall_sites"]):
            lines += [
                f"mov.l @(L_W{i},pc),r1",
                "mov.b @r1,r2",
                f"mov #{k},r3",
                "sub r2,r3",
                "mov.b r3,@r1",
            ]
    lines += [
        "done:",
        "mov.l @r15+,r0",
        "mov.l @r15+,r4",
        "lds.l @r15+,pr",
        "rts",
        "nop",
        f".long L_ORIG 0x{c['pad_fn']:08X}",
        f".long L_PAD 0x{c['padptr']:08X}",
        f".long L_STATE 0x{state:08X}",
        f".long L_GOLD 0x{c['gold']:08X}",
        f".long L_AGOLD {c['add_gold']}",
        f".long L_AEXP {c['add_exp']}",
    ]
    if "item" in c["combos"]:
        lines.append(f".long L_BAG 0x{c['bag']:08X}")
    if "warp" in c["combos"]:
        lines.append(f".long L_FLAGS 0x{c['warp_flags']:08X}")
    lines += [f".long L_S{i} 0x{a:08X}" for i, (a, _k) in enumerate(c.get("speed_sites", ()))]
    lines += [f".long L_E{i} 0x{a:08X}" for i, (a, _k) in enumerate(c.get("enc_sites", ()))]
    lines += [f".long L_W{i} 0x{a:08X}" for i, (a, _k) in enumerate(c.get("wall_sites", ()))]
    lines += [f".long L_P{i} 0x{p:08X}" for i, p in enumerate(c["party"])]
    bi = list(c.get("bag_items", ())) + [0] * (nb * 4 - len(c.get("bag_items", ())))
    lines += [
        f".long L_B{k} 0x{bi[4 * k] << 24 | bi[4 * k + 1] << 16 | bi[4 * k + 2] << 8 | bi[4 * k + 3]:08X}"
        for k in range(nb)
    ]
    return lines


def build(fname, d):
    c = CONF[fname]
    for a, _k in c.get("speed_sites", ()):  # 사전조건: 원본 그대로(±8 즉치)
        assert d[a - LOAD_BASE - 1] == 0xE1 and d[a - LOAD_BASE] in (0x08, 0xF8), hex(a)
    if "wall_sites" in c:  # 사전조건: 충돌 함수 머리가 원본 그대로
        a0 = c["wall_sites"][0][0]
        assert d[a0 - LOAD_BASE : a0 - LOAD_BASE + len(c["wall_orig"])] == c["wall_orig"], hex(a0)
    for a, o in c.get("enc_orig", ()):  # ED2: 함수 머리가 원본 그대로
        assert d[a - LOAD_BASE : a - LOAD_BASE + len(o)] == o, hex(a)
    for a, _k in (
        c.get("enc_sites", ())[::2] if "enc_orig" not in c else ()
    ):  # 사전조건: `jsr @r8`(48 0B) — 접촉 조우 디스패치
        assert d[a - LOAD_BASE : a - LOAD_BASE + 2] == b"\x48\x0b", hex(a)
    lo, hi = c["region"]
    state = hi - 4  # 상태 바이트(지난 프레임에 X+Y+Z 였나) — 구역 맨 끝 dword
    blob, body = assemble(wrapper_src(c, state))
    assert len(blob) <= (hi - lo) - 8, f"래퍼 {len(blob)}B 가 구역({hi - lo}B)에 안 든다"
    sig = bytes.fromhex(c["pad_sig"])
    i = d.find(sig)
    assert i >= 0 and d.find(sig, i + 1) < 0 and LOAD_BASE + i == c["pad_fn"], (
        "패드 읽기 함수를 못 찾았다"
    )
    pat = c["pad_fn"].to_bytes(4, "big")
    refs, j = [], 0
    while (k := d.find(pat, j)) >= 0:
        refs.append(k)
        j = k + 1
    dlo, dhi = c.get("dead", (lo, hi))  # 개발용 루틴 구역 전체(래퍼 + 기타 메뉴 창) — 이 안의 풀은 죽은 코드라 건드리지 않는다
    refs = [k for k in refs if not (dlo <= LOAD_BASE + k < dhi)]
    return blob, body, refs


def main():
    apply = "--apply" in sys.argv
    common.verify_source()
    _f, mm = common.open_image()
    dst = os.path.join(common.BUILD_DIR, os.path.basename(common.ORIG_BIN))
    files = common.dst_files(dst, mm)
    for fname, c in CONF.items():
        d = common.read_extent(mm, *files[fname])
        d0 = common.extract(fname)
        lo, hi = c["region"]
        blob, body, refs = build(fname, d0)
        print(
            f"{fname}: 래퍼 {len(blob)}B (명령 {body}B) · 구역 0x{lo:08X}~0x{hi:08X} · 참조 {len(refs)}곳"
        )
        for ln in sh2.verify(blob, lo, body):
            print("    ", ln)
        if not apply:
            continue
        lba, fsize = files[fname]
        orig = d0[lo - LOAD_BASE : hi - LOAD_BASE]
        _fd, mmd = common.open_image(dst)
        cur_all = bytes(common.read_extent(mmd, lba, fsize))
        mmd.close()
        _fd.close()
        cur = cur_all[lo - LOAD_BASE : hi - LOAD_BASE]
        assert cur == orig or cur[: len(blob)] == blob, f"{fname}: 구역이 원본도 우리 것도 아니다"
        pad = blob + bytes(hi - lo - 4 - len(blob)) + bytes(4)
        with open(dst, "r+b") as f:
            common.write_at(
                f, lba, fsize, lo - LOAD_BASE, pad, label=f"{fname} QA 디버그 래퍼", expect=cur
            )
            wrapper = lo.to_bytes(4, "big")  # 래퍼 진입 = 구역 맨 앞
            was = c["pad_fn"].to_bytes(4, "big")
            for k in refs:
                got = cur_all[k : k + 4]
                assert got in (was, wrapper), (
                    f"{fname} 참조 0x{LOAD_BASE + k:X}: 원본도 래퍼도 아니다"
                )
                common.write_at(
                    f,
                    lba,
                    fsize,
                    k,
                    wrapper,
                    label=f"{fname} 패드 참조 0x{LOAD_BASE + k:X}",
                    expect=got,
                )
        print(f"   → 넣음 · 참조 {len(refs)}곳")
    if apply:
        print(
            "  ✅ QA 디버그 래퍼 넣음 (X+Y+Z = 소지금·경험치 · Y+Z+L = 워프 해금 · X+Z+L = 이동 2배 토글)"
        )


if __name__ == "__main__":
    main()
