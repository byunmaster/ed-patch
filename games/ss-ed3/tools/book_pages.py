"""책 33·34·36 본문 쪽 그림 — 마스터가 PNG 로 그려 그대로 넣는 길(내보내기 · 검사 · 굽기).

    python3 games/ss-ed3/tools/book_pages.py --export <폴더>     # 원판 쪽 그림을 색인 PNG 템플릿으로(그 위에 그리면 된다) + 규격 표
    python3 games/ss-ed3/tools/book_pages.py --check [<폴더>]    # 받은 PNG 검사(크기·색) — 기본 폴더 `script/book/pages/`

🔴 이 책들의 본문은 **글꼴이 아니라 쪽 그림**이다 — 파일 안에 `BE16 W · BE16 H · W×H 바이트(8bpp 색인)` 쪽 그림 셋(104×160)이 있고, 쪽 앞에 32색 팔레트(BGR555)가 있다.
   색인 0 = 투명(종이 바탕은 책 화면이 따로 깐다). 색 1~31 = 잉크 계조.
빌드는 `script/book/pages/<책>-p<쪽>.png`(예 `BOOK36-p3.png`)가 있으면 그 쪽 그림 자리에 **그대로** 굽는다(`patch`). 없으면 원판 그림 그대로.
"""

import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

PAGES_DIR = os.path.join(C.GAME_DIR, "script", "book", "pages")
PAPER = (230, 225, 205)  # 미리보기 종이색(실제 종이는 책 화면이 깐다) — 색인 0 은 이 색으로 보인다
#   (팔레트 오프셋, 그림 헤더 오프셋) × 3쪽
LAYOUT = {
    "BOOK33": ((0xEA4, 0x10A4), (0x51A8, 0x53A8), (0x94AC, 0x96AC)),
    "BOOK34": ((0xEA4, 0x10A4), (0x51A8, 0x53A8), (0x94AC, 0x96AC)),
    "BOOK36": ((0xE0E, 0x100E), (0x5112, 0x5312), (0x9416, 0x9616)),
    #   🔴 책 26(「기념 노트」 둘째 권) 쪽 1·2 = 책 36 쪽 1·2 와 **그림·팔레트 바이트 동일**(12-02 확인) — 마스터 「36하고 26하고 같은책이야」: 36 의 마스터 그림을 그대로 쓴다(`SOURCE`)
    "BOOK26": ((0xDF6, 0xFF6), (0x50FA, 0x52FA)),
}
SOURCE = {"BOOK26": "BOOK36"}  # 그림 파일을 다른 책 것으로 대신하는 책
W, H = 104, 160


def palette(b, pal_at):
    out = []
    for j in range(32):
        v = struct.unpack_from(">H", b, pal_at + 2 * j)[0]
        out.append((((v >> 0) & 31) * 8, ((v >> 5) & 31) * 8, ((v >> 10) & 31) * 8))
    return out


def rgb_to_555(rgb):
    return ((rgb[2] >> 3) << 10) | ((rgb[1] >> 3) << 5) | (rgb[0] >> 3)


def page_png(b, stem, k):
    """원판 쪽 → 색인 PNG(`P`, 팔레트 32색, 0 = 종이색)."""
    from PIL import Image

    pal_at, img = LAYOUT[stem][k]
    w, h = struct.unpack_from(">HH", b, img)
    assert (w, h) == (W, H), (stem, k, w, h)
    px = b[img + 4 : img + 4 + w * h]
    pal = palette(b, pal_at)
    pal[0] = PAPER
    im = Image.new("P", (w, h))
    flat = []
    for c in pal:
        flat += list(c)
    im.putpalette(flat + [0] * (768 - len(flat)))
    im.putdata(list(px))
    return im, pal


