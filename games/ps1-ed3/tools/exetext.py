"""실행파일 안 낱말 표의 **재삽입 경로** — 오프셋 표를 찾아 길이 예산을 연다.

맵 대사(`SC*.DAT`)와 **컨테이너가 다르다.** 낱말(인물·아이템·마법·몬스터·지명·메뉴)은
실행파일 안에 종결 바이트로 갈린 문자열로 앉아 있고, 그 앞에 **u16 오프셋 표**가 붙어 있다.
규격은 ED4 의 대사 멤버와 **똑같다**(`scriptmap.LAYOUT_TABLE`):

```
[base]        u16 표 N개   N = 표[0] / 2      ← **첫 항목이 곧 표 자신의 길이다**
[base+2N]     문자열 풀    문자열 i = base + 표[i]
```

🔴 그 규칙을 모르는 동안 **표 자신을 문자열 하나로 세고 있었다**(2026-09-03).
   ED4 인물 표의 0번이 「１ＢＪａあがざっねふめるェアヴィン」으로 읽혔는데, 그건 표 26바이트를
   글자로 디코드한 것이었다. 그래서 조각 합(170B)이 span(160B)을 넘었고 「꼬리 공유가 있다」고
   오진했다. ⇒ **자리를 「그럴듯함」으로 넓히지 말고 규격으로 정한다.**

🔴 **길이는 「예산」이지 「고정」이 아니다.** 문자열이 연속으로 붙어 있어 하나를 늘리면 뒤가
   전부 밀리므로, **구역 전체의 총량**이 원래 풀을 넘지 않으면 된다. 짧은 이름에서
   빌려 긴 이름에 쓸 수 있다. 넘으면 거절한다 — 뒤에 무엇이 있는지 모른다.

⚠ 표를 못 찾은 구역은 **길이 고정**으로 다룬다(ED4 타이틀 메뉴 PoC 가 그 경우였다).

## 🔴 빈틈은 닻이다

표가 **안 가리키는** 문자열이 풀 안에 섞여 있다(실측: ED4 계급 표 안의 「力」 4B,
무기 표 안의 16B). 코드가 절대 주소로 그걸 가리킬 수 있으니 **아무것도 빈틈을 넘어
움직이면 안 된다.** 그래서 풀을 빈틈으로 끊어 **칸마다 따로 예산**을 본다(`chunks`).
⇒ 예산은 span 이 아니라 **칸의 합**이다.

⚠ 되읽기 검산은 **코드표를 안 본다**(`raw_string`). 미해독 한자가 낀 항목을 코드표로 읽으면
  늘 「다르다」가 나와, 정작 그 항목을 빠뜨리게 된다.
"""

import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textenc

TERM_CONT = 0x8000  # 줄바꿈으로 끝나는 문자열 — 다음 문자열이 이어서 그려진다
TERM_ZERO = 0x0000
TERM_FFFF = 0xFFFF
# ED3 아이템 표(0x96F36)의 「이름+0+접미」 한 문자열 13개 — 사피 제1~9권(#107~114·118) · 검사교본 1~3(#115~117). 원판 문자열 시작(파일 오프셋)
SERIES_ENTRIES = frozenset(0x97592 + 0x12 * i for i in range(13))
SERIES_IDX = frozenset(range(107, 119))  # 같은 12개의 표 번호(사피 제1~9권 · 검사교본 1~3)
PREFIX = 6  # 차분 앞부분 이만큼으로 후보를 좁힌다


class ExeTextError(Exception):
    pass


def is_term(w):
    """`dump_names.is_term` 과 같은 규약 — 최상위 비트가 선 코드도 종결이다."""
    return w in (TERM_ZERO, TERM_FFFF) or bool(w & 0x8000)


def is_start(data, off, pool):
    """그 자리가 **문자열의 시작**인가 — 풀의 첫 자리이거나, 바로 앞이 종결이거나.

    🔴 이게 빠지면 **가짜 표가 통과한다.** 문자열 한복판을 가리켜도 「거기서부터 읽으면
       종결이 나온다」는 늘 참이기 때문이다. 실측(2026-09-03): ED3 실행파일에서 그렇게
       걸린 표가 하나 있었는데, 항목들이 「ち切りの剣」·「の指輪」처럼 **꼬리만** 가리켰다.
       항등 재구축은 통과한다(같은 걸 도로 쓰니까) — **게이트가 엉뚱한 이유로 초록**이었다.
    """
    if off == pool:
        return True
    if off < 2 or off - 2 < pool:
        return False
    return is_term(struct.unpack_from("<H", data, off - 2)[0])


def raw_string(data, off, limit=64):
    """(코드열, 종결값) — **코드표를 안 본다.** 미해독 한자가 껴도 문자열은 문자열이다.

    🔴 재삽입은 전부 이걸로 한다. 코드표를 끼우면 「우리가 아직 못 읽는 글자」가 든 항목을
       조용히 빠뜨리게 되고, 그러면 그 자리가 통째로 밀린다.
    """
    codes = []
    p = off
    for _ in range(limit):
        if p + 1 >= len(data):
            return None, None
        v = struct.unpack_from("<H", data, p)[0]
        if is_term(v):
            return codes, v
        codes.append(v)
        p += 2
    return None, None


def string_end(data, off, limit=64):
    """종결 **바로 다음** 오프셋. 코드표는 안 본다(모르는 한자가 껴도 문자열은 문자열이다)."""
    p = off
    for _ in range(limit):
        if p + 1 >= len(data):
            return None
        if is_term(struct.unpack_from("<H", data, p)[0]):
            return p + 2
        p += 2
    return None


def read_string(data, off, cm, limit=64):
    """(코드열, 종결값) — 종결까지. 모르는 코드가 있으면 None."""
    codes = []
    while len(codes) < limit and off + 1 < len(data):
        v = struct.unpack_from("<H", data, off)[0]
        if is_term(v):
            return codes, v
        if v not in cm:
            return None, None
        codes.append(v)
        off += 2
    return None, None


