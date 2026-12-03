"""책 파일(`/SYSTEM/BOOKnn.BIN`)의 **쪽 구조** 읽기 — 머리 포인터 표 → 쪽 블록(머리 4B + 줄 포인터 표(BE32 파일 상대, 0 끝) + 줄 문자열(NUL 끝)).

12-03 실측(책08): 머리 `0x00~` 는 구획 포인터들이고, 쪽 포인터는 구획 레코드(12B)의 첫 워드다. 쪽 블록 = `[4B 머리][줄 포인터…][0][문자열들]`.
줄 칸은 고정 슬롯이 아니라 **포인터가 가리키는 NUL 끝 문자열**이라, 쪽 블록 안에서 문자열 길이를 다시 나누고 포인터를 고쳐 쓸 수 있다.
"""

import struct


def u32(b, o):
    return struct.unpack(">I", b[o : o + 4])[0]


def pages(b):
    """`[{at, ptrs[], end}]` — 줄 포인터 표(4 정렬 · BE32 오름차순 · 0 끝 · 첫 포인터 = 표 바로 뒤)를 가진 쪽 블록. `at` = 표 시작, `end` = 마지막 문자열 NUL 뒤."""
    out = []
    n = len(b)
    o = 0
    while o + 8 <= n:
        k = o
        ptrs = []
        while k + 4 <= n:
            w = u32(b, k)
            if w == 0:
                break
            if not (k < w < n) or (ptrs and w <= ptrs[-1]):
                ptrs = []
                break
            ptrs.append(w)
            k += 4
        #   머리의 구획 표도 같은 꼴이라(포인터가 레코드를 가리킨다) **가리키는 곳이 전각 글자(SJIS 선두 바이트)** 인 표만 쪽으로 친다
        if (
            ptrs
            and k + 4 <= n
            and u32(b, k) == 0
            and ptrs[0] == k + 4
            and all(0x81 <= b[w] <= 0xEF for w in ptrs)
        ):
            e = b.index(b"\0", ptrs[-1]) + 1
            out.append({"at": o, "ptrs": ptrs, "end": e})
            o = e + (-e % 4)
            continue
        o += 4
    return out


def lines(b, pg):
    return [b[p : b.index(b"\0", p)] for p in pg["ptrs"]]


def repack_all(out, data, pgs, raws):
    """책 전체를 다시 싼다 — 쪽 블록을 첫 쪽 자리부터 차례로(4 정렬) 붙여 쓰고, 머리의 쪽 포인터(쪽마다 정확히 1곳 — 전 책 179쪽 실측)를 고친다.

    `raws[n]` = n번째 쪽의 줄 바이트 목록(줄 수는 늘어도 된다). 쓸 수 있는 끝 = 원판 마지막 쪽 끝(그 뒤는 머리가 가리키는 다른 자료다).
    넘치면 넘친 바이트 수를 돌려주고 **아무것도 안 쓴다**(0 = 성공).
    """
    first, limit = pgs[0]["at"], pgs[-1]["end"]
    plan = []
    o = first
    for r in raws:
        o += -o % 4
        size = 4 * (len(r) + 1) + sum(len(x) + 1 for x in r)
        plan.append(o)
        o += size
    if o > limit:
        return o - limit
    hdr = [k for k in range(0, first, 4)]
    for g, at in zip(pgs, plan, strict=False):
        hit = [k for k in hdr if u32(data, k) == g["at"]]
        assert len(hit) == 1, (hex(g["at"]), hit)
        out[hit[0] : hit[0] + 4] = struct.pack(">I", at)
    out[first:limit] = bytes(limit - first)
    for r, at in zip(raws, plan, strict=False):
        o = at + 4 * (len(r) + 1)
        for k, x in enumerate(r):
            out[at + 4 * k : at + 4 * k + 4] = struct.pack(">I", o)
            out[o : o + len(x)] = x
            o += len(x) + 1
    return 0