def read_page(stem, k, path, pal):
    """PNG → 쪽 색인 바이트(`W*H`). 색인 PNG 면 그대로(팔레트가 같아야), RGB·RGBA 면 가장 가까운 팔레트 색(투명·종이색 → 0). 틀리면 `SystemExit`."""
    from PIL import Image

    im = Image.open(path)
    if im.size != (W, H):
        raise SystemExit(f"{path}: 크기 {im.size} — {W}×{H} 이어야 한다")
    if im.mode == "P":
        flat = im.getpalette() or []
        mine = [tuple(flat[3 * i : 3 * i + 3]) for i in range(min(32, len(flat) // 3))]
        if mine[1:32] != pal[1:32]:
            raise SystemExit(f"{path}: 팔레트가 원판과 다르다(색 1~31 은 같아야 한다) — 템플릿 PNG 위에 그리거나 RGB 로 저장")
        data = bytes(im.getdata())
        if max(data) > 31:
            raise SystemExit(f"{path}: 색인 31 초과")
        return data
    rgba = im.convert("RGBA")
    out = bytearray()
    for r, g, b, a in rgba.getdata():
        if a < 128 or (abs(r - PAPER[0]) + abs(g - PAPER[1]) + abs(b - PAPER[2])) < 12:
            out.append(0)
            continue
        out.append(min(range(1, 32), key=lambda i: sum((x - y) ** 2 for x, y in zip(pal[i], (r, g, b)))))
    return bytes(out)


def patch(data, stem, folder=PAGES_DIR):
    """`script/book/pages/<stem>-p<k>.png` 가 있는 쪽만 그림 자리에 굽는다 → `(새 bytes, 쪽 수)`. 크기 불변."""
    if stem not in LAYOUT or not os.path.isdir(folder):
        return data, 0
    out = bytearray(data)
    n = 0
    for k, (pal_at, img) in enumerate(LAYOUT[stem]):
        p = os.path.join(folder, f"{SOURCE.get(stem, stem)}-p{k + 1}.png")
        if not os.path.exists(p):
            continue
        pal = palette(data, pal_at)
        px = bytearray(read_page(stem, k, p, pal))
        #   🔴 날짜 칸 「月」「日」 한자는 **원판(마스터 그림) 그대로** 둔다(마스터 12-03 「월/일은 굳이 한글로 번역할 필요는 없을것 같아 — 쉬운 한자라서」).
        #     12-02 엔 이 자리를 우리 글꼴 「월·일」로 덮었다(`book_names.fix_dates`) — 걷었다.
        out[img + 4 : img + 4 + W * H] = bytes(px)
        n += 1
    assert len(out) == len(data)
    return bytes(out), n


def export(outdir, disc=1):
    os.makedirs(outdir, exist_ok=True)
    rows = []
    with C.open_disc(disc) as d:
        fs = {n: (l, s) for n, l, s in d.files()}
        for stem in LAYOUT:
            b = d.read_extent(*fs[f"/SYSTEM/{stem}.BIN"])
            for k in range(3):
                im, pal = page_png(b, stem, k)
                name = f"{stem}-p{k + 1}.png"
                im.save(os.path.join(outdir, name))
                im.convert("RGB").resize((W * 4, H * 4), 0).save(os.path.join(outdir, name.replace(".png", "-x4미리보기.png")))
                rows.append((name, pal))
    pal = rows[0][1]
    lines = [
        "# 책 33·34·36 본문 쪽 그림 규격 (마스터용)",
        "",
        "책 안 글씨(이름·날짜·일기)는 글꼴이 아니라 **도트 그림**입니다. 쪽 하나가 아래 규격의 PNG 한 장이고, 그려서 주시면 그대로 넣습니다.",
        "",
        f"- **크기**: 쪽마다 **{W} × {H} px**(가로×세로). 크기를 바꾸면 안 됩니다.",
        "- **쪽 수**: 책 33·34 각 3쪽(명부 두 쪽 + 「로그」 쪽) · 책 36 3쪽(일기 두 쪽 + 「로그 참상」 쪽). 33 과 34 는 같은 그림이라 한쪽만 그려도 됩니다.",
        "- **색**: 팔레트 **32칸**(색인 0 = **투명**, 1~31 = 잉크 계조). 원판은 갈색 계열 잉크 1~31 단계 번짐으로 그렸습니다. 색인 PNG 로 저장하면 템플릿 팔레트를 그대로 쓰세요.",
        "  RGB/RGBA 로 그려 주셔도 됩니다 — 아래 팔레트 중 **가장 가까운 색**으로 바꿔 넣고, 투명(알파 0)·종이색은 투명으로 둡니다. 안티에일리어싱은 색 단계가 부드럽게 쓰입니다.",
        f"- **바탕(종이)**: 색인 0 = 투명. 종이 질감은 책 화면이 따로 깔므로 칠하지 않습니다(미리보기에서는 종이색 {PAPER} 로 보입니다).",
        "- **받는 형식**: PNG(색인 컬러 권장). 파일명 `BOOK33-p1.png` … `BOOK36-p3.png`.",
        "- **템플릿**: 같은 폴더의 `BOOKnn-pK.png`(원판 그림, 색인 PNG) — 그 위에 지우고 그리면 됩니다. `-x4미리보기.png` 는 4배 확대본(참고용).",
        "- **넣는 법(작업자)**: 받은 PNG 를 `games/ss-ed3/script/book/pages/` 에 두고 `python3 games/ss-ed3/tools/book_pages.py --check` 로 검사 → 빌드가 자동으로 굽습니다.",
        "",
        "## 팔레트 (색인 · RGB · 16진)",
    ]
    for i, c in enumerate(pal):
        lines.append(f"- {i:2d}: {'투명' if i == 0 else '#%02X%02X%02X' % c}")
    with open(os.path.join(outdir, "book-page-spec.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("내보냄 →", outdir)


def check(folder):
    n = 0
    with C.open_disc(1) as d:
        fs = {nm: (l, s) for nm, l, s in d.files()}
        for stem in LAYOUT:
            b = d.read_extent(*fs[f"/SYSTEM/{stem}.BIN"])
            _, k = patch(b, stem, folder)
            n += k
            print(f"{stem}: 쪽 {k}")
    print("OK", n)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--export":
        export(sys.argv[2])
    elif len(sys.argv) >= 2 and sys.argv[1] == "--check":
        check(sys.argv[2] if len(sys.argv) > 2 else PAGES_DIR)
    else:
        print(__doc__)
