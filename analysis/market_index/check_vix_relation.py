"""검증(의장 11/30 18:30 "작위적으로 구간 나누지 말고 관련성을 찾아라. 산점도든 스피어만이든"):
VIX가 얼마나 빨리 정상으로 돌아오는지와 그 뒤 S&P 500 하락 크기 사이의 관계.

구간·문턱을 나누지 않는다. 지난 10년(2016-11-21~) 모든 거래일에:
  결과 = 그날부터 앞으로 3달(63거래일) 안 S&P 500 최저 ÷ 그날 종가 − 1 (그 뒤 최대 낙폭, %)
  설명 값(그날 알 수 있는 것만):
    VIX 수준
    VIX ÷ VIX3M (Cboe 기간 구조, 1 위면 단기 공포가 3달 공포보다 큼 — Johnson 2017)
    VIX가 최근 최고에서 내려온 비율 = VIX ÷ (지난 n거래일 최고) − 1, n = 5·10·21 (한 주·두 주·한 달, 결과가 n에 따라 바뀌는지 함께 봄)
    GARCH(1,1) 변동성 충격 반감기(거래일) = ln 0.5 ÷ ln(α+β), S&P 500 일간 수익률 지난 252거래일로 매주 추정
      (Engle·Patton 2001 "What good is a volatility model?")
관계: 스피어만 순위 상관(모든 날 / 날이 겹치지 않게 63거래일마다 하나씩 / VIX 수준을 뺀 부분 순위 상관).
그림: 설명 값마다 산점도 → vix_relation.png (워크플로 산출물로 올림).
실행: python analysis/market_index/check_vix_relation.py   (시크릿 DRIVE_URL, DRIVE_TOKEN, 패키지 arch·scipy·matplotlib)
"""
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402

START = "2016-11-21"
H = 63


def garch_half_life(spx):
    from arch import arch_model
    r = np.log(spx).diff().dropna() * 100
    out = {}
    for d in r[START:].resample("W-FRI").last().index:
        w = r[:d].tail(252)
        if len(w) < 240:
            continue
        try:
            f = arch_model(w, vol="GARCH", p=1, q=1, mean="Constant").fit(disp="off")
            p = f.params["alpha[1]"] + f.params["beta[1]"]
            out[w.index[-1]] = np.log(0.5) / np.log(p) if 0 < p < 1 else np.nan
        except Exception:
            pass
    return pd.Series(out).reindex(spx.index).ffill(limit=5)


def partial_spearman(x, y, z):
    """z(VIX 수준)를 뺀 x·y 순위 상관"""
    rx, ry, rz = x.rank(), y.rank(), z.rank()
    res = lambda a: a - np.polyval(np.polyfit(rz, a, 1), rz)
    return spearmanr(res(rx), res(ry))


def run(m):
    spx = m["SPX"].dropna()
    vix = m["VIX"].dropna().reindex(spx.index).ffill()
    v3 = m["VIX3M"].dropna().reindex(spx.index).ffill()
    fwd = spx[::-1].rolling(H, min_periods=H).min()[::-1].shift(0)
    y = (fwd / spx - 1) * 100
    X = {"VIX 수준": vix, "VIX ÷ VIX3M": vix / v3}
    for n in (5, 10, 21):
        X[f"VIX ÷ {n}일 최고 − 1"] = vix / vix.rolling(n).max() - 1
    X["GARCH 반감기(거래일)"] = garch_half_life(spx)
    D = pd.DataFrame(X).assign(낙폭=y)[START:].dropna()
    rows = []
    for k in X:
        a = spearmanr(D[k], D["낙폭"])
        s = D.iloc[::H]
        b = spearmanr(s[k], s["낙폭"])
        c = partial_spearman(D[k], D["낙폭"], D["VIX 수준"]) if k != "VIX 수준" else None
        rows.append({"설명 값": k, "모든 날 상관": round(a.correlation, 2), "날 수": len(D),
                     "겹치지 않게 상관": round(b.correlation, 2), "p값": round(b.pvalue, 3), "표본": len(s),
                     "VIX 수준 뺀 상관": round(c.correlation, 2) if c else None})
    return pd.DataFrame(rows), D


def plot(D, path="vix_relation.png"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for f in ("NanumGothic", "Noto Sans CJK KR", "UnDotum"):
        if any(f in x.name for x in matplotlib.font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = f
            break
    plt.rcParams["axes.unicode_minus"] = False
    cols = [c for c in D.columns if c != "낙폭"]
    fig, ax = plt.subplots(2, 3, figsize=(15, 9))
    for a, c in zip(ax.flat, cols):
        a.scatter(D[c], D["낙폭"], s=3, alpha=0.3, color="#374151")
        rho = spearmanr(D[c], D["낙폭"]).correlation
        a.set_title(f"{c}  (스피어만 {rho:+.2f})", fontsize=11)
        a.set_ylabel("앞으로 3달 최대 낙폭 %")
    fig.tight_layout()
    fig.savefig(path, dpi=110)


if __name__ == "__main__":
    m = DR.wide("가격10년_시장지표")
    t, D = run(m)
    pd.set_option("display.width", 300)
    print("===== VIX 정상화와 그 뒤 3달 최대 낙폭: 스피어만 순위 상관 =====")
    print("(낙폭은 음수라서, 상관이 음수면 '그 값이 클수록 더 크게 빠짐')")
    print(t.to_string(index=False))
    plot(D)
    print("그림: vix_relation.png")
