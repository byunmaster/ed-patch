"""구역 파일(SC*.DAT)에 빠진 인물 그림 시트(C_nnn.TI3 + P_nnn.ANM)를 미리 넣는다 — 디버그 파티용(12-01 마스터 「각 장에 그림을 미리 넣어둘 공간」).

왜: 디버그로 그 장에 안 나오는 동료를 넣으면 원판은 구역 RAM 표에서 시트를 못 찾아 멈춘다(파일 없음). 지금은 쥬리오 그림으로 대신 읽지만(`FALL`) 전투에서 다 같은 얼굴이다.
구역 파일은 통째로 0x800DE840 에 올라오고(앞 0x1000 = 멤버 표 128칸) 이름으로 찾으므로 **표 뒤에 멤버를 덧붙이면** 그대로 읽힌다(RAM 오버레이로 확인 — inbox proof-1201-sheet-inject).
한계: 구역 파일이 RAM 의 다음 버퍼(0x801AC000)를 넘으면 BIOS 예외로 죽는다 — 파일 상한 `LIMIT` − `RESERVE` 를 빌드가 막는다.
무엇: ① 완성 이미지에서 구역 파일을 읽어 멤버를 덧붙인 새 파일을 만든다 ② 섹터가 늘어 제자리 불가 → 이미지 끝에 새로 쓰고(EDC·ECC) 디렉터리 레코드·PVD 크기를 고친다(`exe_relocate` 와 같은 길) ③ 옛 섹터는 0.
"""

import re
import struct

import common
from exe_relocate import _new_sector

SECTOR, USER_OFF, USER_SIZE = common.SECTOR, common.USER_OFF, common.USER_SIZE
RAM_BASE = 0x800DE840  # 구역 파일이 올라오는 자리(표 시작)
LIMIT = (
    0x801AC000 - RAM_BASE
)  # 그 뒤는 다른 버퍼(실측 — 구역 데이터 끝 뒤 0 이다가 0x801AC000 부터 빽빽)
RESERVE = 8192  # 상한 여유
TOC_SLOTS = 128  # 첫 멤버 오프셋 0x1000 = 32B × 128 (찾기 함수가 0x80 칸까지 본다)
# 휘리 · 스텔라 · 죠안나 · 바다트 먼저(마스터 12-01 지시), 나머지는 작은 시트부터.
# ⚠ 디버그 파티 칸 번호(8 휘리 · 9 바다트 · 10 스텔라 · 11 죠안나)와 게임이 읽는 시트 번호가 갈린다:
# 스텔라 = C_009(초록 머리·파란 옷) · 바다트 = C_010(파란 머리) — FALL 중단점 실측(12-01, 처음엔 10 을 스텔라로 잘못 넣어 쥬리오 대체가 남았다)
PRIORITY = (8, 9, 11, 10)


def _members(data):
    unit, ents = common.arc_parse(data)
    assert unit == 4
    return ents


def plan(pack, donors, ids=range(14)):
    """(덧붙일 {이름: 바이트}, 새 파일 크기) — 상한 안에서 우선순위대로 담는다. 못 담는 건 건너뛴다."""
    ents = _members(pack)
    have = {n for n, _, _ in ents}
    cand = {}
    for i in ids:
        sheet, anm = rf"..\TIM\C_{i:03d}.TI3", rf"..\ANM\P_{i:03d}.ANM"
        if sheet in have:
            continue
        if sheet in donors and anm in donors:
            cand[i] = (sheet, anm)
    order = [i for i in PRIORITY if i in cand] + sorted(
        (i for i in cand if i not in PRIORITY), key=lambda i: len(donors[cand[i][0]])
    )
    end = max(o + s for _, o, s in ents)
    add = {}
    n_ent = len(ents)
    for i in order:
        s, a = cand[i]
        need = (len(donors[s]) + 3) // 4 * 4 + (len(donors[a]) + 3) // 4 * 4
        if (end + need + 3) // 4 * 4 > LIMIT - RESERVE or n_ent + 2 > TOC_SLOTS:
            continue
        add[a] = donors[a]
        add[s] = donors[s]
        end += need
        n_ent += 2
    return add, (end + 3) // 4 * 4


