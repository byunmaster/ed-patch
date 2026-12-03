"""기타(시스템) 서브메뉴 맨 아래 「디버그」 줄 + 디버그 창 — ED1 (마스터 11-27 「메뉴 > 기타에 디버그 창」).

기타 서브메뉴(ＳＡＶＥ·ＬＯＡＤ·시스템·전투설정) 코드 위치(ED.BIN, 11-27 emucap 쓰기 BP·헤드리스 RAM diff 로 확인):
- 커서 위·아래 `0x06042A04` — 상한 `mov #4`(0x06042A48 · 0x06042A54) → 5
- 그리기 `0x06079CB4` — 행 루프 `mov #3,r1`(0x06079D06) → 4 · 줄 문자열 표 포인터(풀 0x06079D34, 줄당 10B) · 창 틀
  `jsr 0x0607ADF0 (x=12,y=2,w=6,h=7)` 의 h(0x06079CC6) 7 → 9 타일.
  ⚠ 0x06042420 류 호출의 `mov #7,r7` 은 **다른 인자**다 — 9 로 바꾸면 하이라이트가 사라진다(11-27 실측).
- 확인(깊이 2 → 3): `0x06041734` 의 행 분기 `cmp/hi #3`(0x06041768) — 행 4 도 행 3(전투설정) 처리로 보낸다(0x06041772 `bra 0x06041776 / mov #3,r1`).
- 깊이 3 명령 매핑 `0x06042C64` 의 기타 갈래(0x06042D10~) — 행 4 → **명령 12**(엔진이 안 쓰는 번호). 명령 12 처리기 풀(0x06040D88)을 내 `dbg_tick` 으로 돌린다.
- 선택 분기 `0x06042434` — 엔진은 깊이 3 에서 **취소 키**를 이 분기로 처리한다. 창이 열려 있으면 취소 = 닫기.
⚠ 하이라이트 틀은 **깜빡인다** — 스크린샷 한 장으로 「안 그려진다」 판정하지 말 것(11-27 한 시간을 썼다).

코드 = `debug_window.py`(어셈블리 생성). 놓을 자리 = 개발용 루틴 구역(ED.BIN 0x06074BB4~0x06075280, 호출 0) — 앞쪽에 메뉴 코드, 뒤쪽 548B 에 키 조합 래퍼.
"""

import os
import sys

import common
import debug_window as W
import expand_files as X
import patch_debug_qa as Q

LOAD_BASE = 0x06028000
SHIFT2 = 0x11284  # ED2 개발용 구역 = ED1 − 이만큼(11-28 대조: 0x06074B90 → 0x0606390C)

ORIG_TAB = bytes.fromhex(
    "82728260827582640000826b826e82608263000088e988e889ec000000008949895588e0894b0000"
)  # 기타 서브메뉴 줄 표 4줄(ED1·ED2 같다 — 11-28 이미지에서 확인)

