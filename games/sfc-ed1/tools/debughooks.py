"""디버그 창이 쓰는 필드 훅 — 경험치 배율·조우 끄기 (옛 QA 전용 빌드 `qa-debug` 의 훅을 제품으로 옮긴 것, 마스터 11-27).

창 자체(`sysdebug.py`)가 상태 바이트(`$1F51~`)를 바꾸고, 이 훅들이 필드·전투에서 그 값을 읽는다.
상태 WRAM `$1F50~` 은 원판이 안 쓰는 칸이고 전원을 끄면 사라진다. 서명 `$1F5C/D=A5 5A` 가 없으면 훅은 꺼진 것으로 본다.
"""

import common

STATE = 0x1A01  # 항목별 상태 바이트(항목 번호 + $1F51)
MAGIC = 0x1A0C  # 서명 2B(A5 5A) — 전원 켤 때 WRAM 이 무작위라 상태가 살아 있는지 알린다
ITEMCUR = 0x1A02  # 아이템 넣기 — 다음에 넣을 아이템 번호(소지품 창에서 이름을 본다)
TMP = 0x1A14  # 곱셈 임시(2B)
WALL = 0x1A13  # 벽통과(0=꺼짐·1=켜짐) — 걸음 판정(`$00:AFF2` 의 `jsl $B416`) 뒤 방향 `$150E` 를 눌린 방향으로 덮어 지형 막힘·미끄러짐 계산을 무시한다(12-02)
NOENC = 0x1A03  # 조우 끄기(0=꺼짐·1=켜짐) — 접촉형 오브젝트(`$124A,x` 비트7)의 접촉 판정을 건너뛴다



def _asm(code: list[str], org: int, ext: dict[str, int] | None = None) -> bytes:
    """토큰: `AD 19 42`(16진 바이트) · `@lab`(라벨 정의) · `^lab`(상대 분기 목표) · `&lab`(같은 뱅크 16비트) · `%lab`(24비트 롱) · `#name`(ext 값 1바이트)."""
    ext = ext or {}
    # 1패스: 길이
    def toks(t):
        return t.split()

    pos, labels = 0, {}
    for t in code:
        if t.startswith("@"):
            labels[t[1:]] = org + pos
            continue
        for p in toks(t):
            pos += 3 if p.startswith("%") else 2 if p.startswith("&") else 1
    out = bytearray()
    for t in code:
        if t.startswith("@"):
            continue
        for p in toks(t):
            if p.startswith("^"):
                rel = labels[p[1:]] - (org + len(out) + 1)
                assert -128 <= rel < 128, (p, rel)
                out.append(rel & 0xFF)
            elif p.startswith("&"):
                a = labels[p[1:]]
                out += bytes([a & 0xFF, a >> 8 & 0xFF])
            elif p.startswith("%"):
                a = labels[p[1:]] if p[1:] in labels else ext[p[1:]]
                out += bytes([a & 0xFF, a >> 8 & 0xFF, a >> 16 & 0xFF])
            else:
                out.append(int(p, 16))
    return bytes(out)


def _lo(a):
    return f"{a & 0xFF:02X} {a >> 8 & 0xFF:02X}"


# --- 경험치 배율 — 승리 보상 EP($094E, 16비트)를 메시지 출력 직전에 곱한다 -------------------
EP_SITE = 0x01B3B8  # `E2 30 A9 2F`(sep #$30 ; lda #$2F) 4B — 바로 앞 `ldx $0950 / beq / inc $094E` 다음
EP_ORIG = bytes.fromhex("e230a92f")


