"""sfc-ed2 디버그 훅 부품 — 디버그 메뉴(`debug_menu.py`)가 쓰는 WRAM 표지와 두 훅(조우 · 벽) 스텁.

옛 QA 디버그(마스터 11-18 `ED_DEBUG_QA=1` · 꼬리표 qa-debug — 필드 주메뉴 B 를 연 채 L/R+버튼 핫키)는 마스터 11-27 「이제 제품판으로 디버그」로 걷었다. 핫키 입구 · 동작 번호 · 아이템 번호 고르기 · 최강 장비 순환은 새 메뉴가 못 대신해 없어졌다(보고서 목록).

RAM(세이브 밖 WRAM `$7F:F800~`, 지도를 갈아타도 유지): `+1` 조우 끄기(=A5) · `+3` 벽 뚫기(=A5).
"""

import debug_patch as dp

# QA 표지는 지도를 갈아타도 살아남게 WRAM 윗부분(`$7F:F800~`, 세이브 범위 밖)에 둔다.
HI = 0x7FF800
ENC, WALL = HI + 1, HI + 3
MAGIC = 0xA5
BCC = 0x90

ENC_HOOK = 0xC19CE4  # `lda $11BF / and #$02 / beq` — 몬스터 접촉 전투 판정
ENC_HOOK_OLD = bytes.fromhex("ADBF1129" "02F004")
WALL_HOOK = 0xC04A57  # `stz $1A31 / tsb $1A31` — 이동 방향 판정(`$C0:4A3C`)이 만든 「갈 수 있는 방향」(A)을 `$1A31` 에 넣는 곳
WALL_HOOK_OLD = bytes.fromhex("9C311A" "0C311A")

def lda_i(a, v):
    a.raw(0xA9, v)


def sta(a, x):
    a.raw(0x8D, x & 255, x >> 8)


def lda(a, x):
    a.raw(0xAD, x & 255, x >> 8)


def lda_l(a, x):
    a.raw(0xAF, x & 255, (x >> 8) & 255, x >> 16)


def sta_l(a, x):
    a.raw(0x8F, x & 255, (x >> 8) & 255, x >> 16)


def stz_l(a, x):
    a.raw(0xA9, 0x00)  # lda #0 (A 가 망가진다 — 호출 자리는 A 를 더 안 쓴다)
    sta_l(a, x)


# 몬스터 심볼 숨김(마스터 11-27 ED1·ED2 방침 「전투없음이면 필드에 몬스터가 안 나온다」).
# 액터 표 `$038C+12n`(n=0 주인공, `+5` 비트7 = 접촉 전투 몬스터) ↔ OAM 섀도 — 위 절반 `$070B+8n` · 아래 절반 `$080B+8n`(각각 두 항목 = +0·+4).
# 켜져 있으면 그 스프라이트의 속성 우선순위(비트4~5)를 0 으로 눌러 지형(BG) 아래로 숨기고(스크롤 보정은 그대로 따라온다), 끄면 저장해 둔 우선순위를 되돌린다.
# 저장·표지는 세이브 밖 WRAM: 속성 4바이트 `$7F:F900+12n` · 표지 `$7F:FA40+12n` · 지도 번호 `$7F:F8DF`(지도가 바뀌면 표지를 지운다).
HIDE_FORCE_ADDR = [0]  # 디버그 창이 열린 동안 몬스터 심볼을 켬 표지와 상관없이 가린다(창 글자를 가리지 않게, 마스터 11-28)
HIDE_ADDR = [0]  # 빌드가 hide_sub 를 놓은 뒤 주소를 넣는다(조우 스텁이 `jsl` 로 부른다)
SHADOW, HFLAG, HMAP = 0x7FF900, 0x7FFA40, 0x7FF8DF
HANY = 0x7FF8DE  # (프레임 카운터 `$002D` 로 프레임당 한 번만 훑게 해 봤으나 같은 프레임 뒤쪽 몬스터가 안 가려져 되돌림 — 11-28 시험)  # 숨긴 몬스터가 하나라도 있나(1) — 없고 전투없음도 꺼져 있으면 hide_sub 는 액터 표를 훑지 않고 바로 돌아간다(11-28 몬스터 이동 이분법: 훑는 비용이 접촉 판정마다 쌓여 프레임이 밀리고 몬스터가 한 번에 여러 칸 움직였다)
ACT_END = 0x0180
OAM_ATTR = (0x070E, 0x0712, 0x080E, 0x0812)  # 항목 = x·y·타일·속성 4바이트 → 속성은 +3. 위 절반 `$070B+8n`(두 항목) · 아래 절반 `$080B+8n`


