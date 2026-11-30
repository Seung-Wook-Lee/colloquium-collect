"""검증(의장 11/30 17:55): VIX가 30(·25·20)을 찍는 날은 주가로 보면 어떤 때인가 — 그날 S&P 500 수준의 공통점.

사건 = VIX 종가가 문턱 이상으로 올라선 첫날(그 전 20거래일 동안 문턱 아래였던 경우만, 같은 소동을 한 번으로 셈).
사건 날마다 S&P 500:
  그날 수준: 1년(252거래일) 최고 대비 낙폭, 200일·50일 이동평균과 거리, 14일 RSI, 직전 20거래일 수익률
  그 뒤: 3달(63거래일) 안 최저까지 더 빠진 폭과 걸린 거래일, 1·3·6달 뒤 수익률
마지막에 문턱마다 중앙값·사분위와 '3달 안 최저까지 5% 안 더 빠짐' 비율을 낸다. 지난 10년만(2016-11-21~).
실행: python analysis/market_index/check_vix_level.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402

START = "2016-11-21"


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def events(vix, th, gap=20):
    above = vix >= th
    quiet = (~above).astype(int).rolling(gap).sum().shift(1) == gap
    return vix.index[above & quiet]


def table(m, th):
    full = m["SPX"].dropna()
    vix = m["VIX"].dropna()
    spx = full[START:]
    vix = vix.reindex(spx.index).ffill()
    hi = full.rolling(252, min_periods=1).max()
    ma200, ma50 = full.rolling(200).mean(), full.rolling(50).mean()
    r14 = rsi(full)
    rows = []
    pos = {d: i for i, d in enumerate(spx.index)}
    for d in events(vix, th):
        i = pos[d]
        fwd = spx.iloc[i:i + 64]
        lo_d = fwd.idxmin()
        ret = lambda n: (spx.iloc[i + n] / spx[d] - 1) * 100 if i + n < len(spx) else float("nan")
        rows.append({"날짜": d.date(), "VIX": round(vix[d], 1), "S&P": round(spx[d]),
                     "1년 최고 대비 %": round((spx[d] / hi[d] - 1) * 100, 1),
                     "200일선 대비 %": round((spx[d] / ma200[d] - 1) * 100, 1),
                     "50일선 대비 %": round((spx[d] / ma50[d] - 1) * 100, 1),
                     "RSI14": round(r14[d]), "직전 20일 %": round((spx[d] / full.shift(20)[d] - 1) * 100, 1),
                     "3달 안 더 빠짐 %": round((fwd.min() / spx[d] - 1) * 100, 1),
                     "최저까지 거래일": pos[lo_d] - i,
                     "1달 뒤 %": round(ret(21), 1), "3달 뒤 %": round(ret(63), 1), "6달 뒤 %": round(ret(126), 1)})
    return pd.DataFrame(rows)


def summary(t):
    cols = ["1년 최고 대비 %", "200일선 대비 %", "50일선 대비 %", "RSI14", "직전 20일 %", "3달 안 더 빠짐 %",
            "최저까지 거래일", "1달 뒤 %", "3달 뒤 %", "6달 뒤 %"]
    q = t[cols].quantile([0.25, 0.5, 0.75]).T.round(1)
    q.columns = ["하위 25%", "중앙값", "상위 25%"]
    return q


if __name__ == "__main__":
    m = DR.wide("가격10년_시장지표")
    pd.set_option("display.width", 300)
    for th in (30, 25, 20):
        t = table(m, th)
        print(f"\n===== VIX {th} 처음 찍은 날 {len(t)}번 =====")
        print(t.to_string(index=False))
        print(summary(t).to_string())
        n = len(t.dropna(subset=["3달 뒤 %"]))
        print(f"3달 안 최저까지 5% 안 더 빠짐: {(t['3달 안 더 빠짐 %'] > -5).mean() * 100:.0f}% · "
              f"3달 뒤 오름: {(t['3달 뒤 %'] > 0).sum()}/{n} · 6달 뒤 오름: {(t['6달 뒤 %'] > 0).sum()}/{len(t.dropna(subset=['6달 뒤 %']))}")
