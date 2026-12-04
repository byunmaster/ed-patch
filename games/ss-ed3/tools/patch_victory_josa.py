"""전투 승리 문구 「〔이름〕〔일행〕은 전투에서 승리했다!」의 조사 — 홀몸이면 「이름은」이 아니라 「이름는」 꼴이 맞게(마스터 12-02 「쥬리오는 이어야함」).

원판 함수 `0x06005EF0` 은 버퍼(`0x060910A0`)에 ① 대표 이름 ② 파티가 둘 이상일 때만 「たち」 ③ 「は、」 를 차례로 이어 붙인다.
번역은 「たち→일행」 · 「は、→은」 이라 홀몸(「쥬리오」+「은」)은 받침 없는 이름 뒤에 「은」이 붙었다. 둘 이상이면 「일행」(받침 ㅇ) 뒤라 「은」이 맞다.
⇒ 홀몸 길은 **대표 이름(`0x002FF3A4`)의 끝소리로 은/는을 고른다** — 조사 훅과 같은 종성 표·판정 코드(`patch_josa_hook._batchim_block`)를 쓴다. 판정 못 하면 원판 「은」.
원판 `bf` 이후 9 명령(`0x06005F0C~0x06005F1C`)을 풀 리터럴 하나(`0x06005F38`)가 가리키는 스텁으로 건너뛰게 바꾼다. 스텁은 코드 예약 칸(`codearea.VICT`).
"""

import struct

import codearea as CA
import hangul_map as H
import patch_josa_hook as J

BASE = 0x06004000
SITE = 0x06005F0C  # 원판: bf 5F16 (T=파티≥2 아님)
POOL = 0x06005F38  # 원판 풀 리터럴 = 「일행」 문자열 주소 0x06005EE0 → 스텁 주소로 바꾼다
POOL_ORIG = 0x06005EE0
RET = 0x06005F1E  # 에필로그(`mov r14,r15`)
STR_AND = 0x06005EE0  # 「일행」 조각
STR_JOSA = 0x06005EE8  # 「은」 조각
CNT = 0x002FF390  # 파티 인원
NAME = 0x002FF3A4  # 대표 이름
CAT = 0x06064EA0  # 문자열 이어 붙이기(r4=버퍼, r5=이을 문자열)
LIT = 0x1C0  # 상수 자리 오프셋(판정 블록이 그 앞에 든다)
assert LIT % 4 == 0


def stub(c_addr):
    a = J.Asm(CA.VICT)
    lit = CA.VICT + LIT
    JSR = lambda n: a._e(0x400B | (n << 8))  # noqa: E731  jsr @Rn
    a.movl_pc(1, lit + 12)
    a.movwl(1, 1)
    a.movi(2, 2)
    a.cmphs(2, 1)  # T = 파티 ≥ 2
    a.bf("solo")
    a.movl_pc(5, lit + 28)
    a.movl_pc(0, lit + 16)
    JSR(0)
    a.mov(8, 4)
    a.movl_pc(5, lit + 32)
    a.bra("go")
    a.nop()
    a.label("solo")
    a.movl_pc(6, lit + 20)
    J._batchim_block(a, lit)  # r1 = 받침 있음 · 못 가리면 `out`
    a.tst(1, 1)
    a.bt("vow")
    a.label("out")
    a.movl_pc(5, lit + 32)
    a.bra("go")
    a.nop()
    a.label("vow")
    a.movl_pc(5, lit + 36)
    a.label("go")
    a.movl_pc(0, lit + 16)
    JSR(0)
    a.mov(8, 4)
    a.movl_pc(0, lit + 40)
    a.jmp(0)
    a.nop()
    code = a.bytes()
    assert len(code) <= LIT, (len(code), LIT)
    code += b"\x00" * (LIT - len(code))
    pool = struct.pack(
        ">IIIIIIIIIII",
        J.SLOT0, J.NBITS, J.TBL, CNT, CAT, NAME, J.DIGIT_BITS, STR_AND, STR_JOSA, c_addr, RET,
    )
    return code + pool


def patch(data):
    out = bytearray(data)
    J.bit_table()
    o = SITE - BASE
    assert out[o : o + 2] == bytes.fromhex("8b03"), out[o : o + 2].hex()
    assert out[POOL - BASE : POOL - BASE + 4] == struct.pack(">I", POOL_ORIG)
    b0 = STR_JOSA - BASE
    end = out.index(0, b0)
    josa = bytes(out[b0:end])
    low = H.load_low()  # 배너·승리 문구는 한 행 내린 판 글리프다
    eun = H.encode_kr("은", low)
    assert josa.startswith(eun), josa.hex()
    neun = H.encode_kr("는", low) + josa[len(eun) :]
    c_at = CA.VICT + LIT + 44
    c_at += -c_at % 4
    blob = stub(c_at)
    blob = blob.ljust(c_at - CA.VICT, b"\x00") + neun + b"\x00"
    assert len(blob) <= CA.VICT_ROOM, (len(blob), CA.VICT_ROOM)
    CA.put(out, BASE, CA.VICT, blob)
    out[POOL - BASE : POOL - BASE + 4] = struct.pack(">I", CA.VICT)
    #   mov.l @(10,PC),r0 (D00A) · jmp @r0 (402B) · nop — 5F0C~5F10
    out[o : o + 6] = bytes.fromhex("d00a402b0009")
    return bytes(out)
