"""Value Center (블록 3) — 대화로 종목을 고르면 가치 평가를 보여 줌 (대표님 12/26)
읽기: 사본의 밸류_재무.parquet(자료수집_/collect.py가 받음)·밸류_콜요약.parquet(클로드 요약)·종가 Cl·유니버스 U
기업 = 최근 컨퍼런스콜(미국만) + Valuation·Profitability·Earnings·Financials·Dividends·Growth, ETF = Holdings·Momentum·Expenses·Dividends
화면 동작은 ui/ui.js의 valueChat, 모양은 ui/ui.css의 .vc
나오는 것: {"key": "2", "section", "card"}"""
import json
import os

import numpy as np
import pandas as pd

import page as P
from 공용 import COPY, NOW

# 화면에 쓰는 이름과 찾을 때 쓰는 다른 이름 (없는 종목은 유니버스 이름 그대로)
NAMES = {"SPYM": "S&P500|SPY,에센피", "QQQM": "나스닥100|QQQ,나스닥", "SOXQ": "반도체 ETF|필라델피아 반도체", "DRAM": "메모리 ETF|디램",
         "XLK": "정보기술 섹터|기술주,테크", "XLC": "커뮤니케이션 섹터|통신", "XLY": "경기소비재 섹터|", "XLP": "필수소비재 섹터|",
         "XLV": "헬스케어 섹터|제약", "XLU": "유틸리티 섹터|전력", "XLF": "금융 섹터|금융주", "XLI": "산업재 섹터|", "XLE": "에너지 섹터|정유",
         "XLB": "소재 섹터|", "XLRE": "부동산 섹터|리츠", "NVDA": "엔비디아|NVIDIA", "AVGO": "브로드컴|Broadcom", "MRVL": "마벨|Marvell",
         "MU": "마이크론|Micron", "TSM": "TSMC|타이완 반도체", "GOOGL": "알파벳|구글,Google,Alphabet", "MSFT": "마이크로소프트|Microsoft,마소",
         "META": "메타|Meta,페이스북", "AAPL": "애플|Apple", "AMZN": "아마존|Amazon", "TSLA": "테슬라|Tesla", "PLTR": "팔란티어|Palantir",
         "SPCX": "스페이스X|SpaceX,스페이스엑스", "ANT": "앤트로픽|Anthropic", "SNOW": "스노우플레이크|Snowflake", "ORCL": "오라클|Oracle",
         "JPM": "JP모건|JPMorgan,제이피모건", "BLK": "블랙록|BlackRock", "MA": "마스터카드|Mastercard", "CB": "처브|Chubb",
         "JNJ": "존슨앤드존슨|존슨앤존슨,Johnson", "LLY": "일라이 릴리|릴리,Lilly", "KO": "코카콜라|Coca-Cola,코크", "WMT": "월마트|Walmart",
         "HLT": "힐튼|Hilton", "CCL": "카니발|Carnival", "CAT": "캐터필러|Caterpillar",
         "ANET": "아리스타 네트웍스|Arista,아리스타", "CSCO": "시스코|Cisco", "BE": "블룸에너지|Bloom",
         "V": "비자|Visa", "GS": "골드만삭스|Goldman,골드만", "RCL": "로얄캐리비안|Royal Caribbean,로열캐리비안", "CVX": "쉐브론|Chevron,셰브론", "RTX": "RTX|레이시온", "MAR": "메리어트|Marriott",
         "0072R0": "TIGER KRX금현물|금현물", "455850": "SOL AI반도체소부장|소부장", "463250": "TIGER K방산&우주|방산", "434730": "HANARO 원자력iSelect|원자력",
         "466920": "SOL 조선TOP3플러스|조선", "305720": "KODEX 2차전지산업|2차전지", "005930": "삼성전자|삼전", "000660": "SK하이닉스|하이닉스",
         "316140": "우리금융지주|우리금융", "138040": "메리츠금융지주|메리츠", "278470": "에이피알|APR"}
# 견줄 섹터 ETF (GICS)
SECTOR = {t: k for k, v in {"XLK": "NVDA AVGO MRVL MU TSM MSFT AAPL PLTR SNOW ORCL ANT ANET CSCO", "XLC": "GOOGL META", "XLY": "AMZN TSLA HLT CCL RCL MAR", "XLP": "KO WMT",
                            "XLV": "JNJ LLY", "XLF": "JPM BLK MA CB V GS", "XLI": "SPCX CAT BE RTX", "XLE": "CVX"}.items() for t in v.split()}
