"""퀀트 검증 설계용 자료 목록(읽기만): 드라이브 파일별 기간·종목 수, 관심 종목별 첫 날짜, 시장별 종목 수."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "quant")]
import pandas as pd  # noqa: E402
import drive as DR  # noqa: E402
import quant as Q  # noqa: E402
from watchlist import KR, US  # noqa: E402

for k in ("종가", "시가", "고가", "저가", "거래량", "EPS"):
    try:
        X = DR.wide(f"가격10년_{k}").sort_index()
        print(f"가격10년_{k}: {X.index[0].date()} ~ {X.index[-1].date()} 날 {len(X)} 종목 {X.shape[1]}")
    except Exception as e:  # noqa: BLE001
        print(k, "못 읽음", e)
for f in ("가격10년_SEC재무", "가격10년_DART재무"):
    try:
        x = DR.long(f)
        e = x[x["항목"].astype(str).str.startswith("희석EPS")]
        print(f, "희석EPS 줄", len(e), "종목", e["ticker"].nunique(), "기간", str(pd.to_datetime(e.iloc[:, 0]).min().date()), "~", str(pd.to_datetime(e.iloc[:, 0]).max().date()))
    except Exception as ex:  # noqa: BLE001
        print(f, "못 읽음", ex)
C = DR.wide("가격10년_종가").sort_index()
cols = Q.stocks(C)
mk = {}
for t in cols:
    mk.setdefault(Q.market(t), []).append(t)
print("시장별 종목 수:", {m: len(v) for m, v in mk.items()})
for t, n in US + KR:
    s = C[t].dropna() if t in C else pd.Series(dtype=float)
    print("관심", t, n, (str(s.index[0].date()) if len(s) else "없음"), (str(s.index[-1].date()) if len(s) else ""), len(s))
for q in Q.ML:
    try:
        m = Q.read(DR.call, f"모델_{q}.csv")
        print("학습", q, len(m), "줄", m["날짜"].min(), "~", m["날짜"].max(), "날 수", m["날짜"].nunique())
    except Exception as e:  # noqa: BLE001
        print("학습", q, "못 읽음", e)