def ep_code(org: int) -> bytes:
    s = f"{STATE:04X}"  # noqa: F841
    code = [
        f"E2 20 AD {_lo(MAGIC)} C9 A5 D0 ^done AD {_lo(MAGIC + 1)} C9 5A D0 ^done",  # 서명이 없으면(메뉴를 한 번도 안 열었다) 1배
        "C2 20 E2 10",  # rep #$20 ; sep #$10 (원래 이 자리의 상태)
        f"AE {_lo(STATE)}",  # ldx 상태(0·1·2)
        "F0 ^done",
        "AD 4E 09",  # lda $094E
        "@m",
        f"8D {_lo(TMP)}",  # sta tmp
        "0A 90 ^c1 80 ^sat",  # ×2  (넘치면 포화)
        "@c1",
        "0A 90 ^c2 80 ^sat",  # ×4
        "@c2",
        "18",
        f"6D {_lo(TMP)} B0 ^sat",  # ×5
        "0A B0 ^sat",  # ×10
        "CA D0 ^m",  # 다음 배율 단계(×10 한 번 더)
        "80 ^store",
        "@sat",
        "A9 FF FF",
        "@store",
        "8D 4E 09",
        "@done",
        "E2 30 A9 2F 6B",  # 원래 두 명령 + rtl
    ]
    return _asm(code, org)


# --- 조우 끄기 — 접촉 판정(`$02:F41B` 입구 `lda $124A,x / bit #$80`)을 훅해서 켜져 있으면 비트7 없음으로 돌려준다 -------------
CT_SITE = 0x02F420  # `BD 4A 12 89 80`(lda $124A,x ; bit #$80) 5B — 뒤따르는 `bne` 가 Z 로 갈린다
CT_ORIG = bytes.fromhex("bd4a128980")
CT2_SITE = 0x00B02C  # 이동 중 오브젝트에 부딪히는 경로 — `BD 4A 12 29 80`(lda $124A,x ; and #$80), 뒤 `bne` 가 Z 로 갈린다(A 는 안 쓴다)
CT2_ORIG = bytes.fromhex("bd4a122980")


def ct_code(org: int) -> bytes:
    code = [
        f"AD {_lo(MAGIC)} C9 A5 D0 ^off AD {_lo(MAGIC + 1)} C9 5A D0 ^off",  # 서명 없으면 꺼짐
        f"AD {_lo(NOENC)} F0 ^off",
        # 필드 몬스터만(플래그 비트 7·6 — 평소 D8~DB, 발견의 피리가 켜진 동안 새로 생기는 몬스터는 E0~E3(`$11FD` 비트 4·5 → `$00:CD2A` 가 비트 3 을 끄고 5 를 켠다, 11-29 실측)이라 D8 마스크는 피리 몬스터를 놓쳤다. 플레이어 40·이벤트 오브젝트 84 는 비트 6 이 없다) 접촉형이 아닌 것으로 본다. 이벤트·보스 오브젝트(스크립트가 `ora #$84` 등으로 비트7 만 세운 것)는 그대로 둔다(마스터 11-27)
        "BD 4A 12 29 C0 C9 C0 D0 ^off",
        "BD 4A 12 29 38 F0 ^off",  # (마스터 12-02 「기본 몬스터만 막는다」) 이동 비트(3~5: 배회 D8~DB·D1, 피리 E0~E3)가 없는 고정 배치(곶의 동굴 올빼미 C1 등)는 원판대로
        # (마스터 12-01 「이벤트 전투 제외 모든 전투 막는걸로」 — 11-30 의 「고정 배치 몬스터는 전투가 나야 한다」를 대체) 고정 배치(곶의 동굴 올빼미 C1 등)도 위 필터를 통과하면 접촉 전투를 막는다. 이벤트 오브젝트(84)·플레이어(40)는 위에서 걸러져 원판 판정 그대로.
        "A9 00 6B",  # lda #0 → Z=1 : 접촉형이 아닌 것으로 본다
        "@off",
        "BD 4A 12 89 80 6B",  # 원래 두 명령 + rtl
    ]
    return _asm(code, org)


