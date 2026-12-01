"""그래프 많은 기업 보고서 고르기: 후보 PDF를 받아 쪽당 그림·표 이름표(그림/Figure/Exhibit/Chart/图/表) 수를 세고,
많은 순 10개를 드라이브 2_report/표본2_*.pdf 로 저장. 실행: python analysis/market_index/check_reports2.py"""
import base64
import json
import os
import re

import fitz
import requests

P = "https://stock.pstatic.net/stock-research/company/"
KR = ["16/20260731_company_338376000", "16/20260504_company_313308000", "16/20260209_company_285651000",
      "16/20260213_company_586151000", "57/20260429_company_536768000", "16/20260316_company_650926000",
      "16/20260415_company_431142000", "57/20260810_company_615013000", "16/20260325_company_697140000",
      "16/20260518_company_183020000", "16/20260130_company_650324000", "16/20260203_company_750783000",
      "16/20260206_company_731261000", "16/20260508_company_486286000", "57/20260514_company_603678000",
      "16/20260417_company_155137000", "15/20260210_company_821076000", "57/20260205_company_855969000",
      "57/20260227_company_323475000", "57/20260209_company_447570000", "57/20260504_company_216833000",
      "57/20260731_company_361159000", "15/20260504_company_971395000", "61/20260731_company_290990000",
      "61/20260504_company_589962000", "57/20260504_company_425948000", "64/20260413_company_467690000",
      "56/20260430_company_45691000"]
CN = ["H3_AP202601201818133618_1", "H3_AP202605251822845140_1", "H3_AP202605291823025471_1",
      "H3_AP202605261822880244_1", "H3_AP202605041821958448_1", "H3_AP202604031821016636_1",
      "H3_AP202607131826927038_1", "H3_AP202607031826699574_1", "H3_AP202604301821799024_1",
      "H3_AP202602131819914999_1"]
URLS = [P + k + ".pdf" for k in KR] + ["https://pdf.dfcfw.com/pdf/" + k + ".pdf" for k in CN] + [
    "https://home.imeritz.com/include/resource/research/WorkFlow/20261030172745579K_02.pdf",
    "https://investmentguruindia.com/editorial/uploads/news-pdf/8957c65c_TURTLEMI-20260916-MOFSL-IC-PG032.pdf"]
CAP = re.compile(r"^\s*(\[?그림|\[?차트|Figure|Exhibit|Chart|图表?|圖)\s*[\d０-９]", re.M)

rows = []
for u in URLS:
    try:
        r = requests.get(u, timeout=60)
        r.raise_for_status()
        d = fitz.open(stream=r.content, filetype="pdf")
        caps = sum(len(CAP.findall(p.get_text())) for p in d)
        imgs = sum(len(p.get_images()) for p in d)
        first = " ".join((d[0].get_text() or "").split())[:90]
        rows.append((caps / len(d), caps, len(d), imgs, u, first, r.content))
    except Exception as e:  # noqa: BLE001
        print("실패", u, e)
rows.sort(key=lambda x: (-x[0], -x[1]))
print("순위 | 쪽당 그림 | 그림 수 | 쪽 | 이미지 | 첫 줄")
for i, (dens, caps, n, imgs, u, first, _) in enumerate(rows):
    print(f"{i+1:2d} | {dens:.1f} | {caps} | {n} | {imgs} | {first} | {u}")
for i, row in enumerate([r for r in rows if r[2] >= 8][:10]):   # 8쪽 이상만 (요약 한두 장 빼고)
    body = {"token": os.environ["DRIVE_TOKEN"], "action": "put", "path": f"콜로키움 수집데이터/2_report/표본2_{i+1:02d}.pdf",
            "data": base64.b64encode(row[6]).decode(), "mime": "application/pdf"}
    out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=300).json()
    print(f"[드라이브] 표본2_{i+1:02d}.pdf {out.get('id')} {row[4]}")
