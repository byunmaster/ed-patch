"""빌드 — 정본 셋을 이미지 하나로. **이게 유일한 굽는 자리다.**

    폰트(hangul_map)  +  대사(script/)  +  낱말(glossary_)  →  work/build/<꼬리표>/*.bin

읽는 것은 **커밋되는 정본뿐**이다(제1 원칙: 같은 입력이면 같은 바이트). `work/` 를 지웠다
다시 만들어도 결과가 같다.

## 🔴 멤버는 안 커진다

아카이브도 멤버도 **여유가 0바이트**다(실측: ED3 452/452 · ED4 355/356 이 끝과 딱 맞고,
아카이브 파일 끝 여유도 최대 3B). 그래서 **멤버 총량이 예산**이다 — 멤버 안에서는 조각
길이가 자유지만(짧은 줄에서 빌려 긴 줄에), 총량을 넘으면 아카이브를 다시 싸야 하고
그건 ISO 배치까지 건드린다.

⚠ 다행히 넘칠 일이 드물다 — **한국어가 일본어보다 짧다.** 같은 작품의 새턴 번역에서
   짝 17,200개를 재니 글자 수 비가 **중앙 0.82 · 90% 0.93** 이었다. 그래도 예산은 매번 센다.

## 실패하면 산출물을 무효화한다

낡은 이미지를 정상으로 오해하고 조사하면 엉뚱한 결론이 나온다(이 레포의 단골 사고).
`*.failed` 로 리네임한다.
"""

import argparse
import json
import os
import re
import shutil
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcpack
import choice_cols
import common
import engine_patch
import exetext
import font
import glossary
import graphics
import hangul_map
import tile_hook
import josa_rt
import patch_title_font
import poolpack
import script as script_canon
import scriptmap
import textenc
import typeset
import uitext


# 이 빌드가 쓰는 아카이브 — 정규식(전체 일치). 실행파일은 따로 쓴다. 늘리면 여기에 **이유와 함께** 적는다.
ALLOWED_WRITES = {
    # 대사 아카이브(SC*.DAT) · 타이틀/나레이션/그림(M01·M02 .DAT — 그림이 든 파일) · 타이틀 BIOS 폰트 리다이렉트(SLPS_012.01)
    "ed3": [r"/SCE\d/SC\d+\.DAT", r"/M0\d\.DAT", r"/SLPS_012\.01"],
    "ed4": [r"/SCE\d/SC\d+\.DAT", r"/M0\d\.DAT", r"/SLPS_01\d\.\d\d"],
}


def bake_font(exe, disc, chars, table):
    """쓰는 글자만 굽는다 — 안 쓰는 자리는 원본 그대로 둔다(무변경 구간을 넓게 지킨다).

    ⚠ **배정은 인자로 받는다.** 안에서 정본을 다시 읽으면 시험 빌드(`--test`)가 정본 자리에
      구워져 화면이 안 나온다 — 실제로 그렇게 한 번 헛돌았다.
    """
    baked = 0
    for ch in sorted(chars):
        if ch not in table:
            continue
        font.write_glyph(exe, table[ch], font.glyph_bits(ch), disc)
        baked += 1
    # 목록 창 반 칸 틈 숫자(font.LEAD_DIGITS) — 문안엔 안 나오고 `reinsert_names` 가 코드로 꽂으니 여기서 늘 굽는다(`--test` 배정에선 건너뛴다)
    for ch in font.SERIES_GLYPHS:
        if ch in table:
            font.write_glyph(exe, table[ch], font.glyph_bits(ch), disc)
    # 마침표·쉼표는 **원본 자리(1=、 · 2=。)를 한국식 모양으로 다시 굽는다** — 자리를 안 쓴다.
    for ch, code in hangul_map.PUNCT.items():
        font.write_glyph(exe, code, font.hangul_glyph(ch), disc)
    # 말줄임 「…」(전각 한 글자, 점 셋은 바닥) — 원본 `・`(코드 3) 자리. 안 옮긴 일본어 줄의 `・` 도 가운데 점이 아니게 된다(마스터 10-08)
    for ch, code in hangul_map.punct(disc).items():
        if ch not in hangul_map.PUNCT:
            font.write_glyph(exe, code, font.hangul_glyph(ch), disc)
    return baked


KAGI_TR = str.maketrans({v: k for k, v in font.KAGI.items()})  # 「」 → 반 칸 글리프 사설 글자(대사 조각만)


def check_no_text_loss(where, newmem, lines, disc, table, report):
    """🔴 불변식 — **정본 글자 = 구운 글자**(공백·개행 빼고). 조판·인코딩·풀 재포장 어디서
    빠져도 여기서 멈춘다. 「넘치면 멈춤」(`typeset.wrap`)은 한 경로만 막는다 — 09-27 꼬리 잘림은
    검사기·지문·테스트가 다 초록인 채로 ED3 37줄 · ED4 59줄을 버렸다.
    건너뛴 조각(글리프 자리 없음 → 원문 그대로)은 이미 세어 알리므로 빼고 본다."""
    space = table.get(" ")
    got = scriptmap.parse(newmem)["segments"]
    for i, row in lines.items():
        want_text = "".join(row["kr"].split()).translate(KAGI_TR)
        try:
            want = hangul_map.encode(want_text, disc, table)
        except KeyError:
            continue  # 원문 그대로 남는 조각 — report["skipped"] 가 센다
        full = table.get("\u3000")  # 가운데 맞춤 줄(장 끝 문구)의 전각 공백 — 정본에선 공백이라 센 글자에서 뺀다
        have = [c for c in got[i][1] if c != space and c != full]
        if have != want:
            raise SystemExit(
                f"🔴 {where} #{i}: 구운 글이 정본과 다르다(공백 빼고 {len(have)} vs {len(want)}자)\n"
                f"   정본: {row['kr']!r}"
            )
        report["loss_checked"] = report.get("loss_checked", 0) + 1


def reflow_windows(mem, info, lines, disc):
    """{조각 번호: 새 줄 글} — 창 단위 재조판 대상(`typeset.reflow`). **쪽(op 02)마다 한 단위**다(`scriptmap.window_pages`, 마스터 11-03 2-10 정적 전수 —
    쪽이 낀 창은 조판기를 못 타 한 줄에 들어갈 문장이 둘로 쪼개져 있었다). 같은 조각이 둘 이상의 창에 걸리면 건드리지 않는다."""
    chains = scriptmap.window_pages(mem, info)
    use = {}
    for ch in chains:
        for i in ch:
            use[i] = use.get(i, 0) + 1
    out = {}
    texts = [
        None
        if any(i not in lines or use[i] != 1 or lines[i].get("_auto") for i in ch)
        else [josa_rt.convert(lines[i]["kr"]) for i in ch]
        for ch in chains
    ]
    for ch, rows in zip(chains, typeset.reflow_member(texts, disc), strict=True):
        if rows is not None:
            out.update(zip(ch, rows))
    _continuations(mem, info, chains, texts, out, disc)
    return out


_GLUE = ""  # 이음 첫 줄 폭을 줄이는 자리표 — 첫 어절 앞에 붙여 재조판하고 떼어 낸다(폭 1칸, 공백·부호 아님)


def continuation_pairs(mem, info, chains):
    """[(앞 창, 이음 창)] 색인 — 앞 창 마지막 조각 바로 뒤가 `00 0F 90 <이음 창 첫 조각>`(같은 줄로 잇는 새 창)인 쌍."""
    base = info["base"]
    seg_at = {s: i for i, (s, _c) in enumerate(info["segments"])}
    site = {}
    for q, v in info["pointers"]:
        t = base + (v & ~1)
        if t in seg_at:
            site.setdefault(seg_at[t], []).append(q)
    head = {ch[0]: k for k, ch in enumerate(chains)}
    pairs = []
    for ka, ch in enumerate(chains):
        qs = site.get(ch[-1], [])
        if len(qs) != 1 or mem[qs[0] + 2 : qs[0] + 5] != bytes((0x00, 0x0F, scriptmap.PTR_OP)):
            continue
        qb = qs[0] + 5 + ((qs[0] + 5) & 1)
        nxt = [i for i, ss in site.items() if qb in ss]
        if nxt and nxt[0] in head:
            pairs.append((ka, head[nxt[0]]))
    return pairs


def continuation_heads(mem, info):
    """{조각 번호} — 앞 창 끝에 같은 줄로 이어 그려지는 창의 첫 조각(검사기가 줄 머리로 보지 않는다)."""
    chains = scriptmap.window_pages(mem, info)
    return {chains[kb][0] for _ka, kb in continuation_pairs(mem, info, chains)}


def _continuations(mem, info, chains, texts, out, disc):
    """같은 줄로 이어지는 창(`90 <앞> 00 0F 90 <이음>`)을 원판처럼 — 앞 창 마지막 조각(「역시」「그럼」 같은 머리말)은 그 줄에 혼자 두고,
    이음 창 첫 줄은 그 조각의 글자 수 + 띄어쓰기 한 칸만큼 좁혀 다시 나누고 머리에 공백 한 칸을 둔다(마스터 12-05 「역시와 내 사이에 공백이 길어」). 엔진은 이음 글을 앞 조각 끝 칸에서
    간격 없이 잇고 격자 24칸째에서 접으므로, 앞 조각을 윗줄 끝으로 끌어올리면 그 줄의 반 칸 공백만큼 틈이 벌어지고 넘친 이음은 낱말 가운데서 꺾인다.
    문안은 안 바꾼다. 앞 창을 그 조각 없이 꽉 채우지 못하거나 이음을 좁힌 폭으로 못 나누면 건드리지 않는다."""
    cols = typeset.COLS[disc] or 24
    for ka, kb in continuation_pairs(mem, info, chains):
        ch = chains[ka]
        ta, tb = texts[ka], texts[kb]
        if ta is None or tb is None or any(i not in out for i in ch + chains[kb]):
            continue
        last = ta[-1]
        if len(ch) > 1:
            sub = typeset.reflow(ta[:-1], disc)
            if sub is None or "" in sub:
                continue
            rows_a = sub + [last]
        else:
            rows_a = [last]
        g = len(last) + 1  # 이음 머리에 띄어쓰기 한 칸(엔진은 간격 없이 잇는다 — 「역시내」)
        rows_b = [out[i] for i in chains[kb]]
        if g + len(rows_b[0]) > cols:
            alt = typeset.reflow([_GLUE * g + tb[0]] + tb[1:], disc)
            if alt is None or not alt[0].startswith(_GLUE * g) or typeset.blank_page(alt):
                continue
            rows_b = [alt[0][g:]] + alt[1:]
            rows_b += [""] * (len(chains[kb]) - len(rows_b))
        rows_b[0] = " " + rows_b[0]
        out.update(zip(ch, rows_a, strict=True))
        out.update(zip(chains[kb], rows_b, strict=True))


