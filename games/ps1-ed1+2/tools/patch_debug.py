#!/usr/bin/env python3
"""디버그 핫키(제품 롬 기본 탑재, 마스터 11-27 「제품판으로 디버그」) — 원판엔 디버그 메뉴·진입키가 없다(`ed1-status` 「숨은 기능 조사」, 10-16 전수).
옛 이름 `patch_debug_qa.py`(`ED_DEBUG_QA=1` 스위치 + `qa-debug` 꼬리표)는 11-27 에 걷었다 — 이제 `build.py` 가 **늘** 부른다.

진입은 「기타」 팝업 5번째 줄 「디버그」 창이다(마스터 11-28 「메뉴에 들어가면 키조합은 빼도 돼」 — Select+버튼 키 조합은 걷었다).
필드 패드 읽기(ED1 `0x800ABFCC` 직후, `0x800ABFF0`)의 훅은 직전 패드 값을 상태 워드에 남길 뿐이다(몬스터 숨김 루프는 11-29 방침으로 걷었다).
창 기능(고속이동은 마스터 11-28 판정으로 뺐다 — 필드 루프 반복 횟수가 전역이라 몬스터까지 빨라진다): 벽통과(타일 충돌 호출 가로챔 — ED1 0x80024B00 · ED2 0x80024378) · 전투없음 · 경험치 증가 · 소지금 1만 증가.
코드 자리: VAB 사운드 뱅크 헤더의 미사용 0 패딩(조사 훅과 같은 부류 — `patch_josa_hook` 머리 주석). 쓰기 전에 ① 전부 0 ② `vab.safe_len` 안 ③ 안 쓰는 VAG 슬롯을 단언한다.
전투없음(마스터 11-29): 몬스터는 원판대로 보이고 움직이며, 몬스터 객체와 접촉했을 때의 전투 진입만 무시한다(접촉 전투 함수 진입 가로채기 — `_battle_stub`). 이벤트·보스 객체 전투는 그대로.
"""

import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from patch_josa_hook import REG, Asm, _i, _r  # noqa: E402

# ── ED1(ED.EXE) 좌표 — 전부 에뮬 실측으로 대조(11-18: 골드 5,450,835 화면 = RAM 0x801086B8) ──
ED1 = {
    "lba": 257,
    "size": 1021952,
    "hook": 0x800ABFF0,  # move v1,v0 / andi v0,v1,0x8000 — PadRead(0x800C1C4C) 직후
    "hook_orig": (0x00401821, 0x30628000),
    "resume": 0x800ABFF8,  # beqz v0 … (andi 는 스텁이 대신 실행)
    "gold": 0x801086B8,
    "mode": 0x80108A68,  # 1 = 전투
    "party": 0x80115758,  # 영구 파티 배열 B, 0x6C × 4
    "cave": 0x800D231C,  # VAB 헤더 0 패딩(조사 훅 자리 아님)
    # ⚠ 0x8002AE74(0x80024A0C 에서 부름)는 조우 판정이 **아니다** — 1% 확률로 파티가 0x74 아이템을 들었을 때 돈 +50 을 주는 걸음 처리다(11-27 디스어셈 확인).
    #   진짜 조우 판정은 아직 미특정 → `enc_site` 없음(조우 끄기는 이 판에 없다).
    # 필드 몬스터 = 객체 설정 함수(0x8003B2CC)를 a2(+1 바이트)=2 로 부르는 두 자리(둘 다 jal) — 막으면 몬스터가 안 생긴다(11-27 실화면: 전투 0).
    # ⚠ 스폰 스킵만 한다 — 맵 진입 때 이미 올라온 몬스터(던전 등)는 못 막는다(그건 VM 객체 생성 옵코드, 미완). 토글 = Select+L2.
    # 전투없음(11-29 방침: 몬스터는 보이고 움직이며 접촉 전투 진입만 무시) — 전투 실행 함수(0x8003BD7C, a0 = 객체 번호) 진입을 가로챈다.
    # ⚠ 접촉 전투를 부르는 곳은 오버레이(맵 코드)에 수십 곳이라 호출자 쪽은 못 막는다(11-29 실측: 0x800A0B5C 를 막아도 전투가 났다). 이 함수는 모드를 1 로 쓰고 필드 루프를 돌려 전투를 치른다.
    # 가로챈 뒤 돌려보낼 때는 모드 0(필드)·결과 0 으로 만들어 「결과 없이 끝남」으로 한다(결과 1 = 승리면 호출자가 몬스터를 지운다).
    "event_flag": 0x801086C7, "pos_x": 0x80118D3C, "pos_y": 0x80118D40, "fast_sites": (0x8002B230,), "fast_fn": 0x8002B520, "fast_mode": 0x80108A68, "lamp": (0x80108A84, 0x80108B32), "lamp_min_id": 34, "battle_fns": (0x8003BD7C,),
    "battle_res": 0x80108ACA,
    "obj_tbl": 0x801663D0,  # 객체 표 20B × 32 — +0 비트0x80 숨김 · +1 종류 · +0xD 스프라이트 코드
    "map_w": 0x80108A94,  # s16 맵 폭(타일) — 높이는 +2. 타일 조회(0x8002458C)가 범위 검사를 안 해 벽통과가 맵 밖을 읽는다 → 벽통과 스텁이 맵 밖으로 나가는 이동량을 0 으로
    # 기타(시스템) 팝업 5번째 줄 「디버그」(11-27, 1단계): 팝업 그리는 함수(0x800A497C)가 글자 문자열 표(0x800CDB64, 10B 간격 4개)를 VRAM(x=0x344,
    # y=0x87+15·i)에 미리 굽는다. 표를 새 자리로 옮겨 5번째 줄을 더하고, 굽는 횟수 4→5 · 창 높이 0x48→0x5A.
    "menu": {"spr_h": 0x8016100A, "h_new": 0x58, "clr_h": 0x800A49B0, "loop": 0x800A4AC8, "h": 0x800A49F0, "lui": 0x800A49B8, "addiu": 0x800A49BC, "tbl": 0x800CDB64, "label": "디버그",
        # 팝업 커서 이동(0x80041D84): 아래키 증가 뒤 sltiu <5 아니면 4 로 되돌림 → 5 줄로
        "clamp_slti": 0x80041E50, "clamp_set": 0x80041E5C,
        # 디버그 창(시스템 창을 재사용 — 11-27): 확인 분기 · 토글 분기 · 커서 한계 · 창 그리기 · 제목 라벨 표
        "conf": 0x8003FA94, "conf_ok": 0x8003FAFC, "conf_next": 0x8003FA9C,
        "tog": 0x8003FB58, "tog_next": 0x8003FB60, "tog_done": 0x8003FD1C,
        "sys_clamp": 0x80041F58, "sys_clamp_next": 0x80041F70,
        "draw": 0x800A4BE0, "draw_next": 0x800A4BE8,
        "label_lui": 0x800B5BC8, "label_next": 0x800B5BD0,
        "on_str": 0x800CDCEC, "off_str": 0x800CDCF4,
        # 주소 모음(ED2 는 값만 다르다): 커서 스택 바이트 기점 · 시스템 창이 복사하는 「직전 커서」 · 제목 표 기점 · 함수들
        "stk": 0x801653A0, "prev": 0x80108B21, "title_def": 0x800CDB5A,
        "f_memcpy": 0x800CC6F0, "f_panel": 0x800A3D58, "warp_tbl": 0x80163B2F, "warp_flag": 0x80166397, "f_additem": 0x80082670, "wing_id": 0x4E, "up_site": 0x80041F14, "up_next": 0x80041F28, "page_site": 0x80041F78, "page_next": 0x80041F80, "item_db": 0x80161008, "warp_var": 0x801086C0, "place_tbl": 0x800CDE90,
        # 워프 목록에 넣을 지명 번호(PLACE_SLOTS): 마을·항구·성만(중복 ルディア 2 · 던전·요새·집 제외)
        # ED1 warp_ids(아래): 원판 날개 목록과 같게(마스터 11-30) — 끝 장 세이브(비젤의 탑 L98) 실측: 해금 플래그 1~47 중 41(국경의동굴 중복 슬롯)만 안 선다. 마을·집·동굴·탑 전부(폐광 46 포함)
        "warp_ids": (*range(0, 41), *range(42, 48)), "name_ovr": ("루디아마을", "루디아성문"), "f_clear": 0x800A6E8C, "f_cpy": 0x800CC6B0, "f_fmt": 0x800CC680, "f_text": 0x800AD2D4, "f_gold": 0x800A4150},
    "exp_table": 0x80018F7C,  # u32 × 98: 레벨 L 에서 L+1 로 가는 데 필요한 경험치의 증분(누적합 = 레벨 도달 문턱) — Lv31 EP 195,440 이 누적 183,156~213,833 사이로 검산
    "wall_site": 0x80024B00,  # jal 타일 충돌(0x800227E4, a0=0x7F) — 반환 비트 0x8000 이면 막힘, dx·dy 는 입출력
    "wall_fn": 0x800227E4,
    "speed": 0x80108ADE,  # u16 — 필드 메인루프가 프레임마다 패드 읽기·이동을 되풀이하는 횟수(기본 3). 작을수록 빠르다(1 = 2배, 0 = 4배쯤)
}
# ── ED2(ED2.EXE) — 같은 필드 패드 읽기 함수(PadRead 0x8009D640), 에뮬로 돈·소지품·파티 대조(11-18, 화면 949,018 = RAM 0x800E4134) ──
ED2 = {
    "lba": 756,
    "size": 872448,
    "hook": 0x80082704,  # move v1,v0 / andi v0,v1,0x8000 — PadRead 직후(ED1 과 같은 두 명령)
    "hook_orig": (0x00401821, 0x30628000),
    "resume": 0x8008270C,
    "gold": 0x800E4134,
    "mode": 0x800E43A0,  # 1 = 전투 (이벤트 전투 핸들러 0x80074DCC 가 1 을 쓴다)
    "party": 0x800F0FE8,
    # ED2 전투 실행 함수(ED1 0x8003BD7C 와 같은 꼴: 모드 0x800E43A0 에 1 을 쓰고 필드 루프를 돌림 — 접촉 전투 함수 넷 0x80074DCC·0x800764E4·0x80077544·0x80078324 가 이걸 부른다).
    "event_flag": 0x800E4143, "pos_x": 0x800F13A4, "pos_y": 0x800F13A8, "fast_sites": (0x8002A81C, 0x8002A964), "fast_fn": 0x8002AB0C, "fast_mode": 0x800E43A0, "lamp": (0x800E43B8, 0x800E4468), "lamp_min_id": 33, "battle_fns": (0x8002F010,),
    "battle_res": 0x800E43FA,
    # ED2 객체 표 = 0x8013D898(20B×32). 몬스터 판별(전투없음의 전투 무시 대상) = 스프라이트 코드(+0xD) 0x80 또는 0x8E · 종류(+1) 1·2·4 · +0xC 비트 0x10 · +0xF≠0x60
    # (그로스토스성 적·이즈 던전 몬스터가 맞고, 바즈논 NPC·남문 경비·배·이벤트 개체(종류 3)·월드맵 표식은 걸리지 않는다 — 11-27~29 객체표 전수 대조).
    "obj_tbl": 0x8013D898,
    "map_w": 0x800E43C4,  # ED1 과 같은 꼴(타일 조회 0x80023E30 이 [0x800E43C4] 를 폭으로 곱한다)
    "wall_site": 0x80024378,  # jal 타일 충돌 0x80022088 (ED1 0x800227E4 와 같은 꼴, 11-27)
    "wall_fn": 0x80022088,
    "speed": 0x800E440C,  # ED1 과 같은 필드 메인루프(0x8002A770 의 lhu)
    "exp_table": 0x80015098,  # ED1 과 같은 증분표(20,40,56,78,108…) — ED2.EXE 에서 값 열로 찾음
    # ED2 메뉴 자리 = ED1 코드 서명(opcode·레지스터)을 ED2.EXE 전체에 대조해 하나씩 찾았다(11-27): 확인·토글·그리기·팝업은 ED1 과 같은 모양이다.
    "menu": {"clr_h": 0x8007B618, "loop": 0x8007B730, "h": 0x8007B658, "lui": 0x8007B620, "addiu": 0x8007B624, "tbl": 0x800A9558, "label": "디버그",
        "clamp_slti": 0x80038648, "clamp_set": 0x80038654,
        "conf": 0x800361E8, "conf_ok": 0x80036250, "conf_next": 0x800361F0,
        "tog": 0x800362AC, "tog_next": 0x800362B4, "tog_done": 0x80036470,
        "sys_clamp": 0x80038750, "sys_clamp_next": 0x80038768,
        "draw": 0x8007B848, "draw_next": 0x8007B850,
        "label_lui": 0x8008D808, "label_next": 0x8008D810,
        "on_str": 0x800A96EC, "off_str": 0x800A96F4,
        "spr_h": 0x80138222, "h_new": 0x58, "stk": 0x8013C868, "prev": 0x800E4455, "title_def": 0x800A954E,
        "f_memcpy": 0x800A80E4, "f_panel": 0x8007A8AC, "warp_tbl": 0x8013AFF7, "warp_flag": 0x8013D860, "f_additem": 0x8005FE90, "wing_id": 0x2D, "up_site": 0x8003870C, "up_next": 0x80038720, "page_site": 0x80038770, "page_next": 0x80038778, "item_db": 0x80138220, "warp_var": 0x800E413C, "place_tbl": 0x800A9A80,
        "warp_ids": (*range(0, 11), *range(13, 47)), "probe_fn": 0x800733A0, "probe_tails": (0x80075358, 0x800769CC, 0x80077904, 0x80078730), "tail_fn": 0x80030984,  # 원판 날개 목록과 같게(마스터 11-30 — 33~35·43 포함 판정): 마스터 카드 사본(옥좌의 방 L46)에서 날개를 쓴 실제 목록 = 해금 표 0,1,3~7,9,10,13~46. 장별 이동 핸들러가 받아 주는 지명만 열 때 걸러 보인다(probe_fn = 지명→장 핸들러 호출 함수, probe_tails = 핸들러 넷의 끝 호출 자리)
         "f_clear": 0x8007D958, "f_cpy": 0x800A80A4, "f_fmt": 0x800A8074, "f_text": 0x80083BB8, "f_gold": 0x8007ADB8},
    "cave": 0,
}

