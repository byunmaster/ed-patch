"""필드 전투에서 영웅이 마법을 쓰게 몰아 전투 연출·문구를 찍는다(시험 전용, 제품 롬 불변 — 캡처에 「디버그 조작」 표기).

   python3 tools/battle_spell_drive.py <cue> <card.mcr(세이브 03 꼴: 울트 외곽)> <슬롯 내림 1> <출력폴더> [턴 수] (환경 ENEMY_HP=적 HP · EXP=경험 덮어쓰기 · MODE=attack 이면 마법 대신 「공격」)

🔑 MP 칸: 영웅 유닛 레코드 `0x801FF882`(HP)·`0x801FF884`(MP) — 파티 구조체는 전투 중 안 센다.
🔑 길(11-27 조사): 전투도 **필드 엔진 위**라 영웅·적이 필드 개체다 — 영웅 `0x800924E6`, 적 = 뒤따르는 개체(76B 간격, 앞 두 u16 = 타일 x·y, 전투 진입 직후 개체 1~3).
   적 개체 좌표를 영웅 곁(y+1)으로 써 넣으면 **영웅이 적에게 못 붙는 병목이 풀리고**, 마법 대상 선택이 열린다(공격은 맞붙어야 열리는데 마법은 사거리 안이면 된다).
   턴 입력: ○(명령창) → ↓(마법) → ○(목록) → ○(첫 마법) → ○(대상) → ○(「마법을 사용합니다. 괜찮습니까?」 예) → 연출. 매 턴 개체 좌표를 다시 써 준다(적이 움직인다).
   이 도구는 연출 프레임을 `m/` 에 찍는다 — 피해 숫자·몬스터 행동 문구가 어느 프레임에 뜨는지는 사진을 보고 고른다.
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dialog_harness  # noqa: F401  (drc 끄기 — 맨 먼저)
import replay

P = 0x800924E6
HERO_HP = 0x801FF882  # 영웅 유닛 레코드 HP(u16), 바로 뒤 MP(u16 0x801FF884) — 11-27 마법 전후 차분(MP 19→15)으로 찾았다
STRIDE = 0x4C


def units(e):
    blk = e.peek(0x801FF800, 0x800)
    return [
        o
        for o in range(0, 0x7C0, 2)
        if struct.unpack_from("<H", blk, o)[0] == 0xC000
        and struct.unpack_from("<H", blk, o + 2)[0] in range(1, 9)
    ]


def main():
    cue, card, slot, out = sys.argv[1:5]
    turns = int(sys.argv[5]) if len(sys.argv) > 5 else 5
    os.makedirs(out + "/m", exist_ok=True)
    import shutil

    shutil.copy(card, out + "/card.mcr")
    e = replay.boot(cue, out + "/card.mcr", int(slot))
    seq = ["right"] * 3 + ["down"] * 3 + ["right"] * 3 + ["up"] * 3
    for i in range(13):
        e.press(seq[i % 12], 45, 4)
    if os.environ.get("SPEED"):  # 디버그 고속 이동 켬(ctl+30 = 0x8005D5B6) — 접근 걸음부터 켠 채 전투 진입 회귀 확인용
        e.poke(0x8005D5B6, b"\x01")
    for _ in range(14):
        e.press("down", 100 if not os.environ.get("SPEED") else 50, 4)
        e.run(120)
        if units(e):
            break
    else:
        raise SystemExit("전투를 못 찾았다")
    e.run(300)

    def ent(i):
        return struct.unpack("<3h", e.peek(P + STRIDE * i, 6))

    if os.environ.get("EXP"):  # 무술·마술 경험 덮어쓰기(레벨업 문턱 직전 값이면 승리 때 레벨업)
        e.poke(0x8007BA44, struct.pack("<H", int(os.environ["EXP"])))
        e.poke(0x8007BA48, struct.pack("<H", int(os.environ["EXP"])))
    k = 0
    for turn in range(turns):
        e.poke(
            HERO_HP, struct.pack("<2H", 999, 99)
        )  # 영웅 유닛 레코드의 HP·MP(전투 중 이 칸이 센다 — 파티 구조체 아님)
        if os.environ.get("ENEMY_HP"):  # 적 HP 를 낮춰 한 방에 죽게(승리·경험·보상 문구까지 가려면)
            for o in units(e):
                if struct.unpack("<H", e.peek(0x801FF800 + o + 10, 2))[
                    0
                ]:  # 이미 죽은 적은 살리지 않는다
                    e.poke(0x801FF800 + o + 10, struct.pack("<H", int(os.environ["ENEMY_HP"])))
        hx, hy, hz = ent(0)
        e.poke(
            P + STRIDE * (1 + turn % 3), struct.pack("<3h", hx, hy + 1, hz)
        )  # 턴마다 다음 적을 영웅 곁으로
        e.run(20)
        steps = (
            (("circle", 40), ("circle", 60), ("circle", 60), ("circle", 60))
            if os.environ.get("MODE") == "attack"
            else (
                ("circle", 40),
                ("down", 15),
                ("circle", 60),
                ("circle", 60),
                ("circle", 60),
                ("circle", 60),
            )
        )
        for step in steps:
            e.press(step[0], 6, step[1])
        for _ in range(40):
            e.run(15)
            e.shot(f"{out}/m/{k:03d}.png")
            k += 1
        print("턴", turn, [ent(i) for i in range(4)], flush=True)


if __name__ == "__main__":
    main()
