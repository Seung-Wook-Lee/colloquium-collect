"""드라이브 파일 모양 확인: SEC재무·공매도·PER·EPS·PEG (스노우플레이크 빈칸 채우기 전, 의장 12/1)."""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
for f in ("가격10년_SEC재무", "가격10년_공매도"):
    try:
        d = DR.long(f, dtype=str)
        print(f"\n===== {f} {d.shape} 칸 {list(d.columns)}")
        k = next((c for c in d.columns if c in ("티커", "코드", "종목")), d.columns[0])
        print("종목 수", d[k].nunique(), "SNOW 줄", (d[k] == "SNOW").sum())
        print(d[d[k] == "CRWD"].tail(8).to_string())
    except Exception as e:
        print(f, "읽기 실패", e)
for f in ("가격10년_PER", "가격10년_EPS", "가격10년_PEG", "가격10년_종가"):
    try:
        w = DR.wide(f)
        print(f"\n{f} {w.shape} 마지막 {w.index[-1]} SNOW 칸 {'SNOW' in w.columns}",
              (w['SNOW'].dropna().tail(3).to_dict() if 'SNOW' in w.columns else ""))
    except Exception as e:
        print(f, "읽기 실패", e)
