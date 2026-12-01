"""전세계 증권사·리서치 기업 보고서 표본 PDF를 받아 실행 결과물(그림)로 올린다. 실행: python analysis/market_index/check_reports.py"""
import base64
import json
import os

import requests
from pypdf import PdfReader

URLS = {
    "01_모닝스타_A": "https://invest.firstrade.com/ms/equity_reports/sr/2026/0P000003MH_20260128_RT.pdf",
    "02_모닝스타_B": "https://invest.firstrade.com/ms/equity_reports/sr/2026/0P000003PC_20260115_RT.pdf",
    "03_중국증권사_A": "https://pdf.dfcfw.com/pdf/H3_AP202605291822987807_1.pdf",
    "04_중국증권사_B": "https://pdf.dfcfw.com/pdf/H3_AP202602111819869350_1.pdf",
    "05_모틸랄오스왈_A": "https://bsmedia.business-standard.com/_media/bs/data/market-reports/equity-brokertips/2026-07/17852171790.44020900.pdf",
    "06_모틸랄오스왈_B": "https://investmentguruindia.com/editorial/uploads/news-pdf/8957c65c_TURTLEMI-20260916-MOFSL-IC-PG032.pdf",
    "07_초상은행인터내셔널_A": "https://pdf.dfcfw.com/pdf/H3_AP202603201820659097_1.pdf",
    "08_초상은행인터내셔널_B": "https://pdf.dfcfw.com/pdf/H3_AP202605201822473314_1.pdf",
    "09_셰어드리서치": "https://www.septeni-holdings.co.jp/en/ir/library/4293_EN_20260907.pdf",
    "10_한국증권사": "https://stock.pstatic.net/stock-research/company/15/20260515_company_846553000.pdf",
}
for k, u in URLS.items():
    try:
        r = requests.get(u, timeout=60)
        r.raise_for_status()
        open(f"{k}.pdf", "wb").write(r.content)
        p = PdfReader(f"{k}.pdf")
        t = (p.pages[0].extract_text() or "")[:200].replace("\n", " ")
        print(f"{k}: {len(p.pages)}쪽 | {t}")
        body = {"token": os.environ["DRIVE_TOKEN"], "action": "put", "path": f"콜로키움 수집데이터/2_report/표본_{k}.pdf",
                "data": base64.b64encode(r.content).decode(), "mime": "application/pdf"}
        out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=300).json()
        print(f"[드라이브] 표본_{k}.pdf {out.get('id')}")
    except Exception as e:  # noqa: BLE001
        print(f"{k}: 실패 {e}")