STRIDE, EXP_OFF = 0x6C, 0x1C
GOLD_CAP, EXP_CAP, STEP, GOLD_STEP = 9999999, 0xFFFFFF, 100000, 10000  # 소지금 1만(마스터 11-27 가이드)


def hi(a):
    return ((a + 0x8000) >> 16) & 0xFFFF


def lo(a):
    v = a & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


def _lw(a, rt, off, base):
    a.emit(_i(0x23, REG[base], REG[rt], off & 0xFFFF))


def _sw(a, rt, off, base):
    a.emit(_i(0x2B, REG[base], REG[rt], off & 0xFFFF))


def _r3(a, fn, rd, rs, rt):
    a.emit(_r(0, REG[rs], REG[rt], REG[rd], 0, fn))


def _li32(a, rt, v):
    a.lui(rt, (v >> 16) & 0xFFFF)
    a.ori(rt, rt, v & 0xFFFF)


def _add_capped(a, tag, addr, step, cap):
    """[addr] += step, cap 초과면 cap — 명령 17개. t6/t7/t8/t9 사용."""
    a.lui("t6", hi(addr))
    _lw(a, "t7", lo(addr), "t6")
    a.emit(0)  # 로드 지연
    _li32(a, "t8", step)
    _r3(a, 0x21, "t7", "t7", "t8")  # addu
    _li32(a, "t9", cap)
    _r3(a, 0x2B, "t8", "t9", "t7")  # sltu t8 = (cap < t7)
    a.branch(0x04, "t8", "zero", tag + "_s")  # beq t8,zero → 넘치지 않음
    a.emit(0)
    a.emit(_r(0, REG["t9"], 0, REG["t7"], 0, 0x21))  # move t7,t9 (addu t7,t9,zero)
    a.label(tag + "_s")
    _sw(a, "t7", lo(addr), "t6")


def _asm(st, base, sa):
    a = Asm(base)
    a.emit(st["hook_orig"][0])  # move v1,v0
    a.lui("t0", hi(sa))
    _lw(a, "t1", lo(sa), "t0")
    a.emit(0)
    _sw(a, "v1", lo(sa), "t0")
    a.label("exit")
    a.emit(st["hook_orig"][1])  # andi v0,v1,0x8000
    a.emit(0x08000000 | ((st["resume"] >> 2) & 0x03FFFFFF))  # j resume
    a.emit(0)
    return a.resolve()


STATE_BYTES = 28  # +0 직전 패드 · +4 (미사용 — 다른 쓰기가 0xFFFFFFFF 를 남긴 걸 11-27 에 봤다) · +8 디버그 플래그(비트0 벽 통과 · 비트1 전투없음 = 접촉 전투 무시) · +12 디버그 창 모드 · +16 목록 번호 표 주소(아이템 표 또는 지명 표) · +20 목록 종류(0 아이템 · 1 지명 = 워프)
def _battle_stub(st, base, flag_addr, orig_pair):
    """접촉 전투 함수 진입 가로채기(11-29 방침 — 몬스터는 원판대로 보이고 움직이며 **전투 진입만** 무시한다).
    각 전투 함수의 첫 두 명령을 `j 스텁 / addiu v1,zero,k`(k = 함수 번호) 로 바꾼다. 전투없음(플래그 비트1)이 켜져 있으면 객체 종류를 보지 않고 그냥 돌아간다(게임이 일반 몬스터 접촉 판정으로 부른 것 — 마스터 11-30). 꺼졌으면 밀려난 두 명령을 실행한 뒤 원 함수 +8 로 간다."""
    n = len(st["battle_fns"])

    def gen(tbl):
        a = Asm(base)
        a.lui("t0", hi(flag_addr))
        _lw(a, "t1", lo(flag_addr), "t0")
        a.emit(0)
        a.emit(_i(0x0C, REG["t1"], REG["t1"], 2))  # andi t1,t1,2 — 전투없음
        a.branch(0x04, "t1", "zero", "orig")
        a.emit(0)
        # 접촉한 객체의 종류는 보지 않는다 — 접촉 전투 함수가 불리면(= 게임이 일반 몬스터 접촉 판정으로 처리한 것) 그대로 무시(마스터 11-30 「판정은 걷어내고 일반몬스터 판정만 남겨」)
        a.label("doskip")
        a.lui("t0", hi(st["mode"]))  # 전투 안 함: 모드 0(필드) · 결과 0 으로 돌려보낸다
        a.sb("zero", lo(st["mode"]), "t0")
        a.lui("t1", hi(st["battle_res"]))
        a.sb("zero", lo(st["battle_res"]), "t1")
        a.emit(0x03E00008)  # jr ra
        a.emit(_r(0, REG["zero"], REG["zero"], REG["v0"], 0, 0x21))  # addu v0,zero,zero
        a.label("orig")
        a.emit(orig_pair[0])
        a.emit(orig_pair[1])
        a.lui("t9", hi(tbl))
        a.emit(_r(0, 0, REG["v1"], REG["t8"], 2, 0))  # sll t8,v1,2
        _r3(a, 0x21, "t9", "t9", "t8")
        _lw(a, "t9", lo(tbl), "t9")
        a.emit(0)
        a.emit(0x03200008)  # jr t9
        a.emit(0)
        return a.resolve()

    code = gen(base)
    tbl = base + len(code)
    code = gen(tbl)
    assert tbl == base + len(code)
    return code + b"".join(struct.pack("<I", fn + 8) for fn in st["battle_fns"]), n



def build_stub(st, base):
    """(코드+상태 워드 바이트, 상태 워드 주소)."""
    n = len(_asm(st, base, base))
    code = _asm(st, base, base + n)
    assert len(code) == n
    return code + b"\0" * STATE_BYTES, base + n


def _wall_stub(base, flag_addr, st):
    """벽통과 호출 자리 가로채기 — **지형만** 무시한다(마스터 12-01 「벽통과 = 맵이동·상호작용은 되면서 지형무시」). 원판 충돌 함수(wall_fn)는 지형 말고도
    **객체(NPC·상자) 충돌**을 처리해, 부딪힌 객체가 있으면 `(번호-1)|0x8000` 을 돌려주고 이동량을 0 으로 만든다 — 호출자가 그 반환값으로 대화·조사를 건다
    (ED1 은 NPC 에 부딪혀 말을 건다). 전엔 이 함수를 통째로 건너뛰어(v0=0) 객체 판정까지 사라져 NPC 와 말이 안 됐다.
    지금은 **원 함수를 부르고**: 반환에 0x8000 이 서 있으면(객체 접촉) 그대로 돌려주고, 아니면(지형이 막았든 안 막았든) 이동량(dx·dy)을 원래 값으로 되돌려 「안 막힘」(v0=0)을 돌려준다.
    맵 밖으로 나가는 축의 이동량은 0 으로 만든다(타일 조회가 범위 검사를 안 해 맵 밖을 읽는다 — 11-27 실측: 플레이어가 맵 밖으로 사라짐).
    인자: a1·a2 = 위치 x·y, a3 = &dx, 호출자 0x10(sp) = &dy, 맵 폭·높이(타일) = s16 [map_w]·[map_w+2], 타일 16px. 허용: x ∈ [0,(W-1)·16] · y ∈ [0,H·16-20]."""
    a = Asm(base)
    a.lui("t0", hi(st["event_flag"]))  # 이벤트(스크립트) 자동 이동 중이면 원판 그대로 — 이벤트가 벽에 부딪혀 방향을 바꾸는 이동도 있어 벽통과가 길을 꼬는 것을 막는다(마스터 12-03). 표지는 고속과 같은 칸(이벤트 이동 루프가 도는 동안 1)
    a.lbu("t1", lo(st["event_flag"]), "t0")
    a.emit(0)
    a.branch(0x05, "t1", "zero", "orig")
    a.emit(0)
    a.lui("t0", hi(flag_addr))
    _lw(a, "t1", lo(flag_addr), "t0")
    a.emit(0)
    a.emit(_i(0x0C, REG["t1"], REG["t1"], 1))  # andi
    a.branch(0x04, "t1", "zero", "orig")
    a.emit(0)
    a.addiu("sp", "sp", -0x30)
    _sw(a, "ra", 0x2C, "sp")
    _sw(a, "s0", 0x28, "sp")
    _sw(a, "s1", 0x24, "sp")
    _sw(a, "s2", 0x20, "sp")
    _sw(a, "s3", 0x1C, "sp")
    _sw(a, "s4", 0x18, "sp")
    _lw(a, "t8", 0x40, "sp")  # 호출자의 &dy (우리 프레임 0x30 + 0x10)
    a.emit(0)
    _sw(a, "t8", 0x10, "sp")  # 원 함수의 5번째 인자 자리
    _r3(a, 0x21, "s0", "a3", "zero")  # s0 = &dx
    _r3(a, 0x21, "s1", "t8", "zero")  # s1 = &dy
    _r3(a, 0x21, "s2", "a1", "zero")  # s2 = x
    _r3(a, 0x21, "s3", "a2", "zero")  # s3 = y
    _lw(a, "s4", 0, "s0")  # 원래 dx
    _lw(a, "t1", 0, "s1")
    a.emit(0)
    _sw(a, "t1", 0x14, "sp")  # 원래 dy
    a.emit(0x0C000000 | ((st["wall_fn"] >> 2) & 0x03FFFFFF))  # jal 원 충돌 함수
    a.emit(0)
    a.emit(_i(0x0C, REG["v0"], REG["t1"], 0x8000))  # andi t1,v0,0x8000 — 객체 접촉?
    a.branch(0x05, "t1", "zero", "ret")  # 객체(NPC·상자) 접촉 — 반환값 그대로(대화·조사)
    a.emit(0)
    _sw(a, "s4", 0, "s0")  # 지형 처리가 바꾼 이동량을 되돌린다
    _lw(a, "t1", 0x14, "sp")
    a.emit(0)
    _sw(a, "t1", 0, "s1")
    _r3(a, 0x21, "a1", "s2", "zero")
    _r3(a, 0x21, "a2", "s3", "zero")
    _r3(a, 0x21, "a3", "s0", "zero")
    w = st["map_w"]
    a.lui("t3", hi(w))
    for ax, (posreg, sub, off) in enumerate((("a1", 16, 0), ("a2", 20, 2))):
        a.emit(_i(0x21, REG["t3"], REG["t4"], lo(w + off) & 0xFFFF))  # lh t4
        a.emit(0)
        a.emit(_r(0, 0, REG["t4"], REG["t4"], 4, 0))  # sll t4,t4,4
        a.addiu("t4", "t4", -sub)
        if ax == 0:
            ptr = "a3"
        else:
            _lw(a, "t8", 0x10, "sp")  # &dy
            a.emit(0)
            ptr = "t8"
        _lw(a, "t5", 0, ptr)
        a.emit(0)
        _r3(a, 0x21, "t6", posreg, "t5")  # t6 = pos + d
        _r3(a, 0x2B, "t7", "t4", "t6")  # sltu t7 = max < new
        a.branch(0x04, "t7", "zero", f"ok{ax}")
        a.emit(0)
        _sw(a, "zero", 0, ptr)  # 이 축 이동 막음
        a.label(f"ok{ax}")
    _r3(a, 0x21, "v0", "zero", "zero")  # v0 = 0 (안 막힘)
    a.label("ret")
    _lw(a, "s4", 0x18, "sp")
    _lw(a, "s3", 0x1C, "sp")
    _lw(a, "s2", 0x20, "sp")
    _lw(a, "s1", 0x24, "sp")
    _lw(a, "s0", 0x28, "sp")
    _lw(a, "ra", 0x2C, "sp")
    a.emit(0)
    a.emit(0x03E00008)  # jr ra
    a.addiu("sp", "sp", 0x30)
    a.label("orig")
    a.emit(0x08000000 | ((st["wall_fn"] >> 2) & 0x03FFFFFF))  # j orig_fn
    a.emit(0)
    return a.resolve()


