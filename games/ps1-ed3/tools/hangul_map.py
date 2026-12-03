"""한글 ↔ 글리프 자리 배정 — **커밋되는 정본**.

한글은 「원본이 안 쓰는 한자 자리를 덮어쓰고, 문안은 그 자리의 코드로 인코딩」해서 넣는다.
색인이 곧 문자 코드라(`font.py`) 자리를 정하면 그게 그대로 인코딩이 된다.

🔴 **배정은 파생물이 아니라 정본이다.** 「안 쓰는 자리」는 덤프에서 나오는데, 소재를 하나 더
   열면(새 대사 구역·새 낱말 표) 쓰는 코드가 늘어 **빈 자리 목록이 통째로 밀린다.**
   그러면 이미 넣은 문안이 **전부 다른 글자로 읽힌다.** 그래서 한 번 정하면
   `hangul_map_<disc>.json` 에 박아 두고 빌드는 그 파일만 읽는다
   (루트 `CLAUDE.md` 「제1 원칙 — 빌드는 결정적이어야 한다」).
   갱신은 `--freeze` 로 **명시적으로만**. 그때 이미 넣은 문안은 다시 구워야 한다.

🔴 **디스크마다 따로 든다.** ED3·ED4 는 코드표가 다르고(카나 탈락이 다르다) 쓰는 한자도
   달라서, 한 벌로 묶으면 한쪽이 남의 글자를 덮는다.

🔴 **자리는 「번역이 물러나게 한 한자」에서 나온다.**

폰트는 ED3 1,900 · ED4 1,990 글리프에서 끝나고, **원본이 그 중 대부분을 쓴다.** 그래서
지금 이 순간 비어 있는 자리는 **ED3 125 · ED4 119** 뿐이다. 그런데 우리가 문안을 한글로
바꾸면 그 자리에 있던 한자는 **더 이상 아무도 안 쓴다** — 자리가 그만큼 비어난다.

    지금            빈 자리 125 / 119
    대사를 다 옮기면 빈 자리 **1,219 / 1,139**   (대사 전용 한자 1,094 / 1,020)
    실행파일 낱말까지 옮기면 사실상 폰트 전체

⇒ **폰트 배열을 넓힐 필요가 없다.** `used_codes` 는 「원본이 쓰는 코드」가 아니라
   **「우리 패치 뒤에도 일본어로 남는 코드」**를 센다. 번역이 늘면 자리가 는다.

⚠ 그래서 **배정은 번역이 늘 때마다 바뀔 수 있다.** 그게 되는 이유는 `build.py` 가 매번
   **정본에서 이미지를 통째로 다시 굽기** 때문이다 — 이미 넣은 문안이 옛 배정으로 남아
   있는 일이 없다. 🔴 **배포한 뒤에는 다르다** — 한 번 내보내면 그 배정은 못 옮긴다
   (옛 패치를 깐 사람의 세이브·차분이 어긋난다). 배포 시점에 얼려 못 박는다.

⚠ **폰트 끝은 `font.font_end` 로 잰다.** 옛 `glyph_count`(빈 칸 연속 추정)는 ED3 를 5,413 로
   봤는데 **진짜는 1,900** 이다 — 그 뒤는 낱말 표와 문자열 풀이라, 거기 구우면 이름·아이템
   표를 통째로 덮어쓴다. 하마터면 그렇게 구울 뻔했다(2026-09-03).

⚠ **실행파일 꼬리의 0런은 빈 공간이 아니다**(ED3 32KB · ED4 32KB). 인게임에서 읽어 보니
   포인터가 들어 있었다 — 런타임 버퍼다(「빈 공간의 VAB 함정」과 같은 자리).

⚠ **카나·기호 대역(0x00~카나 끝)은 안 건드린다** — 시스템이 우리 덤프 밖에서 쓸 수 있다.
"""

import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import dump_names
import exetext
import font
import scriptmap
import textenc

