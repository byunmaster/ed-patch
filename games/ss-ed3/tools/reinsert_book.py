"""`BOOK*.BIN` 재삽입 — 문단 번역을 **줄로 다시 나눠** 제자리에 되끼운다.

🔴 **줄 수를 원문과 같게** 맞춰야 한다. 줄 하나가 독립 문자열이고 오프셋이 고정이라,
하나라도 남거나 모자라면 그 뒤가 통째로 어긋난다(설명문에서 배운 것과 같다).
모자라면 **빈 줄을 끝에 붙이고**, 넘치면 그 문단은 **원문을 그대로 둔다**(문안을 줄여야 한다).

⚠ 줄마다 **제 칸을 지킨다** — 남는 자리는 전각 공백, 넘치면 못 넣는다.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import itertools

import book as B
import book_center as BC
import book_layout as P
import book_units as U
import common as C
import hangul_map as H
import strtab as S

SCRIPT_DIR = os.path.join(C.GAME_DIR, "script", "book")


LINE_B = 24  # 화면 한 줄 = 전각 12자
SPILL = 2  # 줄을 더할 때 여유를 빌려 올 뒤쪽 쪽 수
PAGE_LINES = 13  # 한 쪽 줄 수 한도 — 원판 최대(58쪽이 13줄)
ADDED = []  # 줄을 더한 문단(보고용)
REMOVED = []  # 책마다 지운 줄 칸 수(보고용)


def table(stem):
    p = os.path.join(SCRIPT_DIR, f"{stem}.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def center_line(kr, rows, widths):
    """한 줄짜리 문단의 **앞 여백을 원판 잉크 가운데(또는 오른쪽 끝)에 실제 화면 잉크로 맞춘다** — 제목쪽·제N권·지명 목록 같은 전각 공백으로 맞춘 줄.

    🔴 12-03(마스터 「중앙정렬 애프터도 제대로 안됐는데?」): 칸 수로만 계산하면 글리프 좌우 여백·부호 폭 때문에 줄마다 −8~+4px 어긋났다(책08 제목쪽).
    `book_center.ink_px` 가 원판 줄과 우리 줄의 **출력 화소 잉크 구간**을 재서(검산: 원판 237.0 · 우리 옛 줄 240.5·236.0·228.5 가 실화면 실측과 ≤0.5px 일치) 앞 여백 칸 수를 고른다.
    원판 줄이 오른쪽 끝에 닿아 있으면(여백 + 글자 수 ≥ 줄 칸) 오른쪽 잉크 끝을 맞춘다. 앞 여백 2 미만(들여쓰기뿐인 본문)·여러 줄 문단은 건드리지 않는다.
    """
    import book_center as BC

    if len(rows) != 1 or not widths:
        return kr
    jp = rows[0]
    lead = len(jp) - len(jp.lstrip(B.INDENT))
    ink = len(jp.strip(B.INDENT))
    #   ＜…＞ 한 줄 제목은 원판이 줄을 꽉 채워 들여쓰기가 없어도 가운데 꼴이다(qa 12-03 C9 — 「＜마이 일기＞」 −12px)
    title = jp.strip(B.INDENT).startswith("＜") and jp.strip(B.INDENT).endswith("＞")
    if (lead < 2 and not title) or ink == 0 or "|" in kr:
        return kr
    room = widths[0] // 2
    body = B.tidy_spaces(B.to_fullwidth(kr)).strip(B.INDENT)
    n = len(body)
    if n == 0 or n > room:
        return kr
    want = BC.ink_px(jp.rstrip(B.INDENT), "jp")
    if want is None:
        return kr
    right = lead + ink >= BC.PAGE_COLS and not title  # 줄을 꽉 채운 원판 줄 = 오른쪽 끝 맞춤(제목은 가운데)
    best = None
    for new in range(room - n + 1):
        got = BC.ink_px(B.INDENT * new + body, "kr")
        if got is None:
            return kr
        err = abs(got[1] - want[1]) if right else abs((got[0] + got[1]) - (want[0] + want[1])) / 2
        if best is None or err < best[0]:
            best = (err, new)
    return B.INDENT * best[1] + body


def quote_break(base, rows, widths):
    """원판이 **닫는 따옴표로 끝낸 첫 줄**(그 뒤에 서술이 새 줄로 이어짐)은 우리도 닫는 따옴표 뒤에서 줄을 가른다(`|`).

    🔴 12-03(마스터 12-03 책08 쪽3 「「지금 내건 / 어울리지…」 사피는」 개행이 어색): 원판은 「…』」 로 대사 줄을 끝내고 서술을 새 줄에서 시작하는데,
    우리 문안은 한 문장으로 이어 써서 대사 끝줄에 서술이 딸려 붙었다. 앞 줄에 담길 때만 가른다(안 담기면 그대로 — 조판 몫).
    """
    if len(rows) < 2 or "|" in base:
        return base
    first = rows[0].rstrip(B.INDENT)
    if not first.endswith(("』", "」")):
        return base
    cut = min((base.find(c) for c in "｣」" if base.find(c) >= 0), default=-1)
    if cut < 0 or cut + 1 >= len(base.rstrip(B.INDENT)):
        return base
    head, tail = base[: cut + 1], base[cut + 1 :].lstrip(B.INDENT)
    lead = len(rows[0]) - len(rows[0].lstrip(B.INDENT))
    if head.startswith(B.INDENT):
        head = B.INDENT * lead + head.lstrip(B.INDENT)
    return head + "|" + tail


BREAK_AFTER = "．，…！？"
SEG = object()  # `greedy` 안에서 조각 경계 표시
HANG = "．，｣」"  # 13번째 칸에 걸쳐도 되는 줄 끝 부호
CLOSERS = "｣」』＞）＇"


def greedy(text, cols=LINE_B // 2):
    """어절 단위로 **앞에서부터 채우는** 줄바꿈 → 줄 목록(낱말 하나가 한 줄보다 길면 None). `|` 는 강제 줄가름, 조각 맨 앞 전각 공백(들여쓰기)은 살린다.

    🔴 12-03 실화면(책08 쪽4): DP(`book.split_to`)는 줄 수가 정해지면 글을 고르게 펴서 12칸 줄에 6칸만 찬 줄이 섞인다 — 책은 앞에서부터 채우고 끝 줄만 짧은 꼴이 읽기 편하다.
    """
    out = []
    for seg in text.split("|"):
        lead = len(seg) - len(seg.lstrip(B.INDENT))
        cur = B.INDENT * lead
        fresh_line = True
        #   토막 = (붙임표, 글) — 어절 사이는 전각 공백으로, **문장 부호 뒤(공백 없이 이어 쓴 자리)** 는 빈 붙임으로 잇되 거기서도 줄을 끊을 수 있다
        toks = []
        for w in seg.strip(B.INDENT).split(B.INDENT):
            if not w:
                continue
            glue = B.INDENT
            piece = ""
            for i, ch in enumerate(w):
                piece += ch
                nxt = w[i + 1] if i + 1 < len(w) else ""
                if ch in BREAK_AFTER and nxt and nxt not in BREAK_AFTER and nxt not in CLOSERS:
                    toks.append((glue, piece))
                    glue, piece = "", ""
            if piece:
                toks.append((glue, piece))
        for glue, w in toks:
            cand = cur + w if fresh_line else cur + glue + w
            #   원판처럼 **줄 끝 부호 하나는 13번째 칸에 걸친다**(원판 26B 줄 27곳 — 전부 끝이 。、』)
            wd = BC.width(cand)  # 반각 따옴표(`｢｣＇`)는 반 칸
            #   반 칸(반각 따옴표 하나)은 넘쳐도 된다 — 13번째 칸의 왼쪽 반이다
            if wd <= cols + 0.5 or (wd <= cols + 1 and cand[-1] in HANG and (len(cand) < 2 or cand[-2] not in HANG)):
                cur, fresh_line = cand, False
                continue
            if fresh_line or BC.width(w) > cols:
                return None
            out.append(cur)
            cur, fresh_line = w, False
        out.append(cur)
        #   끝 줄에 **2자 이하 어절 하나만** 남으면(「때，」·「한다．」) 앞 줄 끝 어절을 내려 붙인다 — 앞 줄에 어절이 둘 이상이고 내려도 폭에 들 때만
        seg_start = len(out) - 1
        while seg_start > 0 and out[seg_start - 1] is not SEG:
            seg_start -= 1
        if len(out) - seg_start >= 2:
            last, prev = out[-1], out[-2]
            bare = "".join(c for c in last if c not in BREAK_AFTER + CLOSERS + B.INDENT)
            if B.INDENT not in last.strip(B.INDENT) and len(bare) <= 2:
                body = prev.rstrip(B.INDENT)
                #   앞 줄을 가를 자리 = 마지막 어절 사이 공백, 또는 문장 부호 바로 뒤(공백 없이 이어 쓴 자리) 가운데 더 뒤쪽
                sp = body.rfind(B.INDENT)
                pu = max((i + 1 for i, c in enumerate(body[:-1]) if c in BREAK_AFTER and body[i + 1] not in BREAK_AFTER + CLOSERS), default=-1)
                cut = max(sp, pu)
                if cut > 0:
                    head, word = body[:cut], body[cut:].lstrip(B.INDENT)
                    if head.strip(B.INDENT) and BC.width(word + B.INDENT + last) <= cols + 1:
                        out[-2], out[-1] = head, word + B.INDENT + last
        out.append(SEG)
    return [x for x in out if x is not SEG]


def patch(data, stem, tbl, hg):
    """두 번 돈다 — 첫 판에서 **지워서 빈 줄 칸**을 쪽마다 센 뒤, 둘째 판은 그 여유를 처음부터 알고 줄을 더한다(앞 문단이 뒤 문단이 비울 칸을 못 쓰던 것). 둘째 판이 쪽 한도를 넘으면 첫 판 그대로."""
    first = _patch(data, stem, tbl, hg, None)
    if not tbl or not LAST:
        return first
    info = dict(LAST)
    try:
        second = _patch(data, stem, tbl, hg, info["freed"])
        if not second[2] or first[2]:
            first, info = second, dict(LAST)
    except AssertionError:
        pass
    ADDED.extend(info["added"])
    REMOVED.append(info["removed"])
    NOTES.extend(info["notes"])
    LAYOUTS[stem] = info["plan"]
    return first


LAST = {}
LAYOUTS = {}  # 책 → 배치 계획
NOTES = []  # 깨끗하게 못 싼 문단(띄어쓰기 줄임·낱말 갈림) — 보고용


def _patch(data, stem, tbl, hg, credit):
    """`(새 bytes, 넣은 문단 수, [문제])` — 파일 크기 불변."""
    if not tbl:
        return data, 0, []
    # ⚠ **덤프가 아니라 파일에서 읽는다** — 덤프 JSON 에는 `raw` 가 없어 칸 길이를 모른다.
    #   `book.load_lines` 는 눈으로 훑는 용도고, 되끼울 땐 원본 바이트가 필요하다.
    lines = [
        dict(s, text=S.text_of(s["raw"]))
        for s in S.strings(data, S.load_base(f"/SYSTEM/{stem}.BIN"))
    ]
    if not lines:
        return data, 0, []
    out = bytearray(data)
    done, bad, squeezed, cut = 0, [], 0, 0
    fresh = {}  # 줄 오프셋 → 새 바이트(끝 공백 뺀 것)
    extra = {}  # 줄 오프셋 → 그 줄 **뒤에 끼울** 새 줄 바이트(줄 추가)
    added = []
    removed = 0
    pgs = P.pages(data)
    #   쪽마다 남은 줄 칸. 줄을 더할 쪽이 차 있으면 **끝 줄을 다음 쪽 머리로 넘긴다**(아래 다시 쌀 때) — 그래서 여유는 그 쪽부터 `SPILL` 쪽 앞까지 합쳐 본다
    room = [PAGE_LINES - len(g["ptrs"]) + (credit or {}).get(g["at"], 0) for g in pgs]
    page_ix = {p: n for n, g in enumerate(pgs) for p in g["ptrs"]}
    order = {p: k for k, p in enumerate(p for g in pgs for p in g["ptrs"])}  # 줄 → 책 전체에서 몇 번째 줄 칸(스페이서 포함)
    page_at = {p: g["at"] for g in pgs for p in g["ptrs"]}
    freed = {}
    notes = []
    plan = []  # (문단 번호, 첫 줄 번호, 원판 줄들, 우리 줄들) — 검사기(`book_audit`)가 읽는다
    LAST.clear()
    for pi, (at, rows) in enumerate(B.paragraphs(lines)):
        kr = tbl.get(str(pi))
        if kr is None:
            continue
        #   🔴 12-03: 줄 칸은 고정 슬롯이 아니다 — 쪽마다 줄 포인터 표가 NUL 끝 문자열을 가리킨다(`book_layout`). 줄 폭은 **화면 한 줄(12자 = 24B)** 까지 쓰고
        #     (원판 줄이 더 길면 그 길이 — 끝 부호가 걸린 13자 줄), 바이트는 쪽 블록 합계로만 센다(아래 `repack`). 끝 공백은 안 쓴다.
        widths = [max(len(x["raw"]), LINE_B) for x in lines[at : at + len(rows)]]
        kr = center_line(kr, rows, widths)
        #   🔴 **전각으로 바꾸고 넣는다** — 반각이 하나만 끼어도 책 화면은 그 뒤를 통째로
        #     뭉갠다(`book.FULLWIDTH` 의 설명). 부호에 붙는 공백은 여기서 뺀다.
        base = B.tidy_spaces(B.to_fullwidth(kr))
        #   🔴 12-03 마스터 기준: 원판 구조(대사 줄 끝 = 닫는 따옴표 · 서술은 새 줄)를 최대한 지키고, **칸이 모자라면 어절 단위 개행으로 줄을 늘린다(문안 단축·띄어쓰기 줄임보다 먼저)**.
        #     후보 = [따옴표 가름 · 줄 수 그대로] → [가름 · 한 줄 더] → [가름 없이 그대로] → [가름 없이 한 줄 더]. 「깨끗하다」 = 띄어쓰기 안 줄임 + 낱말 안 갈림.
        #     한 줄 더는 그 문단 끝 줄이 놓인 쪽에 줄 칸이 남아 있을 때만(쪽당 `PAGE_LINES`).
        #     🔴 실화면(12-03 책08 쪽4)에서 본 것: 원판 줄 수에 맞춰 고르게 펴면 12칸 줄에 6칸만 찬 줄이 생긴다 → **깨끗하게 들어가는 가장 적은 줄 수**로 싼다.
        #     남는 줄 칸은 지우고(쪽이 짧아진다), 모자라면 그 쪽에 남은 줄 칸만큼 더한다.
        broken = quote_break(base, rows, widths)
        last_off = lines[at + len(rows) - 1]["off"]
        lp = page_ix.get(last_off)
        #   🔴 원판 빈 줄은 그대로 둔다(마스터 12-03 「책은 원본이 빈줄이면 같이 맞추자」). 문단 줄 **사이에 빈 줄(스페이서)이 끼어 있는** 문단(한 줄 걸러 쓴 쪽·목록)은
        #     줄 수를 바꾸면 빈 줄이 겹치거나 사라진다 → 원판 줄 수 그대로 싼다.
        offs = [x["off"] for x in lines[at : at + len(rows)]]
        spaced = any(order[b_] - order[a_] != 1 for a_, b_ in itertools.pairwise(offs) if a_ in order and b_ in order)
        max_n = len(rows) + (max(sum(room[lp : lp + 1 + SPILL]), 0) if lp is not None and not spaced else 0)
        min_n = len(rows) if spaced else 1
        pick = None
        for txt in ([broken] if broken != base else []) + [base]:
            g = greedy(txt) if len(rows) > 1 else None  # 한 줄 문단(제목·가운데 줄)은 앞 여백을 `center_line` 이 정했다 — 그대로
            if g and min_n <= len(g) <= max_n and all(x.strip(B.INDENT) for x in g):
                pick = (txt, g, 0, len(g))
                break
            for n in range(min_n, max_n + 1):
                ws = [max(widths[k], LINE_B) if k < len(widths) else LINE_B for k in range(n)]
                t2, dropped = B.fit_spaces(txt, ws)
                got, ok = B.split_to(t2, ws)
                if ok and not dropped and not B.word_cuts(t2, got) and all(g.strip(B.INDENT) for g in got):
                    pick = (t2, got, 0, n)
                    break
            if pick:
                break
        if pick is None:  # 깨끗한 배치가 없다 — 옛 길(띄어쓰기를 줄여 원판 줄 수에 넣는다)
            kr2, dropped = B.fit_spaces(base, widths)
            if not B.split_to(kr2, widths)[1] and "|" in base:
                kr2, dropped = B.fit_spaces(B.tidy_spaces(base.replace("|", "　")), widths)
            new, ok = B.split_to(kr2, widths)
            pick = (kr2, new, dropped, len(rows))
            if not ok:
                bad.append(f"{stem}[{pi}]: 원문 {sum(widths)}칸에 안 들어간다 — {kr[:24]}…")
                continue
        kr2, new, dropped, n = pick
        groups = [(offs, list(new))]
        #   🔴 빈 줄이 낀 문단: `|` 로 가른 조각 수가 **빈 줄로 갈린 줄 묶음 수**와 같으면 조각마다 제 묶음 안에서 싼다(대사 줄 / 빈 줄 / 서술 — 책19·08 꼴).
        #     묶음마다 줄이 남으면 지우고 모자라면 그 묶음 끝에 더한다. 빈 줄 자체는 안 건드린다.
        gaps = [False] + [order[b_] - order[a_] != 1 for a_, b_ in itertools.pairwise(offs)]
        units = U.jp_units(rows, gaps)
        if len(units) > 1:
            runs = [[offs[k] for k in u] for u in units]
            akr = U.align(rows, units, tbl[str(pi)])
            segs = [B.tidy_spaces(B.to_fullwidth(x)) for x in akr.split("|")] if akr else []
            laid = None
            if len(segs) == len(rows) != len(runs):  # 손으로 줄마다 가른 문안 — 줄 하나가 한 단위
                units = [[k] for k in range(len(rows))]
                runs = [[o] for o in offs]
            if len(segs) == len(runs):
                laid = []
                for u, x in zip(units, segs, strict=True):
                    #   들여 쓴 한 줄 단위(가운데 줄·따로 쓴 인용)는 원판 줄의 잉크 가운데에 맞춘다
                    if len(u) == 1:
                        x = center_line(x, [rows[u[0]]], [LINE_B])
                    laid.append(greedy(x))
                if any(g is None or not all(y.strip(B.INDENT) for y in g) for g in laid):
                    laid = None
            if laid is not None:
                need = sum(max(len(g) - len(r), 0) for g, r in zip(laid, runs, strict=True))
                if need > max(sum(room[lp : lp + 1 + SPILL]), 0):
                    laid = None
            if laid is None:
                notes.append(f"{stem}[{pi}] 구조 단위 {len(units)} 에 못 맞춤(조각 {len(segs)}) — 문단 통째로 싼다")
            else:
                groups = list(zip(runs, laid, strict=True))
                kr2, dropped = "|".join(segs), 0
                new = [y for g in laid for y in g]
        plan.append((pi, at, rows, list(new), kr2))
        squeezed += bool(dropped)
        cut += B.word_cuts(kr2, new)
        if dropped or B.word_cuts(kr2, new):
            notes.append(f"{stem}[{pi}] 띄어쓰기 −{dropped} · 낱말 갈림 {B.word_cuts(kr2, new)}")
        ok_all = True
        for _goffs, glines in groups:
            for x in glines:
                raw = H.encode_kr(x.rstrip(B.INDENT) or B.INDENT, hg)
                #   화면 폭 12칸(+끝 부호 한 칸, `greedy`) — 반각 따옴표는 반 칸. ⚠ 전각 판정은 두 바이트씩 걷어 선두 바이트만 본다
                if BC.width(x.rstrip(B.INDENT)) > LINE_B // 2 + 1 or len(raw) % 2:
                    bad.append(f"{stem}[{pi}]: 줄이 화면 폭을 넘는다({BC.width(x)}칸) — {x[:14]}")
                    ok_all = False
                elif any(not (0x81 <= raw[q] <= 0x9F or 0xE0 <= raw[q] <= 0xEF) for q in range(0, len(raw), 2)):
                    bad.append(f"{stem}[{pi}]: 전각이 아닌 자리가 있다 — {x[:14]}")
                    ok_all = False
        if not ok_all:
            continue
        for goffs, glines in groups:
            enc = [H.encode_kr(x.rstrip(B.INDENT) or B.INDENT, hg) for x in glines]
            for o, raw in zip(goffs, enc, strict=False):
                fresh[o] = raw
            if len(enc) > len(goffs):
                need = len(enc) - len(goffs)
                gp = page_ix[goffs[-1]]
                for k in range(gp, min(gp + 1 + SPILL, len(room))):  # 가까운 쪽 여유부터 쓴다
                    use = min(max(room[k], 0), need)
                    room[k] -= use
                    need -= use
                extra[goffs[-1]] = enc[len(goffs) :]
                added.append(f"{stem}[{pi}]+{len(enc) - len(goffs)}")
            for o in goffs[len(enc) :]:
                fresh[o] = None  # 줄 칸을 지운다
                freed[page_at[o]] = freed.get(page_at[o], 0) + 1
                if credit is None:
                    room[page_ix[o]] += 1
                removed += 1
        done += 1
    #   책 전체를 다시 싼다(`book_layout.repack_all`) — 끝 공백을 뺀 만큼 남는 바이트를 책 안에서 함께 쓴다.
    known = {p for g in pgs for p in g["ptrs"]}
    for off in fresh:
        if off not in known:
            bad.append(f"{stem}: 줄 {off:#x} 가 쪽 포인터 표에 없다")
    if fresh and pgs:
        raws = []
        for g in pgs:
            r = []
            for p in g["ptrs"]:
                x = fresh.get(p, data[p : data.index(b"\0", p)])
                if x is not None:
                    r.append(x)
                r.extend(extra.get(p, ()))
            if not r:
                r = [B.INDENT.encode("shift_jis")]  # 쪽이 통째로 비면 빈 줄 하나는 남긴다
            raws.append(r)
        #   넘친 쪽은 끝 줄을 다음 쪽 머리로 넘긴다(읽는 차례는 그대로다)
        for n in range(len(raws) - 1):
            while len(raws[n]) > PAGE_LINES:
                raws[n + 1].insert(0, raws[n].pop())
        assert all(len(r) <= PAGE_LINES for r in raws), (stem, [len(r) for r in raws])
        over = P.repack_all(out, data, pgs, raws)
        if over:
            bad.append(f"{stem}: 책 전체가 {over}B 넘친다")
    LAST.update(added=added, removed=removed, freed=freed, notes=notes, plan=plan)
    assert len(out) == len(data), (len(out), len(data))
    return bytes(out), done, bad, squeezed, cut


def main():
    #   🔴 **책 문안만 책 전용 글리프로 인코딩한다**(`book_map.json` 이 있을 때).
    #     책 화면이 12 열을 8 열로 더해 그려서, 칸을 꽉 채우는 글꼴은 획 사이 틈이 먼저
    #     사라진다 — 대사창은 12px 를 온전히 쓰므로 같은 글리프를 나눠 쓸 수 없다.
    hg = H.load_book()
    total = nbad = nsq = ncut = 0
    with C.open_disc(1) as d:
        for name, lba, size in d.files():
            if not (name.startswith("/SYSTEM/BOOK") and name.endswith(".BIN")):
                continue
            stem = os.path.basename(name)[:-4]
            tbl = table(stem)
            if not tbl:
                continue
            b = d.read_extent(lba, size)
            _new, n, bad, sq, cut = patch(b, stem, tbl, hg)
            total += n
            nbad += len(bad)
            nsq += sq
            ncut += cut
            print(f"  {stem}: 문단 {n} 넣음" + (f" · 문제 {len(bad)}" if bad else ""))
            for e in bad[:4]:
                print(f"     ❌ {e}")
    print(f"\n문단 {total} 넣음 · 띄어쓰기를 줄인 문단 {nsq} · 문제 {nbad}")
    print(f"줄을 더한 문단 {len(ADDED)}: {' '.join(ADDED)} · 지운 줄 칸 {sum(REMOVED)}")
    for x in NOTES:
        print("  🟡", x)
    #   🟡 경고이지 실패가 아니다 — 조판이 아니라 **문안 길이**가 만드는 자국이다.
    #   ⚠ 0 일 때까지 노란불로 두면 「늘 노란불」이 되어 아무도 안 본다.
    if ncut:
        print(f"🟡 낱말이 갈린 줄 {ncut} — 문안을 줄여야 없어진다(조판 몫은 DP 가 이미 가져갔다)")
    else:
        print("✅ 낱말이 갈린 줄 없음")


if __name__ == "__main__":
    main()
