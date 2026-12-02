"""중국 증권사 기업 보고서 표본(2_report/표본2_01~30.pdf, 12/2 23:17 10번이 빠져 남아 있던 것 고침)을 드라이브 휴지통으로.
드라이브 창구(Apps Script)의 'trash'."""
import json
import os

import requests

for i in range(1, 31):
    p = f"콜로키움 수집데이터/2_report/표본2_{i:02d}.pdf"
    body = {"token": os.environ["DRIVE_TOKEN"], "action": "trash", "path": p}
    out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=120).json()
    print(p, out)
