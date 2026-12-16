"""Value Center (블록 3) — 읽기: 분기 재무 F(기업자료_)·종가·배당 → 계산: value (PER·PBR·영업이익률·상대 강도 등) → 화면 조각
들어가는 것: ctx(U, F, Cl, DIV)  나오는 것: {"key": "3", "section", "card"}"""
import json

import numpy as np
import pandas as pd

import page as P
from 공용 import last_ok

# ---------------------------------------------------------------- 밸류
VALUE = [("PER", "주가 ÷ 희석EPS(4분기 합), 적자면 결측", "Basu, 1977"),
         ("PBR", "시가총액 ÷ 자본", "Fama·French, 1992"),
         ("ROE", "순이익(4분기 합) ÷ 자본, %", "듀폰 분석"),
         ("매출 증가율", "매출(4분기 합) ÷ 1년 전 4분기 합 − 1, %", "표준 재무비율"),
         ("영업이익률", "영업이익 ÷ 매출(4분기 합), %", "표준 재무비율"),
         ("배당수익률", "지난 1년 주당 배당 합 ÷ 주가, %", "표준"),
         ("총이익 ÷ 총자산", "매출총이익(4분기 합) ÷ 자산, %", "Novy-Marx, 2013"),
         ("피오트로스키 F점수", "재무 건전성 9개 항목 중 맞는 수 (0~9)", "Piotroski, 2000"),
         ("상대 강도 (나스닥100)", "종목 3개월 수익률 − 나스닥100 3개월 수익률, %p (미국만)", "Levy, 1967 / Jegadeesh·Titman, 1993"),
         ("상대 강도 (SPYM)", "종목 3개월 수익률 − SPYM 3개월 수익률, %p (미국만)", "Levy, 1967 / Jegadeesh·Titman, 1993")]


def _quarters(F, t):
    x = F[F["티커"].astype(str) == t]
    if x.empty:
        return pd.DataFrame()
    q = x.pivot_table(index="날짜", columns="항목", values="값", aggfunc="last")
    q.index = pd.to_datetime(q.index.astype(str).str[:10])
    return q.sort_index()


def _ttm(q, k, lag=0):
    if k not in q:
        return np.nan
    s = q[k].dropna()
    s = s.iloc[: len(s) - lag] if lag else s
    return s.iloc[-4:].sum() if len(s) >= 4 else np.nan


def _bal(q, k, lag=0):
    if k not in q:
        return np.nan
    s = q[k].dropna()
    return s.iloc[-1 - lag] if len(s) > lag else np.nan


def _fscore(q):
    ni, ni0, cfo = _ttm(q, "순이익"), _ttm(q, "순이익", 4), _ttm(q, "영업현금흐름")
    a, a0 = _bal(q, "자산"), _bal(q, "자산", 4)
    if any(v != v for v in (ni, cfo, a)):
        return np.nan
    roa, roa0 = ni / a, (ni0 / a0 if a0 == a0 and a0 else np.nan)
    lev = lambda g: _bal(q, "장기부채", g) / _bal(q, "자산", g)
    cr = lambda g: _bal(q, "유동자산", g) / _bal(q, "유동부채", g)
    gm = lambda g: _ttm(q, "매출총이익", g) / _ttm(q, "매출", g)
    at = lambda g: _ttm(q, "매출", g) / _bal(q, "자산", g)
    tests = [roa > 0, cfo > 0, roa > roa0, cfo > ni, lev(0) < lev(4), cr(0) > cr(4),
             _bal(q, "주식수") <= _bal(q, "주식수", 4), gm(0) > gm(4), at(0) > at(4)]
    return float(sum(bool(x) for x in tests))


def _rel(c, b, n=63):
    c, b = c.dropna(), b.dropna()
    if len(c) <= n or not len(b) or b.index[0] > c.index[-1 - n]:
        return np.nan
    return ((c.iloc[-1] / c.iloc[-1 - n]) - (b.asof(c.index[-1]) / b.asof(c.index[-1 - n]))) * 100


