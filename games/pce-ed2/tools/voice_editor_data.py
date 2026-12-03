"""음성 자막 편집기 자료(PCE II — 연출 타이밍이 든 대사 창 전부) — 줄마다 원판·한글 창 길이(모델)와 현재 보정값을 낸다.

  python3 tools/voice_editor_data.py [--iso 제품.iso] [--out DIR]    # 기본 `<메인 트리>/.local/work/inbox/pce-ed2/voice-editor/data.json`

산출(원문 포함이라 **커밋 금지** — `.local`): `data.json` = {"rows": [...], "chunks": [...]}.
행 열쇠 = `rel:덩이:줄`(`data/voice_timing.tsv` 와 같다). 고칠 값은 `offset`(프레임, + = 한글 창을 원판보다 길게) 하나 — 마스터가 편집기에서 바꾼 `offset`·`target`(원판 모델 길이 대신 이 길이로)을
`tools/voice_editor_apply.py` 가 `data/voice_timing.tsv` 로 옮긴다. 모델 오차는 알현 실측 기준 평균 5프레임(보정 뒤)·정적 모델만이면 약 21프레임(rmse) — `measured` 가 있는 줄만 실측이다.
대상 덩이 = 속도(`10`)·멈춤(`11`)이 든 줄이 3줄 이상인 원판 덩이.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
import common
import dialogue
import jptext
import package
import pceview
import voicetime

MEASURED = {  # 실측한 줄 — (원판 창 길이, 한글 창 길이) 프레임: 11-27 알현 장면(시험 칸·제품 칸 5,200프레임)
    # 값은 voice_timing.tsv 를 되먹임으로 닫았기에 줄별 길이는 `measured_note` 로만 남기고 숫자는 편집기가 직접 쓰지 않는다
}


def main_tree() -> Path:
    git = common.ROOT / ".git"
    if git.is_file():  # 워크트리 — 공통 .git 을 거슬러 메인 트리를 찾는다
        gd = Path(git.read_text().split("gitdir:")[1].strip())
        return gd.parents[2]
    return common.ROOT


def timed_chunks() -> list[tuple[int, int, int]]:
    out = []
    for rel in sorted(package.CLEAN):
        orig = bytes(common.track_data(rel, 128))
        try:
            package.msg_table(orig)
        except Exception:
            continue
        for s, e in package.chunks(orig):
            try:
                ro, _ = package.decode_chunk(orig, s, e)
            except Exception:
                continue
            n = sum(1 for ln in ro.split(b"\x00") if b"\x10" in ln and b"\x11" in ln)
            if n >= 3:
                out.append((rel, s, n))
    return out


def speaker(jp: str) -> str:
    m = re.search(r"\{16\}(.*?)\{14\}", jp)
    return re.sub(r"\{[0-9A-F]{2}[^}]*\}", "", m.group(1)).replace("　", " ") if m else ""


def build(iso: Path) -> dict:
    tab = voicetime.table()
    rows, chunks = [], []
    for rel, start, n in timed_chunks():
        orig = bytes(common.track_data(rel, 128))
        _o, otab = package.msg_table(orig)
        m = otab.index(start)
        oe = next(e for s, e in package.chunks(orig) if s == start)
        ro, _ = package.decode_chunk(orig, start, oe)
        fin = pceview.iso_pkg(str(iso), rel)
        _f, ftab = package.msg_table(fin)
        fs = ftab[m]
        fe = next(e for s, e in package.chunks(fin) if s == fs)
        rk, _ = package.decode_chunk(fin, fs, fe)
        lo, lk = ro.split(b"\x00"), rk.split(b"\x00")
        ko_txt = {li: (txt, spk) for li, _p, spk, txt in dialogue.candidates(rel, start, ro)}
        cnt = 0
        for li, (a, b) in enumerate(zip(lo, lk, strict=False)):
            if not (b"\x10" in a and b"\x11" in a):
                continue
            key = f"{rel}:{start}:{li}"
            jp = jptext.decode(a)
            kt, _ks = ko_txt.get(li, ("", None))
            rows.append(
                {
                    "key": key,
                    "rel": rel,
                    "chunk": start,
                    "line": li,
                    "speaker": speaker(jp),
                    "speaker_kr": _ks or "",
                    "jp": re.sub(r"\{[0-9A-F]{2}[^}]*\}", "", jp)
                    .replace("\n", " ")
                    .replace("　", " "),
                    "kr": (kt or "").replace("\f", " ¶ ").replace("\v", "\n"),
                    "pauses_jp": sum(1 for k, _v, _i in voicetime._walk(a, True) if k == "p"),
                    "frames_jp": round(voicetime.duration(a, True), 1),
                    "frames_kr": round(voicetime.duration(b, False), 1),
                    "offset": tab.get(key),
                    "target": None,
                    "measured": key in MEASURED,
                    "ts": None,
                    "te": None,
                }
            )
            cnt += 1
        if cnt:  # 줄이 하나도 안 잡히면 글 덩이가 아니라 자료 덩이(우연히 `10`·`11` 바이트가 든 큰 자료)다 — 뺀다
            mine = rows[-cnt:]
            first = next((x for x in mine if x["jp"].strip()), mine[0])
            chunks.append(
                {
                    "rel": rel,
                    "chunk": start,
                    "timed_lines": n,
                    "rows": cnt,
                    "has_frame": False,
                    "sample_jp": first["jp"].strip()[:30],
                    "sample_kr": first["kr"][:30],
                }
            )
    return {"rows": rows, "chunks": chunks}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iso", default=str(common.BUILD_DIR / "pce-ed2" / "ed2.iso"))
    ap.add_argument("--out", default=str(main_tree() / ".local/work/inbox/pce-ed2/voice-editor"))
    a = ap.parse_args()
    d = build(Path(a.iso))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "data.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"덩이 {len(d['chunks'])} · 줄 {len(d['rows'])} → {out / 'data.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
