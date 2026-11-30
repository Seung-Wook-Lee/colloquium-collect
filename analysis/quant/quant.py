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
"""
import pandas as pd

RULES = [  # (번호, 이름, 기준, 출처)
    ("Q01", "S&P 500 주봉 이동평균 묶음 상태",
     "50·55·60·65·70·75주선 묶음 위·안·아래와 4주 기울기 → 그래프에 적힌 다섯 단계",
     "의장 제공 그래프(S&P 500 PEAKING PROCESS 1999-2000, SAME CHART TODAY)"),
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


if __name__ == "__main__":
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import drive as DR
    T = q01(DR.wide("가격10년_종가")["^GSPC"])
    pd.set_option("display.width", 250)
    print(T.tail(10).round(1).to_string())
    print(T["단계 이름"].value_counts().to_string())