def _lamp_save_fn(base, sa, st):
    """워프 직전 조명 보관 — 잎 함수. a0 = 도착지 번호, sa = 상태 워드 주소. t2~t5 만 쓴다."""
    a = Asm(base)
    assert hi(sa + 6) == hi(sa + 25)
    a.lui("t3", hi(sa + 6))  # 워프 직전 조명을 보관(+24 밝기 · +25 횃불 단계)하고 필드 루프 스텁이 맵 초기화 뒤 되돌리게 한다(상태 워드 +6 = 남은 필드 반복 수)
    a.lui("t4", hi(st["lamp"][0]))  # 보관 조건: 횃불이 켜져 있고(밝기 ≥ 30) 도착지가 던전 번호대(≥ lamp_min_id)일 때만 — 마을·집은 도착해도 횃불이 안 이어지고, 마을에서 동굴로는 어두운 채(원판 입장)
    a.lbu("t2", lo(st["lamp"][0]), "t4")
    a.nop()
    a.emit(_i(0x0B, REG["t2"], REG["t5"], 30))  # sltiu t5,t2,30
    a.bne("t5", "zero", "lm_skip")  # 횃불 없음 — 건드리지 않는다
    a.nop()
    a.emit(_i(0x0B, REG["a0"], REG["t5"], st["lamp_min_id"]))  # sltiu t5,a0,최소 번호
    a.bne("t5", "zero", "lm_reset")  # 횃불은 켜져 있는데 마을·집으로 간다 — 밖에 나가면 초기화(원판), 마을은 횃불이 이어지지 않는다
    a.nop()
    a.sb("t2", lo(sa + 24), "t3")
    a.lui("t4", hi(st["lamp"][1]))
    a.lbu("t2", lo(st["lamp"][1]), "t4")
    a.nop()
    a.sb("t2", lo(sa + 25), "t3")
    a.branch(0x04, "zero", "zero", "lm_done")
    a.nop()
    a.label("lm_reset")
    a.addiu("t2", "zero", 0x15)  # 마을에서 읽은 기본값(밝기 21 · 횃불 단계 1)
    a.sb("t2", lo(st["lamp"][0]), "t4")
    a.lui("t4", hi(st["lamp"][1]))
    a.addiu("t2", "zero", 1)
    a.sb("t2", lo(st["lamp"][1]), "t4")
    a.label("lm_skip")
    a.sb("zero", lo(sa + 24), "t3")
    a.label("lm_done")
    a.jr("ra")
    a.nop()
    return a.resolve()


def _lamp_fn(base, flag_addr, st):
    """워프 직후 조명 복원 — 잎 함수(t0~t5 만 쓴다). 상태 워드 +6 = 남은 반복 수, +24 보관 밝기 · +25 보관 횃불 단계."""
    a = Asm(base)
    a.lui("t0", hi(flag_addr - 2))  # 워프 직후 한동안 — 동굴에서 동굴로 워프했으면 직전 조명(밝기·횃불 단계)을 맵 초기화가 지운 뒤 한 번 되돌린다(마스터 11-30: 밖에서 오면 어두움 그대로)
    a.emit(_i(0x25, REG["t0"], REG["t1"], lo(flag_addr - 2)))  # lhu t1,(t0)
    a.nop()
    a.beq("t1", "zero", "lamp_n")
    a.nop()
    a.addiu("t1", "t1", -1)
    a.emit(_i(0x29, REG["t0"], REG["t1"], lo(flag_addr - 2)))  # sh t1,(t0)
    a.lui("t2", hi(flag_addr + 16))
    a.lbu("t3", lo(flag_addr + 16), "t2")  # 워프 직전에 보관한 밝기(0 이면 밖에서 온 것 — 건드리지 않는다)
    a.lui("t4", hi(st["lamp"][0]))
    a.lbu("t5", lo(st["lamp"][0]), "t4")  # 지금 밝기
    a.nop()
    a.beq("t3", "zero", "lamp_n")
    a.nop()
    a.bne("t5", "zero", "lamp_n")  # 아직 안 지워졌다(맵 초기화 전)
    a.nop()
    a.sb("t3", lo(st["lamp"][0]), "t4")
    a.lbu("t3", lo(flag_addr + 17), "t2")
    a.lui("t4", hi(st["lamp"][1]))
    a.nop()
    a.sb("t3", lo(st["lamp"][1]), "t4")
    a.sb("zero", lo(flag_addr + 16), "t2")  # 복원 끝
    a.emit(_i(0x29, REG["t0"], REG["zero"], lo(flag_addr - 2)))  # sh zero,(t0) — 반복 수도 비운다
    a.label("lamp_n")
    a.jr("ra")
    a.nop()
    return a.resolve()


def _fast_stub(base, flag_addr, st, lamp_fn=0):
    """고속이동(11-29 마스터 「주인공만」): 필드 루프가 프레임마다 한 번 부르는 「패드 처리 + 주인공 이동」 핸들러(fast_fn, a0 = 패드 마스크 버퍼 포인터)를
    **방향키만 눌렀을 때 한 번 더** 부른다. 몬스터·NPC·장면 VM 은 루프 안(`0x800B50C0`)에서 원판 속도 그대로라 이중 실행되지 않는다.
    이벤트(스크립트 이동) 중이면 건너뛴다. 버튼 비트(0x30)가 섞였거나 첫 호출 뒤 모드(fast_mode)가 바뀌었으면(메뉴·이벤트 진입) 두 번째는 건너뛴다. 플래그 비트 2(값 4)."""
    a = Asm(base)
    a.addiu("sp", "sp", -0x30)
    _sw(a, "ra", 0x2C, "sp")
    _sw(a, "s0", 0x28, "sp")
    _sw(a, "s1", 0x24, "sp")
    _sw(a, "s2", 0x20, "sp")
    _sw(a, "s3", 0x1C, "sp")
    a.addu("s0", "a0", "zero")
    a.lui("t0", hi(st["fast_mode"]))
    a.lbu("s1", lo(st["fast_mode"]), "t0")
    a.lui("t0", hi(st["pos_x"]))  # 첫 호출 전 주인공 좌표 — 첫 호출이 안 움직였으면(NPC 에 부딪혀 대사가 열림 · 벽) 둘째 호출을 건너뛴다(마스터 12-01 「고속 켜면 말걸 때 대사창이 두 번 눌러야 닫힌다」: 둘째 호출이 같은 NPC 에 다시 부딪혀 대사를 또 열었다)
    _lw(a, "s2", lo(st["pos_x"]), "t0")
    _lw(a, "s3", lo(st["pos_y"]), "t0")
    a.emit(_jal(st["fast_fn"]))
    a.nop()
    a.lui("t0", hi(flag_addr))
    _lw(a, "t1", lo(flag_addr), "t0")
    a.nop()
    a.andi("t1", "t1", 4)
    a.beq("t1", "zero", "fdone")
    a.nop()
    _lw(a, "t2", 0, "s0")
    a.nop()
    a.lui("t0", hi(st["menu"]["stk"]))  # 메뉴가 열려 있으면(시스템 메뉴 커서 ≠ 0) 둘째 호출 금지 — 메뉴 입력도 이 핸들러가 읽어 커서가 두 칸씩 갔다(마스터 11-30)
    a.lbu("t3", lo(st["menu"]["stk"]), "t0")
    a.nop()
    a.bne("t3", "zero", "fdone")
    a.nop()
    a.lui("t0", hi(st["event_flag"]))  # 스크립트(이벤트) 이동 중이면 둘째 호출 금지 — 이벤트 걸음은 원판 속도(마스터 11-30 「이벤트로 이동할 땐 고속 적용 안 되게」). 표지 = 이벤트 이동 루프가 도는 동안 1(ED1 0x801086C7 · ED2 0x800E4143)
    a.lbu("t3", lo(st["event_flag"]), "t0")
    a.nop()
    a.bne("t3", "zero", "fdone")
    a.nop()
    a.lui("t0", hi(st["pos_x"]))  # 첫 호출로 좌표가 안 바뀌었으면 건너뜀(부딪힘·대사)
    _lw(a, "t3", lo(st["pos_x"]), "t0")
    _lw(a, "t4", lo(st["pos_y"]), "t0")
    a.emit(0)
    a.bne("t3", "s2", "fmoved")
    a.nop()
    a.beq("t4", "s3", "fdone")
    a.nop()
    a.label("fmoved")
    a.andi("t3", "t2", 0x30)
    a.bne("t3", "zero", "fdone")
    a.nop()
    a.andi("t3", "t2", 0xF)
    a.beq("t3", "zero", "fdone")
    a.nop()
    a.lui("t0", hi(st["fast_mode"]))
    a.lbu("t4", lo(st["fast_mode"]), "t0")
    a.nop()
    a.bne("t4", "s1", "fdone")
    a.nop()
    a.addu("a0", "s0", "zero")
    a.emit(_jal(st["fast_fn"]))
    a.nop()
    a.label("fdone")
    a.emit(_jal(lamp_fn))  # 워프 직후 조명 복원(별도 동굴의 잎 함수)
    a.nop()
    _lw(a, "ra", 0x2C, "sp")
    _lw(a, "s0", 0x28, "sp")
    _lw(a, "s1", 0x24, "sp")
    _lw(a, "s2", 0x20, "sp")
    _lw(a, "s3", 0x1C, "sp")
    a.nop()
    a.addiu("sp", "sp", 0x30)
    a.jr("ra")
    a.nop()
    return a.resolve()


def build_skip_stubs(st, base, flag_addr, ed=None):
    """(스텁 바이트, {이름: 주소}) — 본 코드와 **다른 0 런**에 둔다(한 런에 다 안 들어간다).
    이름: wall(타일 충돌 가로채기) · battle(접촉 전투 함수 진입 가로채기). ed = 이미지(밀려날 두 명령을 읽는다 — 길이만 잴 땐 생략)."""
    tail, sites, cur = b"", {}, base
    if st.get("wall_site"):
        code = _wall_stub(cur, flag_addr, st)
        tail += code
        sites["wall"] = cur
        cur += len(code)
    if st.get("battle_fns"):
        pair = (0, 0)
        if ed is not None:
            pairs = {struct.unpack_from("<II", ed, fn - 0x80010000 + 0x800) for fn in st["battle_fns"]}
            assert len(pairs) == 1, f"전투 함수 첫 두 명령이 서로 다르다: {pairs}"
            pair = pairs.pop()
            assert pair[0] >> 26 == 9 and (pair[1] >> 26) == 0x2B, f"밀려날 명령이 addiu/sw 꼴이 아니다: {pair}"
        code, _ = _battle_stub(st, cur, flag_addr, pair)
        tail += code
        sites["battle"] = cur
        cur += len(code)
    return tail, sites