BANK = {"JPM", "GS", "CB", "105560", "316140", "138040"}   # 은행·보험: EV/EBITDA·유동비율·이자보상배율이 맞지 않아 뺌
GOLD = "0072R0"
# 기업마다 먼저 볼 지표 (붉은 글씨)
RED = {t: set(k.split(",")) for k, v in {
    "Forward P/E,PEG,Operating Margin,EPS Growth": "NVDA AVGO MRVL TSM ANET", "Forward P/E,P/B,Operating Margin": "MU 005930 000660",
    "P/B,Operating Margin,EPS Growth": "009150 006400", "Forward P/E,PEG,FCF Margin,EPS Growth": "MSFT GOOGL META AAPL AMZN",
    "Forward P/E,Revenue Growth,Debt to Equity": "ORCL", "Revenue Growth,FCF Margin": "PLTR SNOW ANT SPCX",
    "Forward P/E,Operating Margin,Revenue Growth": "TSLA BE 003230 278470", "P/B,ROE,Dividend Yield": "JPM GS 105560 316140 138040", "P/B,ROE": "CB",
    "Forward P/E,Operating Margin,EPS Growth": "BLK MA V", "Forward P/E,EV/EBITDA,EPS Growth": "LLY JNJ",
    "Forward P/E,Dividend Yield,Operating Margin": "KO 033780 CSCO", "Forward P/E,EV/EBITDA,Revenue Growth": "WMT",
    "EV/EBITDA,Operating Margin,EPS Growth": "CAT RTX 298040", "EV/EBITDA,Interest Coverage": "HLT CCL RCL MAR",
    "EV/EBITDA,FCF Margin,Dividend Yield": "CVX"}.items() for t in v.split()}
AREA = {"realestate": "부동산", "consumer_cyclical": "경기소비재", "basic_materials": "소재", "consumer_defensive": "필수소비재", "technology": "정보기술",
        "communication_services": "커뮤니케이션", "financial_services": "금융", "utilities": "유틸리티", "industrials": "산업재", "energy": "에너지",
        "healthcare": "헬스케어"}
FIN = ["매출", "영업이익", "순이익", "주당이익", "이자", "감가상각", "영업현금", "설비투자", "자본", "자산", "빚", "현금", "유동자산", "유동부채", "소수주주",
       "우선주 자본", "주식수", "우선주"]
FLOW = set(FIN[:8])   # 네 분기를 더하는 것 (나머지는 마지막 값)
NONE = "<p class='no'>{}</p>"


# ---------------------------------------------------------------- 셈
def ok(v):
    return isinstance(v, (int, float)) and v == v and abs(v) != np.inf


def div(a, b, m=1):
    return a / b * m if ok(a) and ok(b) and b > 0 else np.nan


def grow(a, b):
    if not (ok(a) and ok(b)):
        return np.nan
    if b <= 0:
        return "흑자 전환" if a > 0 else "적자"
    return (a / b - 1) * 100


def tail(s, n=1):
    s = s.dropna()
    return float(s.iloc[-n:].sum()) if len(s) >= n else np.nan


class Book:
    """종목 하나의 밸류_재무 줄을 꺼내 씀"""

    def __init__(self, d):
        self.d = {k: g for k, g in d.groupby("항목")}

    def series(self, k):
        g = self.d.get(k)
        return pd.Series(dtype=float, index=pd.DatetimeIndex([])) if g is None else pd.Series(g["값"].values, index=g["날짜"]).sort_index()

    def last(self, k):
        return tail(self.series(k))

    def text(self, k):
        g = self.d.get(k)
        return "" if g is None else str(g["글"].iloc[-1])

    def day(self, k):
        g = self.d.get(k)
        return None if g is None else g["날짜"].max()

    def table(self, per):
        return pd.DataFrame({k: self.series(f"{per} {k}") for k in FIN}).sort_index()


# ---------------------------------------------------------------- 그림·표
def bars(title, why, vals, labs, f="{:,.0f}", est=99):
    """작은 막대 그래프. est번째부터는 분석가 예상(옅은 색)"""
    vs = [v if ok(v) else None for v in vals]
    got = [v for v in vs if v is not None]
    if not got:
        return ""
    w, h, n = 420, 150, len(vs)
    hi, lo, bw = max(max(got), 0), min(min(got), 0), w / n
    u = (h - 42 - (16 if lo < 0 else 0)) / ((hi - lo) or 1)
    z0, o = 20 + hi * u, ""
    for i, (v, lab) in enumerate(zip(vs, labs)):
        x = i * bw + bw / 2
        o += f'<text x="{x:.1f}" y="{h - 3}">{lab}</text>'
        if v is None:
            o += f'<text x="{x:.1f}" y="{z0 - 6:.1f}">–</text>'
            continue
        t = max(abs(v) * u, 1)
        y = z0 - t if v >= 0 else z0
        c = "e" if i >= est else ("n" if i == min(est, n) - 1 else "b")
        o += (f'<rect x="{x - bw * .3:.1f}" y="{y:.1f}" width="{bw * .6:.1f}" height="{t:.1f}" rx="2" class="{c}"/>'
              f'<text x="{x:.1f}" y="{y - 6 if v >= 0 else y + t + 13:.1f}" class="v">{f.format(v)}</text>')
    return (f'<div class="ch"><h4>{title}</h4><p>{why}</p><svg viewBox="0 0 {w} {h}">{o}'
            f'<line x1="0" x2="{w}" y1="{z0:.1f}" y2="{z0:.1f}"/></svg></div>')