# 게임별 자리. ED2 값은 ED1 에서 함수 단위로 대조한 것(debug_window.ADDR 머리말 — 델타: 확인 +0x10EF4 · 선택 +0x1094C · 매핑 +0x10F54 · 명령 루프 +0x10EA0 · 그리기 −0x21F74).
# 그리기·서브메뉴 지우기·행 상한 등 PATCHES 는 (주소, 원본, 새 값) — 원본이 아니면(그리고 이미 새 값도 아니면) 멈춘다.
GAMES = {
    "/ED.BIN": dict(  # noqa: C408
        tab_at=0x06074BA4,  # 줄 문자열 표(5줄 × 10B) — 0x06074BA4~ 는 죽은 개발용 문자열(11-27 확인: 아무도 안 읽는다)
        open_at=0x06074BD8,  # 상태 바이트 — 열림 · 커서 · 지난 버튼 코드 · (예비)
        code_at=0x06074BDC,
        front_end=0x06075280,  # 구역 끝(11-28 키 조합 래퍼 제거 — 옛 래퍼 자리 548B 도 쓴다)
        dead=(0x06074B90, 0x06075280),
        patches=[
            (0x06042A48, "e204", "e205"),  # 커서 상한 (아래로)
            (0x06042A54, "e104", "e105"),  # 상한 넘으면 되돌리는 값
            (0x06079D06, "e103", "e104"),  # 그리기 행 루프 0..3 → 0..4
            (0x06079CC6, "e707", "e709"),  # 창 틀 높이 7 → 9 타일(5줄)
            (0x06042D06, "e103", "e105"),  # 깊이 3 명령 매핑 행 상한
            # 명령 12 처리 뒤 엔진이 구조체 +2 에 쓰는 값(`mov #1,r1` → `mov r0,r1` — 처리기 반환값 r0 를 쓴다(r1 은 엔진이 그 앞에서 주소로 덮어 쓴다): 내 창 0 · 원래 처리기 1, 12-01 거울 커서 수정): 깊이 3 의 「루트 쪽 넓은 하이라이트」를 끄고 서브메뉴 하이라이트(종류 2, 구조체 +1 줄)가 내 줄을 따라가게
            (0x06040D12, "e101", "6103"),
            # 서브메뉴 취소(깊이 2→1) 때 지우는 창 높이 7 → 9 (5번째 줄 잔상 방지)
            (0x06042420, "e707", "e709"),
            # 같은 서브메뉴(12,2,6,7)를 지우는 다른 두 자리 — 전투설정(캐릭터 고르기)에서 닫을 때·되돌아올 때(12-02 마스터 「전투설정 후 캐릭터 선택 전에 닫으면 디버그 메뉴 잔상」: 5번째 줄 아래 두 타일이 안 지워졌다)
            (0x0604246C, "e707", "e709"),
            (0x060424A6, "e707", "e709"),
            # 메뉴 제목 상자(기타·디버그·전투설정 …) 글자 y 24→22 — 상자 안쪽 18px 에 잉크 11px 가 위 5·아래 2 로 붙어 있었다(위 3·아래 4, 입장 배너와 같은 꼴 — 마스터 12-02 「2px 위」)
            (0x0607A184, "e518", "e516"),
        ],
        hook_conf=0x06041768,
        hook_sel=0x06042434,
        hook_cmd=0x06042D10,
        pool12=0x06040D88,
        pool_tab=0x06079D34,
        pool_tab2=0x06080F54,
        hl_pool=0x06080C64,
    ),
    "/ED2.BIN": dict(  # noqa: C408
        tab_at=0x06074BA4 - SHIFT2,
        open_at=0x06074BD8 - SHIFT2,
        code_at=0x06074BDC - SHIFT2,
        front_end=0x06075280 - SHIFT2,
        dead=(0x06074B90 - SHIFT2, 0x06075280 - SHIFT2),
        patches=[
            (0x060539A4, "e204", "e205"),
            (0x060539B0, "e104", "e105"),
            (0x06057D92, "e103", "e104"),
            (0x06057D52, "e707", "e709"),
            (0x06053C5A, "e103", "e105"),
            (0x06051BB2, "e101", "6103"),
            (0x0605336C, "e707", "e709"),
            (0x060533B8, "e707", "e709"),
            (0x060533F2, "e707", "e709"),
            (0x06058210, "e518", "e516"),
        ],
        hook_conf=0x0605265C,
        hook_sel=0x06053380,
        hook_cmd=0x06053C64,
        pool12=0x06051C28,
        pool_tab=0x06057DC0,
        pool_tab2=0x0605C794,
        hl_pool=0x0605C4BC,
    ),
}


for _nm, _g in GAMES.items():  # ADDR(debug_window)가 같은 값을 하나 더 들고 있다 — 갈리면 창 하이라이트 감싸개가 엉뚱한 주소를 읽는다
    assert W.ADDR[_nm]["OPEN"] == _g["open_at"] and W.ADDR[_nm]["TAB"] == _g["tab_at"], _nm
CH1_BLOCKED = frozenset(range(25, 33)) | frozenset(range(38, 48))  # 서장 장면 표(0x0606693C)가 받지 않는 장소 — 12-01 실측·점프표 환산
CHAPB = {"/ED.BIN": W.ADDR["/ED.BIN"]["ACA05"], "/ED2.BIN": 0x0609F88C}  # 장 바이트(ED2 1 = 서장) — ED1 은 무해한 아무 바이트(표가 같아 쓰이지 않는다)
PL1_LEN = 32  # 서장 번호표 칸 길이 고정 — 꼬리 조각 배치가 표 내용(d0)에 기대면 첫 배치(ROWS_ADDR 비었을 때)와 어긋난다


def _pad_pl1(b):
    assert len(b) <= PL1_LEN, len(b)
    return b.ljust(PL1_LEN, b"\0")


ROWS_ADDR = {}  # 게임별 main 라벨(`dbg_rowsx`·`dbg_close`) — blobs() 가 채우고 lw_payload() 가 쓴다(같은 길이의 값만 바뀐다)