def value(uni, F, Cl, DIV):
    rows = []
    for _, u in uni.iterrows():
        t, kr = str(u["티커"]), u["시장"] == "한국"
        q = _quarters(F, t)
        price, day = last_ok(Cl[t]) if t in Cl else (np.nan, None)
        r = {"번호": u.get("번호", ""), "티커": t, "이름": u["기업이름"], "시장": u["시장"], "구분": u["구분"]}
        if not q.empty and price == price:
            eps = _ttm(q, "희석EPS")
            sh = _ttm(q, "순이익") / eps if eps == eps and abs(eps) > 1e-9 else _bal(q, "주식수")
            if not (sh == sh and sh > 0):
                sh = _bal(q, "주식수")
            cap = price * sh if sh == sh else np.nan
            eq, sales = _bal(q, "자본"), _ttm(q, "매출")
            pos = lambda v: v if v == v and v > 0 else np.nan
            r.update({"PER": price / pos(eps), "PBR": cap / pos(eq), "ROE": _ttm(q, "순이익") / pos(eq) * 100,
                      "매출 증가율": (sales / pos(_ttm(q, "매출", 4)) - 1) * 100,
                      "영업이익률": _ttm(q, "영업이익") / pos(sales) * 100,
                      "총이익 ÷ 총자산": _ttm(q, "매출총이익") / pos(_bal(q, "자산")) * 100,
                      "피오트로스키 F점수": _fscore(q) if "자산" in q else np.nan,
                      "재무 분기": q.index[-1].strftime("%Y-%m-%d")})
        if not kr and day is not None and DIV is not None:
            d = DIV.get(t)
            paid = float(d[(d.index > day - pd.Timedelta(days=365)) & (d.index <= day)].sum()) if d is not None else 0.0
            r["배당수익률"] = paid / price * 100 if price > 0 else np.nan
        if not kr and t in Cl:
            r["상대 강도 (나스닥100)"] = _rel(Cl[t], Cl.get("^NDX", pd.Series(dtype=float)))
            r["상대 강도 (SPYM)"] = _rel(Cl[t], Cl.get("SPYM", pd.Series(dtype=float)))
        rows.append(r)
    return pd.DataFrame(rows)


RSB = ("상대 강도 (나스닥100)", "상대 강도 (SPYM)")   # 막대를 그릴 칸 (대표님 12/15 15:46 "보고 싶은 마음이 생겨야지")


def _vnum(c, x):
    if x is None or x != x:
        return None
    if c == "PBR":
        return f"{x:.2f}"
    if c == "피오트로스키 F점수":
        return f"{x:.0f}"
    if c.startswith("상대 강도"):
        return f"{x:+.1f}"
    return f"{x:.1f}"


VUNIT = {"ROE": "%", "매출 증가율": "%", "영업이익률": "%", "배당수익률": "%", "총이익 ÷ 총자산": "%", "상대 강도 (나스닥100)": "%p", "상대 강도 (SPYM)": "%p"}


def _vcard(r, show, vals):
    """기업 하나 = 카드 하나. 번호는 작게, 티커(한국은 이름)와 값은 굵게. 누르면 같은 카드가 넓어지며 모든 값 (대표님 12/16 05:42)"""
    us = r.get("시장") == "미국"
    nm = str(r.get("티커") if us else r.get("이름") or r.get("티커"))
    sub = str(r.get("이름") or "") if us else str(r.get("티커") or "")

    def cell(c, cls):
        v = _vnum(c, r.get(c))
        tone = (" p" if r.get(c) > 0 else " n") if (v is not None and c.startswith("상대 강도")) else ""
        dv = f" data-{c.replace(' ', '').replace('(', '').replace(')', '')}='{float(r.get(c))}'" if v is not None and cls == "m" else ""
        mk = {"PER": "per", "PBR": "pbr", "영업이익률": "opm", "ROE": "roe", "배당수익률": "dy"}.get(c, "")
        return (f"<div class='{cls} {mk}'{dv}><span>{P.esc(c.replace(' (나스닥100)', '').replace('상대 강도', '상대 강도 나스닥100') if cls == 'm' else c)}</span>"
                f"<b class='{tone.strip()}'>{v if v is not None else '—'}<small>{VUNIT.get(c, '') if v is not None else ''}</small></b></div>")
    keys = " ".join(f"data-k{i}='{float(r.get(c))}'" for i, c in enumerate(show) if r.get(c) is not None and r.get(c) == r.get(c))
    return (f"<div class='vco' data-no='{P.esc(str(r.get('번호', '')))}' {keys}><div class='vtop'><b class='vt'>{P.esc(nm)}</b><span class='vs'>{P.esc(sub)}</span>"
            f"<i class='vno'>{P.esc(str(r.get('번호', '')))}</i></div><div class='vm'>{''.join(cell(c, 'm') for c in show)}</div>"
            f"<div class='vall'>{''.join(cell(c, 'a') for c in vals if c not in show)}</div></div>")


