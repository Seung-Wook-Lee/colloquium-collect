"""12/2 빈 부분 채우기(한 번만, 다 채운 뒤 지움 — 의장 12/2 "코딩으로 따로 짜서. 다 수집한 뒤에는 삭제").
한투 접속 없음.
1. ETF 좌수 일별: SPDR 13개(XL*·SPY·SPYM) State Street 공식 이력으로 11/25 뒤 빈 날 채움
2. 주 1번: CFTC 새 보고서, 팩트셋 PER 빈 주
3. 13F: 드라이브에 이미 있는 묶음(6~8월 신고 = 6월 말 분기)을 수집기록_13F에 적음(판정이 같은 묶음을 다시 받지 않게)
"""
import gzip
import io
import os
import re
import sys

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "stock"), os.path.join(HERE, "weekly")]
import db  # noqa: E402
from collect import SPDR, spdr_hist  # noqa: E402
import weekly  # noqa: E402

# 1
E = db.read_long("가격10년_ETF좌수일별", dtype={"수집일": str, "코드": str})
meta = E.sort_values("수집일").drop_duplicates("코드", keep="last").set_index("코드")
rows = []
for t in sorted(SPDR & set(meta.index)):
    try:
        h = spdr_hist(t)
        last = E.loc[E["코드"] == t, "수집일"].max()
        h = h[h["날짜"].dt.strftime("%Y%m%d") > last]
        m = meta.loc[t]
        for _, x in h.iterrows():
            rows.append({"수집일": x["날짜"].strftime("%Y%m%d"), "번호": m.get("번호"), "이름": m.get("이름"), "시장": m.get("시장"),
                         "섹터/테마": m.get("섹터/테마"), "코드": t, "상장좌수": x["상장좌수"], "NAV": x["NAV"],
                         "순자산": x["상장좌수"] * x["NAV"], "좌수출처": "SPDR 이력", "순자산출처": "SPDR 이력"})
        print(f"[ETF좌수] {t} 마지막 {last} → 새 {len(h)}줄" + (f" (끝 {h['날짜'].max():%Y-%m-%d})" if len(h) else ""))
    except Exception as e:  # noqa: BLE001
        print(f"[ETF좌수] {t} 못 받음 ({e})")
if rows:
    A = pd.concat([E, pd.DataFrame(rows)]).drop_duplicates(["수집일", "코드"], keep="last").sort_values(["코드", "수집일"])
    db.write_long("가격10년_ETF좌수일별", A)
    print(f"[ETF좌수] {len(E)} → {len(A)}줄, 드라이브에 씀")
# 2
weekly.job_cftc(False)
weekly.job_factset(False, fill=True)
# 3
html = requests.get("https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets",
                    headers={"User-Agent": "colloquium-research research-bot"}, timeout=60).text
z = re.findall(r'href="[^"]*/([^"/]*form13f\.zip)"', html)[0]
q = db.read_long("가격10년_13F", dtype=str)["분기말"].max()
print(f"[13F] SEC 최신 묶음 {z}, 드라이브 마지막 분기말 {q}")
if q >= "2026-06-30" and z.startswith("01jun2026"):
    db.mark_put("13F", z)
    print(f"[수집기록] 13F {z}")
