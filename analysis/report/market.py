"""1. 마켓센터 A4 보고서 (의장 12/1 10:55 지시, 12:54 "보고서 진행해").

무엇이 그날 의미 있는지는 아래 코드 규칙 세 가지로만 고른다. AI가 고르거나 해석하지 않는다.
  규칙 1 상태 변화: 바닥권 기준이 전 거래일 꺼짐 → 오늘 켜짐(또는 반대).
  규칙 2 10년 극단: 기준 값이 자기 지난 10년 기록의 하위 5% 또는 상위 5% 안(백분위).
  규칙 3 큰 움직임: 하루 변화가 자기 지난 1년 하루 변화 표준편차의 2배를 넘음.
문장은 TEMPLATE 의 고정 틀에 숫자만 넣는다(의장 확인 대상).

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/report/market.py --out out/1_마켓센터.pdf
"""
import math
import os
import sys

import pandas as pd

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("", "report", "market_index"):
    sys.path.insert(0, os.path.join(A, d))
import a4  # noqa: E402
import vote as VOTE  # noqa: E402

EXT, MOVE_K, MAX_LINES = 5, 2.0, 5     # 규칙 2 백분위(하위·상위 %), 규칙 3 표준편차 배수, ① 최대 줄 수
WEEKLY = ("MI10", "MI20")      # 주 1번 자료: 새 값이 들어온 날만 변화를 잼

# 고정 문장 틀 (숫자만 바뀜)
TEMPLATE = {
    "on": "{no} {name}: 오늘 새로 켜졌습니다 (오늘 값 {v}, 기준 {rule}). 지난 10년 이 기준이 켜진 날 중 바닥 구간 안 {p}% (아무 날 {base}%).",
    "off": "{no} {name}: 오늘 꺼졌습니다 (오늘 값 {v}, 기준 {rule}).",
    "low": "{no} {name}: 오늘 값 {v}, 지난 {period} 중 낮은 쪽 {pct}% 안입니다 (범위 {lo} ~ {hi}).",
    "high": "{no} {name}: 오늘 값 {v}, 지난 {period} 중 높은 쪽 {pct}% 안입니다 (범위 {lo} ~ {hi}).",
    "move": "{no} {name}: 하루 {d} 움직였습니다 ({a} → {v}). 지난 1년 하루 변화 표준편차의 {k}배입니다.",
    "none": "오늘 새로 달라진 것 없음 (세 규칙 모두 해당 없음).",
    "count": "{mk} 바닥권 기준 {n}개 / {k}개 켜짐 (전 거래일 {p}개, {d} 기준).",
    "kospi130": "경고: 코스피 50일 이격도 {g}, 130 도착.",
}

# 표 줄: (표시 번호, 값 이름, 미국 표 칸, 한국 표 칸, 이름, 소수 자리)
ROWS = [
    ("MI01", "MI01", "MI01", "MI01", None, 0), ("MI03", "MI03", "MI03", "MI03", None, 2),
    ("MI04", "MI04", "MI04", "MI04", None, 1), ("MI08", "MI08", "MI08", "MI08", "하이일드 스프레드 (%)", 2),
    ("MI09", "MI09", "MI09", "MI09", "미국채 10년 금리 (%)", 2), ("MI06", "MI06", "MI06", "MI06", None, 1),
    ("MI07", "MI07", "MI07", "MI07", None, 1), ("MI11", "MI11", "MI11", None, "S&P 500 낙폭 (1년 최고 대비 %)", 1),
    ("MI11", "MI11 코스피", None, "MI11", "코스피 낙폭 (1년 최고 대비 %)", 1), ("MI05", "MI05", "MI05", "MI05", None, 2),
    ("MI02", "MI02", "MI02", "MI02", None, 2), ("MI12", "MI12", None, "MI12", None, 1),
    ("MI19", None, None, "MI19", None, 0), ("MI16", "MI16", "MI16", None, "QQQM÷RSP 거래량 가중 평균선 대비 (%)", 1),
    ("MI13", "MI13", "MI13", None, "맥클렐런 오실레이터 (미국)", 1), ("MI13", "MI13 한국", None, "MI13", "맥클렐런 오실레이터 (한국)", 1),
    ("MI10", "MI10", "MI10", None, "자산운용사 S&P 선물 순매수 (%)", 1),
    ("MI20", "MI20", "MI20", None, "S&P 500 향후 12개월 PER", 1), ("참고1", "참고1", "참고1", None, None, 3),
    ("MI17", "MI17", "MI17", None, None, 2), ("MI14", "MI14", "MI14", None, "섹터 폭 (200일선 아래 섹터 수)", 0),
    ("MI15", "MI15", "MI15", None, None, 2), ("MI18", "MI18", "MI18", None, None, 3),
]
ROWS.sort(key=lambda r: r[0])
RULE = {no: (nm, txt) for no, nm, txt in VOTE.RULES}
RULE_SHORT = {"MI16": "거래량 가중 평균선(2023-08-11부터) 아래 1.5% 이상", "MI19": "이번 주 순매도가 전주보다 줄면"}


