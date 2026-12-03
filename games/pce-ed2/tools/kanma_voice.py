"""章間 한글 글자 찍는 속도를 일본어 **음성(ADPCM) 길이**에 맞춘다(마스터 12-02 「원판 속도에 맞춰서 한글 출력속도를 빠르게 … 일본어 음성 시간에 맞춰서 한글 문장이
다 노출되도록 … 인게임 음성대사처럼」 — 12-01 의 「원판이 글자를 찍는 시간에 맞춤」(`kanma_speed.py`)을 이 기준으로 대체).

기준: 쪽마다 음성이 끝나기 전(`TAIL` 프레임 앞)에 한글 글자가 다 찍힌다. 음성 길이는 에뮬 코어의 `ADPCM.Playing`(0→1→0)을 프레임마다 읽어 잰다
(`retro_serialize` 안의 변수 — 에뮬 I/O 레지스터는 못 읽는다). 음성은 롬과 무관하게 같은 길이라(원판·제품 14클립 동일 실측) 제품 롬 한 번이면 된다.

· `measure CH` — 디버그 마을 번들 세이브로 章間 CH 를 끝까지 재생하며 프레임별 (글자 흰 픽셀 · ADPCM 재생 여부)를 `work/kanma_voice/chN.json` 에 남긴다.
· `table` — 측정 json → 메시지별 (키 · 음성 길이 · 글자 시작·다 찍힘 프레임) → `data/kanma_voice.tsv`(음성 길이 정본, 커밋). 메시지↔음성 짝은 `voice_clip.align`(창 픽셀 ÷ 문안 글자) 순서 짝.
· `fit` — 속도 `{fNN}` 을 정해 `data/kanma_ko.tsv` 에 반영(`--apply`). 대기 `{wNN}` 은 11-28 마스터 편집값 그대로.

모델(막간1 13쪽 실측 적합, 잔차 ±40프레임): 글자 시작부터 다 찍힘까지 T ≈ 1.015·G + 1.171·W − 56 (G = 마지막 글자까지 글자수×속도 합 · W = 그 앞 대기 합).
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import kanma

TAIL = 15  # 글자가 음성 끝보다 이만큼(프레임) 일찍 다 찍히게(모델 상한 `HI` 를 더한 뒤) — 원판은 음성 끝 전 7~59(평균 약 27)
HI = 55  # 모델 오차 상한 — 99쪽 실측 잔차(측정−예측) 중앙 +21 · 95% +73 · 늦게 찍히는 쪽으로 어긋나는 값(아래 `table` 검증)
START_DELAY = 8  # 음성 시작 뒤 글자가 뜨기까지(실측 5~25, 대개 7~9)
A, B, C = 1.015, 1.171, -55.7
VOICE_TSV = common.GAME_DIR / "data" / "kanma_voice.tsv"
WORK = common.GAME_DIR / "work" / "kanma_voice"
_F = re.compile(r"\{f([0-9a-fA-F]{2})\}")


def measure(ch: int, cue: str | None = None, max_frames: int = 45000) -> Path:
    """章間 `ch` 재생 — 프레임별 흰 글자 픽셀 수와 ADPCM 재생 플래그. (제품 롬 `work/build/pce/ed2.cue` 기본)"""
    import ctypes as C_

    import pcehl
    import voice_clip as V

    cue = cue or str(common.BUILD_DIR / "ed2.cue")
    r, c, *_ = V.KANMA[ch]
    e = pcehl.Emu(cue, bram=V.BUNDLE)
    e.run(2900)
    e.hold("i")
    e.run(60)
    e.hold("i+run")
    e.run(10)
    e.hold("i")
    e.run(300)
    e.hold(None)
    e.run(60)
    for _ in range(4):
        e.press("up", 5, 20)
    e.press("i", 5, 60)
    e.run(400)
    e.hold("down")
    e.run(32)
    e.hold(None)
    e.run(20)
    e.hold("left")
    e.run(30)
    e.hold(None)
    e.run(40)
    for _ in range(r):
        e.press("down", 5, 15)
    for _ in range(c):
        e.press("right", 5, 15)
    e.press("i", 5, 5)

    def ser() -> bytes:
        n = e.core.retro_serialize_size()
        b = (C_.c_ubyte * n)()
        e.core.retro_serialize(b, n)
        return bytes(b)

    off = ser().find(b"ADPCM.Playing") + len(b"ADPCM.Playing") + 4  # 이름 뒤 크기 4B, 그 뒤 값

    def white() -> int:
        im = e.frame_img[150:235, 0:250].astype(int)
        return int(((im[..., 0] > 180) & (im[..., 1] > 180) & (im[..., 2] > 180)).sum())

    ws, pl, presses, last, quiet, grow, armed = [], [], [], 0, 0, 0, True
    for _ in range(max_frames):
        e.run(1)
        w = white()
        ws.append(w)
        pl.append(ser()[off])
        d = w - last
        if 3 < d < 50 or d > 70:
            grow, armed = len(ws), True
        last = w
        if not armed and presses and len(ws) - presses[-1] >= 400 and w > 20:
            armed, grow = True, len(ws) - V.KANMA_IDLE
        if armed and w > 20 and len(ws) - grow >= V.KANMA_IDLE:
            e.press("i", 10, 0)
            presses.append(len(ws))
            armed = False
        quiet = quiet + 1 if w < 10 else 0
        if presses and quiet > 900 and not armed:
            break
    WORK.mkdir(parents=True, exist_ok=True)
    out = WORK / f"ch{ch}.json"
    out.write_text(json.dumps({"ws": ws, "pl": pl, "presses": presses}), encoding="utf-8")
    return out


def voices(pl: list[int]) -> list[tuple[int, int]]:
    out, st = [], None
    for i, x in enumerate(pl):
        if x and st is None:
            st = i
        if not x and st is not None:
            out.append((st, i))
            st = None
    return out


def table(ch: int, data: dict | None = None) -> list[tuple[str, int, int, int]]:
    """(키, 음성 길이, 글자 시작(음성 시작 기준), 다 찍힘(음성 시작 기준)) — 음성이 있는 메시지의 첫 창."""
    import voice_clip as V

    pkg = V.KANMA[ch][2]
    d = data or json.loads((WORK / f"ch{ch}.json").read_text(encoding="utf-8"))
    win = V.kanma_windows(d["ws"], d["presses"])
    script = V.kanma_script(pkg)
    pair = V.align(win, script)
    out = []
    for a, b in voices(d["pl"]):
        cand = [i for i, w in enumerate(win) if a - 250 <= w[0] <= b and pair[i] is not None]
        if not cand:
            continue
        w = win[cand[0]]
        key = script[pair[cand[0]]][0]
        out.append((key, b - a, w[0] - a, w[1] - a))
    return out


def write_table(rows: list[tuple[str, int, int, int]]) -> None:
    old = {}
    if VOICE_TSV.exists():
        for ln in VOICE_TSV.read_text(encoding="utf-8").splitlines():
            if ln and not ln.startswith("#"):
                p = ln.split("\t")
                old[p[0]] = ln
    for k, v, s, e in rows:
        old[k] = f"{k}\t{v}\t{s}\t{e}"
    head = "# 章間 메시지별 일본어 음성(ADPCM) 길이(프레임) — 키 · 음성 길이 · 글자 시작 · 글자 다 찍힘(둘 다 음성 시작 기준, 제품 롬 실측). tools/kanma_voice.py\n"
    VOICE_TSV.write_text(head + "\n".join(old[k] for k in sorted(old, key=_sortkey)) + "\n", encoding="utf-8")


def _sortkey(k: str) -> tuple[int, int]:
    a, b = k.split(":")
    return int(a), int(b, 16)


def load_voice() -> dict[str, tuple[int, int]]:
    """키 → (음성 길이, 글자 시작 — 음성 시작 기준, 이상치(-40 미만·30 초과)는 잘라 쓴다 — 짝 어긋남/긴 선행 대기)."""
    out = {}
    for ln in VOICE_TSV.read_text(encoding="utf-8").splitlines():
        if ln and not ln.startswith("#"):
            p = ln.split("\t")
            out[p[0]] = (int(p[1]), min(max(int(p[2]), -40), 30))
    return out


def glyph_wait(spk: str, text: str, s0: int) -> tuple[int, int, int]:
    """(마지막 글자까지 글자 시간 G, 그 앞 대기 합 W, 끝 속도)."""
    s, g, w, lt, lw = s0, len(spk) * s0, 0, len(spk) * s0, 0
    for tok in kanma.tokenize(text):
        if tok[0] == "f":
            s = tok[1]
        elif tok[0] == "w":
            w += tok[1]
        elif tok[0] in ("g", "sp", "ds", "dg"):
            g += s
            lt, lw = g, w
    return lt, lw, s


def predict(g: int, w: int) -> float:
    return A * g + B * w + C


_W = re.compile(r"\{w([0-9a-fA-F]{2})\}")


def with_scale(text: str, ks: float, kw: float, s0: int) -> str:
    """속도 `{fNN}` 은 ks 배, 대기 `{wNN}` 은 kw 배(반올림 · 속도 최소 1 · 대기 0 이면 표기를 뺀다). 속도 표기가 없는 메시지는 맨 앞에 명시한다."""
    t = _F.sub(lambda m: f"{{f{max(1, round(int(m.group(1), 16) * ks)):02x}}}", text)
    t = _W.sub(lambda m: f"{{w{round(int(m.group(1), 16) * kw):02x}}}" if round(int(m.group(1), 16) * kw) > 0 else "", t)
    if not _F.search(text):
        ins = f"{{f{max(1, round(s0 * ks)):02x}}}"
        t = t[0] + ins + t[1:] if t.startswith("/") else ins + t
    return t


def fit_one(spk: str, text: str, vlen: int, s_in: int, start: int = START_DELAY) -> str:
    """음성 끝 − TAIL 안에 다 찍히게(모델 상한 `HI` 포함) 속도·대기를 같은 배율로 줄인다. 이미 맞으면 그대로(느리게 늘리지 않는다 — 원판도 음성보다 일찍 끝난다).
    속도가 1 에 닿으면 대기를 더 줄인다(음성이 짧은 쪽일수록 대기 몫이 크다)."""
    target = vlen - start - TAIL
    g0, w0, _ = glyph_wait(spk, text, s_in)
    if predict(g0, w0) + HI <= target:
        return text
    best = text
    for step in range(100, 0, -1):
        k = step / 100
        t = with_scale(text, k, k, s_in)
        g, w, _ = glyph_wait(spk, t, s_in)
        best = t
        if predict(g, w) + HI <= target:
            return t
    return best  # 속도 1 · 대기 0 으로도 못 맞춤(음성이 아주 짧다) — 가장 빠른 꼴


def main(apply: bool) -> None:
    ko = kanma.load_ko()
    voice = load_voice()
    new_text = {}
    rows = []
    for n in kanma.PKGS:
        sk = 7
        for off, _m in kanma.messages(common.track_data(kanma.pkg_rel(n), 130), n):
            k = f"{n}:{off:#x}"
            if k not in ko:
                continue
            spk, text = ko[k]
            if k in voice:
                new = fit_one(spk, text, voice[k][0], sk, voice[k][1])
            else:
                new = text  # 음성 없는 메시지는 그대로
            g0, w0, _ = glyph_wait(spk, text, sk)
            g1, w1, sk = glyph_wait(spk, new, sk)
            if new != text:
                new_text[k] = new
            if k in voice:
                rows.append((k, voice[k][0] - voice[k][1], predict(g0, w0), predict(g1, w1)))
    over0 = sum(1 for _k, v, p0, _p1 in rows if p0 > v)
    over1 = sum(1 for _k, v, _p0, p1 in rows if p1 > v)
    print(f"음성 메시지 {len(rows)} · 음성 끝 뒤에 다 찍힐 예측 {over0} → {over1} · 바뀌는 문안 {len(new_text)}")
    if not apply:
        return
    lines = kanma.DATA.read_text(encoding="utf-8").split("\n")
    res = []
    for ln in lines:
        p = ln.split("\t")
        if len(p) >= 3 and p[0] in new_text:
            p[2] = new_text[p[0]]
            ln = "\t".join(p)
        res.append(ln)
    kanma.DATA.write_text("\n".join(res), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "measure":
        print(measure(int(sys.argv[2])))
    elif sys.argv[1] == "table":
        for ch in map(int, sys.argv[2:]):
            write_table(table(ch))
    else:
        main("--apply" in sys.argv)
