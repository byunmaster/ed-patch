"""빌드 입력 지문 — 같은 입력이면 같은 롬이 나온다(제1 원칙)는 걸 이용해, 게이트가 **이미 구운 트림 이미지를 다시 굽지 않게** 한다(11-27 마스터 「불필요한 실행 없애자」).

지문 = 롬을 바꿀 수 있는 모든 입력: 이 게임의 `tools/`·`data/`·`assets/` 전부(촬영 도구 포함 — 넘치게 잡아 낡은 재사용을 막는다) · 공용 `shared/` · PS1 번역 정본(`games/ps1-ed1+2/script/`) ·
PCE I 도트(`games/pce-ed1/assets/`) · 원판 이미지 크기·수정 시각 · `ED_*` 환경변수 · 빌드 인자(트림 · 대사 · 편집 파일 내용).
빌드가 성공하면 롬 옆 `<롬>.key` 에 남기고, `--fresh <롬>` 은 지금 지문과 같을 때만 종료 코드 0.
    python3 tools/buildkey.py --fresh work/build/test-pce-ed2-trim/ed2.iso [--trim]
"""

import hashlib
import os
import sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
ROOT = GAME.parents[1]
TREES = [
    GAME / "tools",
    GAME / "data",
    GAME / "assets",
    ROOT / "shared",
    ROOT / "games/ps1-ed1+2/script",
    ROOT / "games/pce-ed1/assets",
]


def key(trim: bool, dialogue_on: bool = True, edits: Path | None = None) -> str:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import common

    h = hashlib.sha1()
    for tree in TREES:
        for p in sorted(tree.rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts or p.suffix in (".pyc", ".bak"):
                continue
            h.update(str(p.relative_to(ROOT)).encode())
            h.update(hashlib.sha1(p.read_bytes()).digest())
    st = common.ORIG_ISO.stat()
    h.update(f"orig {st.st_size} {st.st_mtime_ns}".encode())
    h.update(repr(sorted((k, v) for k, v in os.environ.items() if k.startswith("ED_"))).encode())
    h.update(f"trim={trim} dialogue={dialogue_on} tag={common.BUILD_TAG}".encode())
    if edits:
        h.update(Path(edits).read_bytes())
    return h.hexdigest()


def stamp(iso: str, trim: bool, dialogue_on: bool = True, edits: Path | None = None) -> None:
    Path(iso + ".key").write_text(key(trim, dialogue_on, edits) + "\n")


def fresh(iso: str, trim: bool) -> bool:
    p = Path(iso + ".key")
    return Path(iso).exists() and p.exists() and p.read_text().strip() == key(trim)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--fresh":
        ok = fresh(sys.argv[2], "--trim" in sys.argv)
        print(
            "  빌드 입력 지문 같음 — 구운 이미지를 그대로 쓴다"
            if ok
            else "  빌드 입력 지문 다름(또는 이미지 없음) — 새로 굽는다"
        )
        sys.exit(0 if ok else 1)
    print(key("--trim" in sys.argv))