def table_at(data, base, cm, min_n=4):
    """base 가 표의 시작인가 — 맞으면 N, 아니면 None. **규격으로만 판정한다.**

    1. `N = 표[0] / 2` 이고 표가 그만큼 이어진다.
    2. 항목이 **비감소**이고 전부 표 뒤(`>= N*2`)를 가리킨다.
    3. 항목이 가리키는 자리가 전부 **종결로 끝난다**, 그리고 **대부분**(≥85%) 은 코드표로
       읽힌다. ⚠ 「전부 읽힌다」로 조이면 안 된다 — 표 안에 미해독 한자가 낀 문자열이 하나만
       있어도 표가 통째로 안 보인다(실측: 그 조건 하나로 15구역 → 3구역이 됐다).
       🔴 문턱은 **0.5** 다. 0.85 로 뒀더니 ED4 지명 표(100항목)가 **67%** 라 통째로 안 보였다 —
       지명엔 우리가 아직 못 읽는 한자가 많다. 구조 쪽 조건(1·2 + 종결)이 이미 세서
       읽힘 비율은 「글자 표가 맞나」를 거드는 정도로만 쓴다.
    """
    if base + 2 > len(data):
        return None
    t0 = struct.unpack_from("<H", data, base)[0]
    if t0 % 2 or t0 < min_n * 2 or base + t0 > len(data):
        return None
    n = t0 // 2
    ent = struct.unpack_from(f"<{n}H", data, base)
    if any(ent[i] > ent[i + 1] for i in range(n - 1)) or ent[0] != t0:
        return None
    good = 0
    for x in ent:
        if base + x >= len(data) or string_end(data, base + x) is None:
            return None
        if not is_start(data, base + x, base + ent[0]):
            return None
        if read_string(data, base + x, cm)[0] is not None:
            good += 1
    return n if good >= n * 0.5 else None


def scan_tables(data, cm, min_n=4):
    """실행파일 전체에서 규격에 맞는 표를 찾는다 — 구역 라벨에 기대지 않는다.

    ⚠ 짧은 표는 우연히 맞을 수 있어 `min_n` 아래는 안 본다.
    """
    out = []
    base = 0
    while base + 2 <= len(data):
        n = table_at(data, base, cm, min_n)
        if n:
            out.append({"table": base, "base": base, "n": n})
            base += n * 2
        else:
            base += 2
    return out


# 🔴 **표가 풀에서 떨어져 있는 자리** — `scan_tables` 는 「표[0] = 표 자신의 길이」(표 = base)인
#    규격만 찾는다. 아이템 이름은 그 규격이 아니다: 표는 0x096F36 에, 오프셋의 기준(base)은
#    0x09702C(표 안쪽)에 있다. 스캐너가 못 찾자 빌드는 이 구역을 「표 없음 → 길이 고정」으로 보고
#    **통째로 건너뛰어** 화면에 일본어 아이템명이 남았다(2026-09-27 마스터 캡처 「布の服」·「短剣」).
#    찾은 법: 이름 사이 간격(6·10·16B)과 같은 차이를 가진 u16 배열을 실행파일 전체에서 훑었다.
#    항목 0~121 이 전부 문자열 시작을 가리킨다(122~130 은 0 = 빈 이름이라 안 넣는다).
#    둘째(0x09D0F6, base = 표 끝 0x09D188, 73항목)는 **소지품 창** 한 벌 — 見る/読む/使う/捨てる ·
#    수첩 목차 · 種別：/効果： 라벨 · 장비 갈래(短剣…盾) · 주문 이름 · 귀중품 설명 · 버리기 확인.
#    표를 몰라 「길이 고정」으로 보던 자리라 1자 칸에 「盾」→「방패」가 못 들어갔다(같은 찾기로 발견).
DETACHED = {"ed3": [(0x096F36, 0x09702C, 122), (0x09D0F6, 0x09D188, 73)]}

# 🔴 **인물 이름은 표가 아니라 고정폭 칸**이다 — 14B(7워드) 칸 14개: 글자 ≤6 + 0 채움 + 마지막
#    워드 0xFFFF. 칸 간격이 전부 14B 이고 어느 쪽 가리킴(u16·u32)도 없다 — 코드가 `기준 + 번호×14`
#    로 곧바로 찾는다. 상태 창 머리·대상 선택·파티 목록이 다 여기서 읽는다(「ジュリオ」 세 곳).
FIXED_SLOTS = {"ed3": [(0x096E54, 14, 7)]}  # (첫 칸, 칸 수, 칸 워드 수)


def detached_tables(data, disc):
    """[{table, base, n}] — `DETACHED` 를 **규격으로 다시 확인**하고 돌려준다(원본이 다르면 운다)."""
    out = []
    for tbl, base, n in DETACHED.get(disc, []):
        ents = struct.unpack_from(f"<{n}H", data, tbl)
        pool = base + min(ents)
        for x in ents:
            if string_end(data, base + x) is None or not is_start(data, base + x, pool):
                raise ExeTextError(f"떨어진 표 0x{tbl:X}: 0x{base + x:X} 가 문자열 시작이 아니다")
        out.append({"table": tbl, "base": base, "n": n})
    return out


def fixed_slots(data, disc):
    """[(칸 주소, 칸 워드 수, 글자 코드)] — 모양(글자 · 0 채움 · 마지막 워드)이 다르면 운다."""
    out = []
    for first, count, words in FIXED_SLOTS.get(disc, []):
        for i in range(count):
            off = first + i * words * 2
            w = struct.unpack_from(f"<{words}H", data, off)
            n = next((k for k, x in enumerate(w) if is_term(x)), None)
            if n is None or any(x != TERM_ZERO for x in w[n : words - 1]) or w[-1] != TERM_FFFF:
                raise ExeTextError(f"고정 칸 0x{off:X} 모양이 다르다: {[hex(x) for x in w]}")
            out.append((off, words, list(w[:n])))
    return out


