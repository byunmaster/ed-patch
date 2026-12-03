#!/usr/bin/env python3
"""잔상 검사기(`lua/ghost_check.lua`)용 설정을 빌드 manifest 에서 뽑아 Lua 파일로 쓴다.

    python3 games/sfc-ed1/tools/ghost_cfg.py <빌드 칸 폴더> <출력 lua>

롬 안 슬롯 표(`slot_vlo/vhi`) 파일 오프셋 · 글리프 뱅크 · 오너 표·큐 변수 주소 — 전부 manifest·hook.py 상수에서 읽는다(손으로 안 옮긴다).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import hook  # noqa: E402


def lorom(addr: int) -> int:
    bank, a = addr >> 16, addr & 0xFFFF
    return bank * 0x8000 + (a - 0x8000)


def main() -> None:
    slot = Path(sys.argv[1])
    out = Path(sys.argv[2])
    m = json.loads((slot / "manifest.json").read_text(encoding="utf-8"))
    h = m["hook"]
    lab = {k: int(v.replace("$", "").replace(":", ""), 16) for k, v in h["labels_dbg"].items() if k.startswith("slot_")}
    n = h["slots"]
    cfg = {
        "NSLOT": n,
        "NGLYPH": h["glyphs"],
        "OWNER_LO": hook.OWNER_BASE & 0xFFFF,
        "OWNER_HI": (hook.OWNER_BASE + n) & 0xFFFF,
        "V_HEAD": hook.V_HEAD & 0xFFFF,
        "V_TAIL": hook.V_TAIL & 0xFFFF,
        "V_NEXT": hook.V_NEXT & 0xFFFF,
        "V_CTX": hook.V_CTX & 0xFFFF,
        "V_LM": (hook.OWNER_BASE + 3 * n + 116) & 0xFFFF,
        "LIVE": 0xF800,
        "Q_SLOT": hook.Q_SLOT & 0xFFFF,
        "QN": hook.QN,
        "VLO": lorom(lab["slot_vlo"]),
        "VHI": lorom(lab["slot_vhi"]),
        "CODE": lorom(lab["slot_code"]),
        "G1": lorom(hook.GLYPH_BASE),
        "G2": lorom(hook.GLYPH_BASE2),
    }
    out.write_text("return {\n" + "".join(f"  {k} = {v},\n" for k, v in cfg.items()) + "}\n", encoding="utf-8")
    print(out, cfg)


if __name__ == "__main__":
    main()