def _lx(a, op, base):
    a.raw(op, base & 255, (base >> 8) & 255, base >> 16)


def hide_sub(force: bool = False) -> bytes:
    """`jsl` 로 부르는 하위 루틴(끝 `rtl`) — 들어올 때·나갈 때 A·X·Y 8비트."""
    a = dp.Asm()
    a.raw(0xC2, 0x10)  # rep #$10
    a.raw(0xE2, 0x20)  # sep #$20
    lda_l(a, HMAP)
    a.raw(0xCD, 0x00, 0x01)  # cmp $0100
    a.br(dp.BEQ, "same")
    lda(a, 0x0100)
    sta_l(a, HMAP)
    a.raw(0xA2, 0x00, 0x00)  # ldx #0
    lda_i(a, 0)
    a.label("c1")
    _lx(a, 0x9F, HFLAG)  # sta long,x
    a.raw(0xE8)  # inx
    a.raw(0xE0, ACT_END & 255, ACT_END >> 8)
    a.br(dp.BNE, "c1")
    a.label("same")
    if not force:
        lda_l(a, ENC)
        a.raw(dp.CMP, MAGIC)
        a.br(dp.BEQ, "go")
        lda_l(a, HANY)
        a.br(dp.BNE, "go")
        a.raw(0xE2, 0x30)  # sep #$30
        a.raw(0x6B)  # rtl — 할 일이 없다(몬스터를 가리지도, 돌려놓을 것도 없다)
        a.label("go")

    a.raw(0xA2, 0x0C, 0x00)  # ldx #12 (n=1)
    a.raw(0xA0, 0x08, 0x00)  # ldy #8
    a.label("loop")
    a.raw(0xBD, 0x91, 0x03)  # lda $0391,x
    a.raw(dp.AND, 0x80)
    a.br(dp.BNE, "mon")
    a.brl("next")
    a.label("mon")
    if force:
        a.brl("on")
    lda_l(a, ENC)
    a.raw(dp.CMP, MAGIC)
    a.br(dp.BEQ, "on")
    a.brl("rest")
    a.label("on")
    lda_i(a, 1)
    sta_l(a, HANY)  # 숨긴 몬스터가 있다
    _lx(a, 0xBF, HFLAG)  # lda long,x
    a.br(dp.BNE, "force")
    for i, ad in enumerate(OAM_ATTR):
        a.raw(0xB9, ad & 255, ad >> 8)  # lda ad,y
        _lx(a, 0x9F, SHADOW + i)  # sta long,x
    lda_i(a, 1)
    _lx(a, 0x9F, HFLAG)
    a.label("force")
    for ad in OAM_ATTR:
        a.raw(0xB9, ad & 255, ad >> 8)  # lda ad,y
        a.raw(dp.AND, 0xCF)
        a.raw(0x99, ad & 255, ad >> 8)  # sta ad,y
    lda_i(a, 0xF0)  # y 를 화면 밖으로 — 우선순위만 눌러서는 지형이 비는 곳·메뉴 창 위에 몬스터가 비친다(마스터 11-28)
    for ad in OAM_ATTR:
        a.raw(0x99, (ad - 2) & 255, (ad - 2) >> 8)  # sta (속성 −2 = y),y
    a.brl("next")
    a.label("rest")
    _lx(a, 0xBF, HFLAG)
    a.br(dp.BNE, "do_rest")
    a.brl("next")
    a.label("do_rest")
    for i, ad in enumerate(OAM_ATTR):
        a.raw(0xB9, ad & 255, ad >> 8)  # lda ad,y
        a.raw(dp.AND, 0xCF)
        a.raw(0x48)  # pha
        _lx(a, 0xBF, SHADOW + i)  # lda long,x
        a.raw(dp.AND, 0x30)
        a.raw(0x03, 0x01)  # ora $01,s
        a.raw(0x99, ad & 255, ad >> 8)  # sta ad,y
        a.raw(0x68)  # pla
    lda_i(a, 0)
    _lx(a, 0x9F, HFLAG)
    a.label("next")
    a.raw(0xC2, 0x20)  # rep #$20
    a.raw(0x8A, 0x18, 0x69, 12, 0x00, 0xAA)  # txa / clc / adc #12 / tax
    a.raw(0x98, 0x18, 0x69, 8, 0x00, 0xA8)  # tya / clc / adc #8 / tay
    a.raw(0xE2, 0x20)  # sep #$20
    a.raw(0xE0, ACT_END & 255, ACT_END >> 8)  # cpx #$0180
    a.br(dp.BEQ, "fin")
    a.brl("loop")
    a.label("fin")
    if not force:
        lda_l(a, ENC)
        a.raw(dp.CMP, MAGIC)
        a.br(dp.BEQ, "keep")
        stz_l(a, HANY)  # 전투없음이 꺼져 있고 이번 훑기로 다 돌려놨다
        a.label("keep")
    a.raw(0xE2, 0x30)  # sep #$30
    a.raw(0x6B)  # rtl
    return a.done()


