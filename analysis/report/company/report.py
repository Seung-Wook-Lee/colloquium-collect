"""기업·ETF 보고서 (여러 장 A4 PDF). 이름이나 티커만 넣으면 자동 (의장 12/1 19:18).

- 쪽 순서·기간: format.yml (이 파일은 그 순서대로 칸을 그리기만 함). 역사는 맨 끝(의장 12/1 18:55).
- 숫자·그래프: 드라이브 자료(가격10년_*)로 계산. 센터 값은 각 센터 코드 그대로.
- 글: sources.py가 야후·회사 홈페이지·SEC 10-K·위키백과·기사에서 원문 그대로 받음(기사·목표 주가는 최근 2달).
- notes/{티커}.md에 같은 이름의 칸(## 칸 이름)이 있으면 그 한국어 글을 먼저 씀(줄마다 출처). 없으면 자동 원문.
- AI 해석 없음. 매수·매도 권고 같은 덧말 없음.

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/report/company/report.py 스노우플레이크 --out out
"""
import argparse
import os
import re
import sys
import textwrap

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from matplotlib.backends.backend_pdf import PdfPages

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.dirname(os.path.dirname(HERE))
for d in ("", "report", "value", "chart", os.path.join("flow", "us"), os.path.join("flow", "kr")):
    sys.path.insert(0, os.path.join(A, d))
sys.path.insert(0, HERE)
import a4  # noqa: E402
import chart as CHART  # noqa: E402
import drive as DR  # noqa: E402
import flow_kr as FLOW_KR  # noqa: E402
import flow_us as FLOW_US  # noqa: E402
import rules as R  # noqa: E402
import sources as SRC  # noqa: E402
import value as VALUE  # noqa: E402

FMT = yaml.safe_load(open(os.path.join(HERE, "format.yml"), encoding="utf-8"))
DAYS = FMT["기간"]
UP, DOWN = "#e0313b", "#1f5fd6"
BOTTOM = a4.H - 0.95       # 이 아래로는 쓰지 않음(꼬리말 자리)
NO = 2                     # 머리 띠 색


def opt(f):
    try:
        return f()
    except Exception as e:  # noqa: BLE001
        print(f"[실패] {e}", file=sys.stderr)
        return None


def wrap_width(s):
    """한글은 넓어 58자, 영어는 105자에서 줄을 바꿈"""
    ko = sum(1 for ch in s if "가" <= ch <= "힣")
    return 58 if ko > len(s) * 0.2 else 105


class Doc:
    """쪽이 넘치면 저절로 새 쪽"""

    def __init__(self, path, title, sub, foot):
        self.pdf, self.path, self.title, self.sub, self.foot = PdfPages(path), path, title, sub, foot
        self.n, self.pg = 0, None
        self.new()

    def new(self):
        if self.pg is not None:
            self.close()
        self.n += 1
        self.pg = a4.Page(NO, self.title, self.sub)

    def close(self):
        pg = self.pg
        pg.text(a4.W - a4.M, a4.H - 0.25, f"{self.n}쪽", color=a4.GREY, ha="right")
        pg.foot(self.foot, width=88)
        self.pdf.savefig(pg.fig)
        pg.fig.savefig(self.path[:-4] + f"_{self.n}.png", dpi=110)
        plt.close(pg.fig)

    def need(self, h):
        if self.pg.y + h > BOTTOM:
            self.new()

    def section(self, s):
        self.need(0.9)
        self.pg.section(s)

    def para(self, s, color=a4.INK, gap=0.2):
        s = str(s).replace("$", r"\$")   # $는 수식 기호로 읽히므로 글자로
        for i, line in enumerate(textwrap.wrap(s, wrap_width(s)) or [""]):
            self.need(gap)
            self.pg.text(a4.M + (0.15 if i else 0), self.pg.y, line, color=color)
            self.pg.y += gap
        self.pg.y += 0.03

    def table(self, head, rows, widths, styles=None, gap=0.2):
        k = 0
        while k < len(rows):
            room = int((BOTTOM - self.pg.y - 0.3) / gap)
            if room < 3:
                self.new()
                continue
            self.pg.table(head, rows[k:k + room], widths, gap=gap, styles=styles[k:k + room] if styles else None)
            k += room

    def axes(self, h):
        self.need(h + 0.3)
        return self.pg.axes(h)

    def end(self):
        self.close()
        self.pdf.close()


