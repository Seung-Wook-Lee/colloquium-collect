"""임시 — 13F 신고 운용사 전체 명단과 종목을 골라 움직이는 운용사의 보유를 2024-09-30 ~ 2026-06-30 여덟 분기 1번씩 받기
(대표님 12/28 12:51 "어떤 회사들을 수집할지 결정한 뒤 공통적으로 투자한 상위 기업을 뽑고 우리 기업과 비교", 12:53 "코딩해")

실행: 임시 워크플로 .github/workflows/임시_13F.yml (Run workflow 1번, 입력 없음). 13F만 받음 — 한투·매일 수집·홈페이지와 따로.
어디서: SEC Form 13F Data Sets, 분기마다 zip 1개, 모두 8번 (받을 때마다 1초 쉼). 실패면 다시 묻지 않고 멈춤.
어디로: 드라이브 '콜로키움 수집데이터/헤지펀드_data/13F/' (1_data가 아니라 홈페이지에는 들어가지 않음)
  13F_운용사명단_YYYY-MM-DD.parquet : 그 분기 13F-HR 신고 운용사 전체 (CIK, 운용사, 운용 금액, 보유 종목 수, 신고일)
  13F_운용사보유_YYYY-MM-DD.parquet : 운용 금액 10억 달러 이상·보유 1,000종목 이하 운용사의 주식 보유 (옵션 줄 뺌)
  이미 있는 분기는 SEC에 묻지 않음. 올리기 전 크기를 기록하고, 창구가 거절하면 멈춤.
지움: 여덟 분기가 드라이브에 들어간 것을 확인한 뒤 이 파일과 임시_13F.yml을 지우는 Pull Request. 드라이브 자료는 남김.
"""
import base64
import io
import os
import sys
import zipfile

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "공통"))
import 규칙 as R  # noqa: E402

DIR = "콜로키움 수집데이터/헤지펀드_data/13F"
BASE = "https://www.sec.gov/files"
S, D = f"{BASE}/structureddata/data/form-13f-data-sets", f"{BASE}/datastandardsinnovation/data/form-13f-data-sets"
# 가장 최근 묶음부터 거꾸로 8개 (대표님 12/28 13:01 "가장 최근 것부터 거꾸로 8번"), 목록은 data.gov 13F 자료 목록(12/28 13:00 확인) 그대로
QUARTERS = [("2026-06-30", f"{D}/01jun2026-31aug2026_form13f.zip"), ("2026-03-31", f"{S}/01mar2026-31may2026_form13f.zip"),
            ("2025-12-31", f"{S}/01dec2025-28feb2026_form13f.zip"), ("2025-09-30", f"{S}/01sep2025-30nov2025_form13f.zip"),
            ("2025-06-30", f"{S}/01jun2025-31aug2025_form13f.zip"), ("2025-03-31", f"{S}/01mar2025-31may2025_form13f.zip"),
            ("2024-12-31", f"{S}/01dec2024-28feb2025_form13f.zip"), ("2024-09-30", f"{S}/01sep2024-30nov2024_form13f.zip")]
SEC_H = {"User-Agent": "Colloquium Research admin@example.com", "Accept-Encoding": "gzip, deflate"}
MIN_AUM, MAX_N = 1_000_000_000, 1000
R.LIMIT["SEC 13F"] = 8


def table(z, part, cols, keep=None):
    """zip 안 TSV 하나에서 필요한 칸만, keep(접수번호 묶음)에 든 줄만 읽음"""
    name = next(n for n in z.namelist() if n.upper().endswith(f"{part}.TSV"))
    out = []
    for c in pd.read_csv(z.open(name), sep="\t", usecols=cols, dtype=str, chunksize=500_000):
        out.append(c if keep is None else c[c["ACCESSION_NUMBER"].isin(keep)])
    return pd.concat(out, ignore_index=True)


