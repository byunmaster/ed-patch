"""전투 데이터 컨테이너 — 몬스터 레코드(이름 포함)를 뜯고 되쓴다.

씬 컨테이너(`containers.py`)와 **형식이 다르다**:

    씬   rel 1,252~1,620  디렉터리 5B 항목 `id, src(2), 풀린길이(2)` + 0xFF 끝
    전투 rel 162~209      디렉터리 4B 항목 `src(2), 풀린길이(2)` — **끝 표시가 없다.**
                          디렉터리 길이는 첫 항목의 src 가 준다(src[0] − 0x6000 = 디렉터리 바이트 수).

블록을 풀면 **64B 몬스터 레코드**가 이어지고 `FF FF FF FF` 로 끝난다. 뒤에는 전투 코드와
씬 문법 문구(「…が現れた。」)가 붙는다. 레코드 뒷칸 16B 가 이름이다 —
`이름 06` + 00 패딩으로, 화자 레코드(`sysstrings.read_speakers`)·HUD 지명과 같은 꼴이다.

⚠ 되쓰기는 **풀린 길이를 안 바꾼다**(레코드가 고정폭이라 이름칸만 갈아 끼운다). 압축 크기는
바뀌므로 컨테이너를 다시 깐다 — 그래서 `pack()` 이 디렉터리까지 새로 쓴다.
"""

import itertools
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import common
import lz
import messages as M

BASE = 0x6000  # 컨테이너가 올라가는 논리 주소
REC = 64  # 몬스터 레코드
NAME_OFF, NAME_LEN = 48, 16
LOAD_ADDR = 0xC400  # 전투 블록이 올라가는 논리 주소(간접 이름 주소의 기준, 실측)
SPAN = 8 * common.USER  # 컨테이너 하나가 차지하는 칸(8섹터 간격, 실측)
CONTAINERS = (162, 170, 178, 186, 194, 202)
EXPECT = {"containers": 6, "blocks": 100, "records": 259, "names": 224}


def parse(rel: int) -> list[dict]:
    """컨테이너 하나 → 블록 목록. 형태가 안 맞거나 하나라도 안 풀리면 예외."""
    raw = common.track_data(rel, 8)
    dl = (raw[0] | raw[1] << 8) - BASE
    if dl <= 0 or dl % 4 or dl > 0x200:
        raise ValueError(f"rel {rel}: 디렉터리 길이 {dl} 가 이상하다")
    ents = [(raw[i] | raw[i + 1] << 8, raw[i + 2] | raw[i + 3] << 8) for i in range(0, dl, 4)]
    blocks = []
    for src, ln in ents:
        out, used = lz.decode(raw[src - BASE :], ln)
        blocks.append({"src": src, "len": ln, "packed": used, "data": out})
    return blocks


def _name(data: bytes, nm: bytes) -> tuple[str, int | None, str] | None:
    """이름칸 → (글자, 간접 대상 offset|None, 간접 뒤에 붙은 꼬리).

    긴 이름은 칸(16B)에 안 들어가므로 `23 주소(2)` **간접**으로 둔다. 주소 기준은 블록이
    올라가는 $C400(실측: 블록 안 +0x255 ↔ $C655). 간접 뒤에 개체 꼬리가 붙는다 —
    「<긴 이름>Ａ」 꼴이라 이어 붙여 읽고, 되쓸 땐 **대상 문자열만** 갈아 끼운다.
    """
    out, ind, tail = "", None, ""
    i = 0
    while i < len(nm):
        c = nm[i]
        if c == 0x06:
            return out, ind, tail
        if c == 0x23:
            off = (nm[i + 1] | nm[i + 2] << 8) - LOAD_ADDR
            if not 0 <= off < len(data) or ind is not None:
                return None
            try:
                seg = data[off:].split(b"\x06")[0].decode("cp932")
            except UnicodeDecodeError:
                return None
            out += seg
            ind = off
            i += 3
            continue
        if c < 0x24 or nm[i + 1] < 0x20:
            # 이름칸이 아니다 — 긴 이름을 담아 두는 칸을 레코드로 오독한 것이다(실측 rel 186 blk9)
            return None
        try:
            ch = nm[i : i + 2].decode("cp932")
        except UnicodeDecodeError:
            return None
        out += ch
        if ind is not None:
            tail += ch
        i += 2
    return None


def records(data: bytes) -> list[dict]:
    """블록 앞머리의 64B 레코드 표 — `FF FF FF FF` 앞까지."""
    out = []
    for a in range(0, len(data) - REC + 1, REC):
        if data[a : a + 4] == b"\xff\xff\xff\xff":
            break
        r = _name(data, data[a + NAME_OFF : a + NAME_OFF + NAME_LEN])
        if r is None:
            break
        name, ind, tail = r
        out.append({"off": a, "jp": name, "ind": ind, "tail": tail})
    return out


def scan() -> list[dict]:
    return [{"rel": rel, "blocks": parse(rel)} for rel in CONTAINERS]


def names() -> dict[str, list[tuple[int, int, int]]]:
    """JP 이름 → [(rel, 블록 index, 레코드 offset)…]"""
    out: dict[str, list[tuple[int, int, int]]] = {}
    for c in scan():
        for bi, b in enumerate(c["blocks"]):
            for r in records(b["data"]):
                out.setdefault(r["jp"], []).append((c["rel"], bi, r["off"]))
    return out


def pack(blocks: list[dict]) -> bytes:
    """블록들 → 컨테이너 바이트(디렉터리 + LZ). 원본과 같은 순서로 깐다."""
    dl = len(blocks) * 4
    body = bytearray()
    dirbuf = bytearray()
    for b in blocks:
        enc = lz.encode(b["data"])
        dirbuf += (BASE + dl + len(body)).to_bytes(2, "little") + len(b["data"]).to_bytes(
            2, "little"
        )
        body += enc
    out = bytes(dirbuf) + bytes(body)
    if len(out) > SPAN:
        raise ValueError(f"컨테이너가 {len(out)}B — 칸 {SPAN}B 를 넘는다")
    return out


def check() -> dict:
    cs = scan()
    nb = sum(len(c["blocks"]) for c in cs)
    nr = sum(len(records(b["data"])) for c in cs for b in c["blocks"])
    nm = names()
    got = {"containers": len(cs), "blocks": nb, "records": nr, "names": len(nm)}
    if got != EXPECT:
        raise SystemExit(f"분모가 달라졌다: {got} ≠ {EXPECT}")
    return got


if __name__ == "__main__":
    import sys as _sys

    common.verify_originals()
    print("전투 컨테이너", check())
    if "--check" not in _sys.argv:  # 목록은 원문이라 게이트에선 안 찍는다
        for jp, where in sorted(names().items()):
            print(f"  {jp}  \u00d7{len(where)}")


# ─── 표기 · 되쓰기 ──────────────────────────────────────────────────────────
def _norm(s: str) -> str:
    """사전 대조용 정규화. PCE 는 장음을 `－`(전각 하이픈)로 적고 사전엔 반각 가나 표기가 섞여 있다."""
    s = unicodedata.normalize("NFKC", s)
    for a, b in (("-", "ー"), ("−", "ー"), ("―", "ー"), (" ", ""), ("・", "")):
        s = s.replace(a, b)
    return s


