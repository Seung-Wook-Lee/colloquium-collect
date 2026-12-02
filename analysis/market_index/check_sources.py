"""수집 출처 점검(12/2): 늦는 자료(VIX·10년 금리·하이일드·풋콜·2년 금리·WTI)가 지금 각 출처에 몇 일까지 올라와 있는가."""
import io
import os

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0"}
now = pd.Timestamp.now(tz="Asia/Seoul")
print(f"[점검 시각] {now:%Y-%m-%d %H:%M} 한국 시각 / 뉴욕 {now.tz_convert('America/New_York'):%m-%d %H:%M}")


def show(nm, f):
    try:
        print(f"{nm:34s} {f()}")
    except Exception as e:  # noqa: BLE001
        print(f"{nm:34s} 실패 {e}")


def cboe(sym):
    r = requests.get(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv", headers=UA, timeout=60)
    d = pd.read_csv(io.StringIO(r.text))
    return d.iloc[-1].to_dict()


def cpce(day):
    r = requests.get(f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{day}_daily_options", headers=UA, timeout=60)
    return f"{r.status_code} {len(r.text)}바이트"


def fred(sid):
    r = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=60, params={
        "series_id": sid, "api_key": os.environ["FRED_KEY"], "file_type": "json", "observation_start": "2026-11-20"})
    o = [x for x in r.json()["observations"] if x["value"] != "."]
    return [(x["date"], x["value"]) for x in o[-3:]]


def yahoo(sym):
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}", headers=UA, params={"range": "5d", "interval": "1d"}, timeout=60)
    x = r.json()["chart"]["result"][0]
    idx = pd.to_datetime(x["timestamp"], unit="s", utc=True).tz_convert("America/New_York").strftime("%m-%d")
    return list(zip(idx, [round(c, 3) if c else c for c in x["indicators"]["quote"][0]["close"]]))[-3:]


def treasury():
    u = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all"
         "?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv")
    r = requests.get(u, headers=UA, timeout=60)
    print("  재무부 응답", r.status_code, r.headers.get("content-type"), repr(r.text[:300]))
    u2 = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&_format=csv"
    r2 = requests.get(u2, headers=UA, timeout=60)
    print("  재무부 응답2", r2.status_code, repr(r2.text[:300]))
    u3 = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month=202612"
    r3 = requests.get(u3, headers=UA, timeout=60)
    return f"xml {r3.status_code} {r3.text[-600:]!r}"


show("Cboe VIX 파일 마지막 줄", lambda: cboe("VIX"))
show("Cboe VIX3M 파일 마지막 줄", lambda: cboe("VIX3M"))
show("Cboe 풋콜 12-01 파일", lambda: cpce("2026-12-01"))
show("Cboe 풋콜 11-28 파일", lambda: cpce("2026-11-28"))
for s in ("DGS10", "DGS2", "BAMLH0A0HYM2", "DCOILWTICO", "VIXCLS", "IORB"):
    show(f"FRED {s}", lambda s=s: fred(s))
for s in ("^VIX", "^TNX", "CL=F", "HYG"):
    show(f"야후 {s}", lambda s=s: yahoo(s))
show("미국 재무부 수익률 곡선(최근 3일)", treasury)
