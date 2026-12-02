"""미국 ETF 월별 자금 흐름 (SEC N-PORT, 2019년 4분기부터) → 드라이브 가격10년_ETF자금월별.csv.gz

11/30 의장: "ETF 수급이 왜 없어. 자료 모아서 구글 드라이브에 저장해. 당장."
- 일별 좌수(가격10년_ETF좌수일별)는 1년치뿐이라, 미국 증권거래위원회(SEC)가 공개하는 펀드 보고서(N-PORT)의
  월별 설정(B.6.a)·재투자(B.6.b)·환매(B.6.c) 금액을 받는다. 공개 묶음은 분기마다(2019q4~).
- 한 보고서에 석 달치: 첫째 달 = 보고일 두 달 전, 셋째 달 = 보고일이 있는 달(SEC 설명서).
  순유입 = 설정 + 재투자 − 환매 (달러). 같은 펀드·같은 달이 겹치면 늦게 낸 보고서(정정 포함)를 쓴다.
- 대상: 유니버스(가격10년_유니버스)에서 미국 ETF 전부. 티커 → SEC 시리즈 번호는 SEC company_tickers_mf.json.
  QQQ·SPY·DIA처럼 단위형 투자신탁(UIT)은 N-PORT를 내지 않아 없다.
- 이미 받은 분기 묶음은 다시 받지 않는다(파일의 '묶음' 칸).

실행: python source/quarterly/nport_flow.py [--dry] [--only 2026q2,2026q3]
필요한 시크릿: DRIVE_URL, DRIVE_TOKEN
"""
import argparse
import gzip
import io
import re
import tempfile
import time
import zipfile

import pandas as pd
import requests

import os  # noqa: E402
import sys  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stock"))
from collect import DB_DIR, drive_get, drive_put  # noqa: E402

SEC_UA = {"User-Agent": "colloquium-collect data collector research@colloquium-collect.invalid"}
PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets"
OUT = f"{DB_DIR}/가격10년_ETF자금월별.csv.gz"


def sec(url, stream=False):
    for i in range(5):
        r = requests.get(url, headers=SEC_UA, timeout=600, stream=stream)
        if r.status_code == 200:
            return r
        print(f"[SEC] {r.status_code} 다시 시도 {url}")
        time.sleep(10 * (i + 1))
    r.raise_for_status()


def targets():
    """유니버스 미국 ETF 티커 → SEC 시리즈 번호"""
    u = pd.read_csv(io.BytesIO(drive_get(f"{DB_DIR}/가격10년_유니버스.csv.gz")), compression="gzip", dtype=str)
    etf = u[(u["시장"] == "미국") & (u["구분"] == "ETF")]["yfinance 티커"].dropna().str.upper().unique().tolist()
    j = sec("https://www.sec.gov/files/company_tickers_mf.json").json()
    mf = pd.DataFrame(j["data"], columns=j["fields"])
    mf = mf[mf["symbol"].str.upper().isin(etf)].drop_duplicates("symbol")
    miss = sorted(set(etf) - set(mf["symbol"].str.upper()))
    print(f"[대상] 유니버스 미국 ETF {len(etf)}개 중 SEC 시리즈 있음 {len(mf)}개" + (f", 없음(단위형 투자신탁 등): {', '.join(miss)}" if miss else ""))
    return dict(zip(mf["seriesId"], mf["symbol"].str.upper()))


def bundles():
    html = sec(PAGE).text
    paths = sorted(set(re.findall(r'href="([^"]*?(\d{4}q\d)_nport\.zip)"', html)), key=lambda x: x[1])
    return [(q, "https://www.sec.gov" + p if p.startswith("/") else p) for p, q in paths]


def read_bundle(url, sids):
    with tempfile.TemporaryFile() as f:
        r = sec(url, stream=True)
        for chunk in r.iter_content(1 << 22):
            f.write(chunk)
        f.seek(0)
        z = zipfile.ZipFile(f)
        info = pd.read_csv(z.open("FUND_REPORTED_INFO.tsv"), sep="\t", low_memory=False, dtype={"SERIES_ID": str})
        sub = pd.read_csv(z.open("SUBMISSION.tsv"), sep="\t", low_memory=False)
    info = info[info["SERIES_ID"].isin(sids)].merge(sub[["ACCESSION_NUMBER", "FILING_DATE", "REPORT_DATE"]], on="ACCESSION_NUMBER")
    rows = []
    for _, r in info.iterrows():
        rep = pd.to_datetime(r["REPORT_DATE"], format="%d-%b-%Y", errors="coerce")
        if pd.isna(rep):
            rep = pd.to_datetime(r["REPORT_DATE"], errors="coerce")
        for k in (1, 2, 3):
            s, re_, rd = (pd.to_numeric(r.get(f"{c}_FLOW_MON{k}"), errors="coerce") for c in ("SALES", "REINVESTMENT", "REDEMPTION"))
            if pd.isna(s) and pd.isna(rd):
                continue
            mon = (rep - pd.DateOffset(months=3 - k)).strftime("%Y-%m")
            rows.append({"월": mon, "코드": sids[r["SERIES_ID"]], "시리즈": r["SERIES_ID"],
                         "설정": s, "재투자": re_, "환매": rd,
                         "순유입": (0 if pd.isna(s) else s) + (0 if pd.isna(re_) else re_) - (0 if pd.isna(rd) else rd),
                         "순자산": pd.to_numeric(r["NET_ASSETS"], errors="coerce") if k == 3 else float("nan"),
                         "보고일": rep.strftime("%Y-%m-%d"), "제출일": str(r["FILING_DATE"]), "접수번호": r["ACCESSION_NUMBER"]})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--only", default="", help="이 분기 묶음만 (예: 2026q2,2026q3)")
    a = ap.parse_args()
    sids = targets()
    try:
        old = pd.read_csv(io.BytesIO(drive_get(OUT)), compression="gzip", dtype=str)
        print(f"[읽기] 기존 {len(old)}줄, 묶음 {old['묶음'].nunique()}개")
    except FileNotFoundError:
        old = pd.DataFrame()
    done = set(old["묶음"]) if len(old) else set()
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    got = []
    for q, url in bundles():
        if (only and q not in only) or (not only and q in done):
            continue
        d = read_bundle(url, sids)
        d["묶음"] = q
        print(f"[{q}] {len(d)}줄 ({d['코드'].nunique() if len(d) else 0}개 ETF)")
        got.append(d)
    if not got:
        print("[끝] 새 묶음 없음")
        return
    new = pd.concat(got, ignore_index=True)
    allr = pd.concat([old, new.astype(str)], ignore_index=True) if len(old) else new.astype(str)
    allr = allr.sort_values(["코드", "월", "제출일", "접수번호"]).drop_duplicates(["코드", "월"], keep="last")
    allr = allr.sort_values(["월", "코드"]).reset_index(drop=True)
    print(f"[합] {len(allr)}줄, {allr['월'].min()}~{allr['월'].max()}, ETF {allr['코드'].nunique()}개")
    last = allr[allr["월"] == allr["월"].max()]
    print("[마지막 달 순유입, 억 달러] " + ", ".join(
        f"{c} {float(v) / 1e8:+.1f}" for c, v in last.set_index("코드")["순유입"].astype(float).sort_values().items()))
    if a.dry:
        print("[끝] 시험: 드라이브에 쓰지 않음")
        return
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(allr.to_csv(index=False).encode("utf-8"))
    drive_put(OUT, buf.getvalue(), "application/x-gzip")
    print(f"[끝] 드라이브에 씀: {OUT}")


if __name__ == "__main__":
    main()
