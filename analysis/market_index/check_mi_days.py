"""11월 20일부터 켜진 MI 기준 목록 (의장 11/30 19:46 "11월 20일부터 지금까지 켜졌던 숫자들을 리스트로"):
미국·한국 날마다 켜진 수 / 자료 수와 켜진 번호, 꺼진 번호, 자료 없는 번호.
실행: python analysis/market_index/check_mi_days.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2026-11-20"

if __name__ == "__main__":
    m, P, Vol = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가"), DR.wide("가격10년_거래량")
    E = F = None
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
    except Exception:
        pass
    try:
        F = DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str})
    except Exception:
        pass
    us, kr = V.table(m, P, Vol, E), V.table_kr(m, P, F, Vol)
    for name, T in (("미국", us), ("한국", kr)):
        T = T.dropna(subset=["켜진 수"]).loc[START:]
        cols = [c for c in T.columns if c.startswith("MI")]
        print(f"\n===== {name} {START} 이후 =====")
        for d, r in T.iterrows():
            on = [c for c in cols if pd.notna(r[c]) and r[c] >= 1]
            off = [c for c in cols if pd.notna(r[c]) and r[c] < 1]
            na = [c for c in cols if pd.isna(r[c])]
            print(f"{d:%Y-%m-%d} 켜진 수 {int(r['켜진 수'])} / 자료 수 {int(r['자료 수'])}")
            print(f"  켜짐: {' '.join(on) or '-'}")
            print(f"  꺼짐: {' '.join(off) or '-'}")
            print(f"  자료 없음: {' '.join(na) or '-'}")
        on = pd.DataFrame({c: (T[c] >= 1) for c in cols})
        print(f"\n{name} 기준별 켜진 날 수 ({len(T)}일 중): " + " · ".join(f"{c} {int(on[c].sum())}" for c in cols if on[c].sum()))
