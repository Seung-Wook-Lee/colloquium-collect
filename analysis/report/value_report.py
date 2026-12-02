"""2. 밸류센터 (미스 밸류) A4 보고서. 회의 종목 목록(analysis/watchlist.py)만.
규칙 1: 최근 3일 안에 새 실적 공시(SEC·DART 공시일) / 나스닥100 대비 3달 상대 강도(V12)의 부호가 바뀜.
규칙 2: PER이 자기 10년 기록의 하위·상위 5% 안 (PER 기록이 250일 미만이면 쓰지 않음).
규칙 3: 재무 값은 날마다 움직이지 않아 쓰지 않음.
"""
import pandas as pd

import a4
import rules as R
import value as VALUE
from watchlist import KR, US

NAME = dict(US + KR)
TEMPLATE = {
    "filing": "{nm}: 새 실적 공시가 들어왔습니다 ({d} 공시, {q} 분기). 매출 증가율 {v03}%, 영업이익률 {v04}%.",
    "v12": "{nm}: {idx} 대비 3달 상대 강도가 {a}으로 바뀌었습니다 ({x}%포인트).",
    "per": "{nm}: PER {v}배, 지난 {per} 중 {side} {p}% 안입니다.",
    "none": "오늘 새로 달라진 것 없음 (규칙 해당 없음).",
    "count": "나스닥100보다 3달 수익률이 높은 미국 종목 {n}개 / {k}개 (전 거래일 {n0}개).",
    "count_kr": "코스피보다 3달 수익률이 높은 한국 종목 {n}개 / {k}개 (전 거래일 {n0}개).",
}
MAX_LINES = 5


