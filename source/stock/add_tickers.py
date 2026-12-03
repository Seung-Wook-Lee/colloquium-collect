"""유니버스 편입 (의장 지시가 있을 때만 손으로 실행)

11/29 15:46 의장: "SPYG·BIL·IWF·IWD·MGK 5개 수집해도 됨. 모두 구글 드라이브에 넣고 쓰도록,
유니버스에도 포함시키고. 10년치 모으도록."

하는 일
1. Yahoo에서 10년치 일봉을 받아 드라이브 가격10년_{시가,고가,저가,종가,거래량}.csv.gz 에 새 칸으로 넣는다.
   - 기존 10년치와 같은 방식: 종가 = 배당·분할 고친 값(adjclose), 시가·고가·저가도 같은 비율로 고침, 거래량은 그대로.
   - 이미 값이 있는 칸은 건드리지 않는다(빈칸만 채움). 다른 종목 칸은 손대지 않는다.
2. 드라이브 가격10년_유니버스.csv.gz 에 한 줄씩 더한다(이미 있으면 그대로).
3. 그 뒤로는 매일 수집(collect.py)이 종가 파일 칸을 보고 자동으로 하루치씩 붙인다(한투).

실행: python source/stock/add_tickers.py --tickers SPYG,BIL,IWF,IWD,MGK [--dry]
필요한 시크릿: DRIVE_URL, DRIVE_TOKEN
"""
import argparse
import gzip
import io
import time

import pandas as pd
import requests

from collect import DB_DIR, FIELDS, drive_get, drive_put

# 유니버스 줄에 넣을 내용(층은 기존 지수 ETF와 같은 U0)
INFO = {
    "SNOW": "클라우드 데이터 플랫폼(소프트웨어)",
    "SPYG": "미국 S&P500 성장주",
    "BIL": "현금성(1~3개월 국채)",
    "IWF": "미국 러셀1000 성장주",
    "IWD": "미국 러셀1000 가치주",
    "MGK": "미국 초대형 성장주",
}
REASON = "의장 편입 지시(11/29 15:46, 퀀트센터 그래프용)"
DAY = "2026-11-29"
# 개별주 편입: 층·구분·이유 (12/1 10:52 의장 "우리 유니버스에 스노우플레이크를 넣는다")
STOCK = {"SNOW": ("U2", "빅테크·소프트웨어·인터넷", "개별주", "의장 편입 지시(12/1 10:52)", "2026-12-01")}
# 테마 ETF: 같은 성격 ETF가 있는 층에 넣음 (12/3 의장 "이걸 유니버스에 넣자" — 사이버보안 ETF)
INFO["CIBR"] = "사이버보안 ETF (First Trust NASDAQ Cybersecurity)"
SAME = {"CIBR": ("SOXQ", "ETF", "의장 편입 지시(12/3 15:23)", "2026-12-03")}
INFO["IBB"] = "바이오테크 ETF (iShares Nasdaq Biotechnology)"
SAME["IBB"] = ("LLY", "ETF", "편입 지시(12/3 15:30)", "2026-12-03")


