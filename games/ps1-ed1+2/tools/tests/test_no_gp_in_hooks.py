"""훅 기계어가 MIPS $gp(28번)를 읽거나 쓰지 않는다 — SDK(libcd 등)의 gp 상대 접근이 깨져 메뉴를 열 때 BGM 이 끊기던 사고(ps1-ed3, 11-29)를 막는다.
어셈블러(`patch_josa_hook.Asm`)에 들어오는 모든 명령 워드를 가로채 rs·rt·rd 어디에도 28 이 없는지 본다."""

import pathlib
import struct
import sys

TOOLS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import patch_battle_wrap as BW
import patch_debug as D
import patch_ed1_banner as BN
import patch_hang_punct as HP
import patch_josa_hook as J

GP = 28


def touches_gp(w):
    op = w >> 26
    rs, rt, rd = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
    if op in (2, 3):  # j / jal — 레지스터 없음
        return False
    if op == 0:  # R 형: 쓰는 필드만 본다(시프트 명령은 rs 가 0)
        return GP in (rs, rt, rd)
    if op == 1:  # REGIMM
        return rs == GP
    return GP in (rs, rt)


class _Rec:
    """Asm.emit 를 잠시 가로채 들어오는 명령 워드를 모은다(쓰고 나면 원래대로)."""

    def __enter__(self):
        self.seen = []
        self.orig = J.Asm.emit
        seen, orig = self.seen, self.orig

        def emit(a, w):
            seen.append(w)
            return orig(a, w)

        J.Asm.emit = emit
        return self.seen

    def __exit__(self, *exc):
        J.Asm.emit = self.orig


def test_touch_detector_sees_gp():
    assert touches_gp(0x8F800000)  # lw $0,0($gp)
    assert touches_gp(0x03E0E021)  # addu $gp,$ra,$zero
    assert not touches_gp(0x27BDFFD8)  # addiu sp,sp,-0x28


def test_debug_hook_code_never_touches_gp():
    with _Rec() as seen:
        for st in (D.ED1, D.ED2):
            ids = list(range(1, 100))
            on_, off_ = b"ON\0\0\0\0\0\0", b"OFF\0\0\0\0\0"
            for part in range(6):
                D.build_menu_code(st, (0x80100000,) * 6, 0x80100000, on_, off_, part, ids)
            D.build_stub(st, 0x80100000)
            D.build_skip_stubs(st, 0x80100000, 0x80100000, None)
            D._fast_stub(0x80100000, 0x80100000, st)
            D._lamp_fn(0x80100000, 0x80100000, st)
            D._lamp_save_fn(0x80100000, 0x80100000, st)
    assert len(seen) > 500
    bad = [hex(w) for w in seen if touches_gp(w)]
    assert not bad, bad


def test_josa_hook_code_never_touches_gp():
    with _Rec() as seen:
        J.assemble_routine(0x80100000, 0x80100400, 0x80100800)
    assert len(seen) > 50
    bad = [hex(w) for w in seen if touches_gp(w)]
    assert not bad, bad


def test_other_hook_stubs_never_touch_gp():
    """조사 훅 스텁 · 온점 매달기 스텁 · 전투 줄바꿈 스텁 · ED1 배너 동굴(원시 인코딩 — 레지스터 상수는 SP·A0·S0·T0~T5 뿐)."""
    B = 0x80100000
    with _Rec() as seen:
        J.assemble_hook_stub(B, B + 0x400)
        J.assemble_prewrap_stub(B, B + 0x400, B + 0x800)
        J.assemble_drawstr_stub(B, B + 0x400, B + 0x800)
        HP.stub_prewrap(B, B + 0x100)
        HP.stub_after(B, B + 0x100)
        HP.stub_backoff(B)
        HP.stub_after_backoff(B, B + 0x80, B + 0x100)
        HP.stub_eager_nl(B, B + 0x100)
        HP.stub_pass3_space(B, B + 0x100)
        HP.stub_draw(B, B + 0x100, B + 0x200, B + 0x300)
        BW.assemble_stub(B)
    assert len(seen) > 100
    bad = [hex(w) for w in seen if touches_gp(w)]
    assert not bad, bad
    assert not [hex(w) for w in BN.cave_code() if touches_gp(w)]


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_"):
            v()
            print(f"  ok  {k}")
