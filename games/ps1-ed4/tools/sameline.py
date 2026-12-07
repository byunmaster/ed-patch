"""같은 줄로 이어지는 조각(출력 사이에 연산이 없는 `rigid` 토막)의 **누적 폭** 조판 — 조각마다 「혼자 24칸 이하」만 보면 합친 줄이 넘쳐
엔진이 24칸째에서 낱말 한복판을 접고(「편하지 / 만.」), 꺾인 줄 머리에 공백이 남고(「 온 패거리로군?」), 앞 조각 끝과 다음 조각 머리가 공백 없이 붙는다
(「잖아.어쩐지」 · 「해도모두」).

엔진처럼 스트림을 바이트 순서대로 놓는다: 출력 사이 `01`~`04` = 새 줄 · 조각 안 24칸째에서 접음. 이름·수 끼움(`05`~`08`)이 낀 줄은 폭을 모르니 안 본다.
고침(문안은 그대로 — 공백만): ① 같은 줄 이음에서 앞 조각이 문장 끝(`. ? ! … ~`)이나 한글로 끝나고 다음 조각이 한글·글자로 시작하면 앞 조각 끝에 공백 하나
② 낱말 속 접힘이면 그 조각 안 앞 공백 뒤를 공백으로 채워 낱말을 다음 줄로(조각 첫 낱말이면 앞 조각 끝을 채움) ③ 접힌 줄 머리 공백은 지움.
조각은 여러 스트림에서 같이 쓰이므로 **멤버 전체**를 다시 재서, 결함 수가 줄고 어느 스트림도 줄 수가 늘지 않을 때만 받는다(창 넘침 방지).
이름 목록 스트림(조각마다 화면 다른 자리에 그리는 표 — 같은 줄 이음 모의가 맞지 않는다)은 `is_list` 로 뺀다.
"""

import itertools
import re

import typeset

COLS = typeset.COLS
INSERT = {5, 6, 7, 8}
SENT_END = re.compile(r"[.?!…~][\"'」』”’)]*$")
NO_HEAD = set(".,!?…~」』)")  # 줄 머리에 오면 안 되는 부호
BREAK_AFTER = set(".,!?…~」』)")  # 이 뒤에서 접히면 낱말 속이 아니다
HANGUL = re.compile(r"[가-힣]")
GAP = re.compile(
    r"\S {2,}\S"
)  # 줄 안 긴 공백 — 공유 조각을 한 자리에 맞춰 채운 공백이 다른 자리 줄 한복판에 남은 것
WEIGHT = {"word": 2, "join": 2, "gap": 2, "head": 1}
PUNCT = re.compile(r"[.?!…~,]")


def is_list(st, out):
    """이름 목록 스트림인가 — 조각 넷 이상이 이어지는데 어느 조각에도 문장 부호가 없다(등장인물·부위 이름표: 조각마다 화면 다른 자리에 그린다)."""
    texts = [out.get(v) or "" for _q, v in st["prints"]]
    return len(texts) >= 4 and not any(PUNCT.search(t) for t in texts)


def _lines(mem, st, out):
    """([[(글자, 조각 색인, 조각 안 자리)]…], [줄마다 끼움 낌], [접힌 줄인가]) — `out` 에 없는 조각은 길이를 모르니 그 줄을 오염으로 친다."""
    rows, taint, fold = [[]], [False], [False]
    prev = None
    for q, v in st["prints"]:
        if prev is not None:
            ops = set(typeset._gap_ops(mem, prev, q))
            if ops & typeset.FLOW_OPS:
                rows.append([])
                taint.append(False)
                fold.append(False)
            if ops & INSERT:
                taint[-1] = True
        prev = q
        t = out.get(v)
        if t is None:
            taint[-1] = True
            continue
        for k, ch in enumerate(t):
            if len(rows[-1]) >= COLS:
                rows.append([])
                taint.append(False)
                fold.append(True)
            rows[-1].append((ch, v, k))
    return rows, taint, fold


def _glued(a_text, b_char):
    """앞 조각 끝과 다음 조각 첫 글자가 공백 없이 붙어 고쳐야 하나 — 문장 끝 뒤 · 한글 뒤 한글."""
    if b_char == " " or b_char in NO_HEAD:
        return False
    if SENT_END.search(a_text):
        return True
    return bool(a_text) and bool(HANGUL.match(a_text[-1])) and bool(HANGUL.match(b_char))


