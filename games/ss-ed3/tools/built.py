"""한 프로세스 안에서 `build.patched()` 결과를 **한 번만** 만든다(11-27 게이트 정리).

게이트의 구운 이미지 검사 여섯(`check_coverage` · `check_no_loss` · `check_changed_files` ·
`check_orig_copies` · `check_build_discs` · `check_codearea`)이 각자 `build.patched()` 를 다시 돌렸다
(디스크당 약 18초 × 여섯 번). 같은 소스의 같은 결과라 한 번 만들어 나눠 쓴다 — `check_built.py` 가 여섯을
한 프로세스에서 돌린다. 디스크 캐시는 두지 않는다(낡은 결과를 정상으로 읽는 사고를 만들 수 없다).
"""

import build
import relocate as RL

_cache = {}


def patched(disc):
    """`build.patched(disc)` 결과 목록 — 같은 프로세스에서 두 번째부터는 다시 안 돈다."""
    if disc not in _cache:
        lay = RL.Layout(disc)
        _cache[disc] = (list(build.patched(disc, lay)), lay)
    return _cache[disc][0]


def layout(disc):
    """`patched(disc)` 를 만들 때 쓴 `relocate.Layout` (옮긴 파일 목록 `moved` 가 채워져 있다)."""
    patched(disc)
    return _cache[disc][1]