def build_pack(pack, add):
    _unit, ents = common.arc_parse(pack)
    first = ents[0][1]
    assert first == TOC_SLOTS * 32, "표 칸 수 가정(0x1000)이 깨졌다"
    out = bytearray(pack)
    end = max(o + s for _, o, s in ents)
    pos = len(ents) * 32
    assert out[pos : pos + 32] == bytes(32), "표 끝 빈 칸이 0 이 아니다"
    for name, body in add.items():
        end = (end + 3) // 4 * 4
        out += b"\x00" * (end - len(out))
        out += body
        out[pos : pos + 20] = name.encode().ljust(20, b"\x00")
        out[pos + 20 : pos + 32] = struct.pack("<III", end // 4, len(body), 0)
        pos += 32
        end += len(body)
    out += b"\x00" * ((-len(out)) % USER_SIZE)
    # 되읽기 검산 — 원래 멤버는 바이트 그대로, 새 멤버는 넣은 그대로
    _u2, e2 = common.arc_parse(bytes(out))
    got = {n: bytes(out[o : o + s]) for n, o, s in e2}
    for n, o, s in ents:
        assert got[n] == pack[o : o + s], f"원래 멤버 {n} 가 바뀌었다"
    for n, b in add.items():
        assert got[n] == b, f"새 멤버 {n} 가 되읽은 것과 다르다"
    return bytes(out)


def donor_members(disc):
    """원본 디스크의 모든 구역 파일에서 인물 시트·ANM 을 모은다(같은 이름은 바이트가 같다)."""
    out = {}
    tree = common.iso_files(disc)
    for p in sorted(tree):
        if not re.fullmatch(r"/SCE\d/SC\d+\.DAT", p):
            continue
        lba, size = tree[p]
        data = common.read_lba(disc, lba, size)
        for n, o, s in _members(data):
            if re.search(r"(C_0\d\d\.TI3|P_0\d\d\.ANM)$", n):
                out.setdefault(n, data[o : o + s])
    return out


def inject(img, disc, path="/SCE0/SC000.DAT"):
    tree, pos = common.iso_tree(img)
    old_lba, old_size = tree[path]
    dir_lba, at = pos[path]
    with open(img, "r+b") as f:
        pack = bytearray()
        for i in range((old_size + USER_SIZE - 1) // USER_SIZE):
            f.seek((old_lba + i) * SECTOR + USER_OFF)
            pack += f.read(USER_SIZE)
        pack = bytes(pack[:old_size])
        add, size = plan(pack, donor_members(disc))
        if not add:
            raise SystemExit("🔴 시트를 하나도 못 담는다")
        if size > LIMIT - RESERVE:
            raise SystemExit(f"🔴 {path} {size:,}B 가 상한 {LIMIT - RESERVE:,}B 를 넘는다")
        new = build_pack(pack, add)
        n_old = (old_size + USER_SIZE - 1) // USER_SIZE
        for p, (lba_, size_) in tree.items():
            if p == path or size_ <= 0:
                continue
            hi_ = lba_ + (size_ + USER_SIZE - 1) // USER_SIZE
            if lba_ < old_lba + n_old and old_lba < hi_:
                raise SystemExit(f"🔴 옛 자리가 {p} 와 겹친다")
        f.seek(0, 2)
        total = f.tell() // SECTOR
        f.seek(old_lba * SECTOR)
        template = f.read(SECTOR)
        new_lba = total
        f.seek(0, 2)
        for i in range(len(new) // USER_SIZE):
            f.write(_new_sector(new_lba + i, template, new[i * USER_SIZE : (i + 1) * USER_SIZE]))
        new_total = new_lba + len(new) // USER_SIZE
        for i in range(n_old):
            f.seek((old_lba + i) * SECTOR)
            f.write(_new_sector(old_lba + i, template, bytes(USER_SIZE)))
        f.seek(dir_lba * SECTOR + USER_OFF)
        sec = bytearray(f.read(USER_SIZE))
        assert sec[at + 2 : at + 6] == struct.pack("<I", old_lba)
        sec[at + 2 : at + 6] = struct.pack("<I", new_lba)
        sec[at + 6 : at + 10] = struct.pack(">I", new_lba)
        sec[at + 10 : at + 14] = struct.pack("<I", len(new))
        sec[at + 14 : at + 18] = struct.pack(">I", len(new))
        common.write_user_data(
            f, disc, dir_lba, bytes(sec), label=f"시트 주입 — {path} 디렉터리 레코드"
        )
        f.seek(16 * SECTOR + USER_OFF)
        pvd = bytearray(f.read(USER_SIZE))
        pvd[80:84] = struct.pack("<I", new_total)
        pvd[84:88] = struct.pack(">I", new_total)
        common.write_user_data(f, disc, 16, bytes(pvd), label="시트 주입 — PVD 볼륨 크기")
    return new_lba, len(new), sorted(add), new_total