# ---------- 자료 ----------
def find(q):
    u = DR.long("가격10년_유니버스", dtype=str)
    key = u["yfinance 티커"].fillna(u["코드"])
    q0 = q.strip().upper()
    hit = u[(key.str.upper() == q0) | (u["코드"].str.upper() == q0) | (u["정식 종목명"] == q.strip())
            | (u["원본 표기"].str.upper() == q0)]
    if hit.empty:
        hit = u[u["정식 종목명"].str.contains(q.strip(), na=False, regex=False)]
    if hit.empty:
        return None, None
    r = hit.iloc[0]
    return (r["yfinance 티커"] if pd.notna(r["yfinance 티커"]) else r["코드"]), r


def quarters(F, t):
    q = VALUE.quarters(F, t) if F is not None else pd.DataFrame()
    if q.empty or "매출" not in q:
        return pd.DataFrame()
    q = q[q["매출"].notna()].copy()
    q["OPM"] = q["영업이익"] / q["매출"] * 100 if "영업이익" in q else np.nan
    q["매출 증가"] = (q["매출"] / q["매출"].shift(4) - 1) * 100
    q["OPM 변화"] = q["OPM"] - q["OPM"].shift(4)
    return q


def notes(t):
    p = os.path.join(HERE, "notes", f"{t}.md")
    if not os.path.exists(p):
        return {}
    out, cur = {}, None
    for line in open(p, encoding="utf-8").read().splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur and line.strip() and not line.startswith("# "):
            out[cur].append(line.strip())
    return out


def load(q):
    t, row = find(q)
    if t is None:
        raise SystemExit(f"'{q}': 유니버스에 없음")
    kr = t.endswith((".KS", ".KQ"))
    D = {"t": t, "row": row, "kr": kr, "P": DR.wide("가격10년_종가"), "Vol": DR.wide("가격10년_거래량")}
    D["etf"] = str(row.get("구분", "")) != "개별주"
    D["SEC"] = None if kr else opt(lambda: DR.long("가격10년_SEC재무"))
    D["DART"] = opt(lambda: DR.long("가격10년_DART재무")) if kr else None
    D["DIV"] = opt(lambda: DR.long("가격10년_배당"))
    D["I13"] = opt(lambda: DR.long("가격10년_13F", dtype={"cusip": str}))
    D["S"] = opt(lambda: DR.long("가격10년_공매도"))
    D["E"] = opt(lambda: DR.long("가격10년_ETF좌수일별", dtype={"코드": str}))
    D["F"] = opt(lambda: DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str})) if kr else None
    D["q"] = quarters(D["DART"] if kr else D["SEC"], t if kr else t.replace("-", "."))
    D["V"] = opt(lambda: VALUE.table(D["SEC"] if D["SEC"] is not None else pd.DataFrame(columns=["ticker", "공시일"]),
                                     D["DART"] if D["DART"] is not None else pd.DataFrame(columns=["ticker", "공시일"]),
                                     D["P"], [t], D["DIV"]))
    # 글 자료 (원문 그대로)
    D["prof"] = SRC.profile(t)
    name_en = D["prof"].get("longName") or D["prof"].get("shortName") or t
    D["news"] = opt(lambda: SRC.news(t, name_en, DAYS["기사_일"]))
    D["tgt"] = opt(lambda: SRC.targets(t, DAYS["기사_일"])) if not D["etf"] else None
    D["htgt"] = opt(lambda: SRC.headline_targets(D["news"])) if not D["etf"] else None
    D["home"] = opt(lambda: SRC.homepage(D["prof"].get("website"))) or ([], None)
    D["tenk"] = opt(lambda: SRC.tenk(t)) if not kr and not D["etf"] else None
    D["wiki"] = opt(lambda: SRC.wiki(name_en, row["정식 종목명"] if kr else None))
    D["cust"] = opt(lambda: SRC.customers(t)) if not kr and not D["etf"] else None
    D["earn"] = opt(lambda: SRC.earnings(t)) if not kr and not D["etf"] else None
    D["notes"] = notes(t)
    return D