def lines(z, names, mark=None, h=170):
    """두 줄 그래프 (첫 줄이 이 종목). mark = 세로 점선을 그을 칸"""
    w, m = 420, len(z)
    hi, lo = max(z.max().max(), 0), min(z.min().min(), 0)
    X = lambda i: 4 + i * (w - 84) / (m - 1)   # noqa: E731
    Y = lambda v: 14 + (hi - v) / ((hi - lo) or 1) * (h - 40)   # noqa: E731
    D = lambda d: f"{d.month}월 {d.day}일" if mark is not None else f"{d.year}년 {d.month}월"   # noqa: E731
    a, b = Y(z.iloc[-1, 0]), Y(z.iloc[-1, 1])
    if abs(a - b) < 13:   # 이름 두 개가 겹치지 않게
        g = (13 - abs(a - b)) / 2
        a, b = (a - g, b + g) if a <= b else (a + g, b - g)
    o = f'<line x1="4" x2="{X(m - 1):.1f}" y1="{Y(0):.1f}" y2="{Y(0):.1f}"/>'
    if mark is not None:
        o += (f'<line x1="{X(mark):.1f}" x2="{X(mark):.1f}" y1="10" y2="{h - 22}" class="mk"/>'
              f'<text x="{max(X(mark), 36):.1f}" y="{h - 6}">발표</text>')
    if mark is None or X(mark) > 70:
        o += f'<text x="4" y="{h - 6}" class="l">{D(z.index[0])}</text>'
    if mark is None or X(m - 1) - X(mark) > 60:
        o += f'<text x="{X(m - 1):.1f}" y="{h - 6}" class="r">{D(z.index[-1])}</text>'
    for i, (cls, y) in ((1, ("o", b)), (0, ("m", a))):
        pts = " ".join(f"{X(j):.1f},{Y(v):.1f}" for j, v in enumerate(z.iloc[:, i]))
        o += f'<polyline points="{pts}" class="{cls}"/><text x="{X(m - 1) + 7:.1f}" y="{y + 4:.1f}" class="v l">{P.esc(names[i])}</text>'
    return f'<svg viewBox="0 0 {w} {h}">{o}</svg>'


def table(rows, heads, red=()):
    """줄 = (이름, 풀이, 모양, 값, 값, …). 값이 글이면 그대로"""
    h = "<table><tr><th></th>" + "".join(f"<th>{x}</th>" for x in heads) + "</tr>"
    for name, why, f, *vals in rows:
        td = [v if isinstance(v, str) else (f.format(v) if ok(v) else "–") for v in vals]
        h += (f"<tr{' class=key' if name in red else ''}><td>{name}<small>{why}</small></td><td><b>{td[0]}</b></td>"
              + "".join(f"<td>{x}</td>" for x in td[1:]) + "</tr>")
    return h + "</table>"


def box(title, sub, body, asof=""):
    """asof: 그 칸 자료의 기준 날짜 (대표님 12/26 모든 자료에 기준 날짜)"""
    return f'<section class="box"><h2>{title}<span>{sub}</span>{f"<em>{asof}</em>" if asof else ""}</h2>{body}</section>'