def write_fixed_slot(data, off, words, codes):
    """칸 하나를 다시 쓴다 — 글자 뒤는 0 으로, 마지막 워드(0xFFFF)는 그대로. 넘치면 운다."""
    if len(codes) > words - 1:
        raise ExeTextError(f"고정 칸 0x{off:X}: {len(codes)}코드는 {words - 1}칸을 넘는다")
    struct.pack_into(
        f"<{words}H", data, off, *codes, *([TERM_ZERO] * (words - 1 - len(codes))), TERM_FFFF
    )


def gap_strings(data, tables, start, end):
    """[(오프셋, 코드열, 종결값)] — `[start, end)` 안에서 **어느 표도 안 가리키는** 문자열(= 빈틈의 닻).

    월드맵 장소 패널의 「ディーネ / シャリネ」 같은 것이다(마스터 실기 10-08) — 코드가 절대 주소로 읽으니 **자리·길이를 못 바꾼다**
    (`write_in_place`). 종결 바로 뒤의 종결 워드(0x0000)는 문자열 사이 간격이라 따로 안 센다.
    """
    pointed = set()
    for t in tables:
        pointed.update(t["base"] + x for x in struct.unpack_from(f"<{t['n']}H", data, t["table"]))
    out, p = [], start
    while p < end:
        codes, term = raw_string(data, p)
        if codes is None:
            break
        if codes and p not in pointed:
            out.append((p, codes, term))
        p += 2 * (len(codes) + 1)
        while p < end and is_term(struct.unpack_from("<H", data, p)[0]):
            p += 2
    return out


def write_in_place(data, off, old_codes, term, new_codes, pad_code=None):
    """문자열을 **제자리에서** 바꾼다 — 새 글이 더 짧거나 같을 때만(넘치면 운다). 종결은 원래 값.

    🔴 **남는 칸은 `pad_code`(안 보이는 스페이스)로 글자열 끝에 채운다** — 종결 뒤를 0 으로 채우면 문자열 **구조**가 원본과 달라진다
       (`글자 종결 0` → `글자 종결 0 0 0`). 월드맵 장소 패널 목록은 표를 안 보고 종결마다 다음 문자열로 이어 읽는 순차 스캔이라
       빈 문자열·낯선 구조에서 목록이 끊긴다(마스터 실기 10-08 「목록이 완전히 빔」). 채움 글자는 화면엔 안 보이고 종결 뒤 바이트는 안 건드린다.
       `pad_code=None`(옛 동작)이면 종결 뒤를 0 으로 채운다.
    """
    if len(new_codes) > len(old_codes):
        raise ExeTextError(f"제자리 0x{off:X}: {len(new_codes)}코드는 {len(old_codes)}칸을 넘는다")
    got, t = raw_string(data, off)
    if got != old_codes or t != term:
        raise ExeTextError(f"제자리 0x{off:X}: 원본이 달라졌다")
    n = len(old_codes) + 1
    gap = len(old_codes) - len(new_codes)
    if pad_code is not None:
        struct.pack_into(f"<{n}H", data, off, *new_codes, *([pad_code] * gap), term)
    else:
        struct.pack_into(f"<{n}H", data, off, *new_codes, term, *([TERM_ZERO] * gap))


# 🔴 **월드맵 장소 패널(`0x9B806~0x9C04C`)은 `0x8002` 로 끝나는 한 문자열 안에 글자·제어 코드가 섞인 구조다**(2026-10-08 `0x8001BEB4` 디스어셈블 +
#    마스터 실기 「위 칸 비고·아래 겹침·목록 빔」). 그리기 함수는 첫 패스로 `0x8002` 까지 읽으며 **최상위 비트(`0x8000`~)가 없는 코드만** 글자로 센다 —
#    `0x8000`(줄바꿈)·`0xFFFF` 같은 코드는 **제어**이고 `0x0000` 은 들여쓰기 빈 글자다(「ドルフェス ⏎ ··塔」 = 두 줄, 둘째 줄 들여 씀). 표 재구성의 칸 채움(`0xFFFF`)
#    이 문자열 한가운데 끼면 줄바꿈으로 읽혀 둘째 줄이 밀리고, 첫 단어 종결(`0x8000`)을 문자열 끝으로 보던 빈틈 한글화는 **제어 열의 길이를 바꿨다.**
#    그래서 이 구역은 **제어 코드 열(0x0000·최상위 비트 코드)을 원판 그대로 두고, 글자 런(연속한 글자 코드)만 같은 자리·같은 길이로** 바꾼다.
PANEL = {"ed3": (0x9B806, 0x9C04C)}


def is_glyph_code(w):
    """글자 코드인가 — 0 도 제어(들여쓰기)도 아닌 `0 < w < 0x8000`."""
    return 0 < w < 0x8000


def match_panel_key(codes, disc, keys):
    """코드열 → 사전 열쇠. 코드표에 없는 한자(`至` 등)가 낀 줄은 **그 자리를 와일드카드**로 보고 같은 길이·나머지 글자가 같은 열쇠를 찾는다(하나일 때만).

    예: 「冬至の路」 의 `至` 는 코드표에 없어 `�xxx` 로 읽힌다 — 정확 일치만 보면 그 줄이 일본어로 남는다(마스터 실기 10-08 「毒沼地帯」 류).
    """
    wild = textenc.decode(codes, disc, unknown="\0")
    if "\0" not in wild:
        return wild if wild in keys else None
    hits = [k for k in keys if len(k) == len(wild) and all(w == "\0" or w == c for w, c in zip(wild, k))]
    return hits[0] if len(hits) == 1 else None