def _in_unused_vag_slots(ed, co, need, vab):
    """[co, co+need) 가 그 뱅크의 **VAG 오프셋 표 중 안 쓰는 슬롯**(사용 항목 `(vs+1)·2`B 뒤 ~ 파형 시작 앞)에 드는가.

    「0 런 + 파형 직전 한계」만으로는 **쓰는 톤·프로그램 속성의 0 필드**를 덮을 수 있다(관리자 11-18 — free-space-vab-trap).
    VAB 헤더는 프로그램 128×16 · 톤 512×ps · VAG 표 512B 순이고, 표의 쓰는 항목 뒤는 라이브러리가 안 읽는 빈 슬롯이다.
    """
    import struct

    for b_off, fsize, nprog, wav in vab.banks(ed):
        if b_off <= co < b_off + fsize:
            vs = struct.unpack_from("<H", ed, b_off + 22)[0]
            vag_tab = b_off + vab.HDR_FIXED + vab.TONE_ATTR * nprog
            return vag_tab + 2 * (vs + 1) <= co and co + need <= wav
    return False


def _assert_not_delay_slot(ed, co, what):
    """동굴 코드 바로 앞 워드가 분기·점프면 우리 첫 명령이 그 지연 슬롯이 된다(11-30: 고속이동 스텁이 조명 함수 끝 `jr ra` 의 슬롯을 덮어 ED2 이동이 멎었다)."""
    w = struct.unpack_from("<I", ed, co - 4)[0]
    op, fn = w >> 26, w & 0x3F
    assert not (op in (1, 2, 3, 4, 5, 6, 7) or (op == 0 and fn in (8, 9))), f"{what}: 앞 워드 0x{w:08X} 가 분기·점프 — 지연 슬롯을 덮는다"


def pick_cave(ed, need, vab):
    """현재 이미지에서 **아직 전부 0** 이고 VAB 파형 직전 한계 안인 0 런의 시작 주소(첫 번째). 다른 패치가 쓴 자리는 건너뛴다."""
    import re

    body = bytes(ed[0x800:])
    for m in re.finditer(rb"\x00{%d,}" % (need + 16), body):
        co = 0x800 + m.start() + 4  # 앞 코드의 마지막 지연 슬롯(nop = 0)을 덮지 않도록 한 칸 띄운다(11-30: 고속이동 스텁이 조명 함수 끝 nop 를 덮어 ED2 필드 이동이 멎었다)
        co += (-co) % 4  # 4B 정렬
        safe = vab.safe_len(ed, co)
        if (
            safe is not None
            and safe >= need
            and not any(ed[co : co + need])
            and _in_unused_vag_slots(ed, co, need, vab)
        ):
            return co - 0x800 + 0x80010000
    raise SystemExit("  ❌ 디버그 코드를 둘 0 런이 없다")


DEBUG_ROWS_TITLE = "디버그"
LAMP_ITERS = 1200  # 워프 뒤 조명을 세우는 필드 루프 반복 수(도착·맵 초기화 뒤까지 넉넉히)
DEBUG_ROWS = ["고속이동", "벽통과", "전투없음", "경험치 증가", "소지금 1만 증가", "워프", "아이템"]  # 마스터 12-02: 「ＵＰ」→「증가」(소지금과 같은 꼴)
WARP_TBL_LEN = 48  # 원판 워프 해금 표 길이(줄당 지명 번호 1B, 0xFF=없음, 최대 46줄) — 48B 로 복사
ITEM_ROWS = 7  # 아이템·지명 목록 창 줄 수 — 디버그 창은 틀을 7줄로 늘렸다(마스터 11-29: 틀 높이 8×13+16=120px · 스프라이트 h 0x78)
WIN_UNITS, WIN_H = 0xD, 0x78
ROW_PAD = 14  # 값이 있는 줄의 라벨 폭(반각 단위) — 값 시작 위치를 맞춘다(11-28 시스템 창 값 열 x=193 에 맞춰 12→14)


def _kr_text(text):
    """ASCII 는 그대로, 한글은 encode_kr 코드."""
    from hangul_map import encode_kr

    out = bytearray()
    for ch in text:
        if ord(ch) < 0x80:
            out += bytes([ord(ch)])
        elif "\uff21" <= ch <= "\uff5a":  # 전각 영문 — 원판 SJIS (ＵＰ 등)
            out += ch.encode("shift_jis")
        else:
            out += encode_kr(ch)
    return bytes(out)


def _row_label(i, text):
    b = _kr_text(text)
    if i < 3:  # 토글 줄(고속이동·벽통과·전투없음): 값 시작을 맞추려 반각 공백으로 채운다
        b += b" " * max(0, ROW_PAD - len(b))
    return b[:15] + b"\0" * (16 - len(b[:15]))


def _jal(addr):
    return 0x0C000000 | ((addr >> 2) & 0x03FFFFFF)


def _j(addr):
    return 0x08000000 | ((addr >> 2) & 0x03FFFFFF)


