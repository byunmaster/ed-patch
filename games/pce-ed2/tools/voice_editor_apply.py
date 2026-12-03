"""음성 자막 편집기에서 마스터가 고친 값을 `data/voice_timing.tsv` 로 옮긴다.

  python3 tools/voice_editor_apply.py <편집된 data.json> [--dry]
입력 = 편집기 db `edits` 덤프(목록 `{clip, idx, ts, te, …}` — `--base=<녹음 data.json>` 필요) 또는 `voice_editor_data.py` 가 낸 data.json 과 같은 꼴 — 행마다 `key` · `offset`(프레임, + = 한글을 더 길게) 또는 `target`(한글 창을 이 프레임 길이로 — `offset = target − frames_jp`).
녹음 자료 행(`const`·`t_start0` 이 있다)은 `t_end − t_start` 를 바꾼 줄만 `offset = 새 길이(프레임) − const − frames_jp` 로 옮긴다.
`offset`·`target` 이 둘 다 비면(null) 그 줄은 표에서 뺀다. 章間(`kind: kanma`) 행은 글 나오는 길이를 바꾼 줄의 `{wNN}` 대기를 `data/kanma_ko.tsv` 에서 고친다(= 손대지 않은 줄). 범위는 −150~+300 프레임. 표는 열쇠 순으로 다시 쓴다(결정적).
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voicetime

HEAD = (
    [ln for ln in voicetime.TSV.read_text(encoding="utf-8").splitlines() if ln.startswith("#")]
    if voicetime.TSV.exists()
    else []
)
KANMA_TSV = voicetime.TSV.parent / "kanma_ko.tsv"  # 章間 자막 문안(`{wNN}` 대기) — 章間 행의 편집값이 쓰는 표
LO, HI = -150.0, 300.0
FPS = 59.82


def rows_to_table(rows: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        off = r.get("offset")
        if (
            "const" in r and "t_start0" in r
        ):  # 녹음 자료 행 — 창 길이(t_end − t_start)를 바꿨으면 그 길이로(모델 길이 = 실측 길이 − const)
            cur, old = r["t_end"] - r["t_start"], r["t_end0"] - r["t_start0"]
            if abs(cur - old) > 0.02:
                off = cur * FPS - float(r["const"]) - float(r["frames_jp"])
        if r.get("target") is not None:
            off = float(r["target"]) - float(r["frames_jp"])
        if off is None:
            continue
        off = float(off)
        if not LO <= off <= HI:
            raise SystemExit(f"{r['key']}: 보정 {off} 프레임이 범위({LO}~{HI}) 밖")
        out[r["key"]] = round(off, 1)
    return out


def adjust_waits(body: str, delta: float) -> tuple[str, float]:
    """章間 본문 표기(`{wNN}` = 16진 프레임 대기)의 대기를 `delta` 프레임만큼 늘리거나(+) 줄인다. (새 본문, 못 맞춘 나머지 프레임).
    대기가 있으면 앞쪽부터 0~255 안에서 나눠 고치고, 없고 늘려야 하면 본문 한가운데 어절 사이에 새 대기를 넣는다."""
    d = int(round(delta))
    if d == 0:
        return body, 0.0
    ws = list(re.finditer(r"\{w([0-9a-f]{2})\}", body))
    out, pos, rest = [], 0, d
    for m in ws:
        v = int(m.group(1), 16)
        nv = min(255, max(0, v + rest))
        rest -= nv - v
        out.append(body[pos : m.start()] + (f"{{w{nv:02x}}}" if nv else ""))
        pos = m.end()
    out.append(body[pos:])
    new = "".join(out)
    if rest > 0:
        # 기존 대기가 다 차(255) 모자라면 **새 대기를 본문 중간 낱말 사이에 더 넣는다**(엔진은 `0C NN` 을 이어 붙여도 순서대로 기다린다 — 255 한계는 한 코드의 한계일 뿐).
        # 끝에 붙이면 「글이 다 나온 시각」이 안 늘어나므로 가운데 공백·줄 구분(`/`) 자리에 나눠 넣는다.
        ok = [i for i in range(1, len(new)) if new[:i].count("{") == new[:i].count("}")]  # `{…}` 표기 한가운데는 피한다
        pts = [i for i in ok if new[i] in " /" and i < len(new) - 1] or ok[len(ok) // 2 : len(ok) // 2 + 1] or [len(new)]
        n = max(1, min(len(pts), -(-rest // 255)))
        chosen = [pts[(k * len(pts)) // n + len(pts) // (2 * n)] if len(pts) > n else pts[k % len(pts)] for k in range(n)]
        chosen = sorted(set(chosen))
        per = -(-rest // len(chosen))
        for i in sorted(chosen, reverse=True):
            nv = min(per, rest)
            if nv <= 0:
                continue
            ins = ""
            r2 = nv
            while r2 > 0:  # 한 곳에 255 를 넘게 필요하면 대기를 이어 쓴다
                c = min(255, r2)
                ins += f"{{w{c:02x}}}"
                r2 -= c
            new = new[:i] + ins + new[i:]
            rest -= nv
    return new, float(max(rest, 0))


def kanma_updates(rows: list[dict]) -> dict[str, str]:
    """녹음 자료의 章間 행 중 글 나오는 길이(`t_end − t_start`)를 바꾼 줄 → `kanma_ko.tsv` 의 새 본문(열쇠 `패키지:오프셋`)."""
    lines = {}
    for ln in KANMA_TSV.read_text(encoding="utf-8").splitlines():
        if ln and not ln.startswith("#"):
            cols = ln.split("\t")
            lines[cols[0]] = cols
    out = {}
    for r in rows:
        if r.get("kind") != "kanma":
            continue
        cur, old = r["t_end"] - r["t_start"], r["t_end0"] - r["t_start0"]
        if abs(cur - old) <= 0.02:
            continue
        key = r["key"].removeprefix("kanma:")
        if key in lines:
            new, rest = adjust_waits(lines[key][-1], (cur - old) * FPS)
            if rest:
                print(f"  {key}: 대기만으로 {rest:+.0f}프레임 못 맞춤(대기 0~255 한계)")
            out[key] = new
    return out


def merge_edits(base: dict, edits: list[dict]) -> list[dict]:
    """편집기 db `edits/<clip>-<idx>` 덤프(`{clip, idx, ts, te, comment, key}` 목록)를 기본 자료(rows) 위에 얹는다 — 시각(ts·te)만 따른다(문안은 편집 불가 — 코멘트로만)."""
    rows = [dict(r) for r in base["rows"]]
    by = {(r["clip"], int(r["idx"])): r for r in rows}
    for ed in edits:
        r = by.get((ed.get("clip"), int(ed.get("idx", -1))))
        if r is None:
            continue
        if ed.get("ts") is not None:
            r["t_start"] = float(ed["ts"])
        if ed.get("te") is not None:
            r["t_end"] = float(ed["te"])
    return rows


def sort_key(k: str):
    return tuple(int(x) for x in k.split(":"))


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    d = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    if (
        isinstance(d, list) and d and "clip" in d[0] and "ts" in d[0]
    ):  # 편집기 db edits 덤프 — 기본 자료(`--base`)에 얹는다
        base = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--base=")), None)
        if not base:
            print("edits 덤프에는 --base=<녹음 data.json> 이 필요하다")
            return 2
        d = {"rows": merge_edits(json.loads(Path(base).read_text(encoding="utf-8")), d)}
    tab = rows_to_table(d["rows"] if isinstance(d, dict) else d)
    old = voicetime.table()
    changed = sorted({k for k in set(tab) | set(old) if tab.get(k) != old.get(k)}, key=sort_key)
    print(f"표 {len(old)} → {len(tab)}줄 · 바뀐 줄 {len(changed)}")
    for k in changed[:20]:
        print(f"  {k}: {old.get(k)} → {tab.get(k)}")
    kn = kanma_updates(d["rows"] if isinstance(d, dict) else d)
    print(f"章間 문안 바뀜 {len(kn)}줄")
    for k, v in list(kn.items())[:10]:
        print(f"  {k}: {v}")
    if "--dry" in sys.argv:
        return 0
    if kn:
        txt = []
        for ln in KANMA_TSV.read_text(encoding="utf-8").splitlines():
            cols = ln.split("\t")
            if cols[0] in kn:
                cols[-1] = kn[cols[0]]
            txt.append("\t".join(cols))
        KANMA_TSV.write_text("\n".join(txt) + "\n", encoding="utf-8")
    text = "\n".join(HEAD + [f"{k}\t{tab[k]:g}" for k in sorted(tab, key=sort_key)]) + "\n"
    voicetime.TSV.write_text(text, encoding="utf-8")
    print("data/voice_timing.tsv 갱신")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