def encode_member(disc, path, nm, mem, lines, table, report):
    """멤버 하나의 새 조각 코드열(`[[코드…]…]`) — **재삽입 빌드와 멤버 크기 게이트가 같은 길**을 쓴다.

    `lines` 의 행은 조사 변환본으로 바뀐다(구운 글 검사가 같은 변환본을 본다).
    """
    info = scriptmap.parse(mem)
    segs = [list(c) for _, c in info["segments"]]
    jps = [(i, textenc.decode(c, disc)) for i, (_, c) in enumerate(info["segments"])]
    # 🔴 검사기(`script.py --check`)와 **같은 자**로 조판한다 — `floor` 를 빼먹어 넘친
    #    꼬리가 조용히 잘렸다(ED3 37줄 · ED4 59줄, 09-27).
    floors = script_canon.member_floors(jps)
    reflowed = reflow_windows(mem, info, lines, disc) if disc == "ed3" else {}
    for i, row in sorted(lines.items()):
        jp = jps[i][1]
        try:
            if i in reflowed:  # 창 단위 재조판(어절 단위·창 폭 채움) — 줄바꿈이 이미 조각 경계로 정해졌다
                lines[i] = row = dict(row, kr=reflowed[i])
                kr = row["kr"]
            else:
                # 조사 병기 → 확정/런타임 표지(조각 첫머리). 구운 글 검사도 같은 변환본으로 한다.
                row = dict(row, kr=josa_rt.convert(row["kr"]))
                lines[i] = row
                kr = typeset.wrap(row["kr"], disc, jp=jp, floor=floors.get(i, 0))
                kr = typeset.pad_rows(kr, disc)  # 두 줄 조각 — 첫 줄을 공백으로 격자 열까지 채워 둘째 줄을 어절 머리에서 시작시킨다
        except typeset.TypesetError as e:
            if row.get("_auto"):  # 정본 speaker 이름이 예산을 넘으면 그 이름만 일본어로 남긴다
                report["auto_wrap"] = report.get("auto_wrap", 0) + 1
                continue
            raise SystemExit(
                f"🔴 {path}!{nm} #{i}: 조판 예산 초과 — {e}\n"
                f"   `script.py --check` 가 통과했다면 검사기와 빌드의 자가 다르다."
            ) from e
        try:
            segs[i] = hangul_map.encode(kr.translate(KAGI_TR), disc, table)  # 대사 「」 → 반 칸 글리프
        except KeyError:
            # ⬜ 아직 자리를 못 받은 글자가 있다 — **원문 그대로 두고 센다.**
            #    조용히 빼면 화면에서 그 줄만 사라진다(이 레포의 단골 사고).
            report["skipped"] += 1
            continue
    return segs


def reinsert_script(disc, canon, table, report):
    """{아카이브 경로: 새 바이트열} — 대사 재삽입. 멤버 크기는 그대로."""
    out = {}
    for path, (lba, size) in sorted(common.iso_files(disc).items()):
        if "/SC" not in path or not path.endswith(".DAT"):
            continue
        data = bytearray(common.read_lba(disc, lba, size))
        try:
            _, ents = common.arc_parse(bytes(data))
        except common.ArchiveError:
            continue
        repl = {}
        for nm, off, sz in ents:
            lines = canon.get((path, nm))
            if not lines:
                continue
            mem = bytes(data[off : off + sz])
            segs = encode_member(disc, path, nm, mem, lines, table, report)
            newmem, _ = scriptmap.rebuild(mem, segs, event_data=True)
            # 선택지 창 열(`3B` 연산 둘째 바이트 = 열×2)을 가장 긴 항목 폭에 맞춘다 — 스크립트 크기 불변(바이트 하나, `choice_cols.py`)
            if disc == "ed3" and scriptmap.layout(mem) == scriptmap.LAYOUT_POOL:
                newmem, _chg = choice_cols.patch(newmem, scriptmap.parse(mem), lambda i, L=lines: L[i]["kr"] if i in L else None)
                report["choice_cols"] = report.get("choice_cols", 0) + len(_chg)
            check_no_text_loss(f"{path}!{nm}", newmem, lines, disc, table, report)
            repl[nm] = newmem
            report["members"] += 1
            report["slack"] += max(0, sz - len(newmem))
            report["grown"] = report.get("grown", 0) + max(0, len(newmem) - sz)
        if repl:
            # 🔴 원본보다 커진 멤버는 아카이브 안에서 뒤 멤버를 민다(`arcpack` — 마지막 섹터 여유 안, 다른 파일은 안 옮긴다).
            try:
                packed, plan = arcpack.repack(bytes(data), repl)
            except arcpack.PackError as e:
                raise SystemExit(f"🔴 {path}: 재배치 실패 — {e}") from e
            report["repacked"] = report.get("repacked", 0) + (1 if plan["grow"] else 0)
            report["reclaimed"] = report.get("reclaimed", 0) + plan["reclaimed"]
            out[path] = packed
    return out


def fit_chunks(exe, t, ents, cur, krs, orig, disc, table, report):
    """칸 예산을 넘는 칸에서 **띄어쓰기부터** 빼고, 그래도 넘치면 **그 칸 안에서만** 되돌린다.

    🔴 실측(2026-09-27): 아이템 표의 한 칸이 12B, 다른 칸이 18B 넘쳐 되돌리기가 **47개를
       일본어로** 남겼다(「の」 한 글자가 「의 」 두 글자가 된다). 칸마다 띄어쓰기만 빼면 전부
       들어간다 — 화면에 일본어가 남는 것보다 띄어쓰기 하나 빠지는 편이 훨씬 낫다.
       넘친 **그 칸 안에서만**, 긴 이름부터 공백을 하나씩 뺀다(결정적). 다른 칸은 안 건드린다.
    🔴 되돌리기도 칸 단위다 — 예전엔 표 전체에서 「가장 많이 는 것」부터 되돌려, 공백이 없는
       칸 하나(1코드 초과)를 맞추려고 **다른 칸의 멀쩡한 이름 39개**를 일본어로 돌려놨다.
    반환: 되돌린 수.
    """
    reverted = 0
    tbl, base, n = t["table"], t["base"], t["n"]
    for lo, hi, starts in exetext.chunks(exe, tbl, base, n):
        idx = {s: [i for i, x in enumerate(ents) if base + x == s] for s in starts}

        def chunk_need(idx=idx, lo=lo, hi=hi):
            """칸이 실제로 먹는 바이트 — 넘칠 땐 꼬리 공유(`exetext.rebuild`)까지 센다."""
            plain = sum((len(cur[ids[0]]) + 1) * 2 for ids in idx.values())
            if plain <= hi - lo:
                return plain
            want = {s - base: cur[ids[0]] for s, ids in idx.items()}
            terms = {s - base: exetext.raw_string(exe, s)[1] for s in idx}
            got = exetext._share_tails(list(idx), base, want, terms, lo)
            return plain if got is None else min(plain, len(got[0]))

        need = chunk_need()
        while need > hi - lo:
            cand = [ids for ids in idx.values() if krs[ids[0]] and " " in krs[ids[0]]]
            if not cand:
                break
            ids = max(cand, key=lambda ids: (len(cur[ids[0]]), -ids[0]))
            kr = krs[ids[0]]
            k = kr.rindex(" ")
            kr = kr[:k] + kr[k + 1 :]
            for i in ids:
                krs[i], cur[i] = kr, hangul_map.encode(kr, disc, table)
            need = chunk_need()
            report["squeezed"] = report.get("squeezed", 0) + 1
            report.setdefault("squeezed_names", []).append(kr)
        while need > hi - lo:
            grown = [ids for ids in idx.values() if len(cur[ids[0]]) > len(orig[ids[0]])]
            if not grown:
                break
            ids = max(grown, key=lambda ids: (len(cur[ids[0]]) - len(orig[ids[0]]), -ids[0]))
            for i in ids:
                cur[i], krs[i] = orig[i], None
            need = chunk_need()
            reverted += len(ids)
    return reverted


def panel_row_width(enc, space):
    """패널 한 줄의 화면 폭(px) — 엔진 스텁(`tile_hook.panel_stubs`)과 같은 셈: 공백 6 · 글자 12 · 0 코드(들여쓰기) 0. 칸(72px)을 넘으면 그 줄만 글자 간격 11px(공백은 6 그대로)로 줄어든다."""
    w = sum(6 if c == space else 12 for c in enc if c)
    n = sum(1 for c in enc if c and c != space)
    return w if w <= tile_hook.PANEL_ROW_PX else w - n


def panel_enc(kr, disc, table):
    """패널 줄 글자 코드 — ED3 지명은 띄어 쓴다(마스터 10-29·11-11). 띄어 쓴 꼴이 칸(72px)에 안 들면(줄어든 11px 간격으로도) 붙인다(마스터 11-11 「6글자 초과만 글자 간격 11px」)."""
    enc = hangul_map.encode(kr, disc, table)
    if panel_row_width(enc, table[" "]) > tile_hook.PANEL_ROW_PX:
        enc = hangul_map.encode(kr.replace(" ", ""), disc, table)
    return enc


