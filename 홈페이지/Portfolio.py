"""Portfolio (첫 화면 판) — 읽기: 홈페이지/포트폴리오.json(종목·비중) + 유니버스 U + 종가 Cl → 화면 조각(번호·종목·비중)
들어가는 것: ctx(U, Cl)  나오는 것: {"home": 첫 화면 Portfolio 판 HTML}
종목 이름을 누르면 ui.js가 새 창으로 차트 센터(#c4-티커)를 열어 그 종목 보고서를 먼저 보여 줌. 자료가 없는 종목은 누를 수 없게 옅게."""
import json
import os


import page as P
from 공용 import MISS

HERE = os.path.dirname(os.path.abspath(__file__))

CSS = """
#home .pf{border-radius:16px;padding:22px 30px 18px;background:#111a2c;color:#fff;border:1px solid rgba(255,255,255,.06);box-shadow:0 16px 34px -12px rgba(28,25,23,.55)}
#home .pf .pft{display:flex;gap:8px;margin:0 0 12px}
#home .pf .pft button{background:transparent!important;color:#94a3b8!important;border:1px solid rgba(255,255,255,.12)!important;border-radius:999px!important;font:600 .78rem Inter,'Noto Sans KR',sans-serif!important;padding:6px 14px!important;cursor:pointer;min-height:0!important}
#home .pf .pft button.on{background:#f8fafc!important;color:#0f172a!important;border-color:#f8fafc!important}
#home .pf .pft button small{font-weight:400;margin-left:6px;opacity:.7}
#home .pf .pfb{display:none}#home .pf .pfb.on{display:block}
#home .pf ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;column-gap:40px}
#home .pf li{display:flex;align-items:center;gap:12px;height:40px;border-bottom:1px solid rgba(255,255,255,.06);cursor:pointer}
#home .pf li .no{width:18px;font:500 .66rem Inter,sans-serif;color:#475569;text-align:right}
#home .pf li .nm{flex:1;font:700 .9rem Inter,'Noto Sans KR',sans-serif;color:#f8fafc;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#home .pf li .w{font:500 .76rem Inter,sans-serif;color:#94a3b8}
#home .pf li:hover .nm{text-decoration:underline}
#home .pf li.x{cursor:default}#home .pf li.x .nm{color:#64748b;text-decoration:none}
#home .pf .sum{font-size:.68rem;color:#475569;margin-top:10px;text-align:right}
#home .pf .empty{font-size:.8rem;color:#64748b;padding:18px 0}
#home .pf ol{grid-auto-flow:column}
@media(max-width:760px){#home .pf{padding:18px 16px}#home .pf ol{grid-template-columns:1fr;grid-template-rows:none!important;grid-auto-flow:row}}
"""


def table(items, U, Cl):
    """종목만: 번호 · 이름 · 비중 (대표님 12/19 07:30 "수익률도 빼고 종목만 이쁘게", 막대 그래프 뺌). 줄 높이는 모두 같게"""
    names = {str(t): (str(n), str(m)) for t, n, m in zip(U["티커"], U["기업이름"], U["시장"])}
    rows = []
    for i, (t, w) in enumerate(sorted(items, key=lambda x: -x[1]), 1):
        n, m = names.get(t, (t, ""))
        if t not in names:
            MISS.append(f"포트폴리오: {t}가 유니버스에 없음")
        has = t in Cl.columns and Cl[t].dropna().size > 0
        label = t if m == "미국" else n
        rows.append(f"<li class='{'' if has else 'x'}' data-t='{P.esc(t)}'><span class='no'>{i}</span>"
                    f"<span class='nm'>{P.esc(label)}</span><span class='w'>{w:g}%</span></li>")
    half = (len(rows) + 1) // 2   # 넓은 화면은 왼쪽 칸 1~13, 오른쪽 칸 14~25 (위에서 아래로 읽음)
    return f"<ol style='grid-template-rows:repeat({half},auto)'>{''.join(rows)}</ol><div class='sum'>{len(items)}종목 · 합계 {sum(w for _, w in items):g}%</div>"


def run(ctx):
    J = json.load(open(os.path.join(HERE, "포트폴리오.json"), encoding="utf-8"))["포트폴리오"]
    tabs, bodies = [], []
    for i, p in enumerate(J):
        on = " on" if i == 0 else ""
        tabs.append(f"<button class='{on.strip()}' data-pf='{i}'>{P.esc(p['이름'])}<small>{P.esc(p.get('부제', ''))}</small></button>")
        items = [(str(t), float(w)) for t, w in p["종목"]]
        body = table(items, ctx["U"], ctx["Cl"]) if items else "<div class='empty'>아직 종목이 없습니다.</div>"
        bodies.append(f"<div class='pfb{on}' data-pf='{i}'>{body}</div>")
    return {"home": f"<style>{CSS}</style><div class='pf'><div class='pft'>{''.join(tabs)}</div>{''.join(bodies)}</div>"}
