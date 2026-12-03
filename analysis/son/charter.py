"""대표님 스타일 헌장 = Constitutional AI(Bai 외 2022, Anthropic, arXiv 2212.08073)의 '원칙 목록' 방식.
사람이 정한 원칙 몇 줄을 AI가 판단할 때마다 먼저 읽고 따름. 원칙은 클로드가 대표님 의견 원문에서 뽑아 제안 → 대표님이 고치고 승인한 것만.
상자: 헌장.txt (승인본), 헌장_제안.txt (승인 전). 지우지 않고 바뀐 기록은 헌장_기록.txt에 쌓음.
"""
import os

import store as S


def _p(name):
    return S.path(name)


def current():
    fp = _p("헌장.txt")
    return open(fp, encoding="utf-8").read().strip() if os.path.exists(fp) else ""


def propose(text):
    open(_p("헌장_제안.txt"), "w", encoding="utf-8").write(text.strip() + "\n")
    return "손기자님: 스타일 헌장 제안을 적었습니다. 대표님이 고쳐 주시거나 승인해 주시면 매 기사 첫머리에 읽습니다.\n\n" + text.strip()


def approve(text=None):
    new = (text or open(_p("헌장_제안.txt"), encoding="utf-8").read()).strip()
    old = current()
    with open(_p("헌장_기록.txt"), "a", encoding="utf-8") as f:
        f.write(f"===== {S.now()} 승인\n[이전]\n{old or '(없음)'}\n[새]\n{new}\n\n")
    open(_p("헌장.txt"), "w", encoding="utf-8").write(new + "\n")
    return "손기자님: 스타일 헌장을 승인본으로 바꿨습니다(이전 것은 헌장_기록.txt에 남김)."
