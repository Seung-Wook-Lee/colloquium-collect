"""MI 기준 몇 개를 골라 11월 15일부터 날짜별 값·켜짐을 보여 줌 (11월 바닥 11/20·11/25 확인용).
표의 번호는 새 번호(옛 번호는 괄호). 코드 안 계산은 아직 옛 번호 열을 씀.
실행: python analysis/market_index/check_mi_pick.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2026-11-15"
PICK = [  # (옛 열, 새 번호, 이름, 기준)
    ("MI05", "MI08", "VIX ÷ VIX3M", "1 이상"), ("MI08", "MI07", "하이일드 스프레드 %", "3% 이상"),
    ("MI03", "MI05", "CTA 근사값 σ", "−3.5σ 이하"), ("MI11", "MI12", "S&P500 낙폭 %", "S&P −10% 또는 나스닥100 −15%"),
    ("MIX16", "MI21", "RSP 낙폭 %", "−10% 이하"), ("MI13", "MI13", "맥클렐런 (미국 유니버스)", "−50 이하")]
BOTTOMS = ("2026-11-20", "2026-11-25")

if __name__ == "__main__":
    pd.set_option("display.width", 250)
    m, P, Vol = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가"), DR.wide("가격10년_거래량")
    E = None
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
    except Exception:
        pass
    us = V.table(m, P, Vol, E)
    v = V.values(m, P, Vol, E)
    spx = m["SPX"].dropna()
    out = pd.DataFrame({"S&P500": spx})
    for old, no, nm, rule in PICK:
        out[f"{no} 값"] = v[old].reindex(out.index) if old in v else None
        out[f"{no} 켜짐"] = us[old].reindex(out.index) if old in us else None
    out = out.loc[START:]
    out["바닥"] = ["◀ 바닥" if d.strftime("%Y-%m-%d") in BOTTOMS else "" for d in out.index]
    for old, no, nm, rule in PICK:
        print(f"{no}(옛 {old}) {nm}: 기준 {rule}")
    print(out.to_string(float_format=lambda x: f"{x:,.2f}"))
    pd.set_option("display.width", 250)
    for old, no, nm, rule in PICK:
        on = out[out[f"{no} 켜짐"] == 1].index
        print(f"{no} 켜진 날 {len(on)}일: " + ", ".join(f"{d:%m-%d}" for d in on))