def note(doc, D, *keys):
    """notes 파일의 칸을 그대로 씀. '|'로 시작하는 줄은 표(첫 줄이 머리글), '출처:'는 회색. 썼으면 True"""
    N = D["notes"]
    k = next((k for k in keys if N.get(k)), None)
    if k is None:
        return False
    rows = []

    def flush():
        if rows:
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            n = max(len(c) for c in cells)
            cells = [c + [""] * (n - len(c)) for c in cells]
            w = [max(len(c[i]) for c in cells) + 3 for i in range(n)]
            doc.table(cells[0], cells[1:], [7.27 * x / sum(w) for x in w])
            rows.clear()
    for line in N[k]:
        if line.startswith("|"):
            rows.append(line)
            continue
        flush()
        doc.para(line, color=a4.GREY if line.startswith("출처:") else a4.INK)
    flush()
    return True


# ---------- 칸 ----------
def s_glance(doc, D):
    t, c, v = D["t"], D["P"][D["t"]].dropna(), (D["V"].loc[D["t"]] if D["V"] is not None and D["t"] in D["V"].index else pd.Series(dtype=object))
    y1 = c[c.index > c.index[-1] - pd.Timedelta(days=DAYS["주가_일"])]
    hi, lo, chg = y1.max(), y1.min(), (c.iloc[-1] / y1.iloc[0] - 1) * 100
    cur = "원" if D["kr"] else "달러"
    rows = [[f"종가 ({cur})", R.fmt(c.iloc[-1], 0 if D["kr"] else 2), "1년 등락 %", R.fmt(chg, 1, True), chg],
            ["1년 최고 (날짜)", f"{R.fmt(hi, 0 if D['kr'] else 2)} ({y1.idxmax():%m-%d})", "최고 대비 %", R.fmt((c.iloc[-1] / hi - 1) * 100, 1, True), -1],
            ["1년 최저 (날짜)", f"{R.fmt(lo, 0 if D['kr'] else 2)} ({y1.idxmin():%m-%d})", "최저 대비 %", R.fmt((c.iloc[-1] / lo - 1) * 100, 1, True), 1]]
    q = D["q"]
    if len(q):
        z = q.iloc[-1]
        unit = 1e8
        rows.append([f"최근 분기 매출 (억 {cur}, {q.index[-1]:%Y-%m})", R.fmt(z["매출"] / unit, 2), "1년 전 대비 %", R.fmt(z["매출 증가"], 1, True), z["매출 증가"]])
        rows.append(["최근 분기 영업이익률 %", R.fmt(z["OPM"], 1), "1년 전 대비 %포인트", R.fmt(z["OPM 변화"], 1, True), z["OPM 변화"]])
    p = D["prof"]
    if p.get("targetMeanPrice"):
        rows.append(["애널리스트 목표 주가 평균 (야후)", R.fmt(p["targetMeanPrice"], 2), "현재가 대비 %",
                     R.fmt((p["targetMeanPrice"] / c.iloc[-1] - 1) * 100, 1, True), (p["targetMeanPrice"] / c.iloc[-1] - 1)])
    rows.append(["배당수익률 % (V06)", R.fmt(v.get("V06"), 2), "주가순자산비율 배 (V01)", R.fmt(v.get("V01"), 1), None])
    if p.get("fullTimeEmployees") or p.get("country"):
        rows.append(["직원 수 (야후)", R.fmt(p.get("fullTimeEmployees"), 0), "본사", ", ".join(x for x in (p.get("city"), p.get("country")) if x) or "–", None])
    sty = [[None, None, None, R.updown(r[4])] for r in rows]
    doc.table(["항목", "값", "항목", "값"], [r[:4] for r in rows], [2.5, 1.8, 1.6, 1.37], styles=sty)


