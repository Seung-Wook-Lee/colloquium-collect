"""Portfolio (첫 화면 판) — 읽기: 홈페이지/포트폴리오.json(종목·비중) + 유니버스 U + 종가 Cl → 화면 조각(높은 비중부터 한 줄 목록)
들어가는 것: ctx(U, Cl)  나오는 것: {"home": 첫 화면 Portfolio 판 HTML}
종목 이름을 누르면 ui.js가 새 창으로 차트 센터(#c3-티커)를 열어 그 종목 보고서를 먼저 보여 줌. 자료가 없는 종목은 누를 수 없게 옅게."""
import json
import os


import page as P
from 공용 import MISS

HERE = os.path.dirname(os.path.abspath(__file__))
# 판에 쓰는 한글 이름 (대표님 12/19 08:08 "여기는 이름을 한글로"). 없는 티커는 티커 그대로
# 비중마다 다른 야광색 (대표님 12/19 08:08 "%마다 야광색 다르게", "빨강 파랑 넣어도됨"). 큰 비중부터 무지개 차례, 목록 밖 비중은 돌려 씀
GLOW = ["251,113,133", "251,146,60", "250,204,21", "74,222,128", "56,189,248", "192,132,252"]   # 빨강·주황·노랑·초록·파랑·보라
KO = {"NVDA": "엔비디아", "AVGO": "브로드컴", "MRVL": "마벨", "MU": "마이크론", "TSM": "TSMC", "GOOGL": "알파벳", "MSFT": "마이크로소프트",
      "META": "메타", "AAPL": "애플", "AMZN": "아마존", "TSLA": "테슬라", "PLTR": "팔란티어", "SPCX": "스페이스X", "ANT": "앤트로픽",
      "SNOW": "스노우플레이크", "JPM": "JP모건", "BLK": "블랙록", "MA": "마스터카드", "CB": "처브", "JNJ": "존슨앤존슨", "LLY": "일라이릴리",
      "KO": "코카콜라", "WMT": "월마트", "HLT": "힐튼", "CCL": "카니발", "CAT": "캐터필러", "NEE": "넥스트에라", "ORCL": "오라클"}

CSS = """
#home .pf{border-radius:16px;padding:22px 30px 18px;background:#111a2c;color:#fff;border:1px solid rgba(255,255,255,.06);box-shadow:0 16px 34px -12px rgba(28,25,23,.55)}
#home .pf .pft{display:flex;gap:8px;margin:0 0 14px}
#home .pf .pft button{background:transparent!important;color:#94a3b8!important;border:1px solid rgba(255,255,255,.12)!important;border-radius:999px!important;font:600 .78rem Inter,'Noto Sans KR',sans-serif!important;padding:6px 14px!important;cursor:pointer;min-height:0!important}
#home .pf .pft button.on{background:#f8fafc!important;color:#0f172a!important;border-color:#f8fafc!important}
#home .pf .pft button small{font-weight:400;margin-left:6px;opacity:.7}
#home .pf .pfb{display:none}#home .pf .pfb.on{display:block}
#home .pf ul{list-style:none;margin:0;padding:0;max-width:360px}
#home .pf li{display:flex;justify-content:space-between;align-items:baseline;gap:16px;padding:7px 2px;border-bottom:1px solid rgba(255,255,255,.06);cursor:pointer}
#home .pf li:last-child{border-bottom:0}
#home .pf li span{font:600 .84rem Inter,'Noto Sans KR',sans-serif;color:#f1f5f9}
#home .pf li b{font:700 .84rem Inter,sans-serif;font-variant-numeric:tabular-nums;color:rgb(var(--g));text-shadow:0 0 8px rgba(var(--g),.75),0 0 2px rgba(var(--g),.9)}
#home .pf li:hover span{color:#fff;text-decoration:underline;text-underline-offset:3px}
#home .pf li.x{cursor:default;opacity:.45}#home .pf li.x:hover span{text-decoration:none}
#home .pf .sum{font-size:.68rem;color:#475569;margin-top:10px}
#home .pf .empty{font-size:.8rem;color:#64748b;padding:18px 0}
@media(max-width:760px){#home .pf{padding:18px 18px}#home .pf ul{max-width:none}}
"""


def table(items, U, Cl):
    """한 줄에 한 종목, 높은 비중부터 차분하게 (대표님 12/20 23:40 "1열로 차분하게, 높은 순서로, %만 비슷한 야광 색").
    이름은 흰 글씨, %만 비중마다 다른 야광색(같은 비중은 같은 색). 같은 비중 안에서는 포트폴리오.json에 적힌 차례."""
    names = {str(t): (str(n), str(m)) for t, n, m in zip(U["티커"], U["기업이름"], U["시장"])}
    order = sorted(set(w for _, w in items), reverse=True)
    rows = []
    for t, w in sorted(items, key=lambda x: -x[1]):
        n, m = names.get(t, (t, ""))
        if t not in names:
            MISS.append(f"포트폴리오: {t}가 유니버스에 없음")
        has = t in Cl.columns and Cl[t].dropna().size > 0
        label = n if (m != "미국" and t in names) else KO.get(t, t)
        g = GLOW[order.index(w) % len(GLOW)]
        rows.append(f"<li class='{'' if has else 'x'}' data-t='{P.esc(t)}' style='--g:{g}' title='{P.esc(n)}'>"
                    f"<span>{P.esc(label)}</span><b>{w:g}%</b></li>")
    return f"<ul>{''.join(rows)}</ul><div class='sum'>{len(items)}종목 · 합계 {sum(w for _, w in items):g}%</div>"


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
