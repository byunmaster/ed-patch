"""`PARAM.BIN` 의 설명문 두 영역을 우리 문안으로 다시 채운다.

🔴 **조각마다 시작 오프셋을 지켜야 한다.** 엔진은 NUL 을 세어 찾는 게 아니라 **오프셋으로
바로 간다** — 앞 조각이 짧아지면 뒤가 통째로 어긋난다. 실측으로 데였다(2026-08-25):
영역 총량만 맞추고 재삽입했더니 약초 설명 자리에 **`Sentinel` 의 꼬리(`el`)** 가 떴다.
우리 문안이 원문보다 124B 짧아 뒤쪽 조각이 그만큼 앞당겨졌기 때문이다.

⚠ RAM 실험이 이걸 못 잡았던 이유: 그때는 **한 조각만** 고치고 **시작 오프셋을 그대로 뒀다**.
   조각을 늘려 뒤를 먹어도 그 조각은 멀쩡했다 — 「길이가 자유롭다」로 잘못 읽은 근거다.
   **하나를 바꿔 되는 것이 전부를 바꿔도 된다는 뜻은 아니다.**

그래서 규칙은 **조각별 길이 보존**이다 — `번역 + NUL + 0 패딩`으로 **원문 조각과 같은 칸**을
차지한다. 번역이 원문 바이트를 넘으면 **그 조각은 못 넣는다**(줄이거나 포기).
⚠ **끝의 ASCII 더미(`quux`·`Sentinel`)는 건드리지 않는다** — 표의 끝 표식이다.

조판은 `typeset.wrap_desc`(9 자 × 4 행)가 정본이고, 화면 개행은 `＄`(전각 문자)다.
🔴 엔진은 16 자에서 접지만 창은 10 자쯤만 보여 준다 — 그 사이는 **그려지고도 안 보인다**.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import common as C
import hangul_map as H
import param as P
import typeset as T

AREAS = (("desc_item", P.DESC_ITEM), ("desc_spell", P.DESC_SPELL))
ITEM_GROW = 512  # 아이템 설명 영역을 앞의 빈 칸(`param.GAP` 7,140B 전부 0 — 아이템 표와 설명 사이)으로 넓힌 크기


def _only():
    """`ED_DESC_ONLY="0-65,129"` — **그 색인만** 넣는다(이분 탐색용). 없으면 전부."""
    spec = os.environ.get("ED_DESC_ONLY")
    if not spec:
        return None
    keep = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = part.split("-", 1)
            keep.update(range(int(lo), int(hi) + 1))
        else:
            keep.add(int(part))
    return keep


def table():
    """`{영역이름: {색인: 우리 문안}}`. 없으면 빈 dict."""
    keep = _only()
    out = {}
    for name, _ in AREAS:
        p = os.path.join(C.ROOT, "games", "ss-ed3", "script", f"{name}.json")
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        out[name] = {
            k: v for k, v in d.items() if k != "_doc" and (keep is None or int(k) in keep)
        }
    return out


def _area_free(b, area, kr, tbl, items=P.ITEM, ptr_off=0x40, space=None, grow=0):
    """아이템 설명 영역 — **조각 길이가 자유**다. `(bytes, 바꾼 수, 문제, 예산초과, 새 레코드 포인터 {색인: 값})`.

    🔴 **조각 시작은 아이템 레코드 끝의 BE32(`+0x40`, 아이템 표 시작 `0x1CD0` 기준 상대값)가 정한다**(10-08 읽기 BP 로 확인 —
    읽는 코드 `0x06027E4C`: 레코드 `+0x40` 값 + 표 시작 = 조각 RAM 주소). 옛 「조각마다 원문과 같은 칸」 계약은 이 포인터를
    못 찾아 세운 우회였다 — 조각을 키우고 뒤를 밀면 뒤 조각의 포인터가 옛 자리를 가리켜 빈 창이 됐다(인게임 실측).
    그래서 조각을 **빽빽이 다시 놓고** 모든 레코드의 포인터를 새 시작으로 고쳐 쓴다. 조각 순서·빈 조각(포인터가 가리키는
    빈 칸 포함)·끝 더미(`quux`…`Sentinel`)는 그대로, 길이만 자유 — 총량이 영역을 넘지 않으면 된다.
    """
    #   `grow` — 영역 앞의 빈 칸(전부 0, `param.GAP` 끝)을 그만큼 더 쓴다: 조각을 `area[0] - grow` 부터 빽빽이 놓는다(포인터가 가리키므로 자리는 자유)
    start = area[0] - grow
    assert not any(b[start : area[0]]), "설명 영역 앞 칸이 비어 있지 않다"
    size = area[1] - start
    parts = b[area[0] : area[1]].split(b"\x00")
    tail = parts[-1]
    out = bytearray()
    bad, over = [], []
    moved = {}  # 옛 조각 시작(영역 상대) → 새 시작
    emitted = {}  # 넣은 조각 바이트 → 새 시작 — **같은 문안은 한 번만 넣고 포인터를 같이 쓴다**(12-03: 줄였던 설명을 되살리니 영역이 136B 넘쳤다. 반지 계열처럼 같은 설명이 여럿이다)
    n = idx = 0
    old = 0
    for raw in parts[:-1]:
        moved[old] = len(out)
        old += len(raw) + 1
        if not raw:
            out += b"\x00"
            continue
        try:
            txt = raw.decode("shift_jis")
        except UnicodeDecodeError:
            out += raw + b"\x00"
            continue
        if txt.isascii():
            out += raw + b"\x00"
            continue
        s = kr.get(str(idx))
        idx += 1
        if s is None:
            out += raw + b"\x00"
            continue
        rows = T.wrap_desc(s, space=space)
        want = len(txt.split(T.DESC_NL))
        #   줄 수는 원문 이하로 채워 두되(옛 계약 3 — 모자라면 끝 빈 줄), 넘는 건 창 높이(`DESC_ROWS`)까지 허용한다 —
        #   「줄 수를 원문과 같게」도 포인터를 못 찾은 때의 우회였다(밀림의 원인은 줄이 아니라 시작 포인터).
        rows = rows + [""] * (want - len(rows))
        if len(rows) > T.DESC_ROWS:
            over.append((idx - 1, len(rows), T.DESC_ROWS, s))
            out += raw + b"\x00"
            continue
        enc = H.encode_kr(T.DESC_NL.join(rows), tbl)
        #   🔴 설명문은 전각만 된다 — 반각(1B) 한 자가 끼면 엔진이 2바이트 단위로 읽다 어긋난다
        if len(enc) % 2:
            bad.append(f"{idx - 1}: 반각 문자가 섞였다(홀수 바이트) — {s}")
            out += raw + b"\x00"
            continue
        n += 1
        if enc in emitted:
            moved[old - len(raw) - 1] = emitted[enc]
            continue
        emitted[enc] = moved[old - len(raw) - 1]
        out += enc + b"\x00"
    moved[old] = len(out)  # 꼬리 시작
    out += tail
    if len(out) > size:
        over.append((-1, len(out), size, f"영역 총량 초과 {len(out) - size}B"))
        return None, n, bad, over, {}
    out += b"\x00" * (size - len(out))
    #   레코드 포인터 — 조각 시작을 가리키는 값만 있어야 한다(아니면 멈춘다)
    off, st, cnt = items
    base = items[0]
    ptr = {}
    for i in range(cnt):
        at = off + i * st + ptr_off
        v = int.from_bytes(b[at : at + 4], "big")
        rel = base + v - area[0]
        if rel not in moved:
            bad.append(f"레코드 {i}: 포인터 {v:#x} 가 조각 시작이 아니다(영역 상대 {rel:#x})")
            continue
        ptr[i] = start + moved[rel] - base
    return bytes(out), n, bad, over, ptr


def _area(b, area, kr, tbl):
    """한 영역을 다시 채운다 → `(bytes, 바꾼 수, 문제, 예산초과)`.

    🔴 **엔진은 NUL 을 세어 조각을 찾는다**(순차 스캔) — 오프셋 표가 없다. 그래서
    **조각 길이는 자유**이고 지켜야 할 것은 둘뿐이다:

      1. **조각 개수** — 빈 조각(연속 NUL)까지 그대로 옮긴다. `param.descs` 는 빈 것을
         버리므로(읽기용이라 맞다) **그 목록으로 재구성하면 뒤가 통째로 밀린다.**
      2. **영역 총량** — 넘치면 다음 자료를 먹는다.

    ⚠ 셋 다 실측으로 하나씩 배웠다(2026-08-25) — 자세한 건 `docs/devlog.md`.
    """
    size = area[1] - area[0]
    parts = b[area[0] : area[1]].split(b"\x00")
    tail = parts[-1]
    out = bytearray()
    bad, over = [], []
    n = idx = 0
    for raw in parts[:-1]:
        if not raw:  # 빈 조각 — NUL 만 되돌려 놓는다 (개수가 색인이다)
            out += b"\x00"
            continue
        try:
            txt = raw.decode("shift_jis")
        except UnicodeDecodeError:
            out += raw + b"\x00"
            continue
        if txt.isascii():  # 표 끝 더미 — 그대로
            out += raw + b"\x00"
            continue
        s = kr.get(str(idx))
        idx += 1
        if s is None:
            out += raw + b"\x00"
            continue
        rows = T.wrap_desc(s)
        # 🔴 **줄 수를 원문과 같게 맞춘다.** 엔진은 조각이 아니라 **줄**을 센다 —
        #    `＄` 도 NUL 과 같은 구분자다(실측 2026-08-25: 0~8 구간에서 우리 줄이 하나
        #    모자랐더니 화면이 **정확히 한 줄 밀렸다**). 모자라면 **끝에 빈 줄**을 붙인다
        #    — 창 아래 여백이라 안 보인다. 넘치면 못 넣는다(문안을 줄여야 한다).
        want = len(txt.split(T.DESC_NL))
        if len(rows) > want:
            over.append((idx - 1, len(rows), want, s))
            out += raw + b"\x00"
            continue
        rows = rows + [""] * (want - len(rows))
        if len(rows) > T.DESC_ROWS:
            bad.append(f"{idx - 1}: {len(rows)}행 > {T.DESC_ROWS} — {s}")
        enc = H.encode_kr(T.DESC_NL.join(rows), tbl)
        #   🔴 **설명문은 전각만 된다** — 반각(1B) 한 자가 끼면 엔진이 2바이트 단위로 읽다
        #      어긋나 **뒤가 전부 깨진다**(2026-09-26 실측: 「검. 번개」의 `.` 하나로 에스페란사
        #      설명이 「[개] 효과가 $번 R다」로 나왔다). 길이 보존 검사로는 안 잡힌다.
        if len(enc) % 2:
            bad.append(f"{idx - 1}: 반각 문자가 섞였다(홀수 바이트) — {s}")
            out += raw + b"\x00"
            continue
        # 🔴 **조각마다 원문과 같은 칸을 쓴다.** 엔진은 조각 시작을 **오프셋으로** 잡으므로
        #    앞 조각이 한 바이트라도 줄면 뒤가 통째로 어긋난다(실측 2026-08-25: NUL 과 `＄`
        #    개수를 원본과 똑같이 맞춰도 밀렸다). 남는 자리는 **전각 공백**으로 채운다 —
        #    반각(0x20)은 개행 파싱을 깨고 NUL 은 조각을 늘린다.
        room = len(raw) - len(enc)
        if room < 0:
            over.append((idx - 1, len(enc), len(raw), s))
            out += raw + b"\x00"
            continue
        enc += "　".encode("shift_jis") * (room // 2) + b" " * (room % 2)
        out += enc + b"\x00"
        n += 1
    out += tail
    if len(out) > size:
        over.append((-1, len(out), size, f"영역 총량 초과 {len(out) - size}B"))
        return None, n, bad, over
    # 🔴 **남는 자리를 0 으로 채우면 안 된다.** 엔진은 NUL 을 세어 조각을 찾으므로 패딩
    #    하나하나가 **빈 조각으로 세어진다**(실측: 영역의 NUL 이 151 → 417). 전각 공백으로
    #    메워 **조각 개수를 원본 그대로** 둔다 — 어차피 표 끝(`Sentinel`) 뒤라 안 읽힌다.
    # 조각마다 칸을 지켰으니 총량은 저절로 원본과 같다.
    assert len(out) == size, (len(out), size)
    return bytes(out), n, bad, over


def patch(b, tbl, kr_tables=None, want_over=False):
    """`PARAM.BIN` 전체 → 같은 크기의 새 바이트. `(new, 바꾼 수, 문제[, 예산초과])`.

    ⚠ **예산 초과는 `문제`가 아니다** — 그 조각만 원문으로 두고 넘어간다. 빌드를 세우면
    나머지 문안까지 화면에서 못 보게 된다. 초과 목록은 `desc_budget.py` 가 따로 센다.
    """
    kr_tables = table() if kr_tables is None else kr_tables
    if not kr_tables:
        return (b, 0, [], []) if want_over else (b, 0, [])
    new = bytearray(b)
    total = 0
    bad = []
    over = []
    for name, area in AREAS:
        kr = kr_tables.get(name)
        if not kr:
            continue
        if name == "desc_item":
            seg, n, e, o, ptr = _area_free(b, area, kr, tbl, grow=ITEM_GROW)
        else:
            #   🔴 12-03: 마법 설명도 같은 길이다 — 마법 레코드(80B × 48) 끝 `+0x4C` 의 BE32(마법 표 시작 기준)가 조각 시작을 가리킨다(48 레코드 전부 실측).
            #     옛 「조각별 같은 칸」 계약은 걷는다 — 조각 길이는 자유, 영역 총량(613B)만 지킨다.
            seg, n, e, o, sptr = _area_free(b, area, kr, tbl, items=P.SPELL, ptr_off=0x4C, space=T.DESC_SPACE_SPELL)
            ptr = {}
            if seg is not None:
                for i, v in sptr.items():
                    new[P.SPELL[0] + i * P.SPELL[1] + 0x4C : P.SPELL[0] + i * P.SPELL[1] + 0x50] = v.to_bytes(4, "big")
        bad += e
        over += [(name, *x) for x in o]
        if seg is None:
            continue
        new[area[1] - len(seg) : area[1]] = seg
        for i, v in ptr.items():
            new[P.ITEM[0] + i * P.ITEM[1] + 0x40 : P.ITEM[0] + i * P.ITEM[1] + 0x44] = v.to_bytes(4, "big")
        total += n
    return (bytes(new), total, bad, over) if want_over else (bytes(new), total, bad)


def main():
    b = P.load()
    #   🔴 설명문은 **도구·마법 창**에 나간다 — 스탯 창과 같은 계열이라 0 행이 잘릴 수
    #     있다. 안전한 쪽(한 행 내린 판)으로 넣는다(`hangul_map.LOW_PATH`).
    tbl = {**H.load(), **H.load_low()}
    new, n, bad, over = patch(b, tbl, want_over=True)
    print(f"설명문 {n} 건 재삽입 · 크기 {len(new):,}B (원본 {len(b):,}B)")
    for name, area in AREAS:
        used = len(bytes(new[area[0] : area[1]]).rstrip(b"\x00"))
        print(f"  {name:<11}{used:>5,} / {area[1] - area[0]:>5,}B  여유 {area[1] - area[0] - used:>4,}B")
    for e in bad:
        print(f"  ❌ {e}")
    if over:
        print(f"\n  ⚠ 예산 초과 {len(over)} 건 — 그 조각은 **원문을 그대로 뒀다**. 문안을 줄여야 한다:")
        for name, idx, got, bud, s in over[:12]:
            print(f"     {name} {idx:>4}  {got:>3}B > {bud:>3}B   {s}")
        if len(over) > 12:
            print(f"     … 외 {len(over) - 12}")
    assert len(new) == len(b)
    print("\n✅ 길이 보존" if not bad else "\n⚠ 위 문제를 보라")


if __name__ == "__main__":
    main()
