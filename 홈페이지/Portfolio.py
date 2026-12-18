"""Portfolio (첫 화면 판) — 읽기: 홈페이지/포트폴리오.json(종목·비중) + 유니버스 U + 종가 Cl → 계산: 올해 수익률 → 화면 조각
들어가는 것: ctx(U, Cl)  나오는 것: {"home": 첫 화면 Portfolio 판 HTML}
종목 이름을 누르면 ui.js가 새 창으로 차트 센터(#c4-티커)를 열어 그 종목 보고서를 먼저 보여 줌. 자료가 없는 종목은 누를 수 없게 옅게."""
import json
import os

import pandas as pd

import page as P
from 공용 import MISS

HERE = os.path.dirname(os.path.abspath(__file__))

CSS = """
#home .pf{border-radius:16px;padding:22px 30px 18px;background:#111a2c;color:#fff;border:1px solid rgba(255,255,255,.06);box-shadow:0 16px 34px -12px rgba(28,25,23,.55)}
#home .pf .pft{display:flex;gap:8px;margin:0 0 14px}
#home .pf .pft button{background:transparent!important;color:#94a3b8!important;border:1px solid rgba(255,255,255,.12)!important;border-radius:999px!important;font:600 .78rem Inter,'Noto Sans KR',sans-serif!important;padding:6px 14px!important;cursor:pointer;min-height:0!important}
#home .pf .pft button.on{background:#f8fafc!important;color:#0f172a!important;border-color:#f8fafc!important}
#home .pf .pft button small{font-weight:400;margin-left:6px;opacity:.7}
#home .pf .pfb{display:none}#home .pf .pfb.on{display:block}
#home .pf table{width:100%;border-collapse:collapse;font-size:.82rem}
#home .pf th{font-size:.66rem;font-weight:500;color:#64748b;text-align:right;padding:6px 8px;border-bottom:1px solid rgba(255,255,255,.08)}
#home .pf th:nth-child(2){text-align:left}
#home .pf td{color:#cbd5e1;padding:7px 8px;border-bottom:1px solid rgba(255,255,255,.05);text-align:right;white-space:nowrap}
#home .pf td.no{color:#475569;font-size:.68rem;width:28px}
#home .pf td.nm{text-align:left;cursor:pointer;font-weight:700;color:#f8fafc}#home .pf td.nm:hover{text-decoration:underline}
#home .pf td.nm small{font-weight:400;color:#64748b;margin-left:8px;font-size:.7rem}
#home .pf tr.x td.nm{cursor:default;color:#64748b;text-decoration:none}
#home .pf td.w{width:40%}#home .pf .bar{display:flex;align-items:center;gap:10px;justify-content:flex-end}
#home .pf .bar i{display:block;height:6px;border-radius:3px;background:#e2b04a;opacity:.85}
#home .pf .bar b{font:600 .8rem Inter,sans-serif;min-width:34px;color:#e2e8f0}
#home .pf .pos{color:#f87171}#home .pf .neg{color:#60a5fa}
#home .pf .sum{font-size:.7rem;color:#64748b;margin-top:10px;text-align:right}
#home .pf .empty{font-size:.8rem;color:#64748b;padding:18px 0}
@media(max-width:760px){#home .pf{padding:18px 16px}#home .pf td.w{width:34%}#home .pf td.nm small{display:none}}
"""


def ytd(s):
    """올해 수익률(%): 지난해 마지막 종가 대비 마지막 종가. 자료가 없으면 None"""
    s = s.dropna()
    if s.empty:
        return None
    idx = pd.to_datetime(pd.Index(s.index).astype(str))
    y = idx[-1].year
    prev = s[idx.year < y]
    return None if prev.empty else float(s.iloc[-1] / prev.iloc[-1] - 1) * 100


def table(items, U, Cl):
    names = {str(t): (str(n), str(m)) for t, n, m in zip(U["티커"], U["기업이름"], U["시장"])}
    rows, top = [], max([w for _, w in items] or [1])
    for i, (t, w) in enumerate(sorted(items, key=lambda x: -x[1]), 1):
        n, m = names.get(t, (t, ""))
        if t not in names:
            MISS.append(f"포트폴리오: {t}가 유니버스에 없음")
        has = t in Cl.columns and Cl[t].dropna().size > 0
        k = ytd(Cl[t]) if has else None
        label = (f"{P.esc(t)}<small>{P.esc(n)}</small>" if m == "미국" else P.esc(n)) + ("" if has else "<small>자료 쌓이는 중</small>")
        kk = "—" if k is None else f"<span class='{'pos' if k >= 0 else 'neg'}'>{k:+.1f}%</span>"
        rows.append(f"<tr class='{'' if has else 'x'}'><td class='no'>{i}</td><td class='nm' data-t='{P.esc(t)}'>{label}</td>"
                    f"<td class='w'><div class='bar'><i style='width:{w / top * 100:.0f}%'></i><b>{w:g}%</b></div></td><td>{kk}</td></tr>")
    return ("<table><thead><tr><th></th><th>종목</th><th>비중</th><th>올해</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
            f"<div class='sum'>{len(items)}종목 · 합계 {sum(w for _, w in items):g}%</div>")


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
