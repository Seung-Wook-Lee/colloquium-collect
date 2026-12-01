"""보고서 PDF를 드라이브 '콜로키움 수집데이터/2_report/' 에 저장 (실패해도 실행 기록 파일은 남음)."""
import base64
import json
import os
import sys

import requests

DIR = "콜로키움 수집데이터/2_report"

for f in sys.argv[1:]:
    body = {"token": os.environ["DRIVE_TOKEN"], "action": "put", "path": f"{DIR}/{os.path.basename(f)}",
            "data": base64.b64encode(open(f, "rb").read()).decode(), "mime": "application/pdf"}
    try:
        out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=300).json()
        link = f"https://drive.google.com/file/d/{out['id']}/view" if out.get("id") else out
        print(f"[드라이브] {os.path.basename(f)} {link}")
    except Exception as e:  # noqa: BLE001
        print(f"[드라이브 저장 실패] {f}: {e}")