def enc_stub() -> bytes:
    """`$C1:9CE4` 를 대신한다(`jml`) — 켜져 있으면 접촉 비트를 지우고 「전투 없음」(A=0)으로 끝낸다. 나머지는 원문과 같다."""
    a = dp.Asm()
    lda_l(a, ENC)
    a.raw(dp.CMP, MAGIC)
    a.br(dp.BNE, "norm")
    lda(a, 0x11BF)  # 접촉 비트가 없으면 아무것도 건드리지 않는다(원문과 같다)
    a.raw(dp.AND, 0x03)
    a.br(dp.BEQ, "none")
    a.raw(dp.STZ, 0xBF, 0x11)  # stz $11BF
    # 🔴 접촉 코드(`$C0:45B8`·`45D9`·`460C`·`7A65`·`7AA7`)는 `$11BF` 와 함께 `$0132` 비트1·2 도 세운다 — 원문은 전투 쪽(`$C1:2FF7 stz $0132`)이 지운다.
    #    전투를 건너뛰면 이 표지가 영원히 남아 필드 스크롤·타일 스트리밍이 어긋났다(마스터 11-30 「전투없음 켜고 몬스터 접촉하면 맵이 깨진다」 — 접촉 뒤 `$0132`=02 가 그대로 남고 타일맵 이음새·제목 HUD 가 섞였다).
    lda(a, 0x0132)
    a.raw(dp.AND, 0xF9)
    sta(a, 0x0132)
    a.label("none")
    lda_i(a, 0)
    a.raw(0x28, 0x6B)  # plp / rtl
    a.label("norm")
    lda(a, 0x11BF)
    a.raw(dp.AND, 0x02)
    a.br(dp.BEQ, "out")
    a.raw(0x4A)  # lsr a
    a.raw(dp.STZ, 0xBF, 0x11)
    a.label("out")
    a.raw(0x28, 0x6B)
    return a.done()


