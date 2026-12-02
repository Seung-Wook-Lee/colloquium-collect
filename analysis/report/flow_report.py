"""4. 수급분석센터 A4 보고서. 한국과 미국을 나눠 씀(의장 11/28 "완전 다른 시장"). 회의 종목 목록만.
한국 규칙 1: 외국인 20일 순매수(FLOW01) 부호가 바뀜. 규칙 2: FLOW01이 자기 10년 기록 하위·상위 5% 안.
     규칙 3: 오늘 외국인 순매수(거래대금 대비 %)가 자기 1년 표준편차의 2배를 넘음.
미국 규칙 1: 최근 3일 안에 새 공매도 결제일 자료. 규칙 3: 거래량(로그) 변화가 1년 표준편차의 2배를 넘음.
"""
import numpy as np
import pandas as pd

import a4
import flow_kr as FK
import flow_us as FU
import rules as R
from watchlist import KR, US

NAME = dict(US + KR)
TEMPLATE = {
    "kr_sign": "[한국] {nm}: 외국인 20일 순매수가 {a}로 바뀌었습니다 (거래대금 대비 {v}%).",
    "kr_ext": "[한국] {nm}: 외국인 20일 순매수 {v}%, 지난 {per} 중 {side} {p}% 안입니다.",
    "kr_move": "[한국] {nm}: 오늘 외국인 순매수가 거래대금의 {v}%입니다. 지난 1년 표준편차의 {k}배입니다.",
    "us_short": "[미국] {nm}: 새 공매도 결제일 자료({d}), 잔고 {ch}%, 커버일수 {dc}일.",
    "us_vol": "[미국] {nm}: 거래량이 앞 20일 평균의 {x}배입니다. 지난 1년 거래량 변화 표준편차의 {k}배입니다.",
    "none": "오늘 새로 달라진 것 없음 (세 규칙 모두 해당 없음).",
    "count": "[한국] 외국인 20일 순매수 종목 {n}개 / {k}개 (전 거래일 {n0}개), {d} 기준.",
}
MAX_LINES = 5


def kr_ratio(F, C, V, code, t):
    """종목 하루 외국인 순매수 ÷ 거래대금(%) 시계열과 20일 비율 시계열"""
    x = F[F["코드"] == code].set_index("날짜").sort_index()
    val = (C[t] * V[t]).reindex(x.index) / 1e6
    day = (x["외국인"] / val.where(val > 0) * 100).dropna()
    r20 = (x["외국인"].rolling(20).sum() / val.rolling(20).sum() * 100).dropna()
    return day, r20


