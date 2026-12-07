"""실행파일 UI 문안 정본 — 메뉴 · HUD · 전투 · 시스템 메시지.

대사(`script/`)와 갈라 둔 이유는 **자리가 다르기** 때문이다. UI 는 아카이브 멤버가 아니라
실행파일 안에 산다. 키는 **그 문자열의 실행파일 오프셋**이다 — 표가 있든 없든 통하고,
구역 라벨을 손봐도 안 밀린다.

```
ui_<disc>.json   {"strings": {"0x0A10B4": {"jp": "지문8자", "kr": "공격력"}}}
```

🔴 **원문은 안 담고 지문만 담는다.** 고유명사 정본(`glossary_`)은 원문을 키로 쓰는데 그건
   **낱말**이라 저작권 대상이 아니어서다(루트 CLAUDE.md). UI 엔 문장급이 섞여 있으므로
   (메모리카드 미삽입 안내 같은 완결 문장) 대사와 같은 규율로 간다.

## 길이 규칙이 자리마다 다르다

- **표가 있는 자리**는 칸(빈틈으로 끊긴 구간)이 예산이다 — 짧은 항목에서 빌려 쓸 수 있다.
  ED3 에선 메모리카드 문구 14개가 여기다(표 `0x0A13C8`).
- **표가 없는 자리**는 **길이 고정**이다(`len(kr) <= len(jp)`). ED3 메뉴·HUD 190개가 여기다.
  ⚠ 짧게 쓰면 뒤에 죽은 바이트가 남는데, 아무도 안 가리키므로 안전하다.
  ⚠ 한국어가 대개 짧아서(중앙 0.82) 이 제약이 실제로 아픈 자리는 드물다.

```bash
python3 tools/uitext.py --disc ed3 --review   # 검토표 (⚠ 커밋 금지 — 원문이 있다)
python3 tools/uitext.py --disc ed3 --sync     # 검토표 → 정본
python3 tools/uitext.py --disc ed3 --check    # 지문·길이 (게이트)
```
"""

import argparse
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import dump_names
import exetext
import poolpack
import script as script_canon
import textenc

KINDS = (
    "menu",
    "text",
)  # 낱말(고유명사)은 `glossary_` 가 든다 — 여기는 UI 문안 + 실행파일 속 글(주문 설명·메모·읽을거리)


def canon_path(disc):
    return os.path.join(common.ROOT, f"ui_{disc}.json")


def exe_bytes(disc):
    lba, size = common.iso_files(disc)[dump_names.EXE[disc]]
    return common.read_lba(disc, lba, size)


# 🔴 스캐너 사각지대 — `dump_names.strings()` 는 **바로 앞이 종결이 아닌** 문자열을 앞 자료와
#    한 덩어리로 읽고 버린다. 두 부류다:
#    ① **표 바로 뒤 첫 항목** — 표의 마지막 오프셋 값이 앞에 붙는다. `戦闘設定`(0xA10CC)·
#       `ページ`(0xA13E4, 페이지 목록 1번 줄) 가 그랬다 → `exetext.glued_entries` 가 표에서
#       일반적으로 되살린다. ⚠ 09-26 에는 0xA10CC 의 원인을 「앞 워드 `0x182` 가 미매핑 코드」로
#       적었는데, 그 `0x182` 는 글자가 아니라 **표 0xA10B0 의 마지막 오프셋 값**이었다(09-27 정정).
#    ② **표가 아닌 자료 뒤** — 일반 규칙으로 못 가린다. 사람이 확인한 자리만 여기 더한다.
#    ⚠ 스캐너 자체를 고치는 길(모르는 코드를 연성 종결로)은 09-26 에 다른 표에서 낱말 430여 개가
#      사라지는 회귀를 내 되돌렸다 — 그래서 소비자 쪽에서 되살린다.
EXTRA_SITES = {
    "ed3": [
        0x10BC,
        0x10C2,
        0x10DC,
        0x10E6,
        0x10F0,
        0x97D8E,
        0x9D0C8,
        0x9D0D6,
        0x9D0E4,
    ],  # 0x97D8E = 주문 설명 문장(스캐너가 앞 자료와 한 덩어리로 읽고 버린다 — 10-18 CANON 전수에서 잡음) · はい · いいえ — 예/아니오 창(필드 이벤트·세이브 확인). 앞 네 워드(1·8·2·4)는 표가 아닌 자료다. いいえ 는 스캐너가 못 잡아 여기 둔다. 0x10DC·0x10E6·0x10F0 은 도구점 메뉴(買いたい·売りたい·換金する — 정본 사기·팔기·환전하기) · 0x9D0C8·0x9D0D6·0x9D0E4 = 장비 해제 명령 셋(구역 라벨이 noise 라 스캐너가 버렸다 — 11-07 「원문이 그대로 남은 문자열」 전수에서 잡음, 제품 롬엔 코드 재배정으로 깨진 글자가 나갈 뻔함)
}