def quarter(raw, day):
    """zip 바이트 → (운용사 명단, 고른 운용사 보유). 원 보고 13F-HR만, 한 운용사가 여러 번 냈으면 마지막 접수."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    sub = table(z, "SUBMISSION", ["ACCESSION_NUMBER", "SUBMISSIONTYPE", "CIK", "FILING_DATE", "PERIODOFREPORT"])
    sub = sub[(sub["SUBMISSIONTYPE"] == "13F-HR") & (pd.to_datetime(sub["PERIODOFREPORT"], format="%d-%b-%Y") == pd.Timestamp(day))]
    sub = sub.assign(d=pd.to_datetime(sub["FILING_DATE"], format="%d-%b-%Y")).sort_values("d").groupby("CIK").tail(1)
    keep = set(sub["ACCESSION_NUMBER"])
    cov = table(z, "COVERPAGE", ["ACCESSION_NUMBER", "FILINGMANAGER_NAME"], keep)
    summ = table(z, "SUMMARYPAGE", ["ACCESSION_NUMBER", "TABLEENTRYTOTAL", "TABLEVALUETOTAL"], keep)
    m = sub.merge(cov, on="ACCESSION_NUMBER").merge(summ, on="ACCESSION_NUMBER", how="left")
    m["운용 금액"] = pd.to_numeric(m["TABLEVALUETOTAL"], errors="coerce")   # 달러 (2023-01-03부터)
    m["보유 종목 수"] = pd.to_numeric(m["TABLEENTRYTOTAL"], errors="coerce")
    names = m.rename(columns={"FILINGMANAGER_NAME": "운용사", "d": "신고일"})[["CIK", "운용사", "운용 금액", "보유 종목 수", "신고일"]]
    pick = m[(m["운용 금액"] >= MIN_AUM) & (m["보유 종목 수"] <= MAX_N)]
    info = table(z, "INFOTABLE", ["ACCESSION_NUMBER", "NAMEOFISSUER", "CUSIP", "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"],
                 set(pick["ACCESSION_NUMBER"]))
    info = info[info["PUTCALL"].isna() & (info["SSHPRNAMTTYPE"] == "SH")]
    h = info.merge(pick[["ACCESSION_NUMBER", "CIK"]], on="ACCESSION_NUMBER")
    h = pd.DataFrame({"CIK": h["CIK"], "발행사": h["NAMEOFISSUER"], "CUSIP": h["CUSIP"],
                      "주식 수": pd.to_numeric(h["SSHPRNAMT"], errors="coerce"), "평가액": pd.to_numeric(h["VALUE"], errors="coerce")})
    h = h.groupby(["CIK", "CUSIP"], as_index=False).agg({"발행사": "first", "주식 수": "sum", "평가액": "sum"})   # 같은 종목 여러 줄 합침
    return names.reset_index(drop=True), h, len(pick)


def put(drive, to_bytes, name, df):
    b = to_bytes(df)
    print(f"[13F 임시] {name} {len(b) / 1e6:.2f}MB 올리는 중", flush=True)   # 창구가 거절하면 R.Fail → 멈춤
    drive("put", path=f"{DIR}/{name}", data=base64.b64encode(b).decode())
    print(f"[13F 임시] {name} 올림: {len(df)}줄 {len(b) / 1e6:.2f}MB", flush=True)


def run(drive, to_bytes):
    have = {f["name"] for f in drive("list", path=DIR)["files"]}   # 폴더가 없으면 여기서 R.Fail → SEC에 묻지 않음
    for day, url in QUARTERS:
        if f"13F_운용사보유_{day}.parquet" in have:
            print(f"[13F 임시] {day} 이미 있음 → SEC에 묻지 않음", flush=True)
            continue
        raw = R.lib("SEC 13F", lambda u=url: R.once("SEC 13F 요청", "GET", u, headers=SEC_H)).content   # 받은 뒤 1초 쉼
        names, h, n = quarter(raw, day)
        del raw
        print(f"[13F 임시] {day} 신고 운용사 {len(names)}곳, 고른 운용사 {n}곳", flush=True)
        put(drive, to_bytes, f"13F_운용사명단_{day}.parquet", names)
        put(drive, to_bytes, f"13F_운용사보유_{day}.parquet", h)


if __name__ == "__main__":
    import collect   # 드라이브 창구 함수만 씀 (collect.main은 돌리지 않음)
    try:
        run(collect.drive, collect.to_bytes)
    except R.Fail as e:
        R.alert("SEC 13F", "13F 임시", str(e))
    print(f"[끝] 실패 {len(R.ALERTS)}개, 요청 수 {R.N}", flush=True)
    sys.exit(1 if R.ALERTS else 0)