# --- 전투없음 — 필드·던전 몬스터가 아예 안 나온다(마스터 11-27 「ED1·ED2 는 전투없음일 때 필드에 몬스터가 안 나오게」) -------------
# 몬스터 오브젝트는 네 갈래 생성 루틴(`$00:CE41`·`CEB1`·`CEEB`·`CF25`)이 `$00:D023`(놓을 자리 판정, 0 이 나오면 생성)을 거쳐 만들고,
# 매 프레임 핸들러 `$00:DA3B`(맵 0 · 던전은 `DB39` 로 갈린다)가 멀어지면 `$00:DA93` 으로 지운다(`jsl $DF2E`·`$DF13`, 몬스터 수 `$1526` 감소).
#  · 생성 막기 — `D023` 입구에서 켜져 있으면 「자리 없음」(`$D09D`: A=$FF·plp·rts)을 돌려준다.
#  · 이미 있는 것 지우기 — 핸들러 입구에서 켜져 있으면 곧장 지우는 길(`$DA93`)로 간다(다음 프레임에 사라진다).
# 이벤트·보스·NPC 는 이 핸들러·생성 루틴을 안 거친다(실측 — 접촉 훅의 몬스터 플래그 D8~DB 와 같은 부류).
HIDE_SITE = 0x00DA3B  # `08 E2 20 C2 10`(php ; sep #$20 ; rep #$10) 5B — 몬스터 핸들러 입구
HIDE_ORIG = bytes.fromhex("08e220c210")
NOSPAWN_SITE = 0x00D023  # `08 C2 30 A2 00 00`(php ; rep #$30 ; ldx #0) 6B — 놓을 자리 판정 입구
NOSPAWN_ORIG = bytes.fromhex("08c230a20000")


def _sig_on() -> list[str]:
    return [
        f"AD {_lo(MAGIC)} C9 A5 D0 ^off AD {_lo(MAGIC + 1)} C9 5A D0 ^off",
        f"AD {_lo(NOENC)} F0 ^off",
    ]


def hide_code(org: int) -> bytes:
    return _asm(["08 E2 20 C2 10", *_sig_on(), "5C 93 DA 00", "@off", "5C 40 DA 00"], org)


def nospawn_code(org: int) -> bytes:
    return _asm(["08 E2 20", *_sig_on(), "5C 9D D0 00", "@off", "C2 30 A2 00 00", "5C 29 D0 00"], org)


# --- 벽통과 — 플레이어 걸음 판정(`$00:AFC3`)이 `jsl $B416` 으로 지형 막힘 표(`$48~$51`)를 읽어 이동 방향 `$150E` 를 정한다(막힌 쪽이면 0·미끄러짐은 옆 방향). 돌아온 뒤 `$150E` 를 눌린 방향(`$11FC & $0F`)으로 덮으면
# 지형만 무시된다 — NPC·몬스터 충돌(`$150D` 비트0 → `$B006` 쪽)·출입구·이벤트는 원판 그대로. (11-18~11-21 의 시도는 `B416` 이 **끝난 뒤** 막힘 표를 비워 이미 정해진 `$150E` 를 못 바꿨다.)
WALL_SITE = 0x00AFF2  # `22 16 B4 00`(jsl $00:B416) 4B
WALL_ORIG = bytes.fromhex("2216b400")


def wall_code(org: int, rf: int = 0) -> bytes:
    return _asm(
        [
            "22 16 B4 00 08 E2 20",  # 원래 jsl B416 + php ; sep #$20
            f"AD {_lo(MAGIC)} C9 A5 D0 ^off AD {_lo(MAGIC + 1)} C9 5A D0 ^off",
            "22 %RF",  # 새 게임 워프가 남긴 스토리 관문 플래그가 있으면 첫 걸음에 되돌린다(`sysdebug.restore_code`)
            f"AD {_lo(WALL)} F0 ^off",
            "AF 19 42 00 29 0F F0 ^off",  # 하드웨어 패드(`$4219` 방향 비트)에 눌린 방향이 없으면 — 이벤트가 `$11FC` 를 써서 주인공을 걷게 하는 자동 이동 — 덮지 않는다(원판이 벽에 부딪혀 방향을 바꾸며 가는 경로가 그대로 가게, 마스터 12-03)
            "AD FC 11 29 0F 8D 0E 15",  # 눌린 방향 → 이동 방향
            "@off",
            "28 6B",
        ],
        org,
        {"RF": rf},
    )
