"""공용 이름 검사 어댑터 — **ED3 문안 전체**를 `(자리, 원문 줄, 우리 줄|None, 갈래)` 로 낸다.

    python3 scripts/check/check_names.py --game ps1-ed3 --list

🔴 **이름을 안 든다**(마스터 2026-10-07). 정본은 `shared/canon`(잣대 `canon/names.py` + 고유명사 `canon/nouns/ed3.json`)
이 보고, 여기는 **원문을 읽어 우리 줄과 짝짓기만** 한다.

⚠ **ED3 디스크만이다**(`TITLE = "ed3"`). ED4 고유명사는 정본 `nouns/ed4.json` 에 있으나 ED4 는 보류(마스터 2026-09-15) — 열 때 어댑터를 디스크별로 가른다.

## 두 층

- **씬 대사** — `script.members("ed3")`(원본 ISO 에서 그 자리에서 푼 조각 원문)와 `script.load("ed3")`
  (커밋된 번역 정본). 번역 안 된 조각은 **None** 으로 낸다(분모가 거짓말을 안 하게 — 지금 165/33,975줄).
- **UI 문안**(메뉴·HUD·전투·시스템 메시지·주문 설명·메모) — `uitext.sites("ed3")`(실행파일에서 푼 원문)와
  `uitext.load("ed3")`(커밋된 정본). 미번역은 None.

- **실행파일 낱말·문장 풀**(`exe:0x…`) — 표·빈틈의 닻을 가리지 않고 구역의 읽히는 문자열 전부. UI 정본에 든 것은 위 `ui:` 로 이미 나오니 뺀다.

🔴 **안 보는 구간**(어댑터가 못 닿는 곳):
- 그림 속 글(타이틀·오프닝·엔딩·크레딧 — `narration_ed3.json` 은 우리 문안만 있고 원문은 그림이다).
- 타이틀 「이어서 하기」 화면(BIOS 폰트 — SLPS 의 슬롯 지명 표는 `patch_title_font` 가 사전으로 채운다).
- 대사 밖 이름이 **그림으로만** 나오는 자리.

⚠ **원본 이미지가 있어야 돈다**(빌드는 불필요) — 원문은 디스크에서, 우리 문안은 커밋된 JSON 에서 온다.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import script as S
import uitext as U

TITLE = "ed3"  # 작품 정본 — shared/canon/nouns/ed3.json (ED3 디스크만)
_DISC = "ed3"
CANON_GATE = True  # 정본(shared/canon) 어긋남을 실패로 친다 — 사전 적용 2단계 전환 끝(10-08)
DIALOG, SLOT = "dialog", "slot"  # 갈래 — 대사는 지명 띄어쓰기까지 잰다, UI(표·메뉴·이름 칸)는 무시한다(마스터 10-07)


_MEMBERS = []


def _members():
    """`S.members` 는 아카이브 전체를 풀고 파싱한다 — 씬 짝과 창 짝이 같은 것을 두 번 만들던 것을 한 번으로(프로세스 안에서만)."""
    if not _MEMBERS:
        _MEMBERS.append(S.members(_DISC))
    return _MEMBERS[0]


def _hand_break_windows():
    """{멤버 키: {조각 번호: 같은 창 한글 전체}} — 손 개행으로 한 문장이 창 안 조각들에 갈려 있는 창.

    번역이 문장을 원문과 다른 자리에서 줄 바꾸면(예: 「어떤 챠펠 마법을 / 내려 드릴까요?」 — 원문은 「어떤 / チャッペル魔法を…」) 이름이 든 조각이
    원문과 한글에서 달라진다. 조각 단위 이름 검사는 그걸 어긋남으로 보지만 문안은 그대로다 — 이름이 든 원문 조각의 한글을 창 한글 전체로 잰다.
    창은 머리 인자(`0F 03 …`)가 든 것까지 보는 `check_var_spacing.chains` 에서 온다(`scriptmap.window_chains` 는 그런 창을 건너뛴다)."""
    import check_var_spacing as V

    out = {}
    for member, _head, chain, kr in V.chains(_DISC):
        ids = [p for p, _ in chain]
        if len(ids) < 2 or any(not kr.get(i) for i in ids):
            continue
        joined = " ".join(kr[i] for i in ids)
        for i in ids:
            out.setdefault(member, {})[i] = joined
    return out


def _scene_pairs():
    canon = S.load(_DISC)
    wins = _hand_break_windows()
    for archive, member, segs in _members():
        have = canon.get((archive, member), {})
        key = S.key_of(archive, member)
        wmap = wins.get(key, {})
        for i, jp in segs:
            if not jp.strip():
                continue
            kr = have.get(i, {}).get("kr")
            # 조각 한글에 이름이 없고 같은 창 한글 전체엔 있는 조각만 창 전체로 잰다 — 나머지(이름이 제자리에 있거나 아예 없는 조각)는 전과 같다.
            if kr and i in wmap and _name_missing_but_in_window(jp, kr, wmap[i]):
                kr = wmap[i]
            yield f"scn:{key}[{i}]", jp, (kr or None), DIALOG


_NAMES = []


def _name_missing_but_in_window(jp, kr, window_kr):
    if not _NAMES:
        import sys as _sys

        import common

        shared = os.path.join(os.path.dirname(os.path.dirname(common.ROOT)), "shared")
        if shared not in _sys.path:
            _sys.path.append(shared)
        import canon as _canon

        _NAMES.extend((j, k) for _c, j, k in _canon.all_names(TITLE) if len(j) >= 2)
    for j, k in _NAMES:
        if j in jp and k not in kr and k in window_kr:
            return True
    return False


def _chain_crosses(chain, jp_of, names):
    """창(chain) 하나에 **조각 경계에 걸쳐** 나오는 이름이 하나라도 있나. 걸친 자리가 조각 하나에 온전히 든 **다른 이름**과 겹치면
    (「アンデラ|城下町」의 「城」 — 「アンデラ城」 과 「城下町」 이 한 글자를 나눠 쓴다) 이름 둘이 서로 먹는 것이니 세지 않는다.

    ⚠ 속도(11-27): 예전엔 이름마다 `inside`(조각 안에 든 이름 위치)를 다시 만들었다 — 이름 수천 × 조각 전부. `inside` 는 이름과 무관하니
    창당 한 번만 만들고, 합친 글에 없는 이름은 후보에서 뺀다(없으면 `find` 가 안 돌아 결과가 같다)."""
    joined = "".join(jp_of[i] for i in chain)
    cands = [nm for nm in names if nm in joined]
    if not cands:
        return False
    bounds, pos = [], 0
    for i in chain:
        bounds.append((pos, pos + len(jp_of[i])))
        pos += len(jp_of[i])
    inside = []  # 조각 하나 안에 온전히 든 이름의 (시작, 끝)
    for lo, hi in bounds:
        seg = joined[lo:hi]
        for other in cands:
            k = seg.find(other)
            while k >= 0:
                inside.append((lo + k, lo + k + len(other)))
                k = seg.find(other, k + 1)
    for nm in cands:
        k = joined.find(nm)
        while k >= 0:
            span = (k, k + len(nm))
            whole = any(lo <= span[0] and span[1] <= hi for lo, hi in bounds)
            if not whole and not any(a < span[1] and span[0] < b for a, b in inside):
                return True
            k = joined.find(nm, k + 1)
    return False


def _window_pairs():
    """**이어진 문장** — 대사 창(`0F 90 …` 시퀀스) 하나의 조각들을 한 줄로 낸다(sfc-ed2 10-20: 조각 단위로만 재면 이름·정본·인사가 조각 경계에
    걸쳐 둘로 갈린 자리를 못 본다). 조각 단위 짝은 그대로 두고 **창 단위 짝을 더한다**(`scn:<키>#win<n>`) — 번역 안 된 조각이 낀 창은 건너뛴다."""
    import sys as _sys

    import common
    import scriptmap

    shared = os.path.join(os.path.dirname(os.path.dirname(common.ROOT)), "shared")
    if shared not in _sys.path:
        _sys.path.append(shared)
    import canon as _canon

    names = sorted({jp for _c, jp, _kr in _canon.all_names(TITLE) if len(jp) >= 2}, key=len, reverse=True)
    canon = S.load(_DISC)
    fs = common.iso_files(_DISC)
    arcs = {}  # 아카이브당 한 번만 읽고 파싱한다(예전엔 멤버마다 다시)
    for archive, member, segs in _members():
        have = canon.get((archive, member), {})
        if not have:
            continue
        if archive not in arcs:
            lba, size = fs[archive]
            data = common.read_lba(_DISC, lba, size)
            arcs[archive] = (data, common.arc_parse(data)[1])
        data, ents = arcs[archive]
        off, sz = next((o, z) for n, o, z in ents if n == member)
        mem = data[off : off + sz]
        info = scriptmap.parse(mem)
        jp_of = dict(segs)
        key = S.key_of(archive, member)
        for n, chain in enumerate(scriptmap.window_chains(mem, info)):
            if len(chain) < 2:
                continue
            krs = [have.get(i, {}).get("kr") for i in chain]
            if any(not k for k in krs) or any(i not in jp_of for i in chain):
                continue
            joined = "".join(jp_of[i] for i in chain)
            # 조각 하나 안에 온전히 든 이름은 조각 단위 짝이 이미 잰다 — **조각 경계에 걸친 이름이 있는 창**만 더한다(이중 계상·승인 예외 중복을 피한다).
            if not _chain_crosses(chain, jp_of, names):
                continue
            yield f"scn:{key}#win{n}", joined, " ".join(krs), DIALOG


def _ui_pairs():
    _, sites = U.sites(_DISC)
    have = U.load(_DISC)
    for off, s in sorted(sites.items()):
        kr = have.get(off, {}).get("kr")
        yield f"ui:0x{off:06X}", s["jp"], (kr or None), SLOT


def _exe_pairs():
    """실행파일 **낱말·문장 풀** 전체 중 UI 정본이 안 든 것 — 월드맵 장소 패널(`ディーネ`)이 이 분모 밖이라 검사를 빠져나갔다(마스터 실기 10-08).

    표가 가리키든 안 가리키든(빈틈의 닻 포함) 구역(`dump_names.REGIONS`)의 **읽히는 문자열**(미해독 한자 `�` 가 없는 것)을 낸다.
    우리 줄은 사전 값(없으면 None = 미번역 분모). 이름 갈래(person·item·spell·monster·place·rank)와 읽을거리(menu·text)를 같이 센다.
    """
    import importlib.util
    import struct

    import dump_names
    import exetext
    import textenc

    # ⚠ 공용 검사기 경로엔 옛 패키지 `shared/glossary` 가 있어 이름 `glossary` 가 가려질 수 있다 — 게임 쪽 모듈은 경로로 연다.
    spec = importlib.util.spec_from_file_location("ed3_glossary", os.path.join(os.path.dirname(os.path.abspath(__file__)), "glossary.py"))
    glossary = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(glossary)

    exe = U.exe_bytes(_DISC)
    _, sites = U.sites(_DISC)
    words = dict(glossary.flat(_DISC))
    reg = sorted(dump_names.REGIONS[_DISC].items())
    for i, (st, kind) in enumerate(reg):
        if kind == "noise":
            continue
        end = reg[i + 1][0] if i + 1 < len(reg) else st + 0x400
        p = st
        while p < end:
            codes, _t = exetext.raw_string(exe, p)
            if codes is None:
                break
            if codes and p not in sites:
                jp = textenc.decode(codes, _DISC)
                if jp.strip() and "�" not in jp:
                    yield f"exe:0x{p:06X}", jp, (words.get(jp) or None), SLOT
            p += 2 * (len(codes) + 1)
            while p < end and exetext.is_term(struct.unpack_from("<H", exe, p)[0]):
                p += 2


def pairs():
    """[(자리, 원문 줄, 우리 줄|None, 갈래)] — ED3 문안 전체. 미번역 줄도 None. 갈래: 씬 대사 dialog · UI 문안 slot · 실행파일 낱말 풀 slot."""
    yield from _scene_pairs()
    yield from _window_pairs()
    yield from _ui_pairs()
    yield from _exe_pairs()