def build_menu_code(st, bases, sa, ed_on, ed_off, part=0, item_ids=()):
    """디버그 창 코드 — part 0 = 확인·토글·커서 한계(base 에 놓음), part 1 = 창 그리기 + 데이터(base2 에 놓음; 0 런 하나에 안 들어가 둘로 쪼갠다).
    반환 (바이트, {이름: 주소}). 상태 워드 sa: +12 디버그창 모드 · +8 플래그."""
    m = st["menu"]
    S = m["stk"]
    dbg = sa + 12  # 모드(하위 4비트: 1 디버그창 · 2 아이템 목록) | 아이템 목록 스크롤 << 4
    flags = sa + 8
    W16, W20 = sa + 16, sa + 20  # 목록 번호 표 주소 · 목록 종류(0 아이템 · 1 지명)
    base, base2, base3, base4, base5, base6 = bases
    ids_data = bytes([len(item_ids)]) + bytes(item_ids)
    labels_data = b"".join(_row_label(i, t) for i, t in enumerate(DEBUG_ROWS))
    title = _kr_text(DEBUG_ROWS_TITLE)
    title = title + b"\0" * (10 - len(title))
    warp_data = b""  # (옛 해금 표 데이터 — 즉시 워프로 바꾸며 뺐다)
    pids_data = bytes([len(m["warp_ids"])]) + bytes(m["warp_ids"])  # 지명 목록 번호 표(앞 1B = 개수) — ED2 는 후보 표, 열 때 거른 결과를 live 표에 쓴다
    on_data, off_data = ed_on, ed_off  # 각 8B

    def gen(data_addr, label_addr=0, which=0, X=None):
        X = X or {}
        warp_abs, hud_abs = X.get("warp", 0), X.get("hud", 0)
        a = Asm(base)

        def seq(op, rt, off, rs):
            a.emit(_i(op, REG[rs], REG[rt], off & 0xFFFF))

        # ── 확인 분기: 팝업 깊이 2 에서 커서 = 5(디버그)면 모드를 켜고 커서를 3(시스템)으로 바꿔 시스템 창 경로를 탄다 ──
        # (창 틀을 만드는 쪽이 커서 3 일 때만 시스템 창을 만든다). 깊이 3 안에서는 모드를 그대로 둔다.
        a.label("conf")
        a.lui("v0", hi(S + 1))
        a.lbu("v0", lo(S + 1), "v0")
        a.lui("t3", hi(S + 6))
        a.lbu("t3", lo(S + 6), "t3")
        a.addiu("t0", "zero", 2)
        a.bne("t3", "t0", "deep")
        a.nop()
        a.addiu("t0", "zero", 5)
        a.bne("v0", "t0", "notdbg")
        a.nop()
        a.lui("t1", hi(dbg))
        a.addiu("t2", "zero", 1)
        _sw(a, "t2", lo(dbg), "t1")
        a.addiu("v0", "zero", 3)
        a.lui("t4", hi(S + 1))
        a.sb("v0", lo(S + 1), "t4")
        a.addiu("t5", "zero", 1)  # 시스템 창이 열릴 때 복사하는 「직전 커서」(m["prev"]) = 1 줄
        a.lui("t4", hi(m["prev"]))
        a.sb("t5", lo(m["prev"]), "t4")
        a.emit(_j(m["conf_ok"]))
        a.nop()
        a.label("notdbg")
        a.lui("t1", hi(dbg))
        _sw(a, "zero", lo(dbg), "t1")
        a.label("deep")
        a.emit(_j(m["conf_next"]))
        a.nop()

        # ── 제목 라벨: 디버그 모드면 「디버그」 ──
        a.label("label")
        a.lui("t1", hi(dbg))
        _lw(a, "t0", lo(dbg), "t1")
        a.nop()
        a.bne("t0", "zero", "lb_dbg")
        a.nop()
        a.lui("v1", hi(m["title_def"]))
        a.addiu("v1", "v1", lo(m["title_def"]))
        a.emit(_j(m["label_next"]))
        a.nop()
        a.label("lb_dbg")
        a.lui("v1", hi(label_addr))
        a.addiu("v1", "v1", lo(label_addr))
        a.subu("v1", "v1", "v0")
        a.emit(_j(m["label_next"]))
        a.nop()

        # ── 시스템 창 커서 한계: 디버그 모드면 5 줄 ──
        a.label("clamp")
        a.lui("t1", hi(dbg))
        _lw(a, "t0", lo(dbg), "t1")
        a.nop()
        a.andi("t3", "t0", 0xF)  # 아이템 목록 모드(2)면 스크롤 처리로
        a.addiu("t4", "zero", 2)
        a.bne("t3", "t4", "cl_x")
        a.nop()
        a.emit(_j(X.get("iclamp", 0)))
        a.nop()
        a.label("cl_x")
        a.addiu("t2", "zero", 6)  # 원판 시스템 창(디버그 모드 아님)은 6줄 그대로
        a.beq("t0", "zero", "cl_n")
        a.nop()
        a.addiu("t2", "zero", len(DEBUG_ROWS))
        a.label("cl_n")
        a.addiu("t3", "t2", 1)
        a.sltu("v1", "v0", "t3")
        a.bne("v1", "zero", "cl_ok")
        a.nop()
        a.addu("v0", "t2", "zero")
        a.lui("t3", hi(S + 0xF))
        a.sb("v0", lo(S + 0xF), "t3")
        a.label("cl_ok")
        a.emit(_j(m["sys_clamp_next"]))
        a.nop()

        a.label("r_warp")  # 워프 줄(11-29): 지명 목록(번호 표 pids)을 같은 목록 창으로 연다 — 고르면 도착지 번호를 필드 루프의 이동 변수에 써 넣는다(메뉴를 닫으면 그 자리로 이동)
        a.lui("t1", hi(dbg))
        a.addiu("t2", "zero", 2)
        _sw(a, "t2", lo(dbg), "t1")
        a.addiu("t3", "zero", 1)
        a.lui("t4", hi(S + 0xF))
        a.sb("t3", lo(S + 0xF), "t4")
        a.lui("t5", hi(W16))
        if m.get("probe_fn"):  # ED2: 지금 장의 이동 핸들러가 받아 주는 지명만 live 표에 거른다(서장엔 이슈타 없음 — 마스터 11-30 「목록에서 숨김」)
            a.addiu("sp", "sp", -16)
            _sw(a, "ra", 0, "sp")
            _sw(a, "t3", 4, "sp")
            _sw(a, "t5", 8, "sp")
            a.emit(_jal(X.get("pfilter", 0)))
            a.nop()
            _lw(a, "ra", 0, "sp")
            _lw(a, "t3", 4, "sp")
            _lw(a, "t5", 8, "sp")
            a.nop()
            a.addiu("sp", "sp", 16)
        pk_ = "live" if m.get("probe_fn") else "pids"
        a.lui("t6", hi(X.get(pk_, 0)))
        a.addiu("t6", "t6", lo(X.get(pk_, 0)))
        _sw(a, "t6", lo(W16), "t5")
        _sw(a, "t3", lo(W20), "t5")
        a.emit(_j(m["tog_done"]))
        a.nop()
        a.label("hud_fn")  # 경험치 UP 뒤 파티 패널 다시 그리기(서브루틴 — part 1 이 508B 를 넘어서 part 0 으로 옮겼다)
        _sw_ = lambda rt, off_, base: _sw(a, rt, off_, base)  # noqa: E731
        a.addiu("sp", "sp", -0x80)
        _sw_("ra", 0x7C, "sp")
        _sw_("s0", 0x78, "sp")
        _sw_("s1", 0x74, "sp")
        a.lui("s0", hi(st["party"]))
        a.addiu("s0", "s0", lo(st["party"]))
        a.addiu("s1", "zero", 4)
        a.label("hl")
        a.lbu("t0", 0, "s0")
        a.nop()
        a.andi("t0", "t0", 0x80)
        a.bne("t0", "zero", "hs")
        a.nop()
        a.addiu("a0", "sp", 0x10)
        a.addiu("a1", "s0", 0x10)
        a.emit(_jal(m["f_memcpy"]))
        a.addiu("a2", "zero", 0x5C)
        _lw(a, "a0", 0, "s0")
        _lw(a, "a1", 4, "s0")
        _lw(a, "a2", 8, "s0")
        _lw(a, "a3", 0xC, "s0")
        a.emit(_jal(m["f_panel"]))
        a.nop()
        a.label("hs")
        a.addiu("s0", "s0", STRIDE)
        a.addiu("s1", "s1", -1)
        a.bne("s1", "zero", "hl")
        a.nop()
        _lw(a, "ra", 0x7C, "sp")
        _lw(a, "s0", 0x78, "sp")
        _lw(a, "s1", 0x74, "sp")
        a.addiu("sp", "sp", 0x80)
        a.jr("ra")
        a.nop()
        if which == 0:
            return a
        a = Asm(base2)
        # ── 토글 분기(시스템 창 확인) ──
        a.label("tog")
        a.lui("t1", hi(dbg))
        _lw(a, "t0", lo(dbg), "t1")
        a.nop()
        a.bne("t0", "zero", "tg_dbg")
        a.nop()
        a.lui("v1", hi(S + 0xF))  # 원래 두 명령
        a.lbu("v1", lo(S + 0xF), "v1")
        a.emit(_j(m["tog_next"]))
        a.nop()
        a.label("tg_dbg")
        a.andi("t1", "t0", 0xF)  # 아이템 목록 모드(2)면 고른 줄의 아이템을 지급
        a.addiu("t2", "zero", 2)
        a.bne("t1", "t2", "tg_n")
        a.nop()
        a.emit(_j(X.get("itog", 0)))
        a.nop()
        a.label("tg_n")
        a.lui("t0", hi(S + 0xF))
        a.lbu("t0", lo(S + 0xF), "t0")
        a.nop()
        a.addiu("t0", "t0", -1)  # 줄 번호 0..
        a.beq("t0", "zero", "r_fast")  # 0 = 고속이동(맨 위, 마스터 11-29) — 나머지는 한 줄씩 밀렸다
        a.nop()
        a.addiu("t0", "t0", -1)
        a.beq("t0", "zero", "r_wall")
        a.nop()
        a.addiu("t1", "zero", 1)
        a.beq("t0", "t1", "r_mon")
        a.nop()
        a.addiu("t1", "zero", 2)
        a.beq("t0", "t1", "r_exp")
        a.nop()
        a.addiu("t1", "zero", 3)
        a.beq("t0", "t1", "r_gold")
        a.nop()
        a.addiu("t1", "zero", 4)
        a.bne("t0", "t1", "no_warp")
        a.nop()
        a.emit(_j(warp_abs))  # 워프 줄(코드는 part 2 — part 1 이 508B 를 넘어서 옮겼다)
        a.nop()
        a.label("no_warp")
        a.addiu("t1", "zero", 5)
        a.bne("t0", "t1", "tg_end")
        a.nop()
        a.emit(_j(X.get("ritem", 0)))  # 아이템 줄 — 목록 모드로
        a.nop()
        a.label("tg_end")
        a.emit(_j(m["tog_done"]))
        a.nop()
        a.label("r_fast")
        a.lui("t2", hi(flags))
        _lw(a, "t3", lo(flags), "t2")
        a.nop()
        a.emit(_i(0x0E, REG["t3"], REG["t3"], 4))  # xori 4
        _sw(a, "t3", lo(flags), "t2")
        a.emit(_j(m["tog_done"]))
        a.nop()
        a.label("r_wall")
        a.lui("t2", hi(flags))
        _lw(a, "t3", lo(flags), "t2")
        a.nop()
        a.emit(_i(0x0E, REG["t3"], REG["t3"], 1))  # xori 1
        _sw(a, "t3", lo(flags), "t2")
        a.emit(_j(m["tog_done"]))
        a.nop()
        a.label("r_mon")
        a.lui("t2", hi(flags))
        _lw(a, "t3", lo(flags), "t2")
        a.nop()
        a.emit(_i(0x0E, REG["t3"], REG["t3"], 2))  # xori 2
        _sw(a, "t3", lo(flags), "t2")
        a.emit(_j(m["tog_done"]))
        a.nop()
        a.label("r_exp")  # 누를 때마다 한 레벨분 쌓는다(마스터 12-02 누적 방식): 현재 EXP 가 든 구간의 다음 문턱 [원판 누적 문턱 cum(k) > EXP 인 최소 k]으로 올린다 — 5번 = 다음 전투 뒤 5레벨. 레벨업은 게임 원래 시점(전투 뒤)
        a.lui("t6", hi(st["party"]))
        a.addiu("t6", "t6", lo(st["party"]))
        a.addiu("t0", "zero", 4)
        a.label("xloop")
        a.emit(_i(0x25, REG["t6"], REG["t1"], 2))  # lhu t1, 2(t6) = 레벨
        a.nop()
        a.beq("t1", "zero", "xs")
        a.nop()
        a.sltiu("t2", "t1", 99)
        a.beq("t2", "zero", "xs")
        a.nop()
        a.lui("t3", hi(st["exp_table"]))
        a.addiu("t3", "t3", lo(st["exp_table"]))
        _lw(a, "t7", EXP_OFF, "t6")
        a.addu("t4", "zero", "zero")
        a.addu("t5", "zero", "zero")
        a.label("sumloop")
        _lw(a, "t8", 0, "t3")
        a.nop()
        a.addu("t4", "t4", "t8")
        a.sltu("t2", "t7", "t4")  # EXP < 누적합 이면 이 문턱이 다음 문턱
        a.bne("t2", "zero", "xfound")
        a.nop()
        a.sltiu("t2", "t5", 43)  # 원판 문턱 함수(ED1 0x8007F6BC): 표는 44칸뿐 — Lv44↑ 는 마지막 칸(T[43])을 레벨당 되풀이해 더한다
        a.beq("t2", "zero", "xna")
        a.nop()
        a.addiu("t3", "t3", 4)
        a.label("xna")
        a.addiu("t5", "t5", 1)
        a.sltiu("t2", "t5", 98)
        a.bne("t2", "zero", "sumloop")
        a.nop()
        a.beq("zero", "zero", "xs")  # 표 끝까지 넘었다(최대 레벨) — 그대로
        a.nop()
        a.label("xfound")
        _sw(a, "t4", EXP_OFF, "t6")
        a.label("xs")
        a.addiu("t6", "t6", STRIDE)
        a.addiu("t0", "t0", -1)
        a.bne("t0", "zero", "xloop")
        a.nop()
        # 파티 패널 4칸만 다시 그린다(EP 가 HUD 에 바로 반영 — 마스터 11-28). 원판 갱신 루틴(ED1 0x8003C174)을 부르면 HP·MP 를 최대로 채워 버려서
        # (실측: 169→343) 그 루프에서 「멤버 구조체 → 패널 그리기」 호출만 베낀다: 구조체 앞 16B 는 레지스터, 뒤 0x5C B 는 스택 인자.
        a.emit(_jal(hud_abs))
        a.nop()
        a.emit(_j(m["tog_done"]))
        a.nop()
        a.label("r_gold")
        _add_capped(a, "dg", st["gold"], GOLD_STEP, GOLD_CAP)
        a.lui("t0", hi(st["gold"]))
        _lw(a, "a0", lo(st["gold"]), "t0")
        a.nop()
        a.emit(_jal(m["f_gold"]))  # HUD 소지금 숫자 다시 굽기(상점·전투 보상이 쓰는 호출)
        a.nop()
        a.emit(_j(m["tog_done"]))
        a.nop()

        if which == 1:
            return a
        a = Asm(base3)
        # ── 창 그리기: 디버그 모드면 우리 줄을 VRAM 에 굽는다(원래 함수와 같은 호출) ──
        a.label("draw")
        a.lui("t1", hi(dbg))
        _lw(a, "t0", lo(dbg), "t1")
        a.nop()
        a.bne("t0", "zero", "dr_dbg")
        a.nop()
        a.addiu("sp", "sp", -0x48)  # 원래 첫 명령
        a.emit(_j(m["draw_next"]))
        a.nop()
        a.label("dr_dbg")
        a.andi("t1", "t0", 0xF)  # 아이템 목록 모드(2)면 목록 그리기로
        a.addiu("t2", "zero", 2)
        a.bne("t1", "t2", "dr_nm")
        a.nop()
        a.emit(_j(X.get("idraw", 0)))
        a.nop()
        a.label("dr_nm")
        a.addiu("sp", "sp", -0x48)
        _sw(a, "ra", 0x40, "sp")
        _sw(a, "s1", 0x3C, "sp")
        _sw(a, "s0", 0x38, "sp")
        a.addiu("a0", "zero", 0x340)
        a.addiu("a1", "zero", 0x80)
        a.addiu("a2", "zero", 0xF)
        a.addiu("t1", "zero", WIN_H)  # 창 스프라이트 높이를 7줄 틀로(시스템 창을 다시 만들 때 원판이 0x68 로 되돌린다)
        a.lui("t2", hi(m["spr_h"]))
        a.emit(_i(0x29, REG["t2"], REG["t1"], lo(m["spr_h"]) & 0xFFFF))  # sh t1
        a.emit(_jal(m["f_clear"]))
        a.addiu("a3", "zero", WIN_UNITS)
        a.addu("s1", "zero", "zero")
        a.label("dr_loop")
        a.sb("zero", 0x18, "sp")
        a.addiu("a0", "sp", 0x18)
        a.sll("t0", "s1", 4)
        a.lui("t1", hi(data_addr))
        a.addiu("t1", "t1", lo(data_addr))
        a.addu("a1", "t0", "t1")
        a.emit(_jal(m["f_cpy"]))
        a.nop()
        a.sltiu("t0", "s1", 3)  # 값이 있는 줄: 0 고속이동(비트 4) · 1 벽통과(비트 1) · 2 전투없음(비트 2)
        a.beq("t0", "zero", "dr_draw")
        a.nop()
        a.addiu("t4", "zero", 4)
        a.beq("s1", "zero", "dr_m")
        a.nop()
        a.addiu("t4", "zero", 1)
        a.addiu("t5", "zero", 1)
        a.beq("s1", "t5", "dr_m")
        a.nop()
        a.addiu("t4", "zero", 2)
        a.label("dr_m")
        a.lui("t3", hi(flags))
        _lw(a, "t2", lo(flags), "t3")
        a.nop()
        _r3(a, 0x24, "t2", "t2", "t4")  # and
        a.label("dr_have")
        a.lui("a1", hi(data_addr + 16 * len(DEBUG_ROWS) + 8))  # 꺼짐 문자열
        a.addiu("a1", "a1", lo(data_addr + 16 * len(DEBUG_ROWS) + 8))
        a.beq("t2", "zero", "dr_got")
        a.nop()
        a.lui("a1", hi(data_addr + 16 * len(DEBUG_ROWS)))  # 켜짐 문자열
        a.addiu("a1", "a1", lo(data_addr + 16 * len(DEBUG_ROWS)))
        a.label("dr_got")
        a.addiu("a0", "sp", 0x18)
        a.emit(_jal(m["f_fmt"]))
        a.nop()
        a.label("dr_draw")
        a.addiu("v0", "zero", 0x91)
        _sw(a, "v0", 0x10, "sp")
        a.addiu("a0", "zero", 0x344)
        a.sll("t0", "s1", 4)
        a.subu("t0", "t0", "s1")
        a.addiu("a1", "t0", 0x88)
        a.addiu("a2", "sp", 0x18)
        a.emit(_jal(m["f_text"]))
        a.addiu("a3", "zero", 0x90)
        a.addiu("s1", "s1", 1)
        a.sltiu("t0", "s1", len(DEBUG_ROWS))
        a.bne("t0", "zero", "dr_loop")
        a.nop()
        _lw(a, "ra", 0x40, "sp")
        _lw(a, "s1", 0x3C, "sp")
        _lw(a, "s0", 0x38, "sp")
        a.addiu("sp", "sp", 0x48)
        a.jr("ra")
        a.nop()
        if which == 2:
            return a
        a = Asm(base4)
        # ── part 3: 아이템 목록 그리기(창 지우기 → 이름 6줄을 아이템 DB 에서 그대로 읽어 굽는다) + 아이템 번호 표(앞 1B = 개수) ──
        a.label("idraw")
        a.addiu("sp", "sp", -0x48)
        _sw(a, "ra", 0x40, "sp")
        _sw(a, "s1", 0x3C, "sp")
        _sw(a, "s0", 0x38, "sp")
        a.srl("s0", "t0", 4)  # 스크롤
        a.addiu("a0", "zero", 0x340)
        a.addiu("a1", "zero", 0x80)
        a.addiu("a2", "zero", 0xF)
        a.addiu("t1", "zero", WIN_H)
        a.lui("t2", hi(m["spr_h"]))
        a.emit(_i(0x29, REG["t2"], REG["t1"], lo(m["spr_h"]) & 0xFFFF))  # sh t1
        a.emit(_jal(m["f_clear"]))
        a.addiu("a3", "zero", WIN_UNITS)
        a.addu("s1", "zero", "zero")
        a.label("il_loop")
        a.sb("zero", 0x18, "sp")
        a.addu("t2", "s0", "s1")
        a.lui("t3", hi(W16))
        _lw(a, "t3", lo(W16), "t3")
        a.nop()
        a.lbu("t4", 0, "t3")
        a.nop()
        a.sltu("t5", "t2", "t4")
        a.beq("t5", "zero", "il_draw")
        a.nop()
        a.addu("t3", "t3", "t2")
        a.lbu("t6", 1, "t3")
        a.lui("t9", hi(W20))  # 로드 지연 칸(lbu 직후엔 t6 가 옛 값) — 이 뒤에서 t6 를 쓴다
        if m.get("name_ovr"):  # 디버그 목록 전용 이름(ED1 루디아 1·2 → 마을·성문): 번호 1·2 면 t0=1
            a.addiu("t0", "t6", -1)
            a.sltiu("t0", "t0", 2)
        _lw(a, "t9", lo(W20), "t9")
        a.nop()  # 로드 지연 칸 — 없으면 beq 가 lui 값(≠0)을 읽어 항상 지명표로 간다(11-29 마스터 QA: 아이템 목록에 지명이 뜸)
        a.beq("t9", "zero", "il_item")
        a.nop()
        a.sll("t8", "t6", 4)  # 지명: 번호 × 14
        a.subu("t8", "t8", "t6")
        a.subu("t6", "t8", "t6")
        a.lui("t7", hi(m["place_tbl"]))
        a.addiu("t7", "t7", lo(m["place_tbl"]))
        if m.get("name_ovr"):  # t6 = 번호×14 → t7 = 덮는 표 − 14 면 t6+t7 = 덮는 표 + (번호−1)×14
            a.beq("t0", "zero", "ovr_skip")
            a.nop()
            a.lui("t7", hi(X.get("ovr", 0) - 14))
            a.addiu("t7", "t7", lo(X.get("ovr", 0) - 14))
            a.label("ovr_skip")
        a.branch(0x04, "zero", "zero", "il_cp")
        a.nop()
        a.label("il_item")
        a.sll("t6", "t6", 5)  # 아이템: 번호 × 32
        a.lui("t7", hi(m["item_db"]))
        a.addiu("t7", "t7", lo(m["item_db"]))
        a.label("il_cp")
        a.addu("a1", "t6", "t7")
        a.addiu("a0", "sp", 0x18)
        a.emit(_jal(m["f_cpy"]))
        a.nop()
        a.sb("zero", 0x37, "sp")
        a.label("il_draw")
        a.addiu("v0", "zero", 0x91)
        _sw(a, "v0", 0x10, "sp")
        a.addiu("a0", "zero", 0x344)
        a.sll("t0", "s1", 4)
        a.subu("t0", "t0", "s1")
        a.addiu("a1", "t0", 0x88)
        a.addiu("a2", "sp", 0x18)
        a.emit(_jal(m["f_text"]))
        a.addiu("a3", "zero", 0x90)
        a.addiu("s1", "s1", 1)
        a.sltiu("t0", "s1", ITEM_ROWS)
        a.bne("t0", "zero", "il_loop")
        a.nop()
        _lw(a, "ra", 0x40, "sp")
        _lw(a, "s1", 0x3C, "sp")
        _lw(a, "s0", 0x38, "sp")
        a.addiu("sp", "sp", 0x48)
        a.jr("ra")
        a.nop()
        if which == 3:
            return a
        a = Asm(base5)
        # ── part 4: 아이템 목록 확인(지급)·아래 스크롤·위 스크롤·목록 모드 진입 ──
        a.label("itog")  # 확인: 고른 줄(스크롤 + 커서 − 1)의 아이템을 소지품에 넣는다 — 목록은 그대로
        a.lui("t1", hi(dbg))
        _lw(a, "t0", lo(dbg), "t1")
        a.lui("t3", hi(S + 0xF))
        a.lbu("t3", lo(S + 0xF), "t3")
        a.srl("t2", "t0", 4)
        a.addiu("t3", "t3", -1)
        a.addu("t2", "t2", "t3")
        a.lui("t4", hi(W16))
        _lw(a, "t4", lo(W16), "t4")
        a.nop()
        a.lbu("t5", 0, "t4")
        a.nop()
        a.sltu("t6", "t2", "t5")
        a.beq("t6", "zero", "it_end")
        a.nop()
        a.addu("t4", "t4", "t2")
        a.lbu("a0", 1, "t4")
        a.lui("t5", hi(W20))
        _lw(a, "t5", lo(W20), "t5")
        a.nop()
        a.beq("t5", "zero", "it_item")
        a.nop()
        a.lui("t6", hi(m["warp_var"]))  # 지명 목록: 도착지 번호를 필드 루프의 이동 변수에 쓰고 메뉴를 바로 닫는다(날개 사용과 같은 길: 단계 변수 S+6 = 0, 마스터 11-29 「선택 즉시 이동」)
        a.sb("a0", lo(m["warp_var"]), "t6")
        a.lui("t7", hi(S + 6))
        a.sb("zero", lo(S + 6), "t7")
        a.lui("t1", hi(dbg))  # 디버그 창 모드도 끈다(다음에 메뉴를 열 때 라벨이 「디버그」로 남지 않게)
        _sw(a, "zero", lo(dbg), "t1")
        assert hi(sa + 6) == hi(sa + 25)
        a.emit(_jal(st.get("lamp_save", 0)))  # 워프 직전 조명 보관(a0 = 도착지 번호) — 잎 함수, t2~t5 만 쓴다
        a.nop()
        a.lui("t3", hi(sa + 6))
        a.addiu("t2", "zero", LAMP_ITERS)
        a.emit(_i(0x29, REG["t3"], REG["t2"], lo(sa + 6)))  # sh t2,(t3)
        a.branch(0x04, "zero", "zero", "it_end")
        a.nop()
        a.label("it_item")
        a.emit(_jal(m["f_additem"]))
        a.nop()
        a.label("it_end")
        a.emit(_j(m["tog_done"]))
        a.nop()
        a.label("iclamp")  # 아래로: 커서가 6 을 넘으면 6 에 두고 스크롤 +1(끝이면 그대로)
        a.sltiu("v1", "v0", ITEM_ROWS + 1)
        a.bne("v1", "zero", "ic_ok")
        a.nop()
        a.addiu("v0", "zero", ITEM_ROWS)
        a.lui("t3", hi(S + 0xF))
        a.sb("v0", lo(S + 0xF), "t3")
        a.srl("t2", "t0", 4)
        a.addiu("t2", "t2", 1)
        a.addiu("t3", "t2", ITEM_ROWS)
        a.lui("t4", hi(W16))
        _lw(a, "t4", lo(W16), "t4")
        a.nop()
        a.lbu("t4", 0, "t4")
        a.nop()
        a.sltu("t5", "t4", "t3")
        a.bne("t5", "zero", "ic_ok")
        a.nop()
        a.sll("t2", "t2", 4)
        a.ori("t2", "t2", 2)
        a.lui("t1", hi(dbg))
        _sw(a, "t2", lo(dbg), "t1")
        a.addiu("sp", "sp", -8)  # 스크롤이 바뀌었으니 이름 줄을 다시 굽는다(창 글자는 VRAM 에 한 번 구워 두므로) — ra 는 원판 함수의 것이라 지켜야 한다
        _sw(a, "ra", 0, "sp")
        a.addu("t0", "t2", "zero")
        a.emit(_jal(X.get("idraw", 0)))
        a.nop()
        _lw(a, "ra", 0, "sp")
        a.nop()
        a.addiu("sp", "sp", 8)
        a.label("ic_ok")
        a.emit(_j(m["sys_clamp_next"]))
        a.nop()
        a.label("iup")  # 위로(원판 위 이동 뒤): 커서가 0 이 되려 하면 스크롤 −1 하고 커서는 1 — 원래 명령을 이어 한다
        a.bne("v0", "zero", "iu_done")
        a.nop()
        a.lui("t1", hi(dbg))
        _lw(a, "t0", lo(dbg), "t1")
        a.nop()
        a.andi("t2", "t0", 0xF)
        a.addiu("t3", "zero", 2)
        a.bne("t2", "t3", "iu_orig")
        a.nop()
        a.srl("t2", "t0", 4)
        a.beq("t2", "zero", "iu_orig")
        a.nop()
        a.addiu("t2", "t2", -1)
        a.sll("t2", "t2", 4)
        a.ori("t2", "t2", 2)
        _sw(a, "t2", lo(dbg), "t1")
        a.addiu("sp", "sp", -8)  # 스크롤이 바뀌었으니 이름 줄을 다시 굽는다(창 글자는 VRAM 에 한 번 구워 두므로) — ra 는 원판 함수의 것이라 지켜야 한다
        _sw(a, "ra", 0, "sp")
        a.addu("t0", "t2", "zero")
        a.emit(_jal(X.get("idraw", 0)))
        a.nop()
        _lw(a, "ra", 0, "sp")
        a.nop()
        a.addiu("sp", "sp", 8)
        a.label("iu_orig")
        a.addiu("v0", "zero", 1)
        a.lui("t3", hi(S + 0xF))
        a.sb("v0", lo(S + 0xF), "t3")
        a.label("iu_done")
        a.emit(_j(m["up_next"]))
        a.nop()
        a.label("ritem")  # 아이템 줄: 목록 모드로(스크롤 0 · 커서 1)
        a.lui("t1", hi(dbg))
        a.addiu("t2", "zero", 2)
        _sw(a, "t2", lo(dbg), "t1")
        a.addiu("t3", "zero", 1)
        a.lui("t4", hi(S + 0xF))
        a.sb("t3", lo(S + 0xF), "t4")
        a.lui("t5", hi(W16))  # 아이템 목록: 번호 표 = ids · 종류 0
        a.lui("t6", hi(X.get("ids", 0)))
        a.addiu("t6", "t6", lo(X.get("ids", 0)))
        _sw(a, "t6", lo(W16), "t5")
        _sw(a, "zero", lo(W20), "t5")
        a.emit(_j(m["tog_done"]))
        a.nop()
        if which == 4:
            return a
        a = Asm(base6)
        a.label("ipage")  # 좌우(원판은 좌우를 무시하는 자리 — 방향값 v0: 4 = 왼쪽 · 8 = 오른쪽): 아이템 목록이면 한 쪽(6줄)씩 넘긴다. 커서 줄은 그대로
        a.lui("t1", hi(dbg))
        _lw(a, "t0", lo(dbg), "t1")
        a.nop()
        a.andi("t2", "t0", 0xF)
        a.addiu("t3", "zero", 2)
        a.bne("t2", "t3", "ip_done")
        a.nop()
        a.srl("t2", "t0", 4)  # 스크롤
        a.addiu("t3", "zero", 8)
        a.beq("v0", "t3", "ip_r")
        a.nop()
        a.sltiu("t4", "t2", ITEM_ROWS)  # 왼쪽: 한 쪽 앞으로(첫 쪽이면 0)
        a.addiu("t2", "t2", -ITEM_ROWS)
        a.beq("t4", "zero", "ip_set")
        a.nop()
        a.addu("t2", "zero", "zero")
        a.beq("zero", "zero", "ip_set")
        a.nop()
        a.label("ip_r")  # 오른쪽: 한 쪽 뒤로(마지막 쪽 = 개수 − 6 이 넘으면 거기에)
        a.addiu("t2", "t2", ITEM_ROWS)
        a.lui("t4", hi(W16))
        _lw(a, "t4", lo(W16), "t4")
        a.nop()
        a.lbu("t4", 0, "t4")
        a.nop()
        a.addiu("t4", "t4", -ITEM_ROWS)
        a.sltu("t5", "t4", "t2")
        a.beq("t5", "zero", "ip_set")
        a.nop()
        a.addu("t2", "t4", "zero")
        a.label("ip_set")
        a.sll("t2", "t2", 4)
        a.ori("t2", "t2", 2)
        _sw(a, "t2", lo(dbg), "t1")
        a.addiu("sp", "sp", -8)
        _sw(a, "ra", 0, "sp")
        a.addu("t0", "t2", "zero")
        a.emit(_jal(X.get("idraw", 0)))
        a.nop()
        _lw(a, "ra", 0, "sp")
        a.nop()
        a.addiu("sp", "sp", 8)
        a.label("ip_done")
        a.emit(_j(m["page_next"]))
        a.nop()
        if m.get("probe_fn"):
            # 지명 후보를 하나씩 원판 이동 함수에 「물어본다」: 상태 워드 +4 = 탐침 중(1) · +5 = 받아 줌. 핸들러 넷의 끝 호출(장면 전환 요청)은 ptail 이 가로채
            # 탐침 중이면 +5 만 켜고 돌아온다(핸들러는 끝 호출 전까지 순수 — 저장·호출 없음, 정적 확인).
            a.label("pfilter")
            a.addiu("sp", "sp", -0x28)
            _sw(a, "ra", 0x24, "sp")
            _sw(a, "s0", 0x20, "sp")
            _sw(a, "s1", 0x1C, "sp")
            _sw(a, "s2", 0x18, "sp")
            _sw(a, "s3", 0x14, "sp")
            a.lui("s0", hi(X.get("pids", 0)))
            a.addiu("s0", "s0", lo(X.get("pids", 0)))
            a.lui("s1", hi(X.get("live", 0)))
            a.addiu("s1", "s1", lo(X.get("live", 0)))
            a.lbu("s2", 0, "s0")  # 후보 개수
            a.addu("s3", "zero", "zero")  # 거른 개수
            a.lui("t0", hi(sa + 4))
            a.addiu("t1", "zero", 1)
            a.sb("t1", lo(sa + 4), "t0")  # 탐침 중
            a.label("pf_l")
            a.beq("s2", "zero", "pf_e")
            a.nop()
            a.addiu("s0", "s0", 1)
            a.lui("t0", hi(sa + 4))
            a.sb("zero", lo(sa + 5), "t0")  # 받아 줌 = 0
            a.lbu("a0", 0, "s0")
            a.emit(_jal(m["probe_fn"]))
            a.nop()
            a.lui("t0", hi(sa + 4))
            a.lbu("t1", lo(sa + 5), "t0")
            a.nop()
            a.beq("t1", "zero", "pf_n")
            a.nop()
            a.lbu("t2", 0, "s0")
            a.addiu("s3", "s3", 1)
            a.addu("t3", "s1", "s3")
            a.sb("t2", 0, "t3")  # live[개수] = 번호 (live[0] 은 개수 자리)
            a.label("pf_n")
            a.beq("zero", "zero", "pf_l")
            a.addiu("s2", "s2", -1)
            a.label("pf_e")
            a.sb("s3", 0, "s1")
            a.lui("t0", hi(sa + 4))
            a.sb("zero", lo(sa + 4), "t0")  # 탐침 끝
            _lw(a, "ra", 0x24, "sp")
            _lw(a, "s0", 0x20, "sp")
            _lw(a, "s1", 0x1C, "sp")
            _lw(a, "s2", 0x18, "sp")
            _lw(a, "s3", 0x14, "sp")
            a.nop()
            a.addiu("sp", "sp", 0x28)
            a.jr("ra")
            a.nop()
            a.label("ptail")  # 핸들러 끝 호출 자리(jal 장면 전환 요청)의 대체: 탐침 중(+4 == 1)이면 +5 만 켜고 돌아간다 · 아니면 원래 함수로
            a.lui("t0", hi(sa + 4))
            a.lbu("t1", lo(sa + 4), "t0")
            a.nop()
            a.addiu("t2", "zero", 1)
            a.bne("t1", "t2", "pt_o")
            a.nop()
            a.sb("t2", lo(sa + 5), "t0")
            a.jr("ra")
            a.nop()
            a.label("pt_o")
            a.emit(_j(m["tail_fn"]))
            a.nop()
        return a

    # 조각 길이 → 데이터 주소 → 제목 라벨 주소 → 조각 사이 주소(X)를 정한다
    code2 = gen(0x80000000, 0, 2).resolve()
    data_addr = base3 + len(code2)
    data_addr += (-data_addr) % 4
    label_addr = data_addr + 16 * len(DEBUG_ROWS) + 16  # 라벨 줄들 | 켜짐(8) | 꺼짐(8) | 제목
    l0, l3, l4, l5 = (gen(data_addr, label_addr, k).labels for k in (0, 3, 4, 5))
    code3 = gen(data_addr, label_addr, 3).resolve()
    ids_addr = base4 + len(code3)
    ids_addr += (-ids_addr) % 4
    pids_addr = ids_addr + len(ids_data)
    pids_addr += (-pids_addr) % 4
    live_addr = pids_addr + len(pids_data)
    live_addr += (-live_addr) % 4
    ovr_addr = live_addr + (len(pids_data) if m.get("probe_fn") else 0)
    ovr_addr += (-ovr_addr) % 4
    X = {
        "ovr": ovr_addr, "warp": base + 4 * l0["r_warp"], "hud": base + 4 * l0["hud_fn"],
        "idraw": base4 + 4 * l3["idraw"], "ids": ids_addr, "pids": pids_addr, "live": live_addr,
        "itog": base5 + 4 * l4["itog"], "iclamp": base5 + 4 * l4["iclamp"], "ritem": base5 + 4 * l4["ritem"],
    }
    iup = base5 + 4 * l4["iup"]
    X["ipage"] = base6 + 4 * l5["ipage"]
    if m.get("probe_fn"):
        X["pfilter"] = base6 + 4 * l5["pfilter"]
    if part in (0, 1):
        ax = gen(data_addr, label_addr, part, X)
        b_ = (base, base2)[part]
        return ax.resolve(), {k: b_ + 4 * v for k, v in ax.labels.items()}
    if part == 2:
        a2 = gen(data_addr, label_addr, 2, X)
        code2 = a2.resolve()
        pad = b"\0" * (data_addr - base3 - len(code2))
        blob = code2 + pad + labels_data + on_data + off_data + title + b"\0\0" + warp_data
        return blob, {k: base3 + 4 * v for k, v in a2.labels.items()}
    if part == 3:
        a3 = gen(data_addr, label_addr, 3, X)
        code3 = a3.resolve()
        blob = code3 + b"\0" * (ids_addr - base4 - len(code3)) + ids_data
        blob += b"\0" * (pids_addr - ids_addr - len(ids_data)) + pids_data
        if m.get("probe_fn"):
            blob += b"\0" * (live_addr - pids_addr - len(pids_data)) + b"\0" * len(pids_data)
        if m.get("name_ovr"):
            blob += b"\0" * (ovr_addr - base4 - len(blob))
            for nm in m["name_ovr"]:
                e = _kr_text(nm)
                assert len(e) <= 13, nm
                blob += e + b"\0" * (14 - len(e))
        return blob, {k: base4 + 4 * v for k, v in a3.labels.items()}
    if part == 4:
        a4 = gen(data_addr, label_addr, 4, X)
        return a4.resolve(), {**{k: base5 + 4 * v for k, v in a4.labels.items()}, "iup": iup}
    a5 = gen(data_addr, label_addr, 5, X)
    return a5.resolve(), {k: base6 + 4 * v for k, v in a5.labels.items()}


