"""기업·ETF 보고서 (A4 PDF). 이름이나 티커만 넣으면 자동.

- 쪽 순서·기간: format.yml. 이 파일은 그 순서대로 칸을 그리기만 한다.
- 숫자는 모두 그래프로, 모든 지표에 비교 기준(빅테크 7개·같은 업종 묶음·미국 유니버스 안 순위)을 붙인다.
- 글: notes/{티커}.md(사람 조사, 줄마다 출처)의 같은 이름 칸이 있으면 그것, 없으면 sources.py가 받은 원문.
- AI 해석 없음. 매수·매도 권고 같은 덧말 없음. 보고서 글에 지시한 사람·내부 파일 이름을 쓰지 않는다.

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/report/company/report.py SNOW --out out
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
BIG7 = FMT.get("빅테크", ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA"])
UP, DOWN = "#e0313b", "#1f5fd6"          # 오름 빨강, 내림 파랑
GREY2, LIGHT = "#9ca3af", "#e5e7eb"
BOTTOM = a4.H - 0.95                     # 이 아래로는 쓰지 않음(꼬리말 자리)
NO = 2                                   # 머리 띠 색
FS = 8                                   # 그래프 글자 크기


def opt(f):
    try:
        return f()
    except Exception as e:  # noqa: BLE001
        print(f"[실패] {e}", file=sys.stderr)
        return None


def wrap_width(s):
    ko = sum(1 for ch in s if "가" <= ch <= "힣")
    return 56 if ko > len(s) * 0.2 else 100


def style(ax):
    ax.tick_params(labelsize=FS, length=2)
    ax.grid(axis="y", color=LIGHT, lw=0.6)
    for k in ("top", "right"):
        ax.spines[k].set_visible(False)
    for k in ("left", "bottom"):
        ax.spines[k].set_color(GREY2)
    return ax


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
        plt.close(pg.fig)

    def need(self, h):
        if self.pg.y + h > BOTTOM:
            self.new()

    def section(self, s):
        self.need(1.2)
        self.pg.y += 0.05
        self.pg.section(s)

    def subhead(self, s):
        self.need(0.6)
        self.pg.y += 0.06
        self.pg.text(a4.M, self.pg.y, s, weight="bold")
        self.pg.y += 0.24

    def para(self, s, color=a4.INK, gap=0.19, indent=0.0, after=0.06):
        s = str(s).replace("$", r"\$")   # $는 수식 기호로 읽히므로 글자로
        lines = textwrap.wrap(s, wrap_width(s) - int(indent * 8)) or [""]
        for i, line in enumerate(lines):
            self.need(gap)
            self.pg.text(a4.M + indent + (0.16 if i and not indent else (0.16 if i else 0)), self.pg.y, line, color=color)
            self.pg.y += gap
        self.pg.y += after

    def bullet(self, s, color=a4.INK):
        s = str(s).replace("$", r"\$")
        lines = textwrap.wrap(s, wrap_width(s) - 3) or [""]
        for i, line in enumerate(lines):
            self.need(0.19)
            self.pg.text(a4.M + 0.12 + (0.14 if i else 0), self.pg.y, ("· " if not i else "") + line, color=color)
            self.pg.y += 0.19
        self.pg.y += 0.05

    def src(self, s):
        self.para(s, color=a4.GREY, gap=0.18, after=0.1)

    def table(self, head, rows, widths, styles=None, gap=0.2):
        k = 0
        while k < len(rows):
            room = int((BOTTOM - self.pg.y - 0.3) / gap)
            if room < 3:
                self.new()
                continue
            self.pg.table(head, rows[k:k + room], widths, gap=gap, styles=styles[k:k + room] if styles else None)
            k += room
        self.pg.y += 0.05

    def axes(self, h, left=0.75, right=0.55, top=0.08, below=0.42):
        """여백 있는 그래프 한 칸 (below = 아래 눈금·설명 자리)"""
        self.need(h + top + below)
        y = self.pg.y + top
        ax = self.pg.fig.add_axes([left / a4.W, 1 - (y + h) / a4.H, (a4.W - left - right) / a4.W, h / a4.H])
        self.pg.y = y + h + below
        return style(ax)

    def grid(self, h, n, m, left=0.75, right=0.45, hs=0.62, ws=0.85, top=0.28, below=0.5):
        """n줄 × m칸 그래프 (칸마다 제목 자리 top)"""
        self.need(h + 0.3)
        tw = a4.W - left - right
        cw = (tw - ws * (m - 1)) / m
        ch = (h - top * n - hs * (n - 1)) / n
        out = []
        for i in range(n):
            for j in range(m):
                x = left + j * (cw + ws)
                y = self.pg.y + top + i * (ch + top + hs)
                out.append(style(self.pg.fig.add_axes([x / a4.W, 1 - (y + ch) / a4.H, cw / a4.W, ch / a4.H])))
        self.pg.y += h + below
        return out

    def end(self):
        self.close()
        self.pdf.close()


def title(ax, s):
    ax.set_title(s, fontsize=a4.SIZE, loc="left", pad=6, color=a4.INK)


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
    if "영업현금흐름" in q:
        cf4, rev4 = q["영업현금흐름"].rolling(4).sum(), q["매출"].rolling(4).sum()
        q["영업현금흐름률"] = cf4 / rev4 * 100
        if "설비투자" in q:
            q["잉여현금흐름률"] = (cf4 - q["설비투자"].abs().rolling(4).sum()) / rev4 * 100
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
        elif cur and not line.startswith("# "):
            out[cur].append(line.rstrip())
    return {k: v for k, v in out.items()}


def us_stocks(row_layers):
    L = row_layers
    return [t for t in L.index if L.loc[t, "구분"] == "개별주" and not str(t).endswith((".KS", ".KQ")) and not str(t).startswith("^")]


def load(q):
    t, row = find(q)
    if t is None:
        raise SystemExit(f"'{q}': 유니버스에 없음")
    kr = t.endswith((".KS", ".KQ"))
    D = {"t": t, "row": row, "kr": kr, "P": DR.wide("가격10년_종가"), "Vol": DR.wide("가격10년_거래량")}
    D["H"], D["L"] = opt(lambda: DR.wide("가격10년_고가")), opt(lambda: DR.wide("가격10년_저가"))
    D["etf"] = str(row.get("구분", "")) != "개별주"
    D["layers"] = DR.layers()
    D["SEC"] = None if kr else opt(lambda: DR.long("가격10년_SEC재무"))
    D["DART"] = opt(lambda: DR.long("가격10년_DART재무")) if kr else None
    D["DIV"] = opt(lambda: DR.long("가격10년_배당"))
    D["I13"] = opt(lambda: DR.long("가격10년_13F", dtype={"cusip": str}))
    D["S"] = opt(lambda: DR.long("가격10년_공매도"))
    D["E"] = opt(lambda: DR.long("가격10년_ETF좌수일별", dtype={"코드": str}))
    D["F"] = opt(lambda: DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str})) if kr else None
    D["q"] = quarters(D["DART"] if kr else D["SEC"], t if kr else t.replace("-", "."))
    # 비교 무리: 미국 유니버스 개별주 전체·빅테크 7개·같은 업종 묶음
    D["us"] = [x for x in us_stocks(D["layers"]) if x in D["P"]]
    D["peer"] = [x for x in D["layers"].index if D["layers"].loc[x, "층"] == D["layers"].loc[t, "층"] and x != t
                 and D["layers"].loc[x, "구분"] == "개별주"] if t in D["layers"].index else []
    empty = pd.DataFrame(columns=["ticker", "공시일"])
    D["V"] = opt(lambda: VALUE.table(D["SEC"] if D["SEC"] is not None else empty, D["DART"] if D["DART"] is not None else empty,
                                     D["P"], sorted(set(D["us"] + [t])) if not kr else [t], D["DIV"]))
    D["Q"] = {x: quarters(D["SEC"], x.replace("-", ".")) for x in D["us"]} if D["SEC"] is not None and not kr else {}
    # 글 자료
    D["prof"] = opt(lambda: SRC.profile(t)) or {}
    D["notes"] = notes(t)
    name_en = D["prof"].get("longName") or D["prof"].get("shortName") or row.get("정식 종목명") or t
    ko = [x for x in D["notes"].get("회사", []) if x.startswith("한글 이름:")]
    D["name_ko"] = ko[0].split(":", 1)[1].strip() if ko else (row["정식 종목명"] if kr else None)
    D["news"] = opt(lambda: SRC.news(t, name_en, DAYS["기사_일"]))
    D["news_ko"] = opt(lambda: SRC.news_ko(D["name_ko"], DAYS["기사_일"])) if D["name_ko"] else None
    D["tgt"] = opt(lambda: SRC.targets(t, DAYS["기사_일"])) if not D["etf"] else None
    D["htgt"] = opt(lambda: SRC.headline_targets(D["news"])) if not D["etf"] and D["news"] is not None else None
    D["edates"] = opt(lambda: SRC.earnings_dates(t)) if not kr and not D["etf"] else None
    D["wiki"] = None if D["notes"].get("어떤 회사인가") else opt(lambda: SRC.wiki(name_en, row["정식 종목명"] if kr else None))
    D["earn"] = None if D["notes"].get("최근 실적 발표 요점") or kr or D["etf"] else opt(lambda: SRC.earnings(t))
    D["kpi"] = opt(lambda: SRC.kpi(t, 12)) if not kr and not D["etf"] else None
    return D


def note(doc, D, key):
    """notes 칸을 씀. '### '는 소제목, '- '는 점 줄, '|'는 표, '출처:'는 회색, 빈 줄은 문단 사이. 썼으면 True"""
    N = D["notes"].get(key)
    if not N:
        return False
    rows = []

    def flush():
        if rows:
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            n = max(len(c) for c in cells)
            cells = [c + [""] * (n - len(c)) for c in cells]
            w = [max(len(c[i]) for c in cells) + 4 for i in range(n)]
            doc.table(cells[0], cells[1:], [7.27 * x / sum(w) for x in w])
            rows.clear()
    for line in N:
        s = line.strip()
        if s.startswith("|"):
            rows.append(s)
            continue
        flush()
        if not s:
            doc.pg.y += 0.04
        elif s.startswith("### "):
            doc.subhead(s[4:])
        elif s.startswith("- "):
            doc.bullet(s[2:])
        elif s.startswith("출처:"):
            doc.src(s)
        else:
            doc.para(s)
    flush()
    return True


def rank_text(v, s, higher_good=True):
    """값 v가 무리 s 안에서 몇 번째인지 → '87개 중 12번째(높은 쪽부터)'"""
    s = pd.Series(s, dtype=float).dropna()
    if v is None or v != v or not len(s):
        return "–"
    k = int((s > v).sum() + 1) if higher_good else int((s < v).sum() + 1)
    return f"{len(s)}개 중 {k}번째"


def pct(v, s):
    s = pd.Series(s, dtype=float).dropna()
    if v is None or v != v or not len(s):
        return np.nan
    return float((s < v).mean() * 100 + (s == v).mean() * 50)


# ---------- 1. 한눈에 보기 ----------
def s_glance(doc, D):
    t, c = D["t"], D["P"][D["t"]].dropna()
    y1 = c[c.index > c.index[-1] - pd.Timedelta(days=DAYS["주가_일"])]
    cur = "원" if D["kr"] else "달러"
    q = D["q"]
    rows, sty = [], []

    def add(a, b, cc, dd, col=None):
        rows.append([a, b, cc, dd])
        sty.append([None, None, None, R.updown(col)])
    chg = (c.iloc[-1] / y1.iloc[0] - 1) * 100
    add(f"종가 ({c.index[-1]:%m-%d}, {cur})", R.fmt(c.iloc[-1], 0 if D["kr"] else 2), "1년 등락", R.fmt(chg, 1, True) + "%", chg)
    add("1년 최고 (날짜)", f"{R.fmt(y1.max(), 0 if D['kr'] else 2)} ({y1.idxmax():%m-%d})", "최고 대비",
        R.fmt((c.iloc[-1] / y1.max() - 1) * 100, 1, True) + "%", -1)
    shares = None
    if D["SEC"] is not None:
        x = D["SEC"][(D["SEC"]["ticker"] == t) & (D["SEC"]["항목"] == "주식수")].sort_values("분기말")
        shares = float(x["값"].iloc[-1]) if len(x) else None
    if shares:
        add("시가총액 (억 달러)", R.fmt(c.iloc[-1] * shares / 1e8, 0), "주식 수 (억 주)", R.fmt(shares / 1e8, 2))
    if len(q):
        z = q.iloc[-1]
        add(f"최근 분기 매출 ({q.index[-1]:%Y-%m}, 억 {cur})", R.fmt(z["매출"] / 1e8, 2), "1년 전 대비", R.fmt(z["매출 증가"], 1, True) + "%", z["매출 증가"])
        add("최근 분기 영업이익률 (회계 기준)", R.fmt(z["OPM"], 1) + "%", "1년 전 대비", R.fmt(z["OPM 변화"], 1, True) + "%포인트", z["OPM 변화"])
        if "잉여현금흐름률" in q and pd.notna(z.get("잉여현금흐름률")):
            add("잉여현금흐름률 (지난 4분기)", R.fmt(z["잉여현금흐름률"], 1) + "%", "영업현금흐름률", R.fmt(z.get("영업현금흐름률"), 1) + "%")
    p = D["prof"]
    if p.get("targetMeanPrice"):
        g = (p["targetMeanPrice"] / c.iloc[-1] - 1) * 100
        add(f"애널리스트 목표 주가 평균 ({R.fmt(p.get('numberOfAnalystOpinions'), 0)}명)", R.fmt(p["targetMeanPrice"], 2), "현재가 대비",
            R.fmt(g, 1, True) + "%", g)
    doc.table(["항목", "값", "항목", "값"], rows, [2.75, 1.55, 1.55, 1.42], styles=sty)


def s_price(doc, D):
    c = D["P"][D["t"]].dropna()
    y1 = c[c.index > c.index[-1] - pd.Timedelta(days=DAYS["주가_일"])]
    doc.section(f"최근 1년 주가 ({y1.index[0]:%Y-%m-%d} ~ {y1.index[-1]:%Y-%m-%d})")
    ax = doc.axes(max(min(BOTTOM - doc.pg.y - 1.0, 4.6), 2.4))
    ax.plot(y1.index, y1.values, color=a4.INK, lw=1.3, label="종가")
    for n, col, ls in ((50, GREY2, "-"), (200, GREY2, "--")):
        ma = c.rolling(n).mean().reindex(y1.index)
        ax.plot(ma.index, ma.values, color=col, lw=0.9, ls=ls, label=f"{n}일 이동평균")
    if "^NDX" in D["P"] and not D["kr"]:
        b = D["P"]["^NDX"].reindex(y1.index).ffill()
        ax.plot(b.index, b / b.iloc[0] * y1.iloc[0], color="#c4b5fd", lw=0.9, label="나스닥100 (같은 출발점)")
    ax.annotate(f"{c.iloc[-1]:,.2f}", (y1.index[-1], c.iloc[-1]), xytext=(4, 0), textcoords="offset points", fontsize=FS, va="center")
    ax.scatter([y1.idxmax()], [y1.max()], color=UP, s=16, zorder=3)
    ax.scatter([y1.idxmin()], [y1.min()], color=DOWN, s=16, zorder=3)
    ax.legend(fontsize=FS, frameon=False, loc="upper left", ncol=4)
    if D["edates"]:
        for d in D["edates"]:
            if d >= y1.index[0]:
                ax.axvline(d, color=LIGHT, lw=0.8, zorder=0)
        doc.src("세로 회색 줄 = 실적 발표일. 빨강 점 = 1년 최고, 파랑 점 = 1년 최저.")
    return True


# ---------- 2. 어떤 회사인가 ----------
def s_about(doc, D):
    if note(doc, D, "어떤 회사인가"):
        return
    p, w = D["prof"], D["wiki"]
    if w and w["언어"] == "ko" and w["소개"]:
        for s in w["소개"].split("\n")[:5]:
            doc.para(s)
        doc.src(f"출처: 위키백과 한국어 '{w['제목']}'")
    elif p.get("longBusinessSummary"):
        doc.para(p["longBusinessSummary"][:1500])
        doc.src("출처: 야후 파이낸스 회사 소개(원문)")


# ---------- 핵심 숫자 (회사가 실적 발표 때 내는 숫자) ----------
def _lab(k):
    return [f"{d:%y.%m}" for d in k.index]


def s_kpi(doc, D):
    k = D.get("kpi")
    if k is None or not len(k):
        return False
    doc.section(f"핵심 숫자 (지난 {len(k)}번 실적 발표, 회사 발표 자료)")
    x = np.arange(len(k))
    lab = _lab(k)
    axs = doc.grid(5.5, 3, 2)
    a1, a2, a3, a4_, a5, a6 = axs

    def lastv(c, f="{:,.0f}"):
        v = k[c].dropna() if c in k else pd.Series(dtype=float)
        return f.format(v.iloc[-1]) if len(v) else "–"

    if "제품 매출" in k:
        v = k["제품 매출"] / 1e8
        title(a1, f"분기 제품 매출 (억 달러)  최근 {v.dropna().iloc[-1]:,.1f}, 막대 위 = 1년 전 대비 증가율")
        a1.bar(x, v, color=GREY2, width=0.65)
        a1.bar(x[-1:], v.iloc[-1:], color=a4.INK, width=0.65)
        for i, (vv, g) in enumerate(zip(v, k.get("제품 매출 증가율", pd.Series(index=k.index, dtype=float)))):
            if g == g:
                a1.text(i, vv, f"{g:.0f}", ha="center", va="bottom", fontsize=6.3, color=UP)
    if "순매출 유지율" in k:
        v = k["순매출 유지율"]
        title(a2, f"순매출 유지율 (%)  최근 {lastv('순매출 유지율')}  · 100 넘으면 기존 고객이 더 씀")
        a2.plot(x, v, color=a4.INK, lw=1.4, marker="o", ms=3)
        for i, vv in enumerate(v):
            if vv == vv:
                a2.text(i, vv + 0.3, f"{vv:.0f}", ha="center", va="bottom", fontsize=6.3)
        a2.set_ylim(v.min() - 3, v.max() + 3)
    if "100만 달러 고객" in k:
        v = k["100만 달러 고객"]
        title(a3, f"한 해 100만 달러 넘게 쓰는 고객 (곳)  최근 {lastv('100만 달러 고객')}")
        a3.bar(x, v, color=GREY2, width=0.65)
        a3.bar(x[-1:], v.iloc[-1:], color=a4.INK, width=0.65)
        for i, vv in enumerate(v):
            if vv == vv:
                a3.text(i, vv, f"{vv:.0f}", ha="center", va="bottom", fontsize=6.3)
    if "남은 계약 금액 증가율" in k:
        title(a4_, "증가율 비교 (1년 전 대비 %)  남은 계약 금액 vs 제품 매출")
        a4_.plot(x, k["남은 계약 금액 증가율"], color=UP, lw=1.4, marker="o", ms=3, label="남은 계약 금액 (미래 매출 약정)")
        a4_.plot(x, k["제품 매출 증가율"], color=a4.INK, lw=1.4, marker="s", ms=3, label="제품 매출")
        a4_.legend(fontsize=FS, frameon=False, loc="upper right")
    if "제품 총이익률" in k:
        v = k["제품 총이익률"]
        title(a5, f"제품 총이익률 (%, 주식 보상 뺀 회사 기준)  최근 {lastv('제품 총이익률')}")
        a5.plot(x, v, color=a4.INK, lw=1.4, marker="o", ms=3)
        a5.axhline(80, color=GREY2, lw=0.8, ls="--")
        a5.text(x[0], 80.15, "일반 소프트웨어 회사 80%", fontsize=6.3, color=a4.GREY)
        a5.set_ylim(min(v.min(), 80) - 2, max(v.max(), 80) + 1.5)
    if "주식 보상 비율" in k:
        v = k["주식 보상 비율"]
        title(a6, f"직원 주식 보상 ÷ 매출 (%)  최근 {lastv('주식 보상 비율', '{:.1f}')}")
        a6.bar(x, v, color=[a4.INK if i == len(v) - 1 else GREY2 for i in range(len(v))], width=0.65)
        for i, vv in enumerate(v):
            if vv == vv:
                a6.text(i, vv, f"{vv:.0f}", ha="center", va="bottom", fontsize=6.3)
    for ax in axs:
        ax.set_xticks(x[::2], lab[::2])
    doc.src("가로축 = 실적 발표 달. 출처: 회사 실적 발표문(SEC 8-K 항목 2.02의 첨부 99.1)에서 코드가 숫자를 뽑음. "
            "주식 보상 ÷ 매출은 현금흐름표의 그 분기 주식 보상 ÷ 그 분기 전체 매출.")
    return True


def _guide(doc, D):
    """회사 전망(앞 분기 발표) 대비 실제 제품 매출"""
    k = D.get("kpi")
    if k is None or "다음 분기 전망 위" not in k or "제품 매출" not in k:
        return
    hi, lo = k["다음 분기 전망 위"].shift(1), k["다음 분기 전망 아래"].shift(1)
    act = k["제품 매출"]
    r = ((act / hi - 1) * 100).dropna()
    if not len(r):
        return
    doc.subhead(f"회사 전망 위쪽 끝보다 실제 제품 매출이 얼마나 많았나 (%, 지난 {len(r)}번)")
    ax = doc.axes(1.5)
    x = np.arange(len(r))
    ax.bar(x, r, color=[UP if v > 0 else DOWN for v in r], width=0.6)
    for i, v in zip(x, r):
        ax.text(i, v + (0.05 if v > 0 else -0.05), f"{v:+.1f}", fontsize=6.5, ha="center", va="bottom" if v > 0 else "top")
    ax.axhline(0, color=a4.INK, lw=0.6)
    ax.set_xticks(x, _lab(r), fontsize=6.5)
    nxt = k[["다음 분기 전망 아래", "다음 분기 전망 위"]].dropna()
    tail = ""
    if len(nxt):
        a, b = nxt.iloc[-1] / 1e8
        need = b * (1 + r.mean() / 100)
        tail = f" 이번 분기 회사 전망은 {a:,.2f}~{b:,.2f}억 달러이고, 지난 평균만큼 넘으면 {need:,.2f}억 달러."
    doc.src(f"평균 {r.mean():+.1f}%, 가장 작게 넘은 때 {r.min():+.1f}%. 실제 = 다음 실적 발표의 제품 매출(억 단위 반올림)." + tail)


# ---------- 3. 실적 ----------
def s_fin(doc, D):
    q = D["q"]
    w = q.iloc[-DAYS["실적_분기"]:] if len(q) else q
    doc.section(f"실적 (최근 {len(w)}개 분기, {'DART' if D['kr'] else 'SEC'} 공시, 회계 기준)")
    if not len(w):
        doc.para("분기 재무 자료가 없습니다.")
        return True
    cur = "원" if D["kr"] else "달러"
    x = np.arange(len(w))
    lab = [f"{d:%y.%m}" for d in w.index]
    a1, a2, a3, a4_ = doc.grid(4.5, 2, 2)
    title(a1, f"분기 매출 (억 {cur})  최근 {w['매출'].iloc[-1] / 1e8:,.1f}")
    a1.bar(x, w["매출"] / 1e8, color=GREY2, width=0.7)
    a1.bar(x[-1:], w["매출"].iloc[-1:] / 1e8, color=a4.INK, width=0.7)
    g = w["매출 증가"]
    title(a2, f"매출 증가율 (1년 전 대비 %)  최근 {g.iloc[-1]:+.1f}%")
    a2.plot(x, g, color=a4.INK, lw=1.4, marker="o", ms=2.5)
    o = w["OPM"]
    title(a3, f"영업이익률 (%)  최근 {o.iloc[-1]:+.1f}%")
    a3.bar(x, o, color=[UP if v > 0 else DOWN for v in o], width=0.7)
    a3.axhline(0, color=a4.INK, lw=0.6)
    if "잉여현금흐름률" in w:
        title(a4_, f"현금흐름률 (지난 4분기 합 ÷ 매출 %)  잉여 {w['잉여현금흐름률'].iloc[-1]:+.1f}%")
        a4_.plot(x, w["영업현금흐름률"], color=GREY2, lw=1.2, label="영업현금흐름")
        a4_.plot(x, w["잉여현금흐름률"], color=a4.INK, lw=1.4, label="잉여현금흐름")
        a4_.axhline(0, color=a4.INK, lw=0.6)
        a4_.legend(fontsize=FS, frameon=False, loc="upper left")
    for ax in (a1, a2, a3, a4_):
        ax.set_xticks(x[::4], lab[::4])
    if not D["kr"]:
        _scatter(doc, D)
    return True


def _scatter(doc, D):
    """미국 유니버스 개별주: 매출 증가율 × 영업이익률, 매출 증가율 × 잉여현금흐름률(40% 법칙 선)"""
    t = D["t"]
    V = D["V"]
    if V is None or t not in V.index:
        return
    fcf = pd.Series({k: (q["잉여현금흐름률"].iloc[-1] if len(q) and "잉여현금흐름률" in q else np.nan) for k, q in D["Q"].items()})
    fcf[t] = D["q"]["잉여현금흐름률"].iloc[-1] if "잉여현금흐름률" in D["q"] else np.nan
    X = pd.DataFrame({"g": pd.to_numeric(V["V03"], errors="coerce"), "o": pd.to_numeric(V["V04"], errors="coerce")})
    X["f"] = fcf.reindex(X.index)
    X = X[(X["g"].abs() < 150)]
    doc.subhead(f"미국 유니버스 개별주 {X['g'].notna().sum()}개와 비교 (지난 4분기 합, 빨강 = {t}, 검정 = 빅테크 7개, 회색 = 같은 업종 묶음)")
    b1, b2 = doc.grid(2.9, 1, 2, top=0.26, below=0.62)
    for ax, ycol, nm in ((b1, "o", "영업이익률 %"), (b2, "f", "잉여현금흐름률 %")):
        Y = X[["g", ycol]].dropna()
        Y = Y[Y[ycol].abs() < 120]
        ax.scatter(Y["g"], Y[ycol], s=9, color=LIGHT, edgecolor=GREY2, lw=0.4, zorder=1)
        for k in Y.index:
            if k == t:
                continue
            if k in BIG7 or k in D["peer"]:
                big = k in BIG7
                ax.scatter(Y.loc[k, "g"], Y.loc[k, ycol], s=14, color=a4.INK if big else GREY2, zorder=2)
                ax.annotate(k, (Y.loc[k, "g"], Y.loc[k, ycol]), xytext=(3, 2), textcoords="offset points",
                            fontsize=6.5, color=a4.INK if big else a4.GREY)
        if t in Y.index:
            ax.scatter(Y.loc[t, "g"], Y.loc[t, ycol], s=46, color=UP, zorder=3)
            ax.annotate(t, (Y.loc[t, "g"], Y.loc[t, ycol]), xytext=(4, 4), textcoords="offset points", fontsize=FS, color=UP, weight="bold")
        ax.axhline(0, color=a4.INK, lw=0.5)
        ax.set_xlabel("매출 증가율 %", fontsize=FS)
        ax.set_ylabel(nm, fontsize=FS)
        if ycol == "f":
            xx = np.linspace(Y["g"].min(), Y["g"].max(), 10)
            ax.plot(xx, 40 - xx, color=UP, lw=0.7, ls="--")
            ax.annotate("40% 법칙 선 (증가율 + 현금흐름률 = 40)", (xx[1], 40 - xx[1]), fontsize=6.5, color=UP)
    if t in X.index:
        r = X.loc[t]
        doc.src(f"{t}: 매출 증가율 {R.fmt(r['g'], 1)}% ({rank_text(r['g'], X['g'])}), 영업이익률 {R.fmt(r['o'], 1)}% "
                f"({rank_text(r['o'], X['o'])}), 잉여현금흐름률 {R.fmt(r['f'], 1)}% ({rank_text(r['f'], X['f'])}). "
                f"증가율 + 잉여현금흐름률 = {R.fmt(r['g'] + r['f'], 1)} (40% 법칙: 40 넘으면 성장과 현금을 함께 내는 소프트웨어 회사, Brad Feld 2015).")


def s_call(doc, D):
    if D["notes"].get("최근 실적 발표 요점"):
        doc.section("최근 실적 발표 요점")
        return note(doc, D, "최근 실적 발표 요점")
    e = D["earn"]
    if not e:
        return False
    doc.section(f"최근 실적 발표 요점 ({e['날짜']} 발표, 원문)")
    for x in e["요점"][:10]:
        doc.bullet(x)
    doc.src("출처: SEC 8-K 실적 발표 첨부(EX-99.1)")
    return True


# ---------- 4. 밸류 ----------
LOWER_GOOD = {"V01", "V05", "V07"}


def s_value(doc, D):
    t = D["t"]
    doc.section("밸류 (지난 4개 분기 합 기준, 미국 유니버스 개별주 안 위치)")
    V = D["V"]
    if V is None or t not in V.index:
        doc.para("밸류 계산 자료가 없습니다.")
        return True
    rules = [x for x in VALUE.RULES if x[0] not in ("V06", "V12", "V13")]
    big = [b for b in BIG7 if b in V.index]
    names, ps, rows, sty = [], [], [], []
    for no, nm, rule, _src in rules:
        col = pd.to_numeric(V[no], errors="coerce")
        v = col.get(t)
        why = V.loc[t].get(f"{no} 빈칸 이유") if f"{no} 빈칸 이유" in V else None
        p = pct(v, col.drop(t, errors="ignore"))
        if no in LOWER_GOOD and p == p:
            p = 100 - p
        names.append(f"{no} {nm}")
        ps.append(p)
        rows.append([f"{no} {nm}", (why if (v is None or v != v) and isinstance(why, str) else R.fmt(v, 2)),
                     R.fmt(col.reindex(big).median(), 2), R.fmt(col.median(), 2), rank_text(v, col, no not in LOWER_GOOD)])
        sty.append([None, {"weight": "bold"}, None, None, None])
    ax = doc.axes(0.26 * len(names), left=2.3, right=0.6, below=0.75)
    yy = np.arange(len(names))[::-1]
    for y, p in zip(yy, ps):
        ax.barh(y, 100, color=LIGHT, height=0.55)
        if p == p:
            ax.barh(y, p, color=UP if p >= 50 else DOWN, height=0.55)
            ax.text(p + 1, y, f"{p:.0f}", fontsize=FS, va="center")
    ax.axvline(50, color=a4.INK, lw=0.6, ls=":")
    ax.set_yticks(yy, names, fontsize=FS)
    ax.set_xlim(0, 105)
    ax.grid(False)
    ax.set_xlabel("유니버스 안 위치 (100 = 가장 좋은 쪽: PBR·부채비율·EV/EBITDA는 낮을수록, 나머지는 높을수록)", fontsize=FS)
    doc.table(["지표", t, "빅테크 7개 중앙값", "유니버스 중앙값", "순위 (좋은 쪽부터)"], rows, [2.45, 1.25, 1.25, 1.15, 1.17], styles=sty)
    doc.src("빅테크 7개 = " + "·".join(BIG7) + ". 유니버스 = 우리 미국 유니버스 개별주. 계산: 분기 SEC 공시, 지난 4개 분기 합.")
    return True


# ---------- 5. 차트 ----------
def s_chart(doc, D):
    t = D["t"]
    c = D["P"][t].dropna()
    h = D["H"][t].reindex(c.index) if D["H"] is not None and t in D["H"] else c
    lo = D["L"][t].reindex(c.index) if D["L"] is not None and t in D["L"] else c
    n = DAYS.get("차트_일", 130)
    doc.section(f"차트 (최근 {n}거래일, 표준 기준선 표시)")
    m, s = c.rolling(20).mean(), c.rolling(20).std()
    r = CHART.rsi(c)
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    sig = macd.ewm(span=9, adjust=False).mean()
    kk = ((c - lo.rolling(14).min()) / (h.rolling(14).max() - lo.rolling(14).min()) * 100).rolling(3).mean()
    dd = kk.rolling(3).mean()
    w = c.index[-n:]
    a1, a2, a3, a4_ = doc.grid(6.4, 4, 1, hs=0.32, top=0.26, below=0.55)
    bpos = ((c - (m - 2 * s)) / (4 * s)).iloc[-1]
    title(a1, f"볼린저 밴드 (20일, 2표준편차)  지금 띠 안 위치 {bpos:.2f} (0 = 아래 띠, 1 = 위 띠)  — {_read('C03', bpos)}")
    a1.fill_between(w, (m - 2 * s).loc[w], (m + 2 * s).loc[w], color=LIGHT)
    a1.plot(w, m.loc[w], color=GREY2, lw=0.9)
    a1.plot(w, c.loc[w], color=a4.INK, lw=1.2)
    title(a2, f"RSI (14일)  지금 {r.iloc[-1]:.1f}  — {_read('C01', r.iloc[-1])}")
    a2.plot(w, r.loc[w], color=a4.INK, lw=1.1)
    for v, col in ((70, UP), (30, DOWN)):
        a2.axhline(v, color=col, lw=0.7, ls="--")
    a2.set_ylim(0, 100)
    title(a3, f"MACD (12·26·9일)  MACD선 − 신호선 {macd.iloc[-1] - sig.iloc[-1]:+.2f}  — {_read('C02', macd.iloc[-1] - sig.iloc[-1])}")
    hist = (macd - sig).loc[w]
    a3.bar(w, hist, color=[UP if v > 0 else DOWN for v in hist], width=1.0)
    a3.plot(w, macd.loc[w], color=a4.INK, lw=1.0, label="MACD선")
    a3.plot(w, sig.loc[w], color=GREY2, lw=1.0, label="신호선")
    a3.legend(fontsize=FS, frameon=False, loc="upper left", ncol=2)
    title(a4_, f"스토캐스틱 (14·3일)  지금 {kk.iloc[-1]:.1f}  — {_read('C04', kk.iloc[-1])}")
    a4_.plot(w, kk.loc[w], color=a4.INK, lw=1.1, label="%K")
    a4_.plot(w, dd.loc[w], color=GREY2, lw=1.0, label="%D")
    for v, col in ((80, UP), (20, DOWN)):
        a4_.axhline(v, color=col, lw=0.7, ls="--")
    a4_.set_ylim(0, 100)
    a4_.legend(fontsize=FS, frameon=False, loc="upper left", ncol=2)
    # 나머지 추세 지표: 값과 미국 유니버스 안 위치
    P = D["P"]
    C = opt(lambda: CHART.table(P, D["H"], D["L"], D["Vol"], D["us"] + [t], D["layers"]))
    if C is not None and t in C.index:
        rows = []
        for no, nm, rule, _ in CHART.RULES:
            if no in ("C01", "C02", "C03", "C04"):
                continue
            col = pd.to_numeric(C.get(no), errors="coerce") if no in C else pd.Series(dtype=float)
            v = col.get(t)
            extra = f" / {int(C.loc[t, 'C12 수'])}개" if no == "C12" and "C12 수" in C else ""
            rows.append([f"{no} {nm}", R.fmt(v, 1) + extra, rule[:40], rank_text(v, col, no != "C12") if no != "C12" else "–"])
        doc.table(["지표", "값", "표준 기준", "미국 유니버스 순위 (강한 쪽부터)"], rows, [2.3, 0.95, 2.6, 1.42])
    return True


def _read(no, x):
    if x != x:
        return "–"
    return {"C01": "30 이하 과매도" if x <= 30 else ("70 이상 과매수" if x >= 70 else "30~70 사이 (과매도·과매수 아님)"),
            "C02": "MACD선이 신호선 위 (오름 쪽)" if x > 0 else "MACD선이 신호선 아래 (내림 쪽)",
            "C03": "아래 띠 밖 (과매도)" if x < 0 else ("위 띠 밖 (과매수)" if x > 1 else "띠 안"),
            "C04": "20 이하 과매도" if x <= 20 else ("80 이상 과매수" if x >= 80 else "20~80 사이")}.get(no, "")


# ---------- 6. 수급 ----------
def _shares(D, t, day=None):
    S = D["SEC"]
    if S is None:
        return None
    x = S[(S["ticker"] == t.replace("-", ".")) & (S["항목"] == "주식수")].sort_values("분기말")
    if day is not None:
        x = x[pd.to_datetime(x["분기말"]) <= pd.Timestamp(day) + pd.Timedelta(days=60)]
    return float(x["값"].iloc[-1]) if len(x) else None


def s_flow(doc, D):
    t = D["t"]
    if D["kr"]:
        doc.section("수급")
        F = FLOW_KR.table(D["F"], D["P"], D["Vol"], D["E"], [t]) if D["F"] is not None else pd.DataFrame()
        rows = [[f"{no} {nm}", R.fmt((F.loc[t] if t in F.index else {}).get(no), 2), rule[:44]] for no, nm, rule, _ in FLOW_KR.RULES]
        doc.table(["지표", "값", "기준"], rows, [2.6, 1.0, 3.67])
        return True
    doc.section("수급 (공매도: FINRA 2주마다, 기관 보유: SEC 13F 분기마다)")
    S = D["S"].copy() if D["S"] is not None else None
    if S is not None:
        S["결제일"] = pd.to_datetime(S["결제일"])
        S = S[S["결제일"] > S["결제일"].max() - pd.Timedelta(days=365)]
        last = S.sort_values("결제일").groupby("ticker").tail(1).set_index("ticker")
        sh = {k: _shares(D, k) for k in set(D["us"] + [t])}
        last["잔고 비율"] = [last.loc[k, "공매도주식"] / sh[k] * 100 if sh.get(k) else np.nan for k in last.index]
        last = last[last.index.isin(D["us"] + [t])]
    I = D["I13"]
    a1, a2, a3, a4_ = doc.grid(4.7, 2, 2)
    if S is not None and t in last.index:
        x = S[S["ticker"] == t].set_index("결제일").sort_index()
        bigm = S[S["ticker"].isin(BIG7)].groupby("결제일")["커버일수"].median()
        allm = S[S["ticker"].isin(D["us"])].groupby("결제일")["커버일수"].median()
        v = last.loc[t, "커버일수"]
        title(a1, f"공매도 커버일수 (일)  {t} {v:.2f} · 빅테크 중앙 {last.reindex(BIG7)['커버일수'].median():.2f}")
        a1.plot(x.index, x["커버일수"], color=UP, lw=1.4, label=t)
        a1.plot(bigm.index, bigm, color=a4.INK, lw=1.0, label="빅테크 7개 중앙값")
        a1.plot(allm.index, allm, color=GREY2, lw=1.0, ls="--", label="유니버스 중앙값")
        a1.legend(fontsize=FS - 1, frameon=False, loc="upper left")
        # 공매도 잔고 비율 막대: 이 회사 + 빅테크 + 같은 업종
        grp = [k for k in [t] + BIG7 + [p for p in D["peer"] if p not in BIG7] if k in last.index][:14]
        vals = last.loc[grp, "잔고 비율"]
        title(a2, f"공매도 잔고 ÷ 발행 주식 (%)  {t} {vals.get(t, np.nan):.2f}%")
        a2.bar(range(len(grp)), vals, color=[UP if k == t else (a4.INK if k in BIG7 else GREY2) for k in grp])
        a2.axhline(last["잔고 비율"].median(), color=GREY2, lw=0.8, ls="--")
        a2.set_xticks(range(len(grp)), grp, rotation=60, fontsize=6.5)
        cov_rank = rank_text(v, last["커버일수"])
        sr_rank = rank_text(vals.get(t), last["잔고 비율"])
    else:
        cov_rank = sr_rank = "–"
    inst_txt = ""
    if I is not None:
        I = I[I["분기말"].astype(str).str[5:].isin(["03-31", "06-30", "09-30", "12-31"])].copy()
        I["분기말"] = pd.to_datetime(I["분기말"])
        I = I[I["분기말"] >= I["분기말"].max() - pd.Timedelta(days=3 * 365)]
        med = I.groupby("분기말")["기관수"].median()
        I = I[I["분기말"].isin(med[med >= med.max() * 0.5].index)]       # 수집이 덜 된 분기(기관 수가 크게 적음)는 뺌
        I["비율"] = [r["보유주식"] / s * 100 if (s := _shares(D, r["ticker"], r["분기말"])) else np.nan for _, r in I.iterrows()]
        I = I[I["비율"] < 130]
        x = I[I["ticker"] == t].set_index("분기말").sort_index()
        bigm = I[I["ticker"].isin(BIG7)].groupby("분기말")["비율"].median()
        allm = I[I["ticker"].isin(D["us"])].groupby("분기말")["비율"].median()
        if len(x):
            title(a3, f"기관 보유 비율 (13F 보유 ÷ 발행 주식 %)  {t} {x['비율'].iloc[-1]:.1f}%")
            a3.plot(x.index, x["비율"], color=UP, lw=1.4, marker="o", ms=3, label=t)
            a3.plot(bigm.index, bigm, color=a4.INK, lw=1.0, marker="o", ms=2, label="빅테크 7개 중앙값")
            a3.plot(allm.index, allm, color=GREY2, lw=1.0, ls="--", label="유니버스 중앙값")
            a3.legend(fontsize=FS - 1, frameon=False, loc="upper left")
            title(a4_, f"13F 신고 기관 수 (곳)  {int(x['기관수'].iloc[-1]):,}곳")
            a4_.bar(x.index, x["기관수"], width=50, color=[GREY2] * (len(x) - 1) + [a4.INK])
            for d0, v0 in x["기관수"].items():
                a4_.text(d0, v0, f"{int(v0):,}", fontsize=6.5, ha="center", va="bottom")
            lq = I[I["분기말"] == x.index[-1]]
            ch = (x["보유주식"].iloc[-1] / x["보유주식"].iloc[-2] - 1) * 100 if len(x) > 1 else np.nan
            inst_txt = (f"기관 보유 비율 {x['비율'].iloc[-1]:.1f}% ({rank_text(x['비율'].iloc[-1], lq['비율'])}, 빅테크 중앙 "
                        f"{lq[lq['ticker'].isin(BIG7)]['비율'].median():.1f}%), 지난 분기 대비 보유 주식 {R.fmt(ch, 1, True)}%.")
        import matplotlib.dates as mdates
        for ax in (a3, a4_):
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%y.%m"))
            ax.tick_params(axis="x", labelsize=6.5)
    if S is not None and t in last.index:
        doc.src(f"공매도 커버일수 = 공매도 잔고 ÷ 하루 평균 거래량. 길수록 빌려 판 주식을 갚는 데 오래 걸림(Asquith·Pathak·Ritter 2005). "
                f"{t}: 커버일수 {cov_rank}(긴 쪽부터), 잔고 비율 {sr_rank}(높은 쪽부터), 공매도 주식 지난 결제일 대비 "
                f"{R.fmt((last.loc[t, '공매도주식'] / last.loc[t, '전기공매도주식'] - 1) * 100, 1, True)}%. " + inst_txt)
    return True


# ---------- 7. 목표 주가·기사 ----------
def _targets_table(D):
    rows = []
    u = D["tgt"]
    for _, r in (u if u is not None else pd.DataFrame()).iterrows():
        a, b = r.get("priorPriceTarget"), r.get("currentPriceTarget")
        rows.append({"날짜": r["날짜"], "회사": str(r.get("Firm", "")), "의견": str(r.get("ToGrade") or ""),
                     "이전": a if pd.notna(a) and a else None, "새 목표": b if pd.notna(b) and b else None})
    h = D["htgt"]
    for _, r in (h if h is not None else pd.DataFrame()).iterrows():
        rows.append({"날짜": r["날짜"], "회사": r["회사"], "의견": "", "이전": r["이전"] if pd.notna(r["이전"]) else None, "새 목표": r["새 목표"]})
    if not rows:
        return pd.DataFrame()
    T = pd.DataFrame(rows)
    T = T[T["새 목표"].notna() & (T["회사"].str.strip() != "")]
    T["k"] = T["회사"].str.lower().str.replace(r"[^a-z]", "", regex=True).str.replace(r"(group|securities|capital|markets)$", "", regex=True)
    T = T.assign(_o=T["이전"].isna()).sort_values(["날짜", "_o"], ascending=[False, True])
    return T.drop_duplicates("k").sort_values("새 목표")


def s_targets(doc, D):
    doc.section(f"월가 목표 주가 (최근 {DAYS['기사_일']}일, 증권사마다 가장 최근 것 하나)")
    T = _targets_table(D)
    c = D["P"][D["t"]].dropna().iloc[-1]
    if T.empty:
        doc.para("최근 2달 안에 목표 주가 기록이 없습니다.")
        return True
    ax = doc.axes(0.24 * len(T) + 0.3, left=1.9, right=0.7)
    yy = np.arange(len(T))
    for y, (_, r) in zip(yy, T.iterrows()):
        if r["이전"]:
            ax.plot([r["이전"], r["새 목표"]], [y, y], color=GREY2, lw=1.2)
            ax.scatter([r["이전"]], [y], s=14, color="white", edgecolor=GREY2, zorder=3)
        col = UP if r["이전"] and r["새 목표"] > r["이전"] else (DOWN if r["이전"] and r["새 목표"] < r["이전"] else a4.INK)
        ax.scatter([r["새 목표"]], [y], s=22, color=col, zorder=4)
        ax.text(r["새 목표"], y + 0.28, f"{r['새 목표']:,.0f}", fontsize=6.5, ha="center")
    ax.axvline(c, color=a4.INK, lw=1.0, ls="--")
    ax.text(c, len(T) - 0.4, f" 현재가 {c:,.2f}", fontsize=FS)
    ax.set_yticks(yy, [f"{r['날짜']:%m-%d} {r['회사'][:20]}" for _, r in T.iterrows()], fontsize=FS)
    ax.grid(axis="x", color=LIGHT, lw=0.6)
    ax.grid(axis="y", visible=False)
    ch = (T["새 목표"] - T["이전"]).dropna()
    p = D["prof"]
    doc.src(f"점 = 새 목표 주가(빨강 올림, 파랑 내림, 검정 처음 또는 그대로), 흰 점 = 이전 목표. {len(T)}곳 평균 {T['새 목표'].mean():,.0f}달러 "
            f"(현재가 대비 {(T['새 목표'].mean() / c - 1) * 100:+.1f}%), 이전 값이 있는 {len(ch)}곳 중 올림 {int((ch > 0).sum())}·내림 {int((ch < 0).sum())}. "
            f"야후 집계 전체 평균 {R.fmt(p.get('targetMeanPrice'), 2)}달러({R.fmt(p.get('numberOfAnalystOpinions'), 0)}명). 출처: 야후 파이낸스, 기사 제목.")
    return True


def s_news(doc, D):
    doc.section(f"최근 2달 한국어 기사 (구글 뉴스 한국판, {DAYS['기사_일']}일, 새것부터)")
    n = D["news_ko"]
    if n is None or n.empty:
        doc.para("최근 2달 안에 한국어 기사가 없습니다.")
        return True
    for _, r in n.head(DAYS.get("기사_줄", 12)).iterrows():
        doc.para(f"{r['날짜']:%m-%d}  {r['제목']}  ({r['언론사']})", after=0.03)
    return True


# ---------- 8. 앞으로 볼 것 ----------
def s_ahead(doc, D):
    doc.section("앞으로 볼 것")
    ed = D["edates"]
    c = D["P"][D["t"]].dropna()
    if ed:
        rows = []
        for d in ed:
            i = c.index.searchsorted(d, side="right")       # 장 마감 뒤 발표: 발표일 종가 → 다음 거래일 종가
            if 0 < i < len(c) and c.index[i - 1] <= d:
                rows.append((d, (c.iloc[i] / c.iloc[i - 1] - 1) * 100))
        if rows:
            r = pd.DataFrame(rows, columns=["날짜", "등락"]).set_index("날짜")["등락"]
            doc.subhead(f"지난 {len(r)}번 실적 발표 다음 날 주가 (발표일 종가 → 다음 거래일 종가, %)")
            ax = doc.axes(1.5)
            x = np.arange(len(r))
            ax.bar(x, r, color=[UP if v > 0 else DOWN for v in r], width=0.6)
            for i, v in zip(x, r):
                ax.text(i, v + (0.6 if v > 0 else -0.6), f"{v:+.1f}", fontsize=6.5, ha="center", va="bottom" if v > 0 else "top")
            ax.axhline(0, color=a4.INK, lw=0.6)
            ax.set_xticks(x, [f"{d:%y.%m}" for d in r.index], fontsize=6.5)
            doc.src(f"평균 {r.mean():+.1f}%, 크기(절대값) 평균 {r.abs().mean():.1f}%, 오른 날 {int((r > 0).sum())}번 / 내린 날 {int((r < 0).sum())}번. "
                    "실적 발표일 = SEC 8-K(항목 2.02) 제출일.")
    _guide(doc, D)
    note(doc, D, "앞으로 볼 것")
    return True


# ---------- ETF ----------
def s_etf_rel(doc, D):
    c = D["P"][D["t"]].dropna()
    doc.section("비교 지수 대비 수익률 (%포인트)")
    rows = []
    for b in ("SPYM", "^NDX", "^KS11"):
        if b not in D["P"]:
            continue
        bb = D["P"][b].dropna()
        r = [b]
        for n in (63, 126, 252):
            r.append(R.fmt(((c.iloc[-1] / c.iloc[-1 - n]) - (bb.asof(c.index[-1]) / bb.asof(c.index[-1 - n]))) * 100, 1, True) if len(c) > n else "–")
        rows.append(r)
    doc.table(["비교", "3달", "6달", "12달"], rows, [1.5, 1.6, 1.6, 2.57])
    return True


def s_etf_flow(doc, D):
    E = D["E"]
    doc.section("좌수 변화 (자금 흐름)")
    if E is None:
        doc.para("좌수 자료가 없습니다.")
        return True
    code = D["t"].split(".")[0]
    x = E[E["코드"].astype(str).str.upper() == code.upper()]
    if x.empty:
        doc.para("이 ETF 좌수 자료가 없습니다.")
        return True
    col = [c for c in x.columns if "좌수" in c]
    d = x.set_index(pd.to_datetime(x["날짜"].astype(str)))[col[0]].astype(float).sort_index().iloc[-250:]
    ax = doc.axes(2.0)
    ax.plot(d.index, d.values, color=a4.INK, lw=1.2)
    return True


def s_etf_div(doc, D):
    doc.section("배당 (최근 1년)")
    DIV = D["DIV"]
    x = DIV[DIV["ticker"] == D["t"]].tail(8) if DIV is not None else pd.DataFrame()
    if x.empty:
        doc.para("최근 배당 기록이 없습니다.")
        return True
    doc.table(["날짜", "주당 배당"], [[r["날짜"], R.fmt(r["주당배당"], 4)] for _, r in x.iloc[::-1].iterrows()], [2.0, 5.27])
    return True


SECTIONS = {
    "한눈에 보기": ("한눈에 보기", s_glance), "어떤 회사인가": ("어떤 회사인가", s_about), "어떤 ETF인가": ("어떤 ETF인가", s_about),
    "최근 1년 주가": (None, s_price), "핵심 숫자": (None, s_kpi), "실적": (None, s_fin), "최근 실적 발표 요점": (None, s_call),
    "밸류": (None, s_value), "차트": (None, s_chart), "수급": (None, s_flow),
    "월가 목표 주가": (None, s_targets), "한국어 기사": (None, s_news), "앞으로 볼 것": (None, s_ahead),
    "비교 지수 대비 수익률": (None, s_etf_rel), "좌수 변화(자금 흐름)": (None, s_etf_flow), "배당": (None, s_etf_div),
}


def make(q, out):
    D = load(q)
    t, row = D["t"], D["row"]
    kind = "ETF" if D["etf"] else "기업"
    c = D["P"][t].dropna()
    os.makedirs(out, exist_ok=True)
    now = pd.Timestamp.now(tz="Asia/Seoul")
    path = os.path.join(out, f"{now:%Y-%m-%d}_{t}_{kind}보고서.pdf")
    nm = f"{D['name_ko']} ({row['정식 종목명']}, {t})" if D["name_ko"] and D["name_ko"] != row["정식 종목명"] else f"{row['정식 종목명']} ({t})"
    title_ = f"{nm} {kind} 보고서"
    sub = f"종가 {c.index[-1]:%Y-%m-%d} 기준 · {now:%Y-%m-%d %H:%M} 작성 · {row.get('층 이름', '')}"
    foot = "숫자·그래프: SEC·FINRA·DART 공시와 거래소 가격으로 계산. 글: 사람이 조사해 줄마다 출처를 적음. 빅테크 7개 = " + "·".join(BIG7) + "."
    doc = Doc(path, title_, sub, foot)
    no = 0
    for pi, page in enumerate(FMT[kind]):
        if pi:
            doc.new()
        for name in page[1:]:
            head, fn = SECTIONS[name]
            orig = doc.section

            def numbered(s, _o=orig):
                nonlocal no
                no += 1
                _o(f"{no}. {s}")
            doc.section = numbered
            try:
                if head:
                    doc.section(head)
                fn(doc, D)
            except Exception as e:  # noqa: BLE001
                import traceback
                traceback.print_exc()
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
