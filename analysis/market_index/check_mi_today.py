"""오늘 MI 판정 (의장 11/30 19:34 "MI 기준을 돌려서 오늘이 바닥인지 결정하고, 결과를 하나하나 적고, 이유를 설명"):
미국·한국 MI 기준마다 마지막 날 값·기준·켜짐과 그 자료 날짜, 켜진 수 / 자료 수, 지난 10년 바닥 확률(vote.precision).
실행: python analysis/market_index/check_mi_today.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402


def last(s):
    s = s.dropna() if s is not None else pd.Series(dtype=float)
    return (s.index[-1].date(), s.iloc[-1]) if len(s) else (None, None)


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
    v = V.values(m, P, Vol, E)
    us, kr = V.table(m, P, Vol, E), V.table_kr(m, P, F, Vol)
    pu, bu = V.precision(us, m["SPX"])
    pk, bk = V.precision(kr, P["^KS11"])
    rule = {no: (nm, r) for no, nm, r in V.RULES}
    pd.set_option("display.width", 300)
    pd.set_option("display.max_colwidth", 70)
    for name, T, pr, base, vk in (("미국", us, pu, bu, {"MI08": "MI08"}), ("한국", kr, pk, bk, {"MI08": "MI08 코스피", "MI15": "MI15 한국"})):
        T = T.dropna(subset=["켜진 수"])
        d = T.index[-1]
        rows = []
        for c in [c for c in T.columns if c.startswith("MI")]:
            sig = T[c].dropna()
            vd, vv = last(v.get(vk.get(c, c)))
            rows.append({"번호": c, "기준": rule.get(c, ("", ""))[0], "켜짐 조건": rule.get(c, ("", ""))[1],
                         "값": None if vv is None else round(float(vv), 3), "값 날짜": vd,
                         "판정": "자료 없음" if pd.isna(T.loc[d, c]) else ("켜짐" if T.loc[d, c] >= 1 else "꺼짐"),
                         "켜진 마지막 날": sig[sig >= 1].index[-1].date() if (sig >= 1).any() else None,
                         "10년 바닥 확률 %": pr.loc[c, "구간 안 %"] if c in pr.index else None})
        print(f"\n===== {name} {d:%Y-%m-%d}: 켜진 수 {int(T.loc[d, '켜진 수'])} / 자료 수 {int(T.loc[d, '자료 수'])} "
              f"(아무 날 바닥 확률 {base}%) =====")
        print(pd.DataFrame(rows).to_string(index=False))
        h = T[["켜진 수", "자료 수"]].tail(10).astype(int)
        print("최근 10거래일 켜진 수: " + " · ".join(f"{i:%m-%d} {a}/{b}" for i, (a, b) in h.iterrows()))
