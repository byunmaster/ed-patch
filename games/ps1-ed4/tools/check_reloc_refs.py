"""옮긴 UI 표의 코드 참조 검사 — 표를 arena 로 옮길 때 **표 시작 상수만** 고치면 조용히 틀리는 둘(12-03 마법 설명창 실측).

① 파생 기준 상수: 표±k(k = ±0x200 안)를 `lui+addiu` 로 만드는 코드가 있으면 `exetab.DERIVED_REFS` 에 선언돼 있어야 한다(선언 = 옮길 때 같이 고침).
   선언 안 된 파생 상수는 옛(죽은) 자리를 읽는다 — 마법 설명창 「특수마법」 설명이 앞 12글자 없이 떴다.
② 부호 있는 오프셋: 표 근처 코드가 오프셋을 `lhu; sll 16; sra 16; srl 31; addu; sra 1; sll 1`(부호 있는 16비트 ÷2×2)로 읽으면 새 표의 모든 오프셋이
   0x7FFF 이하여야 한다 — 뺀 단위가 더 멀리 놓이면 음수가 돼 쓰레기를 읽는다(줄 12·14 가 「홍북」·흰 칸). `uitext.SIGNED_OFF` 가 그 표를 골라 가까이 놓는다.
아이템 구조체(0xA38 — 스택 복사 구조체)는 `halfwidth.ITEM_*` 가 따로 맡아 제외한다.

    python3 tools/check_reloc_refs.py
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common
import exetab
import hangul
import textenc
import uitext
from capstone import CS_ARCH_MIPS, CS_MODE_LITTLE_ENDIAN, CS_MODE_MIPS32, Cs

SPAN = 0x200
WINDOW = 40  # `lui` 뒤 명령 수


def main():
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
    j = bytes(common.read_file(common.EXE_PATH, common.orig_bin()))
    x = bytearray(j)
    uitext.apply(x, hangul.load())
    x = bytes(x)
    H, T = common.EXE_HDR, common.EXE_TADDR
    cm = textenc.charmap()
    tables = {t["table"]: t for t in exetab.scan_tables(j, cm)}
    bad, n_ok = [], 0
    for old, new in sorted(uitext.RELOC.items()):
        if old == uitext.ITEM_TBL or old not in tables:
            continue
        n = tables[old]["n"]
        ram_old = old - H + T
        declared = set(exetab.DERIVED_REFS.get(ram_old, ()))
        for k in range(-0x100, 2 * n + 0x40, 2):  # 표 바로 앞(0x100)부터 u16 배열 끝+0x40 까지 — 더 먼 상수는 남의 자료일 가능성이 커 우연 일치가 많다
            if k == 0 or k in declared:
                continue
            for r in exetab.find_base_refs(j, ram_old + k):
                if r["use"] - r["lui"] > 2:  # `lui` 바로 뒤 `addiu` 만 — 같은 레지스터를 이어 쓰는 합산(`lui`+`addiu`+`addiu`)은 우연 일치
                    continue
                bad.append(f"표 0x{old:X} 파생 기준 상수(표{k:+#x}) 미선언 — 코드 0x{T + 4 * r['lui'] - H:08X}: 옛 자리를 읽는다")
        # 옛 표±k 상수가 새 코드에 남았나(선언한 것은 옮겨졌어야 한다)
        for k in declared | {0}:
            left = exetab.find_base_refs(x, ram_old + k)
            if left:
                bad.append(f"표 0x{old:X} 옛 기준 상수(표{k:+#x}) 가 새 롬 코드에 남았다 {[hex(T + 4 * r['use'] - H) for r in left[:3]]}")
        ents = struct.unpack_from(f"<{n}H", x, new)
        signed_sites = []
        for r in exetab.find_base_refs(j, ram_old):
            a = 4 * r["lui"]
            ins = list(md.disasm(j[a : a + 4 * WINDOW], T + a - H))
            if any(i.mnemonic == "sra" and i.op_str.endswith("0x10") for i in ins) and any(
                i.mnemonic == "srl" and i.op_str.endswith("0x1f") for i in ins
            ):
                signed_sites.append(T + a - H)
        if signed_sites and max(ents) > 0x7FFF:
            bad.append(f"표 0x{old:X}: 부호 있는 오프셋 읽기 {[hex(s) for s in signed_sites[:3]]} 인데 최대 오프셋 0x{max(ents):X} > 0x7FFF")
        n_ok += 1
    # ③ 수 그리기 연산 0xEEEE — 값(두 워드: 하위·상위)이 원판과 같은 순서로 따라왔나. 단위를 연산 앞에서 끊으면 재배치 때 둘 사이에 빈 칸이 끼어 값이 상위로 밀린다(12-03 의뢰 118 「983040세부터」)
    wj = struct.unpack(f"<{len(j) // 2}H", j)
    wx = struct.unpack(f"<{len(x) // 2}H", x)
    ops_j = [(wj[i + 1], wj[i + 2]) for i in range(len(wj) - 2) if wj[i] == 0xEEEE]
    ops_x = [(wx[i + 1], wx[i + 2]) for i in range(len(wx) - 2) if wx[i] == 0xEEEE]
    for v in ops_x:
        if v[0] == 0 and v[1] != 0:
            bad.append(f"수 그리기 연산 0xEEEE 값이 상위 워드로 밀렸다 {v} — 연산과 값 사이에 빈 칸")
    if sorted(ops_j) != sorted(ops_x):
        bad.append(f"수 그리기 연산 값 목록이 원판과 다르다 — 원판 {sorted(ops_j)} · 지금 {sorted(ops_x)}")
    for b in bad:
        print("🔴", b)
    print(f"옮긴 표 {n_ok} · 어긋남 {len(bad)} (파생 선언 {dict((hex(k), v) for k, v in exetab.DERIVED_REFS.items())})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
