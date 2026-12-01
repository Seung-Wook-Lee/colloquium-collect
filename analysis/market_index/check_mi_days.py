"""11월 15일부터 오늘까지 표 (의장 11/30 19:48):
열 = 켜진 수 / 자료 수, S&P500 종가, 전일 대비 %, S&P500 향후 12개월 PER(MI20 값, 시장지표 SP_FWD_EPS).
실행: python analysis/market_index/check_mi_days.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2026-11-15"

if __name__ == "__main__":
    m, P, Vol = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가"), DR.wide("가격10년_거래량")
    E = None
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
    except Exception:
        pass
    us = V.table(m, P, Vol, E).dropna(subset=["켜진 수"])
    v = V.values(m, P, Vol, E)
    spx = m["SPX"].dropna()
    per = v.get("MI20", pd.Series(dtype=float))
    out = pd.DataFrame({"켜진 수": us["켜진 수"], "자료 수": us["자료 수"]}).join(
        pd.DataFrame({"S&P500": spx, "전일 대비 %": spx.pct_change() * 100}), how="outer")
    out["S&P500 PER"] = per.reindex(out.index)
    out = out.loc[START:]
    print(out.to_string(formatters={"켜진 수": lambda x: "" if pd.isna(x) else f"{int(x)}",
                                    "자료 수": lambda x: "" if pd.isna(x) else f"{int(x)}",
                                    "S&P500": "{:,.2f}".format, "전일 대비 %": "{:+.2f}".format,
                                    "S&P500 PER": lambda x: "자료 없음" if pd.isna(x) else f"{x:.2f}"}))
    e = m["SP_FWD_EPS"].dropna() if "SP_FWD_EPS" in m else pd.Series(dtype=float)
    print("SP_FWD_EPS 마지막 자료:", f"{e.index[-1]:%Y-%m-%d} {e.iloc[-1]}" if len(e) else "없음")
