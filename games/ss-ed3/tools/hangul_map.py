"""한글 ↔ 글리프 슬롯 배정 — **커밋되는 정본**.

한글은 「원본이 안 쓰는 한자 슬롯을 덮어쓰고, 문안은 그 슬롯의 SJIS 코드로 인코딩」해서
넣는다. 새턴 ED1+2 와 같은 수법이고, 대상이 EXE 가 아니라 파일 하나라 훨씬 싸다.

🔴 **배정은 파생물이 아니라 정본이다.** 「안 쓰는 슬롯」은 덤프에서 나오는데, 소재를 하나
   더 열면 `used_indices` 가 늘어 **빈 슬롯 목록이 통째로 밀린다.** 그러면 이미 넣은 문안이
   전부 다른 글자로 읽힌다. 그래서 한 번 정하면 `hangul_map.json` 에 **박아 두고**,
   빌드는 그 파일만 읽는다(루트 `CLAUDE.md` 「제1 원칙 — 빌드는 결정적이어야 한다」).

   갱신은 `--freeze` 로 **명시적으로만** 한다. 그때 이미 넣은 문안은 다시 구워야 한다.

⚠ 앞쪽 구(1~15 기호·가나·로마자)는 안 쓴다 — `shared.text.sjis.kanji_start()` 참조.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
)
import common as C
import font as F
import glossary_src as GS
import mapfile as M

from shared.text import sjis

MAP_PATH = os.path.join(C.GAME_DIR, "hangul_map.json")

#   🔴 **0 행을 자르는 창 전용 배정** — 같은 글자를 **한 행 내려 그린 글리프**를 따로 든다.
#     기본 글리프는 원판 한자와 같은 자리(0~10 행)에 앉힌다. 그런데 **스탯 창은 글리프의
#     0 행을 버린다**(2026-08-27 실측) — 한자는 0 행이 1~2 화소라 티가 안 나지만
#     한글은 초성 윗변이 **가로획**이라 7~9 화소가 통째로 날아간다(공·구·마·지·정).
#     ⇒ 그 창에 나가는 문안만 **한 행 내린 판**으로 인코딩한다.
#   ⓘ 종전에는 반대로 했다 — 전역으로 한 행 내려 두고(`DY=-2`) 안 자르는 창에서 1 px 씩
#     손해를 봤다. 챕터 바에서 글자가 아래 테두리에 붙는 것으로 드러났다(2026-09-03).
#   ⚠ 이것도 정본이다(`--freeze-low`). 빈 슬롯 목록이 밀리면 이미 넣은 문안이 딴 글자가 된다.
LOW_PATH = os.path.join(C.GAME_DIR, "lowered_map.json")

#   🔴 **책 화면 전용 배정** — 읽을거리는 12 열 글리프를 **8 열로 더해서** 그린다(status 7 절).
#     합침이 깎는 건 폭이 아니라 **획 사이 틈**이라, 칸을 꽉 채우는 글꼴일수록 손해가 크다.
#     실측(2026-09-06): 원판 가나는 잉크 폭 9·화소 25 라 살아남고 한자는 11·53 이라 원문에서도
#     뭉갠다. 우리 Galmuri11 은 10·43 으로 **한자 쪽**이다. 같은 몸집의 `Galmuri9`(9·28)를
#     책에만 쓰면 자모가 갈린다.
#   ⚠ 이것도 정본이다 — 빈 슬롯이 밀리면 이미 넣은 문안이 딴 글자가 된다(`--freeze-book`).
#   ⓘ **파일이 없으면 책도 기본 글리프로 나간다** — 있고 없고로 두 판을 구워 견줄 수 있다.
BOOK_PATH = os.path.join(C.GAME_DIR, "book_map.json")


#   🔴 **크레딧 자막 전용 배정** — 크레딧 자막은 Galmuri9 로 작게 그린다(마스터 10-01). 같은 코드를
#     본 글리프와 나눠 쓸 수 없어 **남은 빈 슬롯**에 자막에 쓰인 음절만 따로 든다(글리프 폰트 한 장이라
#     크레딧 때만 바꿔 끼울 수 없다). 그리는 쪽은 글자 폭 10 으로 부른다(`subtitle_stub.draw_line9`).
#   ⚠ 이것도 정본이다(`--freeze-cred`). 빈 슬롯이 밀리면 이미 넣은 문안이 딴 글자가 된다.
CRED_PATH = os.path.join(C.GAME_DIR, "credits_map.json")
#   🔴 **합자 글리프** — 대사의 `!?`(원문 `！？`) 둘을 전각 칸 하나에 **붙여 그린** 글자(`⁉` U+2049). ASCII `!` 는 1px 막대(열 2)라 `!?` 사이 잉크 틈이 4px 라 벌어져 보인다
#   (마스터 10-07 「`?!` 는 붙어 보였다」 · 10-24 판정 B). 같은 2B·같은 12px 폭이라 길이·조판이 그대로다. 재삽입이 대사 블록을 인코딩할 때만 `!?` → `⁉` 로 바꾸고
#   (`reinsert.patch_blocks`), 되풀이 검사·짝 표는 거꾸로 `!?` 로 푼다(`LIGA_BACK`). 정본(append-only)은 `liga_map.json` — 그림은 `build_font.bake_liga`.
LIGA_PATH = os.path.join(C.GAME_DIR, "liga_map.json")
LIGA_BACK = {
    "⁉": "!?",
    "＇": "'",
    "｢": "「",
    "｣": "」",
}  # 특수 글리프 → 풀어 쓴 꼴(`＇` = 서책의 방향 없는 따옴표 — 마스터 시안 B 10-27)
CRED_SRC = os.path.join(C.GAME_DIR, "script", "voice_credits.json")


def ksc_syllables():
    """완성형(KS X 1001) 한글 음절 2,350자 — **가나다순**.

    코드 순서가 곧 가나다순이라 정렬이 따로 필요 없다.
    """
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


def assign(free=None):
    """`{음절: 글리프 색인}` — 빈 슬롯 앞에서부터 가나다순으로."""
    syl = ksc_syllables()
    free = sorted(free if free is not None else F.free_slots())
    if len(free) < len(syl):
        raise SystemExit(f"빈 슬롯이 모자란다: {len(free)} < {len(syl)}")
    return dict(zip(syl, free[: len(syl)], strict=True))


def load_raw():
    """정본 배정 전체(2,350자) — **책 칸이 가린 음절 포함.** 세이브 호환 검사·정본 갱신용. 문안 인코딩엔 `load()`."""
    if not os.path.exists(MAP_PATH):
        raise SystemExit(f"배정 정본이 없다: {MAP_PATH}\n  먼저: hangul_map.py --freeze")
    with open(MAP_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    return {ch: i for ch, i in zip(doc["syllables"], doc["slots"], strict=True)}


def book_slots():
    """책 전용 글리프가 앉은 칸 집합(`book_map.json`). 파일이 없으면 빈 집합."""
    if not os.path.exists(BOOK_PATH):
        return set()
    with open(BOOK_PATH, encoding="utf-8") as f:
        return set(json.load(f)["slots"])


def load():
    """문안 인코딩용 본 배정 — **책 전용 글리프가 앉은 칸의 음절은 뺀다.**

    🔴 12-03(마스터 「책 슬롯은 본 배정 미사용 칸에서」): 책 글리프 692 칸은 본 배정(2,350) 중 **어떤 문안에도 안 나오는 음절의 칸**을 제자리에서 쓴다.
    그 음절이 나중에 문안에 나오면 칸이 책 글리프로 덮여 **조용히 딴 글자**가 된다 — 그래서 여기서 빼서 **「배정에 없는 음절」로 빌드가 멈추게** 한다
    (`encode_kr`). 쓰는 음절의 칸 번호는 그대로라 세이브 호환은 그대로다(`load_raw`).
    """
    table = load_raw()
    shadow = book_slots()
    return {ch: i for ch, i in table.items() if i not in shadow} if shadow else table


def lowered_chars():
    """한 행 내린 판이 필요한 글자 — **0 행을 자르는 창에 나갈 수 있는 문안 전량**.

    갈래 셋이다: `/0.BIN` 시스템 표(정본·사전 → `system_src.py`, 챕터 바 포함 — 아래 🔴) ·
    이름 정본(공용 사전) · 설명문(`desc_*.json`).
    ⚠ **한글만** 든다. 반각·전각 숫자는 원본 자리가 0~9 행이라 0 행을 버려도 안 잘린다.
    """
    out = set()

    def take(txt):
        out.update(c for c in txt if "가" <= c <= "힣")

    import system_src as SYS

    for v in SYS.sections().values():
        for x in v.values():
            take(x)
    for tbl in GS.categories().values():
        for x in tbl.values():
            take(x)
    for n in ("desc_item", "desc_spell"):
        with open(os.path.join(C.GAME_DIR, "script", f"{n}.json"), encoding="utf-8") as f:
            for x in json.load(f).values():
                if isinstance(x, str):
                    take(x)
    #   지명 배너(`폴티아 루데라 관문`) — 한 행 내려야 막대 안에서 위 2 · 아래 1 이 된다(`banner.py`, 마스터 10-09).
    import glob

    import banner

    for path in sorted(glob.glob(os.path.join(C.GAME_DIR, "script", "MAP*.json"))):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        out.update(banner.chars(v for v in doc.values() if isinstance(v, str)))
    #   🔴 디버그 메뉴 라벨(`patch_debug_menu` — 켜고 끄는 줄 · 실행 줄 · 워프 지명)도 내린 판으로 나간다 — **빠지면 그 글자만 본 글리프(1px 높음)**: 「벽통과」의 「벽」(마스터 12-02).
    import patch_debug_menu as PDM

    for off, on in PDM.LABELS:
        take(off)
        take(on)
    for t in PDM.EXEC_LABELS:
        take(t)
    for t in PDM._place_names():
        take(t)
    return sorted(out)


def load_low():
    """자르는 창 전용 배정. 없으면 빈 표 — **없어도 빌드는 돈다**(기본 자리로 그려진다)."""
    if not os.path.exists(LOW_PATH):
        return {}
    with open(LOW_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    return {ch: i for ch, i in zip(doc["chars"], doc["slots"], strict=True)}


def book_chars():
    """읽을거리 본문에 실제로 쓰인 음절 — 가나다순."""
    import glob

    out = set()
    for path in sorted(glob.glob(os.path.join(C.GAME_DIR, "script", "book", "BOOK*.json"))):
        with open(path, encoding="utf-8") as f:
            for v in json.load(f).values():
                if isinstance(v, str):
                    out |= {c for c in v if "가" <= c <= "힣"}
    return sorted(out)


def load_book():
    """책 화면 전용 배정을 **본 배정 위에 얹은** 표(+ 특수 글리프 `＇`). 파일이 없으면 본 배정 그대로."""
    table = {**load(), **load_liga()}
    if not os.path.exists(BOOK_PATH):
        return table
    with open(BOOK_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    table = dict(table)
    table.update(zip(doc["chars"], doc["slots"], strict=True))
    return table


def source_syllables():
    """한글판 소스 어디에든 나오는 한글 음절 — 대본(`script/**`) · 도구(`tools/*.py` — 훅·디버그 라벨·표) · 디스크 문안 표.

    ⚠ **넓게 잡는다**(주석에 든 글자도 센다) — 「안 쓰는 칸」 판정이 틀리면 칸이 덮여 글자가 조용히 바뀐다. 안 쓰는 쪽은 넉넉해서 넓게 잡아도 책 칸(692)은 남는다.
    """
    import glob
    import re

    pat = re.compile("[가-힣]")
    out = set()
    for g in ("script/**/*", "tools/*.py", "*.json"):
        for p in glob.glob(os.path.join(C.GAME_DIR, g), recursive=True):
            if os.path.basename(p).endswith("_map.json"):
                continue  # 배정 정본 자신(전 음절이 든다)
            if os.path.isfile(p) and p.endswith((".json", ".py", ".txt", ".tsv")):
                with open(p, encoding="utf-8", errors="ignore") as f:
                    out |= set(pat.findall(f.read()))
    return out


def unused_main_slots():
    """본 배정(2,350) 중 **한글판 어디에도 안 나오는 음절의 칸** — 작은 칸 번호 순. 책 전용 글리프 자리(12-03 마스터 판정)."""
    raw = load_raw()
    used = source_syllables()
    return sorted(i for ch, i in raw.items() if ch not in used)


def freeze_book(free=None):
    """책 전용 배정을 박는다 — 본 배정 중 **안 나오는 음절의 칸**에서 책 음절 전부를 가나다순으로.

    🔴 새 칸을 넓히지 않는다 — 제자리 재사용이다(`load` 가 가린 음절은 문안에 나오면 빌드가 멈춘다). 이미 박혀 있으면 **그대로 둔다**(append-only: 같은 음절은 같은 칸).
    """
    chars = book_chars()
    have = {}
    if os.path.exists(BOOK_PATH):
        with open(BOOK_PATH, encoding="utf-8") as f:
            doc = json.load(f)
        have = dict(zip(doc["chars"], doc["slots"], strict=True))
    others = set(load_low().values()) | set(load_liga().values()) | set(load_cred().values())
    pool = [i for i in unused_main_slots() if i not in others and i not in set(have.values())]
    need = [c for c in chars if c not in have]
    if len(pool) < len(need):
        raise SystemExit(f"책 칸이 모자란다: 안 쓰는 본 칸 {len(pool)} < 새 음절 {len(need)}")
    have.update(zip(need, pool[: len(need)], strict=True))
    keys = sorted(have)
    with open(BOOK_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "_doc": "책 화면 전용 글리프 배정. 🔴 파생물이 아니라 정본이다 — 칸은 본 배정(`hangul_map.json`) 중 한글판 어디에도 안 나오는 음절의 칸(제자리 재사용, 12-03). "
                "자세한 건 tools/hangul_map.py 의 BOOK_PATH · load 주석",
                "chars": keys,
                "slots": [have[c] for c in keys],
            },
            f,
            ensure_ascii=False,
            indent=1,
        )
    print(f"✅ 책 전용 배정 {len(keys)}자(새로 {len(need)}) → {BOOK_PATH}")
    print(f"   안 쓰는 본 칸 남음 {len(pool) - len(need):,}")


#   부호도 **전각 칸 글리프**로 둔다 — 엔진 반각은 전진량이 4px(글자 폭 10 의 1/4 올림 내림)인데 글리프는 6px 라
#   다음 글자가 부호 꼬리를 덮어 「?」가 잘린다(마스터 10-01). 부호 뒤 공백은 그 칸이 대신한다(voice_credits).
CRED_PUNCT = ".,?!~"


def cred_chars():
    """크레딧 자막에 쓰인 음절 + 부호 — 가나다순."""
    with open(CRED_SRC, encoding="utf-8") as f:
        doc = json.load(f)
    out = set()
    for sub in doc["subs"]:
        for line in sub["lines"]:
            out |= {c for c in line if "가" <= c <= "힣" or c in CRED_PUNCT}
    return sorted(out)


def load_cred():
    """크레딧 전용 배정 `{음절: 슬롯}`. 파일이 없으면 빈 표."""
    if not os.path.exists(CRED_PATH):
        return {}
    with open(CRED_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    return {ch: i for ch, i in zip(doc["chars"], doc["slots"], strict=True)}


def freeze_cred(free, force=False):
    """크레딧 전용 배정을 박는다 — 본·내려앉은·책 배정이 쓰고 **남은** 빈 슬롯에서.

    이미 있으면 **없는 글자만 덧붙인다**(이미 박힌 자리는 그대로 — 옛 빌드와 같은 코드를 지킨다).
    """
    have = load_cred()
    chars = cred_chars()
    taken = set(load().values()) | set(load_low().values())
    if os.path.exists(BOOK_PATH):
        with open(BOOK_PATH, encoding="utf-8") as f:
            taken |= set(json.load(f)["slots"])
    taken |= set(have.values())
    taken |= set(load_liga().values())
    rest = [i for i in sorted(free) if i not in taken]
    new = [c for c in chars if c not in have]
    if len(rest) < len(new):
        raise SystemExit(f"빈 슬롯이 모자란다: {len(rest)} < {len(new)}")
    table = dict(have)
    table.update(zip(new, rest[: len(new)], strict=True))
    keys = sorted(table)
    with open(CRED_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "_doc": "크레딧 자막 전용 글리프 배정(Galmuri9). "
                "🔴 파생물이 아니라 정본이다 — 자세한 건 tools/hangul_map.py 의 CRED_PATH 주석",
                "chars": keys,
                "slots": [table[c] for c in keys],
            },
            f,
            ensure_ascii=False,
            indent=1,
        )
    print(f"✅ 크레딧 전용 배정 {len(keys)}자(새로 {len(new)}) → {CRED_PATH}")
    print(f"   남은 빈 슬롯 {len(rest) - len(new):,}")


def load_liga():
    """합자 글리프 배정 `{글자: 슬롯}`. 파일이 없으면 빈 표 — **없어도 빌드는 돈다**(`!?` 가 ASCII 로 나간다)."""
    if not os.path.exists(LIGA_PATH):
        return {}
    with open(LIGA_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    return {ch: i for ch, i in zip(doc["chars"], doc["slots"], strict=True)}


def freeze_liga(free):
    """합자 글리프 배정을 박는다 — 본·내려앉은·책·크레딧 배정이 안 쓰는 첫 빈 슬롯. **이미 박힌 자리는 그대로**(append-only)."""
    have = load_liga()
    taken = set(load().values()) | set(load_low().values()) | set(have.values())
    for path, key in ((BOOK_PATH, "slots"),):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                taken |= set(json.load(f)[key])
    if os.path.exists(CRED_PATH):
        taken |= set(load_cred().values())
    rest = [i for i in sorted(free) if i not in taken]
    new = [c for c in LIGA_BACK if c not in have]
    if len(rest) < len(new):
        raise SystemExit(f"빈 슬롯이 모자란다: {len(rest)} < {len(new)}")
    table = dict(have)
    table.update(zip(new, rest[: len(new)], strict=True))
    keys = list(table)
    with open(LIGA_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "_doc": "합자 글리프 배정(`⁉` = `!?`). 🔴 파생물이 아니라 정본이다 — 자세한 건 tools/hangul_map.py 의 LIGA_PATH 주석",
                "chars": keys,
                "slots": [table[c] for c in keys],
            },
            f,
            ensure_ascii=False,
            indent=1,
        )
    print(f"✅ 합자 배정 {len(keys)}자(새로 {len(new)}: {''.join(new)}) → {LIGA_PATH}")


def liga_text(text):
    """대사 문안을 인코딩 꼴로 — 🔴 `!?` 는 **합자로 바꾸지 않는다**(마스터 11-13 「합자 없게」 · 11-17 「새턴3 은 변경안으로」: 반각 두 글자).
    합자가 문안 층 밖(인코딩 → KANJI12 글리프)에서 일어나 `check_punct` 가 못 잡았다 — `check_no_loss` 가 이제 `⁉` 를 풀지 않고 견준다."""
    return text


def encode_kr(text, table=None, kagi=False):
    """문안 → 게임 바이트열. 한글은 슬롯 SJIS 로, 나머지는 그대로 SJIS 로.

    🔴 **제어코드는 `mapfile.encode_text` 가 처리한다** — 여기서 직접 인코딩하면
    `"\n"` 이 `0x0A` 로 나가는데 게임 개행은 `0x0D` 다. 길이가 같아 모든 검사를 통과하고
    **화면에서만 조판이 깨진다**(2026-08-24 실제로 물렸다).

    ⚠ 표에 없는 한글·SJIS 밖 글자면 **곧바로 운다** — 조용히 빠지면 화면에서만 사라진다.
    """
    table = table if table is not None else load()

    def one(ch):
        #   대사(MAP 블록)만 「」 를 반각 한 바이트로 낸다(`font.KAGI_CODE`) — 서책·자막·시스템 문자열은 전각 그대로.
        if kagi and ch in F.KAGI_CODE:
            return bytes((F.KAGI_CODE[ch],))
        #   🔴 대사의 `&` `%` 는 **원판 전각 글리프** 그대로(마스터 11-13 「앰퍼샌드랑 퍼센트는 전각 원본그대로」) — 반각 ASCII 자리가 아니라 전각 SJIS 로 낸다.
        if kagi and ch in "&%":
            return {"&": "＆", "%": "％"}[ch].encode("shift_jis")
        #   ⚠ **표를 한글 밖에도 본다** — 챕터 줄은 전각 숫자까지 대체 슬롯으로 간다.
        #     기본 표에는 한글밖에 없으니 여기서 달라지는 건 대체 표를 준 자리뿐이다.
        if ch in table:
            return sjis.sjis_of_index(table[ch])
        if "가" <= ch <= "힣":
            raise KeyError(f"배정에 없는 음절: {ch!r}")
        try:
            return ch.encode("shift_jis")
        except UnicodeEncodeError:
            # ⚠ 비슷하게 생긴 글자에 잘 걸린다 — `·`(U+00B7) vs 게임이 쓰는 `・`(U+30FB),
            #   `…` vs `・・・`, `~` vs `〜`. 조용히 빠지면 화면에서만 사라진다.
            raise KeyError(
                f"SJIS 로 못 넣는 글자: {ch!r} (U+{ord(ch):04X}) — 게임이 쓰는 글자로 바꾼다"
            ) from None

    return M.encode_text(text, char=one)


def freeze_low(free):
    """자르는 창 전용 배정을 정본으로 박는다 — **이미 박힌 자리는 그대로, 없는 글자만 빈 슬롯에 덧붙인다.**

    ⚠ 종전엔 매번 처음부터 다시 배정했다 — 문안이 늘 때마다 **다른 글자의 슬롯이 밀릴** 수 있었다.
    그리고 **갱신을 잊으면 새 글자가 본 글리프(한 행 높은 것)로 나간다**(2026-10-01 실측: 승리 문구의
    「승」만 1px 높았다 — 정본이 낡아 있었다).
    """
    have = load_low()
    chars = lowered_chars()
    taken = set(load().values()) | set(have.values())
    if os.path.exists(BOOK_PATH):
        with open(BOOK_PATH, encoding="utf-8") as f:
            taken |= set(json.load(f)["slots"])
    if os.path.exists(CRED_PATH):
        taken |= set(load_cred().values())
    taken |= set(load_liga().values())
    rest = [i for i in sorted(free) if i not in taken]
    new = [c for c in chars if c not in have]
    if len(rest) < len(new):
        raise SystemExit(f"빈 슬롯이 모자란다: {len(rest)} < {len(new)}")
    table = dict(have)
    table.update(zip(new, rest[: len(new)], strict=True))
    keys = list(have) + new
    with open(LOW_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "_doc": "0 행을 자르는 창 전용 글리프 배정(한 행 내려 그린 같은 글자). "
                "🔴 파생물이 아니라 정본이다 — 자세한 건 tools/hangul_map.py 의 LOW_PATH 주석",
                "chars": keys,
                "slots": [table[c] for c in keys],
            },
            f,
            ensure_ascii=False,
            indent=1,
        )
    print(f"✅ 내려앉은 배정 {len(keys)}자(새로 {len(new)}: {''.join(new)}) → {LOW_PATH}")
    print(f"   남은 빈 슬롯 {len(rest) - len(new):,}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true", help="배정을 정본으로 박는다")
    ap.add_argument(
        "--force",
        action="store_true",
        help="이미 있는 정본을 **바꿔** 박는다 — 옛 세이브·옛 빌드가 깨진다",
    )
    ap.add_argument("--freeze-low", action="store_true", help="자르는 창 전용 배정을 박는다")
    ap.add_argument("--freeze-book", action="store_true", help="책 화면 전용 배정을 박는다")
    ap.add_argument("--freeze-cred", action="store_true", help="크레딧 자막 전용 배정을 박는다")
    ap.add_argument("--freeze-liga", action="store_true", help="합자 글리프(`⁉`) 배정을 박는다")
    a = ap.parse_args()
    used = F.used_indices()
    free = F.free_slots(used)
    if a.freeze_low:
        return freeze_low(free)
    if a.freeze_book:
        return freeze_book()
    if a.freeze_cred:
        return freeze_cred(free)
    if a.freeze_liga:
        return freeze_liga(free)
    table = assign(free)
    syl = list(table)
    print(f"음절 {len(syl):,}  쓰는 글리프 {len(used):,}  빈 슬롯 {len(free):,}")
    print(f"  배정 {sjis.ku_ten(table[syl[0]])} ~ {sjis.ku_ten(table[syl[-1]])}")
    for ch in ("가", "한", "글", "히"):
        i = table[ch]
        print(
            f"  {ch} → 색인 {i} (구{sjis.ku_ten(i)[0]} 점{sjis.ku_ten(i)[1]}) SJIS {sjis.sjis_of_index(i).hex()}"
        )
    if not a.freeze:
        if os.path.exists(MAP_PATH):
            same = load_raw() == table
            print(f"\n정본과 {'같다' if same else '❌ 다르다 — 소재가 바뀌었다'}")
        else:
            print(f"\n정본이 없다 — `--freeze` 로 박는다 ({MAP_PATH})")
        return
    #   🔴 **세이브에 이 코드가 그대로 적힌다**(2026-09-06 실측 — 백업 RAM 에서 파티 이름과
    #     지명이 우리 배정으로 디코드됐다). 자리가 밀리면 **옛 세이브의 이름이 깨지고 옛
    #     빌드의 문안이 전부 딴 글자**가 된다. 그래서 이미 있는 정본을 바꾸려면 명시해야 한다.
    if os.path.exists(MAP_PATH) and load_raw() != table and not a.force:
        moved = sum(1 for ch, i in load_raw().items() if table.get(ch) != i)
        raise SystemExit(
            f"❌ 정본을 바꾸려 한다 — {moved:,}자가 딴 칸으로 간다.\n"
            "   세이브에 이 코드가 적히므로 **옛 세이브의 이름이 깨지고 옛 빌드의 문안이**\n"
            "   **전부 딴 글자가 된다.** 소재를 새로 열었더라도 배정은 그대로 두는 게 맞다\n"
            "   (빈 칸은 남아 있다). 정말 바꾸려면 `--freeze --force`."
        )
    with open(MAP_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "_doc": "한글 음절 → 글리프 색인. 🔴 파생물이 아니라 정본이다 — 자세한 건 tools/hangul_map.py",
                "syllables": syl,
                "slots": [table[c] for c in syl],
            },
            f,
            ensure_ascii=False,
            indent=1,
        )
    print(f"\n✅ 정본으로 박았다 → {MAP_PATH}")


if __name__ == "__main__":
    main()