def kr_names(extra: dict[str, str] | None = None) -> tuple[dict[str, str], list[str]]:
    """JP 이름 → 우리 표기. 몬스터·인물은 `shared/canon` nouns, 역할군 호칭은 `shared/canon`(speaker), `extra` 가 덮어쓴다.

    Ａ~Ｄ·♀♂ 꼬리는 개체 구분이라 표기에서 그대로 살린다 — 사전엔 밑말만 있다.
    """
    import canon  # shared/ — 고유명사(정본 안 nouns)·역할군 호칭(speaker)

    g = canon.nouns("ed1")["categories"]
    idx: dict[str, str] = {}
    for cat in ("monster", "person"):
        for k, v in g[cat].items():
            idx.setdefault(_norm(k), v)
    for k, v in canon.table("speaker", "ed1").items():
        idx.setdefault(_norm(k), v)
    # 🔴 `원문@4칸` = PCE 몬스터 이름 칸(화자 머리·로그가 8B = 4글자에서 자른다)용 줄인 꼴(마스터 11-23 「PCE 만 붙여쓰기」, 정본 033223d88) — 있으면 풀 꼴을 덮는다.
    for cat in ("monster", "person"):
        for k, v in g[cat].items():
            base, _, slot = k.partition("@")
            if slot == "4칸":
                idx[_norm(base)] = v
    for k, v in (extra or {}).items():
        idx[_norm(k)] = v
    out, missing = {}, []
    for jp in names():
        hit = idx.get(_norm(jp))
        if hit is None and jp and jp[-1] in "ＡＢＣＤ♀♂":
            base = idx.get(_norm(jp[:-1]))
            # 마스터 11-08: 개체 구분 Ａ~Ｄ 는 **원판 전각**(12px) — 10-10 의 ASCII 반각 판정을 대체(「C에게」가 너무 붙어 「O에게」처럼 보였다.
            # 원판 이름 170개가 전부 전각이고 계산상 전각도 넘침 0). ED_LATIN=ascii 로 옛 반각(시험용).
            tail = chr(ord(jp[-1]) - 0xFEE0) if (os.environ.get("ED_LATIN") == "ascii" and jp[-1] in "ＡＢＣＤ") else jp[-1]
            hit = None if base is None else base + tail
        if hit is None:
            missing.append(jp)
        else:
            out[jp] = hit
    return out, sorted(missing)


MOVED_COUNT = [0]  # 옮겨 실은 문구 총수(영향 범위 보고용)
STRUCT_RECS: list[tuple[int, int, bytes, bytes]] = []  # (컨테이너 rel, 블록 번호, 원본 데이터, 새 데이터) — 구조 대조(structure.verify_battle)용


# 이름 칸도 `msg=True` 로 쓴다(10-21): 안 그러면 이름 안의 공백이 전각(12px)으로 나가 「큰  독개구리A에게」처럼 벌어진다 — 문구 안의 같은 이름(「큰 독개구리의 무리가」)은 반각(4px)이라 둘이 어긋났다.
# 🔴 보스 전투 음성(11-18 마스터 「사이레스 쓰면 바로 아크담 음성이 나와」 — 자막 없이 빈 창): 전투 스크립트의 나레이션 분기가
#   `LDA $C04C · BNE on · [OFF: 메시지 표시] · BRA end · on: JSR $5F4A · JSR $5815 +4B(음성) · LDX·LDY · JSR $5BD7(타이머) · 음성 정리` 꼴이라
#   나레이션 ON 이면 음성만 내고 메시지(자막)를 건너뛴다(rel 170 블록0 아크담 · 186 블록1 · 194 블록3). 마스터 10-05 「나레이션과 무관하게 자막」 —
#   같은 48B 안에서 「ON 이면 저장+음성 시작 → **메시지 표시(키 대기)** → ON 이면 음성 정리+복원」 으로 다시 짠다(타이머 대기 없음 — 읽는 동안 음성이 나간다).
VOICE_GATE = re.compile(
    rb"\xad\x4c\xc0\xd0\x0d(\xa9.\x85\x10\xa9.\x85\x11\x20\x76\x5b)\x80\x1e\x20\x4a\x5f\x20\x15\x58(....)\xa2.\xa0.\x20\xd7\x5b"
    rb"(\xa9\xff\x85\x6c\x20\x6b\x58\x20\x9d\x58\x20\x5e\x5f)",
    re.DOTALL,
)
VOICE_SITES = {(170, 0), (186, 1), (194, 3)}


SCHED_ENTRY = 0x9F3C  # 상주부(`narration_gates._resident_asm`) `sched` — 전역 시각표 자동 넘김. 테스트가 같은 값임을 본다
AUTO_FLAG_ADDR = 0x5FFD  # 자막 모드 표시(`narration_gates.AUTO_FLAG`) — 안전하게 끄는 데 쓴다
WAIT_FRAMES = 0x5BD7  # 「X+Y×256 프레임 기다려라」 코루틴 대기
STOP_TAIL = b"\x20\x5e\x5f"  # 음성 정리 끝 `JSR $5F5E`


def voice_timing(rel: int) -> tuple[int, list[int]] | None:
    """보스 전투 음성 한 곳의 편집기 시각(`script/voice_timing.json` 의 `btl<rel>`) → (첫 쪽 열림 프레임, 쪽마다 닫힘 프레임 — 음성 시작에서 잰다). 없으면 None."""
    import narration_gates as G

    items = G.timing_overrides().get(f"btl{rel}")
    if not items:
        return None
    openf = 0
    closes: list[int] = []
    for i, it in enumerate(items):
        if isinstance(it, list):
            if i == 0 and it[0] is not None:
                openf = round(float(it[0]) * 60)
            it = it[1]
        closes.append(round(float(it) * 60))
    return openf, closes


def voice_rewrite(m: "re.Match[bytes]", stubs: tuple[int, int] | None = None) -> bytes:
    """`VOICE_GATE` 한 곳의 고쳐 쓴 바이트(같은 길이, 남는 칸은 NOP).

    `stubs=(s1, s2)` 가 있으면(편집기 시각이 있는 곳) 음성 시작 바로 뒤 `JSR s1`(전역 시각표 시작 + 첫 쪽 열림 대기)과 음성 정리 끝 `JSR $5F5E` → `JSR s2`(자막 모드 끄기)를 끼운다
    — 쪽 자동 넘김·음성 중 키 막기는 대사 엔진이 이미 갖고 있다(나레이션 ON 자막 모드, `narration_gates.auto_hook`)."""
    msg, inline, stop = m.group(1), m.group(2), m.group(3)
    if stubs is None:
        out = (
            b"\xad\x4c\xc0\xf0\x0a\x20\x4a\x5f\x20\x15\x58" + inline  # ON 이면 저장 + 음성 시작
            + msg  # 메시지(자막) — 나레이션과 무관
            + b"\xad\x4c\xc0\xf0\x0d" + stop  # ON 이면 음성 정리 + 복원
        )
    else:
        assert stop.endswith(STOP_TAIL), stop.hex()
        s1, s2 = stubs
        out = (
            b"\xad\x4c\xc0\xf0\x0d\x20\x4a\x5f\x20\x15\x58" + inline + b"\x20" + s1.to_bytes(2, "little")
            + msg
            + b"\xad\x4c\xc0\xf0\x0d" + stop[: -len(STOP_TAIL)] + b"\x20" + s2.to_bytes(2, "little")
        )
    return out + b"\xea" * (m.end() - m.start() - len(out))