# 한글 말고 자리를 따로 받아야 하는 글자 — **코드표에 없어서** 그렇다.
# 🔴 공백: 원본 일본어엔 띄어쓰기가 없어 표에 아예 없다(2026-09-03 ED4 PoC 에서 드러났다).
#    빈 글리프를 구우면 화면에서 12px 공백이 된다.
# 🔴 **부호를 우리가 굽는다.** 원본 코드표엔 쉼표가 **아예 없고**(일본어는 줄바꿈으로 대신한다)
#    마침표는 일본식 `。`(둥근 고리, 글리프 #2)다. 한국어 문장을 제대로 쓰려면 둘 다 있어야 한다.
#    말줄임표·물음표·느낌표까지 같이 구워 **부호를 한 벌로 맞춘다**(전각 ？！ 와 섞이면 어색하다).
#    ⚠ 폭은 안 준다 — 이 엔진은 **피치 12px 고정**이라 반각으로 그려도 한 칸을 쓴다
#      (유저 물음 2026-09-07, 인게임 실측으로 확인). 얻는 건 모양과 쉼표지 예산이 아니다.
# 🔴 마침표·쉼표는 **원본 자리를 다시 굽는다** — 코드 1(、)·2(。)가 이미 그 뜻이라 자리를
#    새로 쓸 이유가 없다. 모양만 한국식으로 바꾼다(`PUNCT`). 여기 EXTRA 는 원본에 **없는** 것만.
DEBUG_MENU_CHARS = "챕Ｕ서종/\ue050\ue051\ue052\ue053"  # 디버그 줄 이름 전용 글리프(전각 Ｕ · 챕) — 원판 글꼴에 없다
EXTRA = " "  # ⚠ 말줄임표는 마침표 셋(`...`) — 원본도 「・・・」 셋이다
PUNCT = {",": 0x01, ".": 0x02, "?": 0x04, "!": 0x05}  # 우리 부호 → 원본 코드(모양만 다시 굽는다)
# `&` `%` 는 원판 전각 글리프(＆ 0x1b · ％ 0x1a)를 그대로 쓴다(마스터 11-14 — 반각 부호는 원판 모양을 살린다). 굽지 않고 자리도 안 받는다 · 12px 전각이라 `typeset.WIDTHS` 에 없다
ORIG_FULL = {"&": 0x1B, "%": 0x1A}
PUNCT_ED3 = {"…": 0x03}  # ED3: 말줄임 「…」 = 원본 `・`(코드 3) 자리를 바닥 점 셋으로 다시 굽는다(`font.ellipsis_glyph`, 마스터 10-08)


def map_path(disc):
    return os.path.join(common.ROOT, f"hangul_map_{disc}.json")


def ksc_syllables():
    """완성형(KS X 1001) 한글 음절 2,350자 — **가나다순**(코드 순서가 곧 가나다순)."""
    out = []
    for hi in range(0xB0, 0xC9):
        for lo in range(0xA1, 0xFF):
            try:
                ch = bytes((hi, lo)).decode("euc_kr")
            except UnicodeDecodeError:
                continue
            if "가" <= ch <= "힣":
                out.append(ch)
    return out


def used_codes(disc, after_patch=True):
    """**우리 패치 뒤에도 일본어로 남는** 코드. 그게 곧 「못 쓰는 자리」다.

    `after_patch=False` 면 원본이 쓰는 코드 전부(참고용).

    ⚠ **멤버의 u16 을 통째로 세면 안 된다** — 스크립트는 바이트 스트림이라 opcode 가 코드처럼
      보인다(그렇게 셌더니 5,413 중 5,077 이 「쓰인다」로 나와 빈 자리가 336 뿐이었다).
      **파서가 문자열로 인정한 조각**만 센다.
    """
    import glossary
    import script as script_canon

    canon = script_canon.load(disc) if after_patch else {}
    words = set(glossary.flat(disc)) if after_patch else set()
    used = set(textenc.CONTROL)
    for path, (lba, size) in sorted(common.iso_files(disc).items()):
        if "/SC" not in path or not path.endswith(".DAT"):
            continue
        data = common.read_lba(disc, lba, size)
        try:
            _, ents = common.arc_parse(data)
        except common.ArchiveError:
            continue
        for nm, off, sz in ents:
            if not nm.endswith(".BIN") or sz < 8:
                continue
            # ⚠ 규격 밖 멤버(`*B.BIN` 등)는 건너뛴다 — 가려내는 건 `check_script.py` 몫이다.
            #   여기서 조용히 넘기는 게 걱정되면 그쪽 수치를 본다(ED3 452/595 · ED4 356/481).
            try:
                info = scriptmap.parse(data[off : off + sz])
            except (struct.error, scriptmap.ScriptError, IndexError, ValueError):
                continue
            done = canon.get((path, nm), {})
            for i, (_, codes) in enumerate(info["segments"]):
                if i in done:
                    continue  # 이 조각은 한글로 바뀐다 — 여기 쓰인 한자는 물러난다
                used.update(codes)

    cm = textenc.charmap(disc)
    lba, size = common.iso_files(disc)[dump_names.EXE[disc]]
    exe = common.read_lba(disc, lba, size)
    # 🔴 UI 정본(`ui_<disc>.json`)이 옮긴 문자열은 빌드가 한글로 덮어쓴다 — 그 문자열이 쥔 일본어 코드는 **물러난다**.
    #    이걸 안 풀면 계산이 87자 모자랐다(필요 1,298 · 자리 1,211 → 풀면 1,367, 마스터 10-12). 낱말(glossary)·대사는 위에서 이미 푼다.
    import uitext

    done = {off for off, row in uitext.load(disc).items() if row.get("kr")} if after_patch else set()
    used |= exe_used_codes(exe_strings(exe, disc, words), done)
    if after_patch:
        used |= kr_charmap_codes(disc)
    return used