# ---------------------------------------------------------------- 기업
def company(t, B, close, sector, twd):
    q, a = B.table("분기"), B.table("연도")
    px, day, red = float(close.iloc[-1]), close.index[-1], RED.get(t, ())
    cur = B.text("재무 통화") or ("KRW" if t[0].isdigit() else "USD")
    won = cur == "KRW"
    adr = 5 if t == "TSM" else 1   # 미국 증시 한 주 = 대만 주식 다섯 주
    p = px * twd / adr if t == "TSM" else px   # 재무제표와 같은 돈으로 바꾼 한 주 값
    unit, un = (1e12, "조 원") if won else (1e8, "억 대만달러" if cur == "TWD" else "억 달러")
    lq = q.index[-1]
    q_eps = q["주당이익"]
    if lq in a.index:   # 회계연도가 막 끝난 기업: 빈 연도 값 = 네 분기 합
        for k in FIN:
            if pd.isna(a.loc[lq, k]):
                a.loc[lq, k] = (q[k].iloc[-4:].sum() if q[k].iloc[-4:].notna().all() else np.nan) if k in FLOW else q.loc[lq, k]
    a = a[a["순이익"].notna() | a["매출"].notna()]
    years = [y for y in a.index if y <= lq][-4:]
    yl = [f"{y.year}년" for y in years]
    newer = (lq - years[-1]).days > 60 if years else True   # 지난 회계연도 뒤에 새 분기가 있는지
    now = {k: tail(q[k], 4) if k in FLOW else tail(q[k]) for k in FIN}
    prev = next((y for y in reversed(years) if (lq - y).days >= 180), None)
    old = {k: float(a.loc[prev, k]) if prev is not None else np.nan for k in FIN}
    then = f"{prev.year}년" if prev is not None else "지난 해"
    pref = tail(q["우선주"]) if won else np.nan
    implied = B.last("발행 주식수")
    sh = now["주식수"] if won or t == "TSM" or not ok(implied) else implied
    if ok(pref):
        sh += pref
    sh0 = old["주식수"] + (pref if ok(pref) else 0)
    if not won and t != "TSM" and (not ok(sh0) or sh0 < sh * .7):   # 주식 종류가 여럿이라 한 종류만 세어진 기업
        sh0 = sh

    def at(y):
        x = close[:y]
        return float(x.iloc[-1]) * p / px if len(x) and (y - x.index[-1]).days < 10 else np.nan
    fcf = lambda z: z["영업현금"] + z["설비투자"]   # noqa: E731
    ebitda = lambda z: z["영업이익"] + z["감가상각"]   # noqa: E731
    of = lambda z, k: div(z[k], z["매출"], 100)   # noqa: E731

    def ret(z, k, first):
        """순이익 ÷ 1년 처음과 끝의 평균 (FinanceToolkit과 같은 식). 끝이 마이너스면 셈하지 않음"""
        return div(z["순이익"], (z[k] + first) / 2, 100) if z[k] > 0 and first > 0 else np.nan

    def ago(k):   # 1년 전 분기의 값, 없으면 1년 전에 가장 가까운 회계연도 값
        for s in (q[k].dropna(), a[k].dropna()):
            s = s[(s.index >= lq - pd.Timedelta(days=375)) & (s.index <= lq - pd.Timedelta(days=355))]
            if len(s):
                return float(s.iloc[-1])
        return np.nan

    def ret_y(y, k):   # 회계연도 y
        i = list(a.index).index(y)
        return ret(a.loc[y], k, a[k].iloc[i - 1]) if i else np.nan
    # 앞으로 12개월 예상 이익 = 올해와 내년 예상을 남은 달만큼 섞음
    fy = B.day("회계연도 끝")
    end = fy + pd.DateOffset(years=1) if fy is not None else pd.Timestamp(NOW.year, 12, 31)
    w = min(max((end - NOW).days / 365, 0), 1)
    e0, e1, e_ = B.last("예상 올해"), B.last("예상 내년"), B.last("예상 지난해")
    ntm = w * e0 + (1 - w) * e1
    fpe, g = div(px, ntm), grow(ntm, w * e_ + (1 - w) * e0)
    peg = fpe / g if ok(fpe) and ok(g) and g > 0 else np.nan
    pe = div(p * adr, now["주당이익"])
    plus = lambda z: z["빚"] + sum(z[k] for k in ("소수주주", "우선주 자본") if ok(z[k])) - z["현금"]   # noqa: E731   기업 값에 더할 것 (FinanceToolkit)
    ev, ev0 = p * sh + plus(now), (at(prev) if prev is not None else np.nan) * sh0 + plus(old)
    p0 = at(prev) if prev is not None else np.nan
    sec = [sector] if sector else []   # (섹터 ETF 이름, P/E, P/B)
    S = lambda i: [sector[i] if i else np.nan] if sector else []   # noqa: E731
    le = now["주당이익"] if ok(now["주당이익"]) else old["주당이익"]
    pes = [div(at(y) * adr, a.loc[y, "주당이익"]) for y in years] + ([pe] if newer else [])
    if not newer and years:
        pes[-1] = pe
    lab = yl + (["지금"] if newer else [])
    rows = [("Forward P/E", "주가 ÷ 앞으로 12개월 예상 이익", "{:.1f}배", "적자" if ok(ntm) and ntm <= 0 else fpe, "–", *S(0)),
            ("PEG", "Forward P/E ÷ 예상 이익 증가율", "{:.2f}", peg, "–", *S(0)),
            ("P/E (TTM)", "주가 ÷ 지난 1년 이익", "{:.1f}배", "적자" if ok(le) and le <= 0 else pe, div(p0 * adr, old["주당이익"]), *S(1)),
            ("P/B", "주가 ÷ 순자산", "{:.1f}배", div(p * sh, now["자본"]) if now["자본"] > 0 else "자본 잠식", div(p0 * sh0, old["자본"]), *S(2))]
    if t not in BANK:
        rows.append(("EV/EBITDA", "기업 값 ÷ 상각 전 영업이익", "{:.1f}배", "적자" if ok(ebitda(now)) and ebitda(now) <= 0 else div(ev, ebitda(now)),
                     div(ev0, ebitda(old)), *S(0)))
    px_d, fin_d = f"{day.month}월 {day.day}일 종가 기준", f"{lq.year}년 {lq.month}월에 끝난 분기까지"
    out = box("Valuation", "그 값이 비싼가", (bars("P/E (TTM)", "주가 ÷ 지난 1년 이익", pes, lab, "{:.0f}") or NONE.format("이익이 적자여서 P/E를 계산할 수 없습니다."))
              + table(rows, ["지금", then, *[s[0] for s in sec]], red), px_d)
    # 수익성
    ch = "" if t in BANK else bars("Operating Margin", "영업이익률", [of(a.loc[y], "영업이익") for y in years] + ([of(now, "영업이익")] if newer else []), lab, "{:.0f}%")
    rs = [ret_y(y, "자본") for y in years] + ([ret(now, "자본", ago("자본"))] if newer else [])
    skip = 1 if rs and not ok(rs[0]) else 0   # 첫 해는 그 앞 해 자본이 없어 평균을 못 냄
    ch += bars("ROE", "순이익 ÷ 1년 평균 자본", rs[skip:], lab[skip:], "{:.0f}%") or NONE.format("자본이 마이너스여서 ROE를 계산할 수 없습니다.")
    r_roe = ("ROE", "순이익 ÷ 1년 평균 자본", "{:.1f}%", ret(now, "자본", ago("자본")), ret_y(prev, "자본") if prev is not None else np.nan)
    r_roa = ("ROA", "순이익 ÷ 1년 평균 자산", "{:.2f}%", ret(now, "자산", ago("자산")), ret_y(prev, "자산") if prev is not None else np.nan)
    rows = [r_roe, r_roa] if t in BANK else [
        ("Operating Margin", "영업이익 ÷ 매출", "{:.1f}%", of(now, "영업이익"), of(old, "영업이익")),
        ("FCF Margin", "잉여현금흐름 ÷ 매출", "{:.1f}%", div(fcf(now), now["매출"], 100), div(fcf(old), old["매출"], 100)), r_roe]
    out += box("Profitability", "얼마나 남기는가", ch + table(rows, ["지금", then], red), fin_d)
    out += earnings(B, won, end.year, red)
    # 재무
    sales = a["매출"].notna().any()
    k, v = ("매출", now["매출"]) if sales else ("순이익", now["순이익"])
    fin = bars("Revenue" if sales else "Net Income", f"{k}, {un}", [a.loc[y, k] / unit for y in years] + ([v / unit] if newer else []),
               yl + (["최근 1년"] if newer else []), "{:,.1f}" if won and not v / unit >= 100 else "{:,.0f}")
    rows = [("Equity to Assets", "자본 ÷ 자산", "{:.1f}%", div(now["자본"], now["자산"], 100), div(old["자본"], old["자산"], 100))] if t in BANK else [
        ("Current Ratio", "유동자산 ÷ 유동부채", "{:.0f}%", div(now["유동자산"], now["유동부채"], 100), div(old["유동자산"], old["유동부채"], 100)),
        ("Debt to Equity", "빌린 돈 ÷ 자본", "{:,.0f}%", div(now["빚"], now["자본"], 100) if now["자본"] > 0 else "자본 잠식",
         div(old["빚"], old["자본"], 100)),
        ("Interest Coverage", "영업이익 ÷ 이자", "{:,.1f}배", "적자" if ok(now["영업이익"]) and now["영업이익"] < 0 else div(now["영업이익"], now["이자"]),
         div(old["영업이익"], old["이자"]))]
    out += box("Financials", "재무가 튼튼한가", fin + table(rows, ["지금", then], red), fin_d)
    # 배당
    dv = B.series("주당배당")
    if len(dv):
        yr = pd.Timedelta(days=365)
        d1, d0 = float(dv[dv.index > day - yr].sum()), float(dv[(dv.index <= day - yr) & (dv.index > day - 2 * yr)].sum())
        ys = range(NOW.year - 4, NOW.year + 1)
        rows = [("Dividend Yield", "한 해 배당 ÷ 주가", "{:.2f}%", d1 / px * 100, div(d0, tail(close[:day - yr]), 100)),
                ("Payout Ratio", "배당 ÷ 순이익", "{:.0f}%", div(d1 * p / px * adr, now["주당이익"], 100) if now["주당이익"] > 0 else "적자", "–")]
        body = (bars("Dividend per Share", "한 해 주당 배당, " + ("원" if won else "달러"), [float(dv[dv.index.year == y].sum()) for y in ys],
                     [f"{y}년" for y in ys], "{:,.0f}" if won else "{:.2f}") + table(rows, ["지금", "1년 전"], red))
    else:
        body = NONE.format("배당을 하지 않습니다.")
    out += box("Dividends", "주주에게 얼마를 돌려주는가", body, px_d)

    # 성장: 최근 분기를 1년 전 같은 분기와
    def yoy(s):
        s = s.dropna()
        if not len(s):
            return np.nan
        b = s[(s.index >= s.index[-1] - pd.Timedelta(days=372)) & (s.index <= s.index[-1] - pd.Timedelta(days=358))]
        return grow(float(s.iloc[-1]), float(b.iloc[-1])) if len(b) else np.nan
    G = lambda k: [grow(float(a.loc[y, k]), float(a.loc[z, k])) for z, y in zip(years, years[1:])]   # noqa: E731
    ge, gk = G("주당이익"), G(k)
    body = (bars("EPS Growth", "주당 이익 증가율, 1년 전보다", ge + [yoy(q_eps)], yl[1:] + ["최근 분기"], "{:,.0f}%")
            or NONE.format("적자여서 이익 증가율을 계산할 수 없습니다."))
    rows = [("EPS Growth", "주당 이익 증가율", "{:,.1f}%", yoy(q_eps), ge[-1] if ge else np.nan),
            ("Revenue Growth" if sales else "Net Income Growth", f"{k} 증가율", "{:,.1f}%", yoy(q[k]), gk[-1] if gk else np.nan)]
    out += box("Growth", "얼마나 빨리 크는가", body + table(rows, ["최근 분기", yl[-1] if yl else ""], red), fin_d)
    if cur == "TWD":
        cap = f"{px * now['주식수'] / adr / 1e12:.2f}조 달러"
    else:
        c = p * (now["주식수"] if won else sh) / unit
        cap = f"{c / 1e4:.2f}조 달러" if cur == "USD" and c >= 1e4 else f"{c:,.0f}{un}"
    note = f"재무제표는 {lq.year}년 {lq.month}월에 끝난 분기까지이고, 지금은 최근 네 분기를 더한 값입니다."
    if t in BANK:
        note += " 은행과 보험은 EV/EBITDA, 유동비율, 이자보상배율이 맞지 않아 뺐습니다."
    if t == "TSM":
        note += " 금액은 대만달러입니다."
    head = f"{day.month}월 {day.day}일 종가 {px:,.0f}원" if won else f"{day.month}월 {day.day}일 종가 {px:,.2f}달러"
    return [f"{head}, 시가총액 {cap}", bool(red), f'<div class="grid">{out}</div>', note]


