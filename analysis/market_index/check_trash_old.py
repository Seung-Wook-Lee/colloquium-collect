"""1_data 안 가격10년이 아닌 옛 파일 11개를 드라이브 휴지통으로(12/2 대표 "가격 10년 이외의 것은 필요 없으면 다 지워").
지금 코드가 읽지 않는 것만. 드라이브 창구(Apps Script)의 'trash'."""
import json
import os

import requests

D = "콜로키움 수집데이터/1_data/"
NAMES = ["신용잔고_일별.csv", "신용잔고율_표.csv.gz", "수급_공매도.csv.gz", "수급_장기펀드13F.csv.gz", "거래량10년_정제.csv.gz",
         "유니버스_층.csv.gz", "자료_품질.csv.gz", "정제_기록.csv.gz", "블록1_실행기록.json",
         "장기/시장블록이력.csv", "장기/노르웨이_보유_이력.csv.gz"]
for k in NAMES:
    body = {"token": os.environ["DRIVE_TOKEN"], "action": "trash", "path": D + k}
    out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=120).json()
    print(k, out)
