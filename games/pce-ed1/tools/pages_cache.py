"""`typeset.pages` 결과 디스크 캐시 — 게이트가 같은 조판을 검사마다 다시 짜던 것(`translate.compose` 반복 ≈ 240초, 11-27 마스터 「조판공유」)을 한 번만 짜게 한다.

🔴 **같은 입력일 때만 재사용한다.** 키 = (문안·화자·인자) + 조판기 상태(모듈 전역 스칼라 · 풀기 목록 · 손 줄 나눔) + **지문**.
지문 = 도구 코드(`tools/*.py`) · 공용 조판(`shared/text`) · 정본(`shared/canon`) · 씬 정본(`script/*.json`) · 글꼴 BDF · 원판 이미지 크기·시각.
무엇이든 바뀌면 지문이 달라져 **캐시 파일이 새로 만들어진다**(옛 파일은 둘만 남기고 지운다). 지문에 안 든 입력이 있으면 거짓 적중 — 그걸 잡으려
`ED_PAGES_CACHE_VERIFY=1` 은 적중마다 다시 짜서 대조한다(다르면 즉시 실패). `ED_PAGES_CACHE=0` 은 끈다.

결과는 **바이트 불변**이어야 한다(빌드 롬 sha1 대조).
"""

import atexit
import copy
import hashlib
import os
import pickle
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ENABLED = os.environ.get("ED_PAGES_CACHE", "1") != "0"
VERIFY = os.environ.get("ED_PAGES_CACHE_VERIFY") == "1"

_LAZY = {"FIT_ONE", "MANUAL", "_NAME_RX", "_CONTRACT", "_PHRASES", "_GLUE"}  # 처음 부를 때 채워지는 것 — 상태 토큰에서 따로 다룬다
_store: dict | None = None
_new = 0
_path: Path | None = None
_fp: str | None = None
stats = {"hit": 0, "miss": 0}


def fingerprint() -> str:
    global _fp
    if _fp is None:
        h = hashlib.sha1()
        files = sorted(HERE.glob("*.py"))
        files += sorted((ROOT / "shared" / "text").rglob("*.py"))
        files += sorted(p for p in (ROOT / "shared" / "canon").rglob("*") if p.is_file())
        files += sorted((HERE.parent / "script").glob("*.json"))
        files.append(ROOT / "shared" / "fonts" / "Galmuri11.bdf")
        for p in files:
            h.update(str(p.relative_to(ROOT)).encode())
            h.update(p.read_bytes() if p.exists() else b"-")
        import common

        iso = common.ORIG_ISO
        st = iso.stat() if iso.exists() else None
        h.update(repr((sys.version_info[:2], st and (st.st_size, st.st_mtime_ns))).encode())
        _fp = h.hexdigest()
    return _fp


def _load() -> dict:
    global _store, _path
    if _store is None:
        import common

        d = common.WORK / "cache"
        _path = d / f"pages-{fingerprint()[:16]}.pkl"
        _store = {}
        if _path.exists():
            try:
                _store = pickle.loads(_path.read_bytes())
            except Exception:
                _store = {}
        atexit.register(_save)
    return _store


def _save() -> None:
    if not _new or _path is None or _store is None:
        return
    _path.parent.mkdir(parents=True, exist_ok=True)
    tmp = _path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_bytes(pickle.dumps(_store, protocol=4))
    os.replace(tmp, _path)
    olds = sorted(_path.parent.glob("pages-*.pkl"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in olds[2:]:
        p.unlink(missing_ok=True)


def _scalars(mod, skip=(), none_ok=False):
    return tuple(
        (k, v)
        for k, v in sorted(vars(mod).items())
        if not k.startswith("__") and k not in skip and isinstance(v, (int, float, str, bytes, bool, type(None)) if none_ok else (int, float, str, bytes, bool))
    )


_memo: dict = {}


def _content(obj) -> str:
    k = (id(obj), len(obj))
    if k not in _memo:
        _memo[k] = hashlib.sha1(repr(sorted(obj.items()) if isinstance(obj, dict) else sorted(obj)).encode()).hexdigest()
    return _memo[k]


def _state(T) -> tuple:
    from text import krwrap

    import font

    return (
        _scalars(T, _LAZY, none_ok=True),
        _scalars(font),
        _scalars(krwrap),
        _content(T._fit_one_texts()),
        _content(T._manual_lines()),
    )


def call(T, real, text, speaker, lead_px, _bounds, four, keep_windows):
    """`T.pages` 바깥. `real` = 캐시 없는 원래 함수."""
    if not ENABLED:
        return real(text, speaker=speaker, lead_px=lead_px, _bounds=_bounds, four=four, keep_windows=keep_windows)
    global _new
    store = _load()
    key = hashlib.sha1(repr((text, speaker, lead_px, four, keep_windows, _state(T))).encode()).digest()
    hit = store.get(key)
    if hit is not None:
        stats["hit"] += 1
        res, bnd = copy.deepcopy(hit)
        if VERIFY:
            b2: list = []
            r2 = real(text, speaker=speaker, lead_px=lead_px, _bounds=b2, four=four, keep_windows=keep_windows)
            if (r2, b2) != (res, bnd) or [type(x) for x in r2] != [type(x) for x in res]:
                raise SystemExit(f"🔴 pages 캐시 거짓 적중 — 지문에 안 든 입력이 있다: {text[:40]!r}")
    else:
        stats["miss"] += 1
        bnd = []
        res = real(text, speaker=speaker, lead_px=lead_px, _bounds=bnd, four=four, keep_windows=keep_windows)
        store[key] = copy.deepcopy((res, bnd))
        _new += 1
    if _bounds is not None:
        _bounds.extend(bnd)
    return res


# ── 순수 함수 결과 메모(내용 주소) — 키 = (이름, 인자 지문) + 이 파일군 지문. 같은 입력이면 같은 결과인 느린 순수 함수용 ──
_memo_stores: dict = {}
_memo_new: set = set()


def memo(ns: str, parts: tuple, compute):
    if not ENABLED:
        return compute()
    import common

    if ns not in _memo_stores:
        h = hashlib.sha1((HERE / "lz.py").read_bytes() + (HERE / "pages_cache.py").read_bytes()).hexdigest()[:16]
        p = common.WORK / "cache" / f"{ns}-{h}.pkl"
        data = {}
        if p.exists():
            try:
                data = pickle.loads(p.read_bytes())
            except Exception:
                data = {}
        _memo_stores[ns] = (p, data)
        atexit.register(_memo_save, ns)
    p, data = _memo_stores[ns]
    k = repr(parts)
    if k in data:
        if VERIFY:
            r = compute()
            if r != data[k]:
                raise SystemExit(f"🔴 {ns} 캐시 거짓 적중: {k[:60]}")
        return data[k]
    r = compute()
    data[k] = r
    _memo_new.add(ns)
    return r


def _memo_save(ns: str) -> None:
    if ns not in _memo_new:
        return
    p, data = _memo_stores[ns]
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f".tmp{os.getpid()}")
    tmp.write_bytes(pickle.dumps(data, protocol=4))
    os.replace(tmp, p)
    for o in sorted(p.parent.glob(f"{ns}-*.pkl"), key=lambda q: q.stat().st_mtime, reverse=True)[2:]:
        o.unlink(missing_ok=True)
