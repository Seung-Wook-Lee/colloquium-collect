"""한국 종목 EPS가 드라이브(가격10년_DART재무)에 안 들어간 까닭 찾기: DART 보고서의 주당이익 줄 이름·위치를 찍음."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "source", "quarterly"), os.path.join(ROOT, "source", "stock"), os.path.join(ROOT, "source")]
import dart  # noqa: E402

for code, nm in [("000270", "기아"), ("298040", "효성중공업"), ("010140", "삼성중공업"), ("028260", "삼성물산"), ("005930", "삼성전자")]:
    cc = dart.corp(code)
    for rc in ("11014", "11011"):
        rows = dart._rows(cc, 2025, rc)
        hit = [(x.get("sj_div"), x.get("account_id"), x.get("account_nm"), x.get("thstrm_amount")) for x in rows
               if "주당" in (x.get("account_nm") or "") or "PerShare" in (x.get("account_id") or "")]
        print(nm, code, rc, "줄", len(rows), "주당 줄", hit[:6], "| 고른 것", bool(dart._pick(rows, "희석EPS")))
print("오류", dart.ERR[-3:])