def s_about(doc, D):
    p, w = D["prof"], D["wiki"]
    if p.get("sector") or p.get("industry") or p.get("category"):
        doc.para(" · ".join(x for x in (p.get("sector"), p.get("industry"), p.get("category"), p.get("fundFamily")) if x)
                 + (f" · 홈페이지 {p['website']}" if p.get("website") else ""), color=a4.GREY)
    if note(doc, D, "어떤 회사인가", "어떤 ETF인가"):
        return
    if w and w["언어"] == "ko" and w["소개"]:
        for s in w["소개"].split("\n")[:4]:
            doc.para(s)
        doc.para(f"출처: 위키백과 한국어 '{w['제목']}' {w['링크']}", color=a4.GREY)
    if p.get("longBusinessSummary"):
        doc.para(p["longBusinessSummary"][:1500])
        doc.para("출처: 야후 파이낸스 회사 소개(원문)", color=a4.GREY)
    elif w and w["소개"] and w["언어"] != "ko":
        doc.para(w["소개"][:1500])
        doc.para(f"출처: 위키백과 '{w['제목']}' {w['링크']}", color=a4.GREY)


def s_price(doc, D):
    c = D["P"][D["t"]].dropna()
    y1 = c[c.index > c.index[-1] - pd.Timedelta(days=DAYS["주가_일"])]
    doc.section(f"최근 1년 주가 ({y1.index[0]:%Y-%m-%d} ~ {y1.index[-1]:%Y-%m-%d})")
    doc.para("검정 = 종가, 회색 = 50일 이동평균, 빨강 점 = 1년 최고, 파랑 점 = 1년 최저", color=a4.GREY)
    ax = doc.axes(max(min(BOTTOM - doc.pg.y - 0.4, 4.0), 2.2))
    ax.plot(y1.index, y1.values, color=a4.INK, lw=1.3)
    ma = c.rolling(50).mean().reindex(y1.index)
    ax.plot(ma.index, ma.values, color="#9ca3af", lw=0.9)
    ax.annotate(f"{c.iloc[-1]:,.2f}", (y1.index[-1], c.iloc[-1]), xytext=(4, 0), textcoords="offset points", fontsize=a4.SIZE, va="center")
    ax.scatter([y1.idxmax()], [y1.max()], color=UP, s=14, zorder=3)
    ax.scatter([y1.idxmin()], [y1.min()], color=DOWN, s=14, zorder=3)
    return True


def s_fin(doc, D):
    q = D["q"]
    w = q.iloc[-DAYS["실적_분기"]:] if len(q) else q
    doc.section(f"최근 5년 분기 매출과 영업이익률 ({'DART' if D['kr'] else 'SEC'} 공시, {len(w)}개 분기)")
    if not len(w):
        doc.para("분기 재무 자료가 드라이브에 없습니다.")
        return True
    doc.para("회색 막대 = 분기 매출(왼쪽 눈금), 검정 선 = 영업이익률(오른쪽 눈금)", color=a4.GREY)
    ax = doc.axes(2.8)
    x = np.arange(len(w))
    ax.bar(x, w["매출"] / 1e8, color="#9ca3af", width=0.7)
    ax.set_ylabel(f"매출 (억 {'원' if D['kr'] else '달러'})", fontsize=a4.SIZE)
    ax.set_xticks(x[::2], [f"{d:%y-%m}" for d in w.index[::2]])
    ax2 = ax.twinx()
    ax2.plot(x, w["OPM"], color=a4.INK, lw=1.4, marker="o", ms=3)
    ax2.axhline(0, color=a4.INK, lw=0.5, ls=":")
    ax2.set_ylabel("영업이익률 (%)", fontsize=a4.SIZE)
    ax2.tick_params(labelsize=a4.SIZE)
    ax2.spines["top"].set_visible(False)
    return True


def s_opm(doc, D):
    q = D["q"]
    if not len(q):
        return False
    ww = q["OPM 변화"].iloc[-DAYS["실적_분기"]:].dropna()
    doc.section("영업이익률 변화 (같은 분기 1년 전 대비, %포인트. 빨강 = 좋아짐, 파랑 = 나빠짐)")
    ax = doc.axes(1.9)
    xx = np.arange(len(ww))
    ax.bar(xx, ww.values, color=[UP if v > 0 else DOWN for v in ww.values], width=0.7)
    ax.axhline(0, color=a4.INK, lw=0.6)
    ax.set_xticks(xx[::2], [f"{d:%y-%m}" for d in ww.index[::2]])
    return True


