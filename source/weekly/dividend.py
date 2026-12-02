"""배당 수집 — 밸류센터 V06 배당수익률(주당 배당 ÷ 주가). 의장 12/1 "자료부터 모으세요".

출처: Yahoo 일봉 자료의 배당 기록(events=div, 지급 기준일·주당 배당, 분할 반영 금액).
- 유니버스(드라이브 가격10년_유니버스.csv.gz) 전 종목, 지난 10년.
- 드라이브 가격10년_배당.csv.gz: 날짜·ticker·주당배당. 이미 있는 줄은 그대로 두고 새 줄만 더함(지우지 않음).
- 배당이 없는 종목(예: SNOW)은 줄이 없음 → V06 = 0 (지난 1년 배당 없음).

실행: python source/stock/dividend.py [--tickers SNOW,AAPL] [--dry]
"""
import argparse
import gzip
import io
import time

import pandas as pd
import requests

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stock"))
from collect import DB_DIR, drive_get, drive_put  # noqa: E402

PATH = f"{DB_DIR}/가격10년_배당.csv.gz"


def yahoo_div(t):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}"
    for i in range(4):
        r = requests.get(url, params={"range": "10y", "interval": "1mo", "events": "div"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        if r.ok:
            break
        time.sleep(5 * (i + 1))
    if not r.ok:
        print(f"[야후] {t} 못 받음 ({r.status_code})")
        return None
    res = (r.json().get("chart", {}).get("result") or [{}])[0]
    ev = res.get("events", {}).get("dividends", {})
    tz = res.get("meta", {}).get("exchangeTimezoneName", "America/New_York")
    return [{"날짜": pd.Timestamp(v["date"], unit="s", tz="UTC").tz_convert(tz).strftime("%Y-%m-%d"),
             "ticker": t, "주당배당": float(v["amount"])} for v in ev.values()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if a.tickers:
        tick = a.tickers.split(",")
    else:
        u = pd.read_csv(io.BytesIO(drive_get(f"{DB_DIR}/가격10년_유니버스.csv.gz")), compression="gzip", dtype=str)
        tick = u["yfinance 티커"].dropna().unique().tolist()
    try:
        old = pd.read_csv(io.BytesIO(drive_get(PATH)), compression="gzip")
    except FileNotFoundError:
        old = pd.DataFrame(columns=["날짜", "ticker", "주당배당"])
    rows, none, fail = [], [], []
    for t in tick:
        x = yahoo_div(t)
        if x is None:
            fail.append(t)
        elif not x:
            none.append(t)
        rows += x or []
        time.sleep(0.4)
    new = pd.DataFrame(rows, columns=["날짜", "ticker", "주당배당"])
    key = set(zip(old["날짜"].astype(str), old["ticker"]))
    add = new[[k not in key for k in zip(new["날짜"], new["ticker"])]]
    A = pd.concat([old, add]).sort_values(["ticker", "날짜"])
    print(f"[배당] 종목 {len(tick)}개, 배당 있음 {new['ticker'].nunique()}개, 없음 {len(none)}개 {none}, 못 받음 {fail}")
    print(f"[배당] 새 줄 {len(add)}개 → 모두 {len(A)}줄")
    print(A.groupby("ticker").tail(1).tail(10).to_string(index=False))
    if not a.dry:
        drive_put(PATH, gzip.compress(A.to_csv(index=False).encode("utf-8"), mtime=0), "application/x-gzip")
        print("[드라이브] 가격10년_배당 씀")


if __name__ == "__main__":
    main()
