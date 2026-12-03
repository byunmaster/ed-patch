"""대사 창(쪽) 경계를 **원판 창이 담은 원문 내용**에 맞춰 고른다 — 번역 규칙 2-17 (마스터 11-29 「비율이 아니라 해당 창의 원문 내용만큼으로 나눠야 하는거 아니야?」).

창 수는 원판 그대로. 한글 문안의 창 경계(`\\f`)는 글자 수 비율이 아니라 **원판 그 창의 끝에 놓인 뜻**(문장 끝 · 쉼표 절 · 연결 절)에 대응하는 한글 자리에 둔다.
 1. 원판 문장 수 = 한글 문장 수이면 문장끼리 짝짓는다. 원판 창 경계가 문장 끝이면 → 한글 문장 끝(`sure`).
 2. 원판 창 경계가 문장 한가운데면, 그 문장 안의 원판 쉼표(`、`)·절 번호와 한글 쉼표·연결어미 절을 같은 번호로 짝짓는다(개수가 같을 때 `clause`),
    다르면 그 문장 안에서 글자 위치 비율이 가장 가까운 절 경계(`approx`)를 쓴다 — 쉼표·연결어미 경계가 없으면 낱말 경계(`weak`).
 3. 문장 수가 안 맞으면 한글 문장 끝·절 경계 가운데 원판 위치 비율에 가까운 곳(`approx`/`weak`). 못 정하면 None(호출쪽이 종전 문안을 둔다).
`grade` 는 애매함 표(`pagesplit_table`)용이다 — sure·clause 는 자동 확정, approx·weak 는 표에 올려 마스터께 보인다.
"""

import re

import linemetrics

_JP_SENT = re.compile(r"[。！？!?]+[」』）)]*")
_JP_ELL = re.compile(r"(?:・・・|…)+")
_KO_END = re.compile(r"(?<=[.!?])(?=\s|$)|(?<=[.!?][」』”’)])(?=\s|$)")
_KO_END_ELL = re.compile(r"(?<=[.!?])(?=\s|$)|(?<=[.!?][」』”’)])(?=\s|$)|(?<=…)(?=\s)")

LOG: list[dict] = []  # 호출마다 기록(점검용) — {grade, jp, ko, cuts}


def _jp_plain(jp: str) -> list[str]:
    jp = re.sub(r"\{16\}.*?\{14\}", "", jp, flags=re.S)  # 화자 머리(이름)는 대사가 아니다 — 비율을 흐린다
    s = re.sub(r"\{(?!1[23]\})[^}]*\}", "", jp).replace("\n", "").replace("　", "")
    s = re.sub(r"(?:\{1[23]\})+$", "", s)
    return re.split(r"\{1[23]\}", s)


def _jp_ends(full: str, ell: bool) -> list[int]:
    ends = {m.end() for m in _JP_SENT.finditer(full)}
    if ell:
        for m in _JP_ELL.finditer(full):
            if not full[m.end() : m.end() + 1] or full[m.end() : m.end() + 1] not in "。！？!?":
                ends.add(m.end())
    ends = sorted(e for e in ends if e <= len(full))
    return ends


def _ko_spans(flat: str, rx) -> list[tuple[int, int]]:
    cuts = [m.start() for m in rx.finditer(flat)]
    spans, prev = [], 0
    for c in cuts:
        if flat[prev:c].strip():
            spans.append((prev, c))
            prev = c
    if flat[prev:].strip():
        spans.append((prev, len(flat)))
    return spans