def kr_charmap_codes(disc):
    """{코드} — **우리 한국어 문안이 코드표 글자(Ⅰ·Ⅱ·Ⅲ·전각 영문·숫자…)로 그대로 쥐는** 코드.

    🔴 이 코드들은 원본 자리에 그 글자 그림이 있다. 한글에 내주면 같은 코드가 화면에서 한글로 그려진다
       (10-28 검수: 「민첩의 반지Ⅰ」→「민첩의 반지이」 — Ⅰ·Ⅱ 자리(0x719·0x71A)를 「이」「부」가 차지했다).
       원본 문자열이 물러나도 우리 문안이 같은 글자를 쓰면 자리는 계속 쓰인다.
    """
    import collections

    import glossary
    import script as script_canon
    import uitext

    cm = textenc.charmap(disc)
    inv = {ch: c for c, ch in cm.items()}
    hang = set(textenc.CONTROL.values())
    seen = collections.Counter()
    for lines in script_canon.load_effective(disc)[0].values():
        for row in lines.values():
            seen.update(row["kr"])
    for row in uitext.load(disc).values():
        seen.update(uitext.RAW_TOKEN.sub("", row["kr"]))
    for kr in glossary.flat(disc).values():
        seen.update(kr)
    out = set()
    for ch in seen:
        if ch in hang or ch not in inv:
            continue
        if "\uac00" <= ch <= "\ud7a3":  # 한글 음절은 코드표에 있어도(한자 자리 재사용) 자리를 새로 받는다
            continue
        out.add(inv[ch])
    return out


def exe_strings(exe, disc, words):
    """[(오프셋, 코드열)] — 실행파일의 아직 안 옮긴 낱말 구역 문자열 전량(표 · 떨어진 표 · 라벨 붙인 구역).

    ⚠ 떨어진 표(아이템 이름)도 센다 — 빠뜨리면 거기 쓰인 한자(鎧·盾·槍…)를 「빈 자리」로 보고
      한글을 굽는다(2026-09-27 실측: 槍·耐·絹·疾·覇·： 여섯이 그렇게 한글 자리가 돼 있었다).
    """
    cm = textenc.charmap(disc)
    out = []
    for t in exetext.scan_tables(exe, cm) + exetext.detached_tables(exe, disc):
        for x in struct.unpack_from(f"<{t['n']}H", exe, t["table"]):
            off = t["base"] + x
            codes, _ = exetext.raw_string(exe, off)
            if textenc.decode(codes or [], disc) in words:
                continue  # 이 낱말은 정본이 옮긴다
            out.append((off, list(codes or [])))
    # 표를 못 찾은 구역도 화면에 나간다 — 라벨 붙인 낱말 구역 전량을 더한다.
    labels = dump_names.REGIONS[disc]
    rev = {v: k for k, v in cm.items()}
    for r in dump_names.split(dump_names.regions(dump_names.strings(exe, cm)), labels):
        for off, text in zip(r["offs"], r["items"], strict=True):
            if text in words:
                continue
            out.append((off, [rev[ch] for ch in text if ch in rev]))
    return out


def exe_used_codes(strings, done_offsets):
    """{코드} — 문자열 목록에서 **옮겨진 자리(done_offsets)를 뺀** 나머지가 쥔 코드.

    같은 코드를 옮겨진 문자열과 안 옮겨진 문자열이 같이 쥐면 **남는다**(안 옮긴 쪽이 아직 쓴다).
    """
    used = set()
    for off, codes in strings:
        if off in done_offsets:
            continue
        used.update(codes)
    return used


