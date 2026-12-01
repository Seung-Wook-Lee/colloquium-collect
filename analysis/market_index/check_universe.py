"""드라이브 유니버스 층 목록과 층마다 종목(미국), 칸 이름 확인."""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402

u = DR.long("가격10년_유니버스", dtype=str)
print("칸:", list(u.columns))
for (l, nm), g in u.groupby(["층", "층 이름"], sort=False):
    print(f"{l} {nm}: " + " ".join(g["코드"].fillna("").tolist()))
print(u.tail(3).to_string())