def _lw_joint(base):
    """폰트 꼬리 한 벌(두 게임 공용 코드 + 게임별 상수 블록) — (바이트, {이름: {라벨: 주소}})."""
    import patch_debug_qa as Qa

    games = []
    for nm in ("/ED.BIN", "/ED2.BIN"):
        r = ROWS_ADDR.get(nm, (0, 0, 0, 0, 0))
        games.append((nm, Qa.CONF[nm], GAMES[nm]["open_at"], r[0], r[1], r[2], r[3] or (bytes(PL1_LEN) if nm == "/ED2.BIN" else None), r[4]))
    code, res = W.build_lw(base, games)
    for nm, *_r in games:  # 하이라이트 감싸개 조각(게임별, 자체 풀) — 공용 코드 뒤에 4B 정렬로 붙인다
        at = (base + len(code) + 3) & ~3
        code += bytes(at - base - len(code))
        hc, hl = W.build_hl(nm, at)
        code += hc
        res[nm]["dbg_hl"] = hl["dbg_hl"]
    return code, res


def _units():
    """두 꼬리 조각: 폰트 꼬리(워프·아이템) · STAT 꼬리(벽통과·물체·경험치) — 각각 ED1 사본 뒤에 ED2 사본(4B 정렬). {이름: (바이트, 라벨들)}"""
    out = {}
    st = {}
    c1, l1 = W.build_st("/ED.BIN", W.ST_BASE)
    b2 = (W.ST_BASE + len(c1) + 3) & ~3
    c2, l2 = W.build_st("/ED2.BIN", b2)
    out["st"] = (c1 + bytes(b2 - W.ST_BASE - len(c1)) + c2, {"/ED.BIN": l1, "/ED2.BIN": l2})
    c, ll = _lw_joint(W.LW_BASE)
    out["lw"] = (c, ll)
    return out


def lw_layout():
    """게임별 꼬리 조각 라벨 — `{게임: {라벨: 주소}}`(두 조각 합침)."""
    u = _units()
    return {g: {**u["lw"][1][g], **u["st"][1][g]} for g in ("/ED.BIN", "/ED2.BIN")}


def lw_payload():
    """(폰트 꼬리 바이트, STAT 꼬리 바이트)"""
    u = _units()
    return u["lw"][0], u["st"][0]


def blobs(name, c, d0):
    """(앞쪽 블롭 목록 [(주소, 바이트)], 훅 패치 목록 [(주소, 새 바이트)])."""
    g = GAMES[name]
    tab_at, open_at, code_at, front_end = g["tab_at"], g["open_at"], g["code_at"], g["front_end"]
    # 벽통과 감싸개 주소는 코드 안 라벨이라 데이터와 무관 — 먼저 한 번 짓고(풀 값 자리), 풀 토글 사이트를 데이터에 더해 다시 짓는다
    c = dict(c)
    c["plids"] = W.place_ids(name, d0)
    # 서장(장 바이트 1)에선 원판이 못 여는 지하 18곳(장소 25~32·38~47)을 목록에서 뺀 표 — ED2 만(마스터 12-01). ED1 은 같은 표.
    c["plids1"] = _pad_pl1(W.place_ids(name, d0, CH1_BLOCKED)) if name == "/ED2.BIN" else None
    pools = [(k, n) for k, n in (("wall_pool", "dbg_wall"), ("obj_pool", "dbg_objw")) if k in c]

    def pool_sites(labs, only=None):
        out = ()
        for key, lab_name in (only or pools):
            pool, orig_v = c[key]
            new_v = labs.get(lab_name, 0)
            out += tuple(
                (pool + i, W._s8(((orig_v >> (24 - 8 * i)) + (new_v >> (24 - 8 * i))) & 0xFF))
                for i in (3, 2, 1, 0)  # 바뀌는 바이트(맨 아래)가 첫 사이트여야 창이 켜짐/꺼짐을 맞게 읽는다
            )
        return out

    lw_labels = lw_layout()[name]
    c["wall_sites"] = pool_sites(lw_labels)
    c["speed_sites"] = pool_sites(lw_labels, [("speed_pool", "dbg_walk")])
    assert c["speed_sites"][0][1] != 0 or True
    tab = (ORIG_TAB + W.kr("디버그").ljust(10, b"\0"))[:50].ljust(0x34, b"\0") + bytes(
        4
    )  # 표 50B + 예비 2B + 상태 4B
    assert len(tab) == open_at - tab_at + 4
    _tmp, addr0 = W.data_blob(c, d0, front_end, b"")
    code0, _, _ = W.build(name, c, d0, code_at, open_at, addr0, 0, lw_labels["x_exp"])
    data_base = (code_at + len(code0) + 3) & ~3
    data, addr = W.data_blob(c, d0, data_base, b"")
    extra_addr = lw_labels["x_entry"]
    code, _body, lab = W.build(name, c, d0, code_at, open_at, addr, extra_addr, lw_labels["x_exp"])
    assert len(code) == len(code0)
    ROWS_ADDR[name] = (lab["dbg_rowsx"], lab["dbg_close"], addr["PLIDS"], c["plids1"], CHAPB[name])
    assert lw_layout()[name]["x_entry"] == extra_addr, "꼬리 조각 배치가 자료(ROWS_ADDR)에 따라 달라졌다 — 진입 주소가 어긋난다"
    end = data_base + len(data)
    assert end <= front_end, f"앞쪽 구역 초과: 0x{end:08X} > 0x{front_end:08X}"
    print("DBG sizes", name, "main", len(code), "data", len(data), "free", front_end - end)
    hook_sel = bytes.fromhex("d003402b" + "0009" * 6) + lab["dbg_sel"].to_bytes(4, "big") + bytes(4)
    hook_cmd = (
        bytes.fromhex("d001402b0009" + "0009")
        + lab["dbg_cmd"].to_bytes(4, "big")
        + bytes.fromhex("0009" * 6)
    )
    pool12 = lab["dbg_tick"].to_bytes(4, "big")
    assert len(hook_sel) == 24 and len(hook_cmd) == 24
    front = [(tab_at, tab), (code_at, code), (data_base, data)]
    hook_conf = (
        bytes.fromhex("d001402b00090009")
        + lab["dbg_conf"].to_bytes(4, "big")
        + bytes.fromhex("0009")
    )
    assert len(hook_conf) == 14
    for k in ("hook_conf", "hook_sel", "hook_cmd", "pool12"):
        assert g[k] % 4 == 0, f"{k} 0x{g[k]:08X}: pc 상대 풀 정렬(4B) 필요"
    hooks = [
        (g["hook_conf"], hook_conf),
        (g["hook_sel"], hook_sel),
        (g["hook_cmd"], hook_cmd),
        (g["pool12"], pool12),
        (g["pool_tab"], tab_at.to_bytes(4, "big")),
        (g["pool_tab2"], (tab_at - 10).to_bytes(4, "big")),
        (g["hl_pool"], lw_labels["dbg_hl"].to_bytes(4, "big")),
    ]
    return front, hooks, lab


