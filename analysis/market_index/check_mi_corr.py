"""검증(의장 11/30 18:32 "요소들의 상관관계를 산점도로. 교란작용은 없는지, 불필요한 것은 없는지. 다수결이면 그 관계가 기본"):
미국 MI 기준끼리 얼마나 같은 것을 재는지.

1. 값끼리 스피어만 순위 상관 행렬 (지난 10년 S&P 500 거래일, 둘 다 값이 있는 날끼리)
2. 켜짐(1/0)끼리 상관 행렬 (다수결에서 실제로 세는 것)
3. 분산팽창계수(VIF, Kutner 외 『Applied Linear Statistical Models』): 한 기준을 나머지 기준들로 설명하는 정도.
   1/(1−R²). 관행상 5 넘으면 겹침이 큼, 10 넘으면 심함. 순위로 바꾼 값, 10년 내내 값이 있는 기준만.
4. 상관이 강한 짝(|ρ| ≥ 0.7, 통상 '강한 상관' 관행) 목록
그림: mi_corr_values.png(값 상관 색표), mi_corr_signals.png(켜짐 상관 색표), mi_scatter.png(값 산점도 행렬)
실행: python analysis/market_index/check_mi_corr.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2016-11-21"


def font():
    import matplotlib
    for f in ("NanumGothic", "Noto Sans CJK KR"):
        if any(f in x.name for x in matplotlib.font_manager.fontManager.ttflist):
            matplotlib.rcParams["font.family"] = f
            break
    matplotlib.rcParams["axes.unicode_minus"] = False


def heat(C, title, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    font()
    fig, ax = plt.subplots(figsize=(13, 11))
    im = ax.imshow(C.values, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(C)), C.columns, rotation=90, fontsize=9)
    ax.set_yticks(range(len(C)), C.index, fontsize=9)
    for i in range(len(C)):
        for j in range(len(C)):
            v = C.values[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=7, color="white" if abs(v) > 0.6 else "black")
    fig.colorbar(im, shrink=0.8)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def scatter(X, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    font()
    R = X.rank(pct=True)
    n = len(R.columns)
    fig, ax = plt.subplots(n, n, figsize=(2 * n, 2 * n))
    for i, a in enumerate(R.columns):
        for j, b in enumerate(R.columns):
            x = ax[i, j]
            x.set_xticks([]); x.set_yticks([])
            if i == j:
                x.text(0.5, 0.5, a, ha="center", va="center", fontsize=11, transform=x.transAxes)
            else:
                d = R[[b, a]].dropna()
                x.scatter(d[b], d[a], s=1, alpha=0.25, color="#374151")
    fig.suptitle("MI 값 산점도 (순위로 바꿈, 0~1)", fontsize=16)
    fig.tight_layout()
    fig.savefig(path, dpi=70)
    plt.close(fig)


def vif(X):
    R = X.dropna().rank()
    out = {}
    for c in R.columns:
        y = R[c].values
        A = np.column_stack([np.ones(len(R)), R.drop(columns=c).values])
        beta, *_ = np.linalg.lstsq(A, y, rcond=None)
        r2 = 1 - ((y - A @ beta) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        out[c] = round(1 / (1 - r2), 1) if r2 < 1 else float("inf")
    return pd.Series(out, name="VIF").sort_values(ascending=False), len(R)


if __name__ == "__main__":
    m, P, Vol = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가"), DR.wide("가격10년_거래량")
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
    except Exception:
        E = None
    v = V.values(m, P, Vol, E)
    idx = m["SPX"].dropna()[START:].index
    keys = [k for k in v if k[:2] == "MI" and " " not in k and k not in ("MI12",)]
    X = pd.DataFrame({k: v[k].reindex(v[k].index.union(idx)).ffill(limit=5).reindex(idx) for k in keys})
    have = X.notna().mean()
    X = X[[c for c in X.columns if have[c] > 0.2]]
    pd.set_option("display.width", 300)
    print("===== 기준마다 값이 있는 날 비율 (10년 중) =====")
    print((X.notna().mean() * 100).round(0).astype(int).to_string())
    C = X.corr(method="spearman", min_periods=200).round(2)
    print("\n===== 값 스피어만 상관 행렬 =====")
    print(C.to_string())
    S = V.table(m, P, Vol, E).reindex(idx)
    sc = [c for c in S.columns if c.startswith("MI") and S[c].notna().mean() > 0.2 and S[c].sum() > 0]
    CS = S[sc].corr(min_periods=200).round(2)
    print("\n===== 켜짐(1/0) 상관 행렬 =====")
    print(CS.to_string())
    pairs = [(a, b, C.loc[a, b]) for i, a in enumerate(C.columns) for b in C.columns[i + 1:] if abs(C.loc[a, b]) >= 0.7]
    print("\n===== 값 상관이 강한 짝 (|ρ| ≥ 0.7) =====")
    for a, b, r in sorted(pairs, key=lambda x: -abs(x[2])):
        print(f"  {a} ~ {b}: {r:+.2f}")
    pairs = [(a, b, CS.loc[a, b]) for i, a in enumerate(CS.columns) for b in CS.columns[i + 1:] if abs(CS.loc[a, b]) >= 0.5]
    print("\n===== 켜짐 상관이 큰 짝 (|r| ≥ 0.5) =====")
    for a, b, r in sorted(pairs, key=lambda x: -abs(x[2])):
        print(f"  {a} ~ {b}: {r:+.2f}")
    full = [c for c in X.columns if X[c].notna().mean() > 0.95]
    Vf, n = vif(X[full])
    print(f"\n===== 분산팽창계수 VIF (10년 내내 값 있는 {len(full)}개, {n}일) =====")
    print(Vf.to_string())
    heat(C, "MI 값 스피어만 상관 (지난 10년)", "mi_corr_values.png")
    heat(CS, "MI 켜짐(1/0) 상관 (지난 10년)", "mi_corr_signals.png")
    scatter(X, "mi_scatter.png")
    print("그림: mi_corr_values.png, mi_corr_signals.png, mi_scatter.png")
