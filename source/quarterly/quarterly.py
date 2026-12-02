"""분기 자료 (source/quarterly) — 매일 gate가 T일 때만 실행.

실행: python source/quarterly/quarterly.py --job 13f|nport|sec [--tickers A,B] [--dry]
- 13f  : SEC 13F 새 묶음(최근 2개 묶음, 늦은 신고 포함) → 가격10년_13F, 받은 묶음 이름을 수집기록_13F에 남김
- nport: SEC N-PORT 새 분기 묶음 → 가격10년_ETF자금월별
- sec  : 새 10-Q·10-K가 나온 종목만 SEC 재무를 다시 받아 그 종목 줄을 바꿈 → 가격10년_SEC재무
"""
import argparse
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path[:0] = [HERE, SRC, os.path.join(SRC, "stock")]
import db  # noqa: E402


def job_13f(dry):
    import inst13f
    newest = inst13f.zips()[0].rsplit("/", 1)[-1]
    sys.argv = ["inst13f.py", "--n", "2"] + (["--dry"] if dry else [])
    inst13f.main()
    if not dry:
        db.mark_put("13F", newest)
        print(f"[수집기록] 13F {newest}")


def job_nport(dry):
    import nport_flow
    sys.argv = ["nport_flow.py"] + (["--dry"] if dry else [])
    nport_flow.main()


def job_sec(tickers, dry):
    import sec_fund as SEC
    S = db.read_long("가격10년_SEC재무", dtype=str)
    cm = SEC.cik_map()
    add, done = [], []
    for t in tickers:
        if t not in cm:
            print(f"[SEC재무] {t} CIK 없음")
            continue
        d = SEC.one(t, cm[t]).rename(columns={"end": "분기말", "filed": "공시일", "val": "값"})
        d["분기말"] = pd.to_datetime(d["분기말"]).dt.strftime("%Y-%m-%d")
        d["공시일"] = pd.to_datetime(d["공시일"]).dt.strftime("%Y-%m-%d")
        d = d[["ticker", "cik", "항목", "분기말", "공시일", "값"]].astype(str)
        print(f"[SEC재무] {t} {len(d)}줄, 마지막 분기말 {d['분기말'].max()}, 공시일 {d['공시일'].max()}")
        add.append(d)
        done.append(t)
    if not add:
        return
    A = pd.concat([S[~S["ticker"].isin(done)]] + add, ignore_index=True)
    print(f"[SEC재무] {len(S)} → {len(A)}줄")
    if not dry:
        db.write_long("가격10년_SEC재무", A)
        print("[드라이브] 가격10년_SEC재무 씀")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, choices=["13f", "nport", "sec"])
    ap.add_argument("--tickers", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if a.job == "13f":
        job_13f(a.dry)
    elif a.job == "nport":
        job_nport(a.dry)
    else:
        job_sec([t for t in a.tickers.split(",") if t], a.dry)


if __name__ == "__main__":
    main()