def panel_grow(exe, disc, table, words, report, panel):
    """월드맵 패널 — 정본 표기(띄어쓰기 뺀 꼴)가 원판 칸(n)보다 긴 줄은 **칸을 늘린다**(「성아랫마을」 5자 > 4칸 — 줄인 꼴 「성마을」로 안 떨어진다, 마스터 10-12 「칸 문제는 기술 먼저」).

    영역 끝 0 꼬리 12B 안에서만 늘고, 장소 표를 밀린 만큼 고친다(`exetext.panel_relayout`). 창 폭이 6글자라 7글자 이상은 늘리지 않는다(`gap_long` 으로 센다)."""
    data0 = bytes(exe)
    # 앞 0(들여쓰기)을 먼저 걷어 풀 꼬리를 넓힌다(11-11: 스텁이 글자 수로 가운데 맞추므로 앞 0 은 쓸모없고 262B 를 먹었다) — 띄어쓰기를 살릴 여유
    report["panel_freed"] = exetext.panel_strip_leads(exe, disc)
    data = bytes(exe)
    need = {}
    for unit in exetext.panel_units(data, *panel):
        for off, n in unit:
            ind, codes, _tail = exetext.panel_line_text(data, off, n)
            jp = exetext.match_panel_key(codes, disc, words) if codes else None
            kr = words.get(jp) if jp else None
            if not kr or kr == jp:
                continue
            try:
                enc = panel_enc(kr, disc, table)
            except KeyError:
                continue
            if n < len(enc) <= 7 and panel_row_width(enc, table[" "]) <= tile_hook.PANEL_ROW_PX:
                need[off] = len(enc)
    grown = exetext.panel_relayout(exe, disc, exetext.panel_inserts(data, disc, need)) if need else 0
    report["panel_grown"] = grown
    if grown or report["panel_freed"]:  # 🔴 검산 — 표의 모든 항목이 늘리기 전과 **같은 목록(제어 코드 뼈대)** 을 가리킨다
        tab, n_ent = exetext.PANEL_TABLE[disc]

        def skeleton(buf, off):
            sk = []
            while True:
                w = struct.unpack_from("<H", buf, off)[0]
                if w >= 0x8000:
                    sk.append(w)
                    if w == 0x8002:
                        return sk
                off += 2

        for i in range(n_ent):
            a0 = tab + struct.unpack_from("<H", data0, tab + 2 * i)[0]
            b0 = tab + struct.unpack_from("<H", bytes(exe), tab + 2 * i)[0]
            if skeleton(data0, a0) != skeleton(bytes(exe), b0):
                raise SystemExit(f"🔴 패널 표 {i}번이 늘린 뒤 다른 목록을 가리킨다")


def panel_pass(exe, disc, table, words, seen, report, panel):
    """월드맵 장소 패널 풀 — 제어 코드 열은 원판 그대로, 글자만 **패널 칸 폭 기준 가운데(반 칸은 왼쪽 내림, 두 줄 묶음은 가장 긴 줄 기준·나머지는 그 시작)** 로 같은 칸 수 안에서 바꾼다.

    띄어쓰기는 늘 뺀다(원판처럼 붙여 쓴다). 칸이 모자라면(3글자 칸) 정본 `원문@월드맵` 줄인 꼴을 쓴다. 코드표에 없는 한자가 낀 줄(`冬至の路`)은 와일드카드로 열쇠를 찾는다.
    """
    data = bytes(exe)
    for unit in exetext.panel_units(data, *panel):
        parts = []  # (off, n, 원판 들여쓰기, 새 코드열 | None)
        for off, n in unit:
            ind, codes, _tail = exetext.panel_line_text(data, off, n)
            new = None
            jp = exetext.match_panel_key(codes, disc, words) if codes else None
            kr = words.get(jp) if jp else None
            if jp and kr == jp:
                seen.add(jp)  # 정본이 원문 그대로(`Ｆａｌｃｏｍ`) — 바꿀 게 없다
            elif kr:
                try:
                    # 패널은 원판처럼 붙여 쓴다(마스터 10-09 — 원판 패널 181줄에 띄어쓰기 0, 칸만 붙이고 대화는 그대로)
                    enc = panel_enc(kr, disc, table)  # 마스터 10-29·11-11: ED3 지명은 칸에서도 띄어 쓴다 — 타이틀 슬롯·인게임 슬롯이 같은 표기(창 폭 6글자 초과만 붙임)
                    # 한도 = 줄의 **칸 수 n**(들여쓰기 0 칸 포함) — 0 은 엔진 스텁이 폭 0 으로 보고 글자를 줄 머리에 붙여 가운데 맞춘다(마스터 10-12 「서쪽벌판인데 서쪽벌만」)
                    if len(enc) > n:
                        short = glossary.lookup_shared(disc, jp + "@월드맵", "place")
                        if short:
                            enc = hangul_map.encode(short, disc, table)
                            report["gap_short"] = report.get("gap_short", 0) + 1
                    if len(enc) > n or panel_row_width(enc, table[" "]) > tile_hook.PANEL_ROW_PX:
                        report.setdefault("gap_long", []).append((jp, kr))
                    else:
                        new = enc
                        seen.add(jp)
                        report["names"] += 1
                        report["gap_put"] = report.get("gap_put", 0) + 1
                except KeyError:
                    report["skipped_names"] += 1
            parts.append((off, n, ind, new))
        lens = [len(p[3]) for p in parts if p[3]]
        if not lens:
            continue
        inds = iter([0] * len(lens))  # 가운데는 엔진이 줄마다 계산한다(`tile_hook.panel_stubs` — 12px 칸 대신 6px 해상도). 글자는 줄 머리에 붙여 쓴다
        for off, n, _ind, new in parts:
            if new:
                exetext.put_panel_line(exe, off, n, new, next(inds))


# 레벨업 창(`0x8005A8F0`~`0x8005A93C`) — 이름을 `0x8001A40C` 로 그린 뒤 **커서 x 를 이름 폭 표 `[0x800A6718+2·번호]` 로 옮긴다**.
#   표 값은 원문 이름의 글자 수(ジュリオ=4)라, 한글 이름이 짧으면 「쥬리오 　의 레벨이…」 처럼 벌어진다(마스터 실기 10-09, 관리자 「이름 칸 패딩」 짐작이 맞았다).
#   그 표를 쓰는 코드는 이 한 군데뿐이다(lui/addiu 전수 검색) → 구운 이름 글자 수로 다시 쓴다.
NAME_TABLE = {"ed3": (0x96E54, 0x96F18, 14)}  # (이름 표 파일 오프셋, 폭 표 오프셋, 개수) — 이름 칸 14B(7워드, 종결 0xFFFF)


def fit_name_widths(exe, exe_orig, disc, report):
    if disc not in NAME_TABLE:
        return
    names, widths, n = NAME_TABLE[disc]
    for i in range(n):
        def glyphs(buf):
            ws = struct.unpack_from("<7H", buf, names + 14 * i)
            return [w for w in ws if 0 < w < 0x8000]
        w0 = struct.unpack_from("<H", exe_orig, widths + 2 * i)[0]
        assert w0 == len(glyphs(exe_orig)), f"이름 폭 표 사전조건 — {i}번 원본 폭 {w0} ≠ 글자 수 {len(glyphs(exe_orig))}"
        struct.pack_into("<H", exe, widths + 2 * i, len(glyphs(exe)))
    report["name_widths"] = n


# 필드 `square` 창(7×4: 상태보기·자동전투 선택·키설정변경·퇴각한다) — 한 덩어리 문자열(`0xA135C`~`0xA1397`, 30워드)에 줄마다 0x8000 이 끼고 마지막이 0x8002 다.
#   마스터 10-11 최종: **왼쪽 정렬·6칸**(앞 여백 없음). 10-09~10 의 가운데 정렬 안(앞 전각/반 칸 — 반 칸은 커서 줄이 전각으로 그려 밀리던 문제를 `cursor_hook` 이 풀었다)은 걷었다.
#   줄이 붙어 있어 덩어리 29워드 안에 든다.
SQUARE = {"ed3": (0xA135C, 29)}  # (덩어리 시작 파일 오프셋, 쓰는 워드 수) — 원본은 30워드(끝 0xA1396 한 워드는 뒤 표 칸이 가져간다: exetext.POOL_LEFT_SLACK)
SQUARE_LINES = (("상태보기", ()), ("자동전투선택", ()), ("키설정변경", ()), ("퇴각하기", ()))  # (글, 앞 여백: 0 = 전각 1칸 · " " = 반 칸) — 창 열 6(engine_patch.SQUARE_WINDOW), 띄어쓰기 없음. 🔴 마스터 판정(10-11): **왼쪽 정렬·6칸 유지**(앞 여백 없음 — 가운데 정렬 10-10 안을 걷었다). 반 칸 공백은 커서 줄도 먹는다(`cursor_hook`)


def square_center(exe, exe_orig, disc, enc, report):
    if disc not in SQUARE:
        return
    off, n = SQUARE[disc]
    o = list(struct.unpack_from(f"<{n + 1}H", exe_orig, off))  # 원본 30워드
    assert [x for x in o if x >= 0x8000] == [0x8000, 0x8000, 0x8000, 0x8002], f"square 창 줄 구조가 다르다 — {[hex(x) for x in o]}"
    sp = enc(" ")[0]
    words = []
    for k, (txt, lead) in enumerate(SQUARE_LINES):
        words += [0 if x == 0 else sp for x in lead] + list(enc(txt)) + [0x8002 if k == len(SQUARE_LINES) - 1 else 0x8000]
    assert len(words) <= n, f"square 창이 덩어리({n}워드)를 넘는다 — {len(words)}"
    words += [0x8002] * (n - len(words))
    struct.pack_into(f"<{n}H", exe, off, *words)  # 29워드만 — 30번째 워드는 뒤 표 칸이 쓴다
    report["square_center"] = len(words)


# 「예／아니오」 팝업(3×2, 전투 퇴각 확인·세이브 확인 공용) — 원문 첫 줄은 「は□い」(글자·빈 칸·글자 = 3칸)이라 한글 「예」는 왼쪽에 치우친다. 마스터 10-09 「중앙정렬」 →
#   첫 줄을 [빈 칸, 예, 빈 칸] 로 쓴다(둘째 줄 「아니오」는 3칸이라 그대로). 반 칸 합성이 필요 없어 훅 대상에 안 넣는다(0 코드 = 1칸 빈 글자).
YESNO = {"ed3": 0xA11BC}  # 첫 줄 시작 — 원본 [글자, 0, 글자, 0x8000]


