"""보고서 PDF를 드라이브 '콜로키움 수집데이터/2_report/' 에 저장 (실패해도 실행 기록 파일은 남음)."""
import base64
import json
import os
import sys

import requests

DIR = "콜로키움 수집데이터/2_report"
links = []

for f in sys.argv[1:]:
    body = {"token": os.environ["DRIVE_TOKEN"], "action": "put", "path": f"{DIR}/{os.path.basename(f)}",
            "data": base64.b64encode(open(f, "rb").read()).decode(), "mime": "application/pdf"}
    try:
        out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=300).json()
        link = f"https://drive.google.com/file/d/{out['id']}/view" if out.get("id") else out
        print(f"[드라이브] {os.path.basename(f)} {link}")
        if out.get("id"):    # 이름 = 날짜_때_번호_센터.pdf
            parts = os.path.basename(f)[:-4].split("_")
            links.append({"no": int(parts[2]), "name": parts[3], "url": link, "day": parts[0], "when": parts[1]})
    except Exception as e:  # noqa: BLE001
        print(f"[드라이브 저장 실패] {f}: {e}")

# 홈페이지(깃허브 페이지)용 링크 목록
if links:
    import datetime as dt
    kst = dt.datetime.utcnow() + dt.timedelta(hours=9)
    meta = {"when": f"{links[0]['day']} {links[0]['when']}", "made": f"{kst:%m-%d %H:%M}",
            "reports": sorted(links, key=lambda x: x["no"])}
    os.makedirs("out", exist_ok=True)
    json.dump(meta, open("out/links.json", "w", encoding="utf-8"), ensure_ascii=False)