def _menu_table(ed, st, off):
    """새 문자열 표 = 원래 4줄(10B 간격) + 「디버그」(한글 코드, 0 종결). 4B 정렬로 패딩."""
    from hangul_map import encode_kr

    m = st["menu"]
    base = off(m["tbl"])
    rows = [bytes(ed[base + 10 * i : base + 10 * i + 10]) for i in range(4)]
    label = encode_kr(m["label"])
    assert len(label) <= 9, label
    rows.append(label + b"\0" * (10 - len(label)))
    tbl = b"".join(rows)
    return tbl + b"\0" * (-len(tbl) % 4)


def _patch_menu(ed, st, off, tbl_addr):
    """팝업 함수의 표 주소 · 굽는 횟수 · 창 높이를 바꾼다(원명령 먼저 단언)."""
    m = st["menu"]

    def w(addr, orig, new):
        o = off(addr)
        assert struct.unpack_from("<I", ed, o)[0] == orig, f"메뉴 패치 자리 원명령 불일치 0x{addr:08X}"
        struct.pack_into("<I", ed, o, new)

    hi_ = ((tbl_addr + 0x8000) >> 16) & 0xFFFF
    lo_ = tbl_addr & 0xFFFF
    w(m["lui"], 0x3C120000 | ((m["tbl"] + 0x8000) >> 16 & 0xFFFF), 0x3C120000 | hi_)  # lui s2,hi
    w(m["addiu"], 0x26520000 | (m["tbl"] & 0xFFFF), 0x26520000 | lo_)  # addiu s2,s2,lo
    w(m["clr_h"], 0x24070007, 0x24070009)  # 팝업 틀 그림(굽는 지우기 함수) 높이 7 → 9 단위: 틀 높이 = 8×단위+16 px 라 스프라이트 높이 0x58(88)과 같아져 아래 테두리가 그려진다(11-29). 7 단위=72px=원래 0x48, 폭도 8×6+16=64=0x40
    w(m["loop"], 0x28420004, 0x28420005)  # slti v0,v0,4 → 5
    w(m["h"], 0x24030048, 0x24030000 | m.get("h_new", 0x5A))  # addiu v1,zero,0x48 → 0x5A (ED2 는 커서 틀이 창 밖으로 삐져나와 +3 — +6 은 숨은 6번째 줄 글자가 드러난다, 마스터 11-28)
    w(m["clamp_slti"], 0x2C430005, 0x2C430006)  # sltiu v1,v0,5 → 6
    w(m["clamp_set"], 0x24020004, 0x24020005)  # addiu v0,zero,4 → 5


