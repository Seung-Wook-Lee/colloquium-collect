"""드라이브 시장지표의 S&P500 PER(SP_FWD_PE, 팩트셋) 쌓인 상태 확인: 개수, 연도별, 중복, 마지막 값."""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402

m = DR.wide("가격10년_시장지표")
s = m["SP_FWD_PE"].dropna() if "SP_FWD_PE" in m else pd.Series(dtype=float)
s.index = pd.to_datetime(s.index)
print(f"드라이브 SP_FWD_PE {len(s)}개, {s.index.min()} ~ {s.index.max()}, 중복 날짜 {s.index.duplicated().sum()}, 시장지표 줄 {len(m)}")
print("연도별: " + " · ".join(f"{y} {n}" for y, n in s.groupby(s.index.year).size().items()))
print(s.tail(5).to_string())
