"""책 문단의 **구조 단위** — 원판이 줄을 새로 시작한 자리(빈 줄 뒤 · 대사 시작 · 표제 줄 · 닫는 따옴표 뒤)를 우리 문안의 같은 자리에 맞춘다.

🔴 12-03 qa 재검(C2·C5·C6): 문단(들여쓰기로 가른 덩이)을 통째로 다시 흘리면 원판의 빈 줄·대사 줄·표제 줄 경계가 문장 한가운데에 떨어진다.
   원판 줄들을 단위로 가르고(`jp_units`), 우리 문안을 **문장·따옴표 토막** 수로 그 단위에 나눠 준다(`align`). 수가 안 맞으면 None — 문안에 `|` 를 손으로 넣는다.
"""

import re

IND = "　"
OPEN_JP = "『【＜〜"
CLOSE_JP = "』】＞〜"


def jp_units(rows, gaps):
    """원판 줄 → 단위 목록(줄 번호 묶음). `gaps[k]` = k 번째 줄 앞에 빈 줄(스페이서)이 있나.

    한 줄 걸러 쓴 쪽(모든 줄 사이가 빈 줄)은 빈 줄이 문단 경계가 아니라 줄 간격이다 — 그 문단에선 빈 줄을 경계로 안 친다.
    """
    #   첫 줄만 붙어 있고 나머지가 전부 한 줄 걸러인 쪽도 같은 꼴이다(책15·24)
    uniform = len(rows) > 1 and (
        all(gaps[1:]) or (len(rows) >= 4 and sum(gaps[1:]) >= len(rows) - 2)
    )
    units = [[0]]
    for k in range(1, len(rows)):
        prev = rows[k - 1].rstrip(IND)
        cur = rows[k]
        lead = len(cur) - len(cur.lstrip(IND))
        #   여는 따옴표로 시작하는 줄·닫는 따옴표로 끝난 줄은 **앞 줄이 덜 찼을 때만** 경계다 — 꽉 찬 줄 뒤면 줄바꿈이 우연히 거기 떨어진 것(책25 「…大山脈 /『大蛇の背骨』に…」)
        full = len(rows[k - 1].rstrip(IND)) >= 12
        opened = cur.lstrip(IND)[:1] in OPEN_JP and (
            not full or prev[-1:] in "。！？…・" + CLOSE_JP
        )
        closed = (
            prev[-1:] in CLOSE_JP
        )  # 닫는 따옴표·괄호로 끝난 줄 뒤는 늘 새 줄(원판 줄이 꽉 찼어도 서술은 다음 줄에서 시작한다)
        #   표 줄(이름과 값 사이를 전각 공백 둘 이상으로 띄운 줄 — 책27 빚 목록)은 줄마다 한 단위
        table = IND * 2 in cur.strip(IND) or IND * 2 in rows[k - 1].strip(IND)
        new = (gaps[k] and not uniform) or opened or closed or lead >= 2 or table
        if new:
            units.append([k])
        else:
            units[-1].append(k)
    return units


def toks(text, jp):
    """문장·따옴표 토막으로 가른다 — 토막 끝 = 문장 부호(연달아 오면 한 번) · 닫는 따옴표/괄호, 토막 시작 = 여는 따옴표/괄호."""
    ends = "。？！" if jp else ".?!．？！"
    opens = "『【＜（" if jp else "「【<＜(（｢"
    closes = "』】＞）" if jp else "」】>＞)）｣"
    out, cur = [], ""
    t = text.replace("・・・", "…").replace("・・", "…").replace("...", "…")
    if jp:
        t = re.sub("（[ぁ-ゖー]+）", "", t)  # 읽는 법(후리가나) 괄호는 토막이 아니다
    for i, ch in enumerate(t):
        nxt = t[i + 1] if i + 1 < len(t) else ""
        if ch in opens and cur.strip(IND + " "):
            out.append(cur)
            cur = ""
        cur += ch
        if (ch in ends or ch in closes) and nxt not in ends and nxt not in closes and nxt != "…":
            out.append(cur)
            cur = ""
    if cur.strip(IND + " "):
        out.append(cur)
    return [x for x in out if x.strip(IND + " ")]


def align(rows, units, kr):
    """우리 문안을 단위 수만큼 `|` 로 가른 문자열 — 토막 수가 원판과 안 맞으면 None."""
    if "|" in kr:
        return kr  # 손으로 가른 문안은 그대로(단위 수와 다르면 재삽입기가 옛 길로 싼다)
    jt = [
        toks(
            "".join(rows[k].strip(IND) if n else rows[k].rstrip(IND) for n, k in enumerate(u)), True
        )
        for u in units
    ]
    kt = toks(kr, False)
    if sum(len(x) for x in jt) != len(kt) or any(not x for x in jt):
        return None
    out, i = [], 0
    for x in jt:
        out.append("".join(kt[i : i + len(x)]).strip(" "))
        i += len(x)
    return "|".join(out)