def problems(mem, st, out):
    """[(종류, 줄 번호)] — 끼움 없는 줄만. `word`(낱말 속 접힘·줄 머리 닫는 부호) · `head`(접힌 줄 머리 공백) · `join`(앞 조각과 공백 없이 붙음) · `gap`(줄 안 긴 공백). 이름 목록 스트림은 빈 목록."""
    if is_list(st, out):
        return []
    rows, taint, fold = _lines(mem, st, out)
    bad = []
    for n, r in enumerate(rows):
        if taint[n] or not r:
            continue
        if fold[n] and n > 0 and rows[n - 1] and not taint[n - 1]:
            a, b = rows[n - 1][-1][0], r[0][0]
            if b == " ":
                bad.append(("head", n))
            elif a != " " and (b in NO_HEAD or a not in BREAK_AFTER):
                bad.append(("word", n))
        for (_a, va, _), (b, vb, kb) in itertools.pairwise(r):
            if va != vb and kb == 0 and _glued(out[va], b):
                bad.append(("join", n))
        if GAP.search("".join(c for c, _v, _k in r).rstrip(" ")):
            bad.append(("gap", n))
    return bad


def _candidates(mem, st, out, ok, single):
    """이 스트림 결함마다 고친 안(조각 색인 → 새 문안 묶음)을 차례로 낸다. `ok` = 고쳐도 되는 조각.
    붙음(공백 하나 더하기)을 먼저 낸다 — 접힘 채우기가 먼저 들어가면 그 뒤 공백 하나가 줄을 넘겨 못 받는다."""
    rows, taint, fold = _lines(mem, st, out)
    for n, r in enumerate(rows):
        if taint[n] or not r:
            continue
        for (_a, va, _), (b, vb, kb) in itertools.pairwise(r):
            if va != vb and kb == 0 and va in ok and _glued(out[va], b):
                yield {va: out[va] + " "}
    for n, r in enumerate(rows):
        if taint[n] or not r:
            continue
        if fold[n] and r[0][0] == " " and n > 0 and rows[n - 1] and not taint[n - 1]:
            _, v, k = r[0]
            prev = rows[n - 1]
            first = next((j for j, (_c, vv, _kk) in enumerate(prev) if vv == v), 0)
            if (
                first > 0 and prev[first - 1][1] in ok
            ):  # 앞 조각 끝을 채워 이 조각을 통째로 다음 줄로
                pv = prev[first - 1][1]
                yield {pv: out[pv] + " " * (COLS - first)}
            if v in ok and v in single:  # 한 자리에서만 쓰는 조각이면 그 공백을 지운다
                yield {v: out[v][:k] + out[v][k + 1 :]}
        if fold[n] and n > 0 and rows[n - 1] and not taint[n - 1]:
            prev = rows[n - 1]
            a, b = prev[-1][0], r[0][0]
            if a != " " and b != " " and (b in NO_HEAD or a not in BREAK_AFTER):
                _, v, _k = r[0]
                first = next((j for j, (_c, vv, _kk) in enumerate(prev) if vv == v), 0)
                if (
                    first > 0
                ):  # 먼저: 앞 조각 끝을 채워 이 조각을 통째로 다음 줄로(조각 문안은 그대로 — 조각 단위 검사와 어긋나지 않는다)
                    pv = prev[first - 1][1]
                    if pv in ok:
                        yield {pv: out[pv] + " " * (COLS - first)}
                sp = [j for j, (c, vv, _kk) in enumerate(prev) if vv == v and c == " "]
                if sp and v in ok:  # 다음: 그 조각 안 앞 공백 뒤를 채움
                    j = sp[-1]
                    kk = prev[j][2]
                    yield {v: out[v][: kk + 1] + " " * (COLS - (j + 1)) + out[v][kk + 1 :]}


def fix(mem, out, ok, log=None):
    """`out`(조각 색인 → 문안)을 제자리에서 고친다. `ok` = 고쳐도 되는 조각(같은 줄 이음 토막의 것)."""
    streams = [st for st in typeset.message_streams(mem) if not is_list(st, out)]
    streams = [st for st in streams if any(v in ok for _q, v in st["prints"])]
    if not streams:
        return out

    use = {}
    for st in typeset.message_streams(mem):
        for _q, v in st["prints"]:
            use[v] = use.get(v, 0) + 1
    single = {v for v, c in use.items() if c == 1}

    def score(o):
        p = sum(WEIGHT[k] for st in streams for k, _n in problems(mem, st, o))
        return p, [len(_lines(mem, st, o)[0]) for st in streams]

    cur_p, cur_l = score(out)
    for _ in range(60):
        if cur_p == 0:
            break
        took = False
        for st in streams:
            for change in _candidates(mem, st, out, ok, single):
                cand = {**out, **change}
                p, lines = score(cand)
                if p < cur_p and all(a <= b for a, b in zip(lines, cur_l, strict=True)):
                    out.update(change)
                    cur_p, cur_l = p, lines
                    took = True
                    break
            if took:
                break
        if not took:
            if log is not None:
                log.append(cur_p)
            break
    return out
