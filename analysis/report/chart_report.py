"""3. 차트센터 A4 보고서. 회의 종목 목록(analysis/watchlist.py)만.
규칙 1: 차트 기준 상태(강함·약함)가 전 거래일과 달라짐 (C06 5개월선을 먼저).
규칙 2: RSI(14일)가 자기 10년 기록의 하위·상위 5% 안.
규칙 3: 하루 등락률이 자기 1년 하루 등락률 표준편차의 2배를 넘음.
"""
import pandas as pd

import a4
import chart as CHART
import rules as R
from watchlist import KR, US

NAME = dict(US + KR)
TICK = [t for t, _ in US + KR]
ORDER = ["C06", "C10", "C13", "C05", "C02", "C01", "C03", "C04", "C09"]   # 규칙 1 문장 순서
RULE = {no: nm for no, nm, _, _ in CHART.RULES}
STATE = {1: "강함", -1: "약함", 0: "보통"}
TEMPLATE = {
    "state": "{nm}: {rule} 상태가 바뀌었습니다 ({a} → {b}, 오늘 값 {v}).",
    "rsi": "{nm}: RSI {v}, 지난 {per} 중 {side} {p}% 안입니다.",
    "move": "{nm}: 하루 {d}% 움직였습니다. 지난 1년 하루 등락률 표준편차의 {k}배입니다.",
    "none": "오늘 새로 달라진 것 없음 (세 규칙 모두 해당 없음).",
    "count": "5개월선 위: 미국 {u}개 / {un}개, 한국 {k}개 / {kn}개 (전 거래일 미국 {u0}개, 한국 {k0}개).",
}
MAX_LINES = 5


def above5(c):
    """날마다 5개월선 위 여부(C06과 같은 계산: 이번 달은 그날 종가가 월말 자리)"""
    c = c.dropna()
    mo = c.resample("ME").last()
    prev4 = mo.rolling(4).sum().shift(1)
    p4 = prev4.reindex(c.index.to_period("M").to_timestamp("M"), method=None)
    p4.index = c.index
    return (c > (p4 + c) / 5).where(p4.notna())


