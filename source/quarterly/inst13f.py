"""기관 보유(13F) 수집 — 수급분석센터 미국 FLOW05 (Gompers·Metrick, 2001). 의장 12/1 18:54 "자료부터 모으세요".

출처: SEC Form 13F 데이터 묶음(분기마다 3달치 제출분, https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets).
- 운용 자산 1억 달러 이상 기관이 분기말 보유 주식을 신고한 것. 13F-HR(원본)만, 주식(SH)만, 풋·콜 옵션 뺌.
- 종목 찾기: 유니버스 미국 개별주의 SEC 등록 이름(company_tickers.json)과 13F 발행사 이름을 맞춰 CUSIP을 찾는다.
  같은 이름 CUSIP이 여럿이면 보유 금액이 가장 큰 것(보통주). 이름이 달라 못 찾는 것은 CUSIP_FIX에 손으로 적는다.
- 드라이브 가격10년_13F.csv.gz: 분기말·ticker·cusip·발행사·기관수·보유주식 (있는 분기는 다시 받지 않음).

실행: python source/quarterly/inst13f.py [--n 9] [--dry]
"""
import argparse
import gzip
import io
import re
import zipfile

import pandas as pd
import requests

import os  # noqa: E402
import sys  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "stock"))
from collect import DB_DIR, drive_get, drive_put  # noqa: E402

UA = {"User-Agent": "colloquium-research research-bot"}
PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
PATH = f"{DB_DIR}/가격10년_13F.csv.gz"
CUSIP_FIX = {   # 이름이 달라 못 찾는 종목(13F 발행사 이름과 기관수로 확인함, 12/1)
    "WM": "94106L109", "LOW": "548661107", "DIS": "254687106", "STX": "G7997R103", "ASML": "N07059210",
    "TSM": "874039100", "RCL": "V7780T103", "BNY": "064058100", "CSCO": "17275R102", "IBM": "459200101"}
DROP = {"INC", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED", "PLC", "NV", "SA", "AG", "SE", "HLDGS", "HOLDINGS",
        "HLDG", "THE", "CL", "CLASS", "A", "B", "C", "COM", "SHS", "NEW", "DEL", "GROUP", "GRP", "INCORPORATED", "ORD", "LP"}


def norm(s):
    w = re.sub(r"[^A-Z0-9 ]", " ", str(s).upper().replace("&", " AND ")).split()
    return "".join(x for x in w if x not in DROP)


def zips():
    html = requests.get(PAGE, headers=UA, timeout=60).text
    return ["https://www.sec.gov" + h for h in re.findall(r'href="([^"]*form13f\.zip)"', html)]