def test_slots(disc):
    """[코드] — **시험 빌드용**. 원본이 쓰든 말든 폰트 자리를 전부 빌린다.

    🔴 이 자리로 구운 이미지는 **배포물이 아니다.** 안 옮긴 문안이 엉뚱한 글자로 나온다.
       쓰는 이유는 하나 — 지금 보려는 것(메뉴·HUD·타이틀)을 **오늘 화면에서 확인**하려고.
       본 빌드는 `free_slots` 를 쓴다(원본과 안 부딪히는 자리만).
    """
    exe, _, _ = font.exe_bytes(disc)
    first = max(textenc.kana_map(disc)) + 1
    n = font.font_end(exe, disc)
    return [c for c in range(first, n) if font.glyphy(exe, c, disc)]


def free_slots(disc, used=None):
    """[코드] — 안 쓰는데 **글리프다운** 자리. 카나 끝 다음부터 **폰트 끝**(`font.font_slots`)까지.

    🔴 폰트 끝을 넘기면 안 된다 — 그 뒤는 렌더러의 전개표와 문자열이다. 2026-09-07 에 끝을
       잘못 재서(1900) 71자를 전개표 위에 구웠고 대사창 전체가 잡음이 됐다.
    """
    used = used_codes(disc) if used is None else used
    exe, _, _ = font.exe_bytes(disc)
    first = max(textenc.kana_map(disc)) + 1
    n = font.font_end(exe, disc)
    return [c for c in range(first, n) if c not in used and font.glyphy(exe, c, disc)]


def needed_chars(disc):
    """[글자] — 자리를 받아야 하는 것, **급한 순서대로**.

    🔴 순서가 곧 우선순위다. 자리가 모자랄 때 **뒤가 잘리기 때문**이다:
      ① 공백 ② 대사 정본(많이 쓰는 것부터) ③ UI 문안 ④ 고유명사 정본.
      대사가 먼저인 이유는 **자리를 비워 주는 쪽이 대사**이기 때문이다 — 대사를 옮겨야
      한자가 물러나고, 그래야 나머지가 들어갈 자리가 생긴다.

    ⚠ 코드표에 이미 있는 글자(숫자·부호)는 뺀다.
    """
    import collections

    import glossary
    import script as script_canon
    import uitext

    # ⚠ PUNCT(`. , ? !`)는 원본 부호 자리를 다시 구워 쓴다 — 자리를 받으면 낭비다.
    have = set(textenc.charmap(disc).values()) | set(textenc.CONTROL.values()) | set(PUNCT) | set(punct(disc)) | set(ORIG_FULL)
    freq = collections.Counter()
    for lines in script_canon.load_effective(disc)[0].values():
        for row in lines.values():
            freq.update(row["kr"])
    ui = collections.Counter()
    for row in uitext.load(disc).values():
        ui.update(uitext.RAW_TOKEN.sub("", row["kr"]))  # `�<16진>` 은 코드 그대로라 글리프가 필요 없다
    names = set()
    for kr in glossary.flat(disc).values():
        names.update(kr)

    import josa_rt

    out = list(EXTRA)
    out += [ch for ch in font.KAGI if ch not in have]  # 대사 「」 반 칸 글리프(font.KAGI)
    out += [ch for ch in font.SERIES_GLYPHS if ch not in have]  # 목록 창 「검사교본 1」·「사피 제N권」 반 칸 틈 글리프(font.SERIES_GLYPHS)
    # 런타임 조사: 표지(굽지 않는다 — 코드만 받는다)와 조사 글자는 대사에 안 나와도 자리가 있어야 한다.
    out += [ch for ch in josa_rt.runtime_glyphs() if ch not in have and ch not in out]
    for src in (freq, ui):
        out += [ch for ch, _ in src.most_common() if ch not in have and ch not in out]
    out += sorted(ch for ch in names if ch not in have and ch not in out)
    # 디버그 메뉴 줄 이름(마스터 11-27 「경험치 UP」「챕터 이동」) — 대사·UI 문안엔 안 나오는 글자(`debug_menu.M1_ITEMS`)
    out += [ch for ch in DEBUG_MENU_CHARS if ch not in have and ch not in out]
    return out


