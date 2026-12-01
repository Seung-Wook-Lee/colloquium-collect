"""기업 보고서 (여러 장 A4 PDF). 의장 12/1 18:55 "최근 1년간 주가 그래프, 최근 5년간 매출 및 OPM, 그리고 OPM 증가율 그래프.
이 회사의 역사는 제일 마지막에".

- 숫자 표와 그래프: 이 코드가 드라이브 자료(가격10년_종가·SEC재무·13F·공매도·배당)로 그린다. 센터 값은 각 센터 코드 그대로.
- 글(어떤 회사인가·월가 보고서·앞으로 볼 것·역사): analysis/report/company_text/{티커}.md, 사람이 조사해 출처와 함께 쓴 것.
- 순서: 1장 회사·주가 / 2장 실적 그래프 / 3장 센터 값 / 4장 월가·앞으로 볼 것 / 마지막 역사.

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/report/company.py SNOW --out out
"""
import argparse
import os
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("", "report", "value", "chart", os.path.join("flow", "us")):
    sys.path.insert(0, os.path.join(A, d))
import a4  # noqa: E402
import chart as CHART  # noqa: E402
import drive as DR  # noqa: E402
import flow_us as FLOW_US  # noqa: E402
import rules as R  # noqa: E402
import value as VALUE  # noqa: E402

UP, DOWN = "#e0313b", "#1f5fd6"
TEXT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "company_text")
WRAP = 58   # 한글 한 줄 글자 수
NO = 2   # 머리 띠 색: 밸류센터(기업 보고) 색


def opt(f):
    try:
        return f()
    except Exception as e:  # noqa: BLE001
        print(f"[읽기 실패] {e}", file=sys.stderr)
        return None


def sections(path):
    """md → {칸 이름: [줄]}"""
    out, cur = {}, None
    for line in open(path, encoding="utf-8").read().splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur and line.strip() and not line.startswith("# "):
            out[cur].append(line.strip())
    return out


def write(pg, lines, widths=None):
    """글 줄 → 문단, '|' 줄 → 표, '출처:' → 회색"""
    i = 0
    while i < len(lines):
        if lines[i].startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            n = len(rows[0])
            w = widths or [(a4.W - 2 * a4.M) / n] * n
            pg.table(rows[0], [r + [""] * (n - len(r)) for r in rows[1:]], w)
            pg.y += 0.05
            continue
        s = lines[i]
        pg.para(s, color=a4.GREY if s.startswith("출처:") else a4.INK, width=WRAP)
        pg.y += 0.04
        i += 1


def page(pdf, sub, title):
    pg = a4.Page(NO, title, sub)
    pg.pdf = pdf
    return pg


def close(pg, pdf, n, foot):
    pg.text(a4.W - a4.M, a4.H - 0.25, f"{n}쪽", color=a4.GREY, ha="right")
    pg.foot(foot, width=88)
    pdf.savefig(pg.fig)
    pg.fig.savefig(pdf._path_png.format(n), dpi=110)
    plt.close(pg.fig)


def quarters(SEC, t):
    q = VALUE.quarters(SEC, t)
    if q.empty or "매출" not in q:
        return pd.DataFrame()
    q = q[q["매출"].notna()].copy()
    q["OPM"] = q["영업이익"] / q["매출"] * 100 if "영업이익" in q else np.nan
    q["매출 증가"] = (q["매출"] / q["매출"].shift(4) - 1) * 100
    q["OPM 변화"] = q["OPM"] - q["OPM"].shift(4)
    return q


