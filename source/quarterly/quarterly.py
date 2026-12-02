"""분기 자료 (source/quarterly) — 매일 gate가 T일 때만 실행.

실행: python source/quarterly/quarterly.py --job 13f|nport|sec|dart [--tickers A,B] [--dry]
- 13f  : SEC 13F 새 묶음(최근 2개 묶음, 늦은 신고 포함) → 가격10년_13F, 받은 묶음 이름을 수집기록_13F에 남김
- nport: SEC N-PORT 새 분기 묶음 → 가격10년_ETF자금월별
- sec  : 새 10-Q·10-K가 나온 종목만 SEC 재무를 다시 받아 그 종목 줄을 바꿈 → 가격10년_SEC재무
- dart : 새 정기보고서(분기·반기·사업)가 접수된 한국 종목만 → 가격10년_DART재무 (공시일 = DART 접수일)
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


def kr_tickers():
    """한국 개별주 = 10년치 종가 파일의 .KS·.KQ 칸(ETF는 DART 정기보고서가 없어 저절로 빠짐)"""
    import io
    P = pd.read_csv(io.BytesIO(db.get("가격10년_종가.csv.gz")), compression="gzip", index_col=0, nrows=1)
    return [c for c in P.columns if c.endswith((".KS", ".KQ"))]


def dart_newer(D):
    """종목마다 드라이브 마지막 공시일 뒤 DART에 새 정기보고서가 있는가 → {ticker: [(접수번호, 접수일, 보고서명)]}"""
    import dart
    last = D.groupby("ticker")["공시일"].max() if len(D) else pd.Series(dtype=str)
    out = {}
    for t in kr_tickers():
        since = last.get(t, "2016-01-01")
        r = [x for x in dart.reports(t.split(".")[0], since) if x[1] > since]
        if r:
            out[t] = r
    return out


def job_dart(tickers, dry):
    import dart
    D = db.read_long("가격10년_DART재무", dtype={"ticker": str})
    new = dart_newer(D)
    if tickers:
        new = {t: v for t, v in new.items() if t in tickers}
    rows = []
    for t, reps in new.items():
        for no, dt_, nm in reps:
            r = dart.one_report(t.split(".")[0], t, dt_, nm)
            print(f"[DART] {t} {nm} 접수 {dt_} → {len(r)}칸 " + ", ".join(f"{x['항목']} {x['값']:,.0f}" for x in r))
            rows += r
    print(f"[DART] 새 보고서 종목 {len(new)}개, 새 칸 {len(rows)}개, 오류 {dart.ERR[:3]}")
    if not rows:
        return
    A = pd.concat([D, pd.DataFrame(rows)], ignore_index=True).drop_duplicates(["ticker", "항목", "분기말"], keep="first")
    print(f"[DART재무] {len(D)} → {len(A)}줄")
    if not dry:
        db.write_long("가격10년_DART재무", A)
        print("[드라이브] 가격10년_DART재무 씀")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, choices=["13f", "nport", "sec", "dart", "dart_check"])
    ap.add_argument("--tickers", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if a.job == "13f":
        job_13f(a.dry)
    elif a.job == "nport":
        job_nport(a.dry)
    elif a.job == "sec":
        job_sec([t for t in a.tickers.split(",") if t], a.dry)
    elif a.job == "dart_check":   # 시험: 이미 있는 분기를 다시 계산해 드라이브 값과 대조(쓰지 않음)
        import dart
        D = db.read_long("가격10년_DART재무", dtype={"ticker": str})
        for t in [t for t in a.tickers.split(",") if t] or ["005930.KS", "000660.KS", "005380.KS"]:
            for y, k in [(2025, "1분기"), (2025, "반기"), (2025, "3분기"), (2025, "사업"), (2026, "3분기")]:
                dart.check(t.split(".")[0], t, y, k, D)
        print(f"[DART] 오류 {dart.ERR[:3]}")
    else:
        job_dart([t for t in a.tickers.split(",") if t], a.dry)


if __name__ == "__main__":
    main()
