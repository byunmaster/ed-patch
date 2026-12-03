"""sfc-ed1 타일·코드 예산 — 「어느 글자 코드의 타일을 덮어써도 되나」의 정본.

글꼴은 부팅 때 시트($18:E02C, 1bpp 8B/타일)의 타일 $000~$17F 384장이 VRAM 워드 $1000 에
올라간다($00:9177~$00:9198 이 $200B 씩 여섯 번 — 평면1 은 $FF 로 미리 채워 2bpp 로 편다).
글자 한 자 = 타일 **t(위) + t+$10(아래)** 이고 코드→t 는 표 `$03:F3EC`(2B×$D0)가 정한다.

⇒ 자리는 셋으로 갈린다. **셋이 같은 웅덩이를 나눠 쓰므로 한 곳에서 정한다**:
  · **지키는 코드** — 우리가 렌더에 쓰는 반각(숫자·부호·영문, `encode.KR_TABLE`)
  · **상주 글리프** — 메뉴 라벨처럼 **정적 타일맵**이 타일 번호로 직접 가리키는 자리(창이 열려 있는 내내 VRAM 에 있어야 한다)
  · **동적 슬롯** — 대사 렌더러 훅이 글자마다 빌려 쓰는 자리(글리프를 VRAM 에 갈아 끼운다)

🔴 슬롯·상주는 **원본 가나의 타일을 빼앗는다** — 안 옮긴 일본어는 그 자리에서 깨진 한글로 보인다
(status 13.7). 그래서 「배치 표가 아직 쓰는 타일」은 빼고 고른다. 라벨을 한글로 다시 구우면
그 타일이 풀리므로, **슬롯은 반드시 「구운 뒤의 롬」으로 다시 재야 한다**(`layout_tiles(out)`).
"""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import text  # noqa: I001
import common
import menus

UPLOADED = 0x180  # VRAM 에 올라가는 시트 타일 수(6청크 × 64)
CHAR_CODES = 0xCF  # $CF = 개행 — 글자 코드는 그 아래


def code_tile(buf: bytes) -> dict[int, int]:
    """글자 코드 → 위 타일 번호(아래는 +$10)."""
    t = common.snes2off(text.TILE_TABLE)
    return {c: buf[t + 2 * c] | ((buf[t + 2 * c + 1] & 3) << 8) for c in range(0xD0)}


def layout_tiles(buf: bytes) -> set[int]:
    """창 배치 표 셋이 **지금** 쓰는 타일 번호 전부(정적 타일맵이라 상주해야 한다)."""
    out: set[int] = set()
    for addr in menus.LAYOUT_TABLES.values():
        base = common.snes2off(addr)
        for wid in range(menus.LAYOUT_COUNT):
            p = (
                buf[base + 3 * wid]
                | (buf[base + 3 * wid + 1] << 8)
                | (buf[base + 3 * wid + 2] << 16)
            )
            try:
                o = common.snes2off(p)
            except ValueError:
                continue
            w, h = buf[o + 2], buf[o + 3]
            if w * h > 4000:  # 표 자신을 가리키는 더미 항목
                continue
            for i in range(w * h):
                out.add((buf[o + 4 + 2 * i] | (buf[o + 5 + 2 * i] << 8)) & 0x3FF)
    return out


def overwritable(rom: bytes, lay: set[int], keep_codes: set[int]) -> list[int]:
    """타일을 덮어써도 되는 글자 코드(오름차순 — 배정은 결정적이어야 한다).

    조건 넷: ① 우리가 쓰는 코드가 아니다 ② 위·아래 타일이 둘 다 업로드 범위 안이다
    ③ 그 타일을 **다른 코드가 같이 쓰지 않는다**(하나만 깨진다) ④ 배치 표가 안 쓴다."""
    tile = code_tile(rom)
    dup = Counter(tile.values())
    out = []
    for c in range(CHAR_CODES):
        if c in keep_codes:
            continue
        t = tile[c]
        if t + 0x10 >= UPLOADED:
            continue
        if dup[t] != 1:
            continue
        if t in lay or t + 0x10 in lay:
            continue
        out.append(c)
    return out