def voice_tail(rel: int, base: int) -> tuple[bytes, int, int] | None:
    """블록 꼬리에 붙일 스텁·표 — (바이트, s1, s2) · `base` = 꼬리가 놓일 주소. 시각이 없으면 None.
    s1: 인터럽트 막고 MPR4 에 상주부 뱅크 0x6B → `sched`(A·X = 표 주소) → 복원 → 첫 쪽 열림까지 대기(`$5BD7`).
    s2: 자막 모드 표시 끄기(표를 다 못 쓴 경우의 안전) → 원래 `$5F5E`. 표 = 쪽 수 + 쪽마다 닫힘 프레임(16비트)."""
    t = voice_timing(rel)
    if t is None:
        return None
    openf, closes = t
    s1 = base
    wait = bytes([0xA2, openf & 255, 0xA0, openf >> 8, 0x4C, *WAIT_FRAMES.to_bytes(2, "little")]) if openf else b"\x60"
    n_s1 = 20 + len(wait)
    s2 = s1 + n_s1
    tbl = s2 + 6
    stub1 = bytes([0x08, 0x78, 0x43, 0x10, 0x48, 0xA9, 0x6B, 0x53, 0x10, 0xA9, tbl & 255, 0xA2, tbl >> 8, 0x20, *SCHED_ENTRY.to_bytes(2, "little"), 0x68, 0x53, 0x10, 0x28]) + wait
    stub2 = bytes([0x9C, *AUTO_FLAG_ADDR.to_bytes(2, "little"), 0x4C, *STOP_TAIL[1:]])
    table = bytes([len(closes)]) + b"".join(c.to_bytes(2, "little") for c in closes)
    assert len(stub1) == n_s1 and len(stub2) == 6
    return stub1 + stub2 + table, s1, s2


GATE_TIMED = re.compile(rb"\xad\x4c\xc0\xf0\x0d\x20\x4a\x5f\x20\x15\x58.{4}\x20\x00\x00", re.DOTALL)  # 시각이 있는 곳의 자리표시(`JSR $0000`) 포함 꼴


def voice_subtitle(data: bytearray, rel: int, bi: int, errors: list[str]) -> int:
    """보스 전투 음성 분기를 자막 우선으로 고쳐 쓴다. 고친 곳 수. 편집기 시각이 있으면 스텁 호출 자리(`JSR $0000`)를 둔다 — 꼬리 주소는 `voice_finish` 가 채운다."""
    n = 0
    timed = voice_timing(rel) is not None and (rel, bi) in VOICE_SITES
    for m in list(VOICE_GATE.finditer(bytes(data))):
        data[m.start() : m.end()] = voice_rewrite(m, (0, 0) if timed else None)
        n += 1
    if (rel, bi) in VOICE_SITES and n != 1:
        errors.append(f"전투 음성 분기 rel{rel} blk{bi}: 기대 1곳, 찾은 {n}")
    return n


def voice_finish(data: bytearray, rel: int, bi: int, errors: list[str]) -> None:
    """메시지 옮기기가 끝난 뒤 — 블록 꼬리에 스텁·표를 붙이고 호출 자리(`JSR $0000` 둘)에 주소를 채운다."""
    if (rel, bi) not in VOICE_SITES or voice_timing(rel) is None:
        return
    m = GATE_TIMED.search(bytes(data))
    if m is None:
        errors.append(f"전투 음성 스텁 자리 rel{rel} blk{bi}: 못 찾음")
        return
    tail, s1, s2 = voice_tail(rel, LOAD_ADDR + len(data))
    g = m.start()
    # 호출 자리 둘: 음성 시작 뒤 JSR(= 패턴 끝 3B) · 음성 정리 끝 JSR(그 뒤 `LDA $C04C·BEQ` 의 stop 끝) — 둘째는 `20 00 00` 을 게이트 끝에서 찾는다
    data[m.end() - 2 : m.end()] = s1.to_bytes(2, "little")
    k = bytes(data).find(b"\x20\x00\x00", m.end())
    if k < 0 or k - g > 64:
        errors.append(f"전투 음성 스텁 자리 rel{rel} blk{bi}: 둘째 호출 자리 없음")
        return
    data[k + 1 : k + 3] = s2.to_bytes(2, "little")
    data += tail


def patch_blocks(
    rel: int, kr: dict[str, str], table, errors: list[str]
) -> tuple[list[dict], int, int]:
    """컨테이너 하나의 블록들에 우리 이름·문구를 박는다. (블록, 이름 칸 수, 문구 수)"""
    import font

    blocks = parse(rel)
    msgs = _msgs()
    hit = 0
    nmsg = 0
    for bi, b in enumerate(blocks):
        data = bytearray(b["data"])
        targets: dict[int, str] = {}
        for r in records(bytes(data)):
            name = kr.get(r["jp"])
            if not name:
                continue
            if r["ind"] is not None:
                # 간접이면 **대상 문자열**을 갈아 끼운다 — 칸에는 주소와 꼬리가 그대로 남는다.
                base = name[: len(name) - len(r["tail"])] if r["tail"] else name
                if len(r["tail"]) > 1:
                    # 🔴 꼬리가 개체 기호 한 글자(Ａ~Ｄ·♀♂)가 아니라 **말 하나**(「…ゾンビＡ」)면 「일본어 꼬리 길이만큼 뒤를 자른다」가 틀린다
                    #    (실측 10-20: 「자데인좀비A」에서 4자를 잘라 대상이 「자데」가 되고 꼬리 「ゾンビＡ」는 일본어로 남았다 — 짝 표가 잡았다).
                    #    밑말(대상)의 우리 표기를 같은 밑말의 개체 이름(「…Ａ」)에서 따고, 나머지를 꼬리로 칸에 다시 쓴다.
                    jp_base = r["jp"][: len(r["jp"]) - len(r["tail"])]
                    kb = next((v[:-1] for k, v in kr.items() if k.startswith(jp_base) and len(k) == len(jp_base) + 1 and k[-1] in "ＡＢＣＤ♀♂"), None)
                    if kb and name.startswith(kb) and name != kb:
                        base = kb
                        enc_tail = font.encode(name[len(kb) :], table, msg=True) + b"\x06"
                        old_tail = len(r["tail"].encode("cp932")) + 1
                        if len(enc_tail) > old_tail:
                            errors.append(f"이름 꼬리 「{name[len(kb):]}」 {len(enc_tail)}B > {old_tail}B (rel{rel} +{r['off']:04X})")
                        else:
                            at = r["off"] + NAME_OFF + 3
                            data[at : at + old_tail] = enc_tail + b"\0" * (old_tail - len(enc_tail))
                            hit += 1
                old = targets.setdefault(r["ind"], base)
                if old != base:
                    errors.append(f"간접 이름 충돌 rel{rel} +{r['ind']:04X}: {old} vs {base}")
                continue
            enc = font.encode(name, table, msg=True) + b"\x06"
            if len(enc) > NAME_LEN:
                errors.append(f"몬스터 「{r['jp']}」→「{name}」 {len(enc)}B > {NAME_LEN}B")
                continue
            a = r["off"] + NAME_OFF
            data[a : a + NAME_LEN] = enc + b"\0" * (NAME_LEN - len(enc))
            hit += 1
        for off, base in targets.items():
            room = len(bytes(data[off:]).split(b"\x06")[0]) + 1
            enc = font.encode(base, table, msg=True) + b"\x06"
            if len(enc) > room:
                errors.append(f"긴 이름 「{base}」 {len(enc)}B > {room}B (rel{rel} +{off:04X})")
                continue
            # 새 이름 종단 뒤 원문 가나 꼬리는 0 으로(안 읽히는 찌꺼기가 압축을 먹는다 — 컨테이너 칸이 빠듯하다)
            data[off : off + room] = enc + bytes(room - len(enc))
            hit += 1
        voice_subtitle(data, rel, bi, errors)
        moved: list[dict] = []
        nmsg += patch_msgs(data, msgs, table, errors, f"rel{rel} blk", moved, f"{rel}:{bi}")
        check_moved(bytes(data), moved, errors, f"rel{rel} blk")
        voice_finish(data, rel, bi, errors)
        MOVED_COUNT[0] += len(moved)
        STRUCT_RECS.append((rel, bi, bytes(b["data"]), bytes(data)))
        b["data"] = bytes(data)
    return blocks, hit, nmsg