def make(D, when, path):
    P, H, L, V, lay = D["P"], D["H"], D["L"], D["V"], D["layers"]
    T = CHART.table(P, H, L, V, TICK, lay)
    T0 = CHART.table(R.drop_last(P), R.drop_last(H), R.drop_last(L), R.drop_last(V), TICK, lay)
    lines = []
    for t in T.index:
        nm = NAME.get(t, t)
        for no in ORDER:
            a, b = CHART.state(no, T0.at[t, no]) if t in T0.index else float("nan"), CHART.state(no, T.at[t, no])
            if a == a and b == b and a != b:
                lines.append((0, ORDER.index(no), TEMPLATE["state"].format(nm=nm, rule=RULE[no], a=STATE[a], b=STATE[b],
                                                                          v=R.fmt(T.at[t, no], 1))))
        c = P[t].dropna()
        pct, _, _, yrs = R.pctile(CHART.rsi(c))
        side, p = R.extreme(pct)
        if side:
            lines.append((1, 0, TEMPLATE["rsi"].format(nm=nm, v=R.fmt(T.at[t, "C01"], 1), per=R.period(yrs),
                                                      side="낮은 쪽" if side == "low" else "높은 쪽", p=p)))
        r = c.pct_change() * 100
        k = R.big_move(r)
        if k:
            lines.append((2, 0, TEMPLATE["move"].format(nm=nm, d=R.fmt(r.iloc[-1], 1, True), k=R.fmt(k, 1))))
    lines = [s for _, _, s in sorted(lines, key=lambda x: (x[0], x[1]))]

    us, kr = [t for t, _ in US if t in T.index], [t for t, _ in KR if t in T.index]
    cnt = lambda X, ts: int((X.reindex(ts)["C06"] > 0).sum())  # noqa: E731
    head = TEMPLATE["count"].format(u=cnt(T, us), un=int(T.reindex(us)["C06"].notna().sum()), k=cnt(T, kr),
                                    kn=int(T.reindex(kr)["C06"].notna().sum()), u0=cnt(T0, us), k0=cnt(T0, kr))
    du = max(P[t].last_valid_index() for t in us)
    dk = max(P[t].last_valid_index() for t in kr)
    sub = f"{when} 보고서 · 자료 날짜 미국 {du:%Y-%m-%d} · 한국 {dk:%Y-%m-%d} · 회의 종목 {len(T)}개"
    # 1장: ① 판정 ② RSI 그래프 ③ 달라진 것 ④ 주목
    pg = a4.Page(3, "3. 차트센터 · 1/2", sub)
    rsi_all = T.reindex(us + kr)["C01"].astype(float).dropna()
    pg.section("① 오늘의 판정")
    pg.kpis([("5개월선 위 미국 종목", f"{cnt(T, us)} / {int(T.reindex(us)['C06'].notna().sum())}", f"전 거래일 {cnt(T0, us)}"),
             ("5개월선 위 한국 종목", f"{cnt(T, kr)} / {int(T.reindex(kr)['C06'].notna().sum())}", f"전 거래일 {cnt(T0, kr)}"),
             ("RSI 30 이하 · 70 이상", f"{int((rsi_all <= 30).sum())} · {int((rsi_all >= 70).sum())}", "과매도 · 과매수 종목 수")])
    for title, ts in (("② RSI(14일) 낮은 순 · 미국 종목 (30 이하 과매도 파랑, 70 이상 과매수 빨강)", us), ("   한국 종목", kr)):
        pg.section(title)
        ax = pg.axes(1.6)
        x = T.reindex(ts)["C01"].astype(float).dropna().sort_values()
        ax.bar([NAME.get(t, t) for t in x.index], x.values,
               color=["#1f5fd6" if v <= 30 else ("#e0313b" if v >= 70 else "#9ca3af") for v in x.values])
        for y_ in (30, 70):
            ax.axhline(y_, color=a4.INK, lw=0.6, ls="--")
        ax.set_ylim(0, 100)
        ax.tick_params(axis="x", labelrotation=60)
        pg.y += 0.4
    pg.section("③ 달라진 것")
    for s_ in (lines or [TEMPLATE["none"]])[:MAX_LINES]:
        pg.para("· " + s_, gap=0.3)
    if len(lines) > MAX_LINES:
        pg.para(f"· 이 밖에 {len(lines) - MAX_LINES}건은 2장 표에 있습니다.", color=a4.GREY, gap=0.3)
    pg.section("④ 주목 종목: RSI(14일) 양 끝")
    srt = rsi_all.sort_values()
    pg.two_lists("가장 낮은 3개 (과매도 쪽)", [f"{NAME.get(t, t)}  RSI {R.fmt(v, 0)}" for t, v in srt.iloc[:3].items()],
                 "가장 높은 3개 (과매수 쪽)", [f"{NAME.get(t, t)}  RSI {R.fmt(v, 0)}" for t, v in srt.iloc[::-1][:3].items()])
    pg.foot("계산: analysis/report/chart_report.py (깃허브), 기준은 analysis/chart/chart.py. 고르는 규칙 세 가지와 문장 틀은 코드에 고정, AI 해석 없음.")

    # 2장: 표(내용 그대로, 줄 간격 넓힘)와 5개월선 위 종목 수
    pg2 = a4.Page(3, "3. 차트센터 · 2/2", sub)
    pg2.section("⑤ 회의 종목 차트 기준")
    rows, sty = [], []
    for t in us + kr:
        x = T.loc[t]
        c = P[t].dropna()
        d1 = (c.iloc[-1] / c.iloc[-2] - 1) * 100 if len(c) > 1 else None
        st = lambda no: STATE.get(CHART.state(no, x[no]), "–")  # noqa: E731
        rows.append([NAME.get(t, t), R.fmt(x["종가"], 0 if t.endswith(".KS") else 2), R.fmt(d1, 1, True),
                     R.fmt(x["C01"], 0), st("C02"), R.fmt(x["C05"], 1, True), R.fmt(x["C06"], 1, True),
                     R.fmt(x["C07"], 1), R.fmt(x["C08"], 0, True), R.fmt(x["C10"], 1, True), R.fmt(x.get("C13"), 1, True),
                     f"{R.fmt(x.get('C12'), 0)}/{R.fmt(x.get('C12 수'), 0)}"])
        sty.append([None, None, R.updown(d1), None, None, None, R.updown(x["C06"]), None, None, R.updown(x["C10"]),
                    R.updown(x.get("C13")), None])
    pg2.table(["종목", "종가", "하루 %", "RSI", "MACD", "50−200일", "5개월선 %", "52주 고가 %", "12개월 %", "장기선 %", "200일선 %", "업종 순위"],
              rows, [1.0, 0.72, 0.52, 0.36, 0.45, 0.62, 0.66, 0.72, 0.6, 0.6, 0.62, 0.55], styles=sty, gap=0.19)
    pg2.section(f"5개월선 위 종목 수, 최근 1년 (빨강 = 미국 {len(us)}개 중, 검정 = 한국 {len(kr)}개 중)")
    ax = pg2.axes(0.7)
    start = max(du, dk) - pd.Timedelta(days=365)
    for ts, col, lab in ((us, "#dc2626", "미국"), (kr, "#111827", "한국")):
        n = pd.concat({t: above5(P[t]) for t in ts}, axis=1)[start:].dropna(how="all")
        ax.step(n.index, n.sum(axis=1), where="post", color=col, lw=1.3)
    pg2.section("⑥ 기준과 출처")
    for s_ in ["RSI Wilder 1978 · MACD Appel 1979 · 50−200일 Murphy 1999 · 52주 고가 George·Hwang 2004",
               "12개월 Jegadeesh·Titman 1993 · 장기선 미국 150일(Minervini 2013)·한국 120일(경기선) · 200일 Murphy 1999",
               "업종 순위 = 같은 층 안 3달 수익률 순위 / 층 종목 수 · 색: 오름 빨강, 내림 파랑"]:
        pg2.para("· " + s_, gap=0.24, width=100)
    return a4.save_pages([pg, pg2], path)