def earnings(B, won, y0, red):
    est, act = B.series("발표 예상"), B.series("발표 이익")
    f, money = ("{:,.0f}", "원") if won else ("{:.2f}", "달러")
    act = act[act.index < NOW].iloc[-8:]
    nx = B.day("다음 발표일")
    nx = nx if nx is not None and nx >= NOW.normalize() else None
    out, beat = "", ("–", "예상을 넘은 비율")
    if len(act):
        later = est[est.index >= NOW.normalize()]
        fut = [float(later.iloc[0]) if len(later) else B.last("예상 이번 분기"), B.last("예상 다음 분기")]
        lab = [f"{x:%y}.{x.month}" for x in act.index]
        lab += [f"{x:%y}.{x.month}" for x in (nx, nx + pd.DateOffset(months=3))] if nx is not None else ["다음", "그다음"]
        out = bars("EPS, 분기", f"{money}, 발표한 달. 옅은 색은 분석가 예상", list(act) + fut, lab, f, len(act))
        z = pd.concat([act, est], axis=1, keys=["a", "e"]).dropna()
        if len(z):
            k = int((z["a"] > z["e"]).sum())
            beat = (f"{k / len(z) * 100:.0f}% ({len(z)}번 중 {k}번)", f"지난 {len(z)}번 발표에서 예상을 넘은 비율")
    out += bars("EPS, 연도", f"{money}, 옅은 색은 분석가 예상", [B.last("예상 지난해"), B.last("예상 올해"), B.last("예상 내년")],
                [f"{y}년" for y in (y0 - 1, y0, y0 + 1)], f, 1)
    guess = ", 야후의 짐작" if nx is not None and B.last("다음 발표일") else ""
    rows = [("EPS Beat", beat[1], "{}", beat[0]),
            ("Next Earnings", "다음 발표일" + guess, "{}", f"{nx.year}년 {nx.month}월 {nx.day}일" if nx is not None else "아직 없음")]
    e = B.series("예상 올해")
    return box("Earnings", "이익이 예상을 넘는가", (out or NONE.format("분석가 예상이 아직 없습니다.")) + table(rows, ["지금"], red),
               f"예상은 {e.index[-1].month}월 {e.index[-1].day}일 기준" if len(e) else "")