# 🔴 스캐너 사각지대 ③ — **미해독 한자가 든 문자열**. `dump_names.strings()` 는 코드표에 없는 코드가 하나라도 끼면 그 문자열을 통째로 버린다
#    (읽을거리 풀 0x9D830~0xA0500 에서 약 190줄이 그렇게 빠져 일본어로 남을 뻔했다 — 10-12). 이 풀은 **문자열이 이어 붙은 배열**이라 구역을
#    직접 걷는다. `0x9EE4C~0x9F0B8` 은 종결이 0x8001·0x8002·0x8005 인 **글리프 코드 표**(글자가 아니다)라 뺀다.
#    원문 표기는 미해독 코드를 `�<16진>` 으로 둔다(`textenc.decode` 와 같다 — 지문이 안정적이다).
POOLS = {"ed3": [(0x9D830, 0x9EE4C), (0x9F0B8, 0xA10B0)]}  # 풀2 끝 = 마지막 흐름의 `0xFFFF` 바로 뒤(0xA10AE+2) — 표 항목 308 이 0xA108E 에서 시작해 「여검사 사피」「끝」까지 이어 읽는다


def pool_sites(data, disc, have):
    out = {}
    for lo, hi in POOLS.get(disc, []):
        p = lo
        while p < hi:
            codes, term = exetext.raw_string(data, p, limit=200)
            nxt = exetext.string_end(data, p, limit=200)
            if codes is None or nxt is None:
                p += 2
                continue
            if codes and p not in have and term in (0xFFFF, 0x0) and all(c < 0x8000 for c in codes):
                jp = textenc.decode(codes, disc)
                out[p] = {"jp": jp, "len": len(codes), "table": None, "budget": 0}
            p = nxt
    return out


# 🔴 게임 빌드가 **나중에 직접 덮어쓰는** 자리 — `apply`·`lost_text` 가 건드리지 않는다(정본 줄은 남는다). square 창 넷째 줄(`build.square_center`)은 종결 워드(0xA1396)를
#    뒤 표 칸(`exetext.POOL_LEFT_SLACK`)에 내주었고, 고정 칸 쓰기가 그 워드에 종결을 써 풀과 부딪친다.
OVERRIDDEN = {
    "ed3": {
        0xA138E,
        # 하위 창 가운데 정렬(`build.submenu_center` / `yesno_center`): 시스템 설정 다섯 줄 · 메시지 속도 · 세이브/로드 선택 · 키 설정 · 데이터 창 제목 셋 · 「예」
        0xA116C, 0xA117C, 0xA118C, 0xA119C, 0xA11AC,
        0xA11D6, 0xA11DE, 0xA11E6, 0xA11EE, 0xA11F6, 0xA1232, 0xA123C,
        0xA120E, 0xA121E, 0xA1248, 0x10BC,
        # 상점·소지품 낱말(`build.item_verbs`): 사기·팔기 칸 채우기 · 읽는다(0x9D190 + 0x9D194 한 줄)
        0x10DC, 0x10E6, 0x9D190, 0x9D194,
        # 메모리 카드 「빈 블록 부족」 셋째·넷째 줄(`build.memcard_full_lines` — 셋째 줄을 채우지 않고 붙여 써 넷째 줄 마침표 자리를 만든다)
        0xA15CE, 0xA15F6,
    }
}


def in_pool(disc, off):
    L = poolpack.LAYOUT.get(disc)
    return bool(L) and any(p["base"] <= off < p["end"] for p in L["pools"])