def edits_for(name, mmd_cur, d0):
    """한 파일(ED.BIN/ED2.BIN)에 넣을 (오프셋, 새 바이트, 현재 바이트, 라벨) 목록. 사전조건을 여기서 확인한다."""
    g = GAMES[name]
    c = Q.CONF[name]
    front, hooks, _lab = blobs(name, c, d0)
    cur_all = mmd_cur
    edits = []
    d_lo, d_hi = g["dead"]

    def put(addr, new, label, orig=None, dead=False, ours=None):
        """사전조건: 현재 바이트가 원본이거나 이미 우리 것이어야 한다. `dead` = 개발용 루틴 구역(아무도 안 부르는 죽은 코드) —
        문안 파이프라인이 그 안의 문자열·포인터를 옮겨 놓았을 수 있어(11-27 실측: 0x06074BA4~ 한글 문자열 · 0x06074C2C 풀) 원본 대조 대신 덮어쓴다."""
        i = addr - LOAD_BASE
        o = d0[i : i + len(new)] if orig is None else orig
        cur = cur_all[i : i + len(new)]
        assert dead or cur in (o, new) or (ours is not None and ours(cur)), (
            f"{label} 0x{addr:08X}: 원본도 우리 것도 아니다 ({cur.hex()[:16]})"
        )
        edits.append((i, new, cur, label))

    for a, o, n in g["patches"]:
        assert d0[a - LOAD_BASE : a - LOAD_BASE + len(bytes.fromhex(o))] == bytes.fromhex(o), hex(a)
        put(a, bytes.fromhex(n), "기타 메뉴 패치", bytes.fromhex(o))
    for a, b in front:
        assert d_lo <= a and a + len(b) <= d_hi, f"블롭이 죽은 구역 밖: 0x{a:08X}"
        put(a, b, "디버그 창 블롭", dead=True)

    def _in_dev(cur):  # 이전 판의 우리 블롭 주소(개발용 루틴 구역 안)를 가리키면 우리 것
        return (
            len(cur) >= 4
            and d_lo <= int.from_bytes(cur[-4:] if len(cur) == 24 else cur, "big") < d_hi
        )

    for a, b in hooks:
        put(
            a,
            b,
            "디버그 창 훅",
            ours=lambda cur: (
                cur[:4] in (bytes.fromhex("d003402b"), bytes.fromhex("d001402b")) or _in_dev(cur)
            ),
        )
    return edits, front


