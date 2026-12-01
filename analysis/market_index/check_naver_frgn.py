"""네이버 증권 종목별 외국인 표가 깃허브에서 어떻게 받아지는지 확인(외국인 보유율 10년, 12/2)."""
import re

import requests

h = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
     "Referer": "https://finance.naver.com/item/main.naver?code=005930"}
for url in ["https://finance.naver.com/item/frgn.naver?code=005930&page=1",
            "https://finance.naver.com/item/frgn.naver?code=005930&page=120"]:
    r = requests.get(url, headers=h, timeout=30)
    t = r.content.decode("euc-kr", "replace")
    print(url, r.status_code, len(t))
    i = t.find("보유율")
    print(t[i - 200:i + 2500] if i >= 0 else t[:1500])
    print(re.findall(r"\d{4}\.\d{2}\.\d{2}", t)[:5])
