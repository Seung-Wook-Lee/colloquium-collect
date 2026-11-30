"""검증(의장 11/30 18:32): VIX 25 터치한 날부터 5영업일까지 6일이 '바닥 전 5영업일 안'에 들어올 확률.

터치 = VIX 종가가 25 이상이 된 날(전날 종가는 25 미만). 지난 10년(2016-11-21~). 문턱 30·20도 같이 본다.
바닥 = S&P 500 종가 지그재그 5% 저점(vote.zigzag: 직전 고점에서 5% 이상 빠졌다가 저점에서 5% 이상 오른 곳).
'바닥 전 5영업일 안' = 바닥 날짜 기준 0~5영업일 전.
  1. 터치 뒤 k영업일째(k = 0~5) 날이 '바닥 전 5영업일 안'에 드는 비율
  2. 6일 모두 드는 비율(= 바닥이 터치 뒤 정확히 5영업일째) / 6일 가운데 하루라도 드는 비율
  3. 터치 날부터 바닥까지 영업일 수(바로 다음 바닥) 분포
실행: python analysis/market_index/check_vix_bottom.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2016-11-21"


def run(m, th):
    spx = m["SPX"].dropna()[START:]
    vix = m["VIX"].dropna().reindex(spx.index).ffill()
    lows = [tr for _, tr in V.zigzag(spx)]
    pos = {d: i for i, d in enumerate(spx.index)}
    lp = [pos[t] for t in lows]
    touch = spx.index[(vix >= th) & (vix.shift(1) < th)]
    rows = []
    for d in touch:
        i = pos[d]
        if i + 5 >= len(spx):
            continue
        nxt = [p for p in lp if p >= i]
        gap = nxt[0] - i if nxt else None
        inside = [any(0 <= p - (i + k) <= 5 for p in lp) for k in range(6)]
        rows.append({"터치": d.date(), "VIX": round(vix[d], 1), "바닥까지 영업일": gap,
                     "바닥 날짜": spx.index[nxt[0]].date() if nxt else None,
                     **{f"{k}일째": "○" if inside[k] else "" for k in range(6)},
                     "6일 모두": all(inside), "하루라도": any(inside)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    m = DR.wide("가격10년_시장지표")
    pd.set_option("display.width", 300)
    for th in (25, 30, 20):
        t = run(m, th)
        n = len(t)
        print(f"\n===== VIX {th} 터치 {n}번 =====")
        print(t.to_string(index=False))
        print("k영업일째 날이 '바닥 전 5영업일 안'에 드는 비율: "
              + " · ".join(f"{k}일째 {(t[f'{k}일째'] == '○').mean() * 100:.0f}%" for k in range(6)))
        print(f"6일 모두 듦: {t['6일 모두'].sum()}/{n} ({t['6일 모두'].mean() * 100:.0f}%) · "
              f"하루라도 듦: {t['하루라도'].sum()}/{n} ({t['하루라도'].mean() * 100:.0f}%)")
        g = t["바닥까지 영업일"].dropna()
        print("터치 날부터 바닥까지 영업일: 중앙값 {:.0f} · 0~5일 {:.0f}% · 6~10일 {:.0f}% · 11~21일 {:.0f}% · 22일 넘음 {:.0f}%".format(
            g.median(), (g <= 5).mean() * 100, g.between(6, 10).mean() * 100, g.between(11, 21).mean() * 100, (g > 21).mean() * 100))