def yesno_center(exe, exe_orig, disc, enc, report):
    if disc not in YESNO:
        return
    off = YESNO[disc]
    o = struct.unpack_from("<4H", exe_orig, off)
    assert o[1] == 0 and o[3] == 0x8000 and 0 < o[0] < 0x8000 and 0 < o[2] < 0x8000, f"예/아니오 첫 줄 사전조건 — {[hex(x) for x in o]}"
    yes = enc("예")
    assert len(yes) == 1
    struct.pack_into("<4H", exe, off, 0, yes[0], 0, 0x8000)
    report["yesno_center"] = 1


def yes_label_center(exe, exe_orig, disc, enc, report):
    """같은 「예」 문자열(0x10BC)을 쓰는 3×2 확인 창들(타이틀 로드 확인 · 도구점 · 마을 아이 …) — 원문 は□い 가 3칸이라 한 글자는 가운데 칸으로 [빈 칸, 예, 종결]. 「아니오」(0x10C2)는 3칸이라 그대로."""
    if disc != "ed3":
        return
    o2 = struct.unpack_from("<3H", exe_orig, 0x10BC)
    assert 0 < o2[0] < 0x8000 and 0 < o2[1] < 0x8000 and o2[2] == 0xFFFF, f"0x10BC 사전조건 — {[hex(x) for x in o2]}"
    struct.pack_into("<3H", exe, 0x10BC, 0, enc("예")[0], 0xFFFF)
    report["yes_label"] = 1


# 시스템 메뉴 하위 창 문안 가운데 정렬(마스터 10-11) — 창 열은 `engine_patch.SUBMENU_WINDOWS`. 공백 칸은 `0`(전각 빈 칸) · 반 칸은 공백 글리프(반각 허용 창: 6×4 · 14×4 → `tile_hook.MSG_WINDOWS`).
#   표 항목 4(시스템 설정, 6×4): 다섯 줄이 한 목록이다(다섯째 「게임끝내기」는 창 행 4 밖). 줄 글자 수 ≤ 열 6 이라 **빈 칸으로 채우지 않고** 줄을 붙여 쓴다 — 남는 워드는 목록 끝(0x8002) 뒤라 읽히지 않는다.
#   마스터 판정(10-11): 시스템 설정 창은 **왼쪽 정렬 유지·칸만 6칸**(앞 여백 없음) — 세이브／로드가 6칸에 꽉 맞는다.
SUBMENU = {
    "ed3": {
        "system": (0xA116C, 40, [("", "메시지 속도"), ("", "리더 변경"), ("", "키설정 변경"), ("", "세이브/로드"), ("", "게임끝내기")]),  # 마스터 10-25 B안: 반각 공백(커서 줄 반각 훅이 6×4 창을 받는다 — 줄당 글리프 ≤ 6)
        "speed": (0xA11D6, 12, [("", "빠름"), ("", "보통"), ("", "느림")]),  # 2칸 창(마스터 10-25 「단어를 공백으로 쪼개지 않는다」 — 열 3→2, ED4 와 같은 꼴)
        "saveload": (0xA11EE, 8, [("", "세이브"), ("", "로0드")]),
        "keycfg": (0xA1232, 9, [("", "노멀"), ("", "와이드")]),  # 창 열 3 · 노멀은 사이 공백 없이 왼쪽 정렬(마스터 10-12)
    },
}
DETAIL_TITLES = {"ed3": {10: ("000 ", "세이브 데이터"), 11: ("0", "데이터가 없습니다."), 13: ("0000", "로드 데이터")}}  # 표 항목 → (앞 여백: 0 = 전각 1칸 · 공백 = 반 칸, 글) — 14칸 창 가운데


def _line_words(enc, lead, txt):
    w = [0 if c == "0" else enc(" ")[0] for c in lead]
    out = []
    for i, part in enumerate(txt.split("0")):
        if i:
            out.append(0)
        out += list(enc(part))
    return w + out


# 상점·소지품 낱말 — 칸 꽉 채우기 / 한 문체(마스터 10-12). (오프셋, 원본 워드, 새 문자열 — `0` 은 전각 빈 칸)
#   도구점 「사기·팔기」는 「환전하기」 폭(4칸)에 맞춰 사이를 비운다 · 소지품 「読む」 칸(3칸, 가운데 0)은 「읽는다」로 채운다(「捨てる」 3칸은 「버린다」 — 정본 ED1·ED2 와 같은 말).
ITEM_VERBS = {
    "ed3": [
        (0x10DC, (0x592, 0x42, 0x5D, 0x42, 0xFFFF), "사00기"),
        (0x10E6, (0x593, 0x88, 0x5D, 0x42, 0xFFFF), "팔00기"),
        (0x9D190, (0x55F, 0, 0x7E, 0xFFFF), "읽는다"),
    ],
}


def item_verbs(exe, exe_orig, disc, enc, report):
    for off, orig, txt in ITEM_VERBS.get(disc, []):
        o = struct.unpack_from(f"<{len(orig)}H", exe_orig, off)
        assert o == orig, f"상점·소지품 낱말 사전조건 — {off:#x} {[hex(x) for x in o]}"
        words = _line_words(enc, "", txt) + [0xFFFF]
        assert len(words) == len(orig), f"상점·소지품 낱말이 칸({len(orig)}워드)과 다르다 — {off:#x} {len(words)}"
        struct.pack_into(f"<{len(words)}H", exe, off, *words)
    report["item_verbs"] = len(ITEM_VERBS.get(disc, []))


# 메모리 카드 「빈 블록 부족」 메시지 — 넷 줄(0xA157A 표 항목, 줄 사이 종결 0x8000, 끝 0x8002)을 엔진이 종결로 이어 읽는다(`0x8002C350` 이 한 줄 그리고 다음 코드를 보고
# 0x8000 이면 이어 그린다 — 하위 창과 같은 순차 읽기). 우리 한글은 원문 칸보다 짧아 셋째 줄이 한 칸 남는데 `pack_fixed` 는 칸을 빈칸으로 채워 넷째 줄을 못 늘린다 —
# 셋째 줄을 채우지 않고 붙여 쓰면 넷째 줄이 한 칸 일찍 시작해 마침표(마스터 qa H18 「불필요한 데이터를 지우십시오」)가 들어간다. 넷째 줄 끝 = 다음 표 항목(0xA1616)은 안 움직인다.
MEMCARD_FULL = {"ed3": (0xA15CE, 0xA15F6, 0xA1616)}  # (셋째 줄, 넷째 줄, 다음 항목) — uitext.OVERRIDDEN 에도 있다


def memcard_full_lines(exe, exe_orig, disc, enc, report):
    if disc not in MEMCARD_FULL:
        return
    a3, a4, end = MEMCARD_FULL[disc]
    c3o, t3 = exetext.raw_string(bytes(exe_orig), a3)
    c4o, t4 = exetext.raw_string(bytes(exe_orig), a4)
    assert (t3, t4) == (0x8000, 0x8002), f"메모리 카드 메시지 종결이 다르다 — {t3:#x} {t4:#x}"
    assert a4 == a3 + 2 * (len(c3o) + 1) and a4 + 2 * (len(c4o) + 1) == end, "메모리 카드 메시지 자리가 다르다"
    ui = uitext.load(disc)
    w3 = list(uitext.ui_codes(enc, ui[a3]["kr"])) + [0x8000]
    c4 = list(uitext.ui_codes(enc, ui[a4]["kr"]))
    total = (end - a3) // 2
    assert len(w3) + len(c4) + 1 <= total, f"메모리 카드 메시지가 자리({total}워드)를 넘는다 — {len(w3) + len(c4) + 1}"
    c4 += [enc(" ")[0]] * (total - len(w3) - len(c4) - 1)  # 남는 칸은 보이지 않는 채움 — 끝(다음 표 항목) 위치를 지킨다
    words = w3 + c4 + [0x8002]
    assert len(words) == total
    struct.pack_into(f"<{total}H", exe, a3, *words)
    report["memcard_full"] = total


def submenu_center(exe, exe_orig, disc, enc, report):
    import engine_patch

    if disc not in SUBMENU:
        return
    n_lines = 0
    for off, n, lines in SUBMENU[disc].values():
        o = struct.unpack_from(f"<{n}H", exe_orig, off)
        assert sum(1 for x in o if x in (0x8000, 0x8002)) >= len(lines), f"하위 창 문자열 구조가 다르다 — {off:#x}"
        words = []
        for k, (lead, txt) in enumerate(lines):
            words += _line_words(enc, lead, txt) + [0x8002 if k == len(lines) - 1 else 0x8000]
        assert len(words) <= n, f"하위 창 문자열이 자리({n}워드)를 넘는다 — {off:#x} {len(words)}"
        assert len(words) <= len(o)
        # 중간 줄의 종결은 원본 위치와 달라도 된다(순차 읽기) — 단 마지막이 목록 끝이어야 한다
        struct.pack_into(f"<{len(words)}H", exe, off, *words)
        n_lines += len(lines)
    titles = {}
    for k, (lead, txt) in DETAIL_TITLES[disc].items():
        titles[k] = _line_words(enc, lead, txt) + [0x8002]
    used = engine_patch.apply_detail_titles(exe, disc, titles)
    # 전투 「얻은 경험치」 제목 — 앞 반각 공백 둘(마스터 10-11: 제목 전체를 한 칸 가까이 오른쪽으로 — 반 칸 공백 하나로는 아직 왼쪽으로 치우쳤다) · R2 꼬리 문자열(`engine_patch.apply_exp_title`)
    sp = enc(" ")[0]
    _, term = exetext.raw_string(bytes(exe_orig), 0xA12AC)
    used += engine_patch.apply_exp_title(exe, disc, [sp, sp] + list(enc("얻은 경험치")) + [term], used)
    report["submenu_center"] = n_lines
    report["detail_titles"] = used