def s_qtable(doc, D):
    q = D["q"]
    if not len(q):
        return False
    doc.section(f"최근 {DAYS['최근_분기표']}개 분기 (억 {'원' if D['kr'] else '달러'}, %)")
    rows, sty = [], []
    for d, z in q.iloc[-DAYS["최근_분기표"]:][::-1].iterrows():
        cf = z.get("영업현금흐름")
        rows.append([f"{d:%Y-%m}", R.fmt(z["매출"] / 1e8, 2), R.fmt(z["매출 증가"], 1, True), R.fmt(z.get("영업이익") / 1e8, 2),
                     R.fmt(z["OPM"], 1), R.fmt(z["OPM 변화"], 1, True), R.fmt(cf / 1e8 if pd.notna(cf) else None, 2)])
        sty.append([None, None, R.updown(z["매출 증가"]), None, None, R.updown(z["OPM 변화"]), None])
    doc.table(["분기말", "매출", "매출 1년 전 대비 %", "영업이익", "영업이익률 %", "이익률 변화 %포인트", "영업현금흐름"], rows,
              [0.9, 0.8, 1.3, 0.9, 1.0, 1.4, 0.97], styles=sty)
    return True


def _rules_table(doc, rules, row):
    rows = []
    for no, nm, rule, _ in rules:
        val, why = row.get(no), row.get(f"{no} 빈칸 이유")
        rows.append([no, nm, why if why and not pd.notna(val) else R.fmt(val, 2), rule[:44]])
    doc.table(["번호", "이름", "값", "기준·계산"], rows, [0.7, 2.3, 0.9, 3.37])


def s_value(doc, D):
    doc.section("밸류센터 값 (analysis/value, 지난 4개 분기 합 기준)")
    v = D["V"].loc[D["t"]] if D["V"] is not None and D["t"] in D["V"].index else pd.Series(dtype=object)
    _rules_table(doc, [x for x in VALUE.RULES if x[0] not in ("V12", "V13")], v)
    if not D["kr"]:
        rl = VALUE.rel(D["P"], [D["t"]])
        if D["t"] in rl.index:
            doc.para("상대 강도(%포인트): " + " · ".join(f"{VALUE.REL['V12']} 대비 {k} {R.fmt(rl.loc[D['t']].get(f'V12 {k}'), 1, True)}"
                                                    for k in ("3달", "6달", "12달")))
    return True


def s_chart(doc, D):
    doc.section("차트센터 값 (analysis/chart)")
    P = D["P"]
    C = CHART.table(P, DR.wide("가격10년_고가"), DR.wide("가격10년_저가"), D["Vol"], [x for x in P.columns if not x.startswith("^")], DR.layers())
    _rules_table(doc, CHART.RULES, C.loc[D["t"]] if D["t"] in C.index else pd.Series(dtype=object))
    return True


def s_flow(doc, D):
    t = D["t"]
    if D["kr"]:
        doc.section("수급분석센터 값 (analysis/flow/kr)")
        F = FLOW_KR.table(D["F"], D["P"], D["Vol"], D["E"], [t]) if D["F"] is not None else pd.DataFrame()
        _rules_table(doc, FLOW_KR.RULES, F.loc[t] if t in F.index else pd.Series(dtype=object))
        return True
    doc.section("수급분석센터 값 (analysis/flow/us, 공매도 FINRA·기관 보유 SEC 13F)")
    F = FLOW_US.table(D["S"], D["Vol"], D["E"], [t], D["I13"]) if D["S"] is not None else pd.DataFrame()
    _rules_table(doc, FLOW_US.RULES, F.loc[t] if t in F.index else pd.Series(dtype=object))
    I13 = D["I13"]
    if I13 is not None:
        x = I13[I13["ticker"] == t].sort_values("분기말")
        x = x[x["분기말"].astype(str).str[5:].isin(["03-31", "06-30", "09-30", "12-31"])].tail(5)
        if len(x):
            doc.para("13F 기관 보유 (분기말: 기관 수 / 보유 주식 억 주): " + " · ".join(
                f"{r['분기말']}: {int(r['기관수']):,} / {r['보유주식'] / 1e8:.2f}" for _, r in x.iterrows()))
    return True