# 🔴 **인게임 슬롯 풀 확장**(12-01 잔상 근본 ②) — 오프닝·엔딩 전용(`crawl_slots`)이던 99코드는 그 코드의 원판 타일을 메뉴 라벨(구워진 창 타일맵)이 써서 인게임에서 못 빌렸다.
# 코드→타일 표(`$03:F3EC`)가 그 코드를 **업로드 범위 밖(타일 ≥ $180) 빈 타일 쌍**으로 가리키게 다시 쓰면 그 코드도 인게임에서 쓴다 — 라벨이 쓰는 옛 타일은 그대로 두고 슬롯만 옮긴다.
# 빈 쌍의 근거: `tools/lua/vram_poll.lua`(VM_POLL=1)로 8장면(새 게임·메뉴·월드맵·던전·크루즈·오프닝·엔딩·전투)에서 BG 타일맵·스프라이트가 **한 번도 안 가리킨** 16B 타일 중
# 위 타일 t 와 아래 t+16 이 둘 다 비고, 오프닝(패턴 베이스 워드 $3000)의 같은 번호도 빈 t. 표본이라 상점 안·일부 마을은 걷기로 닿은 만큼만이다(검사기 BAD 로 잡는다).
# 🔴 12-02: 444($1BC)·445($1BD)는 뺐다 — 요슈아의 눈·거울 효과가 BG1 마스크 맵($3000)에 쓰는 원 테두리 타일($1BC·$1BD, 아래 줄 $1CC·$1CD = +$10)이다.
#    8장면 표본(`vram_poll`)에 이 효과가 없어 「빈 타일」로 보였고, 글리프 슬롯이 덮어 원 대신 네모+글자가 떴다(마스터 12-02, 실화면 proof-1202-mirror).
REMAP_TOP_TILES = [
    401, 416, 441, 442, 443, 446, 770, 771, 774, 775, 778, 779,
    782, 783, 786, 787, 790, 791, 794, 795, 798, 799, 800, 801, 802, 803,
    804, 805, 806, 807, 808, 809, 810, 811, 812, 813, 814, 815, 818, 819,
    822, 823, 868, 869, 870, 871, 884, 885, 886, 887, 888, 889, 890, 891,
    892, 893, 894, 895, 896, 897, 898, 899, 900, 901, 902, 903, 904, 905,
    906, 907, 908, 909, 910, 911, 912, 913, 914, 915, 916, 917, 918, 919,
    920, 921, 922, 923, 924, 925, 926, 927, 928, 929, 930, 931, 932, 933,
    934, 935, 936, 937, 938, 939, 940, 941, 942, 943, 944, 945, 946, 947,
    948, 949, 950, 951, 952, 953, 954, 955, 956, 957, 958, 959, 960, 961,
    962, 963, 964, 965, 966, 967, 968, 969, 970, 971, 972, 973, 974, 975,
    976, 977, 978, 979, 980, 981, 982, 983, 984, 985, 986, 987, 988, 989,
    990, 991, 994, 995, 996, 997, 998, 999, 1000, 1001, 1002, 1003, 1004, 1005,
    1006, 1007,
]


def remap_plan(codes: list[int], lay: set[int]) -> dict[int, int]:
    """코드 → 새 위 타일 번호(아래는 +$10). 쌍끼리 겹치지 않게 앞에서부터 고르고, 창 배치 표가 쓰는 타일은 피한다. 결정적."""
    used: set[int] = set()
    plan: dict[int, int] = {}
    free = [t for t in REMAP_TOP_TILES if t not in lay and t + 0x10 not in lay]
    pos = 0
    for c in codes:
        while pos < len(free):
            t = free[pos]
            pos += 1
            if {t, t + 0x10} & used:
                continue
            plan[c] = t
            used.update((t, t + 0x10))
            break
        else:
            break
    return plan


def vram_word(tile_no: int) -> int:
    """타일 번호 → VRAM 워드 주소($00:91F5 실측: 워드 $1000 + 8×타일)."""
    return 0x1000 + 8 * tile_no


def report(rom: bytes) -> dict:
    import encode

    keep = set(encode.KR_TABLE.values()) | set(encode.LEADS)
    lay = layout_tiles(rom)
    pool = overwritable(rom, lay, keep)
    return {"layout_tiles": len(lay), "pool": len(pool), "pool_codes": pool}


if __name__ == "__main__":
    r = report(common.rom_bytes())
    print(f"배치 표가 쓰는 타일 {r['layout_tiles']} · 덮어써도 되는 코드 {r['pool']}")
    print(" ".join(f"{c:02X}" for c in r["pool_codes"]))
