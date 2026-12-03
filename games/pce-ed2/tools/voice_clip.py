"""음성 자막 편집기용 장면 녹음 — 에뮬을 돌리며 **오디오를 녹음**하고 창 시작·끝 프레임을 재서 PCE I 편집기 꼴 자료(data.json + audio/*.mp3)를 만든다.

  python3 tools/voice_clip.py alhyeon [--iso 제품.iso] [--out DIR]     # 알현(슬롯 1 마스터 세이브 → 라우엘 → 알현 자동 진행)

PCE II 는 음성 호출이 장면 패키지(압축) 스크립트 안이라 정적 표가 없다 — 그래서 장면마다 **실행하며 녹음**한다(장면에 닿는 길이 있는 것만). 녹음에는 BGM(CD-DA)이 섞여 있다.
행의 `t_start`/`t_end`(초) = 녹음 클립 안에서 그 창이 뜬 때와 다음 창이 뜨거나 글이 지워진 때(실측 프레임 ÷ 59.82). `const` = 그 창의 실측 길이 − 모델 길이(프레임) —
편집기에서 창 길이를 바꾸면 `voice_editor_apply.py` 가 `offset = (새 길이 − const) − 원판 모델` 로 `voice_timing.tsv` 에 옮긴다.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import pcehl
import voice_editor_data as D
import voicetime

FPS = 59.82
KANMA_IDLE = 330  # 글이 안 늘어난 채 이만큼 지나야 「다 나왔다」(章間 대기 `{wNN}` 은 최대 255프레임이라 150 이면 긴 대기 한가운데서 I 를 눌러 길이를 짧게 잰다 — 11-28 대조에서 발견)
SCENES = {
    "alhyeon": {
        "bram": "/root/save/pce-ed2/voice-1127/ed2.sav",  # 11-27 알현 녹음 때 쓴 세이브(슬롯 1 = 알현 직전) — 11-28 에 마스터가 ed2.sav 를 바꿔 슬롯 1 이 다른 장면이 됐다
        "rel": 386,
        "chunk": 35488,
        "lines": list(
            range(86, 106)
        ),  # 한 줄 = 한 창(원판 쪽 수 전부 1). 84·85 는 키로 넘기는 구간이라 시각이 하네스 입력에 달려 있어 뺐다
        "label": "알현 — 세리오스·디나",
    }
}


def play_alhyeon(cue: str, bram: str) -> tuple[list[tuple[int, int]], pcehl.Emu, int, int]:
    """슬롯 1 이어하기 → 라우엘 대화(키 진행) → 알현 자동 진행까지 녹음. (프레임별 (글 픽셀 수, ▽ 픽셀 수), 에뮬, 녹음 시작 뒤 첫 프레임 번호)"""
    e = pcehl.Emu(cue, bram=bram)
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
    e.record(True)
    e.press("i", 5, 60)
    base = 65  # 녹음 시작 → 첫 프레임 특징까지 프레임 수

    def feats():
        im = e.frame_img[:, :256].astype(int)
        reg = im[138:210, 34:206]
        iscy = (reg[..., 0] > 90) & (reg[..., 0] < 125) & (reg[..., 1] > 240) & (reg[..., 2] > 240)
        return int(((reg[..., 1] > 180) & ~iscy).sum()), int(iscy.sum())

    feat, state, nwin, press_at = [], "wait_text", 0, 0
    for f in range(4000):
        e.run(1)
        w, c = feats()
        feat.append((w, c))
        if state == "wait_text":
            if w > 40 and c < 3:
                state = "reveal"
        elif state == "reveal":
            if c >= 3:
                nwin += 1
                press_at = f + 10
                state = "pw"
        elif state == "pw":
            if f >= press_at:
                e.press("i", 3, 0)
                state = "gap"
        elif state == "gap":
            if c < 3 and w <= 40:
                state = "wait_text"
            elif c < 3 and w > 40:
                state = "reveal"
        if nwin >= 19:
            break
    n1 = len(feat)
    for _ in range(7600):
        e.run(1)
        feat.append(feats())
    return feat, e, base, n1


def windows(feat: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """(시작, 끝) 프레임 — 글이 뜬 때 → 다음 창이 뜨거나 글이 지워진 때."""
    st, prev = [], 0
    for i, (w, _c) in enumerate(feat):
        if w > 40 and prev <= 40:
            st.append(i)
        prev = w
    out = []
    for k, s in enumerate(st):
        nxt = st[k + 1] if k + 1 < len(st) else len(feat)
        drop = next((i for i in range(s + 1, nxt) if feat[i][0] <= 40), nxt)
        out.append((s, min(nxt, drop)))
    return out


def build(scene: str, iso: Path, out: Path) -> None:
    sc = SCENES[scene]
    feat, e, base, n1 = play_alhyeon(str(iso.with_suffix(".cue")), sc["bram"])
    win = [(a + n1, b + n1) for a, b in windows(feat[n1:])][
        1:
    ]  # 첫 조각 = 키로 넘긴 앞 창(85)의 꼬리 — 뺀다
    lines = sc["lines"]
    use = win[: len(lines)]
    assert len(win) >= len(lines), (len(win), len(lines))  # 창 수가 줄 수 이상이어야 짝이 맞다
    rate = int(round(e.rate() / 100) * 100)
    out.mkdir(parents=True, exist_ok=True)
    (out / "audio").mkdir(exist_ok=True)
    wav = out / f"{scene}.wav"
    e.save_wav(str(wav), rate)
    t0 = max(0.0, (base + use[0][0] - 360) / FPS)  # 첫 창 6초 전부터(마스터 11-28 「앞쪽 음성이 조금 짤린 것 같네」 — 처음 5초에서 1초 더 앞당김)
    t1 = (base + use[-1][1] + 480) / FPS
    mp3 = out / "audio" / f"{scene}.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{t0:.3f}",
            "-to",
            f"{t1:.3f}",
            "-i",
            str(wav),
            "-ac",
            "1",
            "-b:a",
            "64k",
            str(mp3),
        ],
        check=True,
    )
    wav.unlink()
    data = D.build(iso)
    rows_all = {r["key"]: r for r in data["rows"]}
    rows = []
    for idx, (li, (s, en)) in enumerate(zip(lines, use, strict=True), start=1):
        key = f"{sc['rel']}:{sc['chunk']}:{li}"
        r = rows_all[key]
        length = en - s
        rows.append(
            {
                "scene": sc["rel"],
                "gate": 0,
                "clip": scene,
                "idx": idx,
                "key": key,
                "page": 1,
                "jp": r["jp"],
                "kr": r["kr"],
                "stt": "",
                "speaker_name": r["speaker_kr"],
                "t_start": round((base + s) / FPS - t0, 2),
                "t_end": round((base + en) / FPS - t0, 2),
                "t_start0": round((base + s) / FPS - t0, 2),
                "t_end0": round((base + en) / FPS - t0, 2),
                "video": "",
                "open_delay": 0.0,
                "open_delay_measured": True,
                "frames_jp": r["frames_jp"],
                "frames_kr": r["frames_kr"],
                "offset": r["offset"],
                "const": round(length - r["frames_kr"], 1),
                "measured": True,
            }
        )
    clip = {
        "clip": scene,
        "scene": sc["rel"],
        "gate": 0,
        "rel": sc["rel"],
        "sectors": None,
        "voice_sec": round(t1 - t0, 2),
        "subtitle_end_sec": rows[-1]["t_end"],
        "open_delay": 0.0,
        "open_delay_measured": True,
        "rows": len(rows),
        "open_run": False,
        "stt": [],
        "wav": f"audio/{scene}.mp3",
        "label": sc["label"],
        "note": "녹음에 BGM(CD-DA)이 섞여 있음 · 창 시각은 제품 롬(한글) 실측",
    }
    (out / "data.json").write_text(
        json.dumps({"rows": rows, "clips": [clip]}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"{scene}: 창 {len(rows)} · 클립 {clip['voice_sec']}초 → {out}")


KANMA = {  # 디버그 마을 NPC 목록의 격자 자리(행, 열) → 장·패키지
    1: (2, 1, 45, "장 1 — 황제궁 (프래드·황제)"),
    2: (2, 2, 48, "장 2 — 플로라·아트라스·란도 / 지저의 세리오스와 다리스"),
    3: (3, 0, 51, "장 3 — 대도 게일의 이야기 / 황제궁"),
    4: (3, 1, 54, "장 4 — 신전(바바라·소니아)과 이슈타"),
    5: (3, 2, 57, "장 5 — 지저의 마스터들이 들려주는 역사와 작전"),
}
BUNDLE = "/root/save/pce-ed2/voice-pre/bundle01-debugvillage-OP1-OP2-ED1-ED2-ch0-5.sav"


def kanma_script(pkg: int) -> list[tuple[str, str, str]]:
    """data/kanma_ko.tsv 에서 패키지의 메시지 (오프셋, 화자, 본문) — 파일 순서 = 스크립트 순서."""
    out = []
    for ln in (common.GAME_DIR / "data" / "kanma_ko.tsv").read_text(encoding="utf-8").splitlines():
        if ln.startswith(f"{pkg}:"):
            cols = ln.split("\t")
            out.append((cols[0], cols[1] if len(cols) > 2 else "", cols[-1]))
    return out


def play_kanma(
    cue: str, ch: int, max_frames: int = 40000
) -> tuple[list[int], list[int], pcehl.Emu, int]:
    """디버그 마을 → 章間 ch 이벤트. 글이 다 나온 뒤 1.5초에 I 로 다음 메시지로 넘기며 끝까지(글이 600프레임 사라지면 끝) 녹음.
    (프레임별 글 픽셀 수, I 누른 프레임, 에뮬, 녹음 시작 뒤 첫 프레임 번호)"""
    r, c, _pkg, _label = KANMA[ch]
    e = pcehl.Emu(cue, bram=BUNDLE)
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
    e.record(True)
    base = 0
    e.press("i", 5, 5)

    def white() -> int:
        im = e.frame_img[150:235, 0:250].astype(int)
        return int(((im[..., 0] > 180) & (im[..., 1] > 180) & (im[..., 2] > 180)).sum())

    ws, presses, last, quiet, grow, armed = [], [], 0, 0, 0, True
    for _ in range(max_frames):
        e.run(1)
        w = white()
        ws.append(w)
        d = w - last
        # 글자가 늘어난 때(▽ 깜박임의 ±55~65 픽셀은 제외)부터 150프레임 변화가 없으면 글이 다 나온 것 — I 로 다음 메시지(멈춤 `{w..}` 최대 약 120프레임보다 길게 기다린다).
        # 눌러 넘긴 뒤에는 새 글자가 늘어나기 시작해야(armed) 다시 판정한다 — 안 그러면 다음 메시지가 늦게 뜰 때 키를 거듭 눌러 메시지를 건너뛴다
        if 3 < d < 50 or d > 70:
            grow = len(ws)
            armed = True
        last = w
        if (
            not armed and presses and len(ws) - presses[-1] >= 400 and w > 20
        ):  # 글자가 거의 없는 메시지(「앗!!」 따위 — ▽ 깜박임뿐)면 늘어남을 못 잡는다 — 400프레임 뒤 다시 판정
            armed, grow = True, len(ws) - KANMA_IDLE
        if armed and w > 20 and len(ws) - grow >= KANMA_IDLE:
            e.press("i", 10, 0)
            presses.append(len(ws))
            armed = False
        quiet = quiet + 1 if w < 10 else 0
        if presses and quiet > 900 and not armed:
            break
    return ws, presses, e, base


def kanma_windows(ws: list[int], presses: list[int]) -> list[tuple[int, int, int]]:
    """메시지마다 (글이 뜨기 시작, 다 나옴) 프레임 — 눌러서 넘긴 사이를 경계로 본다."""
    bounds = [0] + presses + [len(ws)]
    out = []
    for a, b in zip(bounds, bounds[1:], strict=False):
        seg = ws[a:b]
        # 앞 메시지의 글이 새 창이 열릴 때까지 화면에 남아 있다 — 지워진 뒤(흰 픽셀 < 10)부터 글이 뜨기 시작한 때를 잡는다
        # (안 그러면 앞 글 픽셀이 시작으로 잡혀 창 길이가 0.03초로 나온다 — 대기가 낀 줄 47건, 11-28)
        z = next((i for i, w in enumerate(seg[:240]) if w < 10), 0)
        st = next((i for i in range(z, len(seg)) if seg[i] >= 30), None)
        if st is None:
            continue
        fin = max(seg[st : st + 900] or [0])
        done = next((i for i in range(st, len(seg)) if seg[i] >= 0.97 * fin), len(seg) - 1)
        out.append((a + st, a + done, fin))
    return out


INK_PER_CHAR = 38.0  # 글 픽셀 수 ÷ 글자 수(5장 62창·1745자 실측 38.0)


def align(win: list[tuple[int, int, int]], script: list[tuple[str, str, str]]) -> list[int | None]:
    """창 ↔ 문안 짝(순서 유지) — 창의 글 픽셀 수 ÷ 38 이 문안 글자 수에 가깝게. 문안이 없는 창(쪽 나눔·아이템 안내 등)은 None."""
    nc = [len(re.sub(r"\{[0-9a-f]{2}\}|\{[wf][0-9a-f]{2}\}|[/ ]", "", b)) for _k, _s, b in script]
    wc = [w[2] / INK_PER_CHAR for w in win]
    n, m = len(win), len(script)
    INF = 1e9
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    bk = [[None] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if dp[i][j] >= INF:
                continue
            if i < n and j < m:
                c = dp[i][j] + abs(wc[i] - nc[j])
                if c < dp[i + 1][j + 1]:
                    dp[i + 1][j + 1], bk[i + 1][j + 1] = c, "m"
            if i < n:  # 문안 없는 창
                c = dp[i][j] + 4 + wc[i] * 0.4
                if c < dp[i + 1][j]:
                    dp[i + 1][j], bk[i + 1][j] = c, "w"
            if j < m:  # 창 없는 문안
                c = dp[i][j] + nc[j] + 2
                if c < dp[i][j + 1]:
                    dp[i][j + 1], bk[i][j + 1] = c, "s"
    res: list[int | None] = [None] * n
    i, j = n, m
    while i or j:
        t = bk[i][j]
        if t == "m":
            i, j = i - 1, j - 1
            res[i] = j
        elif t == "w":
            i -= 1
        else:
            j -= 1
    return res


def build_kanma(ch: int, iso: Path, out: Path, from_ws: bool = False) -> None:
    _r, _c, pkg, label = KANMA[ch]
    out.mkdir(parents=True, exist_ok=True)
    wsj = out / f"kanma{ch}.ws.json"
    if from_ws and wsj.exists():
        d0 = json.loads(wsj.read_text())
        ws, presses, e = d0["ws"], d0["presses"], None
    else:
        ws, presses, e, base = play_kanma(str(iso.with_suffix(".cue")), ch)
        wsj.write_text(json.dumps({"ws": ws, "presses": presses}))  # 점검용(창 검출 근거)
    win = kanma_windows(ws, presses)
    script = kanma_script(pkg)
    pair = align(win, script)
    last = max((i for i, x in enumerate(pair) if x is not None), default=len(win) - 1)
    win, pair = (
        win[: last + 1],
        pair[: last + 1],
    )  # 마지막 문안 짝 뒤의 창(장면 뒤 잡음·거듭 누름)은 버린다
    (out / "audio").mkdir(exist_ok=True)
    clip = f"kanma{ch}"
    t0 = max(0.0, (win[0][0] - 60) / FPS)
    t1 = (win[-1][1] + 900) / FPS  # 끝 여유 15초 — 마지막 창의 음성이 글이 다 나온 뒤에도 이어진다(마스터 11-28 「#59 중간 이후 녹음본이 짤려」)
    mp3 = out / "audio" / f"{clip}.mp3"
    if e is not None:
        wav = out / f"{clip}.wav"
        e.save_wav(str(wav), int(round(e.rate() / 100) * 100))
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-ss",
                f"{t0:.3f}",
                "-to",
                f"{t1:.3f}",
                "-i",
                str(wav),
                "-ac",
                "1",
                "-b:a",
                "48k",
                str(mp3),
            ],
            check=True,
        )
        wav.unlink()
    if (
        e is None and mp3.exists()
    ):  # 저장된 근거로 다시 만들 때 — 이미 잘라 둔 mp3 를 새 끝에 맞춰 자른다(시작은 그대로)
        tmp = mp3.with_suffix(".tmp.mp3")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(mp3),
                "-t",
                f"{t1 - t0:.3f}",
                "-c",
                "copy",
                str(tmp),
            ],
            check=True,
        )
        tmp.replace(mp3)
    rows = []
    for idx, (s, en, _ink) in enumerate(win, start=1):
        j = pair[idx - 1]
        key, spk, body = (
            script[j]
            if j is not None
            else (f"{pkg}:창{idx}", "", "(문안 짝 없음 — 쪽 나눔·안내 창)")
        )
        txt = (
            re.sub(r"\{[wf][0-9a-f]{2}\}|\{02\}|\{13\}|\{11\}|\{14\}", "", body)
            .replace("/", "\n")
            .strip()
        )
        rows.append(
            {
                "scene": pkg,
                "gate": 0,
                "clip": clip,
                "idx": idx,
                "key": "kanma:" + key,
                "page": 1,
                "jp": "",
                "kr": txt,
                "stt": "",
                "speaker_name": spk,
                "t_start": round(s / FPS - t0, 2),
                "t_end": round(en / FPS - t0, 2),
                "t_start0": round(s / FPS - t0, 2),
                "t_end0": round(en / FPS - t0, 2),
                "video": "",
                "open_delay": 0.0,
                "open_delay_measured": True,
                "measured": True,
                "kind": "kanma",
                "paired": j is not None,
                "waits": re.findall(r"\{w([0-9a-f]{2})\}", body),
            }
        )
    clipd = {
        "clip": clip,
        "scene": pkg,
        "gate": 0,
        "rel": pkg,
        "sectors": None,
        "voice_sec": round(t1 - t0, 2),
        "subtitle_end_sec": rows[-1]["t_end"],
        "open_delay": 0.0,
        "open_delay_measured": True,
        "rows": len(rows),
        "open_run": False,
        "stt": [],
        "wav": f"audio/{clip}.mp3",
        "label": label,
        "note": f"키(I)로 넘기며 녹음 — 창 {len(win)}개 · 문안 {len(script)}개(글 픽셀 수로 짝지음, 짝 없는 창은 paired=false) · 녹음에 BGM 섞임",
    }
    dj = out / "data.json"
    d = json.loads(dj.read_text("utf-8")) if dj.exists() else {"rows": [], "clips": []}
    d["rows"] = [r for r in d["rows"] if r["clip"] != clip] + rows
    d["clips"] = [c for c in d["clips"] if c["clip"] != clip] + [clipd]
    dj.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        f"{clip}: 창 {len(win)} · 문안 {len(script)} · 짝 {sum(1 for x in pair if x is not None)} · 클립 {clipd['voice_sec']}초"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scene", choices=sorted(SCENES) + [f"kanma{k}" for k in KANMA])
    ap.add_argument("--iso", default=str(common.BUILD_DIR / "pce-ed2" / "ed2.iso"))
    ap.add_argument(
        "--out", default=str(D.main_tree() / ".local/work/inbox/pce-ed2/voice-editor-sample")
    )
    ap.add_argument(
        "--from-ws",
        action="store_true",
        help="저장된 창 검출 근거(kanmaN.ws.json)로 행만 다시 만든다",
    )
    a = ap.parse_args()
    if a.scene.startswith("kanma"):
        build_kanma(int(a.scene[5:]), Path(a.iso), Path(a.out), from_ws=a.from_ws)
    else:
        build(a.scene, Path(a.iso), Path(a.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