def short(s):
    """괄호 안 설명을 뺀 짧은 글"""
    out, depth = "", 0
    for ch in s:
        depth += ch == "("
        if not depth:
            out += ch
        depth -= ch == ")" and depth > 0
    return " ".join(out.split())


def fmt(v, d):
    if v is None or pd.isna(v):
        return "–"
    return f"{v:,.{d}f}".replace("-", "−")


def pctile(s, day):
    """day 값의 지난 10년 백분위(0~100)와 10년 최저·최고"""
    s = s.dropna()
    s = s[s.index <= day]
    w = s[s.index > day - pd.Timedelta(days=3652)]
    if len(w) < 250:
        return None, None, None, None
    yrs = (w.index[-1] - w.index[0]).days / 365.25
    return float((w <= w.iloc[-1]).mean() * 100), float(w.min()), float(w.max()), yrs


def build(m, P, V, F, E):
    us, kr = VOTE.table(m, P, V, E), VOTE.table_kr(m, P, F, V)
    us, kr = us.dropna(subset=["켜진 수"]), kr.dropna(subset=["켜진 수"])
    val = VOTE.values(m, P, V, E)
    du, dk = us.index[-1], kr.index[-1]
    pu, base_u = VOTE.precision(us, m["SPX"])
    pk, base_k = VOTE.precision(kr, P["^KS11"])

    rows, styles, lines = [], [], []      # lines: (우선순위, 번호, 문장)
    for no, vk, uc, kc, nm, dg in ROWS:
        name = nm or short(RULE.get(no, (no, ""))[0])
        rule = short(RULE.get(no, ("", ""))[1])
        if no == "MI11":
            rule = "S&P −10%·나스닥 −15% 이하" if uc else "코스피 −20% 이하"
        if no == "MI13":
            rule = "−50 이하" if uc else "−80 이하"
        rule = RULE_SHORT.get(no, rule)
        s = val.get(vk) if vk else None
        day = du if uc else dk
        if s is not None and len(s.dropna()):
            s = s.dropna()
            s = s[s.index <= day]
            fresh = (day - s.index[-1]).days <= 4
            today, prev = s.iloc[-1], (s.iloc[-2] if len(s) > 1 else None)
            pct, lo, hi, yrs = pctile(s, day)
            if vk in WEEKLY:                      # 주 1번 자료: 전 칸 = 지난주 값, 이름에 기준일
                w = s[s.diff().ne(0)]
                prev = w.iloc[-2] if len(w) > 1 else None
                name = f"{name} ({w.index[-1]:%m/%d} 기준)"
                fresh = (day - s.index[-1]).days <= 8
            if vk == "MI10" and val.get("MI10 백분위") is not None and len(val["MI10 백분위"].dropna()):
                pct = float(val["MI10 백분위"].dropna().iloc[-1])   # 기준과 같은 잣대: 최근 52주 백분위
                y1 = s[s.index > s.index[-1] - pd.Timedelta(days=365)]
                lo, hi, yrs = float(y1.min()), float(y1.max()), 1.0
        else:
            fresh, today, prev, pct, lo, hi, yrs = False, None, None, None, None, None, None
        short_hist = yrs is not None and yrs < 9.5 and vk != "MI10"
        period = "최근 52주" if vk == "MI10" else (f"{yrs:.1f}년(자료가 있는 기간)" if short_hist else "10년")
        mark = []
        for t, c in ((us, uc), (kr, kc)):
            if c is None or c not in t or pd.isna(t[c].iloc[-1]):
                mark.append("")
                continue
            z, y = t[c].iloc[-1], t[c].iloc[-2]
            mark.append("●" if z == 1 else "○")
            if pd.notna(y) and z != y:                       # 규칙 1
                mk = "미국" if t is us else "한국"
                pr, base = (pu, base_u) if t is us else (pk, base_k)
                p = pr.loc[c, "구간 안 %"] if c in pr.index else None
                key = "on" if z == 1 else "off"
                txt = TEMPLATE[key].format(no=no, name=name, v=fmt(today, dg), rule=rule, p=fmt(p, 1), base=fmt(base, 1))
                old = next((i for i, l in enumerate(lines) if l[2].endswith(txt)), None)
                if old is None:
                    lines.append((0 if z == 1 else 1, no, f"[{mk}] " + txt))
                else:                                          # 미국·한국이 같은 문장이면 한 줄로
                    lines[old] = (lines[old][0], no, "[미국·한국] " + txt)
        if fresh and pct is not None and (pct <= EXT or pct >= 100 - EXT):   # 규칙 2
            k = "low" if pct <= EXT else "high"
            lines.append((2, no, TEMPLATE[k].format(no=no, name=name, v=fmt(today, dg),
                                                    pct=max(1, math.ceil(pct if k == "low" else 100 - pct)),
                                                    lo=fmt(lo, dg), hi=fmt(hi, dg), period=period)))
        if fresh and s is not None and len(s) > 260:                        # 규칙 3
            x = s[s.diff().ne(0)] if vk in WEEKLY else s
            if vk not in WEEKLY or x.index[-1] == s.index[-1]:
                dd = x.diff().dropna()
                sd = dd.iloc[-253:-1].std()
                if sd and abs(dd.iloc[-1]) > MOVE_K * sd:
                    lines.append((3, no, TEMPLATE["move"].format(
                        no=no, name=name, d=("+" if dd.iloc[-1] > 0 else "") + fmt(dd.iloc[-1], dg),
                        a=fmt(x.iloc[-2], dg), v=fmt(x.iloc[-1], dg), k=fmt(abs(dd.iloc[-1]) / sd, 1))))
        ext = pct is not None and (pct <= EXT or pct >= 100 - EXT)
        rows.append([no, name, fmt(today, dg), fmt(prev, dg), fmt(pct, 0) + ("*" if short_hist else "") + ("†" if vk == "MI10" else "")]
                    + mark + [rule])
        on_style = {"color": "#059669", "weight": "bold"}
        styles.append([None] * 4 + [{"weight": "bold", "color": "#dc2626"} if ext else None]
                      + [on_style if mk.startswith("●") else None for mk in mark] + [None])

    seen, picked = set(), []
    for pr_, no, s in sorted(lines, key=lambda r: r[0]):
        if (no, s[:4]) in seen:
            continue
        seen.add((no, s[:4]))
        picked.append(s)
    count = []
    for mk, t, d in (("미국", us, du), ("한국", kr, dk)):
        count.append(TEMPLATE["count"].format(mk=mk, n=int(t["켜진 수"].iloc[-1]), k=int(t["자료 수"].iloc[-1]),
                                              p=int(t["켜진 수"].iloc[-2]), d=f"{d:%m-%d}"))
    g = val.get("MI12")
    if g is not None and len(g.dropna()) and g.dropna().iloc[-1] >= 130:
        count.append(TEMPLATE["kospi130"].format(g=fmt(g.dropna().iloc[-1], 1)))
    return dict(us=us, kr=kr, du=du, dk=dk, rows=rows, styles=styles, lines=picked, count=count)