def perf_ndx(V, Cl):
    """나스닥100 대비 성과 표 (대표님 12/16 05:42 "나스닥 대비 퍼포먼스는 표로"): 종목 수익률 − 나스닥100 수익률, %p.
    기간 1·3·6개월(21·63·126거래일), 올해(지난해 마지막 거래일부터), 1년(252거래일). 미국 기업·미국 ETF"""
    b = Cl.get("^NDX", pd.Series(dtype=float)).dropna()
    rows = []
    for _, r in V[V["시장"] == "미국"].iterrows():
        c = Cl.get(str(r["티커"]), pd.Series(dtype=float)).dropna()
        out = {"번호": r.get("번호", ""), "티커": r["티커"], "구분": "ETF" if r["구분"] == "ETF" else "기업"}
        for k, n in (("1개월", 21), ("3개월", 63), ("6개월", 126), ("1년", 252)):
            out[k] = ((c.iloc[-1] / c.iloc[-1 - n]) - (b.asof(c.index[-1]) / b.asof(c.index[-1 - n]))) * 100 if len(c) > n and len(b) and b.index[0] <= c.index[-1 - n] else np.nan
        if len(c) and len(b):
            y0 = c.index[-1].year
            p0 = c[c.index.year < y0]
            q0 = b[b.index.year < y0]
            out["올해"] = ((c.iloc[-1] / p0.iloc[-1]) - (b.asof(c.index[-1]) / q0.iloc[-1])) * 100 if len(p0) and len(q0) else np.nan
        rows.append(out)
    # 표 대신 그래프 (대표님 12/16 05:51 "아래 것은 대책이 없다, 그래프로"): 기간 단추로 고르는 가로 막대, 잘한 순
    per = ["1개월", "3개월", "6개월", "올해", "1년"]
    js = json.dumps([{"t": str(r["티커"]), "e": r["구분"] == "ETF", "v": [None if (r.get(k) is None or r.get(k) != r.get(k)) else round(float(r[k]), 1) for k in per]} for r in rows],
                    ensure_ascii=False)
    day = f"{b.index[-1]:%Y-%m-%d}" if len(b) else ""
    btn = "".join(f"<button data-p='{i}' class='{'on' if i == 0 else ''}'>{k}</button>" for i, k in enumerate(per))
    return (f"<div class='vgrp vperf'><div class='vgh'>Performance vs Nasdaq 100<span class='vnote'>종목 수익률 − 나스닥100 수익률 (%p) · {day} 종가</span>"
            f"<span class='vsort'>{btn}</span></div><div class='vpcard'><div class='vpb'></div></div>"
            f"<script type='application/json' class='vpd'>{js}</script></div>")


def section_value(V, Cl=None):
    """밸류 센터 = 기업 카드 (대표님 12/16 05:41~05:42 "카드로 이어지게 하라고 했는데, 디자인도 카드처럼").
    맨 위 '강한 3개'(CCL·LLY 등)는 뺌 (05:42 "한 시대 지나간 것")"""
    vals = [n for n, *_ in VALUE]
    co = V[V["구분"] != "ETF"]
    et = V[V["구분"] == "ETF"]
    grp_ = []
    for name, df, show in (("미국 기업", co[co["시장"] == "미국"], ["PER", "PBR", "영업이익률", "ROE"]),
                           ("한국 기업", co[co["시장"] == "한국"], ["PER", "PBR", "영업이익률", "ROE"]),
                           ("미국 ETF", et[et["시장"] == "미국"], ["배당수익률"]),
                           ("한국 ETF", et[et["시장"] == "한국"], ["배당수익률"])):
        if not len(df):
            continue
        btn = "".join(f"<button data-i='{i}'>{P.esc(c.replace(' (나스닥100)', ''))}</button>" for i, c in enumerate(show))
        cards = "".join(_vcard(r, show, vals) for _, r in df.iterrows())
        grp_.append(f"<div class='vgrp'><div class='vgh'>{name}<i>{len(df)}</i><span class='vsort'><button class='on' data-i='no'>번호</button>{btn}</span></div>"
                    f"<div class='vgrid'>{cards}</div></div>")
    pf = perf_ndx(V, Cl) if Cl is not None else ""
    grp_.insert(1, pf)   # 미국 기업 카드 다음에 나스닥100 대비 성과 표
    body = f"<div class='vc'>{''.join(grp_)}<h4>기준</h4>{P.rules(VALUE)}</div>"
    card = P.card(3, "Value Center", f"{len(co)}", f" + ETF {len(et)}", "기업 카드 (누르면 모든 값)",
                  [("미국 · 한국 기업", f"{int((co['시장'] == '미국').sum())} · {int((co['시장'] == '한국').sum())}")])
    return P.section(3, "Value Center", body), card


def run(ctx):
    V = value(ctx["U"], ctx["F"], ctx["Cl"], ctx["DIV"])
    section, card = section_value(V, ctx["Cl"])
    return {"key": "3", "section": section, "card": card}