def sites(disc):
    """{오프셋: {"jp":…, "len":코드수, "table":(주소,base,N)|None, "budget":칸 바이트}}"""
    cm = textenc.charmap(disc)
    data = exe_bytes(disc)
    labels = dump_names.REGIONS[disc]
    tables = exetext.scan_tables(data, cm) + exetext.detached_tables(data, disc)
    # 표 항목의 오프셋 → (표, 칸 예산)
    in_table = {}
    for t in tables:
        tbl, base, n = t["table"], t["base"], t["n"]
        chunks = exetext.chunks(data, tbl, base, n)
        for lo, hi, starts in chunks:
            for off in starts:
                in_table[off] = ((tbl, base, n), hi - lo)
    out = {}
    # ⚠ max_len 64 — 기본 24 는 낱말 표용이라 주문 설명(최대 ~25) · 메모·읽을거리(~30)가 잘린다
    regs = dump_names.split(
        dump_names.regions(dump_names.strings(data, cm, max_len=64, newline=True)), labels
    )
    for r in regs:
        if labels.get(r["start"]) not in KINDS:
            continue
        for off, jp in zip(r["offs"], r["items"], strict=True):
            if not jp.strip():
                continue
            codes, _ = exetext.raw_string(data, off)
            tb, budget = in_table.get(off, (None, 0))
            out[off] = {"jp": jp, "len": len(codes or []), "table": tb, "budget": budget}
    # 표 바로 뒤 첫 항목(스캐너 사각지대 ①) — 갈래는 주소로 다음 항목(짝)의 구역 라벨을 따른다.
    kind_at = {o: labels.get(r["start"]) for r in regs for o in r["offs"]}
    for off, mates in exetext.glued_entries(data, tables):
        if off in out or exetext.kind_of(mates, kind_at) not in KINDS:
            continue
        codes, _ = exetext.raw_string(data, off)
        if not codes or any(c not in cm and c != 1 for c in codes):
            continue
        jp = "".join(cm.get(c, "\n") for c in codes)  # 스캐너(`strings(newline=True)`)와 같은 읽기
        if jp.strip():
            tb, budget = in_table.get(off, (None, 0))
            out[off] = {"jp": jp, "len": len(codes), "table": tb, "budget": budget}
    for off in EXTRA_SITES.get(disc, []):
        if off in out:
            continue
        codes, _ = exetext.raw_string(data, off)
        if not codes or any(c not in cm and c != 1 for c in codes):
            continue
        jp = "".join(cm.get(c, "\n") for c in codes)  # 0x1 = 줄바꿈(스캐너 `newline=True` 와 같은 읽기)
        tb, budget = in_table.get(off, (None, 0))
        out[off] = {"jp": jp, "len": len(codes), "table": tb, "budget": budget}
    out.update(pool_sites(data, disc, out))
    for off, row in out.items():
        row["pool"] = in_pool(disc, off)  # 풀 행은 `poolpack` 이 재배치·압축으로 쓴다(줄당 24코드, 원문 길이가 아니다)
    return data, out


def load(disc):
    p = canon_path(disc)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        doc = json.load(f)
    return {int(k, 16): v for k, v in doc["strings"].items()}


def load_padded(disc):
    """{오프셋: {"jp": 지문, "kr": 문안}} — 앞에 0x0000 패드(가운데 정렬 빈 글자)가 붙은 문자열.

    🔴 이 문자열은 표 항목이 **패드 첫 0 을 가리켜** 스캐너(`raw_string`)가 「빈 문자열」로 읽는다 — 그래서 `strings` 에 못 들어간다(10-28 검수: 세이브/로드
       화면의 「セーブデータ」·「データがありません」·「ロードデータ」가 일본어로 남았다). 오프셋은 패드 첫 0 자리, 지문은 패드를 뺀 원문이다.
    """
    p = canon_path(disc)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        doc = json.load(f)
    return {int(k, 16): v for k, v in doc.get("padded", {}).items()}