def make(t, out):
    T = sections(os.path.join(TEXT_DIR, f"{t}.md"))
    name = T.get("회사", ["", ""])
    P = DR.wide("가격10년_종가")
    SEC = DR.long("가격10년_SEC재무")
    DIV = opt(lambda: DR.long("가격10년_배당"))
    I13 = opt(lambda: DR.long("가격10년_13F", dtype={"cusip": str}))
    S = opt(lambda: DR.long("가격10년_공매도"))
    Vol = DR.wide("가격10년_거래량")
    c = P[t].dropna()
    last = c.index[-1]
    q = quarters(SEC, t.replace("-", "."))
    title = [ln for ln in open(os.path.join(TEXT_DIR, f"{t}.md"), encoding="utf-8").read().splitlines() if ln.startswith("# ")][0][2:]
    sub = f"종가 {last:%Y-%m-%d} 기준 · {name[0] if name else ''}"
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f"{pd.Timestamp.now(tz='Asia/Seoul'):%Y-%m-%d}_{t}_기업보고서.pdf")
    foot = "숫자·그래프: analysis/report/company.py(깃허브)가 드라이브 자료로 계산. 글: analysis/report/company_text 파일, 줄마다 출처."
    with PdfPages(path) as pdf:
        pdf._path_png = path[:-4] + "_{}.png"
        # 1장: 한눈에 보기 + 어떤 회사인가 + 1년 주가
        pg = page(pdf, sub, title)
        pg.section("1. 한눈에 보기 (드라이브 자료, 코드 계산)")
        y1 = c[c.index > last - pd.Timedelta(days=365)]
        hi, lo = y1.max(), y1.min()
        V = VALUE.table(SEC, pd.DataFrame(columns=["ticker", "공시일"]), P, [t], DIV)
        v = V.loc[t] if t in V.index else pd.Series(dtype=object)
        chg = (c.iloc[-1] / y1.iloc[0] - 1) * 100
        rows = [["종가 (달러)", R.fmt(c.iloc[-1], 2), "1년 등락 %", R.fmt(chg, 1, True), chg],
                ["1년 최고 (날짜)", f"{R.fmt(hi, 2)} ({y1.idxmax():%m-%d})", "최고 대비 %", R.fmt((c.iloc[-1] / hi - 1) * 100, 1, True), -1],
                ["1년 최저 (날짜)", f"{R.fmt(lo, 2)} ({y1.idxmin():%m-%d})", "최저 대비 %", R.fmt((c.iloc[-1] / lo - 1) * 100, 1, True), 1]]
        if len(q):
            z = q.iloc[-1]
            rows.append([f"최근 분기 매출 (억 달러, {q.index[-1]:%Y-%m})", R.fmt(z["매출"] / 1e8, 2), "1년 전 대비 %",
                         R.fmt(z["매출 증가"], 1, True), z["매출 증가"]])
            rows.append(["최근 분기 영업이익률 % (일반회계기준)", R.fmt(z["OPM"], 1), "1년 전 대비 %포인트", R.fmt(z["OPM 변화"], 1, True), z["OPM 변화"]])
        rows.append(["배당수익률 % (V06)", R.fmt(v.get("V06"), 2), "주가순자산비율 배 (V01)", R.fmt(v.get("V01"), 1), None])
        sty = [[None, None, None, R.updown(r[4])] for r in rows]
        rows = [r[:4] for r in rows]
        pg.table(["항목", "값", "항목", "값"], rows, [2.4, 1.9, 1.5, 1.47], styles=sty)
        pg.section("2. 어떤 회사인가")
        write(pg, T.get("어떤 회사인가", []))
        pg.section(f"3. 최근 1년 주가 (달러, {y1.index[0]:%Y-%m-%d} ~ {last:%Y-%m-%d})")
        h = a4.H - 0.9 - pg.y - 0.3
        pg.para("검정 = 종가, 회색 = 50일 이동평균, 빨강 점 = 1년 최고, 파랑 점 = 1년 최저", color=a4.GREY)
        ax = pg.axes(max(h - 0.2, 1.6))
        ax.plot(y1.index, y1.values, color=a4.INK, lw=1.3)
        ma = c.rolling(50).mean().reindex(y1.index)
        ax.plot(ma.index, ma.values, color="#9ca3af", lw=0.9)
        ax.annotate(f"{c.iloc[-1]:,.2f}", (last, c.iloc[-1]), xytext=(4, 0), textcoords="offset points", fontsize=a4.SIZE, va="center")
        ax.scatter([y1.idxmax()], [hi], color=UP, s=14, zorder=3)
        ax.scatter([y1.idxmin()], [lo], color=DOWN, s=14, zorder=3)
        close(pg, pdf, 1, foot)

        # 2장: 실적 그래프 (SEC 일반회계기준, 분기)
        pg = page(pdf, sub, title)
        w = q.iloc[-20:] if len(q) else q
        pg.section(f"4. 최근 5년 분기 매출과 영업이익률 (SEC 공시, 일반회계기준, {len(w)}개 분기)")
        if len(w):
            pg.para("회색 막대 = 분기 매출(왼쪽 눈금), 검정 선 = 영업이익률(오른쪽 눈금)", color=a4.GREY)
            ax = pg.axes(2.9)
            x = np.arange(len(w))
            ax.bar(x, w["매출"] / 1e8, color="#9ca3af", width=0.7)
            ax.set_ylabel("매출 (억 달러)", fontsize=a4.SIZE)
            ax.set_xticks(x[::2], [f"{d:%y-%m}" for d in w.index[::2]])
            ax2 = ax.twinx()
            ax2.plot(x, w["OPM"], color=a4.INK, lw=1.4, marker="o", ms=3)
            ax2.axhline(0, color=a4.INK, lw=0.5, ls=":")
            ax2.set_ylabel("영업이익률 (%)", fontsize=a4.SIZE)
            ax2.tick_params(labelsize=a4.SIZE)
            ax2.spines["top"].set_visible(False)
            pg.section("5. 영업이익률 변화 (같은 분기 1년 전 대비, %포인트. 빨강 = 좋아짐, 파랑 = 나빠짐)")
            ww = w["OPM 변화"].dropna()
            ax = pg.axes(2.0)
            xx = np.arange(len(ww))
            ax.bar(xx, ww.values, color=[UP if v > 0 else DOWN for v in ww.values], width=0.7)
            ax.axhline(0, color=a4.INK, lw=0.6)
            ax.set_xticks(xx[::2], [f"{d:%y-%m}" for d in ww.index[::2]])
            pg.section("6. 최근 8개 분기 (억 달러, %)")
            rows, sty = [], []
            for d, z in q.iloc[-8:][::-1].iterrows():
                cf = z.get("영업현금흐름")
                rows.append([f"{d:%Y-%m}", R.fmt(z["매출"] / 1e8, 2), R.fmt(z["매출 증가"], 1, True), R.fmt(z.get("영업이익") / 1e8, 2),
                             R.fmt(z["OPM"], 1), R.fmt(z["OPM 변화"], 1, True), R.fmt(cf / 1e8 if pd.notna(cf) else None, 2)])
                sty.append([None, None, R.updown(z["매출 증가"]), None, None, R.updown(z["OPM 변화"]), None])
            pg.table(["분기말", "매출", "매출 1년 전 대비 %", "영업이익", "영업이익률 %", "이익률 변화 %포인트", "영업현금흐름"], rows,
                     [0.9, 0.8, 1.3, 0.9, 1.0, 1.4, 0.97], styles=sty)
        else:
            pg.para("SEC 재무 자료가 드라이브에 없습니다.")
        close(pg, pdf, 2, foot + " 분기말 = 회계 분기 끝 달(1월 결산).")

        # 3장: 센터 값 (각 센터 코드 그대로)
        pg = page(pdf, sub, title)
        pg.section("7. 밸류센터 값 (analysis/value, 지난 4개 분기 합 기준)")
        rows = []
        for no, nm, rule, src in [x for x in VALUE.RULES if x[0] not in ("V12", "V13")]:
            val = v.get(no)
            why = v.get(f"{no} 빈칸 이유")
            rows.append([no, nm, why if why and not pd.notna(val) else R.fmt(val, 2), rule[:44]])
        pg.table(["번호", "이름", "값", "계산"], rows, [0.7, 2.3, 0.9, 3.37], gap=0.2)
        rl = VALUE.rel(P, [t])
        if t in rl.index:
            pg.para("상대 강도(%포인트): " + " · ".join(f"{no} {VALUE.REL[no]} 대비 {k} {R.fmt(rl.loc[t].get(f'{no} {k}'), 1, True)}"
                                                for no in ("V12",) for k in ("3달", "6달", "12달")), width=100)
        pg.section("8. 차트센터 값 (analysis/chart)")
        H, L = DR.wide("가격10년_고가"), DR.wide("가격10년_저가")
        C = CHART.table(P, H, L, Vol, [x for x in P.columns if not x.startswith("^")], DR.layers())
        cr = C.loc[t] if t in C.index else pd.Series(dtype=object)
        rows = [[no, nm, R.fmt(cr.get(no), 2), rule[:44]] for no, nm, rule, src in CHART.RULES]
        pg.table(["번호", "이름", "값", "표준 기준"], rows, [0.7, 2.3, 0.9, 3.37], gap=0.2)
        pg.section("9. 수급분석센터 값 (analysis/flow/us, 공매도 FINRA·기관 보유 SEC 13F)")
        E = opt(lambda: DR.long("가격10년_ETF좌수일별", dtype={"코드": str}))
        F = FLOW_US.table(S, Vol, E, [t], I13) if S is not None else pd.DataFrame()
        fr = F.loc[t] if t in F.index else pd.Series(dtype=object)
        rows = [[no, nm, R.fmt(fr.get(no), 2), rule[:44]] for no, nm, rule, src in FLOW_US.RULES]
        pg.table(["번호", "이름", "값", "계산"], rows, [0.7, 2.3, 0.9, 3.37], gap=0.2)
        if I13 is not None:
            x = I13[I13["ticker"] == t].sort_values("분기말")
            x = x[x["분기말"].astype(str).str[5:].isin(["03-31", "06-30", "09-30", "12-31"])].tail(5)
            if len(x):
                pg.para("13F 기관 보유 (분기말: 기관 수 / 보유 주식 억 주): " + " · ".join(
                    f"{r['분기말']}: {int(r['기관수']):,} / {r['보유주식'] / 1e8:.2f}" for _, r in x.iterrows()), width=100)
        close(pg, pdf, 3, foot + " 값은 각 센터 코드가 낸 그대로이며 해석하지 않았습니다.")

        # 4장: 회사 발표 실적 + 월가
        pg = page(pdf, sub, title)
        pg.section("10. 최근 실적 (회사 발표)")
        write(pg, T.get("최근 실적 (회사 발표)", []), [2.4, 3.0, 1.87])
        pg.section("11. 월가 보고서")
        write(pg, T.get("월가 보고서 (최근 2주, 11/17~12/1)", []), [0.8, 2.2, 1.2, 3.07])
        close(pg, pdf, 4, foot)

        # 5장: 앞으로 볼 것 + 역사(맨 끝)
        pg = page(pdf, sub, title)
        pg.section("12. 앞으로 볼 것")
        write(pg, T.get("앞으로 볼 것", []))
        pg.section("13. 회사 역사")
        write(pg, T.get("회사 역사", []))
        close(pg, pdf, 5, foot)
    print(path)
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    make(a.ticker, a.out)
