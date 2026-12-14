"""Chart Center 종목 그래프 50개 (대표님 12/14 15:59)
- 종목마다 3년 일봉 + 20·60·150일선. RSI·MACD는 화면(ui/chart.js)에서 계산.
- 번호 1~50 = 유니버스50 파일 차례.
- 대표님이 종목마다 적어 주시는 특징·강조할 점은 홈페이지/차트메모.txt 에 '티커 | 내용' 한 줄씩. 화면 브리핑 맨 아래에 나옴.
"""
import json
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))


def notes():
    p = os.path.join(HERE, "차트메모.txt")
    out = {}
    if os.path.exists(p):
        for ln in open(p, encoding="utf-8"):
            if "|" in ln and not ln.lstrip().startswith("#"):
                t, txt = ln.split("|", 1)
                out.setdefault(t.strip(), []).append(txt.strip())
    return out


def data(U, L):
    """자료가 없는 종목은 빼지 않고 빈 그래프 자리로 둠(결측)"""
    end = L["날짜"].max()
    x = L[(L["항목"].isin(["시가", "고가", "저가", "종가", "거래량"])) & (L["날짜"] >= end - pd.Timedelta(days=365 * 3 + 250))]
    P = x.pivot_table(index=["티커", "날짜"], columns="항목", values="값", aggfunc="last")
    N = notes()
    out = []
    for no, (_, r) in enumerate(U.iterrows(), 1):
        t, kr = str(r["티커"]), r["시장"] == "한국"
        rows = []
        if t in P.index.get_level_values(0):
            g = P.loc[t].sort_index().dropna(subset=["종가"]).copy()
            for c in ("시가", "고가", "저가"):
                g[c] = g[c].fillna(g["종가"]) if c in g else g["종가"]
            v = g["거래량"].fillna(0) if "거래량" in g else pd.Series(0, index=g.index)
            ma = [g["종가"].rolling(n).mean() for n in (20, 60, 150)]
            keep = g.index >= g.index.max() - pd.Timedelta(days=365 * 3)
            nd = 0 if kr else 2
            R = lambda z: None if z != z else round(float(z), nd)   # noqa: E731
            for i in range(len(g)):
                if keep[i]:
                    rows.append([f"{g.index[i]:%Y-%m-%d}", R(g["시가"].iloc[i]), R(g["고가"].iloc[i]), R(g["저가"].iloc[i]), R(g["종가"].iloc[i]),
                                 int(v.iloc[i]), R(ma[0].iloc[i]), R(ma[1].iloc[i]), R(ma[2].iloc[i])])
        out.append({"no": no, "t": t, "n": r["기업이름"], "k": "kr" if kr else "us", "e": r["구분"] == "ETF", "d": rows, "memo": N.get(t, [])})
    return json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
