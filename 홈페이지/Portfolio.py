"""Portfolio (첫 화면 판) — 읽기: 홈페이지/포트폴리오.json(종목·비중) + 유니버스 U + 종가 Cl → 화면 조각(비중별 줄)
들어가는 것: ctx(U, Cl)  나오는 것: {"home": 첫 화면 Portfolio 판 HTML}
종목 이름을 누르면 ui.js가 새 창으로 차트 센터(#c3-티커)를 열어 그 종목 보고서를 먼저 보여 줌. 자료가 없는 종목은 누를 수 없게 옅게."""
import json
import os


import page as P
from 공용 import MISS

HERE = os.path.dirname(os.path.abspath(__file__))
# 판에 쓰는 한글 이름 (대표님 12/19 08:08 "여기는 이름을 한글로"). 없는 티커는 티커 그대로
KO = {"NVDA": "엔비디아", "AVGO": "브로드컴", "MRVL": "마벨", "MU": "마이크론", "TSM": "TSMC", "GOOGL": "알파벳", "MSFT": "마이크로소프트",
      "META": "메타", "AAPL": "애플", "AMZN": "아마존", "TSLA": "테슬라", "PLTR": "팔란티어", "SPCX": "스페이스X", "ANT": "앤트로픽",
      "SNOW": "스노우플레이크", "JPM": "JP모건", "BLK": "블랙록", "MA": "마스터카드", "CB": "처브", "JNJ": "존슨앤존슨", "LLY": "일라이릴리",
      "KO": "코카콜라", "WMT": "월마트", "HLT": "힐튼", "CCL": "카니발", "CAT": "캐터필러", "NEE": "넥스트에라", "ORCL": "오라클"}

CSS = """
#home .pf{width:fit-content;max-width:100%;box-sizing:border-box;border-radius:16px;padding:22px 28px 20px;background:#fffdf8;color:#292524;border:1px solid #ece3cf;box-shadow:0 14px 30px -18px rgba(15,23,42,.45)}
#home .pf .hd{display:flex;align-items:baseline;gap:10px;margin:0 0 12px}#home .pf .hd b{font-size:.92rem;font-weight:500}#home .pf .hd span{font-size:.72rem;color:#a8a29e}
#home .pf .r{display:flex;align-items:baseline;padding:6px 0;font-size:.84rem;line-height:1.7;border-top:1px solid #f1eadb;word-break:keep-all}#home .pf .r:first-of-type{border-top:0}
#home .pf .r>em{font-style:normal;font-weight:500;color:#0b5a35;font-variant-numeric:tabular-nums;text-align:right;width:2.6em;margin-right:12px;flex:none}
#home .pf ul{list-style:none;margin:0;padding:0;white-space:nowrap}#home .pf li{display:inline;cursor:pointer}#home .pf li:hover{color:#0b5a35}
#home .pf li:not(:last-child)::after{content:", ";color:#292524}#home .pf ul.a li:last-child::after{content:","}
#home .pf li.x{cursor:default;color:#a8a29e}#home .pf li.x:hover{color:#a8a29e}
#home .pf .empty{font-size:.8rem;color:#78716c;padding:12px 0}
@media(max-width:760px){#home .pf{width:auto;padding:18px}#home .pf ul{white-space:normal;display:inline}#home .pf ul.a li:last-child::after{content:", "}}
"""


def table(items, U, Cl):
    """비중별 줄 (대표님 12/22 01:03~01:05): 같은 비중끼리 한 줄, 줄 앞에 %(끝자리 맞춤), 이름은 쉼표로.
    종목이 7개 넘는 비중은 두 줄로 나눔(줄이 길면 안 보임). 밝은 판, %는 짙은 녹색, 굵은 글씨 없음.
    자료가 없는 종목은 옅게(누를 수 없음)."""
    names = {str(t): (str(n), str(m)) for t, n, m in zip(U["티커"], U["기업이름"], U["시장"])}
    tiers = {}
    for t, w in items:
        tiers.setdefault(w, []).append(t)
    rows = []
    for w in sorted(tiers, reverse=True):
        cells = []
        for t in tiers[w]:
            n, m = names.get(t, (t, ""))
            if t not in names:
                MISS.append(f"포트폴리오: {t}가 유니버스에 없음")
            has = t in Cl.columns and Cl[t].dropna().size > 0
            label = n if (m != "미국" and t in names) else KO.get(t, t)
            cells.append(f"<li class='{'' if has else 'x'}' data-t='{P.esc(t)}'>{P.esc(label)}</li>")
        h = (len(cells) + 1) // 2 if len(cells) > 7 else len(cells)
        lines = f"<ul class='a'>{''.join(cells[:h])}</ul><ul>{''.join(cells[h:])}</ul>" if h < len(cells) else f"<ul>{''.join(cells)}</ul>"
        rows.append(f"<div class='r'><em>{w:g}%</em><span>{lines}</span></div>")
    return "".join(rows)


def run(ctx):
    p = json.load(open(os.path.join(HERE, "포트폴리오.json"), encoding="utf-8"))["포트폴리오"][0]   # 포트폴리오는 하나 (대표님 12/22 01:05)
    items = [(str(t), float(w)) for t, w in p["종목"]]
    body = table(items, ctx["U"], ctx["Cl"]) if items else "<div class='empty'>아직 종목이 없습니다.</div>"
    sub = " · ".join(x for x in (p.get("부제", ""), f"{len(items)}종목" if items else "") if x)
    return {"home": f"<style>{CSS}</style><div class='pf'><div class='hd'><b>{P.esc(p['이름'])}</b><span>{P.esc(sub)}</span></div>{body}</div>"}