def item_ids(ed, st):
    """아이템 번호 목록 — 이름은 런타임에 아이템 DB(`item_db + 0x20×id`)에서 그대로 읽는다(마스터 11-28). 번호는 부팅 때 DB 를 채우는 코드에서 센다:
    ED1 = 문자열 복사(0x800CC6B0) 호출의 도착 주소 → (주소 − item_db)/0x20 · ED2 = 아이템 만들기 함수(0x80021B3C) 호출 순서 + 1(워프의 날개 = 0x2D 로 검산).
    이름 원본이 EXE 안(0x8001xxxx)이고 비어 있지 않은 것만 — 빈 이름 줄은 목록에 안 넣는다."""
    off = lambda addr: addr - 0x80010000 + 0x800  # noqa: E731
    n = len(ed) // 4
    W = struct.unpack("<%dI" % n, bytes(ed[: n * 4]))

    def regs_before(i):
        regs = {}
        for k in range(max(0, i - 8), i):
            x = W[k]
            if x >> 26 == 0x0F:
                regs[(x >> 16) & 31] = (x & 0xFFFF) << 16
            elif x >> 26 == 9:
                rt, rs = (x >> 16) & 31, (x >> 21) & 31
                if rs in regs:
                    imm = x & 0xFFFF
                    regs[rt] = regs[rs] + (imm - 0x10000 if imm >= 0x8000 else imm)
        return regs

    def named(src):
        # 이름 원본 = EXE 안 문자열(0x8001xxxx~) 이거나 부팅 때 조립되는 RAM 버퍼(ED1 0x801085C4~ · ED2 0x800E4070~ — 나이프 같은 첫 항목들 11-29 마스터 「나이프가 안 보인다」).
        # 앞의 것만 받으면 RAM 버퍼 이름 14개(ED1)·9개(ED2)가 목록에서 빠진다 — 호출은 있고 런타임 DB 이름은 비어 있지 않다(ED1 실측).
        if src is None:
            return False
        if 0x80010000 <= src < 0x800D0000:
            return ed[off(src)] != 0
        return 0x800E0000 <= src < 0x80110000

    m = st["menu"]
    ids = set()
    if st["lba"] == ED1["lba"]:  # (apply 가 st 를 복사해 넘기므로 `is` 로 못 가른다)
        j = _jal(m["f_cpy"])
        for i in range(n):
            if W[i] == j:
                r = regs_before(i)
                d, sv = r.get(4), r.get(5)
                if d is not None and m["item_db"] < d < m["item_db"] + 0x20 * 0x80 and named(sv) and (d - m["item_db"]) % 0x20 == 0:
                    ids.add((d - m["item_db"]) // 0x20)
        assert 0x4E in ids, "ED1 아이템 번호 목록에 워프의 날개(0x4E)가 없다"
    else:
        j = _jal(0x80021B3C)
        k = 0
        for i in range(n):
            if W[i] == j:
                k += 1
                if named(regs_before(i).get(5)):
                    ids.add(k)
        assert 0x2D in ids, "ED2 아이템 번호 목록에 워프의 날개(0x2D)가 없다"
    assert 8 <= len(ids) <= 200, len(ids)
    if st["lba"] == ED1["lba"]:
        assert 1 in ids, "ED1 아이템 번호 1(나이프)이 목록에 없다"
    return sorted(ids)


def _install_debug_window(ed, st, off, vab, state_addr, tbl_addr):
    """기타 팝업 「디버그」 → 시스템 창을 디버그 모드로 재사용: 확인·토글·커서 한계·그리기·제목 라벨 5곳을 가로챈다(원명령 먼저 단언)."""
    m = st["menu"]
    S = m["stk"]
    on_ = bytes(ed[off(m["on_str"]) : off(m["on_str"]) + 8])
    off_ = bytes(ed[off(m["off_str"]) : off(m["off_str"]) + 8])
    caves = []
    ids = item_ids(ed, st)
    dummy = (0x80100000,) * 6
    sizes = [len(build_menu_code(st, dummy, state_addr, on_, off_, k, ids)[0]) for k in range(6)]
    marks = []
    for need in sizes:  # 겹치지 않게 하나씩 고르고 임시로 0xFF 로 막는다
        c = pick_cave(ed, need, vab)
        ed[off(c) : off(c) + need] = b"\xff" * need
        caves.append(c)
        marks.append((off(c), need))
    for o_, n_ in marks:
        ed[o_ : o_ + n_] = bytes(n_)
    blobs, addr = [], {}
    for k in range(6):
        b_, ad_ = build_menu_code(st, tuple(caves), state_addr, on_, off_, k, ids)
        blobs.append(b_)
        addr.update(ad_)
    for c, b in zip(caves, blobs):
        co = off(c)
        sl = vab.safe_len(ed, co)
        assert sl is not None and len(b) <= sl and not any(ed[co : co + len(b)]), "디버그 창 코드 자리 부족"
        ed[co : co + len(b)] = b
    cave3 = caves[0]

    def w(addr_, orig, new):
        o = off(addr_)
        got = struct.unpack_from("<I", ed, o)[0]
        assert orig is None or got == orig, f"디버그 창 패치 자리 원명령 불일치 0x{addr_:08X}: {got:08X}"
        struct.pack_into("<I", ed, o, new)

    w(m["conf"], 0x3C020000 | hi(S + 1), _j(addr["conf"]))  # lui v0,0x8016 → j conf
    w(m["conf"] + 4, 0x90420000 | (lo(S + 1) & 0xFFFF), 0)  # lbu v0,0x53a1(v0) → nop(지연 슬롯)
    w(m["tog"], 0x3C030000 | hi(S + 0xF), _j(addr["tog"]))  # lui v1,0x8016
    w(m["tog"] + 4, 0x90630000 | (lo(S + 0xF) & 0xFFFF), 0)  # lbu v1,0x53af(v1)
    w(m["sys_clamp"], 0x2C430007, _j(addr["clamp"]))  # sltiu v1,v0,7
    o = off(m["sys_clamp"] + 4)
    assert struct.unpack_from("<I", ed, o)[0] >> 26 == 5, "커서 한계 자리 bnez 아님"
    struct.pack_into("<I", ed, o, 0)  # bnez → nop (분기는 우리 코드가 한다)
    w(m["up_site"], 0x14400004, _j(addr["iup"]))  # bnez v0,+4 → j iup (지연 슬롯 nop 그대로) — 아이템 목록 위 스크롤
    w(m["page_site"], _j(m["page_next"]), _j(addr["ipage"]))  # j (끝) → j ipage — 좌우로 아이템 목록 쪽 넘김
    for site_ in m.get("probe_tails", ()):  # 장별 이동 핸들러의 끝 호출(jal 장면 전환 요청) → ptail(탐침 중이면 호출 대신 「받아 줌」 표시)
        w(site_, _jal(m["tail_fn"]), _jal(addr["ptail"]))
    w(m["draw"], 0x27BDFFB8, _j(addr["draw"]))  # addiu sp,sp,-0x48 → j draw (be4 가 지연 슬롯)
    w(m["label_lui"], 0x3C030000 | hi(m["title_def"]), _j(addr["label"]))  # lui v1,0x800d → j label (addiu 가 지연 슬롯)
    return cave3, sum(len(b) for b in blobs)


def apply():
    """빌드 체인 끝(조사 훅 뒤)에서 부른다(제품·핫픽스 롬 모두)."""
    from common import BUILD_DIR, extract, write_user_data

    import vab

    img = os.path.join(BUILD_DIR, "Eiyuu Densetsu (KR).bin")
    off = lambda addr: addr - 0x80010000 + 0x800  # noqa: E731
    total = 0
    for name, st in (("ED1", ED1), ("ED2", ED2)):
        ed = bytearray(extract(st["lba"], st["size"], path=img))
        # 가로채기 스텁(+지우기 루틴)을 먼저 자리 잡는다 — 본 코드가 그 주소(jal)를 알아야 한다. 겹치지 않게 임시로 0xFF 로 막는다.
        menu_tbl = _menu_table(ed, st, off) if st.get("menu") else b""
        need2 = len(build_skip_stubs(st, 0x80100000, 0)[0]) + len(menu_tbl)
        cave2 = pick_cave(ed, need2, vab)
        co2 = off(cave2)
        s2 = vab.safe_len(ed, co2)
        assert s2 is not None and need2 <= s2 and not any(ed[co2 : co2 + need2])
        ed[co2 : co2 + need2] = b"\xff" * need2
        need = len(build_stub(st, 0x80100000)[0])
        cave = pick_cave(ed, need, vab)
        ed[co2 : co2 + need2] = bytes(need2)
        code, state_addr = build_stub(st, cave)
        tail, sites = build_skip_stubs(st, cave2, state_addr + 8, ed)
        menu_tbl_addr = 0
        if menu_tbl:
            menu_tbl_addr = cave2 + len(tail)
            tail = tail + menu_tbl
            _patch_menu(ed, st, off, menu_tbl_addr)
        assert len(tail) == need2
        st = {**st, "cave": cave}
        co = off(cave)
        safe = vab.safe_len(ed, co)
        assert safe is not None and len(code) <= safe, f"디버그 코드 {len(code)}B 가 자리 한계 {safe} 를 넘는다"
        assert not any(ed[co : co + len(code)]), "디버그 자리가 0 이 아니다(다른 패치와 겹침?)"
        ho = off(st["hook"])
        assert struct.unpack_from("<II", ed, ho) == st["hook_orig"], f"디버그 훅 자리 원명령 불일치({name})"
        ed[co : co + len(code)] = code
        ed[co2 : co2 + need2] = tail
        _assert_not_delay_slot(ed, co, "디버그 본 코드")
        _assert_not_delay_slot(ed, co2, "디버그 꼬리 스텁")
        if st.get("lamp"):  # 조명 보관·복원 잎 함수 둘 — 디버그 창 코드(itog)와 고속이동 스텁이 부른다(상태 워드는 0 이라 고르는 동안 막는다)
            so_ = off(state_addr)
            ed[so_ : so_ + STATE_BYTES] = b"\xff" * STATE_BYTES
            needl = len(_lamp_save_fn(0x80100000, 0, st)) + len(_lamp_fn(0x80100000, 0, st))
            cavel = pick_cave(ed, needl, vab)
            ed[so_ : so_ + STATE_BYTES] = bytes(STATE_BYTES)
            lsave = _lamp_save_fn(cavel, state_addr, st)
            lcode = lsave + _lamp_fn(cavel + len(lsave), state_addr + 8, st)
            col = off(cavel)
            assert not any(ed[col : col + len(lcode)])
            ed[col : col + len(lcode)] = lcode
            _assert_not_delay_slot(ed, col, "조명 함수")
            st = {**st, "lamp_save": cavel, "lamp_fn": cavel + len(lsave)}
        if menu_tbl:
            # ⚠ 상태 워드(16B)는 0 이라 pick_cave 가 빈 자리로 본다 — 11-28 ED1 에서 확인 코드(0x800D87D0)가 상태 워드를 덮어 디버그 플래그가
            # 쓰레기가 됐고(커서 한계·벽통과·몬스터 숨김 오작동 → 시작하자마자 시녀 대사 반복·타이틀 입력 이상) 게임이 안 됐다. 고르는 동안 0xFF 로 막는다.
            so_ = off(state_addr)
            assert not any(ed[so_ : so_ + STATE_BYTES]), "상태 워드가 0 이 아니다"
            ed[so_ : so_ + STATE_BYTES] = b"\xff" * STATE_BYTES
            _install_debug_window(ed, st, off, vab, state_addr, menu_tbl_addr)
            assert bytes(ed[so_ : so_ + STATE_BYTES]) == b"\xff" * STATE_BYTES, "디버그 창 코드가 상태 워드를 덮었다"
            ed[so_ : so_ + STATE_BYTES] = bytes(STATE_BYTES)
        patches = [("wall", st["wall_site"], st["wall_fn"])] if "wall" in sites else []
        if st.get("fast_sites"):  # 고속이동 스텁 — 자기 동굴(상태 워드는 0 이라 pick_cave 가 빈 자리로 보니 고르는 동안 0xFF 로 막는다)
            so_ = off(state_addr)
            ed[so_ : so_ + STATE_BYTES] = b"\xff" * STATE_BYTES
            need3 = len(_fast_stub(0x80100000, 0, st))
            cave3 = pick_cave(ed, need3, vab)
            ed[so_ : so_ + STATE_BYTES] = bytes(STATE_BYTES)
            fcode = _fast_stub(cave3, state_addr + 8, st, st["lamp_fn"])
            co3 = off(cave3)
            assert not any(ed[co3 : co3 + len(fcode)])
            ed[co3 : co3 + len(fcode)] = fcode
            _assert_not_delay_slot(ed, co3, "고속이동 스텁")
            sites["fast"] = cave3
            patches += [("fast", site_, st["fast_fn"]) for site_ in st["fast_sites"]]
        for key, site, fn in patches:  # 호출 자리의 jal 을 스텁으로 바꾼다(원 호출 대상을 먼저 단언)
            so = off(site)
            assert struct.unpack_from("<I", ed, so)[0] == 0x0C000000 | ((fn >> 2) & 0x03FFFFFF), (
                f"디버그 {key} 호출 자리 원명령 불일치({name} 0x{site:08X})"
            )
            struct.pack_into("<I", ed, so, 0x0C000000 | ((sites[key] >> 2) & 0x03FFFFFF))
        for k, fn in enumerate(st.get("battle_fns", ())):  # 접촉 전투 함수 진입: j 스텁 / addiu v1,zero,k (밀려난 두 명령은 스텁이 실행)
            fo = off(fn)
            struct.pack_into("<II", ed, fo, 0x08000000 | ((sites["battle"] >> 2) & 0x03FFFFFF), 0x24030000 | k)
        ed[ho : ho + 8] = struct.pack("<II", 0x08000000 | ((st["cave"] >> 2) & 0x03FFFFFF), 0)
        with open(img, "r+b") as f:
            n = write_user_data(f, st["lba"], bytes(ed), label=f"디버그 훅({name})")
        print(f"디버그 [{name}]: 코드 {len(code)}B @0x{st['cave']:08X} (한계 {safe}B), 스텁 {need2}B @0x{cave2:08X}, 훅 0x{st['hook']:08X}, 상태 0x{state_addr:08X}, 섹터 {n}개")
        total += n
    n = total
    return n


if __name__ == "__main__":
    sys.exit(0 if apply() is not None else 1)