def reinsert_names(exe, disc, table, report):
    """실행파일 낱말 표에 고유명사 정본을 넣는다. 표가 없는 구역은 **길이 고정**이라 건너뛴다."""
    cm = textenc.charmap(disc)
    words = dict(glossary.flat(disc))
    tables = exetext.scan_tables(bytes(exe), cm) + exetext.detached_tables(bytes(exe), disc)
    seen = set()
    # 표가 안 가리키는 문자열 — 표 재구성이 풀을 다시 쓰기 **전에** 원본에서 모은다(빈틈의 닻은 안 움직인다).
    import dump_names

    reg0 = sorted(dump_names.REGIONS[disc].items())
    gaps_by_region = {
        st: exetext.gap_strings(bytes(exe), tables, st, reg0[i + 1][0] if i + 1 < len(reg0) else st + 0x400)
        for i, (st, kd) in enumerate(reg0)
        if kd in ("item", "spell", "monster", "place", "rank", "menu")
    }
    # 고정폭 칸(인물 이름) — 표가 없어 자리째 바꾼다. 넘치면 원문 그대로 두고 센다.
    for off, n_words, codes in exetext.fixed_slots(bytes(exe), disc):
        jp = textenc.decode(codes, disc)
        kr = words.get(jp)
        if not kr:
            continue
        seen.add(jp)
        if kr == jp:
            continue
        try:
            exetext.write_fixed_slot(exe, off, n_words, hangul_map.encode(kr, disc, table))
            report["names"] += 1
        except KeyError:
            report["skipped_names"] += 1
        except exetext.ExeTextError:
            report["over_budget"] += 1
    panel = exetext.PANEL.get(disc)
    for t in tables:
        tbl, base, n = t["table"], t["base"], t["n"]
        if panel and panel[0] <= base + max(struct.unpack_from(f"<{n}H", bytes(exe), tbl)) < panel[1]:
            continue  # 월드맵 패널 풀 — 표 재구성(칸 채움 `0xFFFF`)이 제어 열을 깬다. 아래 `panel_pass` 가 제자리로 바꾼다
        if disc == "ed3" and tbl == exetext.ITEM_TABLE:
            # 🔴 빈 이름 항목(구분용 더미 — 표 85·86·102~104)은 제 꼬리 16B(0 여덟 + 종결)를 안 쓴다. 86 은 칸 사이에 끼어 칸 왼쪽 여유를 막으므로
            #    빈 문자열(표 0 번 자리)로 돌려 그 18B 를 아래 칸(`POOL_LEFT_SLACK`)에 돌려준다 — 정본 띄어쓰기(「광명의 지팡이」)가 들어갈 자리(마스터 11-28).
            struct.pack_into("<H", exe, tbl + 2 * 86, 0)
        ents = struct.unpack_from(f"<{n}H", bytes(exe), tbl)
        cur, krs, changed = [], [], 0
        for x in ents:
            codes, term0 = exetext.raw_string(bytes(exe), base + x)
            codes = codes or []
            jp = textenc.decode(codes, disc)
            kr = words.get(jp)
            if kr:
                seen.add(jp)
            if kr and kr != jp:
                try:
                    # 종결이 0x0000 이고 바로 뒤에 접미 문자열이 이어 붙는 이름(「サフィー」+「第２巻」)은 이름 끝에 띄어쓰기를 둔다 — 0 은 폭이 없어 안 두면 「사피제2권」으로 붙는다(10-28)
                    nxt = struct.unpack_from("<H", bytes(exe), base + x + 2 * (len(codes) + 1))[0] if term0 == exetext.TERM_ZERO else None
                    sep = [table[" "]] if nxt is not None and not exetext.is_term(nxt) and not kr.endswith(" ") else []
                    enc_kr = hangul_map.encode(kr, disc, table)
                    if len(enc_kr) + len(sep) > len(codes):  # 칸(원문 글자 수)을 넘으면 띄어쓰기를 안 둔다 — 넘치면 접미 문자열을 덮는다
                        sep = []
                    cur.append(enc_kr + sep)
                    krs.append(kr)
                    changed += 1
                    continue
                except KeyError:
                    report["skipped_names"] += 1
            cur.append(codes)
            krs.append(None)
        if not changed:
            continue
        # 🔴 예산을 넘으면 **그 칸 안에서** 띄어쓰기 → 긴 것 순으로 되돌린다 — 표 하나를 통째로
        #    버리면 이름 133개가 같이 날아간다. 되돌린 자리는 원문 그대로 남고 개수를 찍는다.
        orig = []
        for x in ents:
            codes, _ = exetext.raw_string(bytes(exe), base + x)
            orig.append(codes or [])
        back = fit_chunks(bytes(exe), t, ents, cur, krs, orig, disc, table, report)
        changed -= back
        report["over_budget"] += back
        over = sorted(
            (i for i in range(n) if len(cur[i]) > len(orig[i])),
            key=lambda i: len(orig[i]) - len(cur[i]),
        )
        while True:
            try:
                new, _ = exetext.rebuild(bytes(exe), tbl, base, n, cur)
                break
            except exetext.ExeTextError:
                if not over:
                    new = None
                    break
                i = over.pop(0)
                cur[i] = orig[i]
                changed -= 1
                report["over_budget"] += 1
        if new is None:
            report["over_budget"] += changed
            continue
        exe[:] = bytearray(new)
        report["names"] += changed
    if panel:
        panel_grow(exe, disc, table, words, report, panel)
        panel_pass(exe, disc, table, words, seen, report, panel)
    # 🔴 **표가 안 가리키는 문자열(빈틈의 닻)** — 월드맵 장소 패널 「ディーネ / シャリネ」 따위. 자리·길이를 못 바꾸니 **제자리**로,
    #    우리 표기가 원문보다 짧거나 같을 때만 넣는다. 넘치는 것은 원문 그대로 남기고 `gap_long` 으로 센다(옮길 포인터를 못 찾았다).
    import dump_names

    reg = sorted(dump_names.REGIONS[disc].items())
    for i, (start, kind) in enumerate(reg):
        if kind not in ("item", "spell", "monster", "place", "rank", "menu"):
            continue
        end = reg[i + 1][0] if i + 1 < len(reg) else start + 0x400
        if panel and panel[0] <= start < panel[1]:
            continue  # 패널 풀은 `panel_pass` 가 이미 다뤘다
        for off, codes, term in gaps_by_region.get(start, []):
            jp = textenc.decode(codes, disc)
            kr = words.get(jp)
            if jp in ("その１", "その２", "その３"):
                # 「剣士教本」+0+「その１」 — 접미는 정본 아이템 값(「검사교본 1」)에서 이름 몫을 뺀 나머지(「 1」)다. 원문에 「第N巻」이 없으니 「제N권」을 안 붙인다(10-28)
                full = glossary.lookup_shared(disc, "剣士教本 " + jp, "item")
                head = words.get("剣士教本", "")
                if full and head and full.startswith(head):
                    # 🔴 앞 공백을 뺀다(마스터 11-07 「검사교본과 숫자가 너무 떨어져 있다」) — 이름 뒤 종결 0 이 한 칸을 차지해(목록·대사 모두) 접미 앞 공백까지 두면 두 칸 벌어진다.
                    #    접미 뒤 채움 공백(`pad_code`)은 보이지 않는다 — 결과는 「검사교본 1」(정본 꼴, 한 칸)
                    kr = "".join(chr(0xFF10 + int(c)) if c in "123456789" else c for c in full[len(head) :].lstrip(" "))  # 전각 숫자(마스터 11-28)
            if not kr or kr == jp:
                continue
            try:
                enc_kr = hangul_map.encode(kr, disc, table)
                if len(enc_kr) > len(codes) and " " in kr:  # 칸이 모자라면 띄어쓰기부터 뺀다(표 칸과 같은 순서)
                    enc_kr = hangul_map.encode(kr.replace(" ", ""), disc, table)
                    report["gap_squeezed"] = report.get("gap_squeezed", 0) + 1
                if len(enc_kr) > len(codes):
                    # 정본 값이 칸에 안 들어간다 — 정본에 `원문@월드맵`(칸 때문에 줄인 꼴)이 있으면 그걸 쓴다(마스터 10-08 판정: 재배치가 안 되면 제안 값)
                    short = glossary.lookup_shared(disc, jp + "@월드맵", "place")
                    if short:
                        enc_kr = hangul_map.encode(short, disc, table)
                        report["gap_short"] = report.get("gap_short", 0) + 1
                numbered = jp in ("その１", "その２", "その３")
                # 🔴 번호 접미(「검사교본 1」)는 이름과 접미 사이 종결 0 이 **전각 한 칸(12px)** 공백으로 그려져 틈이 넓다(마스터 11-08 「띄어쓰기는 반각」 —
                #    11-07 에 앞 공백만 뺐으나 0 칸이 그대로). 그 0 을 **반각 공백 코드**로 바꾸면 6px 이 된다(헤드리스 도구 목록 대조 확인).
                #    접미 뒤 채움 공백도 반각 둘(12px)이라 「1 ⎵⎵ 인가?」 로 넓었다 — 숫자 접미는 종결 뒤 0 채움으로 바꿔 화면엔 안 그린다.
                if numbered:
                    prev = struct.unpack_from("<H", exe, off - 2)[0]
                    if prev != exetext.TERM_ZERO:
                        raise SystemExit(f"🔴 번호 접미 앞 코드가 0 이 아니다: {prev:#x} @ {off - 2:#x}")
                    struct.pack_into("<H", exe, off - 2, table[" "])
                exetext.write_in_place(exe, off, codes, term, enc_kr, pad_code=None if numbered else table.get(" "))
                seen.add(jp)
                report["names"] += 1
                report["gap_put"] = report.get("gap_put", 0) + 1
            except KeyError:
                report["skipped_names"] += 1
            except exetext.ExeTextError as e:
                if "넘는다" not in str(e):
                    raise  # 원본이 달라졌다 — 빈틈의 닻이 움직였다(구조 가정이 깨졌다)
                report.setdefault("gap_long", []).append((jp, kr))
    # 🔴 이름+접미 한 문자열(「사피」+0+「제N권」) — 이름 칸(원문 4글자)을 못 채운 만큼 채움 0 이 전각 칸으로 그려져 「사피⎵⎵⎵제9권」 처럼 벌어진다
    #    (마스터 11-09 「사피도 권수 사이에 공백이 많아」). 0 을 전부 걷고 이름·접미 사이에 반각 공백 코드 하나만 둔다 — 종결 뒤는 0 채움(화면에 안 그린다).
    for t in tables:
        tbl, base, n = t["table"], t["base"], t["n"]
        if disc != "ed3" or tbl != exetext.ITEM_TABLE:
            continue
        for idx, x in enumerate(struct.unpack_from(f"<{n}H", bytes(exe), tbl)):
            a = base + x
            if idx not in exetext.SERIES_IDX:  # 표 번호로 가른다 — 앞 칸이 길어지면 이름 문자열이 밀려 원판 주소로는 못 찾는다(107 이 2B 밀렸다)
                continue
            w, k = [], a
            while True:
                c = struct.unpack_from("<H", exe, k)[0]
                w.append(c)
                k += 2
                if c == exetext.TERM_FFFF or len(w) > 40:
                    break
            if w[-1] != exetext.TERM_FFFF or w[0] == 0:
                continue
            sp = table[" "]
            # 🔴 사피 제N권 · 검사교본 N 표기 통일(마스터 11-28): 이름 + 반각 공백 하나 + 접미, **숫자 1~9 는 전각**. 이름·접미 사이 0(전각 한 칸으로 그려져
            #    「사피    제２권」 처럼 벌어지고 목록 창은 거기서 이름을 끊는다)은 공백 코드 하나로, 반 칸 글리프 묘기(제1권 꼴)는 쓰지 않는다 — 「제」 뒤 숫자가 잘렸다.
            out = []
            for c in w[:-1]:
                c = sp if c == 0 else c
                if c == sp and out and out[-1] == sp:
                    continue
                ch = cm.get(c)
                out.append(table[chr(0xFF10 + int(ch))] if ch and ch in "123456789" else c)
            while out and out[-1] == sp:
                out.pop()
            if out and out[0] == sp:
                out.pop(0)
            new = out + [exetext.TERM_FFFF]
            if new != w[: len(new)] or any(w[len(new) :]):
                struct.pack_into(f"<{len(w)}H", exe, a, *(new + [0] * (len(w) - len(new))))
                report["series_tight"] = report.get("series_tight", 0) + 1
    # 🔴 **표가 없는 구역은 아직 못 넣는다** — 화면에 일본어가 남는다는 뜻이라 세어서 알린다.
    #    (그 구역은 길이 고정이라, 우리 표기가 원문과 글자 수가 같을 때만 넣을 수 있다.)
    report["names_left"] = sorted(set(words) - seen)
    return report


