"""1. 마켓센터 (미스터 마켓) A4 보고서 (의장 12/1 10:55 지시, 12:54 "보고서 진행해").

무엇이 그날 의미 있는지는 아래 코드 규칙 세 가지로만 고른다. AI가 고르거나 해석하지 않는다.
  규칙 1 상태 변화: 바닥권 기준이 전 거래일 꺼짐 → 오늘 켜짐(또는 반대).
  규칙 2 10년 극단: 기준 값이 자기 지난 10년 기록의 하위 5% 또는 상위 5% 안(백분위).
  규칙 3 큰 움직임: 하루 변화가 자기 지난 1년 하루 변화 표준편차의 2배를 넘음.
문장은 TEMPLATE 의 고정 틀에 숫자만 넣는다(의장 확인 대상).

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/report/market.py --out out/1_마켓센터.pdf
"""
import argparse
import math
import os
import sys

import pandas as pd

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("", "report", "market_index"):
    sys.path.insert(0, os.path.join(A, d))
import a4  # noqa: E402
import drive as DR  # noqa: E402
import vote as VOTE  # noqa: E402

EXT, MOVE_K, MAX_LINES = 5, 2.0, 5     # 규칙 2 백분위(하위·상위 %), 규칙 3 표준편차 배수, ① 최대 줄 수
WEEKLY = ("MI20", "MI21", "MI22")      # 주 1번 자료: 새 값이 들어온 날만 변화를 잼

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
    ("MI01", "MI01", "MI01", "MI01", None, 0), ("MI02", "MI02", "MI02", "MI02", None, 2),
    ("MI03", "MI03", "MI03", "MI03", None, 1), ("MI04", "MI04", "MI04", "MI04", "하이일드 스프레드 (%)", 2),
    ("MI05", "MI05", "MI05", "MI05", "10년 금리 − 기준금리 (%p)", 2), ("MI06", "MI06", "MI06", "MI06", None, 1),
    ("MI07", "MI07", "MI07", "MI07", None, 1), ("MI08", "MI08", "MI08", None, "S&P 500 낙폭 (1년 최고 대비 %)", 1),
    ("MI08", "MI08 코스피", None, "MI08", "코스피 낙폭 (1년 최고 대비 %)", 1), ("MI10", "MI10", "MI10", "MI10", None, 2),
    ("MI11", "MI11", "MI11", "MI11", None, 2), ("MI12", "MI12", None, "MI12", None, 1),
    ("MI13", None, None, "MI13", None, 0), ("MI14", "MI14", "MI14", None, "QQQM÷RSP 주황선 대비 (%)", 1),
    ("MI15", "MI15", "MI15", None, "맥클렐런 오실레이터 (미국)", 1), ("MI15", "MI15 한국", None, "MI15", "맥클렐런 오실레이터 (한국)", 1),
    ("MI16", "MI16", "MI16", None, "RSP 낙폭 (1년 최고 대비 %)", 1), ("MI17", "MI17", "MI17", None, "2년 금리 − 기준금리 (%p)", 2),
    ("MI18", "MI18", "MI18", None, "미국 주식 ETF 자금 4주 합 (억 달러)", 1), ("MI19", "MI19", "MI19", None, "방어 − 성장 섹터 자금 4주 (억 달러)", 1),
    ("MI20", "MI20", "MI20", None, "자산운용사 S&P 선물 순매수 (%)", 1), ("MI21", "MI21", "MI21", None, "AAII 강세 − 약세 (%p)", 1),
    ("MI22", "MI22", "MI22", None, "S&P 500 향후 12개월 PER", 1), ("MI23", "MI23", "MI23", None, None, 3),
    ("MI24", "MI24", "MI24", None, None, 2), ("MI25", "MI25", "MI25", None, "섹터 폭 (200일선 아래 섹터 수)", 0),
    ("MI26", "MI26", "MI26", None, None, 2), ("MI27", "MI27", "MI27", None, None, 3), ("MI28", "MI28", "MI28", None, None, 3),
]
RULE = {no: (nm, txt) for no, nm, txt in VOTE.RULES}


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
        if no == "MI08":
            rule = "S&P −10% 또는 나스닥 −15% 이하" if uc else "코스피 −20% 이하"
        s = val.get(vk) if vk else None
        day = du if uc else dk
        if s is not None and len(s.dropna()):
            s = s.dropna()
            s = s[s.index <= day]
            fresh = (day - s.index[-1]).days <= 4
            today, prev = s.iloc[-1], (s.iloc[-2] if len(s) > 1 else None)
            pct, lo, hi, yrs = pctile(s, day)
        else:
            fresh, today, prev, pct, lo, hi, yrs = False, None, None, None, None, None, None
        short_hist = yrs is not None and yrs < 9.5
        period = f"{yrs:.1f}년(자료가 있는 기간)" if short_hist else "10년"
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
        rows.append([no, name, rule, fmt(today, dg), fmt(prev, dg), fmt(pct, 0) + ("*" if short_hist else "")] + mark)
        on_style = {"color": "#059669", "weight": "bold"}
        styles.append([None] * 5 + [{"weight": "bold", "color": "#dc2626"} if ext else None]
                      + [on_style if mk.startswith("●") else None for mk in mark])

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
    pg = a4.Page(1, "1. 마켓센터 (미스터 마켓) · 바닥 가능성",
                 f"{when} 회의 · 자료 날짜 미국 {r['du']:%Y-%m-%d} · 한국 {r['dk']:%Y-%m-%d} · 만든 시각 {now:%m-%d %H:%M}")
    pg.section("① 오늘 달라진 것")
    for s in r["count"]:
        pg.para(s, size=10.5, width=70, gap=0.25)
    pg.y += 0.03
    ls = r["lines"] or [TEMPLATE["none"]]
    for s in ls[:MAX_LINES]:
        pg.para("· " + s, size=8.8, width=84, gap=0.22)
    if len(ls) > MAX_LINES:
        pg.para(f"· 이 밖에 {len(ls) - MAX_LINES}건은 아래 표에 있습니다.", size=8.8, color=a4.GREY, gap=0.22)
    pg.section("② 바닥권 기준 전체")
    pg.table(["번호", "기준", "켜지는 조건", "오늘 값", "전 거래일", "10년 백분위", "미국", "한국"], r["rows"],
             [0.42, 2.0, 1.95, 0.62, 0.66, 0.66, 0.43, 0.43], size=7.2, gap=0.172, styles=r["styles"])
    pg.section("③ 켜진 기준 수, 최근 1년")
    ax = pg.axes(1.35)
    start = r["du"] - pd.Timedelta(days=365)
    for t, c, lab in ((r["us"], "#dc2626", "미국"), (r["kr"], "#111827", "한국")):
        x = t["켜진 수"][start:]
        ax.step(x.index, x.values, where="post", color=c, lw=1.3, label=lab)
    ax.legend(loc="upper left", fontsize=8, frameon=False)
    ax.tick_params(labelsize=7.5)
    ax.grid(axis="y", color=a4.LINE, lw=0.5)
    for k in ("top", "right"):
        ax.spines[k].set_visible(False)
    pg.foot("계산: analysis/report/market.py (깃허브). 고르는 규칙 세 가지와 문장 틀은 코드에 고정, AI 해석 없음. "
            "백분위 = 지난 10년 중 오늘 값 이하인 날의 비율(* = 자료가 10년이 안 되어 있는 기간만). 붉은 백분위 = 5 이하 또는 95 이상.")
    return pg.save(path)


def load():
    m, P = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가")
    V = DR.wide("가격10년_거래량")
    F = DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str})
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
    except Exception as e:  # noqa: BLE001
        print(f"[ETF 좌수 없음] {e}", file=sys.stderr)
        E = None
    return m, P, V, F, E


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--when", default="아침")
    ap.add_argument("--out", default="out/1_마켓센터.pdf")
    a = ap.parse_args()
    data = load()
    import meeting as MEET   # 새 자료 확인은 회의 원고와 같은 코드(analysis/meeting.py fresh)
    ok, want, miss = MEET.fresh(a.when, data[0], data[1], data[3])
    if not ok:
        pg = a4.Page(1, "1. 마켓센터 (미스터 마켓) · 바닥 가능성", f"{a.when} 회의 · 새 자료 없음")
        pg.empty(["새 자료가 들어오지 않아 보고서를 만들지 않았습니다.", f"기다리는 자료 날짜: {want:%Y-%m-%d}"] + miss)
        print("새 자료 없음: " + ", ".join(miss))
        print(pg.save(a.out))
        return
    r = build(*data)
    print("\n".join(r["count"] + r["lines"]))
    print(draw(r, a.when, a.out))


if __name__ == "__main__":
    main()
