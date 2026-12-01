"""다섯 센터 A4 보고서를 한 번에 (의장 12/1: 보고서는 아침·저녁 두 번, 회의는 아침 10시).

- 자료는 드라이브에서 한 번만 읽어 다섯 센터가 같이 쓴다.
- 새 자료가 없으면(analysis/meeting.py fresh) 다섯 장 모두 이유만 쓰고 비운다(의장 12/1 "모든 게 다 비어 있어야 함").

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/report/run.py --when 아침 --out out
"""
import argparse
import os
import sys
import traceback

import pandas as pd

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("", "report", "market_index", "value", "chart", "quant", "flow", os.path.join("flow", "kr"), os.path.join("flow", "us")):
    sys.path.insert(0, os.path.join(A, d))
import a4  # noqa: E402
import drive as DR  # noqa: E402

CENTERS = [(1, "마켓센터", "market"), (2, "밸류센터", "value_report"), (3, "차트센터", "chart_report"),
           (4, "수급분석센터", "flow_report"), (5, "퀀트센터", "quant_report")]
TITLE = {1: "1. 마켓센터 (미스터 마켓)", 2: "2. 밸류센터 (미스 밸류)", 3: "3. 차트센터 (미스 차트)",
         4: "4. 수급분석센터", 5: "5. 퀀트센터 (뚜지)"}


def opt(f):
    try:
        return f()
    except Exception as e:  # noqa: BLE001
        print(f"[읽기 실패] {e}", file=sys.stderr)
        return None


def load():
    D = {"m": DR.wide("가격10년_시장지표"), "P": DR.wide("가격10년_종가"), "H": DR.wide("가격10년_고가"),
         "L": DR.wide("가격10년_저가"), "V": DR.wide("가격10년_거래량"), "layers": DR.layers()}
    D["F"] = opt(lambda: DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str}))
    D["E"] = opt(lambda: DR.long("가격10년_ETF좌수일별", dtype={"코드": str}))
    D["SEC"] = opt(lambda: DR.long("가격10년_SEC재무"))
    D["DART"] = opt(lambda: DR.long("가격10년_DART재무"))
    D["S"] = opt(lambda: DR.long("가격10년_공매도"))
    D["PER"] = opt(lambda: DR.wide("가격10년_PER"))
    D["DIV"] = opt(lambda: DR.long("가격10년_배당"))
    D["I13"] = opt(lambda: DR.long("가격10년_13F", dtype={"cusip": str}))
    return D


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--when", default="아침")
    ap.add_argument("--out", default="out")
    ap.add_argument("--only", default="", help="센터 번호만 (예: 1,3)")
    ap.add_argument("--skip-fresh", action="store_true", help="시험용: 새 자료 확인 건너뜀")
    a = ap.parse_args()
    D = load()
    import meeting as MEET   # 새 자료 확인은 회의 원고와 같은 코드
    ok, want, miss = MEET.fresh(a.when, D["m"], D["P"], D["F"])
    ok = ok or a.skip_fresh
    day = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d")
    only = {int(x) for x in a.only.split(",") if x.strip()}
    for no, nm, mod in CENTERS:
        if only and no not in only:
            continue
        path = os.path.join(a.out, f"{day}_{a.when}_{no}_{nm}.pdf")
        if not ok:
            pg = a4.Page(no, TITLE[no], f"{a.when} 보고서 · 새 자료 없음")
            pg.empty(["새 자료가 들어오지 않아 보고서를 만들지 않았습니다.", f"기다리는 자료 날짜: {want:%Y-%m-%d}"] + miss)
            print(pg.save(path))
            continue
        try:
            print(__import__(mod).make(D, a.when, path))
        except Exception:  # 한 센터가 실패해도 나머지는 만듦
            traceback.print_exc()
            pg = a4.Page(no, TITLE[no], f"{a.when} 보고서 · 계산 실패")
            pg.empty(["이 센터 계산이 실패했습니다. 실행 기록을 확인합니다."])
            print(pg.save(path))
    if not ok:
        print("새 자료 없음: " + ", ".join(miss))


if __name__ == "__main__":
    main()