def draw(r, when, path):
    now = pd.Timestamp.now(tz="Asia/Seoul")
    pg = a4.Page(1, "1. 마켓센터 · 바닥 가능성 · 1/2",
                 f"{when} 보고서 · 자료 날짜 미국 {r['du']:%Y-%m-%d} · 한국 {r['dk']:%Y-%m-%d} · 만든 시각 {now:%m-%d %H:%M}")
    us, kr = r["us"], r["kr"]
    n = lambda t, i: int(t["켜진 수"].iloc[i])  # noqa: E731
    pg.section("① 오늘의 판정")
    pg.kpis([("미국 바닥권 기준 켜짐", f"{n(us, -1)} / {int(us['자료 수'].iloc[-1])}", f"전 거래일 {n(us, -2)} · {r['du']:%m-%d} 기준"),
             ("한국 바닥권 기준 켜짐", f"{n(kr, -1)} / {int(kr['자료 수'].iloc[-1])}", f"전 거래일 {n(kr, -2)} · {r['dk']:%m-%d} 기준"),
             ("오늘 상태가 바뀐 기준", f"{sum(1 for s_ in r['lines'] if s_.startswith('['))}개", "켜짐·꺼짐 바뀐 것")])
    pg.section("② 켜진 기준 수, 최근 1년 (빨강 = 미국, 검정 = 한국)")
    ax = pg.axes(2.6)
    start = r["du"] - pd.Timedelta(days=365)
    for t, c, lab in ((us, "#dc2626", "미국"), (kr, "#111827", "한국")):
        x = t["켜진 수"][start:]
        ax.step(x.index, x.values, where="post", color=c, lw=1.3)
    pg.section("③ 달라진 것")
    ls = r["lines"] or [TEMPLATE["none"]]
    for s_ in ls[:MAX_LINES]:
        pg.para("· " + s_, gap=0.3)
    if len(ls) > MAX_LINES:
        pg.para(f"· 이 밖에 {len(ls) - MAX_LINES}건은 2장 표에 있습니다.", color=a4.GREY, gap=0.3)
    pg.section("④ 지금 켜진 바닥권 기준")
    on_us = [f"{x[0]} {x[1]}" for x in r["rows"] if x[5] == "●"]
    on_kr = [f"{x[0]} {x[1]}" for x in r["rows"] if x[6] == "●"]
    pg.two_lists(f"미국 {len(on_us)}개", on_us, f"한국 {len(on_kr)}개", on_kr, gap=0.27)
    pg.foot("계산: analysis/report/market.py (깃허브), 규칙과 문장 틀은 코드에 고정, AI 해석 없음.")

    pg2 = a4.Page(1, "1. 마켓센터 · 바닥 가능성 · 2/2",
                  f"{when} 보고서 · 자료 날짜 미국 {r['du']:%Y-%m-%d} · 한국 {r['dk']:%Y-%m-%d} · 만든 시각 {now:%m-%d %H:%M}")
    pg2.section("⑤ 바닥권 기준 전체")
    pg2.table(["번호", "항목", "오늘", "전 값", "백분위", "미국", "한국", "기준"], r["rows"],
              [0.45, 2.25, 0.6, 0.7, 0.5, 0.42, 0.42, 1.95], styles=r["styles"], gap=0.3)
    pg2.section("⑥ 기준과 출처")
    for s_ in ["백분위 = 지난 10년 중 오늘 값 이하인 날 비율(* = 자료가 10년 안 됨, † = 최근 52주). 붉은 글씨 = 5 이하·95 이상.",
               "● = 켜짐. 전 값 = 전 거래일 값, 주 1번 자료(MI10·MI20)는 지난주 값.",
               "각 기준의 출처와 계산은 analysis/market_index/vote.py RULES."]:
        pg2.para("· " + s_, gap=0.28)
    return a4.save_pages([pg, pg2], path)


def make(D, when, path):
    return draw(build(D["m"], D["P"], D["V"], D["F"], D["E"]), when, path)
