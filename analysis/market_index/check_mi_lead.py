"""켜진 수와 S&P500 선행성 (의장 11/30 19:56 "켜진 수를 함수 그래프로 만들고, S&P 500의 상승·하락에 선행성이 있는지"):
1. 그래프: 지난 10년 미국 MI 켜진 수(선)와 S&P500(로그 눈금) → mi_lead_line.png
2. 스피어만 상관: 오늘 켜진 수 ↔ 앞으로 h거래일 S&P500 수익률(h = 1~250 모두), 비교로 ↔ 지난 h거래일 수익률.
   h일 수익률은 날마다 겹치므로 p값은 h일마다 한 번씩 뽑은 겹치지 않는 표본으로 계산.  → mi_lead_rho.png
3. 그레인저 인과 검정(Granger 1969): 켜진 수 → S&P500 하루 수익률, 거꾸로 S&P500 → 켜진 수.
   시차 수는 VAR 모형 AIC로 고름(최대 20거래일, statsmodels).
켜진 수 대신 켜진 비율(켜진 수 ÷ 자료 수)로도 같은 계산(기준마다 자료 시작일이 달라서).
실행: python analysis/market_index/check_mi_lead.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2016-11-21"   # 지난 10년


def font():
    import matplotlib
    for f in ("NanumGothic", "Noto Sans CJK KR", "Malgun Gothic"):
        if any(f in x.name for x in matplotlib.font_manager.fontManager.ttflist):
            matplotlib.rcParams["font.family"] = f
            break
    matplotlib.rcParams["axes.unicode_minus"] = False


def rho_curve(x, px, H):
    out = []
    lr = np.log(px)
    for h in H:
        fwd = (lr.shift(-h) - lr) * 100
        back = (lr - lr.shift(h)) * 100
        d = pd.DataFrame({"x": x, "f": fwd, "b": back}).dropna(subset=["x"])
        a = d.dropna(subset=["f"])
        rf = spearmanr(a["x"], a["f"]).statistic
        pf = spearmanr(a["x"].iloc[::h], a["f"].iloc[::h]).pvalue if len(a.iloc[::h]) > 10 else np.nan
        b = d.dropna(subset=["b"])
        rb = spearmanr(b["x"], b["b"]).statistic
        out.append((h, rf, pf, len(a.iloc[::h]), rb))
    return pd.DataFrame(out, columns=["h", "앞으로 ρ", "앞으로 p(겹치지 않게)", "표본", "지난 ρ"]).set_index("h")


def granger(x, ret):
    from statsmodels.tsa.api import VAR
    from statsmodels.tsa.stattools import grangercausalitytests
    d = pd.DataFrame({"ret": ret, "x": x}).dropna()
    k = max(1, VAR(d).select_order(20).aic)
    a = grangercausalitytests(d[["ret", "x"]], [k])[k][0]["ssr_ftest"]
    b = grangercausalitytests(d[["x", "ret"]], [k])[k][0]["ssr_ftest"]
    return k, a, b


if __name__ == "__main__":
    m, P, Vol = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가"), DR.wide("가격10년_거래량")
    E = None
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
    except Exception:
        pass
    T = V.table(m, P, Vol, E).dropna(subset=["켜진 수"]).loc[START:]
    spx = m["SPX"].dropna()
    spx.index = pd.to_datetime(spx.index)
    spx = spx.loc[START:]
    T = T.reindex(spx.index).ffill(limit=3)
    cnt, ratio = T["켜진 수"], T["켜진 비율"]
    ret = np.log(spx).diff() * 100
    print(f"기간 {spx.index[0]:%Y-%m-%d} ~ {spx.index[-1]:%Y-%m-%d}, {len(spx)}거래일, 켜진 수 평균 {cnt.mean():.1f} 최대 {cnt.max():.0f}")

    # 의장 11/30 20:26 "하나도 켜지지 않는 날이 있었나?" → 켜진 수 0인 날: 연도별 일수와 이어진 구간
    z = cnt[cnt == 0]
    print(f"\n===== 켜진 수 0인 날: {len(z)}일 / {cnt.notna().sum()}일 =====")
    print("연도별: " + " · ".join(f"{y} {n}일" for y, n in z.groupby(z.index.year).size().items()))
    g = (cnt.ne(0)).cumsum()[cnt == 0]
    for _, d in z.groupby(g):
        print(f"  {d.index[0]:%Y-%m-%d} ~ {d.index[-1]:%Y-%m-%d} ({len(d)}일), 자료 수 {int(T.loc[d.index[0], '자료 수'])}")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    font()
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.plot(cnt.index, cnt, color="#d62728", lw=0.8, label="켜진 수 (왼쪽)")
    ax.set_ylabel("켜진 수")
    ax2 = ax.twinx()
    ax2.plot(spx.index, spx, color="black", lw=1.0, label="S&P500 (오른쪽, 로그)")
    ax2.set_yscale("log")
    ax2.set_ylabel("S&P500")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left")
    ax.set_title("미국 MI 켜진 수와 S&P500 (지난 10년)")
    fig.tight_layout()
    fig.savefig("mi_lead_line.png", dpi=110)

    H = list(range(1, 251))
    pd.set_option("display.width", 200)
    show = [1, 5, 10, 20, 40, 60, 120, 250]
    figr, axr = plt.subplots(figsize=(14, 5))
    for name, x, c in (("켜진 수", cnt, "#d62728"), ("켜진 비율", ratio, "#ff7f0e")):
        R = rho_curve(x, spx, H)
        print(f"\n===== {name}: 스피어만 상관 (오늘 값 ↔ S&P500 수익률) =====")
        print(R.loc[show].round(3).to_string())
        best = R["앞으로 ρ"].abs().idxmax()
        print(f"앞으로 ρ 절댓값 최대: h={best} ρ={R.loc[best, '앞으로 ρ']:+.3f} p={R.loc[best, '앞으로 p(겹치지 않게)']:.3g}")
        axr.plot(R.index, R["앞으로 ρ"], color=c, lw=1.5, label=f"{name} ↔ 앞으로 h일 수익률")
        axr.plot(R.index, R["지난 ρ"], color=c, lw=1.0, ls="--", label=f"{name} ↔ 지난 h일 수익률")
        k, a, b = granger(x, ret)
        print(f"그레인저 인과 (시차 {k}거래일, AIC): {name} → S&P500 수익률 F={a[0]:.2f} p={a[1]:.3g} / "
              f"S&P500 수익률 → {name} F={b[0]:.2f} p={b[1]:.3g}")
    axr.axhline(0, color="gray", lw=0.8)
    axr.set_xlabel("h (거래일)")
    axr.set_ylabel("스피어만 ρ")
    axr.set_title("켜진 수 ↔ S&P500 수익률 스피어만 상관 (실선 = 앞으로, 점선 = 지난)")
    axr.legend()
    figr.tight_layout()
    figr.savefig("mi_lead_rho.png", dpi=110)