def s_targets(doc, D):
    doc.section(f"최근 2달 목표 주가 (증권사 보고서·기사, {DAYS['기사_일']}일)")
    if note(doc, D, "월가 보고서"):
        doc.para("아래는 기사 제목에서 코드로 뽑은 목표 주가입니다(야후 증권사 의견 기록 + 기사 제목).", color=a4.GREY)
    rows = []
    u = D["tgt"]
    for _, r in (u if u is not None else pd.DataFrame()).iterrows():
        a, b = r.get("priorPriceTarget"), r.get("currentPriceTarget")
        rows.append({"날짜": r["날짜"], "회사": str(r.get("Firm", "")), "의견": str(r.get("ToGrade") or ""),
                     "이전": a if pd.notna(a) and a else None, "새 목표": b if pd.notna(b) and b else None, "출처": "야후 의견 기록"})
    h = D["htgt"]
    for _, r in (h if h is not None else pd.DataFrame()).iterrows():
        rows.append({"날짜": r["날짜"], "회사": r["회사"], "의견": "", "이전": r["이전"] if pd.notna(r["이전"]) else None,
                     "새 목표": r["새 목표"], "출처": f"기사: {r['언론사']}"})
    if not rows:
        doc.para("최근 2달 안에 목표 주가 기록이나 기사가 없습니다.")
        return True
    T = pd.DataFrame(rows)
    T["k"] = T["회사"].str.lower().str.replace(r"[^a-z]", "", regex=True)
    T = T.assign(_o=T["이전"].isna()).sort_values(["_o", "날짜"], ascending=[True, False])
    T = pd.concat([T[T["k"] != ""].drop_duplicates(["k", "새 목표"]), T[T["k"] == ""]]).sort_values("날짜", ascending=False)
    out, sty = [], []
    for _, r in T.iterrows():
        out.append([f"{r['날짜']:%m-%d}", r["회사"][:22] or "(제목에 회사 없음)", r["의견"][:14], R.fmt(r["이전"], 0), R.fmt(r["새 목표"], 0), r["출처"][:26]])
        sty.append([None] * 4 + [R.updown((r["새 목표"] - r["이전"]) if r["이전"] and r["새 목표"] else None), None])
    doc.table(["날짜", "증권사", "의견", "이전 목표", "새 목표", "출처"], out, [0.6, 1.9, 1.1, 0.85, 0.85, 1.97], styles=sty)
    ch = (T["새 목표"] - T["이전"]).dropna()
    doc.para(f"{len(T)}건 중 이전 값이 있는 {len(ch)}건: 올림 {int((ch > 0).sum())}, 내림 {int((ch < 0).sum())}, 그대로 {int((ch == 0).sum())}. "
             f"새 목표 평균 {R.fmt(T['새 목표'].mean(), 2)}. 야후 전체 애널리스트 평균 {R.fmt(D['prof'].get('targetMeanPrice'), 2)}"
             f"({R.fmt(D['prof'].get('numberOfAnalystOpinions'), 0)}명).")
    doc.para("출처: 야후 파이낸스(yfinance upgrades_downgrades·회사 정보), 기사 제목은 야후·구글 뉴스. 기사 링크는 '최근 2달 기사' 칸.", color=a4.GREY)
    return True