def apply(f, table, touched, extra: dict[str, str] | None = None) -> dict:
    """이름칸을 제자리로 갈아 끼우고 컨테이너를 다시 깐다(풀린 길이는 안 바뀐다)."""
    from shared.disc import mode1

    kr, missing = kr_names(extra)
    if missing:
        raise ValueError("몬스터 표기 미등재: " + " · ".join(missing))
    MOVED_COUNT[0] = 0
    STRUCT_RECS.clear()
    errors: list[str] = []
    n = 0
    m = 0
    for rel in CONTAINERS:
        blocks, hit, nmsg = patch_blocks(rel, kr, table, errors)
        if not (hit or nmsg):
            continue
        n += hit
        m += nmsg
        nsec = (max(b["src"] - BASE + b["packed"] for b in parse(rel)) - 1) // common.USER + 1
        new = pack(blocks)
        # ⚠ 칸은 **원본이 쓰던 섹터 수**다 — 로더가 그만큼만 읽으므로 넘기면 조용히 잘린다.
        room = nsec * common.USER
        if len(new) > room:
            errors.append(f"rel {rel} 컨테이너 {len(new)}B > 칸 {room}B({nsec}섹터)")
            continue
        lba = common.T2_SECTOR + rel
        mode1.write_at(
            f,
            lba,
            common.USER * 8,
            0,
            new,
            label=f"battle rel{rel}",
            expect=common.track_data(rel, 8)[: len(new)],
        )
        for i in range((len(new) - 1) // common.USER + 1):
            touched.append((lba + i, 1))
    if errors:
        raise ValueError("전투 이름 " + str(len(errors)) + "건:\n  " + "\n  ".join(errors))
    return {"monsters": n, "msgs": m, "moved": MOVED_COUNT[0]}


def verify(iso: Path, table, extra: dict[str, str] | None = None) -> int:
    """구운 이미지에서 전투 컨테이너를 다시 풀어 **의도한 블록과 바이트로** 대조한다.

    이름을 글자로 되읽지 않는 이유: 우리 코드(리드 F0~F8)는 SJIS 가 아니라 이름 파서가 못 읽는다.
    블록 전체를 바이트로 대조하면 파서 없이도 「푼 결과가 뜻대로인가」가 닫힌다.
    """
    raw = iso.read_bytes()
    kr, _ = kr_names(extra)
    checked = 0
    for rel in CONTAINERS:
        want, hit, _ = patch_blocks(rel, kr, table, [])
        if not hit:
            continue
        cont = b"".join(
            raw[(common.T2_SECTOR + rel + i) * common.RAW + 16 : (common.T2_SECTOR + rel + i) * common.RAW + 16 + common.USER] for i in range(8)  # ⚠ `raw[a:][:n]` 은 뒷부분을 매번 복사한다(54×8번 = 22초)
        )
        dl = (cont[0] | cont[1] << 8) - BASE
        ents = [
            (cont[i] | cont[i + 1] << 8, cont[i + 2] | cont[i + 3] << 8) for i in range(0, dl, 4)
        ]
        if len(ents) != len(want):
            raise ValueError(f"rel {rel}: 되읽은 블록 {len(ents)} ≠ {len(want)}")
        for (src, ln), w in zip(ents, want, strict=True):
            got, _ = lz.decode(cont[src - BASE :], ln)
            if got != w["data"]:
                raise ValueError(f"rel {rel} src{src:04X}: 되읽은 블록이 뜻과 다르다")
            checked += 1
    return checked


TOKEN = re.compile(r"\{([0-9A-F]{2})\}")


def _msgs() -> dict[str, str]:
    f = common.GAME_DIR / "script" / "sys" / "battle.json"
    return json.loads(f.read_text()).get("messages", {}) if f.exists() else {}


def _positional() -> dict[str, dict]:
    """자리별 문안 — 같은 일본어 조각이 한 블록 안 여러 자리에 있어(열쇠 공유) 한 문맥만 다르게 써야 할 때: `{"<rel>:<블록>:<오프셋 4자리 16진>": {"key": 열쇠, "t": 문안}}`.
    열쇠가 그 자리의 원문과 같을 때만 쓴다(원문이 바뀌면 조용히 안 먹는 대신 이 검사가 잡는다)."""
    f = common.GAME_DIR / "script" / "sys" / "battle.json"
    return json.loads(f.read_text()).get("positional", {}) if f.exists() else {}


# 블록이 자랄 수 있는 상한 — **전투 화면에서 잰 값**(2026-09-06, 슬라임전 뱅크 0x74 덤프).
# 블록은 +0x400 에 풀리고, 그 위로 게임이 실제로 쓰는 첫 자리가 **+0x0B00** 이다(그 사이 1,340B 는
# 전투 내내 0). 🔴 정적으로 「원본에서 0 이 아닌 첫 자리」로 잡았던 가설은 +0xF0A(2,826B)라
# **1,000B 나 헐거웠다** — 「0 이니 빈 자리」가 계약이 아니라는 걸 또 확인했다.
# ⚠ 잰 것은 **한 전투**다. 더 큰 전투가 +0x0B00 아래를 더 쓰면 여기가 좁아진다 — QA 에서 다시 잰다.
SAFE_UNPACKED = 0x0B00 - 0x400


def _tokens_ok(kr_tok: list[str], jp_tok: list[str]) -> bool:
    """우리 제어코드 = 원문 제어코드에서 `01` 몇 개를 뺀 것(차례 그대로)."""
    it = iter(jp_tok)
    for t in kr_tok:
        for j in it:
            if j == t:
                break
            if j != "01":
                return False
        else:
            return False
    return all(j == "01" for j in it)


def patch_msgs(
    data: bytearray,
    msgs: dict[str, str],
    table,
    errors: list[str],
    where: str,
    moved: list | None = None,
    ctx: str = "",
) -> int:
    """전투 문구를 갈아 끼운다. **자리를 안 옮기고**, 넘치면 `0F` 로 블록 꼬리에 잇는다.

    자리에 들어가면 제자리에 쓴다. 넘치면 원래 자리엔 `0F <주소>` 셋만 남기고 **문안 전체**를
    블록 끝에 덧붙인다. 블록의 풀린 길이는 디렉터리가 들고 있어 우리가 늘릴 수 있다.

    🔴 **원작은 전투 문구에서 이 문법을 사실상 안 쓴다**(2026-09-07 전수, pc98 중계로 다시 셈).
    원작 전투 블록의 `0F` 173개 중 **문구 본문의 옵코드 자리에 선 것은 0**이고, 뒤 2B 가 그 블록
    안 주소로 읽히는 건 둘(rel 194 blk#12)뿐인데 **우리가 손대는 단위 밖**이다.
    ⇒ 그러니 「원작도 쓴다」가 아니라 **「화면에서 도는 걸 봤다」가 유일한 근거**다 —
    「슬라임이 나타났다.」가 이 경로로 들어가 인게임에 떴다(`docs/img/battle-appear-kr.png`).
    ⚠ 확인된 건 **등장 문구 계열**이다. 다른 계열(데미지·승리·주문)은 호출 자리가 달라
    **화면으로 따로 봐야 한다.** 안 보고 늘리면 pc98 이 사흘을 태운 그 자리다.

    ⚠ 꼬리(원래 자리의 남은 바이트)는 **0 으로 지운다**(10-07 — 처음엔 「못 본 참조가 가리켜도 그 자리만
    일본어」라며 원문을 남겼는데, 전량 번역에서 그 죽은 원문이 컨테이너 칸을 넘겼다). 최악은 「그 자리만 빈 글」이다.
    """
    import font
    from sysbuild import encode_tokens

    n = 0
    ind_offs = {r["ind"] - LOAD_ADDR for r in records(bytes(data)) if r["ind"] is not None}
    pos = _positional()
    for u in msg_units(bytes(data)):
        key = msg_key(u["body"])
        kr = msgs.get(key)
        at = f"{ctx}:{u['off']:04X}"
        if at in pos:
            if pos[at]["key"] != key:
                errors.append(f"{where} +{u['off']:04X} 자리별 문안의 열쇠가 그 자리 원문과 다르다 — 원문이 바뀌었나")
            else:
                kr = pos[at]["t"]
        if not kr:
            continue
        jp_tok = TOKEN.findall(render(u["body"]))
        # `{01}`(줄바꿈)은 우리 문안에서 뺄 수 있다 — 로그는 어절 줄바꿈이 런타임에서 접는다(마스터 09-27·09-30).
        #   남긴 `{01}` 과 다른 제어코드는 원문과 같은 차례여야 한다.
        if not _tokens_ok(TOKEN.findall(kr), jp_tok):
            errors.append(f"{where} +{u['off']:04X} 「{kr}」 제어코드가 원문과 다르다 {jp_tok}")
            continue
        if u["term"] == 0x0A and kr[-1:] in (".", "!", "?"):
            # 마스터 11-20 「왔다!게일에게」 — 0A 종단은 뒤 문구가 같은 줄에 바로 붙는다(원판도 같음). 문장 끝 부호 뒤에 공백 하나를 둔다
            #   (줄 끝 13칸이면 런타임 어절 줄바꿈이 그 공백에서 접고 먹는다).
            kr += " "
        enc = encode_tokens(kr, table, msg=True)
        if u["term"] is not None:
            enc += bytes([u["term"]])
        if u.get("back") is not None:  # 머리 + 점프 문구 — 늘 블록 끝으로 옮기고 끝에서 원래 흐름(꼬리 단위의 끝 바이트)으로 되돌아간다
            if len(data) + len(enc) + 3 > SAFE_UNPACKED:
                errors.append(f"{where} +{u['off']:04X} 「{kr}」 블록이 자란다 — 상한 {SAFE_UNPACKED}B")
                continue
            tgt = LOAD_ADDR + len(data)
            data += enc + bytes([0x0F, u["back"] & 0xFF, u["back"] >> 8])
            data[u["off"] : u["off"] + 3] = bytes([0x0F, tgt & 0xFF, tgt >> 8])
            data[u["off"] + 3 : u["off"] + u["room"]] = bytes(u["room"] - 3)
            n += 1
            continue
        if simple_unit(data, u, ind_offs):
            # 🔴 **단순 읽기 종단**(`04` 화자 이름 칸 · `06` 이름 문자열)은 인터프리터가 아니라 **종단까지 글자만 읽는 루틴**이 읽는다 — `0F` 점프를 못 따라가
            #   「규리게스」 뒤에 점프 바이트가 글자로 찍혔다(10-21 「규리게스게」). 이 단위는 **종단을 글 바로 뒤에 두고** 제자리에 쓴다(원문 찌꺼기는 종단 뒤라 안 읽힌다).
            if len(enc) <= u["room"]:
                gap = u["room"] - len(enc)
                if u["off"] not in ind_offs:
                    # 🔴 화자 이름 칸 `1F 이름 04` 의 종단 04 는 **명령 흐름 안**이다 — 뒤에 `01`·대사가 이어진다(10-21 「규리게스」 뒤 대사가 안 나왔다: 04 를 앞당기고 0 으로
                    #   채우자 `00`(끝) 에서 멈췄다). 종단을 원래 자리에 두고 **앞을 반각 공백으로 채운다**(글자 뒤라 안 보인다). 이름 문자열(`06`)은 종단에서 읽기가 끝나 0 채움으로 된다.
                    if gap % 2:
                        errors.append(f"{where} +{u['off']:04X} 「{kr}」 화자 칸 빈틈 {gap}B 가 홀수 — 반각 공백(2B)으로 못 채운다")
                        continue
                    enc = enc[:-1] + font.HALF_SPACE * (gap // 2) + enc[-1:]
                    gap = 0
                data[u["off"] : u["off"] + u["room"]] = enc + bytes(gap)
                n += 1
                continue
            errors.append(f"{where} +{u['off']:04X} 「{kr}」 이름 칸이 {len(enc)}B > {u['room']}B (단순 읽기 문자열은 옮길 수 없다)")
            continue
        blen0 = len(u["body"])  # 원래 본문 길이 — 종단 바이트(있으면)는 data[off + blen0] 에 산다
        enc_nt = enc[:-1] if u["term"] is not None else enc  # 종단 없는 글
        if len(enc_nt) == blen0:  # 딱 맞는다 — 종단은 제자리 것
            data[u["off"] : u["off"] + blen0] = enc_nt
            n += 1
            continue
        if len(enc_nt) + 3 <= blen0:
            # 🔴 **짧으면 종단을 앞당겨 쓰지 않는다**(10-21) — 앞당긴 종단 뒤에 원문 찌꺼기(「…あげた。」 꼬리)가 남아 그대로 읽혀
            #   「!! 다!!」가 찍혔다(아지발 비명). 글 뒤에 `0F` 로 **원래 종단 자리**로 건너뛴다(옮겨 싣는 쪽과 같은 꼴). 남은 칸은 0.
            back = LOAD_ADDR + u["off"] + blen0
            data[u["off"] : u["off"] + blen0] = enc_nt + bytes([0x0F, back & 0xFF, back >> 8]) + bytes(blen0 - len(enc_nt) - 3)
            if moved is not None:
                moved.append({"off": u["off"], "tgt": None, "blen": blen0, "term": u["term"], "tail_end": u["off"] + len(enc_nt)})
            n += 1
            continue
        # 넘친다 — `0F` 로 잇는다
        if u["room"] < 3:
            errors.append(
                f"{where} +{u['off']:04X} 「{kr}」 자리가 {u['room']}B 라 0F 도 못 넣는다"
            )
            continue
        assert u["term"] is not None, f"{where} +{u['off']:04X} 흐르는 단위를 옮길 수 없다"
        blen = len(u["body"])
        # 🔴 옮긴 글은 **끝나고 원래 흐름으로 되돌아와야 한다**(10-21). 종단 바이트(`01`·`0A`·`1F` …)는 문장 끝이 아니라 **다음 바이트로 이어지는
        #   제어코드**다 — 원문은 종단 뒤에 `0A`·`02`(이름 자리)·다음 문구가 이어진다. 종단까지 꼬리로 옮기면 흐름이 **꼬리에 덧붙인 다음
        #   문구**로 새서 ① 뒤 문구에서 이름(`02`)이 빠지고(「는 싹 지워졌다.」) ② 엉뚱한 조각이 끼었다(아지발전 「!! 다!!」).
        #   그래서 종단 바이트는 **제자리에 남기고**, 꼬리는 종단 없이 쓰고 `0F` 로 그 종단 바이트에 되돌린다(`back` 단위와 같은 꼴).
        if len(data) + len(enc) + 3 > SAFE_UNPACKED:
            errors.append(
                f"{where} +{u['off']:04X} 「{kr}」 블록이 {len(data) + len(enc) + 3}B 로 자란다"
                f" — 상한 {SAFE_UNPACKED}B"
            )
            continue
        tgt = LOAD_ADDR + len(data)
        if blen < 3:
            # 본문이 3B 미만(한두 글자 조사 조각)이면 머리 `0F 주소`(3B)가 종단 자리까지 덮는다 → 종단은 꼬리에 두고 **종단 다음 바이트**로 돌아간다
            back = LOAD_ADDR + u["off"] + u["room"]
            data += enc + bytes([0x0F, back & 0xFF, back >> 8])
            data[u["off"] : u["off"] + 3] = bytes([0x0F, tgt & 0xFF, tgt >> 8])
            if moved is not None:
                moved.append({"off": u["off"], "tgt": tgt - LOAD_ADDR, "blen": blen, "term": None, "tail_end": len(data) - 3, "back": back})
            n += 1
            continue
        back = LOAD_ADDR + u["off"] + blen
        data += enc[:-1] + bytes([0x0F, back & 0xFF, back >> 8])  # enc 끝 = 종단 바이트(위에서 붙였다) — 제자리 것을 쓴다
        data[u["off"] : u["off"] + 3] = bytes([0x0F, tgt & 0xFF, tgt >> 8])
        # 남은 원래 자리는 0 으로(10-07: 아무도 안 읽는 원문이 압축을 먹었다) — 단 종단 바이트(+blen)는 남긴다
        data[u["off"] + 3 : u["off"] + blen] = bytes(blen - 3)
        if moved is not None:
            moved.append({"off": u["off"], "tgt": tgt - LOAD_ADDR, "blen": blen, "term": u["term"], "tail_end": len(data) - 3})
        n += 1
    return n


def simple_unit(data: bytes, u: dict, ind_offs: set[int]) -> bool:
    """종단까지 **글자만 읽는 루틴**이 읽는 단위인가 — 몬스터 이름 문자열(레코드의 간접 이름 대상) · 화자 이름 칸(`1F 이름 04`). 이 읽기는 `0F` 점프를 못 따라간다."""
    return u["off"] in ind_offs or (u["term"] == 0x04 and u["off"] > 0 and data[u["off"] - 1] == 0x1F)


def check_moved(data: bytes, moved: list[dict], errors: list[str], where: str) -> None:
    """🔴 옮겨 실은 문구마다 (1) 원래 자리의 종단 바이트가 그대로 남아 있고 (2) 원래 자리 머리가 `0F <꼬리>` 이며 (3) 꼬리 끝이 그 종단으로 돌아가는 `0F` 로 닫히나.
    하나라도 어기면 빌드 실패 — 옮긴 글이 원래 흐름(이름 자리 `02`·다음 문구)으로 못 돌아오면 주어가 비거나 엉뚱한 글이 낀다(10-21)."""
    for m in moved:
        off, blen = m["off"], m["blen"]
        back = data[m["tail_end"] + 1] | data[m["tail_end"] + 2] << 8
        if m["tgt"] is not None:  # 블록 끝으로 옮긴 문구 — 원래 자리 머리가 꼬리를 가리킨다
            tail_ptr = data[off + 1] | data[off + 2] << 8
            if data[off] != 0x0F or tail_ptr - LOAD_ADDR != m["tgt"]:
                errors.append(f"{where} +{off:04X} 옮긴 문구 머리가 꼬리를 못 가리킨다")
        if m["term"] is not None and data[off + blen] != m["term"]:
            errors.append(f"{where} +{off:04X} 원래 종단 바이트 {m['term']:02X} 가 제자리에 없다")
        want = m.get("back", LOAD_ADDR + off + blen)
        if data[m["tail_end"]] != 0x0F or back != want:
            errors.append(f"{where} +{off:04X} 꼬리 끝이 종단으로 돌아가는 0F 로 안 닫힌다")


def glyph_chars(extra: dict[str, str] | None = None) -> set[str]:
    import font

    kr, _ = kr_names(extra)
    chars = {c for v in kr.values() for c in v if font.needs_glyph(c)}
    for v in [*_msgs().values(), *(e["t"] for e in _positional().values())]:
        chars |= {c for c in TOKEN.sub("", v) if font.needs_glyph(c)}
    return chars


# ─── 전투 문구 ─────────────────────────────────────────────────────────────
# 레코드 표 뒤에는 전투 코드와 씬 문법 문구(「…が現れた。」)가 섞여 있다. 경계를 어떻게 잡나:
#
#   **범위**는 탐욕 스캔이 준다 — 글자(≥0x24, 2B)와 사이에 낀 제어코드를 먹다가,
#   다음이 글자가 아닌 제어코드를 만나면 그것이 **종단**이다.
#   **자르는 자리**는 코드가 가리키는 주소가 준다 — 한 덩이 안을 가리키는 참조가 있으면
#   거기서 끊는다(공유 조각이다. sysmsg 의 `0F` 이어쓰기와 같은 사정).
#
# ⚠ 참조 스캔은 **분할 즉치만** 본다(`LDA #lo / STA / LDA #hi / STA`). 표·계산으로 가리키는
#   자리는 못 본다 — 그래서 되쓰기는 **자리를 안 옮긴다**. 못 본 참조가 있어도 최악이
#   「그 조각만 일본어로 남는다」이지 깨지지 않는다.
SPLIT_PTR = re.compile(rb"\xa9(.)(?:\x85(.)|\x8d(..))\xa9(.)(?:\x85(.)|\x8d(..))", re.DOTALL)
MSG_TERM = 0x24  # 이 값 미만은 제어코드
# 글자 사이에 낄 수 있는 제어코드 — **피연산자가 없고 문장을 안 끝내는 것만**이다.
# 🔴 `0F/10~15` 는 뒤에 주소 2B 를 달고 다닌다. 낀 제어코드로 보면 **주소 바이트가 글자로 읽혀**
#    문구에 딸려 들어오고, 되쓰면 점프 주소를 덮는다(실측 「の左{0F}鞍」).
# 🔴 `00·03·05·06·07·0A` 는 **문장 끝**이다(status 3절). 이걸 낀 코드로 보면 **별개 문장 둘이 한
#    단위로 뭉치고**, 게임이 뒤 문장을 따로 가리키면 우리 `0F` 를 안 거쳐 **그 문장만 일본어로
#    남는다** — 인게임에서 「スライムが現れた。」로 발각(2026-09-06). 문장 끝은 단위를 끊는다.
INLINE_OPS = frozenset({0x01, 0x02, 0x04, 0x0B, 0x0E, 0x1E, 0x1F, 0x20, 0x22})


def is_char(data: bytes, i: int) -> bool:
    """전각 SJIS 두 바이트인가.

    ⚠ 인터프리터 자체는 「≥0x24 면 2바이트 글자」로만 보지만 **스캔에는 그 규칙을 못 쓴다** —
    포인터 표(`40 C5 46 C5 …`)가 글자로 읽혀 코드가 문구에 딸려 들어온다(실측: 792단위 중
    391이 그런 쓰레기였다). 스캔은 **유효한 전각 코드**만 글자로 센다.
    """
    if i + 1 >= len(data):
        return False
    a, b = data[i], data[i + 1]
    if not ((0x81 <= a <= 0x9F or 0xE0 <= a <= 0xEF) and 0x40 <= b <= 0xFC and b != 0x7F):
        return False
    try:  # 유효한 리드/트레일 안에도 **미정의 코드**가 있다 — 그게 걸리면 글자 시작이 한 칸 밀린 것이다
        data[i : i + 2].decode("cp932")
    except UnicodeDecodeError:
        return False
    return True


def code_refs(data: bytes) -> set[int]:
    """블록 코드가 분할 즉치로 가리키는, **글자로 시작하는** 블록 안 오프셋."""
    out = set()
    for m in SPLIT_PTR.finditer(data):
        lo, hi = m.group(1)[0], m.group(4)[0]
        z1 = m.group(2)[0] if m.group(2) else (m.group(3)[0] | m.group(3)[1] << 8)
        z2 = m.group(5)[0] if m.group(5) else (m.group(6)[0] | m.group(6)[1] << 8)
        if z2 != z1 + 1:
            continue
        off = (lo | hi << 8) - LOAD_ADDR
        if 0 <= off < len(data) - 1 and is_char(data, off):
            out.add(off)
    return out


REL_BRANCH = frozenset({0x10, 0x30, 0x50, 0x70, 0x80, 0x90, 0xB0, 0xD0, 0xF0})  # 6502 상대 분기 옵코드(BPL BMI BVC BVS BRA BCC BCS BNE BEQ)
BRANCH_OPS = frozenset(range(0x0F, 0x16))
"""주소 2바이트를 데리고 다니는 옵코드 — 0F 점프 · 10 호출 · 11/12 조건 · 13/14 플래그 · 15 기계어.

🔴 **주소 바이트가 유효한 전각 코드면 런 머리로 딸려 들어온다.** 거기에 우리 문안을 쓰면
점프가 쓰레기 주소로 가서 **화면이 아니라 진행이 깨진다**(pc98 이 같은 자리에서 물렸다,
중계 2026-09-07). ⚠ `0F` 하나만 보면 놓친다 — 실측 7자리 중 여섯이 `10` 이었다.
"""


def branch_operands(data: bytes) -> set[int]:
    """분기 옵코드의 주소 바이트 자리. **주소가 이 블록 안을 가리킬 때만** 센다.

    ⚠ 둘째 축이 없으면 전투 청크에 널린 데이터 `0F`(대개 `CMP #$0F` 즉치)를 통째로 오탐한다.
    """
    out = set()
    for i, c in enumerate(data[: len(data) - 2]):
        if c not in BRANCH_OPS:
            continue
        tgt = data[i + 1] | (data[i + 2] << 8)
        if LOAD_ADDR <= tgt < LOAD_ADDR + len(data):
            out.add(i + 1)
            out.add(i + 2)
    return out


def text_runs(data: bytes, start: int) -> list[tuple[int, int, int | None]]:
    """(시작, 본문 끝, 종단바이트|None) — start 부터 훑는다."""
    out = []
    i = start
    n = len(data)
    operands = branch_operands(data)
    while i < n - 1:
        if i in operands:  # 분기 주소는 글자가 아니다 — 머리로 삼으면 점프를 덮어쓴다
            i += 1
            continue
        if i >= 2 and data[i - 2] in (0x4C, 0x20) and 0x40 <= data[i] <= 0x9F:
            # 🔴 블록 속 **기계어** `JMP/JSR $엔진주소` 의 주소 윗바이트가 유효한 전각 리드(`87 60` = JMP $872D + RTS)면
            #    뒤따르는 문구와 한 런으로 붙어 **점프 주소를 우리 문안이 덮어쓴다**(실측 10-24: 3장 블록 15·17·18 이
            #    JMP $F22D 로 가서 전투가 멎었다 — 원판은 정상). 원판 전투 블록 100개 중 이 꼴은 이 셋뿐이다.
            i += 1
            continue
        if i >= 1 and data[i - 1] in REL_BRANCH and data[i + 1] == 0x60:
            # 🔴 같은 부류 — 기계어 상대 분기 `D0 E9`(BNE) 의 거리 바이트가 전각 리드(`E9`)이고 바로 뒤가 `60`(RTS)이면
            #    `E9 60`(饒)이 문구 머리로 읽혀 **분기를 우리 문안이 덮어쓴다**(실측 10-24: 1장 블록 10 — 화면 모드가 깨진 채 전투가 못 끝났다).
            i += 1
            continue
        if not is_char(data, i):
            i += 1
            continue
        j, chars = i, 0
        while j < n - 1:
            if is_char(data, j):
                j += 2
                chars += 1
                continue
            if chars and data[j] in INLINE_OPS and is_char(data, j + 1):  # 낀 제어코드
                j += 1
                continue
            break
        if chars >= 3:
            term = data[j] if j < n and data[j] < MSG_TERM else None
            out.append((i, j, term))
            i = j + 1
        else:
            i += 1
    return out


def msg_units(data: bytes) -> list[dict]:
    """전투 문구 단위. 탐욕 범위를 **코드 참조에서 끊어** 공유 조각을 지킨다. 머리 + 점프 문구는 `jump_tail_units`, 한두 글자 조사 조각은 `short_units`."""
    base = _msg_units(data)
    base = base + short_units(data, base)
    return sorted(base + jump_tail_units(data, base), key=lambda u: u["off"])


def short_units(data: bytes, units: list[dict]) -> list[dict]:
    """**한두 글자 가나 조각**(「は」「に」「では」) — 이름 자리(`02`·`06`) 뒤에 붙는 조사다. `text_runs` 는 3자 미만을 글자 런으로 안 잡아(우연한 SJIS 쌍을
    거르려고) 이 조각이 일본어로 남았다(10-21 QA: 「아지이Aは세리오스に 호3을」·「나이프では」 — 전투 블록 6곳 8조각). 앞뒤가 제어코드이고
    가나·부호만인 런만 잡는다. 번역(`battle.json`)에 열쇠가 있을 때만 건드리므로 오탐이 있어도 화면은 안 바뀐다.

    ⚠ 모든 가나가 조사는 아니다 — 열쇠는 본문(`は`) 해시라 같은 글자는 한 문안을 공유한다(「は」 → 「은/는」, 이름 뒤 주어 조사)."""
    start = len(records(data)) * REC
    spans = [(u["off"], u["off"] + len(u["body"])) for u in units]
    operands = branch_operands(data)
    out = []
    i = start
    while i < len(data) - 1:
        if i in operands or not is_char(data, i) or any(a <= i < b for a, b in spans):
            i += 1
            continue
        j = i
        while j < len(data) - 1 and is_char(data, j):
            j += 2
        n = (j - i) // 2
        if n < 3 and (i == start or data[i - 1] < MSG_TERM) and j < len(data) and data[j] < MSG_TERM:
            txt = data[i:j].decode("cp932")
            if all("\u3040" <= c <= "\u30ff" or c in "、。！？ー" for c in txt):
                out.append({"off": i, "body": data[i:j], "term": data[j], "room": (j - i) + 1})
        i = j if j > i else i + 1
    return out


def _msg_units(data: bytes) -> list[dict]:
    start = len(records(data)) * REC
    refs = code_refs(data)
    out = []
    for a, b, term in text_runs(data, start):
        cuts = sorted({a} | {r for r in refs if a < r < b}) + [b]
        for k, (lo, hi) in enumerate(itertools.pairwise(cuts)):
            last = k == len(cuts) - 2
            out.append(
                {
                    "off": lo,
                    "body": data[lo:hi],
                    "term": term if last else None,
                    "room": (hi - lo) + (1 if last and term is not None else 0),
                }
            )
    return out


def jump_tail_units(data: bytes, units: list[dict]) -> list[dict]:
    """**짧은 머리 + `0F` 점프로 다른 단위 한가운데에 잇는** 문구(머리 여럿 달린 몬스터 「…の左の頭は」 — 오른쪽 문구의 「の頭は…」 뒤쪽으로 점프).

    🔴 이걸 단위로 안 잡으면 두 가지가 샌다(10-18): ① 머리(「の左」)가 일본어로 남고 ② 점프 목적지가 **우리가 번역해 놓은 오른쪽 문구 한가운데**
    라 쓰레기 글자를 읽는다(원문 바이트 기준 오프셋이라 한글 코드 한가운데에 떨어진다). 그래서 머리 + 목적지 꼬리를 **한 문장으로 펴서**(「の左の頭は{01}…」)
    단위로 두고, 번역은 통째로 쓴다 — 머리 자리(`0F`+주소 3B 포함)에 들어가면 제자리, 넘치면 블록 끝으로 잇는다(`patch_msgs`).
    목적지 쪽(오른쪽 문구)은 그대로 자기 단위다.
    """
    n = len(data)
    spans = [(u["off"], u["off"] + len(u["body"])) for u in units]
    out = []
    i = len(records(data)) * REC
    while i < n - 3:
        if not is_char(data, i) or any(a <= i < b for a, b in spans):
            i += 1
            continue
        j = i
        while j < n - 1 and is_char(data, j):
            j += 2
        if j > i and data[j] == 0x0F and j + 2 < n:
            t = (data[j + 1] | data[j + 2] << 8) - LOAD_ADDR
            for u in units:
                a, b = u["off"], u["off"] + len(u["body"])
                if a < t < b and is_char(data, t):
                    out.append(
                        {
                            "off": i,
                            "body": data[i:j] + data[t:b],
                            "term": None,  # 끝 바이트는 원래 흐름이 가진다 — 번역 끝에서 `back` 으로 되돌아가 그 바이트부터 이어진다
                            "room": (j + 3) - i,
                            "back": LOAD_ADDR + b,
                        }
                    )
                    break
        i = j + 1 if j > i else i + 1
    return out


def render(body: bytes) -> str:
    """본문 → 사람이 읽는 꼴. 제어코드는 `{XX}` 로 둔다(sysbuild.encode_tokens 와 짝)."""
    out = []
    i = 0
    while i < len(body):
        if body[i] >= MSG_TERM:
            out.append(body[i : i + 2].decode("cp932", errors="replace"))
            i += 2
        else:
            out.append(f"{{{body[i]:02X}}}")
            i += 1
    return "".join(out)


def msg_key(body: bytes) -> str:
    """문구 열쇠 — **제어코드를 포함한** 원문의 해시(`shared/text/line_key`).

    ⚠ 원문은 정본에 안 담는다(루트 「저작권」) — 그래서 열쇠가 정본의 키다.
    ⚠ sysmsg 는 토큰을 뺀 원문으로 열쇠를 만드는데 **여기선 포함**한다. 같은 글이라도 `{02}`(행위자
    이름)·`{01}`(개행) 자리가 다른 단위가 있어서, 토큰을 빼면 320개로 뭉쳐 **한 문안이 다른 자리에
    쓰이며 토큰을 잃는다**(실측: 337 → 320). 타이틀 공용 사전과는 열쇠가 갈리지만 그 재사용률은
    3.2% 라 정확성을 택했다.
    """
    return M.jp_key(render(body))


def msg_jp(body: bytes) -> str:
    """열쇠를 만들 때 쓰는 「토큰 없는 원문」. 덤프에만 쓴다(커밋 금지)."""
    out = []
    i = 0
    while i < len(body):
        if is_char(body, i):
            out.append(body[i : i + 2].decode("cp932"))
            i += 2
        else:
            i += 1
    return "".join(out)


def dump_messages() -> int:
    """열쇠↔원문 대조표를 `work/derived/battle/` 로 — ⚠ 원문이라 커밋하지 않는다."""
    out_dir = common.OUT_DIR / "battle"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = {}
    for c in scan():
        for k, b in enumerate(c["blocks"]):
            for u in msg_units(b["data"]):
                jp = msg_jp(u["body"])
                key = msg_key(u["body"])
                r = rows.setdefault(
                    key, {"jp": jp, "tokens": render(u["body"]), "room": u["room"], "at": []}
                )
                r["room"] = min(r["room"], u["room"])
                r["at"].append(f"{c['rel']}:{k}:{u['off']:04X}")
    (out_dir / "messages.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    return len(rows)
