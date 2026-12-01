"""5. 퀀트센터 (뚜지) — 하루에 하나씩 (의장 11/29). 미국만(한국 종목은 퀀트 안 함).

Q01 S&P 500 주봉 이동평균 묶음 상태 (의장 11/30 허락)
- 의장이 주신 그래프 'S&P 500 PEAKING PROCESS 1999-2000'·'S&P 500 SAME CHART TODAY'를 숫자로.
- 묶음 = 원래 그래프의 50·55·60·65·70·75주 이동평균(+ 110주선은 값만). 기울기 = 4주 전 대비.
- 단계 이름은 그래프에 적힌 글 그대로:
  1 FULL BORE BULLISH            : 주가가 묶음(6개) 위, 6개 모두 상승
  2 PRICE HOVERS NEAR MA CLUSTER : 주가가 묶음 안(가장 낮은 선 ~ 가장 높은 선 사이)
  3 SLICE THROUGH MA CLUSTER     : 이번 주에 묶음 아래로 내려감(지난주는 아래가 아니었음)
  4 SLOPE ROLLS OVER WITH PRICE BELOW : 묶음 아래, 일부 선 하락
  5 FULL BORE BEARISH            : 묶음 아래, 6개 모두 하락
  그 밖(묶음 위인데 일부 선 하락, 묶음 아래인데 6개 모두 상승)은 '해당 단계 없음'.
드라이브 가격10년_종가의 ^GSPC만 읽는다.

Q02 RSI 강세 다이버전스 (12/2 대표 "RSI는 퀀트 센터에 넣어", Murphy, Technical Analysis of the Financial Markets, 1999)
- 오늘 저가가 3~20거래일 전 저점보다 낮은데, 오늘 RSI(14)는 그 저점 날 RSI보다 높음. 그 저점 날 RSI ≤ 35일 때만.
- 저가(장중)로 봄. 유니버스 종목 전부(지수 '^' 칸 빼고). 같은 규칙을 analysis/market_index/check_divergence.py가 10년 검사.
- 12/2 확인: 블룸에너지 11/24·11/25(저가 136.88), 팔란티어 11/20 켜짐.
"""
import pandas as pd

RULES = [  # (번호, 이름, 기준, 출처)
    ("Q01", "S&P 500 주봉 이동평균 묶음 상태",
     "50·55·60·65·70·75주선 묶음 위·안·아래와 4주 기울기 → 그래프에 적힌 다섯 단계",
     "제공 그래프(S&P 500 PEAKING PROCESS 1999-2000, SAME CHART TODAY)"),
    ("Q02", "RSI 강세 다이버전스",
     "오늘 저가 < 3~20거래일 전 저점, 오늘 RSI(14) > 그 저점 날 RSI, 그 저점 날 RSI ≤ 35",
     "Murphy, Technical Analysis of the Financial Markets, 1999"),
]
CLUSTER = (50, 55, 60, 65, 70, 75)
SLOPE_WEEKS = 4
STAGES = {1: "FULL BORE BULLISH", 2: "PRICE HOVERS NEAR MA CLUSTER", 3: "SLICE THROUGH MA CLUSTER",
          4: "SLOPE ROLLS OVER WITH PRICE BELOW", 5: "FULL BORE BEARISH", 0: "해당 단계 없음"}


def weekly(s):
    """일봉 → 주봉 종가. 마지막 칸 이름은 실제 마지막 거래일."""
    s = s.dropna()
    w = s.resample("W-FRI").last()
    w.index = s.groupby(s.index.to_period("W-FRI")).apply(lambda x: x.index[-1]).values
    return w


def q01(close):
    """^GSPC 일봉 → 주마다 표 (주가, 선 7개, 위치, 오르는 선 수, 단계)"""
    w = weekly(close)
    M = pd.DataFrame({f"{p}주선": w.rolling(p).mean() for p in CLUSTER + (110,)})
    cl = M[[f"{p}주선" for p in CLUSTER]]
    hi, lo = cl.max(axis=1), cl.min(axis=1)
    pos = pd.Series("안", index=w.index).mask(w > hi, "위").mask(w < lo, "아래").where(cl.notna().all(axis=1))
    up = (cl > cl.shift(SLOPE_WEEKS)).sum(axis=1).where(cl.shift(SLOPE_WEEKS).notna().all(axis=1))
    st = pd.Series(0, index=w.index)
    st[(pos == "위") & (up == len(CLUSTER))] = 1
    st[pos == "안"] = 2
    st[(pos == "아래") & (pos.shift(1) != "아래")] = 3
    st[(pos == "아래") & (pos.shift(1) == "아래") & (up < len(CLUSTER))] = 4
    st[(pos == "아래") & (pos.shift(1) == "아래") & (up == 0)] = 5
    T = pd.DataFrame({"S&P 500": w}).join(M)
    T["위치"] = pos
    T["오르는 선"] = up
    T["단계"] = st.where(pos.notna() & up.notna())
    T["단계 이름"] = T["단계"].map(STAGES)
    T["가장 위 선 대비%"] = (w / hi - 1) * 100
    T["가장 아래 선 대비%"] = (w / lo - 1) * 100
    return T.dropna(subset=["단계"])


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def q02_one(c, l):
    """한 종목 → 날마다 켜짐(True/False)"""
    import numpy as np
    c = c.dropna()
    l = l.reindex(c.index)
    r = rsi(c).values
    lv = l.values
    out = np.zeros(len(c), dtype=bool)
    for i in range(21, len(c)):
        w = lv[i - 20:i - 2]                 # 3~20거래일 전
        if np.isnan(w).all() or np.isnan(lv[i]):
            continue
        j = i - 20 + int(np.nanargmin(w))
        out[i] = lv[i] < lv[j] and r[j] <= 35 and r[i] > r[j]
    return pd.Series(out, index=c.index)


def q02(C, L, days=5):
    """유니버스 → 최근 days 거래일 안에 켜진 종목 표 (종목, 켜진 날, 그날 저가, RSI)"""
    rows = []
    for t in C.columns:
        if t.startswith("^") or t not in L:
            continue
        c = C[t].dropna()
        if len(c) < 60:
            continue
        on = q02_one(c.iloc[-80:], L[t])
        hit = on[on].index[on[on].index >= c.index[-days]] if on.any() else []
        if len(hit):
            d = hit[-1]
            rows.append({"종목": t, "켜진 날": d, "저가": L[t].get(d), "RSI": rsi(c).get(d)})
    return pd.DataFrame(rows).sort_values("켜진 날", ascending=False) if rows else pd.DataFrame(columns=["종목", "켜진 날", "저가", "RSI"])


if __name__ == "__main__":
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import drive as DR
    T = q01(DR.wide("가격10년_종가")["^GSPC"])
    pd.set_option("display.width", 250)
    print(T.tail(10).round(1).to_string())
    print(T["단계 이름"].value_counts().to_string())
