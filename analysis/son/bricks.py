"""기술적 분석 = 레드브릭스 차트 C01~C13(analysis/chart/chart.py)을 관련 종목에 그대로 돌린 값. AI는 손대지 않는다."""
import os
import sys

import pandas as pd

import prices as P

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from chart import chart as CH  # noqa: E402

NAME = {r[0]: r[1] for r in CH.RULES}
WORD = {1: "강함", -1: "약함", 0: "보통"}


def _ohlv(csv_path):
    """운영은 드라이브 고가·저가·거래량도 읽음. 견본 csv(종가만)면 빈 표 → 스토캐스틱·거래량 누적은 빈칸."""
    if csv_path:
        return {}, {}, {}
    import drive as DR
    return tuple(DR.wide(f"가격10년_{k}") for k in ("고가", "저가", "거래량"))


def section(c, csv_path=None, asof=None):
    px = P.load(csv_path)
    if asof:
        px = px[px.index <= pd.Timestamp(asof)]
    tick = [P.resolve(t.strip(), px.columns) or t.strip()
            for t in (c.get("관련", "") + "," + c.get("손기자님관련", "")).split(",") if t.strip()]
    tick = list(dict.fromkeys(t for t in tick if t in px))
    if not tick:
        return "  (관련 종목이 가격 자료에 없음)"
    H, L, Vo = _ohlv(csv_path)
    T = CH.table(px, H if len(H) else {}, L if len(L) else {}, Vo if len(Vo) else {}, tick)
    nm = P.names()
    lines = []
    for t, r in T.iterrows():
        lines.append(f"  {nm.get(t, t)} ({t}) {pd.Timestamp(r['날짜']).date()} 종가 {r['종가']:,.2f}")
        for no in [k for k, *_ in CH.RULES if k != "C12"]:
            v = r.get(no)
            if v is None or v != v:
                continue
            st = CH.state(no, v)
            lines.append(f"    {no} {NAME[no]}: {v:,.2f}" + (f" ({WORD[int(st)]})" if st == st else ""))
    return "\n".join(lines)
