"""차트 기준 후보 검사: RSI 강세 다이버전스 + 망치형 캔들이 같은 날 (유니버스 전체, 지난 10년).
- RSI 강세 다이버전스(Murphy, Technical Analysis of the Financial Markets, 1999): 오늘 저가가 3~20거래일 전 저점보다 낮은데,
  오늘 RSI(14)는 그 저점 날 RSI보다 높음. 그 저점 날 RSI ≤ 35(과매도 근처)일 때만.
- 망치형 캔들(Nison, Japanese Candlestick Charting Techniques, 1991): 아래꼬리 ≥ 몸통 × 2, 위꼬리 ≤ 몸통, 하락 중(종가 < 20일선).
저가·시가·고가를 씀(종가만 쓰지 않음). 결과: 신호 뒤 5·10·20거래일 수익률(신호 다음 날 시가에 삼) vs 모든 날 평균, 최근 신호 목록.
실행: python analysis/market_index/check_divergence.py
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "chart")]
import chart as CH  # noqa: E402
import drive as DR  # noqa: E402

START = "2016-11-21"


def signals(o, h, l, c):
    r = CH.rsi(c)
    body = (c - o).abs()
    lower = np.minimum(o, c) - l
    upper = h - np.maximum(o, c)
    hammer = (lower >= 2 * body) & (upper <= body) & (body > 0) & (c < c.rolling(20).mean())
    div = pd.Series(False, index=c.index)
    lv, rv = l.values, r.values
    for i in range(21, len(c)):
        w = lv[i - 20:i - 2]                 # 3~20거래일 전
        if np.isnan(w).all() or np.isnan(lv[i]):
            continue
        j = i - 20 + int(np.nanargmin(w))
        if lv[i] < lv[j] and rv[j] <= 35 and rv[i] > rv[j]:
            div.iloc[i] = True
    return div, hammer


def main():
    O, H, L, C = (DR.wide(f"가격10년_{k}") for k in ("시가", "고가", "저가", "종가"))
    lay = DR.layers()
    names = [t for t in lay.index if t in C and t in L and t in O and t in H]
    rows, recent = [], []
    allret = {5: [], 10: [], 20: []}
    for t in names:
        c = C[t].dropna()
        if len(c) < 260:
            continue
        o, h, l = O[t].reindex(c.index), H[t].reindex(c.index), L[t].reindex(c.index)
        div, ham = signals(o, h, l, c)
        both = (div & ham)
        buy = o.shift(-1)                     # 다음 날 시가에 삼
        for n in allret:
            fwd = (c.shift(-n) / buy - 1) * 100
            allret[n].append(fwd.loc[START:].dropna())
            for kind, s in (("다이버전스", div), ("망치형", ham), ("둘 다", both)):
                x = fwd[s.loc[START:].reindex(fwd.index).fillna(False)].dropna()
                rows += [{"종류": kind, "n": n, "티커": t, "수익": v} for v in x]
        for d in both[both].index:
            if d >= c.index[-1] - pd.Timedelta(days=45):
                recent.append((d, t, round(l[d], 2), round(c[d], 2), round((c.iloc[-1] / c[d] - 1) * 100, 1)))
    R = pd.DataFrame(rows)
    base = {n: pd.concat(v) for n, v in allret.items()}
    print(f"종목 {len(names)}개, {START} 이후. 수익률 = 신호 다음 날 시가에 사서 n거래일 뒤 종가(%)")
    out = []
    for kind in ("다이버전스", "망치형", "둘 다"):
        for n in (5, 10, 20):
            x = R[(R["종류"] == kind) & (R["n"] == n)]["수익"]
            out.append({"신호": kind, "기간": f"{n}일", "신호 수": len(x), "평균 %": round(x.mean(), 2),
                        "오른 비율 %": round((x > 0).mean() * 100, 1), "모든 날 평균 %": round(base[n].mean(), 2),
                        "모든 날 오른 비율 %": round((base[n] > 0).mean() * 100, 1)})
    pd.set_option("display.width", 200)
    print(pd.DataFrame(out).to_string(index=False))
    print("\n최근 45일 '둘 다' 신호 (날짜, 티커, 저가, 종가, 그 뒤 지금까지 %)")
    for r in sorted(recent):
        print(f"{r[0]:%Y-%m-%d} {r[1]:>10} 저가 {r[2]} 종가 {r[3]} → {r[4]:+.1f}%")


if __name__ == "__main__":
    main()
