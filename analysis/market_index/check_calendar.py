"""공개 일정 확인(12/2 의장 "분기별로 받을 수 있는 것의 정확한 날짜"): 각 출처의 공식 공개 목록·일정표를 읽어 날짜를 찍는다."""
import re

import requests

UA = {"User-Agent": "colloquium-collect research@colloquium-collect.invalid"}


def get(u, **kw):
    r = requests.get(u, headers=UA, timeout=60, **kw)
    print(f"\n### {u} → {r.status_code}, {len(r.text)}자")
    return r.text


# 1. SEC 13F 자료 묶음: 공개 파일 목록(파일 이름 = 포함 기간)과 날짜
t = get("https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets")
for m in re.findall(r'href="([^"]+13f[^"]+\.zip)"', t, flags=re.I)[:12]:
    print(" ", m)
print(" ", re.findall(r"(?:Last|Updated|Posted)[^<]{0,80}", t)[:5])
# 2. SEC N-PORT 자료 묶음
t = get("https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets")
for m in re.findall(r'href="([^"]+nport[^"]+\.zip)"', t, flags=re.I)[:8]:
    print(" ", m)
# 3. FINRA 공매도 잔고 일정(결제일·공개일)
t = get("https://www.finra.org/filing-reporting/regulatory-filing-systems/short-interest")
rows = re.findall(r"<tr[^>]*>(.*?)</tr>", t, flags=re.S)
for r in rows[:40]:
    cells = [re.sub(r"<[^>]+>|&nbsp;", " ", c).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, flags=re.S)]
    if cells:
        print("  |", " | ".join(" ".join(c.split()) for c in cells))
# 4. CFTC 투자자 포지션 보고서 공개 일정
t = get("https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm")
for line in re.findall(r"(?:January|February|March|April|May|June|July|August|September|October|November|December)[^<]{0,60}", t)[:60]:
    print("  ", " ".join(line.split()))
