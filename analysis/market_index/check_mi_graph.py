"""MI마다 막대 그래프 한 장 (스톡차트 맥클렐런 그림 모양).
막대 = 기준선에서 얼마나 떨어졌는가. 기준을 넘어 불이 켜진 날은 빨강, 아닌 날은 검정.
두 바닥(11/20·11/25)에 점선, 상자에 기준과 '두 바닥 모두 켜지려면 기준을 얼마로' 값.
번호는 새 번호. 실행: python analysis/market_index/check_mi_graph.py [출력.pdf]
"""
import os
import sys

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "report")]
import a4  # noqa: E402,F401  (한글 글꼴)
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2026-09-01"
BOTTOMS = [pd.Timestamp("2026-11-20"), pd.Timestamp("2026-11-25")]
RED, BLACK, GREY = "#e0313b", "#333333", "#888888"


def ext(x, w, hi):
    return x.rolling(w, min_periods=int(w * 0.95)).max() if hi else x.rolling(w, min_periods=int(w * 0.95)).min()


def specs(v, S):
    """(새 번호, 이름, 값, 기준, 켜짐 방향 '<=' 또는 '>=', 단위, 켜짐 시리즈)
    기준이 움직이는 것(52주 최저 등)은 값 = 그 선에서 몇 % 떨어졌는가, 기준 = 0."""
    out = []

    def add(new, old, name, x, th, side, unit, lit=None):
        if x is None or not len(x):
            return
        out.append((new, name, x, th, side, unit, lit if lit is not None else S.get(old)))

    add("MI01", "MI01", "공포와 탐욕 지수", v.get("MI01"), 10, "<=", "")
    add("MI02", "MI11", "주식 풋콜 비율", v.get("MI11"), 1.0, ">=", "")
    add("MI03", "MI03", "VIX (25 이상 켜짐 → 10년 평균 아래로 내려오면 꺼짐)", v.get("MI03"), 25, ">=", "")
    add("MI04", "MI10", "VIX ÷ VIX3M", v.get("MI10"), 1.0, ">=", "")
    add("MI05", "MI06", "MOVE (5거래일 유지)", v.get("MI06"), 105, ">=", "")
    add("MI06", "MI07", "원유 변동성 지수", v.get("MI07"), V.OVX_ON, ">=", "")
    add("MI07", "MI04", "하이일드 스프레드", v.get("MI04"), 3, ">=", "%")
    add("MI08", "MI05", "10년 금리 − 연준 기준금리", v.get("MI05"), 0.52, ">=", "%p")
    add("MI09", "MI17", "2년 금리 − 연준 기준금리", v.get("MI17"), V.MI17_ON, "<=", "%p")
    add("MI10", "MI02", "CTA 근사값", v.get("MI02"), -3.0, "<=", "σ")
    add("MI11", "MI20", "자산운용사 S&P 선물 순매수 10년 백분위", v.get("MI20 백분위"), V.MI20_ON, "<=", "")
    add("MI12", "MI08", "S&P 500 1년 최고 대비 낙폭", v.get("MI08"), -10, "<=", "%")
    add("MI14", "MI12", "코스피 50일 이격도", v.get("MI12"), 93, "<=", "")
    add("MI15", "MI15", "맥클렐런 오실레이터 (미국 유니버스)", v.get("MI15"), -50, "<=", "")
    if "MI25" in v:
        x = v["MI25"]
        add("MI16", "MI25", "섹터 폭: 200일선 아래 섹터 수 − 52주 최고", x - ext(x, 252, True), 0, ">=", "개")
    if "MI23" in v:
        x = v["MI23"]
        add("MI17", "MI23", "RSP ÷ SPYM: 52주 최저 대비 % (기준 없음, 참고)", (x / ext(x, 252, False) - 1) * 100, 0, "<=", "%")
    for new, old, name, hi, w in (("MI18", "MI26", "나스닥100 ÷ RSP: 52주 최저 대비", False, 252),
                                  ("MI20", "MI24", "SPYG ÷ BIL: 26주 최저 대비", False, V.MI24_W),
                                  ("MI21", "MI27", "IWF ÷ IWD: 52주 최저 대비", False, 252),
                                  ("MI22", "MI28", "방어 ÷ 경기민감: 52주 최고 대비", True, 252)):
        if old in v:
            x = v[old]
            add(new, old, name, (x / ext(x, w, hi) - 1) * 100, 0, ">=" if hi else "<=", "%")
    add("MI19", "MI14", "QQQM ÷ RSP: 주황선(앵커드 VWAP) 대비", v.get("MI14"), 10, "<=", "%")
    add("MI23", "MI18", "미국 주식 ETF 자금 흐름 4주 합", v.get("MI18"), 0, "<=", "")
    if "MI19" in v:
        add("MI24", "MI19", "섹터 자금: 방어 유입 − 성장 유입 (방어 + 이고 성장 − 이면 켜짐)", v["MI19"], 0, ">=", "")
    add("MI26", "MI22", "S&P 500 향후 12개월 PER", v.get("MI22"), V.MI22_ON, "<=", "배")
    return sorted(out, key=lambda r: r[0])


