"""팩트셋 Earnings Insight 주소 모양·글 모양 확인 (의장 11/30 19:52 S&P500 PER 출처 = 팩트셋 주간 보고서)."""
import io
import re

import pandas as pd
import requests
from pypdf import PdfReader

UA = {"User-Agent": "colloquium-collect"}
HOSTS = ["https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/",
         "https://www.factset.com/hubfs/Resources%20Section/Research%20Desk/Earnings%20Insight/",
         "https://insight.factset.com/hubfs/Resources%20Section/Research%20Desk/Earnings%20Insight/"]
PE = re.compile(r"forward\s+12-month\s+P/E\s+ratio\s+(?:for\s+the\s+S&P\s+500\s+)?is\s+(\d{1,2}\.\d)", re.I)

r = requests.get("https://www.factset.com/earningsinsight", headers=UA, timeout=60)
print("안내 쪽", r.status_code, sorted(set(re.findall(r"https?://[^\"' ]+EarningsInsight[^\"' ]*\.pdf", r.text)))[:10])
for d in ["2026-11-20", "2026-11-21", "2025-11-21", "2024-11-22", "2023-11-17", "2022-11-18", "2021-11-19",
          "2020-11-20", "2019-11-22", "2018-11-16", "2017-11-17", "2016-11-18"]:
    t = pd.Timestamp(d)
    for h in HOSTS:
        for suf in ["", "A", "a"]:
            u = f"{h}EarningsInsight_{t:%m%d%y}{suf}.pdf"
            try:
                g = requests.get(u, headers=UA, timeout=60)
            except Exception as e:
                print(d, "오류", e)
                continue
            if g.status_code == 200 and g.content[:4] == b"%PDF":
                txt = " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(g.content)).pages[:3])
                m = PE.search(txt)
                i = txt.lower().find("p/e ratio")
                print(d, "찾음", u, "PER", m.group(1) if m else None, "|", re.sub(r"\s+", " ", txt[max(i - 60, 0):i + 160]))
                break
        else:
            continue
        break
    else:
        print(d, "없음")