def check_names_left(disc, report):
    """🔴 **사전 낱말이 실행파일에서 일본어로 남는 것**을 승인 목록(`names_left_<disc>.json`)에 묶는다 — 새 구멍은 빌드를 세운다.

    F7(`check_jp_left`)은 우리 문안(번역 정본·UI·사전 값)만 본다 — **구운 실행파일에 그 낱말이 실제로 들어갔는지는 안 본다.** 그 분모 밖에서
    월드맵 장소 패널(`ディーネ`·`シャリネ`)이 일본어로 남았다(마스터 실기 10-08). 이제 `names_left`(표·빈틈·고정칸 어디에도 못 넣은 것)와
    제자리에 안 들어간 것(`gap_long`)이 승인 밖으로 늘면 실패다. 목록에서 줄어드는 건 자유(고치면 지운다).
    """
    p = os.path.join(common.ROOT, f"names_left_{disc}.json")
    if not os.path.exists(p):
        return
    with open(p, encoding="utf-8") as f:
        ok = set(json.load(f)["approved"])
    now = set(report.get("names_left", [])) | {j for j, _ in report.get("gap_long", [])}
    new = sorted(now - ok)
    if new:
        raise SystemExit(
            f"🔴 사전 낱말이 일본어로 남는다(승인 밖) {len(new)}: {' · '.join(new[:12])}\n"
            f"   표·제자리 어디에도 못 넣었다 — 들어가게 고치거나(자리·길이), 마스터 승인 뒤 {os.path.basename(p)} 에 올린다."
        )


def sweep(d, keep):
    """🔴 **칸에는 이미지 하나만 남긴다**(유저 확정 2026-09-04).

    빌드가 끝날 때마다 이 칸의 다른 이미지를 지운다 — 정상·시험(`(TEST)`)·실패(`*.failed`)·
    다른 디스크 것까지 전부. 남겨 두면 **낡은 것을 정상으로 오해하고 조사하는** 이 레포의
    단골 사고가 난다(실측 2026-09-04: 한 칸에 넷 1.9GB 가 쌓여 있었다).
    ⚠ 지우는 건 **성공한 뒤**다. 실패하면 옛 이미지가 남아야 손에 아무것도 없는 상태를 면한다.
    """
    keep = {os.path.abspath(p) for p in keep}
    gone = []
    for name in os.listdir(d):
        f = os.path.join(d, name)
        if os.path.abspath(f) in keep or not os.path.isfile(f):
            continue
        if not name.endswith((".bin", ".cue", ".iso", ".img", ".failed", ".part")):
            continue
        os.remove(f)
        gone.append(name)
    return gone


MOVIE_ARCHIVES = {"M01": "/M01.DAT", "M02": "/M02.DAT"}  # 오프닝+타이틀 · 엔딩+크레딧


def movie_swap(disc, out):
    """🔬 **검증 전용** — 동영상 아카이브를 통째로 갈아 **부팅 직후 엔딩을 본다**.

        ED_BUILD_TAG=ps1-ed3-ending-qa ED_MOVIE_SWAP=M01=M02 python3 tools/build.py --disc ed3 --test

    ps1-ed1+2 는 동영상 EXE 넷이 물리 크기까지 같아 자리를 그대로 맞바꿨다. ED3 는
    `M01.DAT`(오프닝+타이틀, 3,682,304B)·`M02.DAT`(엔딩+크레딧, 2,365,440B) 크기가 달라
    **같은 조건은 아니다** — 그런데 `write_user_data` 가 원본 길이만큼만 쓰고 자리 전체를
    안 지우므로, **작은 쪽을 큰 쪽 자리에 얹는 건 된다**(M02 가 M01 보다 작아 방향이 맞다,
    반대는 안 된다). emucap 실측(2026-09-15, `M01=M02`): 부팅 후 첫 내레이션부터 **엔딩
    내레이션 → 크레딧 롤**까지 재생됐다 — 화면 문안이 엔딩 내레이션(`ENDDATA1.BIN` 계열
    그림 캡션) 특유의 과거형 회고체였다. ⚠ 타이틀 화면을 구성하는 단계(M01 전용
    `DATA5.BIN` 자리)에서 한 프레임 깨진 그림이 지나갔다 — M02 에 그 멤버가 없어서고,
    **진행을 막지는 않는다**(그 뒤로도 계속 돈다). 반대 방향(`M02=M01`)은 큰 걸 작은 자리에
    얹는 셈이라 **안 해 봤다** — 자리를 넘는지부터 다시 재야 한다.

    🔴 **`src` 는 `FINAL`(이미 구운 이미지)에서 읽는다** — originals 가 아니다. 우리가 옮긴
    한국어 엔딩 문안(그림 속 글자 포함)이 이미 빌드에 구워져 있으므로, 그걸 그대로 봐야
    검증이 된다. originals 에서 읽으면 미번역 일본어를 보게 된다(첫 실험에서 실수로 그랬다).
    🔴 배포 빌드에 절대 켜지 않는다. 환경변수라 커밋물에 안 남고, 꼬리표를 갈라 짓는다.
    """
    spec = os.environ.get("ED_MOVIE_SWAP", "")
    pairs = [kv.split("=", 1) for kv in spec.split(",") if "=" in kv]
    if not pairs:
        return
    fs = common.iso_files(disc)
    for dst, src in pairs:
        assert dst in MOVIE_ARCHIVES and src in MOVIE_ARCHIVES, (
            f"모르는 동영상 아카이브: {dst}={src}"
        )
        dst_lba, _dst_size = fs[MOVIE_ARCHIVES[dst]]
        src_lba, src_size = fs[MOVIE_ARCHIVES[src]]
        data = common.read_lba(disc, src_lba, src_size, path=out)  # 이미 구운 FINAL 에서
        with open(out, "r+b") as f:
            n = common.write_user_data(f, disc, dst_lba, bytes(data), label=f"🔬 {dst} ← {src}")
        print(f"  🔬 동영상 구획 교체: {dst}(LBA {dst_lba}) ← {src} — 섹터 {n}")


def sectors(n):
    return (n + common.USER_SIZE - 1) // common.USER_SIZE