# ---------------------------------------------------------------- 컨퍼런스콜 (미국 기업만, 클로드 요약)
def call(t, name, C, B, Cl):
    c = C.get(t)
    if c is None:
        old = len(B.series("발표 이익")[:NOW])
        return NONE.format("컨퍼런스콜 요약이 아직 없습니다." if old else "상장한 뒤 아직 컨퍼런스콜을 하지 않았습니다. 첫 콜을 하면 이 자리에 요약이 들어갑니다.")
    d, base, sec = pd.Timestamp(c["날짜"]), pd.Timestamp(c["기준일"]), SECTOR[t]
    act = B.series("발표 이익")
    new = act[act.index > d + pd.Timedelta(days=20)]
    late = f'<p class="no">{new.index[-1].month}월 {new.index[-1].day}일 발표의 요약은 아직 없습니다. 아래는 그 전 요약입니다.</p>' if len(new) else ""
    z = Cl[[t, sec]].dropna() if sec in Cl else Cl[[]].iloc[:0]   # 섹터 ETF 가격이 없으면 그래프만 비움
    react = ""
    i = int(z.index.searchsorted(base))
    if i + 1 < len(z):
        r = z.iloc[max(0, i - 10):i + 70]   # 발표 앞 10거래일부터 다음 발표 앞까지
        r = r / z.iloc[i] * 100 - 100
        k = min(i, 10)
        f = lambda s: f"{s:+.1f}%"   # noqa: E731
        e = r.index[-1]
        react = lines(r, (t, sec), k) + (
            f"<table><tr><th></th><th>{P.esc(name)}</th><th>{sec}</th></tr>"
            f"<tr><td>발표 뒤 첫 거래일</td><td><b>{f(r.iloc[k + 1, 0])}</b></td><td>{f(r.iloc[k + 1, 1])}</td></tr>"
            f"<tr><td>{e.month}월 {e.day}일까지</td><td><b>{f(r.iloc[-1, 0])}</b></td><td>{f(r.iloc[-1, 1])}</td></tr></table>")
    li = lambda title, cls, js: f'<h4 class="{cls}">{title}</h4><dl>' + "".join(f"<dt>{P.esc(x)}</dt><dd>{P.esc(y)}</dd>" for x, y in json.loads(js)) + "</dl>"   # noqa: E731
    src = f'<a class="sr" href="{P.esc(c["출처"])}" target="_blank" rel="noopener">콜 원문</a>' if c["출처"] else ""
    return (f'{late}<section class="box call"><div class="ct"><h2>최근 컨퍼런스콜<span>{d.year}년 {d.month}월 {d.day}일, {P.esc(c["분기"])}</span>{src}</h2>'
            f'<p>{P.esc(c["결론"])}</p></div><div>{li("긍정적인 점", "pos", c["긍정"])}{li("부정적인 점", "neg", c["부정"])}</div>'
            f'<div><h4>시장 반응</h4><p class="why">{P.esc(c["반응"])}</p>{react}</div></section>')