def s_news(doc, D):
    doc.section(f"최근 2달 기사 (야후·구글 뉴스, {DAYS['기사_일']}일, 새것부터, 날짜 · 언론사 · 원문 제목)")
    n = D["news"]
    if n is None or n.empty:
        doc.para("최근 2달 기사가 없습니다.")
        return True
    # 이름만 같은 다른 뜻 기사(예: 눈송이 장식) 거르기: 티커나 주식·실적 낱말이 제목에 있는 것만
    key = re.compile(rf"(\b{re.escape(D['t'].split('.')[0])}\b|stock|shares|earnings|price target|analyst|revenue|outlook|"
                     r"quarter|investor|rating|upgrade|downgrade|valuation|guidance|results|AI\b)", re.I)
    n = n[n["제목"].astype(str).str.contains(key)]
    for _, r in n.head(DAYS.get("기사_줄", 15)).iterrows():
        doc.para(f"{r['날짜']:%m-%d} · {r['언론사']} · {r['제목']}")
    return True


def s_customers(doc, D):
    doc.section("주요 고객")
    if note(doc, D, "주요 고객"):
        return True
    c = D["cust"]
    if not c or not c[0]:
        doc.para("10-K에서 고객 숫자가 든 문장을 찾지 못했습니다.")
        return True
    for x in c[0]:
        doc.para("· " + x)
    doc.para(f"출처: SEC 10-K 원문 {c[1] or ''}", color=a4.GREY)
    return True


def s_call(doc, D):
    e = D["earn"]
    doc.section("최근 실적 발표 요점" + (f" ({e['날짜']} 발표)" if e else ""))
    if note(doc, D, "최근 실적 발표 요점"):
        return True
    if not e:
        doc.para("SEC에서 최근 실적 발표(8-K item 2.02)를 찾지 못했습니다.")
        return True
    doc.para(e["제목"])
    if e["부제"]:
        doc.para(e["부제"])
    for x in e["요점"]:
        doc.para("· " + x)
    for x in e["말"]:
        doc.para(x[:600])
    doc.para(f"출처: SEC 8-K 실적 발표 첨부(EX-99.1) 원문 {e['주소'] or ''}", color=a4.GREY)
    return True


def s_ahead(doc, D):
    if not D["notes"].get("앞으로 볼 것"):
        return False
    doc.section("앞으로 볼 것")
    return note(doc, D, "앞으로 볼 것")


def s_history(doc, D):
    doc.section("회사 역사")
    if note(doc, D, "회사 역사"):
        return True
    doc.para("회사 홈페이지 → SEC 10-K → 위키백과 순, 원문", color=a4.GREY)
    hl, hurl = D["home"]
    got = False
    if hl:
        for s in hl[:14]:
            doc.para(s)
        doc.para(f"출처: 회사 홈페이지 {hurl}", color=a4.GREY)
        got = True
    tk = D["tenk"]
    if tk and tk[1]:
        for s in tk[1][:6]:
            doc.para(s)
        doc.para(f"출처: SEC 10-K '사업'(Item 1) {tk[2] or ''}", color=a4.GREY)
        got = True
    w = D["wiki"]
    if w and w["역사"]:
        for s in [x for x in w["역사"].split("\n") if x.strip()][:8]:
            doc.para(s[:900])
        doc.para(f"출처: 위키백과 '{w['제목']}' {w['링크']}", color=a4.GREY)
        got = True
    if not got:
        doc.para("회사 홈페이지·10-K·위키백과에서 역사 글을 찾지 못했습니다.")
    return True


def s_etf_rel(doc, D):
    c = D["P"][D["t"]].dropna()
    doc.section("비교 지수 대비 수익률 (%)")
    rows = []
    for b in ("SPYM", "^NDX", "^KS11"):
        if b not in D["P"]:
            continue
        bb = D["P"][b].dropna()
        r = [b]
        for n in (63, 126, 252):
            if len(c) > n:
                r.append(R.fmt(((c.iloc[-1] / c.iloc[-1 - n]) - (bb.asof(c.index[-1]) / bb.asof(c.index[-1 - n]))) * 100, 1, True))
            else:
                r.append("–")
        rows.append(r)
    doc.table(["비교", "3달 %포인트", "6달 %포인트", "12달 %포인트"], rows, [1.5, 1.6, 1.6, 2.57])
    return True


