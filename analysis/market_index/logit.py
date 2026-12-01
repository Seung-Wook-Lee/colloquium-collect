"""시험(의장 11/30): 로지스틱 회귀로 '바닥 구간 안일 확률'을 우리 드라이브 자료로 맞춰 본다.

왜: 켜진 비율(켜진 기준 수 ÷ 기준 수)은 확률이 아님(무게 같음, 서로 겹치는 기준도 따로 셈).
방법: 로지스틱 회귀(경기 침체 확률 모형 Estrella·Mishkin, 1998과 같은 꼴).
- 목표(맞힐 것) = 그날이 바닥 구간 안인가(1/0). 바닥 구간 = 종가 지그재그 5% 저점(check_lows.zigzag)마다
  고점~저점 폭의 아래쪽 0.1 안(check_reverse2.zones와 같음). 미국 = S&P500, 한국 = 코스피.
- 입력 = MI 기준의 값 그대로(켜짐·꺼짐이 아니라 숫자). 무게는 회귀가 정함.
  MI08 하이일드(드라이브에 3년치뿐)·MI16(2023년부터)는 10년 시험에 못 넣어 뺌. MI19 외국인은 다음에.
- 시험 = 최근 10년(2016-11-21~), 앞으로 걸어가기: 해마다 그 전 해까지로만 맞추고 그 해를 맞힘(미래 자료 안 씀).
- 성적 = AUC(0.5 = 동전 던지기, 1 = 완벽), 브라이어 점수(낮을수록 좋음, 기준 = 늘 평균 확률을 말했을 때),
  확률 구간별 실제 비율(확률이 맞는 말인지).
드라이브는 읽기만 한다. 결과는 화면 출력만(새 파일 만들지 않음).

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/market_index/logit.py
"""
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import vote as V  # noqa: E402
from check_reverse2 import zones  # noqa: E402

START = "2016-11-21"
US_X = {"MI01 공포와 탐욕": "MI01", "MI03 CTA σ": "MI03", "MI04 VIX": "MI04", "MI09 10년−기준금리": "MI09",
        "MI06 MOVE": "MI06", "MI07 원유 변동성": "MI07", "MI11 S&P 낙폭": "MI11", "MI11 나스닥100 낙폭": "MI11 나스닥100",
        "MI05 VIX÷VIX3M": "MI05", "MI02 풋콜": "MI02", "MI13 맥클렐런": "MI13"}
KR_X = {**US_X, "MI11 코스피 낙폭": "MI11 코스피", "MI12 코스피 50일 이격도": "MI12", "MI13 맥클렐런 한국": "MI13 한국"}


def frame(v, cols, px):
    """날짜(지수 거래일) × 입력 숫자 + 목표(바닥 구간 안 1/0)"""
    px = px.dropna()[START:]
    X = pd.DataFrame({k: v[c].reindex(v[c].index.union(px.index)).ffill(limit=5).reindex(px.index)
                      for k, c in cols.items()})
    y = pd.Series(0, index=px.index)
    for _, _, z in zones(px):
        y[y.index.isin(z)] = 1
    D = X.assign(목표=y).dropna()
    return D


def model():
    return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000))


def walk(D):
    """해마다: 그 전 해까지로 맞추고 그 해를 맞힘 → 표본 밖 확률"""
    xs = [c for c in D.columns if c != "목표"]
    out = []
    for yr in range(2019, D.index[-1].year + 1):
        tr, te = D[D.index < f"{yr}-01-01"], D[D.index.year == yr]
        if tr["목표"].nunique() < 2 or te.empty:
            continue
        m = model().fit(tr[xs], tr["목표"])
        out.append(pd.Series(m.predict_proba(te[xs])[:, 1], index=te.index))
    return pd.concat(out)


def report(name, D):
    xs = [c for c in D.columns if c != "목표"]
    p = walk(D)
    y = D["목표"].reindex(p.index)
    base = y.mean()
    print(f"\n===== {name} =====")
    print(f"자료 {D.index[0]:%Y-%m-%d}~{D.index[-1]:%Y-%m-%d}, {len(D)}일, 바닥 구간 안 {int(D['목표'].sum())}일({D['목표'].mean() * 100:.1f}%)")
    print(f"표본 밖(2019~) {len(p)}일: AUC {roc_auc_score(y, p):.3f}, 브라이어 {brier_score_loss(y, p):.4f} "
          f"(늘 평균 {base * 100:.1f}%를 말하면 {brier_score_loss(y, np.full(len(y), base)):.4f})")
    bins = pd.cut(p, [0, .05, .1, .2, .3, .5, 1], include_lowest=True)
    cal = pd.DataFrame({"날수": y.groupby(bins, observed=False).size(), "말한 확률 평균%": (p.groupby(bins, observed=False).mean() * 100).round(1),
                        "실제 바닥 구간 안%": (y.groupby(bins, observed=False).mean() * 100).round(1)})
    print("확률 구간별(말한 확률이 맞는지):")
    print(cal.to_string())
    full = model().fit(D[xs], D["목표"])
    coef = pd.Series(full[-1].coef_[0], index=xs).sort_values()
    print("무게(표준화 뒤, + = 클수록 바닥 구간 쪽):")
    print(coef.round(2).to_string())
    now = full.predict_proba(D[xs].iloc[[-1]])[0, 1]
    print(f"마지막 날 {D.index[-1]:%Y-%m-%d} 바닥 구간 안 확률(전체 자료로 맞춘 모형): {now * 100:.1f}%")
    print(f"최근 10일 표본 밖 확률: " + ", ".join(f"{d:%m-%d} {x * 100:.1f}%" for d, x in p.tail(10).items()))
    return p


if __name__ == "__main__":
    import drive as DR
    m, P, Vol = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가"), DR.wide("가격10년_거래량")
    v = V.values(m, P, Vol)
    report("미국 (S&P500 바닥 구간)", frame(v, US_X, m["SPX"]))
    report("한국 (코스피 바닥 구간)", frame(v, KR_X, P["^KS11"]))
