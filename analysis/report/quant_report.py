"""5. 퀀트센터 A4 보고서. Q01 S&P 500 주봉 이동평균 묶음(analysis/quant/quant.py)만. 주 단위.
규칙 1: 단계가 지난주와 달라짐. 규칙 2: '가장 위 선 대비 %'가 자기 10년(주봉) 기록 하위·상위 5% 안.
규칙 3: 이번 주 등락률이 자기 1년(52주) 주간 등락률 표준편차의 2배를 넘음.
"""
import a4
import quant as QUANT
import rules as R

TEMPLATE = {
    "stage": "Q01 단계가 바뀌었습니다: 지난주 {a}. {an} → 이번 주 {b}. {bn}.",
    "ext": "S&P 500이 가장 위 선 대비 {v}%, 지난 {per}(주봉) 중 {side} {p}% 안입니다.",
    "move": "S&P 500 이번 주 {v}%, 지난 1년 주간 등락률 표준편차의 {k}배입니다.",
    "none": "이번 주 새로 달라진 것 없음 (세 규칙 모두 해당 없음).",
    "head": "이번 주({d}): {s}. {sn} · S&P 500 {px} · 가장 위 선 대비 {top}% · 오르는 선 {up}/6",
}


def pct_weekly(s):
    """주봉 백분위(10년 = 520주)"""
    s = s.dropna()
    w = s.iloc[-520:]
    if len(w) < 104:
        return None, None
    return float((w <= w.iloc[-1]).mean() * 100), (w.index[-1] - w.index[0]).days / 365.25


def make(D, when, path):
    T = QUANT.q01(D["P"]["^GSPC"])
    z, p = T.iloc[-1], T.iloc[-2]
    lines = []
    if z["단계"] != p["단계"]:
        lines.append(TEMPLATE["stage"].format(a=int(p["단계"]), an=p["단계 이름"], b=int(z["단계"]), bn=z["단계 이름"]))
    pct, yrs = pct_weekly(T["가장 위 선 대비%"])
    side, pp = R.extreme(pct)
    if side:
        lines.append(TEMPLATE["ext"].format(v=R.fmt(z["가장 위 선 대비%"], 1, True), per=R.period(yrs),
                                            side="낮은 쪽" if side == "low" else "높은 쪽", p=pp))
    r = T["S&P 500"].pct_change() * 100
    ch = r.iloc[-53:]
    sd = ch.iloc[:-1].std()
    k = abs(ch.iloc[-1]) / sd if sd and abs(ch.iloc[-1]) > R.MOVE_K * sd else None
    if k:
        lines.append(TEMPLATE["move"].format(v=R.fmt(r.iloc[-1], 1, True), k=R.fmt(k, 1)))

    pg = a4.Page(5, "5. 퀀트센터", f"{when} 보고서 · S&P 500 주봉 · 이번 주 마지막 거래일 {T.index[-1]:%Y-%m-%d}")
    pg.section("① 오늘의 판정")
    pg.kpis([("Q01 단계", f"{int(z['단계'])}단계", f"지난주 {int(p['단계'])}단계"),
             ("가장 위 선 대비", R.fmt(z["가장 위 선 대비%"], 1, True) + "%", f"지난주 {R.fmt(p['가장 위 선 대비%'], 1, True)}%"),
             ("오르는 선", f"{int(z['오르는 선'])} / 6", f"지난주 {int(p['오르는 선'])} / 6")])
    pg.para(f"{int(z['단계'])}. {z['단계 이름']}", weight="bold", gap=0.3)

    pg.section("② S&P 500 주봉과 이동평균 묶음, 최근 3년 (검정 = S&P 500, 회색 = 50~75주선 6개, 빨강 = 110주선)")
    ax = pg.axes(3.6)
    w = T.iloc[-156:]
    for c in [f"{n}주선" for n in QUANT.CLUSTER]:
        ax.plot(w.index, w[c], color="#9ca3af", lw=0.9)
    ax.plot(w.index, w["110주선"], color="#dc2626", lw=1.2)
    ax.plot(w.index, w["S&P 500"], color=a4.INK, lw=1.5)
    pg.y += 0.1

    pg.section("③ 달라진 것")
    for s_ in lines or [TEMPLATE["none"]]:
        pg.para("· " + s_, gap=0.3)

    pg.section("④ 기준과 출처")
    pg.para("단계: 1 묶음 위·6개 모두 상승 / 2 묶음 안 / 3 이번 주 묶음 아래로 내려감 / 4 묶음 아래·일부 선 하락 / 5 묶음 아래·6개 모두 하락. "
            "기울기 = 4주 전 대비.", gap=0.3)
    pg.foot("계산: analysis/report/quant_report.py (깃허브), 기준은 analysis/quant/quant.py(그래프 'S&P 500 PEAKING PROCESS'). "
            "고르는 규칙과 문장 틀은 코드에 고정, AI 해석 없음.")
    return pg.save(path)