def verify_image(disc, built, fs, exe_lba, exe_size, arcs, dirpos, resized):
    """🔴 구운 이미지를 **다시 읽어** 검산한다 — 「썼다」와 「다시 읽힌다」는 다르다.

    ① 파일 목록·LBA 가 원본과 같고, 크기는 재배치한 아카이브만 새 값이다.
    ② 원본과 섹터 단위로 비교해 **바뀐 섹터가 선언한 자리(실행파일 · 쓴 아카이브 · 고친 디렉터리 레코드)뿐**이다 — 무변경 구간 대조.
    ③ 쓴 아카이브를 이미지에서 되읽어 새 바이트와 같다.
    """
    tree, _ = common.iso_tree(built)
    if set(tree) != set(fs):
        raise SystemExit(f"🔴 이미지 검산: 파일 목록이 달라졌다 — {sorted(set(tree) ^ set(fs))[:5]}")
    for path, (lba, size) in fs.items():
        want = resized.get(path, size)
        if tree[path] != (lba, want):
            raise SystemExit(f"🔴 이미지 검산: {path} 이 {tree[path]} (기대 {(lba, want)})")
    allowed = set(range(exe_lba, exe_lba + sectors(exe_size)))
    for path in arcs:
        lba, size = fs[path]
        allowed |= set(range(lba, lba + sectors(max(size, resized.get(path, size)))))
    allowed |= {dirpos[p][0] for p in resized}
    changed = set()
    sz = common.SECTOR
    with open(common.orig_bin(disc), "rb") as fo, open(built, "rb") as fb:
        lba = 0
        while True:
            a1, b1 = fo.read(sz * 256), fb.read(sz * 256)
            if not a1 and not b1:
                break
            if len(a1) != len(b1):
                raise SystemExit("🔴 이미지 검산: 이미지 길이가 달라졌다")
            if a1 != b1:
                for k in range(len(a1) // sz):
                    if a1[k * sz : (k + 1) * sz] != b1[k * sz : (k + 1) * sz]:
                        changed.add(lba + k)
            lba += len(a1) // sz
    stray = sorted(changed - allowed)
    if stray:
        raise SystemExit(f"🔴 이미지 검산: 선언 안 된 섹터 {len(stray)}곳이 바뀌었다 — {stray[:8]}")
    for path, data in arcs.items():
        lba, _ = fs[path]
        got = common.read_lba(disc, lba, len(data), path=built)
        if got != data:
            raise SystemExit(f"🔴 이미지 검산: {path} 을 되읽은 것이 쓴 것과 다르다")
    print(f"  ✅ 이미지 검산 — 바뀐 섹터 {len(changed):,} 전부 선언한 자리 · 재배치 {len(resized)}개(디렉터리 크기 갱신) · 되읽기 {len(arcs)}파일")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disc", choices=common.DISC_NAMES, default="ed3")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--test",
        action="store_true",
        help="🔴 시험 빌드 — 폰트 자리를 전부 빌린다(안 옮긴 문안이 깨진다). 배포물이 아니다",
    )
    a = ap.parse_args()
    common.verify_source(a.disc)

    canon, speakers_blocked = script_canon.load_effective(a.disc)  # 번역 정본 + 정본 speaker 로 채운 화자명
    if a.test:
        # 🔴 시험 빌드 — 「지금 보려는 것만 제대로 나오면 된다」. 안 옮긴 문안은 깨진다.
        #    자리가 닭·달걀이라(대사를 옮겨야 한자가 물러난다) 이게 없으면 초반에
        #    **아무것도 화면에서 확인할 수 없다.**
        need = list(hangul_map.EXTRA) + hangul_map.needed_chars(a.disc)
        table, short = hangul_map.assign(a.disc, hangul_map.test_slots(a.disc), chars=need)
        if short:
            print(f"  ⬜ 시험 빌드에서도 자리가 모자라다 {len(short)}자")
    elif not os.path.exists(hangul_map.map_path(a.disc)):
        raise SystemExit(
            f"⏭ {a.disc}: 글리프 자리 정본이 없다 — 쓸 수 있는 자리가 모자라 아직 못 박았다.\n"
            f"   `--test` 로 시험 빌드는 지금도 구울 수 있다(배포물은 아니다)."
        )
    else:
        table = hangul_map.load(a.disc)
    report = {
        "members": 0,
        "slack": 0,
        "names": 0,
        "skipped": 0,
        "skipped_names": 0,
        "over_budget": 0,
    }

    # 굽을 글자 — 대사 + 낱말에 실제로 쓰인 것만
    chars = set()
    for lines in canon.values():
        for row in lines.values():
            chars.update(row["kr"])
    for kr in glossary.flat(a.disc).values():
        chars.update(kr)
    for row in uitext.load(a.disc).values():
        chars.update(row["kr"])
    chars |= set(font.KAGI)  # 대사 「」 반 칸 글리프
    chars |= set(josa_rt.baked_glyphs())  # 런타임 조사 글리프는 대사에 안 나와도 굽는다
    chars |= set(hangul_map.DEBUG_MENU_CHARS)  # 디버그 줄 이름 전용 글자(전각 Ｕ·챕)도 굽는다
    chars = {c for c in chars if c in table}

    gfx_files, gfx_arcs = graphics.apply(a.disc)
    fs = common.iso_files(a.disc)
    exe_lba, exe_size = fs[font.FONTS[a.disc]["exe"]]
    exe = bytearray(common.read_lba(a.disc, exe_lba, exe_size))
    baked = bake_font(exe, a.disc, chars, table)
    items = list(glossary.load(a.disc)["categories"].get("item", {}).values())
    rev = {ch: c for c, ch in textenc.charmap(a.disc).items()}
    digit_codes = {d: rev[chr(0xFF10 + int(d))] for d in "0123456789"}  # 전각 숫자 자리(원본)
    josa = josa_rt.runtime(table, items, digit_codes) if a.disc == "ed3" else None
    engine = None if os.environ.get("ED_NO_ENGINE") else engine_patch.apply(exe, a.disc, table, josa=josa)  # 안 B 타일 합성 — 그 디스크에 패치가 있으면(ED_NO_ENGINE=1 은 test-* 이분 탐색 전용)
    debug_note = None
    if common.DEBUG:  # 🔴 시험 빌드 전용 — 스위치 없이 구운 이미지는 이 줄을 안 지난다(꼬리표 test-*·debug 는 common 이 강제)
        import debugpatch

        debug_note = debugpatch.apply(exe, a.disc, os.environ.get("ED_DEBUG_MAP", ""))
    menu_note = None
    NO_DM = bool(os.environ.get("ED_NO_DEBUG_MENU"))  # 🔴 시험 전용(꼬리표 test-*) — 메뉴 BGM 회귀 이분 탐색용: 디버그 메뉴 전체를 끈다
    if a.disc == "ed3" and not NO_DM:  # 🔴 디버그 메뉴(마스터 11-27 — 제품에 기본으로): 조우·벽·속도 스텁 훅 + 시작 코드(복사기). 메뉴 본체는 UI 글 검증 뒤에 심는다
        import debug_menu

        menu_note = debug_menu.apply(exe)
    exe_orig = bytes(exe)
    enc = lambda kr: hangul_map.encode(kr, a.disc, table)
    ui_put, ui_skip = uitext.apply(exe, a.disc, enc)
    report["skipped"] += ui_skip
    pool_pl = None
    if a.disc in poolpack.LAYOUT:
        # 읽을거리 풀(메모·검사교본·사피) — 재배치 + 사전 압축 + 펼침 훅. 정본 글자 = 되읽은 글자를 곧바로 대조한다.
        pre_pool = bytes(exe)
        pool_enc = lambda kr: uitext.ui_codes(enc, kr.translate(KAGI_TR))  # 본문 창은 대사창과 같은 24×4 — 「」『』 반각(규칙 1-2, 마스터 10-27)
        pool_rows = uitext.pool_rows(a.disc)
        try:
            pool_pl = poolpack.apply(exe, a.disc, pool_rows, pool_enc)
        except poolpack.PoolPackError as e:
            raise SystemExit(f"🔴 읽을거리 풀 재배치 실패: {e}")
        bad = poolpack.verify(bytes(exe), pre_pool, a.disc, pool_rows, pool_enc, pool_pl)
        if bad:
            raise SystemExit("🔴 읽을거리 풀 되읽기가 정본과 다르다:\n  " + "\n  ".join(bad[:10]))
        report["skipped"] += len(pool_pl["skipped"])
        # 🔴 뒤 단계(낱말 재삽입·빈틈 닻 등)가 풀 영역을 덮으면 되읽기가 조용히 깨진다 — 지금 모습을 찍어 두고 끝에서 대조한다
        pool_snap = {
            (p["table"], p["end"]): bytes(exe[p["table"] : p["end"]]) for p in poolpack.LAYOUT[a.disc]["pools"]
        }
    reinsert_names(exe, a.disc, table, report)
    fit_name_widths(exe, exe_orig, a.disc, report)
    # 🔴 불변식 — 월드맵 패널 풀의 **제어 코드 열이 원판과 같다**(글자만 바뀌었다). 어기면 패널이 비거나 줄이 밀린다(마스터 실기 10-08).
    if a.disc in exetext.PANEL:
        problems = exetext.panel_structure_problems(exe_orig, bytes(exe), *exetext.PANEL[a.disc])
        if problems:
            raise SystemExit("🔴 월드맵 패널 구조가 원판과 다르다:\n  " + "\n  ".join(problems[:10]))
        problems = exetext.panel_width_problems(bytes(exe), *exetext.PANEL[a.disc], enc(" ")[0], tile_hook.PANEL_ROW_PX)
        if problems:
            raise SystemExit("🔴 월드맵 패널 줄 폭이 칸(72px)을 넘는다(글자 간격 11px 로도):\n  " + "\n  ".join(problems[:10]))
    # 🔴 불변식 — 구운 UI 글이 정본과 같은가(공백 빼고). 낱말 재포장이 표를 같이 쓰므로 그 뒤에 본다.
    lost = uitext.lost_text(exe_orig, bytes(exe), a.disc, enc)
    if lost:
        raise SystemExit("🔴 UI 글 소실:\n  " + "\n  ".join(lost[:10]))
    if pool_pl:
        for (lo, hi), snap in pool_snap.items():
            if bytes(exe[lo:hi]) != snap:
                raise SystemExit(f"🔴 읽을거리 풀 영역 {lo:#x}~{hi:#x} 을 뒤 단계가 덮었다 — 낱말 재삽입·빈틈 닻의 범위를 확인")
    square_center(exe, exe_orig, a.disc, enc, report)  # lost_text 가 글을 본 뒤에 덮는다(가운데 정렬)
    yesno_center(exe, exe_orig, a.disc, enc, report)
    yes_label_center(exe, exe_orig, a.disc, enc, report)
    submenu_center(exe, exe_orig, a.disc, enc, report)
    item_verbs(exe, exe_orig, a.disc, enc, report)
    memcard_full_lines(exe, exe_orig, a.disc, enc, report)
    if a.disc == "ed3" and not NO_DM:  # 디버그 메뉴 본체 — UI 글 검증이 끝난 뒤에 심는다(그래야 5번째 줄 라벨이 정본 검사에 안 걸린다)
        import debug_menu

        menu_note = f"{menu_note} · {debug_menu.apply_menu(exe, enc)}"
    arcs = reinsert_script(a.disc, canon, table, report)
    for path, data in gfx_arcs.items():  # 그림이 든 파일도 같이 쓴다
        arcs.setdefault(path, data)
    title_font_n, title_font_arcs = patch_title_font.apply(a.disc, base_arcs=arcs)
    arcs.update(title_font_arcs)  # 그림 위에 문자열을 얹는다(같은 M01.DAT 일 수 있다)
    ce_note = None
    if a.disc == "ed3":  # 장 끝 띠 제목(「…おわり」·「次章…」) 한글화 — 시트·ANM 다시 쓰기(`chapter_end.py`)
        import chapter_end

        ce_note = chapter_end.apply(a.disc, arcs)
        print(f"  🖼 장 끝 띠 {len(ce_note)}장 — 타일 사용 " + " ".join(f"{n}:{u}/{p}" for n, u, p in ce_note))
    if a.disc == "ed3":  # 장 끝 지명 라벨 한글화 — 글자 타일·AM3 라벨 칸 워드(`place_labels.py`)
        import place_labels

        pl_note = place_labels.apply(a.disc, arcs)
        print("  🏷 장 끝 지명 라벨 " + " · ".join(f"{n}: " + ", ".join(f"{j}→{k}" for j, k in r["labels"].items()) for n, r in pl_note))
    gt4000_note = None
    if a.disc == "ed3" and os.environ.get("ED_GT4000") == "1":  # 🔴 시험 빌드 전용(꼬리표 test-*) — 스위치 없으면 이 줄을 안 지난다
        import gt4000_patch

        gt4000_note = gt4000_patch.apply(a.disc, arcs)
        print(f"  🧪 {gt4000_note}")

    if a.test:
        check_names_left(a.disc, report)
    lines = sum(len(v) for v in canon.values())
    skipped = report["skipped"] + report["skipped_names"]
    left = report.get("names_left", [])
    print(
        f"{a.disc}: 대사 {lines:,}줄 / 멤버 {report['members']} (남는 자리 {report['slack']:,}B) · "
        f"낱말 {report['names']}/{report['names'] + len(left)} · UI {ui_put} · "
        f"그림 {gfx_files} · 글리프 {baked}"
    )
    print(f"  엔진: {engine or '⏭ 패치 없음 (공백도 12px)'}")
    if pool_pl:
        st = pool_pl["stats"]
        print(
            f"  읽을거리 풀: 사전 {st['dict']}항목 · 코드 {st['raw_codes']:,}→{st['comp_codes']:,} · "
            f"풀1 {st['pools'][0][1]:,}/{st['pools'][0][0]:,}B · 풀2 {st['pools'][1][1]:,}/{st['pools'][1][0]:,}B (꼬리 {st['tail']}B 포함 영역)"
        )
    if title_font_n:
        print(f"  타이틀 폰트: SLPS_012.01 BIOS 리다이렉트 · M01.DAT 문자열 {title_font_n}")
    if a.test:
        print("  🔴 **시험 빌드다** — 안 옮긴 문안은 엉뚱한 글자로 나온다. 배포물이 아니다.")
    if menu_note:
        print(f"  🔧 디버그 메뉴 — {menu_note}")
    if debug_note:
        print(f"  ⚠ 디버그 빌드 — 새 게임이 {debug_note} 에서 시작한다(플레이어·파티 없음, 맵 구경 모드). 제품 이미지가 아니다.")
    if left:
        print(f"  ⬜ 아직 못 넣는 낱말 {len(left)} (표가 없는 구역 — 길이 고정)")
    if report.get("gap_put") or report.get("gap_long"):
        long_ = report.get("gap_long", [])
        print(f"  ✅ 빈틈의 닻(표가 안 가리키는 문자열) 제자리 {report.get('gap_put', 0)}(띄어쓰기 뺌 {report.get('gap_squeezed', 0)} · 정본의 줄인 꼴 {report.get('gap_short', 0)}) · ⬜ 원문보다 길어 못 넣은 것 {len(long_)}")
        if long_:
            print("     " + " · ".join(f"{j}→{k}" for j, k in long_[:12]))
        print("     " + " · ".join(left[:10]))
    if report.get("squeezed"):
        print(f"  ⬜ 칸 예산 때문에 뺀 띄어쓰기 {report['squeezed']} (이름은 들어갔다) — {report.get('squeezed_names')}")
    if speakers_blocked or report.get("auto_over") or report.get("auto_wrap"):
        print(
            f"  ⬜ 화자명(정본 speaker): 길이 고정 멤버라 못 넣은 이름 {speakers_blocked} · "
            f"멤버 예산 초과로 건너뛴 멤버 {report.get('auto_over', 0)} · 칸 예산 초과 이름 {report.get('auto_wrap', 0)}\n"
            f"     (일본어로 남는다 — 이벤트 VM 해독·꼬리 재배치 전까지)"
        )
    if report["over_budget"]:
        print(
            f"  ⬜ 칸 예산을 넘어 되돌린 낱말 {report['over_budget']} (원문 그대로 남는다)\n"
            f"     ⚠ 표기를 줄이거나, 같은 칸의 다른 이름을 줄여 자리를 만든다."
        )
    if skipped:
        print(
            f"  ⬜ 글리프 자리가 없어 건너뛴 것 — 대사 {report['skipped']} · 낱말 "
            f"{report['skipped_names']} (원문 그대로 남는다)\n"
            f"     ⚠ 대사를 더 옮기면 한자가 물러나 자리가 는다 → `hangul_map.py --freeze`"
        )
    if a.dry_run:
        print("(dry-run)")
        return 0

    # 🔴 F9 — 쓰기 집합 게이트: 이 빌드가 쓰는 파일은 **선언된 것뿐**이다(조용히 남의 파일을 쓰는 사고를 막는다).
    unexpected = sorted(p for p in arcs if not any(re.fullmatch(pat, p) for pat in ALLOWED_WRITES[a.disc]))
    if unexpected:
        raise SystemExit(f"🔴 선언 안 된 파일에 쓰려 했다: {unexpected[:5]} — ALLOWED_WRITES 를 확인한다")
    # 무변경 구간 — PS-EXE 헤더(0x800B: t_addr·크기·진입점)는 어떤 패치도 안 건드린다. 쓰기 통로가 즉시 막는다.
    common.IMMUTABLE[(a.disc, exe_lba, exe_size)] = [("PS-EXE 헤더", 0, font.EXE_HDR, "fixed")]
    os.makedirs(common.BUILD_DIR, exist_ok=True)
    out = common.build_bin(a.disc)
    suffix = " (DEBUG)" if common.DEBUG else " (TEST)"  # 🔴 디버그 이미지는 파일 이름이 달라 메모리카드(.mcr)도 따로 쓴다 — 마스터 세이브가 덮이지 않게
    if a.test:  # 이름으로 갈라 둔다 — 시험물을 정상으로 오해하는 사고가 이 레포의 단골이다
        out = out.replace(".bin", suffix + ".bin")
    tmp = out + ".part"
    shutil.copyfile(common.orig_bin(a.disc), tmp)
    _, dirpos = common.iso_tree(common.orig_bin(a.disc))
    resized = {}
    try:
        with open(tmp, "r+b") as f:
            n = common.write_user_data(f, a.disc, exe_lba, bytes(exe), label="실행파일")
            for path, data in sorted(arcs.items()):
                lba, osize = fs[path]
                if sectors(len(data)) != sectors(osize):
                    # 🔴 섹터 수가 바뀌면 뒤 파일을 옮겨야 한다 — 그건 이 빌드가 안 한다(`arcpack` 이 미리 막는다).
                    raise SystemExit(f"🔴 {path}: 섹터 수가 {sectors(osize)}→{sectors(len(data))} 로 바뀐다")
                n += common.write_user_data(f, a.disc, lba, data, label=path)
                if len(data) != osize:  # 재배치로 길어진 아카이브 — ISO 디렉터리의 파일 크기만 고친다(섹터 수는 같다)
                    n += common.set_file_size(f, a.disc, *dirpos[path], len(data), label=f"{path} 디렉터리 레코드")
                    resized[path] = len(data)
    except Exception:
        os.replace(tmp, out + ".failed")  # 🔴 실패한 빌드는 산출물을 무효화한다
        raise
    try:
        verify_image(a.disc, tmp, fs, exe_lba, exe_size, arcs, dirpos, resized)
        if a.disc == "ed3":  # 🔴 이미지 전체 잔존 — 정본 밖에 원문이 남았나(기준선 `image_residue_baseline.json` 보다 늘면 선다)
            import check_image_residue as residue_gate

            up, _down = residue_gate.judge(residue_gate.scan(tmp), residue_gate.load_baseline())
            if up:
                raise SystemExit("🔴 이미지 잔존 — 알려진 자리 밖에 원문 런이 남았다:\n  " + "\n  ".join(up[:20]))
    except Exception:
        os.replace(tmp, out + ".failed")
        raise
    if a.disc == "ed3" and not NO_DM:  # EXE 를 이미지 끝으로 옮겨 적재 크기를 늘리고 디버그 메뉴 코드를 싣는다(exe_relocate.py 머리말)
        import debug_menu
        import exe_relocate

        r = exe_relocate.relocate(tmp, a.disc, debug_menu.WARP_BLOB, debug_menu.EXTRA)
        print(f"  🔧 EXE 재배치 — ED3.EXE → LBA {r[0]} · {r[1]:,}B · 이미지 {r[2]:,}섹터")
        if os.environ.get("ED_SHEET_INJECT"):  # 디버그 파티용 인물 그림 시트를 서장 구역 파일에 미리 넣는다(sheet_inject.py — 시험 전용, 제품 칸 반영은 마스터 판정 뒤)
            import sheet_inject

            for sp in os.environ["ED_SHEET_INJECT"].split(","):  # 예: /SCE0/SC000.DAT,/SCE2/SC200.DAT (1 이면 서장만)
                sp = "/SCE0/SC000.DAT" if sp == "1" else sp
                r = sheet_inject.inject(tmp, a.disc, sp)
                print(f"  🔧 시트 주입 — {sp} → LBA {r[0]} · {r[1]:,}B · 멤버 {len(r[2])}개 · 이미지 {r[3]:,}섹터")
    os.replace(tmp, out)
    cue = common.build_cue(a.disc)
    if a.test:
        cue = cue.replace(".cue", suffix + ".cue")
    common.write_cue(cue, os.path.basename(out))
    common.write_build_manifest(a.disc, "kr", out)
    movie_swap(a.disc, out)
    dropped = sweep(common.BUILD_DIR, {out, cue})
    print(f"바뀐 섹터 {n:,}\n→ {out}")
    if dropped:
        print(f"  🧹 낡은 산출물 {len(dropped)}개를 지웠다 — " + " · ".join(sorted(dropped)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
