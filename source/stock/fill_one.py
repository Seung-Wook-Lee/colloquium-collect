"""새로 편입한 미국 개별주의 드라이브 빈칸 채우기 (의장 12/1 10:52 "스노우플레이크 빈칸을 채우는 모든 자료를 수집").

1. 가격10년_SEC재무: SEC XBRL companyfacts 분기 재무(공시일 기준) — sec_fund.one, 기존 칸과 같은 모양
2. 가격10년_공매도: FINRA 공개 API 공매도 잔고(월 2회 결제일) 전체 이력 — 기존 칸과 같은 모양
이미 그 종목 줄이 있으면 건드리지 않는다(다른 종목 줄도 그대로).
가격(시가·고가·저가·종가·거래량)은 add_tickers.py(야후 10년치), PER·EPS는 매일 수집(한투)이 채운다.

실행: python source/stock/fill_one.py --tickers SNOW [--dry]
"""
import argparse
import gzip
import io
import time

import pandas as pd
import requests

import sec_fund as SEC
from collect import DB_DIR, drive_get, drive_put

FINRA = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
F = ["settlementDate", "symbolCode", "currentShortPositionQuantity", "previousShortPositionQuantity",
     "averageDailyVolumeQuantity", "daysToCoverQuantity"]


def read(name):
    return pd.read_csv(io.BytesIO(drive_get(f"{DB_DIR}/{name}.csv.gz")), compression="gzip", dtype=str)


def put(name, df, dry):
    if dry:
        print(f"[시험] {name} 쓰지 않음 ({len(df)}줄)")
        return
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(df.to_csv(index=False).encode("utf-8"))
    drive_put(f"{DB_DIR}/{name}.csv.gz", buf.getvalue(), "application/x-gzip")
    print(f"[드라이브] {name} 씀 ({len(df)}줄)")


def short(t):
    rows, off = [], 0
    while True:
        body = {"fields": F, "limit": 5000, "offset": off,
                "compareFilters": [{"compareType": "equal", "fieldName": "symbolCode", "fieldValue": t.replace("-", ".")}]}
        j = []
        for n in range(3):
            try:
                r = requests.post(FINRA, json=body, headers={"Accept": "application/json", "Content-Type": "application/json"}, timeout=60)
                j = r.json() if r.status_code == 200 and r.text.strip() else []
                break
            except Exception as e:  # noqa: BLE001
                print(t, "다시 시도", e)
                time.sleep(2 + 3 * n)
        for o in j:
            rows.append({"결제일": o.get("settlementDate"), "ticker": t, "공매도주식": o.get("currentShortPositionQuantity"),
                         "전기공매도주식": o.get("previousShortPositionQuantity"), "일평균거래량": o.get("averageDailyVolumeQuantity"),
                         "커버일수": o.get("daysToCoverQuantity")})
        off += len(j)
        if len(j) < 5000:
            break
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    tk = [t.strip().upper() for t in a.tickers.split(",") if t.strip()]

    S = read("가격10년_SEC재무")
    cm = SEC.cik_map()
    add = []
    for t in tk:
        if (S["ticker"] == t).any():
            print(f"[SEC재무] {t} 이미 있음 → 그대로")
            continue
        if t not in cm:   # ETF 등 SEC 재무 공시가 없는 종목(12/3 CIBR)
            print(f"[SEC재무] {t} SEC 회사 번호 없음(ETF 등) → 재무 칸 없이 넘어감")
            continue
        d = SEC.one(t, cm[t]).rename(columns={"end": "분기말", "filed": "공시일", "val": "값"})
        d["분기말"] = pd.to_datetime(d["분기말"]).dt.strftime("%Y-%m-%d")
        d["공시일"] = pd.to_datetime(d["공시일"]).dt.strftime("%Y-%m-%d")
        d = d[["ticker", "cik", "항목", "분기말", "공시일", "값"]].astype(str)
        print(f"[SEC재무] {t} {len(d)}줄, 분기말 {d['분기말'].min()}~{d['분기말'].max()}, 항목 {d['항목'].nunique()}개: "
              + ", ".join(f"{k} {n}" for k, n in d['항목'].value_counts().items()))
        add.append(d)
    if add:
        put("가격10년_SEC재무", pd.concat([S] + add, ignore_index=True), a.dry)

    H = read("가격10년_공매도")
    add = []
    for t in tk:
        if (H["ticker"] == t).any():
            print(f"[공매도] {t} 이미 있음 → 그대로")
            continue
        d = short(t)
        print(f"[공매도] {t} {len(d)}줄" + (f", {d['결제일'].min()}~{d['결제일'].max()}, 마지막 커버일수 "
                                          f"{d.sort_values('결제일')['커버일수'].iloc[-1]}" if len(d) else ""))
        if len(d):
            add.append(d.astype(str))
    if add:
        H = pd.concat([H] + add, ignore_index=True).drop_duplicates(["결제일", "ticker"]).sort_values(["ticker", "결제일"])
        put("가격10년_공매도", H, a.dry)
    print("끝" + (" (시험)" if a.dry else ""))


if __name__ == "__main__":
    main()