FONT = "/11ASCII.FON"
FONT_TAIL = 2808  # 원 크기 2805 를 4B 정렬로 올린 자리 — 이 뒤 슬랙이 LWRAM 0x20298AF8 로 올라온다(11-29 실측)
STAT = "/STAT.DAT"
STAT_SIZE = 5376  # 꼬리 +5376(= LWRAM 0x2029A500). 세 번째 섹터 끝(6144)까지 올라오게 디렉터리 크기를 키운다


def apply_tail(mmd, dst, name, orig_size, tail_off, nsec, payload):
    """`name` 꼬리(+tail_off)에 payload 를 쓰고 디렉터리 크기를 nsec 섹터 끝으로 — (섹터 쓰기, 디렉터리 쓰기) 를 돌려준다."""
    import struct

    files = common.dst_files(dst, mmd)
    lba, size = files[name]
    full = nsec * common.USER_SIZE
    assert size in (orig_size, full), f"{name} 크기 {size} 가 예상 밖"
    room = full - tail_off
    assert len(payload) <= room, f"{name} 꼬리 조각 {len(payload)}B 가 슬랙 {room}B 를 넘는다"
    sec0 = tail_off // common.USER_SIZE
    cur = bytes(common.read_extent(mmd, lba + sec0, (nsec - sec0) * common.USER_SIZE))
    o = tail_off - sec0 * common.USER_SIZE
    assert cur[o : o + len(payload)] in (bytes(len(payload)), payload), f"{name} 꼬리 슬랙이 0 도 우리 것도 아니다"
    new = bytearray(cur)
    new[o : o + len(payload)] = payload
    recs = X.dir_records(mmd)
    at, dlba, dsize, elba, esize = recs[name]
    assert (elba, esize) == (lba, size)
    cur_rec = bytes(common.read_extent(mmd, dlba, dsize)[at + 10 : at + 18])
    was = struct.pack("<I", orig_size) + struct.pack(">I", orig_size)
    want = struct.pack("<I", full) + struct.pack(">I", full)
    assert cur_rec in (was, want), f"{name} 크기 필드가 원본도 우리 것도 아니다"
    return lba + sec0, bytes(new), cur, (dlba, dsize, at + 10, want, cur_rec, name)


def apply_lw(dst, mmd):
    fp, sp = lw_payload()
    return [
        apply_tail(mmd, dst, FONT, 2805, FONT_TAIL, 2, fp),
        apply_tail(mmd, dst, STAT, STAT_SIZE, STAT_SIZE, 3, sp),
    ]


def main():
    apply = "--apply" in sys.argv
    common.verify_source()
    _f, mm = common.open_image()
    dst = os.path.join(common.BUILD_DIR, os.path.basename(common.ORIG_BIN))
    files = common.dst_files(dst, mm)
    _fd, mmd = common.open_image(dst)
    todo = []
    for name in GAMES:
        lba, fsize = files[name]
        d0 = common.extract(name)
        cur_all = bytes(common.read_extent(mmd, lba, fsize))
        edits, front = edits_for(name, cur_all, d0)
        print(
            f"{name[1:]} 디버그 창: 블롭 {sum(len(b) for _a, b in front)}B · 패치 {len(edits)}곳 (앞쪽 끝 0x{front[-1][0] + len(front[-1][1]):08X})"
        )
        todo.append((name, lba, fsize, edits))
    lw = apply_lw(dst, mmd)
    print(f"  LWRAM 조각 {[len(x) for x in lw_payload()]}B → {FONT}(0x{W.LW_BASE:08X}) · {STAT}(0x{W.ST_BASE:08X})")
    mmd.close()
    _fd.close()
    if not apply:
        return
    with open(dst, "r+b") as f:
        for _name, lba, fsize, edits in todo:
            for i, new, cur, label in edits:
                if cur != new:
                    common.write_at(f, lba, fsize, i, new, label=label, expect=cur)
        for sec, new, cur, (dlba, dsize, dat, want, cur_rec, nm) in lw:
            if new != cur:
                common.write_user_data(f, sec, new, label=f"{nm} 꼬리 LWRAM 조각", expect=cur)
            if cur_rec != want:
                common.write_at(f, dlba, dsize, dat, want, label=f"{nm} 크기 키움", expect=cur_rec)
    print("  → 넣음")


if __name__ == "__main__":
    main()