# ---------------------------------------------------------------- ETF
def etf(t, name, B, close, Cl):
    kr = t[0].isdigit()
    bench, bname = ("102110", "TIGER 200") if kr else ("SPYM", "SPYM")
    b, px, day = Cl[bench].dropna(), float(close.iloc[-1]), close.index[-1]

    def held(rows, note):
        top = max(w for *_, w in rows)
        return ('<table class="hb">' + "".join(f'<tr><td>{P.esc(n)}<small>{P.esc(s)}</small></td><td><i style="width:{w / top * 100:.0f}%"></i></td>'
                                               f"<td><b>{w:.1f}%</b></td></tr>" for n, s, w in rows) + "</table>" + (f'<p class="nt">{note}</p>' if note else ""))
    if "구성" in B.d and t != GOLD:
        g = B.d["구성"].sort_values("값", ascending=False)
        rows = [(x.split("|")[0].split(" Ordinary")[0], x.split("|")[1].split(".K")[0], w) for x, w in zip(g["글"], g["값"])]
        body = held(rows, f"담은 비중이 큰 {len(rows)}개를 더하면 전체의 {g['값'].sum():.0f}%입니다.")
    else:
        body = NONE.format("금 현물만 담습니다. 구성 종목이 없습니다." if t == GOLD else "구성 종목 자료가 없습니다.")
    if "업종" in B.d and len(B.d["업종"]) > 1:
        g = B.d["업종"].sort_values("값", ascending=False).head(5)
        body += '<h4 class="sh">업종</h4>' + held([(AREA.get(k, k), "", v) for k, v in zip(g["글"], g["값"])], "")
    hd = B.day("구성") if t != GOLD else None
    px_d = f"{day.month}월 {day.day}일 종가 기준"
    out = box("Holdings", "무엇을 담고 있는가", body, f"{hd.month}월 {hd.day}일 기준" if hd is not None else "")
    # 기간별 수익률
    rows = []
    for lab, t0 in (("1개월", day - pd.DateOffset(months=1)), ("3개월", day - pd.DateOffset(months=3)), ("6개월", day - pd.DateOffset(months=6)),
                    ("올해", pd.Timestamp(day.year - 1, 12, 31)), ("1년", day - pd.DateOffset(years=1))):
        r = lambda s: (float(s.iloc[-1]) / tail(s[:t0]) - 1) * 100   # noqa: E731, B023
        rows.append((lab, "", "{:+.1f}%", r(close), r(b)))
    if t == bench:
        body = bars("기간별 수익률", "%", [r[3] for r in rows], [r[0] for r in rows], "{:+.1f}%") + table([r[:4] for r in rows], ["이 ETF"])
    else:
        z = pd.concat([close, b], axis=1).dropna().iloc[-253:]
        body = ""
        if len(z) >= 20:
            body = '<div class="ch"><h4>1년 수익률</h4><p>' + f"{z.index[0].year}년 {z.index[0].month}월부터, %" + "</p>" + lines(z / z.iloc[0] * 100 - 100, (name.split(" ", 1)[-1][:7] if kr else t, bname)) + "</div>"
        body += table(rows, ["이 ETF", bname])
    out += box("Momentum", "얼마나 오르고 있는가", body, px_d)
    fee = B.last("운용보수")
    out += '<div class="st">' + box("Expenses", "한 해에 떼는 비용", table([
        ("Expense Ratio", "한 해 운용보수", "{:.2f}%", fee), ("100만 원을 맡기면", "한 해에 떼는 돈", "{:,.0f}원", round(fee, 2) * 10000)], ["지금"]),
        f"{B.day('운용보수').month}월 {B.day('운용보수').day}일 기준" if B.day("운용보수") is not None else "")
    dv = B.series("주당배당")
    yearly = float(dv[dv.index > day - pd.Timedelta(days=365)].sum()) if len(dv) else 0.0
    per, yld = (B.last("1년 배당"), B.last("배당수익률")) if kr else (yearly, yearly / px * 100)
    if ok(per) and per > 0 and not (kr and yld < .05):
        ys = range(NOW.year - 4, NOW.year + 1)
        body = "" if kr else bars("Dividend per Share", "한 해 한 주당 배당, 달러", [float(dv[dv.index.year == y].sum()) for y in ys], [f"{y}년" for y in ys], "{:.2f}")
        body += table([("Dividend Yield", "지난 1년 배당 ÷ 주가", "{:.2f}%", yld), ("Dividend per Share", "지난 1년 한 주당 배당", "{}", f"{per:,.0f}원" if kr else f"{per:.2f}달러")], ["지금"])
    else:
        body = NONE.format("지난 1년 동안 준 배당이 없습니다.")
    out += box("Dividends", "배당을 얼마나 주는가", body, px_d) + "</div>"
    size = B.text("순자산") if kr else (f"{B.last('순자산') / 1e8:,.0f}억 달러" if ok(B.last("순자산")) else "–")
    head = f"{day.month}월 {day.day}일 종가 " + (f"{px:,.0f}원" if kr else f"{px:,.2f}달러")
    return [f"{head}, 순자산 {size}", False, f'<div class="grid e">{out}</div>', "수익률은 배당을 빼고 주가만으로 계산했습니다."]