def make(D, when, path):
    P, V, F, E, S = D["P"], D["V"], D["F"].copy(), D["E"], D["S"]
    F["코드"] = F["코드"].astype(str).str.zfill(6)
    F["날짜"] = pd.to_datetime(F["날짜"].astype(str))
    F = F.drop_duplicates(["날짜", "코드"], keep="last")
    kr, us = [t for t, _ in KR], [t for t, _ in US]
    last = F["날짜"].max()
    K = FK.table(F, P, V, E, kr)
    K0 = FK.table(F[F["날짜"] < last], P, V, E, kr)
    U = FU.table(S, V, E, us, D.get("I13")) if S is not None else pd.DataFrame(index=us)
    now = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None).normalize()
    lines = []
    for t in kr:
        nm, code = NAME[t], t.split(".")[0]
        a, b = K0.get("FLOW01", pd.Series(dtype=float)).get(t), K.get("FLOW01", pd.Series(dtype=float)).get(t)
        if a is not None and b is not None and pd.notna(a) and pd.notna(b) and (a > 0) != (b > 0):
            lines.append((0, TEMPLATE["kr_sign"].format(nm=nm, a="순매수" if b > 0 else "순매도", v=R.fmt(b, 2, True))))
        if t not in P or t not in V:
            continue
        day, r20 = kr_ratio(F, P, V, code, t)
        if len(r20) and r20.index[-1] == last:
            pct, _, _, yrs = R.pctile(r20)
            side, p = R.extreme(pct)
            if side:
                lines.append((1, TEMPLATE["kr_ext"].format(nm=nm, v=R.fmt(r20.iloc[-1], 2, True), per=R.period(yrs),
                                                           side="낮은 쪽" if side == "low" else "높은 쪽", p=p)))
        if len(day) and day.index[-1] == last:
            k = R.big_move(day)
            if k:
                lines.append((2, TEMPLATE["kr_move"].format(nm=nm, v=R.fmt(day.iloc[-1], 1, True), k=R.fmt(k, 1))))
    for t in us:
        nm = NAME[t]
        if "공매도 결제일" in U and t in U.index and pd.notna(U.at[t, "공매도 결제일"]) and S is not None:
            x = S[S["ticker"] == t]
            if "수집일" in x and pd.to_datetime(x["수집일"]).max() >= now - pd.Timedelta(days=3):
                lines.append((0, TEMPLATE["us_short"].format(nm=nm, d=str(U.at[t, "공매도 결제일"])[5:], ch=R.fmt(U.at[t, "FLOW02"], 1, True),
                                                             dc=R.fmt(U.at[t, "FLOW01"], 1))))
        if t in V:
            v = V[t].dropna()
            v = v[v > 0]
            k = R.big_move(np.log(v).diff())
            if k and np.log(v).diff().iloc[-1] > 0:
                lines.append((2, TEMPLATE["us_vol"].format(nm=nm, x=R.fmt(U.at[t, "FLOW03"] if "FLOW03" in U else None, 1), k=R.fmt(k, 1))))
    lines = [s for _, s in sorted(lines, key=lambda x: x[0])]
    f1, f10 = K.get("FLOW01", pd.Series(dtype=float)).dropna(), K0.get("FLOW01", pd.Series(dtype=float)).dropna()
    head = TEMPLATE["count"].format(n=int((f1 > 0).sum()), k=len(f1), n0=int((f10 > 0).sum()), d=f"{last:%m-%d}")
    du = max(V[t].last_valid_index() for t in us if t in V)
    sub = f"{when} 보고서 · 한국 수급 {last:%Y-%m-%d} · 미국 거래량 {du:%Y-%m-%d} · 회의 종목 {len(kr + us)}개"
    codes = [t.split(".")[0] for t in kr]
    tot = F[F["코드"].isin(codes)].groupby("날짜")["외국인"].sum() / 100      # 억 원
    n_short = sum(1 for s_ in lines if s_.startswith("[미국]") and "공매도" in s_)
    m = D.get("m")
    lev = (m["CFTC_LEV_LONG"] - m["CFTC_LEV_SHORT"]).dropna() if m is not None and "CFTC_LEV_LONG" in m else pd.Series(dtype=float)
    am = (m["CFTC_AM_LONG"] - m["CFTC_AM_SHORT"]).dropna() if m is not None and "CFTC_AM_LONG" in m else pd.Series(dtype=float)
    pg = a4.Page(4, "4. 수급분석센터 · 1/2", sub)
    pg.section("① 오늘의 판정")
    pg.kpis([("외국인 20일 순매수 종목", f"{int((f1 > 0).sum())} / {len(f1)}", f"전 거래일 {int((f10 > 0).sum())} · {last:%m-%d}"),
             ("오늘 외국인 순매수 합", f"{R.fmt(tot.iloc[-1] if len(tot) else None, 0, True)}억", "회의 종목 합"),
             ("새 공매도 자료 (미국)", f"{n_short}종목", "FINRA 2주마다"),
             ("헤지펀드 S&P 선물 순매수", R.fmt(lev.iloc[-1] / 1000 if len(lev) else None, 0, True) + "천 계약",
              f"지난주 {R.fmt(lev.iloc[-2] / 1000 if len(lev) > 1 else None, 0, True)} · {pd.Timestamp(lev.index[-1]):%m/%d}" if len(lev) else "")])
    pg.section("② 한국 회의 종목 외국인 순매수 합, 날마다 최근 6달 (억 원, 빨강 = 사들임 · 파랑 = 팔아 치움)")
    ax = pg.axes(2.4)
    s6 = tot[last - pd.Timedelta(days=183):]
    ax.bar(s6.index, s6.values, color=["#e0313b" if v > 0 else "#1f5fd6" for v in s6.values], width=1.0)
    ax.axhline(0, color=a4.INK, lw=0.6)
    pg.section("③ 달라진 것")
    for s_ in (lines or [TEMPLATE["none"]])[:MAX_LINES]:
        pg.para("· " + s_, gap=0.3)
    if len(lines) > MAX_LINES:
        pg.para(f"· 이 밖에 {len(lines) - MAX_LINES}건은 2장 표에 있습니다.", color=a4.GREY, gap=0.3)
    pg.section("④ 주목 종목: 외국인 20일 순매수 (거래대금 대비 %) 양 끝")
    srt = f1.sort_values()
    pg.two_lists("가장 많이 판 3개", [f"{NAME[t]}  {R.fmt(v, 2, True)}%" for t, v in srt.iloc[:3].items()],
                 "가장 많이 산 3개", [f"{NAME[t]}  {R.fmt(v, 2, True)}%" for t, v in srt.iloc[::-1][:3].items()])
    pg.foot("계산: analysis/report/flow_report.py (깃허브), 기준은 analysis/flow/kr·us. 고르는 규칙과 문장 틀은 코드에 고정, AI 해석 없음.")

    pg2 = a4.Page(4, "4. 수급분석센터 · 2/2", sub)
    pg2.section("⑤ 한국 회의 종목 (20거래일, 거래대금 대비 %)")
    rows, sty = [], []
    for t in kr:
        x = K.loc[t] if t in K.index else pd.Series(dtype=object)
        rows.append([NAME[t], R.fmt(x.get("FLOW01"), 2, True), R.fmt(x.get("FLOW02"), 2, True), R.fmt(x.get("FLOW03"), 0),
                     R.fmt(x.get("FLOW04"), 2, True), R.fmt(x.get("FLOW05"), 2)])
        sty.append([None, R.updown(x.get("FLOW01")), R.updown(x.get("FLOW02")), None, R.updown(x.get("FLOW04")), None])
    pg2.table(["종목", "외국인 20일 %", "기관 20일 %", "같이 산 날", "개인 20일 %", "거래량 급증 (배)"], rows,
              [1.3, 1.2, 1.2, 1.0, 1.2, 1.3], styles=sty, gap=0.19)
    pg2.section("⑤ 미국 회의 종목 (공매도 = FINRA 2주마다, 기관 보유 = SEC 13F 지난 분기 대비)")
    rows = []
    for t in us:
        x = U.loc[t] if t in U.index else pd.Series(dtype=object)
        rows.append([NAME[t], R.fmt(x.get("FLOW01"), 1), R.fmt(x.get("FLOW02"), 1, True), R.fmt(x.get("FLOW03"), 2),
                     str(x.get("공매도 결제일")) if pd.notna(x.get("공매도 결제일")) else "–",
                     R.fmt(x.get("FLOW05"), 1, True), R.fmt(x.get("13F 기관수"), 0)])
    pg2.table(["종목", "공매도 커버일수", "공매도 잔고 변화 %", "거래량 급증 (배)", "공매도 결제일", "기관 보유 변화 %", "기관 수"], rows,
              [1.05, 1.05, 1.2, 1.05, 1.0, 1.05, 0.7], gap=0.19)
    if len(lev):
        pg2.section("미국 S&P 500 선물 순매수, 최근 1년 (천 계약, 빨강 = 헤지펀드 등 레버리지 펀드, 검정 = 자산운용사)")
        ax = pg2.axes(0.7)
        for x_, col in ((lev, "#dc2626"), (am, "#111827")):
            x_ = x_.copy()
            x_.index = pd.to_datetime(x_.index)
            x_ = x_[x_.index > x_.index[-1] - pd.Timedelta(days=365)] / 1000
            ax.plot(x_.index, x_.values, color=col, lw=1.3)
        ax.axhline(0, color=a4.INK, lw=0.6)
    pg2.section("⑥ 기준과 출처")
    for s_ in ["한국 = 한투 국내 수급(외국인·기관·개인 순매수), 미국 = FINRA 공매도 잔고·SEC 13F·CFTC 금융 선물 거래자 보고서(화요일 기준, 금요일 공개).",
               "같이 산 날 = 최근 20거래일 중 외국인·기관이 함께 순매수한 날 수. 색: 사들임 빨강, 팔아 치움 파랑."]:
        pg2.para("· " + s_, gap=0.24, width=100)
    return a4.save_pages([pg, pg2], path)