OAM_HOOK = 0xC01037  # NMI 의 OAM 올리기(DMA) 루틴 머리 `sep #$20 / rep #$10` — 프레임마다 한 번, 올리기 직전에 몬스터를 가리거나 되돌린다(접촉 판정마다 훑던 것을 대체 — 11-28)
OAM_HOOK_OLD = bytes.fromhex("E220C210")


def oam_stub() -> bytes:
    """`$C0:1037` 머리 4바이트(`sep #$20 / rep #$10`)를 대신하는 `jsl` 대상 — 몬스터 숨김 훑기 한 번 + 원래 두 명령 + `rtl`."""
    a = dp.Asm()
    a.raw(0x22, HIDE_ADDR[0] & 255, (HIDE_ADDR[0] >> 8) & 255, HIDE_ADDR[0] >> 16)  # jsl hide_sub
    a.raw(0xE2, 0x20)  # sep #$20
    a.raw(0xC2, 0x10)  # rep #$10
    a.raw(0x6B)  # rtl
    return a.done()


ENC2_HOOK = 0xC19CF4  # `lda $11BF / and #$03 / beq` — 필드·세계 지도 접촉 판정(`$C1:9CF1`, 세계 지도 처리기 `$CA:5DB2`·`$CA:6F41` 이 부른다)
ENC2_HOOK_OLD = bytes.fromhex("ADBF1129" "03F006")
ENC2_STAY = 0xC19CFB  # 접촉이 있다 — `stz $11BF / lda $11C0`
ENC2_OUT = 0xC19D01  # 접촉 없음 — `plp / rtl`


def enc2_stub() -> bytes:
    """`$C1:9CF4` 를 대신한다(`jml`) — 켜져 있으면 접촉 비트 0·1 을 지운다. 이 루틴(`$C1:9CF1`)을 부르는 건 세계 지도 처리기 둘(`$CA:5DB2`·`$CA:6F41`)뿐이고, 그 접촉은 전부 몬스터 심볼 전투(A=`$11C0`=전투 군 번호 → `$11AB` → `$C1:2663`)다 — 비트 0 으로 들어온다(`$C0:45D7`). 이벤트 전투는 `$C1:2663` 직접 호출이라 안 건드린다.
    세계 지도는 `$C1:9CE1` 이 아니라 이 루틴으로 접촉을 판정한다(11-27 실기: 켠 채 세계 지도 슬라임에 닿으면 전투가 났다)."""
    a = dp.Asm()
    lda_l(a, ENC)
    a.raw(dp.CMP, MAGIC)
    a.br(dp.BNE, "norm")
    lda(a, 0x11BF)
    a.raw(dp.AND, 0x03)
    a.br(dp.BEQ, "norm")  # 접촉이 없으면 건드리지 않는다
    lda(a, 0x11BF)
    a.raw(dp.AND, 0xFC)
    sta(a, 0x11BF)
    lda(a, 0x0132)  # 접촉 코드가 함께 세운 `$0132` 비트1·2 — 전투를 건너뛰니 우리가 지운다(위 enc_stub 주석)
    a.raw(dp.AND, 0xF9)
    sta(a, 0x0132)
    a.label("norm")
    lda(a, 0x11BF)
    a.raw(dp.AND, 0x03)
    a.br(dp.BEQ, "skip")
    a.raw(0x5C, ENC2_STAY & 255, (ENC2_STAY >> 8) & 255, ENC2_STAY >> 16)
    a.label("skip")
    a.raw(0x5C, ENC2_OUT & 255, (ENC2_OUT >> 8) & 255, ENC2_OUT >> 16)
    return a.done()