def s_etf_flow(doc, D):
    E = D["E"]
    doc.section("좌수 변화 (자금 흐름, 드라이브 가격10년_ETF좌수일별)")
    if E is None:
        doc.para("좌수 자료가 드라이브에 없습니다.")
        return True
    code = D["t"].split(".")[0]
    x = E[E["코드"].astype(str).str.upper() == code.upper()]
    if x.empty:
        doc.para("이 ETF 좌수 자료가 드라이브에 없습니다.")
        return True
    col = [c for c in x.columns if "좌수" in c]
    d = x.set_index(pd.to_datetime(x["날짜"].astype(str)))[col[0]].astype(float).sort_index().iloc[-250:]
    ax = doc.axes(2.0)
    ax.plot(d.index, d.values, color=a4.INK, lw=1.2)
    return True


def s_etf_div(doc, D):
    doc.section("배당 (드라이브 가격10년_배당, 최근 1년)")
    DIV = D["DIV"]
    x = DIV[DIV["ticker"] == D["t"]].tail(8) if DIV is not None else pd.DataFrame()
    if x.empty:
        doc.para("최근 배당 기록이 없습니다.")
        return True
    doc.table(["날짜", "주당 배당"], [[r["날짜"], R.fmt(r["주당배당"], 4)] for _, r in x.iloc[::-1].iterrows()], [2.0, 5.27])
    return True


SECTIONS = {
    "한눈에 보기": ("한눈에 보기 (드라이브 자료·야후, 코드 계산)", s_glance), "어떤 회사인가": ("어떤 회사인가", s_about),
    "어떤 ETF인가": ("어떤 ETF인가", s_about), "주요 고객": (None, s_customers), "최근 실적 발표 요점": (None, s_call),
    "앞으로 볼 것": (None, s_ahead), "최근 1년 주가": (None, s_price),
    "최근 5년 매출과 영업이익률": (None, s_fin), "영업이익률 변화": (None, s_opm), "최근 분기표": (None, s_qtable),
    "밸류센터 값": (None, s_value), "차트센터 값": (None, s_chart), "수급분석센터 값": (None, s_flow),
    "최근 2달 목표 주가": (None, s_targets), "최근 2달 기사": (None, s_news), 
    "회사 역사": (None, s_history), "비교 지수 대비 수익률": (None, s_etf_rel), "좌수 변화(자금 흐름)": (None, s_etf_flow),
    "배당": (None, s_etf_div),
}


def make(q, out):
    D = load(q)
    t, row = D["t"], D["row"]
    kind = "ETF" if D["etf"] else "기업"
    c = D["P"][t].dropna()
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f"{pd.Timestamp.now(tz='Asia/Seoul'):%Y-%m-%d}_{t}_{kind}보고서.pdf")
    title = f"{row['정식 종목명']} ({t}) {kind} 보고서"
    sub = f"종가 {c.index[-1]:%Y-%m-%d} 기준 · 만든 날 {pd.Timestamp.now(tz='Asia/Seoul'):%Y-%m-%d %H:%M} · {row.get('층 이름', '')}"
    foot = ("형식: analysis/report/company/format.yml. 숫자·그래프: report.py가 드라이브 자료로 계산. "
            "글: notes/{티커}.md(사람 조사, 줄마다 출처)가 있으면 그것, 없으면 sources.py가 야후·SEC·위키백과·기사에서 받은 원문. AI 해석 없음.")
    doc = Doc(path, title, sub, foot)
    no = 0
    for pi, page in enumerate(FMT[kind]):
        if pi:
            doc.new()
        for name in page[1:]:
            head, fn = SECTIONS[name]
            if head:
                no += 1
                doc.section(f"{no}. {head}")
                fn(doc, D)
                continue
            # 함수가 스스로 칸 머리를 씀 → 번호를 붙이려고 section을 잠시 바꿈
            orig = doc.section

            def numbered(s, _o=orig):
                nonlocal no
                no += 1
                _o(f"{no}. {s}")
            doc.section = numbered
            try:
                fn(doc, D)
            except Exception as e:  # noqa: BLE001
                doc.para(f"({name} 계산 실패: {e})")
            doc.section = orig
    doc.end()
    print(path)
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("name", help="유니버스 종목 이름·티커·코드")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    make(a.name, a.out)