def panel_units(data, start, end):
    """[[(줄 시작, 줄 단어 수)…]…] — `0x8002` 로 끝나는 문자열마다 줄 목록. 줄 = 제어 코드(최상위 비트)로 끊기는 글자·0 의 연속."""
    units, cur, p = [], [], start
    while p < end:
        w = struct.unpack_from("<H", data, p)[0]
        if w >= 0x8000:
            if w == 0x8002 and cur:
                units.append(cur)
                cur = []
            p += 2
            continue
        q = p
        while q < end and struct.unpack_from("<H", data, q)[0] < 0x8000:
            q += 2
        cur.append((p, (q - p) // 2))
        p = q
    if cur:
        units.append(cur)
    return units


def panel_line_text(data, off, n):
    """(앞 0 수, 글자 코드열, 뒤 0 수) — 한 줄의 들여쓰기·글자·꼬리."""
    ws = list(struct.unpack_from(f"<{n}H", data, off))
    a = 0
    while a < n and ws[a] == 0:
        a += 1
    b = n
    while b > a and ws[b - 1] == 0:
        b -= 1
    return a, ws[a:b], n - b


def put_panel_line(data, off, n, new_codes, indent):
    """한 줄을 **같은 칸 수** 안에서 다시 쓴다 — 왼쪽에 `indent` 칸 0(빈 글자) · 글자 · 나머지 0. 칸을 넘지 않게 `indent + 글자 ≤ n` 으로 자른다.

    들여쓰기 계산은 호출부(`centered_indents`) 몫이다 — 원판은 줄마다 0 으로 들여써 가운데 맞춘다(「ドルフェス ⏎ ··塔」)."""
    if len(new_codes) > n:
        raise ExeTextError(f"패널 0x{off:X}: {len(new_codes)}코드는 {n}칸을 넘는다")
    left = min(max(indent, 0), n - len(new_codes))
    body = [0] * left + list(new_codes) + [0] * (n - left - len(new_codes))
    struct.pack_into(f"<{n}H", data, off, *body)


def panel_structure_problems(orig, new, start, end):
    """제어 코드 열이 원판과 같나 — `[이유…]`. 최상위 비트 코드(줄바꿈·종결)의 **순서열(값)** 이 원판과 같아야 하고 영역 길이도 같아야 한다(게이트).

    칸이 모자란 줄을 늘려 뒤를 밀었으므로(`panel_relayout`) 자리는 같지 않아도 된다 — 다만 순서·값이 같아야 순차 스캔이 같은 줄을 읽는다."""
    def ctl(buf):
        return [w for w in struct.unpack_from(f"<{(end - start) // 2}H", buf, start) if w >= 0x8000]

    a, b = ctl(orig), ctl(new)
    bad = []
    if len(a) != len(b):
        bad.append(f"제어 코드 수가 다르다 ({len(a)}→{len(b)})")
    else:
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                bad.append(f"제어 코드 {i}번째가 바뀌었다 ({x:04x}→{y:04x})")
                if len(bad) >= 10:
                    break
    return bad


def panel_width_problems(data, start, end, space, row_px):
    """패널 줄 중 **화면 폭이 칸을 넘는 줄** — `[사유…]`. 폭 = 공백 6 · 글자 12 · 0 코드 0 이고, 칸을 넘으면 그 줄만 글자 간격 11px(공백 6 그대로, `tile_hook.panel_stubs`)로 센다.
    그래도 넘으면 글자가 박스 밖으로 나간다(게이트)."""
    bad = []
    for unit in panel_units(data, start, end):
        for off, n in unit:
            ws = [w for w in struct.unpack_from(f"<{n}H", data, off) if w]
            w12 = sum(6 if w == space else 12 for w in ws)
            if w12 > row_px:
                w11 = w12 - sum(1 for w in ws if w != space)
                if w11 > row_px:
                    bad.append(
                        f"0x{off:X} 줄 {len(ws)}코드 폭 {w12}px → 간격 11px {w11}px > {row_px}px"
                    )
    return bad


PANEL_TABLE = {"ed3": (0x9B6FC, 133)}  # 장소 표 — u16 항목 = 표 시작 기준 오프셋(문자열 목록 시작)


def panel_inserts(data, disc, lines_need):
    """`lines_need` = {줄 시작 오프셋: 필요한 칸 수} → [(끼울 자리, 늘 칸 수)] — 원판 칸(n)보다 많이 필요한 줄만."""
    start, end = PANEL[disc]
    out = []
    for unit in panel_units(data, start, end):
        for off, n in unit:
            need = lines_need.get(off, 0)
            if need > n:
                out.append((off + 2 * n, need - n))
    return out


def panel_strip_leads(exe, disc):
    """패널 풀 모든 줄의 **앞 0(들여쓰기 칸)을 걷어** 영역 끝 0 꼬리로 돌린다. 반환 = 되찾은 워드 수.

    엔진 스텁(`tile_hook.panel_stubs`)이 줄을 글자 수로 가운데 맞추고 0 코드 폭을 0 으로 보므로 앞 0 은 화면에 아무 영향이 없는데 풀 자리만 먹는다(11-11 조사 — 131곳 262B).
    제어 코드 열(≥0x8000)은 그대로이고, 장소 표 항목(문자열 목록 시작 오프셋)을 줄어든 만큼 고친다. 줄 안 0·꼬리 0 은 건드리지 않는다."""
    start, end = PANEL[disc]
    tab, n_ent = PANEL_TABLE[disc]
    old = bytes(exe[start:end])
    words = struct.unpack(f"<{len(old) // 2}H", old)
    new, pos = [], []  # pos[i] = 옛 워드 i 가 새 풀에서 놓이는 워드 번호
    i = 0
    while i < len(words):
        w = words[i]
        if w >= 0x8000:
            pos.append(len(new))
            new.append(w)
            i += 1
            continue
        j = i
        while j < len(words) and words[j] < 0x8000:
            j += 1
        k = i
        while j < len(words) and k < j - 1 and words[k] == 0:  # 영역 끝 꼬리 0 은 줄이 아니다 — 그대로  # 글자가 하나도 없는 줄(전부 0)은 한 칸을 남긴다
            k += 1
        for q in range(i, k):
            pos.append(len(new))
        for q in range(k, j):
            pos.append(len(new))
            new.append(words[q])
        i = j
    freed = len(words) - len(new)
    new += [0] * freed
    pos.append(len(words) - freed)  # 끝 경계
    exe[start:end] = struct.pack(f"<{len(new)}H", *new)
    for e in range(n_ent):
        v = struct.unpack_from("<H", exe, tab + 2 * e)[0]
        o = tab + v - start
        assert o % 2 == 0 and 0 <= o // 2 < len(pos), f"패널 표 {e}번이 풀 밖을 가리킨다"
        struct.pack_into("<H", exe, tab + 2 * e, start + 2 * pos[o // 2] - tab)
    return freed


def panel_relayout(exe, disc, inserts):
    """칸이 모자란 패널 줄 뒤에 빈 글자(0)를 끼워 늘린다. 뒤로 밀린 만큼 **영역 끝의 0 꼬리**를 쓰고, 장소 표 항목을 밀린 만큼 고친다.

    목록은 표를 안 보고 종결마다 다음 문자열로 이어 읽는 순차 스캔이라 중간에 칸을 끼워도 읽기엔 문제없고, 표(문자열 목록 시작 오프셋)만 밀린 만큼 맞춘다.
    """
    if not inserts:
        return 0
    start, end = PANEL[disc]
    tab, n_ent = PANEL_TABLE[disc]
    inserts = sorted(inserts)
    add = 2 * sum(e for _p, e in inserts)
    tail = 0
    while end - tail - 2 >= start and struct.unpack_from("<H", exe, end - tail - 2)[0] == 0:
        tail += 2
    if add > tail:
        raise ExeTextError(f"패널 풀 꼬리({tail}B)가 늘릴 칸({add}B)에 모자란다")

    def shift(off):  # 옛 오프셋 → 밀린 만큼
        return 2 * sum(e for p, e in inserts if p <= off)

    old = bytes(exe[start:end])
    new = bytearray()
    cur = 0
    for p, e in inserts:
        q = p - start
        new += old[cur:q] + b"\0\0" * e
        cur = q
    new += old[cur:]
    new = new[: len(old)]  # 꼬리 0 이 밀린 만큼 잘린다(위에서 충분함을 확인)
    assert len(new) == len(old)
    exe[start:end] = new
    for i in range(n_ent):
        v = struct.unpack_from("<H", exe, tab + 2 * i)[0]
        struct.pack_into("<H", exe, tab + 2 * i, v + shift(tab + v))
    return add // 2


def glued_entries(data, tables):
    """[(오프셋, [짝 오프셋…])] — 표가 가리키는데 **바로 앞이 종결이 아닌** 문자열과, 주소로 그 뒤 항목들.

    🔴 **표 바로 뒤 첫 항목은 구역 스캐너 눈에 안 보인다**(2026-09-27). 표의 마지막 워드(오프셋
       값)가 종결이 아니라서 `dump_names.strings()` 가 표와 첫 문자열을 **한 덩어리**로 읽고, 그
       덩어리엔 표 값이 섞여 있어 통째로 버린다. 그래서 표마다 첫 항목 하나씩이 게이트·UI 자리·
       「쓰는 코드」 셈에서 빠져 있었다 — `ページ`(페이지 1)·`イノシシ`·`フォルティア`·`ハチよせ`·
       `戦闘設定`. 짝 오프셋은 **갈래(kind)를 정하는 데** 쓴다 — 스캐너가 찾은 첫 짝의 구역 라벨이
       곧 이 항목의 갈래다(주소로는 앞 구역 라벨에 걸려 틀린다). ⚠ 바로 다음 짝이 빈 문자열이면
       스캐너가 안 세므로(`フォルティア` 뒤가 그랬다) 몇 개를 넘겨 준다 — `kind_of` 로 고른다.
    """
    out = []
    for t in tables:
        ents = sorted(set(struct.unpack_from(f"<{t['n']}H", data, t["table"])))
        offs = [t["base"] + x for x in ents]
        for i, off in enumerate(offs):
            if off < 2 or is_term(struct.unpack_from("<H", data, off - 2)[0]):
                continue
            if i + 1 < len(offs):
                out.append((off, offs[i + 1 : i + 6]))
    return out


def kind_of(mates, kind_at):
    """짝들 중 스캐너가 라벨을 붙인 첫 자리의 갈래 — 없으면 None."""
    return next((kind_at[m] for m in mates if kind_at.get(m)), None)


def table_of(data, offs, cm, tables=None):
    """(표 주소, base, N) — 그 구역의 문자열을 담는 표. 없으면 None.

    ⚠ **구역 근처를 뒤지지 않는다.** 라벨이 붙인 경계는 사람 눈이 정한 것이라 표의 시작과
      안 맞고(실측: ED4 인물 표는 `アヴィン` 부터인데 라벨은 `マイル` 부터였다), 표가
      풀에서 멀리 떨어져 있기도 하다. **파일 전체에서 규격에 맞는 표를 먼저 찾아 두고**
      「그 구역의 문자열을 가장 많이 담은 표」를 고른다.
    """
    if not offs:
        return None
    if tables is None:
        tables = scan_tables(data, cm)
    want = set(offs)
    best = None
    for t in tables:
        ent = struct.unpack_from(f"<{t['n']}H", data, t["table"])
        hit = len(want & {t["base"] + x for x in ent})
        if hit and (best is None or hit > best[0]):
            best = (hit, t)
    if best is None:
        return None
    t = best[1]
    return t["table"], t["base"], t["n"]


def span(data, tbl, base, n):
    """(풀 시작, 풀 끝) — 표가 가리키는 문자열이 차지한 바이트 범위."""
    ents = struct.unpack_from(f"<{n}H", data, tbl)
    lo = base + min(ents)
    hi = lo
    for x in ents:
        e = string_end(data, base + x)
        if e is not None:
            hi = max(hi, e)
    return lo, hi


# 🔴 칸 왼쪽 여유 — 어느 칸(시작 오프셋)은 **앞의 비는 워드**를 풀에 더 쓸 수 있다. ED3 전투 UI 표의 「퇴각할까요?」·「대열…」 칸(0xA1398, 48B)은 한글 문안이 한 워드 모자랐는데,
#   바로 앞 필드 square 창 덩어리(0xA135C~)가 가운데 정렬로 29워드만 써서 **0xA1396 한 워드가 빈다**(`build.SQUARE`) — 문안을 줄이지 않고(마스터 규칙 3-6) 그 워드를 칸에 붙인다.
ITEM_TABLE = 0x96F36  # ED3 아이템 이름 표(파일 오프셋)
POOL_RIGHT_SLACK = {0x9748A: 14}  # {칸 시작: 오른쪽으로 더 쓸 수 있는 바이트} — 아이템 칸 둘째: 뒤 빈 이름(102) 의 안 쓰는 꼬리 14B(마지막 종결 FFFF 는 원판 그대로 둔다 — 항등 재구축)(정본 지팡이 띄어쓰기 11-29)
POOL_LEFT_SLACK = {0xA1398: 2, 0x9703E: 16, 0x9748A: 18}  # 아이템 칸 둘: 앞 더미 꼬리(16B) · 빈 이름 86 자리(18B) — build.py 표 처리 참조  # {칸 시작: 왼쪽으로 더 쓸 수 있는 바이트}


def chunks(data, tbl, base, n):
    """[(시작, 끝, [옛 시작…])] — 풀을 **빈틈으로 끊어** 예산 칸을 나눈다.

    🔴 **빈틈은 닻이다.** 표가 안 가리키는 문자열이 풀 안에 섞여 있다(실측: ED4 계급 표
       안의 「力」 4B, 무기 표 안의 16B). 코드가 절대 주소로 그걸 가리킬 수 있으니
       **아무것도 빈틈을 넘어 움직이면 안 된다.** 칸마다 따로 예산을 잡는다.
    """
    starts = sorted(set(struct.unpack_from(f"<{n}H", data, tbl)))
    out, cur = [], []
    prev_end = None
    for x in starts:
        off = base + x
        end = string_end(data, off)
        if end is None:
            raise ExeTextError(f"0x{off:X} 가 종결로 안 끝난다")
        if prev_end is not None and off != prev_end:
            out.append((cur[0][0], prev_end, [o for o, _ in cur]))
            cur = []
        cur.append((off, end))
        prev_end = end
    if cur:
        out.append((cur[0][0], prev_end, [o for o, _ in cur]))
    return [(lo - POOL_LEFT_SLACK.get(lo, 0), hi + POOL_RIGHT_SLACK.get(lo, 0), st) for lo, hi, st in out]


def _share_tails(starts, base, want, terms, lo):
    """(풀 바이트, {옛 x: 새 x}) | None — 꼬리가 같은 이름을 한 문자열로 겹친다.

    긴 것부터 놓고, 나머지가 **이미 놓은 문자열의 꼬리(종결 포함)** 면 그 가운데를 가리킨다.
    같은 종결을 쓰는 것끼리만 겹친다. 결정적이다(길이 내림차순, 같으면 주소 순).
    """
    order = sorted((off - base for off in starts), key=lambda x: (-len(want[x]), x))
    pool, remap, placed = bytearray(), {}, []  # placed: [(codes, term, 풀 안 시작 바이트)]
    for x in order:
        codes, term = want[x], terms[x]
        hit = None
        for pc, pt, at in placed:
            if pt == term and len(pc) > len(codes) and pc[len(pc) - len(codes) :] == codes:
                hit = at + 2 * (len(pc) - len(codes))
                break
        if hit is None:
            hit = len(pool)
            placed.append((codes, term, hit))
            pool += struct.pack(f"<{len(codes)}H", *codes) + struct.pack("<H", term)
        remap[x] = lo - base + hit
    return bytes(pool), remap


def rebuild(data, tbl, base, n, new_codes, cm=None, pad_code=None):
    """표와 풀을 다시 싼다. `new_codes` 는 표 순서대로 N개.

    🔴 **표 순서가 곧 배치 순서는 아니다.** 표가 같은 문자열을 두 번 가리키기도 하므로
       **주소 순으로 유일한 조각만** 다시 싸고 표는 그 새 자리를 가리키게 한다.
    🔴 **빈틈을 넘어 움직이지 않는다**(`chunks`) — 칸마다 따로 예산을 본다.
    🔴 종결 바이트는 **원본 것을 그대로 쓴다** — 표마다 다르고(`0x8002`·`0xFFFF`·`0x0000`)
       바꾸면 그 문안이 화면에 안 붙는다(새턴 ED3 에서 겪은 사고와 같은 종류다).
    ⚠ 같은 자리를 가리키는 항목엔 **같은 문안**을 줘야 한다 — 다르면 어느 쪽인지 정할 수 없다.

    🔴 **`pad_code` 없이 칸이 줄면 남는 자리를 `TERM_FFFF` 로 채운다 — 이게 일부 UI 목록에서
       사고를 낸다.** 실측(ED3, 2026-09-26): 시스템 설정·메시지속도 목록은 **표를 안 보고
       종결마다 다음 문자열로 이어 읽는 순차 스캔**이다. 그 목록이 참조하는 문자열 하나가
       이 표의 칸 끝에 걸려 있었는데, 문안이 짧아져 생긴 슬랙을 `TERM_FFFF`(빈 문자열
       두 개)로 채우자 순차 스캐너가 **빈 문자열 = 목록 끝**으로 읽어 4줄이 2줄로 잘렸다
       (`docs/devlog.md` 09-26 참조). `pad_code` 를 주면 슬랙을 **그 칸의 마지막 조각 자신의
       글자열**에 이어 붙여(종결 앞으로) 채운다 — 안 보이는 채움 글자(스페이스)라 화면엔
       안 보이면서 순차 스캐너 눈엔 "빈 문자열"이 아니라 "긴 문자열 하나"로 남는다.
       ⚠ **칸 안에서 빌려주는 구간(여러 조각)이면 해당 없다** — 마지막 조각에만 닿는다.
    반환: (새 바이트열, 칸마다 남은 자리 합)
    """
    if len(new_codes) != n:
        raise ExeTextError(f"조각 수가 다르다: {len(new_codes)} (표 {n})")
    ents = struct.unpack_from(f"<{n}H", data, tbl)
    want, terms = {}, {}
    for i, x in enumerate(ents):
        _, t = raw_string(data, base + x)
        if t is None:
            raise ExeTextError(f"{i}번이 종결로 안 끝난다 (0x{base + x:X})")
        codes = list(new_codes[i])
        if x in want and want[x] != codes:
            raise ExeTextError(f"같은 자리(0x{base + x:X})에 서로 다른 문안이 왔다")
        want[x], terms[x] = codes, t

    adj_last = set()
    out = bytearray(data)
    remap, slack, tail_pad = {}, 0, {}
    left_adj = False
    chunk_list = list(chunks(data, tbl, base, n))
    for ci, (lo_ext, hi, starts) in enumerate(chunk_list):
        tail_shared = False
        pool = bytearray()
        rel = {}
        for off in starts:
            x = off - base
            rel[x] = len(pool)
            pool += struct.pack(f"<{len(want[x])}H", *want[x]) + struct.pack("<H", terms[x])
        # 🔴 왼쪽 여유(`POOL_LEFT_SLACK`)는 **모자랄 때만** 쓴다 — 안 모자라면 원래 시작에 두어 배치가 그대로다(항등 재구축·옛 빌드 바이트 보존).
        lo = starts[0] if starts[0] + len(pool) <= hi else lo_ext
        for x, r in rel.items():
            remap[x] = lo - base + r
        if lo + len(pool) > hi:
            # 🔴 넘칠 때만 **꼬리 공유** — 한 이름이 다른 이름의 꼬리(종결까지)와 같으면 따로 두지 않고 그 가운데를 가리킨다
            #    (「철열쇠」 ⊂ 「강철열쇠」). 표 포인터라 가운데를 가리켜도 된다. 넘치지 않는 칸은 배치가 그대로다
            #    (그래서 지금까지의 빌드 바이트가 안 바뀐다).
            shared = _share_tails(starts, base, want, terms, lo)
            if shared is None:
                raise ExeTextError(f"예산 초과: 칸 0x{lo:X} 에 {len(pool)}B (자리는 {hi - lo}B)")
            pool, remap_part = shared
            remap.update(remap_part)
            tail_shared = True
            if lo + len(pool) > hi:
                raise ExeTextError(f"예산 초과: 칸 0x{lo:X} 에 {len(pool)}B (자리는 {hi - lo}B)")
        extra_words = (hi - lo - len(pool)) // 2
        right_adj = False
        if starts and terms[starts[-1] - base] == TERM_CONT and pad_code is None and hi + 2 <= len(data):
            c_last, _t = raw_string(data, starts[-1])
            flush = starts[-1] + 2 * len(c_last) + 2 == hi  # 원판에서 줄바꿈 문자열이 칸 끝에 딱 붙어 있다
            right_adj = flush and struct.unpack_from("<H", data, hi)[0] not in (TERM_ZERO, TERM_FFFF)  # 그 바로 뒤가 이어 읽을 문자열이다
        if right_adj:
            adj_last.add(starts[-1] - base)
        if right_adj and extra_words and not tail_shared:
            # 🔴 종결이 0x8000(줄바꿈 — 다음 문자열이 이어서 그려진다)인 문자열이 칸 끝이고 **다음 칸 첫 문자열과 맞붙어 있으면**(원판 배치) 그 붙음을 지킨다 —
            #    칸 끝에 채움(0xFFFF)이 끼면 줄바꿈 뒤를 채움으로 읽어 설명창이 멈춘다(주문 「소생」 설명 프리징, 마스터 12-07). 채움은 앞 칸과도 붙어야 하는 첫 문자열 뒤로 둔다.
            cut = (len(want[starts[0] - base]) + 1) * 2 if left_adj else 0
            pool = pool[:cut] + struct.pack(f"<{extra_words}H", *([TERM_FFFF] * extra_words)) + pool[cut:]
            for off in starts:
                x = off - base
                if rel[x] >= cut:
                    rel[x] += extra_words * 2
                remap[x] = lo - base + rel[x]
            extra_words = 0
        left_adj = False
        if pad_code is not None and extra_words and starts and not tail_shared:
            last_x = starts[-1] - base
            term_bytes = pool[-2:]
            pool = pool[:-2] + struct.pack(f"<{extra_words}H", *([pad_code] * extra_words))
            pool += term_bytes
            tail_pad[last_x] = extra_words
        out[lo : lo + len(pool)] = pool
        # 🔴 종결이 0x0000 인 문자열은 뒤 빈틈 문자열(「サフィー」+0+「第２巻」 꼴)로 **이어 읽힌다** — 남는 자리를 FFFF 로 채우면 이름이
        #    거기서 끝나 권 번호가 잘린다(10-28 검수: 사피 아홉 권이 모두 「사피」). 그 종결(0)로 채워 이어 읽히게 둔다.
        fill = TERM_ZERO if starts and terms[starts[-1] - base] == TERM_ZERO else TERM_FFFF
        for i in range(lo + len(pool), hi, 2):  # 그래도 남는 자리는 종결로 채운다
            struct.pack_into("<H", out, i, fill)
        slack += hi - lo - len(pool)
    if max(remap.values()) > 0xFFFF:
        raise ExeTextError("오프셋이 u16 을 넘었다")
    struct.pack_into(f"<{n}H", out, tbl, *(remap[x] for x in ents))

    # 🔴 되읽어 검산한다 — 「썼다」와 「다시 읽힌다」는 다른 말이다.
    back = struct.unpack_from(f"<{n}H", bytes(out), tbl)
    for i, x in enumerate(back):
        codes, term = raw_string(bytes(out), base + x)
        want_codes = list(new_codes[i]) + [pad_code] * tail_pad.get(ents[i], 0)
        if codes != want_codes or term != terms[ents[i]]:
            raise ExeTextError(f"되읽은 {i}번이 넣은 것과 다르다")
        at = base + x + 2 * len(codes) + 2
        if ents[i] in adj_last and at + 2 <= len(out) and struct.unpack_from("<H", bytes(out), at)[0] == TERM_FFFF:
            raise ExeTextError(f"{i}번이 줄바꿈(0x8000)으로 끝나는데 바로 뒤가 채움(0xFFFF)이다 — 이어 읽을 문자열이 없다(설명창 프리징)")
    return bytes(out), slack


def decode_table(data, tbl, base, n, disc):
    cm = textenc.charmap(disc)
    out = []
    for x in struct.unpack_from(f"<{n}H", data, tbl):
        codes, _ = read_string(data, base + x, cm)
        out.append(textenc.decode(codes or [], disc))
    return out


# ── CLI ─────────────────────────────────────────────────────────────────────
def survey(disc):
    """[(구역, 갈래, 표 정보 or 사유)] — 실행파일 낱말 구역의 재삽입 경로."""
    import common
    import dump_names

    cm = textenc.charmap(disc)
    lba, size = common.iso_files(disc)[dump_names.EXE[disc]]
    data = common.read_lba(disc, lba, size)
    labels = dump_names.REGIONS[disc]
    regs = dump_names.split(dump_names.regions(dump_names.strings(data, cm)), labels)
    tables = scan_tables(data, cm)
    out = []
    for r in sorted(regs, key=lambda r: r["start"]):
        kind = labels.get(r["start"], "?")
        if kind not in dump_names.WORD_KINDS:
            continue
        t = table_of(data, r["offs"], cm, tables)
        if t:
            tbl, base, n = t
            budget = sum(hi - lo for lo, hi, _ in chunks(data, tbl, base, n))
            out.append((r, kind, {"table": tbl, "base": base, "n": n, "budget": budget}))
        else:
            dl = [r["offs"][i + 1] - r["offs"][i] for i in range(len(r["offs"]) - 1)]
            fixed = dl and all(x == dl[0] for x in dl)
            out.append((r, kind, {"fixed": dl[0] if fixed else None}))
    return data, cm, out


def main():
    import argparse

    import common

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--disc", choices=common.DISC_NAMES, default="ed3")
    ap.add_argument("--check", action="store_true", help="항등 재구축이 바이트 동일한가")
    a = ap.parse_args()
    common.verify_source(a.disc)
    data, cm, rows = survey(a.disc)
    tabled = [r for r in rows if "table" in r[2]]
    fixed = [r for r in rows if r[2].get("fixed")]
    print(
        f"{a.disc}: 낱말 구역 {len(rows)} — 표(예산 자유) {len(tabled)} · "
        f"고정폭 {len(fixed)} · 미상 {len(rows) - len(tabled) - len(fixed)}"
    )
    fail = 0
    for r, kind, info in rows:
        if "table" not in info:
            note = (
                f"고정폭 {info['fixed']}B" if info.get("fixed") else "미상 (길이 고정으로 다룬다)"
            )
            print(f"  0x{r['start']:06X} {kind:7s} {len(r['offs']):4d}개 → {note}")
            continue
        tbl, base, n, budget = info["table"], info["base"], info["n"], info["budget"]
        starts = set(struct.unpack_from(f"<{n}H", data, tbl))
        used = sum(2 * len(raw_string(data, base + x)[0] or []) + 2 for x in starts)
        # ⚠ 예산은 span 이 아니라 **칸의 합**이다 — 빈틈을 넘어 못 움직이므로(`chunks`).
        print(
            f"  0x{r['start']:06X} {kind:7s} {len(r['offs']):4d}개 → 표 0x{tbl:06X} N={n:3d} "
            f"예산 {budget}B (지금 {used}B)"
        )
        if a.check:
            cur = [
                raw_string(data, base + x)[0] or [] for x in struct.unpack_from(f"<{n}H", data, tbl)
            ]
            try:
                out, slack = rebuild(data, tbl, base, n, cur, cm)
            except ExeTextError as e:
                print(f"     🔴 항등 재구축 실패: {e}")
                fail = 1
                continue
            lo, hi = span(data, tbl, base, n)
            if out[lo:hi] != data[lo:hi] or out[tbl : tbl + n * 2] != data[tbl : tbl + n * 2]:
                print("     🔴 항등 재구축이 바이트 동일이 아니다")
                fail = 1
    # 🔴 떨어진 표(`DETACHED`)·고정 칸(`FIXED_SLOTS`)도 같은 검산을 받는다 — 구역 스캐너가
    #    그 자리를 「미상」으로 보므로 위 루프만으론 **빌드가 쓰는 표가 검사 밖**이었다(09-27).
    if a.check:
        for t in detached_tables(data, a.disc):
            tbl, base, n = t["table"], t["base"], t["n"]
            cur = [
                raw_string(data, base + x)[0] or [] for x in struct.unpack_from(f"<{n}H", data, tbl)
            ]
            try:
                out, _ = rebuild(data, tbl, base, n, cur)
            except ExeTextError as e:
                print(f"     🔴 떨어진 표 0x{tbl:06X} 항등 재구축 실패: {e}")
                fail = 1
                continue
            same = out == data
            print(f"  0x{tbl:06X} 떨어진 표 N={n:3d} → 항등 재구축 {'✓' if same else '🔴'}")
            fail |= not same
        slots = fixed_slots(data, a.disc)  # 모양이 다르면 여기서 운다
        if slots:
            print(f"  고정 칸 {len(slots)} → 모양 ✓")
    if a.check and fail:
        print("  🔴 실행파일 낱말 표 — 파서가 구조를 잘못 읽고 있다")
    return fail


if __name__ == "__main__":
    sys.exit(main())