def wall_stub() -> bytes:
    """`$C0:4A57` 를 대신한다(`jsl`) — 방향 판정 결과 A(갈 수 있는 방향, `$0133` 과 같은 비트: ↑8 ↓4 ←2 →1)를 `$1A31` 에 넣는다.
    켜져 있으면(필드·세계 지도 — 세계 지도는 `$0100`=0 이라 11-27 까지 빠져 산이 안 뚫렸다) A 대신 눌린 방향(`$0133`&0F)을 넣되, 맵 가장자리로 향하는 비트는 뺀다(`$C0:4691` 과 같은 가장자리 식 — 밖으로 나가면 화면이 깨진다)."""
    a = dp.Asm()
    a.raw(0x48)  # pha (원래 A)
    lda_l(a, WALL)
    a.raw(dp.CMP, MAGIC)
    a.br(dp.BNE, "orig")
    a.raw(0x98)  # tya — Y = 액터 번호×12 (`$038C,y`). 주인공(0)만 덮는다: 몬스터·NPC 도 이 판정을 지나므로, 모두 눌린 방향으로 덮으면 몬스터가 주인공 입력대로 빨리 움직인다(마스터 11-28)
    a.br(dp.BNE, "orig")
    a.raw(0xAF, 0x19, 0x42, 0x00, 0x29, 0x0F)  # lda $004219 / and #$0F — 하드웨어 패드에 눌린 방향이 없으면(이벤트가 `$0133` 을 써서 주인공을 걷게 하는 자동 이동) 덮지 않는다(원판 경로 그대로, 마스터 12-03)
    a.br(dp.BEQ, "orig")
    lda(a, 0x0133)
    a.raw(dp.AND, 0x0F, 0x48)  # and #$0F / pha (눌린 방향)
    a.raw(0xC2, 0x20)  # rep #$20
    a.raw(0xB9, 0x8C, 0x03)  # lda $038C,y (x)
    a.br(dp.BNE, "nl")
    a.raw(0xE2, 0x20, 0xA3, 0x01, 0x29, 0xFD, 0x83, 0x01, 0xC2, 0x20)  # sep / lda 1,s / and #$FD / sta 1,s / rep
    a.label("nl")
    a.raw(0xAD, 0x08, 0x1A, 0x29, 0xFF, 0x00, 0xD0, 0x03, 0xA9, 0x00, 0x01, 0x0A, 0x3A, 0x3A)  # lda $1A08 / and #$FF / bne +3 / lda #$100(세계 지도 폭 256 은 바이트로 0) / asl / dec / dec
    a.raw(0xD9, 0x8C, 0x03)  # cmp $038C,y
    a.br(dp.BNE, "nr")
    a.raw(0xE2, 0x20, 0xA3, 0x01, 0x29, 0xFE, 0x83, 0x01, 0xC2, 0x20)  # 오른쪽 가장자리 → →(01) 뺌
    a.label("nr")
    a.raw(0xB9, 0x8E, 0x03)  # lda $038E,y (y)
    a.br(dp.BNE, "nu")
    a.raw(0xE2, 0x20, 0xA3, 0x01, 0x29, 0xF7, 0x83, 0x01, 0xC2, 0x20)  # 위 가장자리 → ↑(08) 뺌
    a.label("nu")
    a.raw(0xAD, 0x09, 0x1A, 0x29, 0xFF, 0x00, 0xD0, 0x03, 0xA9, 0x00, 0x01, 0x0A, 0x3A, 0x3A)
    a.raw(0xD9, 0x8E, 0x03)  # cmp $038E,y
    a.br(dp.BNE, "nd")
    a.raw(0xE2, 0x20, 0xA3, 0x01, 0x29, 0xFB, 0x83, 0x01, 0xC2, 0x20)  # 아래 가장자리 → ↓(04) 뺌
    a.label("nd")
    a.raw(0xE2, 0x20)  # sep #$20
    a.raw(0x68)  # pla (방향)
    a.raw(0x83, 0x01)  # sta 1,s (원래 A 자리에 덮는다)
    a.label("orig")
    a.raw(0x68)  # pla
    a.raw(dp.STZ, 0x31, 0x1A)  # stz $1A31
    a.raw(0x0C, 0x31, 0x1A)  # tsb $1A31
    a.raw(0x6B)
    return a.done()