def _merge_short(flat: str, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """감탄사 한 마디(「어?」 「앗!」, 글자 3자 이하) 문장은 뒤 문장에 붙여 한 덩이로 센다 — 원판은 「えっ、何に使うかって？」 처럼 한 문장이다."""
    out: list[tuple[int, int]] = []
    carry = None
    for a, b in spans:
        if carry is not None:
            a = carry
            carry = None
        if _ink(flat[a:b]) <= 3 and (a, b) != spans[-1] and b != spans[-1][1]:
            carry = a
            continue
        out.append((a, b))
    if carry is not None:
        out.append((carry, spans[-1][1]))
    return out


def _ink(s: str) -> int:
    return sum(1 for ch in s if not ch.isspace())


_CONN_EXTRA = re.compile(r"(?:다만|[은는인]데|지만|이나|으나|라도|더니|건만|[이아어]라|니|서|다가|던데|건데|거든|는지)$")  # linemetrics 의 연결어미에 더해 「~습니다만」「~은데」 등 절을 닫는 꼴


def _kind(w: str) -> int:
    if w.endswith(","):
        return 2  # 줄 나눔(linemetrics)은 두 음절 이하 쉼표를 안 끊지만, 원판 창 호격(「あとらす君、」)은 그 쉼표에서 끝난다
    k = linemetrics.kind(w)
    if k == 0 and w in ("때", "뒤", "적에", "동안"):
        return 1  # 「~했을 때」 처럼 절을 닫는 낱말
    if k == 0 and len(w) > 2 and _CONN_EXTRA.search(w):
        return 1
    return k


# 원판 절 끝 꼴(창 경계 바로 앞) → 그에 대응하는 한글 낱말 끝. 키 = 종류
_JP_CLASS = [
    ("time", re.compile(r"(?:とき|ときに|ころ|あと|まえ)、?$")),
    ("reason", re.compile(r"(?:ので|から|ため|のだが|ゆえ)、?$")),
    ("contrast", re.compile(r"(?:のに|けれども|けれど|けど|ですが|ますが|だが|じゃが|のじゃが|が|ものの)、?$")),
    ("cond", re.compile(r"(?:たら|なら|れば|ば|ても|でも|と)、$")),
    ("te", re.compile(r"(?:[てでず]、?|[しきり]、)$")),
    ("topic", re.compile(r"[はも]、$")),
]
_JP_PART = {"を": r"[을를]$", "に": r"(?:에|에게|께|한테)$", "の": r"의$", "は": r"(?:[은는]|건)$", "が": r"[이가]$", "で": r"(?:에서|로|으로)$", "と": r"(?:와|과|랑|이랑)$", "も": r"도$"}
_KO_CLASS = {
    "time": re.compile(r"^(?:때|뒤|후|적에|동안)$|(?:을|ㄹ|는|던|한)때$"),
    "reason": re.compile(r"(?:니까|으니|므로|이라|라서|기에|느라|뒤로|후로|뒤에|바람에|탓에|때문에|덕분에)$"),
    "contrast": re.compile(r"(?:는데|인데|은데|ㄴ데|데도|지만|으나|건만|더니|던데|[네이]만|습니다만)$"),
    "cond": re.compile(r"(?:면|다면|라면|거든|다가|라도|니|보니)$"),
    "te": re.compile(r"(?:고|며|면서|서|어|아|여|해|하여)$"),
    "topic": re.compile(r"(?:[은는]|건|덴|땐)$"),
}


def _jp_class(full: str, o: int) -> str | None:
    pre = full[max(0, o - 8) : o]
    for name, rx in _JP_CLASS:
        if rx.search(pre):
            return name
    return None


def _word_bounds(flat: str, a: int, b: int) -> list[tuple[int, int]]:
    """문장 [a,b) 안의 낱말 뒤 경계 → (경계 위치(낱말 끝), 세기). 마지막 낱말 뒤는 뺀다."""
    out = []
    for m in re.finditer(r"\S+", flat[a:b]):
        out.append((a + m.end(), _kind(m.group(0))))
    return out[:-1]


def _pick(cands: list[tuple[int, int]], flat: str, a: int, b: int, ratio: float, lo: int) -> tuple[int, str] | None:
    """문장 [a,b) 안에서 비율 `ratio` 에 가장 가까운 절 경계 — 세기 ≥1 이 있으면 그 중에서, 없으면 낱말 경계. `lo` 보다 뒤여야 한다."""
    tot = max(1, _ink(flat[a:b]))
    cands = [c for c in cands if c[0] > lo]
    if not cands:
        return None
    strong = [c for c in cands if c[1] >= 1]
    pool, grade = (strong, "approx") if strong else (cands, "weak")
    pos, _k = min(pool, key=lambda c: abs(_ink(flat[a : c[0]]) / tot - ratio) - 0.05 * c[1])
    if abs(_ink(flat[a:pos]) / tot - ratio) > 0.25:
        grade = "weak"
    return pos, grade


import math

_PEN = {(1, 1): 0.0, (1, 2): 0.35, (2, 1): 0.35, (1, 3): 0.7, (3, 1): 0.7, (2, 2): 0.6}


def _beads(jl: list[int], kl: list[int]) -> tuple[float, list[tuple[int, int, int, int]]]:
    """문장 길이 열 둘을 길이 비로 짝짓는다(Gale–Church 식 DP) → (비용, [(원판 문장 시작, 끝, 한글 문장 시작, 끝)])."""
    nj, nk = len(jl), len(kl)
    c = sum(kl) / max(1, sum(jl))
    INF = float("inf")
    best = [[INF] * (nk + 1) for _ in range(nj + 1)]
    back: dict[tuple[int, int], tuple[int, int]] = {}
    best[0][0] = 0.0
    for a in range(nj + 1):
        for b in range(nk + 1):
            if best[a][b] == INF:
                continue
            for (da, db), pen in _PEN.items():
                a2, b2 = a + da, b + db
                if a2 > nj or b2 > nk:
                    continue
                lj = sum(jl[a:a2]) * c
                lk = sum(kl[b:b2])
                cost = best[a][b] + abs(math.log((lk + 1) / (lj + 1))) + pen
                if cost < best[a2][b2]:
                    best[a2][b2] = cost
                    back[(a2, b2)] = (a, b)
    if best[nj][nk] == INF:
        return INF, []
    out, cur = [], (nj, nk)
    while cur != (0, 0):
        prev = back[cur]
        out.append((prev[0], cur[0], prev[1], cur[1]))
        cur = prev
    return best[nj][nk], out[::-1]


def propose(txt: str, jp: str) -> tuple[str, str] | None:
    """한글 문안 `txt`(`\\f` 포함)를 원판 줄 `jp` 의 창 수·창 내용에 맞춰 다시 가른다 → (새 문안, 등급) | None."""
    W = _jp_plain(jp)
    n = len(W)
    if n < 2:
        return None
    flat = txt.replace("\f", " ")
    if not flat.strip():
        return None
    full = "".join(W)
    offs, c = [], 0
    for w in W[:-1]:
        c += len(w)
        offs.append(c)
    if not full or offs[0] <= 0 or offs[-1] >= len(full) or any(x >= y for x, y in zip(offs, offs[1:])):
        return None  # 빈 창이 낀 원판 줄은 손대지 않는다
    # 문장 짝 — 끝 부호 판정 네 조합 가운데 비용이 가장 낮은 것
    best = None
    for jell in (False, True):
        ends = _jp_ends(full, jell)
        bounds = [0] + ends + ([len(full)] if not ends or ends[-1] != len(full) else [])
        jl = [bounds[i + 1] - bounds[i] for i in range(len(bounds) - 1)]
        for rx in (_KO_END, _KO_END_ELL):
            spans = _merge_short(flat, _ko_spans(flat, rx))
            if not spans:
                continue
            cost, beads = _beads(jl, [_ink(flat[a:b]) for a, b in spans])
            if beads and (best is None or cost < best[0]):
                best = (cost, bounds, spans, beads)
    if best is None:
        return None
    _cost, bounds, spans, beads = best
    cuts: list[int] = []
    grades: list[str] = []
    lo = 0
    for o in offs:
        bd = next((b for b in beads if bounds[b[0]] <= o < bounds[b[1]] or (o == bounds[b[1]] and b[1] == len(bounds) - 1)), None)
        if bd is None:
            return None
        j0, j1, k0, k1 = bd
        a, b = spans[k0][0], spans[k1 - 1][1]
        if o == bounds[j0] and j0 > 0:  # 비드 경계 = 문장 짝 경계 → 앞 비드의 끝
            prev = next(x for x in beads if x[1] == j0)
            pos = spans[prev[3] - 1][1]
            g = "sure" if (prev[1] - prev[0], prev[3] - prev[2]) == (1, 1) and (j1 - j0, k1 - k0) == (1, 1) else "approx"
        else:
            tot_jp = max(1, bounds[j1] - bounds[j0])
            ratio = (o - bounds[j0]) / tot_jp
            wb = _word_bounds(flat, a, b)
            pos, g = None, "approx"
            jsent_cut = o in bounds  # 원판 문장 끝에서 가른다 — 한글도 문장 끝이어야 한다
            if jsent_cut:
                pool = [w for w in wb if w[1] == 3 and w[0] > lo]
                if pool:
                    tot = max(1, _ink(flat[a:b]))
                    pos = min(pool, key=lambda w: abs(_ink(flat[a : w[0]]) / tot - ratio))[0]
                    g = "approx"
            if pos is None and (j1 - j0, k1 - k0) == (1, 1):
                js = full[bounds[j0] : bounds[j1]]
                rel = o - bounds[j0]
                jc = [m.end() for m in re.finditer(r"、", js[:-1])]
                kc = [p for p, k in wb if k == 2]
                if rel in jc and len(jc) == len(kc) and kc:
                    pos, g = kc[jc.index(rel)], "clause"
            cls = _jp_class(full, o)
            if pos is None and cls and not jsent_cut:  # 절 종류(이유·대립·때 …)가 같은 한글 낱말 끝 가운데 비율이 가까운 곳
                rx = _KO_CLASS[cls]
                last = lambda w: flat[a : w[0]].split()[-1].rstrip(",.!?…")  # noqa: E731
                pool = [w for w in wb if w[0] > lo and (rx.search(last(w)) or (w[1] == 2 and cls != "time"))]
                if not pool and cls == "reason":  # 약한 이유 꼴(~서)
                    pool = [w for w in wb if w[0] > lo and re.search(r"서$", last(w))]
                if not pool and cls == "contrast":
                    pool = [w for w in wb if w[0] > lo and re.search(r"[만나]$", last(w))]
                if pool:
                    tot = max(1, _ink(flat[a:b]))
                    pos = min(pool, key=lambda w: abs(_ink(flat[a : w[0]]) / tot - ratio))[0]
                    g = "clause" if len(pool) == 1 else "approx"
            if pos is None and cls is None and full[o - 1] in _JP_PART and not jsent_cut:  # 절 한가운데(조사 뒤)에서 갈린 원판 창 — 같은 조사를 단 한글 낱말 가운데
                rxp = re.compile(_JP_PART[full[o - 1]])
                pool = [w for w in wb if w[0] > lo and rxp.search(flat[a : w[0]].split()[-1].rstrip(",.!?…"))]
                if pool:
                    tot = max(1, _ink(flat[a:b]))
                    pos = min(pool, key=lambda w: abs(_ink(flat[a : w[0]]) / tot - ratio))[0]
            if pos is None and cls is None and full[o - 1] != "、" and not jsent_cut:  # 마침표 없이 끝나는 원판 창(「…研究しておるのじゃ」) — 문장 끝으로 본다
                pool = [w for w in wb if w[1] == 3 and w[0] > lo]
                if pool:
                    tot = max(1, _ink(flat[a:b]))
                    pos = min(pool, key=lambda w: abs(_ink(flat[a : w[0]]) / tot - ratio))[0]
            if pos is None:
                r = _pick(wb, flat, a, b, ratio, lo)
                if r is None:
                    return None
                pos, g = r
        if pos <= lo:
            return None
        cuts.append(pos)
        grades.append(g)
        lo = pos
    parts, prev = [], 0
    for c in cuts + [len(flat)]:
        parts.append(flat[prev:c].strip())
        prev = c
    if not all(parts) or len(set(cuts)) != len(cuts):
        return None
    if len(parts[-1].split()) == 1 and len(txt.split("\f")[-1].split()) != 1:
        return None  # 마지막 창에 한 어절만 남는다 — 2-17 예외 ①
    order = ["sure", "clause", "approx", "weak"]
    grade = max(grades, key=order.index)
    res = "\f".join(parts)
    LOG.append({"grade": grade, "grades": grades, "jp": W, "ko": parts})
    return res, grade