# ----------------------------------------------------------------
def run(ctx):
    U, Cl = ctx["U"], ctx["Cl"]
    F = pd.read_parquet(os.path.join(COPY, "밸류_재무.parquet"))
    F["날짜"] = pd.to_datetime(F["날짜"])
    F["티커"] = F["티커"].astype(str)
    p = os.path.join(COPY, "밸류_콜요약.parquet")
    C = {r["티커"]: r for r in pd.read_parquet(p).sort_values("날짜").to_dict("records")} if os.path.exists(p) else {}   # 기업마다 가장 최근 것
    books = {t: Book(g) for t, g in F.groupby("티커")}
    twd = books["TWD=X"].last("환율") if "TWD=X" in books else np.nan
    ans, lst, bad = {}, [], []
    for _, r in U.iterrows():
        t, m, k = r["티커"], "US" if r["시장"] == "미국" else "KR", "E" if r["구분"] == "ETF" else "S"
        name, _, other = NAMES.get(t, f"{r['기업이름']}|").partition("|")
        try:
            B, close = books[t], Cl[t].dropna()
            if k == "E":
                a = etf(t, name, B, close, Cl)
            else:
                s = SECTOR.get(t)
                a = company(t, B, close, (s, books[s].last("섹터 P/E"), books[s].last("섹터 P/B")) if s in books else None, twd)
                if m == "US":
                    a[2] = call(t, name, C, B, Cl) + a[2]
        except Exception as e:   # noqa: BLE001   종목 하나가 안 되면 그 종목만 비움
            bad.append(f"{t} {type(e).__name__}: {str(e)[:80]}")
            a = ["", False, NONE.format("이 종목은 자료가 모자라 아직 분석하지 못했습니다."), ""]
        ans[t] = a
        lst.append({"m": m, "k": k, "t": t, "n": name, "a": [x for x in other.split(",") if x]})
    if bad:
        from 공용 import WARN
        WARN.append(f"밸류 센터 {len(bad)}종목 비움: " + " / ".join(bad))
    js = json.dumps({"A": ans, "U": lst}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("-0.0%", "0.0%")
    body = f"<div class='vc'><div class='log' aria-live='polite'></div><script type='application/json' class='vcd'>{js}</script></div>"
    co = [x for x in lst if x["k"] == "S"]
    card = P.card(2, "Value Center", f"{len(co)}", f" + ETF {len(lst) - len(co)}", "종목을 고르면 가치 평가",
                  [("미국 · 한국 기업", f"{sum(x['m'] == 'US' for x in co)} · {sum(x['m'] == 'KR' for x in co)}")])
    return {"key": "2", "section": P.section(2, "Value Center", body), "card": card}
