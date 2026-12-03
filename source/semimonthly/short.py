"""미국 공매도 잔고 새 결제일 덧붙이기 (FINRA, 한 달 2번 결제일, 결제일 뒤 약 7영업일에 공개) → 가격10년_공매도
12/2 점검: 11/27 초기화 뒤 새 종목 넣을 때(fill_one)만 받아, 116종목 중 115종목이 10/30에 멈춰 있었음.
- 파일에 있는 종목 전부, 파일의 가장 이른 '종목별 마지막 결제일' 다음 날부터 FINRA에 한 번에 물음.
- 같은 결제일·종목 줄은 새 값으로 바꿈(FINRA 정정 반영).

실행: python source/semimonthly/short.py [--dry]
"""
import argparse
import time

import pandas as pd
import requests

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stock"))
from fill_one import FINRA, F, read  # noqa: E402
from collect import call  # noqa: E402  (드라이브 창구)
import daily as DAILY  # noqa: E402


def ask(tickers, start):
    rows, off = [], 0
    while True:
        body = {"fields": F, "limit": 5000, "offset": off,
                "dateRangeFilters": [{"fieldName": "settlementDate", "startDate": start, "endDate": "2099-12-31"}],
                "domainFilters": [{"fieldName": "symbolCode", "values": tickers}]}
        for n in range(4):
            try:
                r = requests.post(FINRA, json=body, headers={"Accept": "application/json", "Content-Type": "application/json"}, timeout=90)
                r.raise_for_status()
                j = r.json() if r.text.strip() else []
                break
            except Exception as e:  # noqa: BLE001
                print("다시 시도", e)
                time.sleep(3 + 5 * n)
        else:
            raise RuntimeError("FINRA 응답 없음")
        rows += j
        off += len(j)
        if len(j) < 5000:
            return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    H = DAILY.add_gen("가격10년_공매도", read("가격10년_공매도"), call)   # 11/30까지 고정 + 하루치 (12/3)
    last = H.groupby("ticker")["결제일"].max()
    start = (pd.Timestamp(last.min()) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    sym = {t.replace("-", "."): t for t in last.index}
    j = ask(list(sym), start)
    new = pd.DataFrame([{"결제일": o.get("settlementDate"), "ticker": sym.get(o.get("symbolCode"), o.get("symbolCode")),
                         "공매도주식": o.get("currentShortPositionQuantity"), "전기공매도주식": o.get("previousShortPositionQuantity"),
                         "일평균거래량": o.get("averageDailyVolumeQuantity"), "커버일수": o.get("daysToCoverQuantity")} for o in j])
    if new.empty:
        print(f"[공매도] {start} 뒤 새 결제일 없음")
        return
    new = new[new["ticker"].isin(last.index)].astype(str)
    print(f"[공매도] {start} 뒤 {len(new)}줄, 결제일 {sorted(new['결제일'].unique())}, 종목 {new['ticker'].nunique()}개")
    A = pd.concat([H, new], ignore_index=True).drop_duplicates(["결제일", "ticker"], keep="last").sort_values(["ticker", "결제일"])
    DAILY.save_gen(call, "가격10년_공매도", H, A, a.dry)   # 바뀐 결제일만 하루치 파일로 (12/3)


if __name__ == "__main__":
    main()
