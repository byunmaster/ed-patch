"""BOOK33·34 「순례자 명부」 본문 쪽 — **그림으로 그려 둔 이름·날짜**를 한국어로 다시 그린다(마스터 12-02 「책33,34 번역안됨」).

    python3 games/ss-ed3/tools/book_names.py --preview <출력폴더>     # 원판 | 한글 나란히 PNG(굽지 않는다)

🔴 이 책의 본문은 문자열이 아니다. 파일 안에 **104×160 8bpp 쪽 그림 셋**(`BE16 W · BE16 H · 픽셀`, 값 0 = 투명)이 있고, 쪽 배경(종이)은 BOOKDAT 가 깐다.
   쪽마다 줄 넷 — 날짜표(`△月□日` — 기호는 그대로 두고 月·日 만 월·일) + 일본 손글씨 이름(가타카나). 셋째 쪽은 맨 위 줄이 `△月×日 ロ グ` 큰 글씨.
   ⇒ 이름·月日 자리만 지우고 한글을 같은 칸에 다시 그린다(헤더 W·H 불변, 오프셋 불변).
이름은 정본(`shared/canon/nouns/ed3.json`)·마스터 판정: ネード=네드 · テルノ=테르노 · チアナ=치아나 · スコル=스콜 · キリー=키리(대사 정본). トル·リネ·マーヤ·ログ 는 **후보**(관리자에게 올림).
"""

import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

FONT = os.path.join(C.GAME_DIR, "assets", "fonts", "NanumMyeongjo-KSC.ttf")
BDF7 = os.path.join(C.REPO_ROOT if hasattr(C, "REPO_ROOT") else os.path.join(C.GAME_DIR, "..", ".."), "shared", "fonts", "Galmuri7.bdf")
#   (팔레트 오프셋, 그림 헤더 오프셋) — BOOK33·34 (BOOK36 은 −0x96 씩)
PAGES = ((0xEA4, 0x10A4), (0x51A8, 0x53A8), (0x94AC, 0x96AC))
#   쪽별 줄 목록 — (이름 글자, 이름 띠 y0..y1) · 날짜 띠는 같은 줄 아래쪽. 이름 x 54.., 月 x 17..24, 日 x 38..45
NAMES = (
    (("네드", 3, 17), ("테르노", 42, 56), ("치아나", 78, 92), ("스콜", 118, 131)),
    (("키리", 4, 18), ("토르", 42, 56), ("리네", 79, 93), ("마야", 118, 132)),
    (("로그", 2, 17),),
)
MONTH_X, DAY_X = (17, 24), (38, 45)
NAME_X0, NAME_X1 = 54, 103


BDFS = {}


def _bdf(ch, size=7):
    """Galmuri BDF 글리프 → (폭, 높이, 가로 오프셋, 아래 오프셋, 행 비트들)."""
    if size not in BDFS:
        path = os.path.join(os.path.dirname(BDF7), f"Galmuri{size}.bdf")
        BDFS[size] = open(path, encoding="latin1").read()
    t = BDFS[size]
    m = re.search(r"ENCODING %d\n.*?BBX (\d+) (\d+) (-?\d+) (-?\d+)\nBITMAP\n(.*?)ENDCHAR" % ord(ch), t, re.S)
    if not m:
        raise SystemExit(f"Galmuri{size} 에 글자 없음: {ch!r}")
    w, h, xo, yo = (int(x) for x in m.groups()[:4])
    dw = int(re.search(r"ENCODING %d\n.*?DWIDTH (\d+)" % ord(ch), t, re.S).group(1))
    rows = [int(r, 16) for r in m.group(5).split()]
    nb = len(m.group(5).split()[0]) * 4
    return w, h, xo, yo, rows, dw, nb