def assign(disc, free=None, chars=None, keep=None):
    """{글자: 코드} — **이미 배정된 것은 안 옮기고** 새 글자만 빈 자리에 덧붙인다.

    🔴 이미 배정된 글자는 안 옮긴다 — 옮기면 이미 구운 이미지의 문안이 통째로 다른 글자로
       읽힌다. 그래서 `keep`(정본)이 먼저고, 새 글자는 남은 자리를 **급한 순서대로** 가져간다.
    반환: (배정, 자리가 모자라 못 넣은 글자 목록)
    """
    chars = needed_chars(disc) if chars is None else list(chars)
    keep = keep or {}
    free = sorted(free if free is not None else free_slots(disc))
    taken = set(keep.values())
    pool = [c for c in free if c not in taken]
    out = dict(keep)
    short = []
    for ch in chars:
        if ch in out:
            continue
        if not pool:
            short.append(ch)
            continue
        out[ch] = pool.pop(0)
    return out, short


def load(disc):
    p = map_path(disc)
    if not os.path.exists(p):
        raise SystemExit(f"배정 정본이 없다: {p}\n  먼저: hangul_map.py --disc {disc} --freeze")
    with open(p, encoding="utf-8") as f:
        doc = json.load(f)
    return {ch: c for ch, c in zip(doc["chars"], doc["codes"], strict=True)}


def punct(disc):
    """그 디스크의 부호 → 원본 코드(다시 굽는 자리). ED3 는 말줄임 `…` 가 더해진다."""
    return {**PUNCT, **(PUNCT_ED3 if disc == "ed3" else {})}