def make(D, when, path):
    P, SEC, DART, PER = D["P"], D["SEC"], D["DART"], D["PER"]
    us, kr = [t for t, _ in US], [t for t, _ in KR]
    T = VALUE.table(SEC if SEC is not None else pd.DataFrame(columns=["ticker", "공시일"]),
                    DART if DART is not None else pd.DataFrame(columns=["ticker", "공시일"]), P, us + kr, D.get("DIV"))
    P0 = R.drop_last(P)
    rel = pd.concat([VALUE.rel(P, us), VALUE.rel_kr(P, kr)])        # 미국 = 나스닥100, 한국 = 코스피 대비
    rel0 = pd.concat([VALUE.rel(P0, us), VALUE.rel_kr(P0, kr)])
    now = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None).normalize()
    lines = []
    for src in (SEC, DART):
        if src is None:
            continue
        x = src[src["ticker"].isin([t.replace("-", ".") for t in us] + kr)].copy()
        x["공시일"] = pd.to_datetime(x["공시일"], errors="coerce")
        new = x[x["공시일"] >= now - pd.Timedelta(days=3)].groupby("ticker").agg(d=("공시일", "max"), q=("분기말", "max"))
        for t, r in new.iterrows():
            v = T.loc[t] if t in T.index else {}
            lines.append((0, TEMPLATE["filing"].format(nm=NAME.get(t, t), d=f"{r['d']:%m-%d}", q=str(r["q"])[:7],
                                                       v03=R.fmt(v.get("V03"), 1), v04=R.fmt(v.get("V04"), 1))))
    for t in rel.index:
        a, b = rel0.get("V12 3달", pd.Series(dtype=float)).get(t), rel.at[t, "V12 3달"] if "V12 3달" in rel else None
        if a is not None and b is not None and pd.notna(a) and pd.notna(b) and (a > 0) != (b > 0):
            lines.append((1, TEMPLATE["v12"].format(nm=NAME.get(t, t), idx="코스피" if t in kr else "나스닥100", a="강함(지수보다 높음)" if b > 0 else "약함(지수보다 낮음)",
                                                    x=R.fmt(b, 1, True))))
    if PER is not None:
        for t in us + kr:
            if t in PER:
                pct, _, _, yrs = R.pctile(PER[t])
                side, p = R.extreme(pct)
                if side:
                    lines.append((2, TEMPLATE["per"].format(nm=NAME.get(t, t), v=R.fmt(PER[t].dropna().iloc[-1], 1),
                                                            per=R.period(yrs), side="낮은 쪽" if side == "low" else "높은 쪽", p=p)))
    lines = [s for _, s in sorted(lines, key=lambda x: x[0])]
    v12 = rel.get("V12 3달", pd.Series(dtype=float)).dropna()
    v120 = rel0.get("V12 3달", pd.Series(dtype=float)).dropna()
    heads = []
    for key, grp in (("count", us), ("count_kr", kr)):
        x, x0 = v12.reindex([t for t in grp if t in v12.index]).dropna(), v120.reindex([t for t in grp if t in v120.index]).dropna()
        heads.append(TEMPLATE[key].format(n=int((x > 0).sum()), k=len(x), n0=int((x0 > 0).sum())))
    du = max(P[t].last_valid_index() for t in us if t in P)
    dk = max(P[t].last_valid_index() for t in kr if t in P)
    sub = f"{when} 보고서 · 가격 날짜 미국 {du:%Y-%m-%d} · 한국 {dk:%Y-%m-%d} · 회의 종목 {len(us + kr)}개"
    # 1장: 그래프 맨 위, 오늘 달라진 것. 줄 간격 넓게.
    pg = a4.Page(2, "2. 밸류센터 (미스 밸류) · 1/2", sub)
    for title, grp in (("① 나스닥100 대비 3달 상대 강도 (%포인트, 미국 종목)", us), ("② 코스피 대비 3달 상대 강도 (%포인트, 한국 종목)", kr)):
        pg.section(title)
        ax = pg.axes(2.0)
        x = v12.reindex([t for t in grp if t in v12.index]).dropna()
        ax.bar([NAME.get(t, t) for t in x.index], x.values, color=["#e0313b" if v > 0 else "#1f5fd6" for v in x.values])
        ax.axhline(0, color=a4.INK, lw=0.6)
        ax.tick_params(axis="x", labelrotation=60)
        pg.y += 0.45
    pg.section("③ 오늘 달라진 것")
    for h in heads:
        pg.para(h, weight="bold", gap=0.3)
    for s_ in (lines or [TEMPLATE["none"]])[:MAX_LINES]:
        pg.para("· " + s_, gap=0.3)
    if len(lines) > MAX_LINES:
        pg.para(f"· 이 밖에 {len(lines) - MAX_LINES}건은 2장 표에 있습니다.", color=a4.GREY, gap=0.3)
    pg.foot("계산: analysis/report/value_report.py (깃허브), 기준은 analysis/value/value.py. 고르는 규칙과 문장 틀은 코드에 고정, AI 해석 없음. "
            "규칙 3(하루 큰 움직임)은 재무 값이 날마다 움직이지 않아 쓰지 않음.")

    # 2장: 표 (내용은 그대로, 줄 간격만 넓힘)
    pg2 = a4.Page(2, "2. 밸류센터 (미스 밸류) · 2/2", sub)
    pg2.section("④ 회의 종목 가치 기준 (재무는 최근 4분기 합 기준)")
    rows, sty = [], []
    for t in us + kr:
        v = T.loc[t] if t in T.index else pd.Series(dtype=object)
        per = PER[t].dropna().iloc[-1] if PER is not None and t in PER and PER[t].notna().any() else None
        r3 = rel.at[t, "V12 3달"] if t in rel.index and "V12 3달" in rel else None
        rows.append([NAME.get(t, t), R.fmt(per, 1), R.fmt(v.get("V01"), 1), R.fmt(v.get("V02"), 1), R.fmt(v.get("V03"), 1),
                     R.fmt(v.get("V04"), 1), R.fmt(v.get("V09"), 1), R.fmt(v.get("V10"), 0), R.fmt(v.get("V11"), 2),
                     R.fmt(r3, 1, True), str(v.get("재무 분기", "–"))[:7]])
        sty.append([None] * 9 + [R.updown(r3), None])
    pg2.table(["종목", "PER", "PBR", "ROE", "매출 증가", "영업이익률", "현금흐름 수익률", "F점수", "예상 밖 이익", "지수 대비", "재무 분기"],
              rows, [0.95, 0.42, 0.42, 0.45, 0.62, 0.7, 0.95, 0.45, 0.75, 0.7, 0.6], styles=sty, gap=0.26)
    pg2.foot("ROE·매출 증가·영업이익률·현금흐름 수익률 = %. 지수 대비 = 3달 %포인트(미국 = 나스닥100, 한국 = 코스피). PER = 한투 매일 수집. "
             "현금흐름 수익률 = (영업현금흐름 − 설비투자) ÷ 시가총액. 한국은 재무 항목이 적어 빈칸이 있음.")
    return a4.save_pages([pg, pg2], path)
