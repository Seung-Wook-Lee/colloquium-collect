"""검증(의장 11/30 18:06): VIX가 치솟은 뒤 빨리 정상으로 돌아오면 주가 충격이 작고, 천천히 돌아오면 클까?

사건 = VIX 종가가 25(·30) 이상으로 처음 올라선 날(그 전 20거래일 동안 문턱 아래). 지난 10년(2016-11-21~).
정상화 속도 (사건 뒤 5거래일째, 그날 알 수 있는 값만):
  - 최고에서 내려온 폭: (5일 안 VIX 최고 − 5일째 VIX) ÷ (5일 안 최고 − 사건 전 20일 평균)  → 1이면 다 돌아옴
  - 5일째 VIX ÷ VIX3M (1 위면 단기 공포가 아직 풀리지 않음, Johnson 2017 VIX 기간 구조)
  - 참고(나중에야 아는 값): VIX가 20 아래로 돌아오기까지 거래일
주가 충격 = 사건 뒤 3달(63거래일) 안 S&P 500 최저가 사건 전 1년 최고보다 몇 % 아래인가. 10% 이상이면 '큰 충격'.
실행: python analysis/market_index/check_vix_speed.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
from check_vix_level import events  # noqa: E402

START = "2016-11-21"


def table(m, th):
    full = m["SPX"].dropna()
    spx = full[START:]
    vix = m["VIX"].dropna().reindex(full.index).ffill()
    v3 = m["VIX3M"].dropna().reindex(full.index).ffill()
    hi = full.rolling(252, min_periods=1).max()
    pos = {d: i for i, d in enumerate(full.index)}
    rows = []
    for d in events(vix[START:], th):
        i = pos[d]
        if i + 5 >= len(full):
            continue
        d5 = full.index[i + 5]
        base = vix.iloc[i - 20:i].mean()
        pk = vix.iloc[i:i + 6].max()
        back = (pk - vix[d5]) / (pk - base) if pk > base else float("nan")
        after = vix.iloc[i:]
        below = after[after < 20].index
        fwd = full.iloc[i:i + 64]
        shock = (fwd.min() / hi[d] - 1) * 100
        rows.append({"날짜": d.date(), "VIX 그날": round(vix[d], 1), "5일 안 최고": round(pk, 1), "5일째 VIX": round(vix[d5], 1),
                     "5일째 되돌림 %": round(back * 100), "5일째 VIX÷VIX3M": round(vix[d5] / v3[d5], 2),
                     "20 아래까지 거래일": pos[below[0]] - i if len(below) else None,
                     "그날 1년 최고 대비 %": round((full[d] / hi[d] - 1) * 100, 1),
                     "3달 안 최저 1년 최고 대비 %": round(shock, 1),
                     "5일째 뒤 더 빠짐 %": round((full.iloc[i + 5:i + 69].min() / full[d5] - 1) * 100, 1),
                     "큰 충격(10%↑)": "예" if shock <= -10 else ""})
    return pd.DataFrame(rows)


def split(t, col, cut, hi_is_fast=True):
    fast = t[t[col] >= cut] if hi_is_fast else t[t[col] < cut]
    slow = t[t[col] < cut] if hi_is_fast else t[t[col] >= cut]
    f = lambda x: f"{(x['큰 충격(10%↑)'] == '예').sum()}/{len(x)}, 5일째 뒤 더 빠짐 중앙값 {x['5일째 뒤 더 빠짐 %'].median():.1f}%"
    return f"빠름: {f(fast)} · 느림: {f(slow)}"


if __name__ == "__main__":
    m = DR.wide("가격10년_시장지표")
    pd.set_option("display.width", 300)
    for th in (25, 30):
        t = table(m, th)
        print(f"\n===== VIX {th} 처음 찍은 날 {len(t)}번 =====")
        print(t.to_string(index=False))
        for cut in (30, 50):
            print(f"5일째 되돌림 {cut}% 이상(빠름) / 미만(느림) → 큰 충격 " + split(t, "5일째 되돌림 %", cut))
        print("5일째 VIX÷VIX3M 1 미만(빠름) / 1 이상(느림) → 큰 충격 " + split(t, "5일째 VIX÷VIX3M", 1, hi_is_fast=False))
        print("참고(나중에 아는 값) 20 아래까지 20거래일 안(빠름) / 넘음(느림) → 큰 충격 "
              + split(t.assign(x=t["20 아래까지 거래일"].fillna(999)), "x", 20, hi_is_fast=False))
