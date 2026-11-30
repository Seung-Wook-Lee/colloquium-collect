"""시험(의장 11/30 16:58 "VIX가 안 맞는 게 아니라 조건을 정확히 맞춰야. 치솟은 뒤 며칠 뒤라든지 찾아"):
VIX 켜짐 조건을 표준 규칙 여러 개로 바꿔 가며, 하락 크기별로 S&P 500 바닥을 얼마나 맞히는지 본다.

바닥 = vote.zigzag(S&P 500 종가, 5%·10%·15%) 저점 (의장 "5%·10%·15% 하락장 나눠서"). 따로따로 센다.
바닥 구간 = 저점 가격 × 1.05 안 (A) / 고점~저점 폭의 아래 0.1 (B, 지금 잣대). 아무 날 비율과 비교.
잡은 바닥 = 저점 전 180일 안, 저점 가격 × 1.05 안의 날에 한 번이라도 켜짐.
'3달 안 최저와 거리' = 켜진 날 종가가 앞으로 63거래일 최저 종가보다 몇 % 위인가.

VIX 조건 (출처):
  1 VIX ≥ 30 그날 (지금 MI03은 5거래일 유지)
  2 VIX가 처음 30 넘은 날부터 N거래일 뒤 (N = 0, 3, 5, 10)
  3 VIX 꺾임: 10거래일 안에 30 넘었고, 그 10일 최고보다 20% 이상 내려온 첫날 ('VIX spike reversal', 업계 관행)
  4 VIX 볼린저 밴드 복귀: 전날 VIX가 20일 2σ 위 밴드 위에서 마감, 오늘 밴드 안으로 마감 (John Bollinger, VIX 밴드 반전 신호)
  5 VIX 늘어짐: VIX가 10일 이동평균보다 5% 이상 높게 3일 연속 마감 (Connors·Alvarez 2008 'VIX Stretches')
  6 VIX ÷ VIX3M이 1 위였다가 1 아래로 내려온 첫날 (단기 공포가 풀림, Cboe 기간 구조)
  7 VIX 52주 최고 뒤 처음 내려온 날: 5거래일 안에 52주 최고를 찍고, 오늘 VIX가 전날보다 낮음
실행: python analysis/market_index/check_vix.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2016-11-21"
GROUPS = [("5~10%", 5, 10), ("10~15%", 10, 15), ("15% 이상", 15, 999)]


def first(b):
    """조건이 꺼져 있다가 처음 켜진 날만"""
    b = b.fillna(False).astype(bool)
    return b & ~b.shift(1, fill_value=False)


def rules(m):
    vix = m["VIX"].dropna()
    r = {}
    r["1 VIX ≥ 30 (그날)"] = vix >= 30
    r["1' VIX ≥ 30 (5거래일 유지, 지금 MI03)"] = V.hold(vix >= 30, 5)
    st = first(vix >= 30)
    for n in (0, 3, 5, 10):
        r[f"2 처음 30 넘은 날 + {n}거래일"] = st.shift(n, fill_value=False)
    mx = vix.rolling(10, min_periods=1).max()
    r["3 30 넘은 뒤 10일 최고에서 20% 꺾임 (첫날)"] = first((mx >= 30) & (vix <= mx * 0.8))
    mid, sd = vix.rolling(20).mean(), vix.rolling(20).std()
    up = mid + 2 * sd
    r["4 볼린저 밴드 위 → 안으로 복귀"] = (vix.shift(1) > up.shift(1)) & (vix <= up)
    ma10 = vix.rolling(10).mean()
    r["5 10일 평균보다 5% 위 3일 연속 (Connors)"] = first((vix > ma10 * 1.05).astype(int).rolling(3).sum() == 3)
    ts = (m["VIX"] / m["VIX3M"]).dropna()
    r["6 VIX÷VIX3M 1 위 → 1 아래 (첫날)"] = (ts.shift(1) >= 1) & (ts < 1)
    hi52 = vix >= vix.rolling(252, min_periods=240).max()
    r["7 52주 최고 뒤 처음 내려온 날"] = first(V.hold(hi52, 5) & (vix < vix.shift(1)) & ~hi52)
    return {k: v.fillna(False).astype(bool) for k, v in r.items()}


def zones(spx, th):
    """지그재그 th 하락마다 바닥 구간 A(저점 × 1.05 안), B(고점~저점 폭의 아래 0.1) → (바닥 수, A, B, [(저점일, 하락 %)])"""
    A, B, lows = pd.Series(False, index=spx.index), pd.Series(False, index=spx.index), []
    for pk, tr in V.zigzag(spx, th):
        hi, lo = spx[pk], spx[tr]
        lows.append((tr, round((1 - lo / hi) * 100, 1)))
        for z, line in ((A, lo * 1.05), (B, lo + 0.1 * (hi - lo))):
            after = spx[tr:]
            up = after[after > line].index
            w = spx[pk:up[0]] if len(up) else spx[pk:]
            z[w[w <= line].index] = True
    return A, B, lows


def run(m):
    """하락 크기 = 지그재그 기준(5%·10%·15%): 직전 고점에서 그만큼 빠졌다가 저점에서 그만큼 다시 올라야 바닥 하나.
    그래서 10%·15%에서는 작은 반등이 고점을 새로 만들지 않는다(2022년은 1월 고점에서 6/16·10/12 바닥)."""
    spx = m["SPX"].dropna()[START:]
    fwd = spx[::-1].rolling(63, min_periods=1).min()[::-1]       # 앞으로 63거래일(3달) 최저
    dist = (spx / fwd - 1) * 100
    R = rules(m)
    rows, base = [], {}
    for g, th in (("5% 하락", 0.05), ("10% 하락", 0.10), ("15% 하락", 0.15)):
        A, B, lows = zones(spx, th)
        base[g] = (len(lows), A.mean() * 100, B.mean() * 100, lows)
        for name, on in R.items():
            on = on.reindex(spx.index).fillna(False)
            n = int(on.sum())
            caught = 0
            for tr, _ in lows:
                lo = spx[tr]
                w = spx[(spx.index <= tr) & (spx.index >= tr - pd.Timedelta(days=180))]
                if (on.reindex(w[w <= lo * 1.05].index)).any():
                    caught += 1
            rows.append({"하락": g, "조건": name, "켜진 날": n,
                         "A 저점 5% 안 %": round(100 * (on & A).sum() / n) if n else None,
                         "B 폭 0.1 안 %": round(100 * (on & B).sum() / n) if n else None,
                         "잡은 바닥(A)": f"{caught}/{len(lows)}"})
    D = pd.DataFrame({k: dist[v.reindex(spx.index).fillna(False)].describe()[["count", "50%", "75%"]] for k, v in R.items()}).T
    D.columns = ["켜진 날", "3달 안 최저와 거리 중앙값 %", "75% 값 %"]
    return pd.DataFrame(rows), base, D.round(1)


if __name__ == "__main__":
    m = DR.wide("가격10년_시장지표")
    t, base, D = run(m)
    pd.set_option("display.width", 300)
    pd.set_option("display.max_colwidth", 60)
    for g, (n, a, b, lows) in base.items():
        print(f"{g}: 바닥 {n}개, 아무 날 A {a:.1f}% / B {b:.1f}%  " + ", ".join(f"{d:%Y-%m-%d}(−{x}%)" for d, x in lows))
    print(t.to_string(index=False))
    print(D.to_string())