def encode(text, disc, table=None):
    """문안 → 코드열. 한글·공백은 배정 자리로, 나머지는 코드표로.

    ⚠ 표에 없는 글자면 **곧바로 운다** — 조용히 빠지면 화면에서만 사라진다
      (`・`(U+30FB) vs `·`(U+00B7), `〜` vs `~` 같은 자리에서 잘 걸린다).
    """
    table = load(disc) if table is None else table
    rev = {v: k for k, v in textenc.charmap(disc).items()}
    for code, ch in textenc.CONTROL.items():
        rev.setdefault(ch, code)
    rev.update(ORIG_FULL)
    rev.update(punct(disc))  # 한국식 마침표·쉼표(+ ED3 말줄임) → 원본 코드
    # 실행파일 글(주문·귀중품 설명)의 0x0001 은 **개행**이다 — 스캐너가 「\n」으로 읽으니 되돌린다.
    # ⚠ 그래서 그 창에서는 쉼표(→0x01)도 줄을 바꾼다. 설명문엔 쉼표를 쓰지 않는다.
    rev.setdefault("\n", 0x01)
    out = []
    for ch in text:
        if ch in table:
            out.append(table[ch])
        elif ch in rev:
            out.append(rev[ch])
        else:
            raise KeyError(f"{disc}: 넣을 수 없는 글자 {ch!r} (U+{ord(ch):04X})")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disc", choices=common.DISC_NAMES, default="ed3")
    ap.add_argument("--freeze", action="store_true", help="배정을 정본으로 박는다")
    ap.add_argument("--check", action="store_true", help="정본이 원본과 부딪히지 않나 (게이트)")
    a = ap.parse_args()
    common.verify_source(a.disc)
    used = used_codes(a.disc)
    free = free_slots(a.disc, used)
    keep = load(a.disc) if os.path.exists(map_path(a.disc)) else {}
    if a.freeze:
        # 🔴 정본에 폰트 밖 자리가 있으면 **버리고 다시 받는다** — 그대로 두면 append-only 가
        #    잘못을 영원히 지킨다(2026-09-07: 끝을 잘못 재서 71자가 전개표 위에 있었다).
        ok = set(free)
        bad = {ch: c for ch, c in keep.items() if c not in ok}
        if bad:
            print(
                f"  🔴 정본의 {len(bad)}자가 쓸 수 없는 자리에 있다 — 버리고 다시 받는다: {''.join(bad)}"
            )
            keep = {ch: c for ch, c in keep.items() if c in ok}
    if a.check and not os.path.exists(map_path(a.disc)):
        print(f"⏭ {a.disc}: 글리프 자리 정본이 아직 없다 (쓸 수 있는 자리 {len(free)})")
        return 0
    table, short = assign(a.disc, free, keep=keep)
    chars = sorted(table, key=lambda c: table[c])
    print(
        f"{a.disc}: 배정 {len(chars):,}자 · 패치 뒤에도 일본어로 남는 코드 {len(used):,} · "
        f"쓸 수 있는 자리 {len(free):,} (남는 {max(0, len(free) - len(chars)):,})"
    )
    # 🔴 **끝까지 옮기면 자리가 되나** — 이게 「폰트를 넓혀야 하나」의 답이다.
    exe, _, _ = font.exe_bytes(a.disc)
    end = font.font_end(exe, a.disc)
    first = max(textenc.kana_map(a.disc)) + 1
    print(f"  전망: 폰트 자리 {end - first} 중, 대사·낱말을 다 옮기면 대부분이 빈다")
    print("        (같은 작품 전량 한국어의 고유 음절은 1,227자 — 새턴 ED3 실측)")
    if short:
        print(
            f"  ⬜ 자리가 모자라 못 넣은 글자 {len(short)} — {''.join(short[:20])}\n"
            "     ⚠ 대사를 더 옮기면 한자가 물러나 자리가 는다(그게 이 표가 크는 방식이다).\n"
            "     ⚠ 그때까지 그 글자가 든 문안은 빌드가 **건너뛰고 알린다**(조용히 안 넣는다)."
        )
    for ch in list(table)[:6]:
        print(f"    {ch!r} → 0x{table[ch]:03X}")
    if a.check:
        # 🔴 **부딪힘이 1급이다** — 배정한 자리를 원본도 쓰면 그 글자가 화면에서 바뀐다.
        #    반대로 「지금 계산한 배정과 정본이 다르다」는 경고다: 새 소재를 찾았다는 뜻이고,
        #    다시 박으려면 **이미 넣은 문안을 다시 구워야** 하므로 사람이 판단한다.
        canon = load(a.disc)
        exe, _, _ = font.exe_bytes(a.disc)
        n = font.glyph_count(exe, a.disc)
        bad = sorted(set(canon.values()) & used)
        outside = sorted(c for c in canon.values() if not (0 <= c < n))
        blankg = sorted(c for c in canon.values() if 0 <= c < n and not font.glyphy(exe, c, a.disc))
        for label, xs in (
            ("원본이 쓰는 자리", bad),
            ("폰트 밖", outside),
            ("그림 없는 자리", blankg),
        ):
            if xs:
                print(f"  🔴 {label} {len(xs)} — {' '.join(f'0x{c:03X}' for c in xs[:8])}")
        # 🔴 **정본에 없는 글자가 문안에 있으면 그 줄은 화면에서 일본어로 남는다**(빌드는 건너뛰고 알리기만 한다 — 시험 빌드 `--test` 는 자리를 빌려 숨긴다).
        #    12-03 「굽어보는」의 「굽」이 정본에 없어 책 한 줄이 일본어로 떴는데 이 게이트가 초록이었다 → 실패로 친다.
        #    고치는 길: `--freeze`(이미 배정된 글자는 안 옮긴다 — 새 글자만 덧붙는다).
        missing = [c for c in needed_chars(a.disc) if c not in canon]
        if missing and a.disc != "ed3":
            print(f"  ⚠ [{a.disc}] 문안에 쓰이는데 글리프 정본에 없는 글자 {len(missing)} — 아직 박지 않은 디스크라 실패로 안 친다(ED3 만 게이트)")
            missing = []
        if missing:
            print(f"  🔴 문안에 쓰이는데 글리프 정본에 없는 글자 {len(missing)} — {''.join(missing[:30])} (그 줄이 일본어로 남는다)")
            print("     `hangul_map.py --disc ed3 --freeze` 로 덧붙이거나 낱말을 바꾼다.")
        if canon != table:
            print("  ⚠ 지금 계산한 배정이 정본과 다르다 — 새 소재를 찾은 것이다.")
            print("     다시 박으려면 `--freeze`, ⚠ 그때 **이미 넣은 문안을 다시 구워야 한다.**")
        ok = not (bad or outside or blankg or missing)
        print(f"{a.disc}: 글리프 자리 정본 — {'✅ 원본과 안 부딪힌다' if ok else '🔴 부딪힌다'}")
        return 0 if ok else 1
    if not a.freeze:
        if os.path.exists(map_path(a.disc)):
            same = load(a.disc) == table
            print(f"\n정본과 {'같다' if same else '🔴 다르다 — 소재가 바뀌었다'}")
            return 0 if same else 1
        print(f"\n정본이 없다 — `--freeze` 로 박는다 ({map_path(a.disc)})")
        return 0
    with open(map_path(a.disc), "w", encoding="utf-8") as f:
        json.dump(
            {
                "_doc": "글자 → 글리프 코드. 🔴 파생물이 아니라 정본이다 — tools/hangul_map.py",
                "disc": a.disc,
                "chars": chars,
                "codes": [table[c] for c in chars],
            },
            f,
            ensure_ascii=False,
            indent=1,
        )
    print(f"\n✅ 정본으로 박았다 → {map_path(a.disc)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
