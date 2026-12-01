"""퇴짜 맞은 기업 보고서 표본 10개(2_report/표본_*.pdf)를 드라이브 휴지통으로. 드라이브 창구(Apps Script)의 'trash' 기능."""
import json
import os

import requests

NAMES = ["01_모닝스타_A", "02_모닝스타_B", "03_중국증권사_A", "04_중국증권사_B", "05_모틸랄오스왈_A", "06_모틸랄오스왈_B",
         "07_초상은행인터내셔널_A", "08_초상은행인터내셔널_B", "09_셰어드리서치", "10_한국증권사"]
for k in NAMES:
    p = f"콜로키움 수집데이터/2_report/표본_{k}.pdf"
    body = {"token": os.environ["DRIVE_TOKEN"], "action": "trash", "path": p}
    out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=120).json()
    print(p, out)