def apply_padded(exe, disc, encode):
    """(넣은 수, 건너뛴 수) — 패드 문자열을 **제자리**에서 바꾼다(패드 + 글자 칸 수 안에서 가운데, 종결은 그대로)."""
    cm = textenc.charmap(disc)
    put = skipped = 0
    for off, row in sorted(load_padded(disc).items()):
        p = off
        while struct.unpack_from("<H", exe, p)[0] == 0:
            p += 2
        z = (p - off) // 2
        chars = []
        while not exetext.is_term(w := struct.unpack_from("<H", exe, p)[0]):
            chars.append(w)
            p += 2
        if script_canon.stamp(textenc.decode(chars, disc)) != row["jp"]:
            skipped += 1  # 원본이 달라졌다 — 조용히 덮지 않는다
            continue
        try:
            codes = ui_codes(encode, row["kr"])
        except KeyError:
            skipped += 1
            continue
        cap = z + len(chars)
        if len(codes) > cap:
            skipped += 1
            continue
        slack = cap - len(codes)
        new = [0] * (slack // 2) + codes + [0] * (slack - slack // 2)
        struct.pack_into(f"<{cap}H", exe, off, *new)
        put += 1
    return put, skipped


def save(disc, rows):
    rows = {f"0x{o:06X}": v for o, v in sorted(rows.items()) if v.get("kr")}
    p = canon_path(disc)
    padded = {f"0x{o:06X}": v for o, v in sorted(load_padded(disc).items())}
    if not rows:
        if os.path.exists(p) and not padded:
            os.remove(p)
            return
    doc = {"disc": disc, "strings": rows}
    if padded:
        doc["padded"] = padded
    with open(p, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)


def review_path(disc):
    return os.path.join(common.REVIEW_DIR, f"ui_{disc}.json")


def write_review(disc):
    """검토표 — 원문 + 우리 문안 + **쓸 수 있는 길이**. ⚠ 커밋 금지."""
    _, ss = sites(disc)
    have = load(disc)
    out = {}
    for off, s in sorted(ss.items()):
        out[f"0x{off:06X}"] = {
            "jp": s["jp"],
            "kr": have.get(off, {}).get("kr", ""),
            "limit": f"{poolpack.LINE_MAX}자" if s.get("pool") else (f"{s['len']}자" if s["table"] is None else f"칸 {s['budget']}B"),
        }
    os.makedirs(os.path.dirname(review_path(disc)), exist_ok=True)
    with open(review_path(disc), "w", encoding="utf-8") as f:
        json.dump({"disc": disc, "strings": out}, f, ensure_ascii=False, indent=1)
    return len(out)


def sync(disc):
    _, ss = sites(disc)
    p = review_path(disc)
    if not os.path.exists(p):
        raise SystemExit(f"검토표가 없다: {p}\n  먼저: uitext.py --disc {disc} --review")
    with open(p, encoding="utf-8") as f:
        doc = json.load(f)
    rows, n = {}, 0
    for k, row in doc["strings"].items():
        # ⚠ 문안은 **쓴 그대로** 옮긴다(앞뒤 공백·개행 포함). 원문이 한 낱말을 두 조각으로 벌려
        #   둔 곳(「は」「い」)에서 남는 조각은 공백으로 지우고, 이름 뒤에 붙는 조각(「が現れた」)은
        #   앞 공백이 곧 띄어쓰기이며, 원문 끝의 개행도 자리다 — strip 하면 셋 다 깨진다(09-27).
        kr = row.get("kr") or ""
        if not kr:
            continue
        off = int(k, 16)
        if off not in ss:
            raise SystemExit(f"0x{off:06X} 가 원본에 없다 — 검토표가 낡았다")
        rows[off] = {"jp": script_canon.stamp(ss[off]["jp"]), "kr": kr}
        n += 1
    save(disc, rows)
    return n


def check(disc):
    """(옮긴 줄, 전체, [사유])"""
    _, ss = sites(disc)
    canon = load(disc)
    bad = []
    orig = exe_bytes(disc)
    for off, row in sorted(canon.items()):
        s = ss.get(off)
        if s is None:
            bad.append(f"0x{off:06X}: 원본에 없는 자리")
            continue
        # 숫자 표식(0xEEEE) 바로 뒤 첫 코드는 숫자 값이다 — 번역은 그 코드를 `�<16진>` 으로 그대로 적어야 한다(글자로 풀면 다른 수가 찍힌다:
        #   수첩 게르드 나이 18 → 1598, 마스터 12-04)
        if off >= 2 and struct.unpack_from("<H", orig, off - 2)[0] == 0xEEEE:
            want = f"\ufffd{struct.unpack_from('<H', orig, off)[0]:03x}"
            if not row["kr"].startswith(want):
                bad.append(f"0x{off:06X}: 숫자 표식 뒤 값 코드가 아니다 — 문안 맨 앞에 {want!r}")
        if script_canon.stamp(s["jp"]) != row["jp"]:
            bad.append(f"0x{off:06X}: 원문 지문이 다르다 — 번역이 남의 자리에 붙었다")
            continue
        cap = poolpack.LINE_MAX if s.get("pool") else s["len"]
        # 빌드가 나중에 직접 덮어쓰는 자리(`OVERRIDDEN`)는 원문 칸 길이가 상한이 아니다 — 그 자리를 쓰는 쪽(`build.DETAIL_TITLES` 등)이 자기 예산을 단언한다
        #   (데이터 창 제목은 R2 꼬리로 옮겨져 「데이터가 없습니다.」 10자가 들어간다 — 10-25).
        if off in OVERRIDDEN.get(disc, ()):
            continue
        if (s["table"] is None or s.get("pool")) and kr_len(row["kr"]) > cap:
            bad.append(
                f"0x{off:06X}: 길이 초과 {kr_len(row['kr'])} > {cap} — "
                + ("읽을거리 풀은 줄당 24코드가 상한이다" if s.get("pool") else "표가 없는 자리는 고정이다")
            )
    return len(canon), len(ss), bad


# 🔴 표(포인터) 목표가 번역 자리 목록 밖인가 — sfc-ed1 에서 번역 단위 목록 밖을 가리키는 포인터 때문에 대사 101개가 일본어로 남았다(10-18).
#    실행파일 낱말·문장 표의 모든 목표는 UI 자리 ∪ 낱말 구역(고유명사 정본이 번역) ∪ 월드맵 패널(`check_panel`) 중 하나여야 한다.
TARGET_ALLOW = {
    "ed3": {
        0x976D6: "미해독 한자 조각 표(0x8CAB4) — 글자 목록, 화면 문장 아님",
        0x97CB8: "주문 이름 `ハチよせ` — 표 첫 항목(스캐너 사각지대 ①), 낱말 경로(고유명사 정본 100%)가 번역",
        0x9976C: "몬스터 이름 `イノシシ` — 같은 사유",
    }
}
PANEL_RANGE = {"ed3": (0x9B806, 0x9C04C)}


def table_targets_outside(targets, covered, panel, allow, is_empty):
    """표 목표 중 번역 자리(`covered`) · 패널 범위 · 빈 문자열 · 허용 목록 어디에도 없는 오프셋들(순수 함수 — 합성 테스트용)."""
    lo, hi = panel
    return sorted(
        o for o in set(targets) if o not in covered and not (lo <= o < hi) and o not in allow and not is_empty(o)
    )


def check_table_targets(disc):
    """(표 목표 수, 번역 자리 밖 [오프셋…])"""
    data, ss = sites(disc)
    cm = textenc.charmap(disc)
    labels = dump_names.REGIONS[disc]
    regs = dump_names.split(dump_names.regions(dump_names.strings(data, cm, max_len=64, newline=True)), labels)
    covered = set(ss) | {o for r in regs for o in r["offs"]}
    tables = exetext.scan_tables(data, cm) + exetext.detached_tables(data, disc)
    targets = [off for t in tables for _lo, _hi, starts in exetext.chunks(data, t["table"], t["base"], t["n"]) for off in starts]

    def is_empty(o):
        codes, _ = exetext.raw_string(data, o)
        return not codes

    return len(set(targets)), table_targets_outside(
        targets, covered, PANEL_RANGE.get(disc, (0, 0)), TARGET_ALLOW.get(disc, {}), is_empty
    )


RAW_TOKEN = re.compile("\ufffd([0-9a-f]{3,4})")


def ui_codes(encode, kr):
    """`encode(kr)` — 단 **`�<16진>` 은 그 코드 그대로** 넣는다(원문 표기와 같은 꼴).

    🔴 숫자 표식(`0xEEEE`)으로 끝난 문자열의 **다음 문자열 첫 코드는 숫자 글리프**다(그 코드 값이 곧 숫자) — 글자가 아니라서
       코드표에 없는 값(`�1388` = 5000)이 올 수 있고, 번역이 그 코드를 **바꾸면 표시가 다른 숫자가 된다.** 그래서 원문의 그 코드를
       번역 문안 맨 앞에 그대로 적는다(`kr_len` 도 그걸 한 코드로 센다).
    """
    out = []
    pos = 0
    for m in RAW_TOKEN.finditer(kr):
        if m.start() > pos:
            out += encode(kr[pos : m.start()])
        out.append(int(m.group(1), 16))
        pos = m.end()
    if pos < len(kr):
        out += encode(kr[pos:])
    return out


def kr_len(kr):
    return len(RAW_TOKEN.sub("x", kr))


def pack_fixed(exe, off, codes, orig_len, orig_term, pad_code=None):
    """표가 없는(길이 고정) 자리 하나를 쓴다 — 원본 자리·종결을 보존한다.

    🔴 **줄어든 만큼을 그냥 비우면 사고가 난다**(실측, ED3 2026-09-26) — 여기도 표 있는
    자리(`exetext.rebuild`)와 **같은 함정**이다. 시스템 설정 값 목록(메시지속도의
    「보통」「느림」)이 바로 이 경로로 들어가는데, 짧아진 자리를 `TERM_FFFF`(빈 문자열)로
    끊자 표를 안 보고 종결마다 이어 읽는 순차 스캔이 그 빈 문자열을 「목록 끝」으로 읽어
    「느림」이 통째로 안 보였다. `pad_code` 를 주면 안 보이는 채움 글자(스페이스)로 원래
    길이까지 늘리고 **원본 종결을 그 자리에 그대로 남긴다** — 화면엔 안 보이면서 순차
    스캐너도 표 기반 재구축도 둘 다 안전하다.
    """
    if pad_code is not None and len(codes) < orig_len:
        codes = list(codes) + [pad_code] * (orig_len - len(codes))
    struct.pack_into(f"<{len(codes)}H", exe, off, *codes)
    struct.pack_into("<H", exe, off + len(codes) * 2, orig_term)


def apply(exe, disc, encode):
    """실행파일 bytearray 에 정본을 넣는다. `encode(kr) -> [코드]`.

    반환: (넣은 수, 자리가 없어 건너뛴 수). 🔴 **건너뛴 건 원문 그대로 남는다** —
    조용히 빼면 화면에서 그 줄만 사라진다.
    """
    _, ss = sites(disc)
    canon = load(disc)
    try:
        pad_code = encode(" ")[0]
    except (KeyError, IndexError):
        pad_code = None
    put = skipped = 0
    by_table = {}
    for off, row in sorted(canon.items()):
        s = ss.get(off)
        if off in OVERRIDDEN.get(disc, ()):
            continue
        if s is not None and s.get("pool"):
            continue  # 읽을거리 풀 — `poolpack.apply` 가 따로 쓴다(재배치·압축)
        if s is None or script_canon.stamp(s["jp"]) != row["jp"]:
            skipped += 1
            continue
        try:
            codes = ui_codes(encode, row["kr"])
        except KeyError:
            skipped += 1
            continue
        if s["table"] is None:
            if len(codes) > s["len"]:
                skipped += 1
                continue
            _, orig_term = exetext.raw_string(bytes(exe), off)
            pack_fixed(exe, off, codes, s["len"], orig_term, pad_code)
            put += 1
        else:
            by_table.setdefault(s["table"], {})[off] = codes
    # 🔴 칸이 줄면 남는 슬랙을 `TERM_FFFF`(빈 문자열)로 채우던 게 실제 사고를 냈다 —
    #    일부 UI 목록(시스템 설정·메시지속도)은 표를 안 보고 종결마다 다음 문자열로
    #    이어 읽는 **순차 스캔**이라, 빈 문자열을 「목록 끝」으로 읽어 줄이 잘렸다
    #    (실측 2026-09-26, `docs/devlog.md`). 화면에 안 보이는 스페이스로 채워
    #    칸의 마지막 조각 뒤에 늘려 붙이면 순차 스캔도 표 기반 재구축도 둘 다 안전하다.
    for (tbl, base, n), want in by_table.items():
        ents = struct.unpack_from(f"<{n}H", bytes(exe), tbl)
        cur = []
        for x in ents:
            codes, _ = exetext.raw_string(bytes(exe), base + x)
            cur.append(want.get(base + x, codes or []))
        try:
            new, _ = exetext.rebuild(bytes(exe), tbl, base, n, cur, pad_code=pad_code)
        except exetext.ExeTextError:
            skipped += len(want)
            continue
        exe[:] = bytearray(new)
        put += len(want)
    p2, s2 = apply_padded(exe, disc, encode)
    return put + p2, skipped + s2


def lost_text(orig, new, disc, encode):
    """[사유] — 🔴 불변식 「정본 글자 = 구운 글자」(공백 빼고). `apply` 뒤에 부른다.

    표가 있는 자리는 재포장으로 **자리가 옮겨 가므로** 원본 표에서 항목 번호를 찾고 새 이미지의
    같은 표 항목을 따라가 읽는다. 원문 그대로 남기로 한(건너뛴) 자리는 뺀다.
    """
    _, ss = sites(disc)
    try:
        space = encode(" ")[0]
    except (KeyError, IndexError):
        space = None
    bad = []
    for off, row in sorted(load(disc).items()):
        s = ss.get(off)
        if off in OVERRIDDEN.get(disc, ()):
            continue
        if s is not None and s.get("pool"):
            continue  # 풀 행은 `poolpack.verify` 가 되읽어 본다
        if s is None or script_canon.stamp(s["jp"]) != row["jp"]:
            continue
        try:
            want = ui_codes(encode, row["kr"].replace(" ", ""))  # ⚠ split() 은 개행(0x01)까지 지운다
        except KeyError:
            continue
        where = off
        if s["table"] is not None:
            tbl, base, n = s["table"]
            ents = struct.unpack_from(f"<{n}H", orig, tbl)
            if off - base not in ents:
                continue
            k = ents.index(off - base)
            where = base + struct.unpack_from(f"<{n}H", new, tbl)[k]
        codes, _ = exetext.raw_string(new, where)
        have = [c for c in (codes or []) if c != space]
        if have != want and (s["table"] is not None or len(ui_codes(encode, row["kr"])) <= s["len"]):
            bad.append(f"0x{off:06X}: 구운 글이 정본과 다르다 ({len(have)} vs {len(want)}자)")
    return bad


def pool_rows(disc):
    """{오프셋: 번역문} — 읽을거리 풀에 든 정본 행(원문 지문이 맞는 것만). `poolpack.apply` 의 입력."""
    _, ss = sites(disc)
    out = {}
    for off, row in load(disc).items():
        s = ss.get(off)
        if s is None or not s.get("pool") or off in OVERRIDDEN.get(disc, ()):
            continue
        if script_canon.stamp(s["jp"]) != row["jp"]:
            continue
        out[off] = row["kr"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disc", choices=common.DISC_NAMES, default="ed3")
    ap.add_argument("--review", action="store_true")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    common.verify_source(a.disc)
    if a.review:
        print(f"{a.disc}: UI 검토표 {write_review(a.disc)}줄 → {review_path(a.disc)}  ⚠ 커밋 금지")
        return 0
    if a.sync:
        print(f"{a.disc}: 정본으로 옮긴 줄 {sync(a.disc)}")
        return 0
    n, total, bad = check(a.disc)
    print(f"{a.disc}: UI 문안 {n}/{total}줄 ({n * 100 // max(total, 1)}%)")
    for m in bad[:10]:
        print(f"  🔴 {m}")
    if a.check and a.disc in TARGET_ALLOW:
        nt, outside = check_table_targets(a.disc)
        print(f"{a.disc}: 표 목표 {nt} · 번역 자리 밖 {len(outside)}")
        for o in outside[:10]:
            print(f"  🔴 0x{o:06X}: 표가 가리키는데 UI 자리·낱말 구역·패널 어디에도 없다 — 번역 목록 밖")
        if outside:
            return 1
    if a.check:
        print(f"{a.disc}: UI 문안 — {'🔴 어긋났다' if bad else '✅ 원본과 맞는다'}")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