def need(x, side):
    """두 바닥 모두 켜지려면 기준을 얼마로"""
    b = [x.asof(d) for d in BOTTOMS if len(x.loc[:d])]
    if not b:
        return None
    return max(b) if side == "<=" else min(b)


def panel(ax, new, name, x, th, side, unit, lit):
    x = x.dropna().loc[START:]
    if not len(x):
        ax.set_title(f"{new} {name}: 값 없음", loc="left", fontsize=9)
        ax.axis("off")
        return
    on = lit.reindex(x.index).fillna(0) == 1 if lit is not None else pd.Series(False, index=x.index)
    i = range(len(x))   # 거래일만 촘촘히 (주말 빈칸 없이)
    ax.bar(i, x - th, bottom=th, width=0.75, color=[RED if o else BLACK for o in on])
    z = [k for k, o in zip(i, on) if o and abs(x.iloc[k] - th) < 1e-9]
    ax.plot(z, [th] * len(z), "o", color=RED, ms=3)   # 기준과 같은 값으로 켜진 날(막대 높이 0)
    ax.axhline(th, color=GREY, lw=0.8, ls="--")
    for d in BOTTOMS:
        if x.index[0] <= d <= x.index[-1]:
            ax.axvline(x.index.searchsorted(d), color=GREY, lw=0.8, ls=":")
    t = [k for k in i if k == 0 or x.index[k].month != x.index[k - 1].month or x.index[k] in BOTTOMS]
    ax.set_xticks(t, [f"{x.index[k]:%m/%d}" for k in t])
    n = need(x, side)
    vals = " · ".join(f"{d:%m/%d} {x.asof(d):,.2f}" for d in BOTTOMS)
    txt = f"기준 {side.replace('<=', '≤').replace('>=', '≥')} {th:g}{unit}   켜진 날 {int(on.sum())}일\n바닥 값 {vals}"
    if n is not None:
        txt += f"\n두 바닥 모두 켜지려면 기준 {side.replace('<=', '≤').replace('>=', '≥')} {n:,.2f}{unit}"
    ax.text(0.01, 0.97, txt, transform=ax.transAxes, va="top", fontsize=7.5,
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="#bbbbbb"))
    ax.set_title(f"{new} {name}", loc="left", fontsize=9.5)
    ax.tick_params(labelsize=7)
    ax.margins(x=0.01)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo, hi + (hi - lo) * 0.45)   # 상자 자리


def main(path="mi_graph.pdf"):
    m, P, Vol = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가"), DR.wide("가격10년_거래량")
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
    except Exception:  # noqa: BLE001
        E = None
    v = V.values(m, P, Vol, E)
    S = V.signals(m, P, Vol, E)
    rows = specs(v, S)
    with PdfPages(path) as pdf:
        for i in range(0, len(rows), 4):
            fig, axs = plt.subplots(4, 1, figsize=(8.27, 11.69))
            for ax, r in zip(axs, rows[i:i + 4]):
                panel(ax, *r)
            for ax in axs[len(rows[i:i + 4]):]:
                ax.axis("off")
            fig.text(0.5, 0.985, f"MI 막대 그래프 {START[5:7]}/{START[8:]}~  빨강 = 불 켜진 날, 점선 = 바닥 11/20·11/25",
                     ha="center", fontsize=10)
            fig.tight_layout(rect=(0.03, 0.02, 0.97, 0.97), h_pad=2.2)
            pdf.savefig(fig)
            plt.close(fig)
    print("저장:", path, len(rows), "개")


if __name__ == "__main__":
    main(*sys.argv[1:2])
