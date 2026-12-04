"""일회용(12/3·12/4 의장): 가격10년_DART재무 10년치 빈칸 채우기 — 한국 개별주 전부, 모든 항목(희석EPS 포함).
종목마다 DART 정기보고서 목록(2016년부터)을 받아, 드라이브에 없는 (분기, 항목)만 그 보고서에서 받아 덧붙인다.
이미 있는 줄은 그대로 둔다. 다 채우면 이 파일과 dart_fill.yml을 지운다.
실행: cd source/quarterly && python dart_fill_once.py [--tickers 005930.KS] [--dry]
"""
import argparse
import re

import pandas as pd

from quarterly import kr_tickers  # 경로(source/stock의 db) 설정도 여기서
import dart  # noqa: E402
import db  # noqa: E402

KIND = {"03-31": ("1분기", "분기보고서", "03"), "06-30": ("반기", "반기보고서", "06"),
        "09-30": ("3분기", "분기보고서", "09"), "12-31": ("사업", "사업보고서", "12")}
NEW = list(dart.ACC)   # 12/4: 모든 항목(희석EPS 빈 종목 채우기)
QE = {"03": "03-31", "06": "06-30", "09": "09-30", "12": "12-31"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    D = db.read_long("가격10년_DART재무", dtype={"ticker": str})
    n0 = len(D)
    ts = [t for t in a.tickers.split(",") if t] or kr_tickers()
    have = set(zip(D["ticker"], D["분기말"].astype(str), D["항목"]))
    rows, done = [], 0
    for t in ts:
        seen = set()
        for _no, day, nm in sorted(dart.reports(t.split(".")[0], "2016-01-01"), key=lambda x: x[1]):
            m = re.search(r"\((\d{4})\.(\d{2})\)", nm)
            if not m or m.group(2) not in QE:
                continue
            qe = f"{m.group(1)}-{QE[m.group(2)]}"
            if qe in seen:
                continue
            seen.add(qe)
            want = [k for k in NEW if (t, qe, k) not in have]
            if not want:
                continue
            r = dart.one_report(t.split(".")[0], t, day, nm, only=want)
            rows += r
            done += 1
        print(f"[채우기] {t}: 지금까지 보고서 {done}개, 새 칸 {len(rows)}개, 오류 {dart.ERR[-1:] if dart.ERR else ''}", flush=True)
    if not rows:
        print("[채우기] 새 칸 없음")
        return
    N = pd.DataFrame(rows).drop_duplicates(["ticker", "항목", "분기말"], keep="first")
    A = pd.concat([D, N], ignore_index=True)   # 이미 있는 줄은 그대로(지우지 않음), 없는 칸만 덧붙임
    print(f"[DART재무] {n0} → {len(A)}줄 (늘어난 줄 {len(A) - n0}, 항목별 {N['항목'].value_counts().to_dict()})")
    if len(A) != n0 + len(N):
        raise SystemExit("줄 수가 맞지 않아 쓰지 않음")
    if not a.dry:
        db.write_long("가격10년_DART재무", A)
        print("[드라이브] 가격10년_DART재무 씀")


if __name__ == "__main__":
    main()
