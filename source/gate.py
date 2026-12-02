"""매일 판정(12/2 의장 "주기가 다른 것을 디렉토리에 따로, 매일 작동해서 T, F로 구분"):
주기별 디렉토리의 gate.py가 오늘 받는지 T/F를 내고, T인 것만 그 주기의 워크플로를 실행한다.

  매일      source/stock(가격·수급·보유율·ETF 좌수·PER), source/market(시장지표)  ← 수집 시계(clock)가 정해진 시각에 실행
  주 1번    source/weekly       CFTC·팩트셋 PER·배당
  한 달 2번 source/semimonthly  FINRA 공매도
  분기      source/quarterly    13F·N-PORT·SEC 재무(·DART 재무)

실행: GITHUB_TOKEN=… GITHUB_REPOSITORY=… DRIVE_URL=… DRIVE_TOKEN=… python source/gate.py [--dry]
"""
import argparse
import datetime as dt
import os
import re
import sys
import time

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import db  # noqa: E402

API = "https://api.github.com/repos/" + os.environ.get("GITHUB_REPOSITORY", "Seung-Wook-Lee/colloquium-collect")
GH = {"Authorization": f"Bearer {os.environ.get('GITHUB_TOKEN', '')}", "Accept": "application/vnd.github+json"}
SEC_UA = {"User-Agent": "colloquium-research research-bot"}


def load(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(path.replace("/", "_"), os.path.join(HERE, path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def edgar_newer(S):
    """드라이브 SEC재무의 종목마다: EDGAR 최근 10-Q·10-K 접수일 > 드라이브 마지막 공시일 → 종목 목록"""
    last = S.groupby("ticker")["공시일"].max()
    cik = S.groupby("ticker")["cik"].first()
    out = []
    for t in last.index:
        try:
            c = int(float(cik[t]))
            j = requests.get(f"https://data.sec.gov/submissions/CIK{c:010d}.json", headers=SEC_UA, timeout=30).json()
            r = j["filings"]["recent"]
            f = [d for d, k in zip(r["filingDate"], r["form"]) if k in ("10-Q", "10-K", "20-F", "40-F")]
            if f and max(f) > last[t]:
                out.append(t)
        except Exception as e:  # noqa: BLE001
            print(f"[EDGAR] {t} 확인 못 함 ({e})")
        time.sleep(0.12)   # SEC 초당 10건 제한
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="판정만, 실행 안 함")
    a = ap.parse_args()
    kst = pd.Timestamp.now(tz="Asia/Seoul").date()
    et = pd.Timestamp.now(tz="America/New_York").date()
    rows = []

    # 주 1번
    m = db.read_market()
    have = {"CFTC": m["CFTC_AM_LONG"].last_valid_index() if "CFTC_AM_LONG" in m else "",
            "SP_FWD_PE": m["SP_FWD_PE"].last_valid_index() if "SP_FWD_PE" in m else ""}
    rows += load("weekly/gate.py").checks(kst, have)

    # 한 달 2번
    H = db.read_long("가격10년_공매도", dtype=str)
    rows += load("semimonthly/gate.py").checks(et, H["결제일"].max())

    # 분기
    Q = load("quarterly/gate.py")
    try:
        html = requests.get("https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets", headers=SEC_UA, timeout=60).text
        z = re.findall(r'href="[^"]*/([^"/]*form13f\.zip)"', html)
        rows.append(Q.check_13f(kst, z[0] if z else "", db.mark_get("13F")))
    except Exception as e:  # noqa: BLE001
        rows.append(("분기", "13F 기관 보유", "F", f"SEC 목록 확인 못 함 ({e})", None))
    try:
        html = requests.get("https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets", headers=SEC_UA, timeout=60).text
        b = set(re.findall(r"(\d{4}q\d)_nport\.zip", html))
        done = set(db.read_long("가격10년_ETF자금월별", dtype=str)["묶음"])
        rows.append(Q.check_nport(kst, b, done))
    except Exception as e:  # noqa: BLE001
        rows.append(("분기", "ETF 월별 자금(N-PORT)", "F", f"확인 못 함 ({e})", None))
    newer = []
    if Q.in_filing_season(et) is not None:
        newer = edgar_newer(db.read_long("가격10년_SEC재무", dtype=str))
    rows.append(Q.check_sec(et, newer))
    newer_kr = []
    if Q.dart_season(kst) is not None:
        sys.path[:0] = [os.path.join(HERE, "quarterly"), os.path.join(HERE, "stock")]
        import quarterly as QR
        newer_kr = list(QR.dart_newer(db.read_long("가격10년_DART재무", dtype={"ticker": str})))
    rows.append(Q.check_dart(kst, newer_kr))

    print(f"[판정] 한국 {kst} · 미국 동부 {et}")
    print("| 주기 | 자료 | 판정 | 이유 |\n|---|---|---|---|")
    for cyc, nm, tf, why, _ in rows:
        print(f"| {cyc} | {nm} | {tf} | {why} |")
    for cyc, nm, tf, why, run in rows:
        if tf == "T" and run and not a.dry:
            wf, inputs = run
            r = requests.post(f"{API}/actions/workflows/{wf}/dispatches", headers=GH,
                              json={"ref": "main", "inputs": {**inputs, "dry": "false"}}, timeout=30)
            print(f"[실행] {nm} → {wf} {inputs} ({r.status_code})")


if __name__ == "__main__":
    main()