def _stamp(px, W, x, y, ch, size, ink, bold=False, slant=0):
    """`slant` = 기울임 — 윗 행일수록 오른쪽으로 `(아래서 센 행) // slant` 칸(0 = 안 기울임)."""
    w, h, xo, yo, rows, dw, nb = _bdf(ch, size)
    for yy, r in enumerate(rows):
        sh = max(0, (h + yo - 1 - yy) // slant) if slant else 0
        for xx in range(w):
            if r & (1 << (nb - 1 - xx)):
                for dx in ((sh, sh + 1) if bold else (sh,)):
                    q = (y + yy) * W + x + xo + xx + dx
                    if 0 <= q < len(px) and 0 <= x + xo + xx + dx < W:
                        px[q] = ink
    return dw


def page(b, k, base=0):
    pal_at, img = PAGES[k]
    pal_at -= base
    img -= base
    w, h = struct.unpack_from(">HH", b, img)
    assert (w, h) == (104, 160), (w, h)
    return img, bytearray(b[img + 4 : img + 4 + w * h]), pal_at


def palette(b, pal_at):
    out = []
    for j in range(32):
        v = struct.unpack_from(">H", b, pal_at + 2 * j)[0]
        out.append(((v & 31) * 8, ((v >> 5) & 31) * 8, ((v >> 10) & 31) * 8))
    return out


def _ramp(px, pal, w, y0, y1):
    """이름 띠에서 쓰는 색인을 어두운 순(잉크 진한 순)으로."""
    used = {px[y * w + x] for y in range(y0, y1 + 1) for x in range(NAME_X0, w) if px[y * w + x]}
    return sorted(used, key=lambda i: sum(pal[i]))


def draw_name(px, w, pal, text, y0, y1, hand=False):
    """이름 띠를 지우고 Galmuri14(14px 또렷한 도트 글꼴)로 — 손글씨 느낌보다 판독 우선(관리자 12-02)."""
    ramp = _ramp(px, pal, w, y0, y1)
    ink = ramp[0]
    for y in range(y0, y1 + 1):
        for x in range(48, w):
            px[y * w + x] = 0
    size = 14
    width = sum(_bdf(c, size)[5] for c in text)
    x = NAME_X0 + 1
    y = y1 - 13 if y1 - y0 >= 13 else y0
    for ch in text:
        gw, gh, xo, yo, rows, dw, nb = _bdf(ch, size)
        _stamp(px, w, x, y + (14 - (gh + yo)), ch, size, ink, bold=True, slant=(5 if hand else 0))
        x += dw + (0 if hand else 1)


def draw_tag(px, w, pal, y0, y1, name_rows):
    """月·日 자리를 지우고 월·일(Galmuri9)로 — 기호(△○□×)는 그대로."""
    ink = min({v for v in px if v}, key=lambda i: sum(pal[i]))
    a, z = name_rows
    for (x0, x1), ch in ((MONTH_X, "월"), (DAY_X, "일")):
        for y in range(a - 1, z + 1):
            for x in range(x0 - 1, x1 + 2):
                px[y * w + x] = 0
        gw, gh, xo, yo, rows, dw, nb = _bdf(ch, 9)
        _stamp(px, w, x0 - 1, z - (gh + yo) + 1, ch, 9, ink)


def tag_rows(px, w, y0, y1):
    ys = [y for y in range(y0, y1 + 1) if any(px[y * w + x] for x in range(MONTH_X[0], MONTH_X[1] + 1))]
    return (ys[0], ys[-1]) if ys else None


def redraw(b, base=0, hand=False):
    """BOOK33/34(=0)·BOOK36(=0x96) 바이트 → 한글로 다시 그린 바이트. 크기 불변."""
    out = bytearray(b)
    for k in range(3):
        img, px, pal_at = page(b, k, base)
        w = 104
        pal = palette(b, pal_at)
        for text, y0, y1 in NAMES[k]:
            #   날짜표 행 = 이름 띠 안에서 月 열 잉크가 있는 행(밑줄 행은 제외)
            tr = tag_rows(px, w, y0, y1) if k < 2 else None
            if k < 2:
                draw_name(px, w, pal, text, y0, y1, hand)
                if tr:
                    draw_tag(px, w, pal, y0, y1, tr)
            else:
                draw_name(px, w, pal, text, y0, y1, hand)
        if k == 2:
            for yb in ((48, 55), (85, 92), (124, 131)):
                draw_tag(px, w, pal, yb[0], yb[1], yb)
            #   맨 위 줄 날짜표(△月×日) 月·日
            top = tag_rows(px, w, 2, 17)
            if top:
                draw_tag(px, w, pal, 2, 17, top)
        out[img + 4 : img + 4 + 104 * 160] = bytes(px)
    assert len(out) == len(b)
    return bytes(out)


def preview(outdir, disc=1):
    from PIL import Image

    os.makedirs(outdir, exist_ok=True)
    with C.open_disc(disc) as d:
        fs = {n: (l, s) for n, l, s in d.files()}
        b = d.read_extent(*fs["/SYSTEM/BOOK33.BIN"])
    variants = (b, redraw(b), redraw(b, hand=True))
    for k in range(3):
        sheets = []
        for data in variants:
            img, px, pal_at = page(data, k)
            pal = palette(data, pal_at)
            im = Image.new("RGB", (104, 160), (230, 225, 205))
            im.putdata([(230, 225, 205) if v == 0 else pal[v] for v in px])
            sheets.append(im.resize((104 * 3, 160 * 3), Image.NEAREST))
        canvas = Image.new("RGB", (104 * 3 * 3 + 40, 160 * 3), (255, 255, 255))
        for i, sh in enumerate(sheets):
            canvas.paste(sh, (i * (104 * 3 + 20), 0))
        canvas.save(os.path.join(outdir, f"page{k + 1}-원판-지금-손글씨.png"))
    print("preview →", outdir)


#   ── 책 36 「기념 노트」 — 어린이 일기(필기체 쪽 그림 셋 · 104×160). 번역은 세션 제안(마스터 확인 대기). 12px 도트 글꼴(Galmuri11) · 줄간 14.
NOTE36_PAGES = ((0xE0E, 0x100E), (0x5112, 0x5312), (0x9416, 0x9616))
NOTE36 = (
    ("나는 오늘 불의", "샤리네에서", "마법의 거울을", "봤다.", "", "마법의 거울은", "어린이한테만", "보인대. 그래서", "어른들은 불쌍", "하다. 그래서", "여기에 적는다."),
    ("불꽃이 확 일어서", "화악 밝아졌다.", "그래서 활활", "타올랐다.", "그러고 나서", "어두워지자 예쁜", "별이 보였다.", "반짝반짝했다."),
    ("라그픽 마을", "로그 등장!"),
)


def note36(b):
    out = bytearray(b)
    for k, (pal_at, img) in enumerate(NOTE36_PAGES):
        w, h = struct.unpack_from(">HH", b, img)
        px = bytearray(b[img + 4 : img + 4 + w * h])
        pal = palette(b, pal_at)
        ink = min({v for v in px if v}, key=lambda i: sum(pal[i]))
        ys = [y for y in range(h) if any(px[y * w : (y + 1) * w])]
        top = ys[0]
        px[:] = bytes(len(px))
        size, pitch = (11, 13) if k < 2 else (14, 22)
        y = top + (2 if k < 2 else 0)
        for ln in NOTE36[k]:
            x = 3 if k < 2 else 8
            for ch in ln:
                if ch == " ":
                    x += 4
                    continue
                gw, gh, xo, yo, rows, dw, nb = _bdf(ch, size)
                _stamp(px, w, x, y + (size - (gh + yo)), ch, size, ink, bold=(k == 2))
                x += dw + (1 if k == 2 else 0)
            y += pitch
        out[img + 4 : img + 4 + w * h] = bytes(px)
    return bytes(out)


def preview36(outdir, disc=1):
    from PIL import Image

    os.makedirs(outdir, exist_ok=True)
    with C.open_disc(disc) as d:
        fs = {n: (l, s) for n, l, s in d.files()}
        b = d.read_extent(*fs["/SYSTEM/BOOK36.BIN"])
    nb = note36(b)
    for k, (pal_at, img) in enumerate(NOTE36_PAGES):
        sheets = []
        for data in (b, nb):
            w, h = struct.unpack_from(">HH", data, img)
            pal = palette(data, pal_at)
            px = data[img + 4 : img + 4 + w * h]
            im = Image.new("RGB", (w, h), (230, 225, 205))
            im.putdata([(230, 225, 205) if v == 0 else pal[v] for v in px])
            sheets.append(im.resize((w * 3, h * 3), Image.NEAREST))
        canvas = Image.new("RGB", (104 * 3 * 2 + 20, 160 * 3), (255, 255, 255))
        canvas.paste(sheets[0], (0, 0))
        canvas.paste(sheets[1], (104 * 3 + 20, 0))
        canvas.save(os.path.join(outdir, f"page{k + 1}-원판-한글.png"))
    print("preview36 →", outdir)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--preview":
        preview(sys.argv[2])
    elif len(sys.argv) >= 3 and sys.argv[1] == "--preview36":
        preview36(sys.argv[2])
    else:
        print(__doc__)


#   ── 마스터 손그림 쪽의 날짜 칸 — 月·日 자리만 우리 「월·일」(Galmuri 9px)로 바꿔 끼운다(마스터 12-02 「월/일은 필기체가 아니어서 폰트로」)
DATE_BANDS = (
    ((3, 17), (42, 56), (78, 92), (118, 131)),
    ((4, 18), (42, 56), (79, 93), (118, 132)),
    ((2, 17), (48, 55), (85, 92), (124, 131)),
)


def fix_dates(orig_px, px, k, pal):
    """`orig_px` = 원판 쪽(날짜 칸 행 찾기용), `px` = 마스터 쪽(바이트배열, 제자리 수정)."""
    for y0, y1 in DATE_BANDS[k]:
        rows = tag_rows(orig_px, 104, y0, y1)
        if rows:
            draw_tag(px, 104, pal, y0, y1, rows)
