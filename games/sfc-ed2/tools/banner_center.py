"""지명 배너(세계 지도에서 마을 아이콘에 서면 위쪽에 뜨는 72px 상자) 가운데 맞춤 — 마스터 11-27 「입장배너 중앙정렬이 안 되어 있다」.

배너 그리기 `$C0:EBE8~EC7F`: 지명 표(`$CB:30E9`)의 문자열을 `$7F:D42E` 에 `$20` 까지 복사한 뒤 창(`$C0:7BE7`)을 연다. 원판은 일본어 지명이라 왼쪽에 붙여도 괜찮았고
한글 지명은 짧아서 오른쪽이 텅 빈다. 복사 앞에 4px 빈 칸(`$14`)을 끼워 가운데에 맞춘다(상자 안쪽 72px − 글자 폭)/2 를 4px 단위로 내림.
지명 표는 다른 소비자(`$C0:C0E4` · `$C0:DFDB` · `$C0:EC95` · `$CB:6A10`)도 읽으니 **표는 건드리지 않고** 이 배너의 복사 루프만 바꾼다.
"""
import debug_hooks as dq
import debug_patch as dp

HOOK = 0xC0EC32  # `ldx #0 / ldy #0 / lda [$AC],y / sta $7F:D42E,x / cmp #$20 / beq / iny / inx / bra / inx / lda #0 / sta $7F:D42E,x` (25바이트) — 바로 뒤 `jsl $C0:7BE7`
HOOK_OLD = bytes.fromhex("A200A000B7AC9F2ED47FC920F004C8E880F2E8A9009F2ED47F")
BOX_PX = 72
CNT = 0x7FF8E8  # 임시 칸 수 카운터(세이브 밖 WRAM)
DST = 0x7FD42E


def routine() -> bytes:
    """`jsl` 로 부른다 — A·X·Y 8비트, `$AC`(24비트) = 지명 문자열. 끝 `rtl`."""
    a = dp.Asm()
    a.raw(0xA0, 0x00)  # ldy #0
    a.raw(0xA2, 0x00)  # ldx #0 (글자 폭 px 누적)
    a.label("p1")
    a.raw(0xB7, 0xAC)  # lda [$AC],y
    a.raw(0xC9, 0x20)
    a.br(dp.BEQ, "d1")
    a.raw(0xC9, 0x80)
    a.br(0x90, "single")  # bcc
    a.raw(0xC9, 0x86)
    a.br(0xB0, "single")  # bcs
    a.raw(0x8A, 0x18, 0x69, 12, 0xAA)  # txa / clc / adc #12 / tax — 전각 한 글자(2바이트)
    a.raw(0xC8, 0xC8)  # iny iny
    a.br(dp.BRA, "p1")
    a.label("single")
    a.raw(0x8A, 0x18, 0x69, 8, 0xAA)  # 반각 한 글자
    a.raw(0xC8)
    a.br(dp.BRA, "p1")
    a.label("d1")
    # 빈 칸 수 = (72 − 폭) / 8 (4px 단위로 반 = 앞 여백) — 폭 ≥ 72 면 0
    dq.lda_i(a, 0)
    dq.sta_l(a, CNT)
    a.raw(0xE0, BOX_PX)  # cpx #72
    a.br(0xB0, "cp")  # bcs → 패딩 없음
    a.raw(0x8A, 0x49, 0xFF, 0x18, 0x69, BOX_PX + 1)  # txa / eor #$FF / clc / adc #73 → 72 − 폭
    a.raw(0x4A, 0x4A, 0x4A)  # lsr×3
    dq.sta_l(a, CNT)
    a.label("cp")
    a.raw(0xA2, 0x00)  # ldx #0 (목적지)
    a.label("pl")
    dq.lda_l(a, CNT)
    a.br(dp.BEQ, "go")
    a.raw(0x3A)  # dec a
    dq.sta_l(a, CNT)
    dq.lda_i(a, 0x14)
    a.raw(0x9F, DST & 255, (DST >> 8) & 255, DST >> 16)  # sta long,x
    a.raw(0xE8)
    a.br(dp.BRA, "pl")
    a.label("go")
    a.raw(0xA0, 0x00)  # ldy #0
    a.label("cc")
    a.raw(0xB7, 0xAC)  # lda [$AC],y
    a.raw(0x9F, DST & 255, (DST >> 8) & 255, DST >> 16)
    a.raw(0xC9, 0x20)
    a.br(dp.BEQ, "end")
    # 🔴 전각 한 글자는 **두 바이트**이고 둘째 바이트가 `$20` 일 수 있다(파에토 = `85 20 83 C1 85 0C` — 첫 글자 `85 20`). 바이트 단위로 `$20` 을 찾으면 첫 글자 뒤에서 끊겨
    #    배너에 「파」 만 나왔다(마스터 12-01). 선두 바이트(`$80~$85`)면 둘째 바이트까지 같이 옮긴다 — 폭 재기 루프(`p1`)는 이미 두 바이트씩 넘긴다.
    a.raw(0xC9, 0x80)
    a.br(0x90, "one")  # bcc
    a.raw(0xC9, 0x86)
    a.br(0xB0, "one")  # bcs
    a.raw(0xC8, 0xE8)  # iny inx
    a.raw(0xB7, 0xAC)  # lda [$AC],y — 둘째 바이트
    a.raw(0x9F, DST & 255, (DST >> 8) & 255, DST >> 16)
    a.label("one")
    a.raw(0xC8, 0xE8)  # iny inx
    a.br(dp.BRA, "cc")
    a.label("end")
    a.raw(0xE8)  # inx
    dq.lda_i(a, 0)
    a.raw(0x9F, DST & 255, (DST >> 8) & 255, DST >> 16)
    a.raw(0x6B)  # rtl
    return a.done()


def build(rom, src, writes, far):
    import common

    r = far.put(routine())
    o = common.snes2off(HOOK)
    assert bytes(rom[o : o + len(HOOK_OLD)]) == HOOK_OLD, f"배너 복사 루프 자리가 예상과 다르다: {bytes(rom[o : o + 25]).hex()}"
    new = dp.jsl(r) + bytes([0x80, len(HOOK_OLD) - 4 - 2]) + b"\xea" * (len(HOOK_OLD) - 6)
    rom[o : o + len(HOOK_OLD)] = new
    writes.append((o, o + len(HOOK_OLD)))