def one(url, raw=None):
    """zip 하나 → (분기말, cusip, 이름, 기관수, 보유주식, 금액)"""
    raw = raw or requests.get(url, headers=UA, timeout=600).content
    z = zipfile.ZipFile(io.BytesIO(raw))
    f = {n.rsplit("/", 1)[-1].upper(): n for n in z.namelist()}   # 오래된 묶음은 폴더 안에 들어 있음
    sub = pd.read_csv(z.open(f["SUBMISSION.TSV"]), sep="\t", dtype=str)
    sub = sub[sub["SUBMISSIONTYPE"] == "13F-HR"]
    it = pd.read_csv(z.open(f["INFOTABLE.TSV"]), sep="\t", dtype=str, quoting=3,
                     usecols=["ACCESSION_NUMBER", "NAMEOFISSUER", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"])
    it = it[(it["SSHPRNAMTTYPE"] == "SH") & it["PUTCALL"].isna()]
    it = it.merge(sub[["ACCESSION_NUMBER", "CIK", "PERIODOFREPORT"]], on="ACCESSION_NUMBER")
    it["주"] = pd.to_numeric(it["SSHPRNAMT"], errors="coerce")
    it["금액"] = pd.to_numeric(it["VALUE"], errors="coerce")
    it["분기말"] = pd.to_datetime(it["PERIODOFREPORT"], format="%d-%b-%Y").dt.strftime("%Y-%m-%d")
    it["CUSIP"] = it["CUSIP"].str.upper().str.strip()
    # 단위 착오 행 빼기(12/1): 금액 ÷ 주식 수 = 신고에 담긴 주가. 같은 분기·종목 중앙값과 견줘
    # 1배 근처(금액을 달러로 씀) 또는 1/1000 근처(옛 규칙대로 천 달러로 씀)는 정상.
    # 그보다 훨씬 작으면(1/5000 미만) 주식 칸에 금액을 넣은 것(예: 2026-06-30 한 연기금이 애플 64억 주로 신고), 5배 넘게 크면 주식 칸 오류.
    px = it["금액"] / it["주"]
    r = px / px.groupby([it["PERIODOFREPORT"], it["CUSIP"]]).transform("median")
    bad = (r < 0.0002) | (r > 5)
    print(f"[13F] 단위 착오로 뺀 줄 {int(bad.sum())}개 / {len(it)}개")
    it = it[~bad]
    it["NAMEOFISSUER"] = it["NAMEOFISSUER"].fillna("")
    nm = it.groupby(["CUSIP", "NAMEOFISSUER"]).size().reset_index(name="n").sort_values("n").drop_duplicates("CUSIP", keep="last")
    g = it.groupby(["분기말", "CUSIP"])
    out = pd.DataFrame({"기관수": g["CIK"].nunique(), "보유주식": g["주"].sum(), "금액": g["금액"].sum()}).reset_index()
    out["이름"] = out["CUSIP"].map(nm.set_index("CUSIP")["NAMEOFISSUER"])   # 가장 많이 쓴 발행사 이름
    print(f"[13F] {url.rsplit('/', 1)[-1]}: 신고 {len(sub)}건, 분기말 {sorted(out['분기말'].unique())[-3:]}")
    return out


def match(D, names):
    """ticker → cusip (이름 맞추기, 같은 이름이면 금액 큰 것)"""
    last = D[D["분기말"] == D["분기말"].max()].copy()
    last["n"] = last["이름"].map(norm)
    out = {}
    for t, nm in names.items():
        if t in CUSIP_FIX:
            out[t] = CUSIP_FIX[t]
            continue
        k = norm(nm)
        c = last[(last["n"] == k) | (last["n"].str.startswith(k[:8]) if len(k) >= 8 else False)]
        if len(c):
            out[t] = c.sort_values("기관수").iloc[-1]["CUSIP"]   # 같은 이름 여럿이면 신고 기관이 가장 많은 것(보통주)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=9, help="최근 데이터 묶음 몇 개(3달씩)")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    u = pd.read_csv(io.BytesIO(drive_get(f"{DB_DIR}/가격10년_유니버스.csv.gz")), compression="gzip", dtype=str)
    us = u[(u["시장"] == "미국") & (u["구분"] == "개별주")]["yfinance 티커"].dropna().tolist()
    sec = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA, timeout=60).json()
    title = {v["ticker"].replace(".", "-"): v["title"] for v in sec.values()}
    names = {t: title[t] for t in us if t in title}
    print(f"[유니버스] 미국 개별주 {len(us)}개, SEC 이름 있음 {len(names)}개")

    try:
        old = pd.read_csv(io.BytesIO(drive_get(PATH)), compression="gzip", dtype={"cusip": str})
    except FileNotFoundError:
        old = pd.DataFrame(columns=["분기말", "ticker", "cusip", "발행사", "기관수", "보유주식"])
    parts = [one(z) for z in zips()[: a.n]]
    D = pd.concat(parts)
    D = D.groupby(["분기말", "CUSIP"], as_index=False).agg(이름=("이름", "first"), 기관수=("기관수", "sum"),
                                                        보유주식=("보유주식", "sum"), 금액=("금액", "sum"))
    cus = match(D, names)
    miss = [t for t in us if t not in cus]
    print(f"[찾음] {len(cus)}개, 못 찾음 {len(miss)}개 {miss}")
    rows = []
    for t, c in cus.items():
        x = D[D["CUSIP"] == c]
        for _, r in x.iterrows():
            rows.append({"분기말": r["분기말"], "ticker": t, "cusip": c, "발행사": r["이름"], "기관수": int(r["기관수"]),
                         "보유주식": int(r["보유주식"])})
    new = pd.DataFrame(rows)
    new = new[new["분기말"].str[5:].isin(["03-31", "06-30", "09-30", "12-31"])]   # 분기말이 아닌 날짜로 낸 신고는 뺌
    new = new[new["분기말"] > new["분기말"].min()]   # 가장 오래된 분기는 앞 묶음이 없어 덜 모임 → 뺌
    # 분기 안 늦게 낸 신고가 다음 묶음에 들어가므로 같은 분기는 새로 계산한 값으로 바꿈
    A = pd.concat([old[~old["분기말"].isin(new["분기말"].unique())], new]).sort_values(["ticker", "분기말"])
    q = A["분기말"].max()
    show = A[A["분기말"] == q].sort_values("기관수", ascending=False).head(8)
    print(f"[13F] {len(A)}줄, 분기 {A['분기말'].nunique()}개, 마지막 {q}\n{show.to_string(index=False)}")
    for t in ("SNOW", "NVDA", "AAPL"):
        print(A[A["ticker"] == t].tail(3).to_string(index=False))
    if not a.dry:
        drive_put(PATH, gzip.compress(A.to_csv(index=False).encode("utf-8"), mtime=0), "application/x-gzip")
        print("[드라이브] 가격10년_13F 씀")


if __name__ == "__main__":
    main()
