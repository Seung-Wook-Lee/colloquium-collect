"""임시 — 헤지펀드 15곳 13F 보유 2026년 1분기(3/31)·2분기(6/30) 1번씩 받기 (대표님 12/28 12:31 "이번 검정을 위한 수집 코드를 짜고, 수집이 다 된 뒤에는 코드 지워")

왜: 2026년 CTA 저점(3/30) 뒤 공식들이 찾은 기업에 헤지펀드 돈이 실제로 들어갔는지 3/31 → 6/30 보유 변화로 확인.
어디서: SEC Form 13F Data Sets (https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets), 분기마다 zip 1개, 1번만 요청.
어디로: 드라이브 '콜로키움 수집데이터/헤지펀드_data/13F/13F_보유_2026-03-31.parquet', '13F_보유_2026-06-30.parquet'
       (1_data가 아니라 깃허브 사본·홈페이지에는 들어가지 않음). 이미 있으면 그 분기는 SEC에 묻지 않음.
지움: 두 파일이 드라이브에 들어간 것을 확인한 뒤 이 파일과 collect.py 두 줄, 공통/규칙.py 두 줄을 지우는 Pull Request. 드라이브 자료는 남김.
규칙: SEC 요청은 공통/규칙.py once 하나로, 분기마다 1번, 실패면 다시 묻지 않고 그 뒤 분기도 묻지 않고 알림. 받은 뒤 1초 쉼. 받은 zip은 메모리에서만 읽고 버림.
"""
import io
import re
import zipfile

import pandas as pd

import 규칙 as R

DIR = "콜로키움 수집데이터/헤지펀드_data/13F"
BASE = "https://www.sec.gov/files"
QUARTERS = [("2026-03-31", f"{BASE}/structureddata/data/form-13f-data-sets/01mar2026-31may2026_form13f.zip"),
            ("2026-06-30", f"{BASE}/datastandardsinnovation/data/form-13f-data-sets/01jun2026-31aug2026_form13f.zip")]
# SEC 공정 접근 규칙: 이름·연락처를 밝힌 User-Agent, gzip 허용 (공개 코드 sec-edgar-downloader·edgartools와 같음)
SEC_H = {"User-Agent": "Colloquium Research admin@example.com", "Accept-Encoding": "gzip, deflate"}
# 헤지펀드 15곳 (12/28 11:39 명단): 13F 제출 이름 앞부분 (대문자, 점·쉼표 뺌)
FUNDS = {"CITADEL ADVISORS": "Citadel", "MILLENNIUM MANAGEMENT": "Millennium", "BRIDGEWATER ASSOCIATES": "Bridgewater",
         "ELLIOTT INVESTMENT MANAGEMENT": "Elliott", "D E SHAW & CO": "D.E. Shaw", "TWO SIGMA INVESTMENTS": "Two Sigma",
         "TWO SIGMA ADVISERS": "Two Sigma", "POINT72 ASSET MANAGEMENT": "Point72", "RENAISSANCE TECHNOLOGIES": "Renaissance",
         "BALYASNY ASSET MANAGEMENT": "Balyasny", "TIGER GLOBAL MANAGEMENT": "Tiger Global", "COATUE MANAGEMENT": "Coatue",
         "VIKING GLOBAL INVESTORS": "Viking", "LONE PINE CAPITAL": "Lone Pine", "WHALE ROCK CAPITAL": "Whale Rock",
         "MAVERICK CAPITAL": "Maverick"}
COLS = ["운용사", "제출 이름", "기준일", "발행사", "CUSIP", "주식 수", "평가액"]


def fund_of(name):
    n = re.sub(r"\s+", " ", re.sub(r"[.,]", " ", str(name).upper())).strip()
    return next((v for k, v in FUNDS.items() if n.startswith(k)), None)


def table(z, part, cols, keep=None):
    """zip 안 TSV 하나에서 필요한 칸만, keep(접수번호 묶음)에 든 줄만 읽음"""
    name = next(n for n in z.namelist() if n.upper().endswith(f"{part}.TSV"))
    out = []
    for c in pd.read_csv(z.open(name), sep="\t", usecols=cols, dtype=str, chunksize=500_000):
        out.append(c if keep is None else c[c["ACCESSION_NUMBER"].isin(keep)])
    return pd.concat(out, ignore_index=True)


def holdings(raw, day):
    """zip 바이트 → 15곳의 그 분기 보유 (원 보고 13F-HR만, 한 곳이 여러 번 냈으면 마지막 접수, 옵션 줄 뺌)"""
    z = zipfile.ZipFile(io.BytesIO(raw))
    sub = table(z, "SUBMISSION", ["ACCESSION_NUMBER", "SUBMISSIONTYPE", "CIK", "FILING_DATE", "PERIODOFREPORT"])
    sub = sub[(sub["SUBMISSIONTYPE"] == "13F-HR") & (pd.to_datetime(sub["PERIODOFREPORT"], format="%d-%b-%Y") == pd.Timestamp(day))]
    cov = table(z, "COVERPAGE", ["ACCESSION_NUMBER", "FILINGMANAGER_NAME"], set(sub["ACCESSION_NUMBER"]))
    cov["운용사"] = cov["FILINGMANAGER_NAME"].map(fund_of)
    m = sub.merge(cov.dropna(subset=["운용사"]), on="ACCESSION_NUMBER")
    m = m.assign(d=pd.to_datetime(m["FILING_DATE"], format="%d-%b-%Y")).sort_values("d").groupby("CIK").tail(1)
    info = table(z, "INFOTABLE", ["ACCESSION_NUMBER", "NAMEOFISSUER", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"],
                 set(m["ACCESSION_NUMBER"]))
    info = info[info["PUTCALL"].isna() & (info["SSHPRNAMTTYPE"] == "SH")]
    df = info.merge(m[["ACCESSION_NUMBER", "운용사", "FILINGMANAGER_NAME"]], on="ACCESSION_NUMBER")
    df = df.rename(columns={"FILINGMANAGER_NAME": "제출 이름", "NAMEOFISSUER": "발행사"})
    df["기준일"] = pd.Timestamp(day)
    df["주식 수"] = pd.to_numeric(df["SSHPRNAMT"], errors="coerce")
    df["평가액"] = pd.to_numeric(df["VALUE"], errors="coerce")   # 달러 (2023-01-03부터)
    return df[COLS].reset_index(drop=True), sorted(set(m["운용사"]))


def run(drive, to_bytes):
    """collect.py가 부름. drive = collect.drive, to_bytes = collect.to_bytes"""
    import base64
    have = {f["name"] for f in drive("list", path=DIR)["files"]}   # 폴더가 없으면 여기서 R.Fail → SEC에 묻지 않음
    for day, url in QUARTERS:
        name = f"13F_보유_{day}.parquet"
        if name in have:
            print(f"[13F 임시] {name} 이미 있음 → SEC에 묻지 않음", flush=True)
            continue
        raw = R.once("SEC 13F", "GET", url, headers=SEC_H).content   # 실패면 R.Fail → 그 뒤 분기도 묻지 않음
        df, got = holdings(raw, day)
        del raw
        miss = sorted(set(FUNDS.values()) - set(got))
        if miss:
            R.alert("SEC 13F", f"{day} 운용사 못 찾음", ", ".join(miss))
        drive("put", path=f"{DIR}/{name}", data=base64.b64encode(to_bytes(df)).decode())
        print(f"[13F 임시] {name} 올림: {len(got)}곳 {len(df)}줄", flush=True)
