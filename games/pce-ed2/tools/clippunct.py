"""줄 끝 `.` `,` 의 오른쪽 4px 를 칠하지 않는다(마스터 12-02 「줄 끝 마침표·쉼표는 칸 오른쪽 4px 를 안 칠해 테두리 유지, 줄 중간은 그대로 8px」).

`hangpunct.py` 가 줄 끝 부호를 4px 로만 세어 시작 x 164px 에 반각(8px) 부호가 오게 하는데, 그 칸이 오른쪽 틀(타일 오른쪽 4px)까지 덮어 틀이 끊겼다.
좁은 글꼴 합성 루틴(뱅크 0x6C `$61E8` — 타일 한 줄에 도안을 얹는 마스크 설정)이 칸이 타일에 딱 맞을 때(`$71` 짝수) 마스크 0 으로 8px 를 전부 덮어쓴다.
그 앞에 끼어 글자가 `.`/`,` 이고 줄 끝 매달림(`$73 + 2 >= 2*$79`)이면 마스크를 `$0F`(오른쪽 4px 보존)로 둔다. `.`(잉크 2~3열)·`,`(1~3열)는 왼쪽 4px 안이라 도안은 그대로다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hangset
import layout

BANK = 0x6C
SEAM = 0x01E8
SEAM_OLD = bytes.fromhex("0f7103")
STUB_OFF = 0x1FB0
STUB_ORG = 0x6000 + STUB_OFF


def _stub() -> bytes:
    """칸이 타일에 맞고(`$71` 짝수) 글자가 자를 부호(`.` `,` · 시험용 `!`)이며 줄 끝 매달림이면 마스크 `$0F`."""
    chars = [ord(c) for c in hangset.HANG]
    n = len(chars)
    out = bytearray.fromhex("8f71") + bytes([20 + 4 * n]) + bytes.fromhex("a5f9")
    for i, c in enumerate(chars):
        out += bytes([0xC9, c]) + (
            bytes([0xF0, 4 * (n - 1 - i)]) if i < n - 1 else bytes([0xD0, 0x0F])
        )
    out += bytes.fromhex("a579 0a 38 e573 c903 b005 a90f 4cef61")  # chk
    out += bytes.fromhex("4cee61 4ceb61")  # norm · odd
    return bytes(out)


STUB = _stub()


def reserve(prog: layout.Prog) -> int:
    prog.reserve(BANK, STUB_OFF, len(STUB))
    return len(STUB)


def install(prog: layout.Prog) -> None:
    assert prog.o(BANK, SEAM, 3) == SEAM_OLD, "합성 마스크 원본 바이트가 다르다"
    assert prog.o(BANK, STUB_OFF, len(STUB)) == b"\xff" * len(STUB), "꼬리 칸이 비어 있지 않다"
    prog.put(BANK, STUB_OFF, STUB, "clippunct stub")
    prog.put(BANK, SEAM, bytes([0x4C]) + STUB_ORG.to_bytes(2, "little"), "clippunct seam $61E8")
