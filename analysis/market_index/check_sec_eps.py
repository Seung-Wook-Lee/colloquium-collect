"""미국 EPS 빈 종목(ASML·BRK-B·PEP) 원인 찾기: SEC companyfacts의 주당이익 태그·단위·서식과 드라이브 SEC재무 줄."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(ROOT, "source", "stock")]
import drive as DR  # noqa: E402
import sec_fund as S  # noqa: E402

D = DR.long("가격10년_SEC재무")
M = S.cik_map()
for tk in ("ASML", "BRK-B", "BRK.B", "PEP"):
    x = D[D["ticker"] == tk]
    print(f"== {tk}: 드라이브 줄 {len(x)}, 항목 {sorted(x['항목'].unique())[:12]}, CIK {M.get(tk)}")
    cik = M.get(tk)
    if not cik:
        continue
    F = S.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
    for ns, tags in F.get("facts", {}).items():
        for t, node in tags.items():
            if "PerShare" in t and ("Earning" in t or "Income" in t):
                for u, L in node["units"].items():
                    forms = sorted({r.get("form") for r in L})
                    last = max(L, key=lambda r: r.get("end", ""))
                    print(f"   {ns}:{t} [{u}] {len(L)}개 서식 {forms} 마지막 {last.get('end')} {last.get('val')}")