def yahoo(t, years=10):
    """Yahoo 일봉 → DataFrame(날짜 × 시가·고가·저가·종가·거래량), 정식 이름, 거래소"""
    end = int(time.time())
    start = end - int(years * 365.25 * 86400) - 30 * 86400
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}"
    for i in range(4):
        r = requests.get(url, params={"period1": start, "period2": end, "interval": "1d", "events": "div,split"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        if r.ok:
            break
        print(f"[야후] {t} 다시 시도 ({r.status_code})")
        time.sleep(5 * (i + 1))
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    adj = res["indicators"]["adjclose"][0]["adjclose"]
    d = pd.DataFrame({"시가": q["open"], "고가": q["high"], "저가": q["low"], "종가raw": q["close"],
                      "거래량": q["volume"], "종가": adj},
                     index=pd.to_datetime(res["timestamp"], unit="s", utc=True)
                     .tz_convert(res["meta"]["exchangeTimezoneName"]).strftime("%Y-%m-%d"))
    d = d[~d.index.duplicated(keep="last")].dropna(subset=["종가"])
    k = d["종가"] / d["종가raw"]
    for c in ("시가", "고가", "저가"):
        d[c] = d[c] * k
    meta = res["meta"]
    return d[FIELDS], meta.get("longName") or meta.get("shortName") or t, meta.get("fullExchangeName", "")


def put_gz(path, df, dry):
    if dry:
        return
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(df.to_csv(index=False if "번호" in df.columns else True).encode("utf-8"))
    drive_put(path, buf.getvalue(), "application/x-gzip")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    tickers = [t.strip().upper() for t in a.tickers.split(",") if t.strip()]

    got, names = {}, {}
    for t in tickers:
        d, name, ex = yahoo(t)
        got[t], names[t] = d, (name, ex)
        print(f"[야후] {t} {name} ({ex}) {len(d)}일 {d.index[0]}~{d.index[-1]} 마지막 종가 {d['종가'].iloc[-1]:.2f}")

    # 1. 가격 다섯 파일
    for f in FIELDS:
        path = f"{DB_DIR}/가격10년_{f}.csv.gz"
        df = pd.read_csv(io.BytesIO(drive_get(path)), compression="gzip", index_col=0)
        name = df.index.name or "Date"
        df.index = df.index.astype(str)
        first = df.index.min()
        rows0, cols0 = df.shape
        miss = [t for t in got if t not in df.columns]
        df = pd.concat([df, pd.DataFrame(float("nan"), index=df.index, columns=miss)], axis=1)
        for t, d in got.items():
            s = d[f][d.index >= first]           # 기존 파일 시작일보다 앞은 넣지 않음(10년치 맞춤)
            new = s[~s.index.isin(df.index)]
            if len(new):
                df = pd.concat([df, pd.DataFrame(index=new.index)])
            cur = df[t].reindex(s.index)
            fill = s[cur.isna()]
            df.loc[fill.index, t] = fill.values
        df = df.sort_index()
        df.index.name = name
        print(f"[{f}] 칸 {cols0}→{df.shape[1]}, 줄 {rows0}→{df.shape[0]}, "
              + ", ".join(f"{t} {df[t].notna().sum()}일" for t in got))
        put_gz(path, df, a.dry)

    # 2. 유니버스 줄
    path = f"{DB_DIR}/가격10년_유니버스.csv.gz"
    u = pd.read_csv(io.BytesIO(drive_get(path)), compression="gzip", dtype=str)
    have = set(u["yfinance 티커"].dropna())
    add = []
    for t in tickers:
        if t in have:
            print(f"[유니버스] {t} 이미 있음 → 그대로")
            continue
        layer, lname, kind, why, day = STOCK.get(t, ("U0", "지수·채권·현금·금·해외", "ETF", REASON, DAY))
        if t in SAME:   # 같은 성격 종목의 층을 그대로 씀
            ref, kind, why, day = SAME[t]
            row = u[u["yfinance 티커"] == ref]
            if len(row):
                layer, lname = row["층"].iloc[0], row["층 이름"].iloc[0]
            print(f"[유니버스] {t}: {ref}와 같은 층 {layer} {lname}")
        nums = pd.concat([u["번호"], pd.Series([r["번호"] for r in add], dtype=str)])
        n = int(nums.str.extract(rf"^{layer}-(\d+)$")[0].dropna().astype(int).max()) + 1
        nm, ex = names[t]
        add.append({"번호": f"{layer}-{n}", "원본 표기": t, "정식 종목명": nm, "시장": "미국", "거래소": ex,
                    "구분": kind, "섹터/테마": INFO.get(t, ""), "코드": t, "yfinance 티커": t,
                    "pykrx 코드": "(해당 없음)", "선정 이유(원본)": why, "보유/관심": "관심",
                    "코드 확인": "야후 확인", "편입일": day, "층": layer, "층 이름": lname})
    for r in add:   # 그 층 마지막 줄 바로 뒤에 넣음
        k = u[u["층"] == r["층"]].index.max()
        u = pd.concat([u.loc[:k], pd.DataFrame([r]), u.loc[k + 1:]], ignore_index=True)
    if add:
        print(f"[유니버스] {len(add)}줄 추가: " + ", ".join(f"{r['번호']} {r['코드']}" for r in add) + f" → 모두 {len(u)}줄")
        put_gz(path, u, a.dry)
    print("끝" + (" (시험: 드라이브에 쓰지 않음)" if a.dry else ""))


if __name__ == "__main__":
    main()
