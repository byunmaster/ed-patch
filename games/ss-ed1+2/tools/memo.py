"""디스크 메모 — **같은 입력이면 같은 조판을 게이트 안에서 한 번만** 만든다(마스터 11-27 「조판공유」).

게이트는 프로세스 단위로 검사 수십 개를 돌리고, 그중 열두엇이 같은 조판(`typeset_scn.typeset`)을 처음부터 다시 만들었다
(프로세스마다 ≈30초 · 점검 11-26). 순수 함수의 결과를 `work/cache/` 에 한 파일로 모아 두고 다음 프로세스가 읽는다.

🔴 **낡은 결과를 쓰지 않는다** — 지문이 다르면 파일째 버린다. 지문 = 원본 이미지·work/derived(크기·수정 시각) · 이 게임 도구 코드(`tools/*.py`, 테스트 제외) ·
`script/*.json` · 게임 루트의 `*.json` · `shared/text` · `shared/canon` · 파이썬 버전 · `ED_*` 환경변수. 즉 소스·정본·도구
코드 어느 하나가 바뀌면 처음부터 다시 만든다. 원본 이미지는 조판의 입력이 아니다(문안 + 이름 표만 받는다 — 이름 표는 키에 해시로 든다).
🔴 **결과 바이트 불변** — 메모는 계산을 건너뛸 뿐 값을 바꾸지 않는다. `ED_NO_MEMO=1` 이면 쓰지 않는다(대조용).
"""

import atexit
import hashlib
import os
import pickle
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_GAME = os.path.dirname(_HERE)
_ROOT = os.path.dirname(os.path.dirname(_GAME))
CACHE_DIR = os.path.join(_GAME, "work", "cache")

_FP = None


def _walk(base, exts, skip=("tests", "__pycache__")):
    for dp, dn, fn in os.walk(base):
        dn[:] = sorted(d for d in dn if d not in skip)
        for f in sorted(fn):
            if f.endswith(exts):
                yield os.path.join(dp, f)


def fingerprint():
    """코드·정본 지문 — 프로세스당 한 번."""
    global _FP
    if _FP is None:
        h = hashlib.sha1()
        h.update(sys.version.encode())
        for k in sorted(os.environ):
            if k.startswith("ED_"):
                h.update(f"{k}={os.environ[k]}\0".encode())
        files = list(_walk(_HERE, (".py",)))
        files += list(_walk(os.path.join(_GAME, "script"), (".json",)))
        files += [os.path.join(_GAME, f) for f in sorted(os.listdir(_GAME)) if f.endswith(".json")]
        files += list(_walk(os.path.join(_ROOT, "shared", "text"), (".py",)))
        files += list(_walk(os.path.join(_ROOT, "shared", "canon"), (".py", ".json")))
        # 원본 이미지·파생물(`work/derived`)은 내용이 아니라 이름·크기·수정 시각으로 지문에 넣는다(원본은 480MB — 읽기 전용이라 충분).
        orig = os.path.join(_ROOT, "originals", "jp", "ss-ed1+2", "The_Legend_of_Heroes_I&II.bin")
        for p in [orig] + list(
            _walk(os.path.join(_GAME, "work", "derived"), (".json", ".txt", ".tsv", ".bin"))
        ):
            if os.path.exists(p):
                st = os.stat(p)
                h.update(f"{os.path.relpath(p, _ROOT)}:{st.st_size}:{st.st_mtime_ns}\0".encode())
        for p in files:
            h.update(os.path.relpath(p, _ROOT).encode() + b"\0")
            with open(p, "rb") as f:
                h.update(f.read())
        _FP = h.hexdigest()
    return _FP


class Memo:
    """`get(key)` · `put(key, value)` — 키는 str. 지문이 달라진 옛 파일은 저장할 때 지운다."""

    def __init__(self, name):
        self.name = name
        self.off = bool(os.environ.get("ED_NO_MEMO"))
        self.path = (
            os.path.join(CACHE_DIR, f"{name}.{fingerprint()[:16]}.pkl") if not self.off else None
        )
        self.d = {}
        self.dirty = False
        self.hits = self.misses = 0
        if self.path and os.path.exists(self.path):
            try:
                with open(self.path, "rb") as f:
                    self.d = pickle.load(f)
            except Exception:  # 깨진 파일은 없던 것으로 — 다시 만든다
                self.d = {}
        if not self.off:
            atexit.register(self.save)

    def get(self, key):
        if self.off:
            return None
        v = self.d.get(key)
        if v is None:
            self.misses += 1
        else:
            self.hits += 1
        return v

    def put(self, key, value):
        if not self.off:
            self.d[key] = value
            self.dirty = True

    def save(self):
        if self.off or not self.dirty:
            return
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = f"{self.path}.{os.getpid()}.tmp"
        with open(tmp, "wb") as f:
            pickle.dump(self.d, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, self.path)
        for old in os.listdir(CACHE_DIR):  # 지문이 다른 옛 칸은 치운다
            if (
                old.startswith(self.name + ".")
                and old.endswith(".pkl")
                and os.path.join(CACHE_DIR, old) != self.path
            ):
                try:
                    os.remove(os.path.join(CACHE_DIR, old))
                except OSError:
                    pass
        self.dirty = False


def key_of(*parts):
    h = hashlib.sha1()
    for p in parts:
        h.update(repr(p).encode("utf-8", "surrogatepass"))
        h.update(b"\0")
    return h.hexdigest()
