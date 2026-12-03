"""대표님 예상 + 손기자님 예상 합치기 = Bates·Granger(1969) 예측 결합 그대로.

출처: Bates, J. M., & Granger, C. W. J. (1969). The Combination of Forecasts. Operational Research Quarterly 20(4), 451–468.
공개 코드: CRAN ForecastComb 패키지 comb_BG.R (https://github.com/cran/ForecastComb/blob/master/R/comb_BG.R)
  w_i = σ̂⁻²(i) / Σ_j σ̂⁻²(j)   (σ̂²(i) = i번째 예상의 평균 제곱 오차)
  합친 예상 = Σ_i w_i · f_i
여기서: f = 방향(오름 +1, 내림 −1, 관련만 0), 실제 = 20거래일 비정상 누적 수익(MacKinlay 1997, verify.py)의 부호.
채점된 것이 없거나 오차가 0이면(나눌 수 없음) 단순 평균 1/2·1/2 — Clemen(1989) 'Combining forecasts: A review and
annotated bibliography', International Journal of Forecasting 5(4): 단순 평균이 대체로 어렵게 이기기 힘듦.
"""
import numpy as np
import pandas as pd

import store as S
import verify as V

SIGN = {"오름": 1, "내림": -1}


def history(px):
    """채점이 끝난 카드에서 (누가, 예상, 실제) 줄."""
    rows = []
    for c in S.cards("뉴스") + S.cards("사례"):
        for who in ("대표님", "손기자님"):
            df = V.card(px, c, who=who)
            if df.empty:
                continue
            d = df[(df["거래일"] == 20) & (df["상태"] == "끝")]
            f = SIGN.get(c.get("방향" if who == "대표님" else "손기자님방향"), 0)
            for _, r in d.iterrows():
                rows.append({"카드": c.id, "누가": who, "종목": r["종목"], "예상": f, "실제": float(np.sign(r["초과수익"]))})
    return pd.DataFrame(rows)


def weights(px):
    h = history(px)
    if h.empty or set(h["누가"]) != {"대표님", "손기자님"}:
        return {"대표님": 0.5, "손기자님": 0.5}, "단순 평균(채점된 예상이 아직 없음, Clemen 1989)", h
    mse = h.assign(e=(h["예상"] - h["실제"]) ** 2).groupby("누가")["e"].mean()
    if (mse == 0).any():
        return {"대표님": 0.5, "손기자님": 0.5}, "단순 평균(오차 0인 쪽이 있어 나눌 수 없음, Clemen 1989)", h
    inv = 1 / mse
    w = (inv / inv.sum()).to_dict()
    n = h.groupby("누가").size().to_dict()
    return w, f"Bates·Granger 가중(평균 제곱 오차 대표님 {mse['대표님']:.2f}·{n['대표님']}건, 손기자님 {mse['손기자님']:.2f}·{n['손기자님']}건)", h


def combined(px, c):
    w, how, _ = weights(px)
    mine = {t.strip() for t in c.get("관련", "").split(",") if t.strip()}
    his = {t.strip() for t in c.get("손기자님관련", "").split(",") if t.strip()}
    out = []
    for t in sorted(mine | his):
        f1 = SIGN.get(c.get("방향"), 0) if t in mine else 0
        f2 = SIGN.get(c.get("손기자님방향"), 0) if t in his else 0
        v = w["대표님"] * f1 + w["손기자님"] * f2
        out.append(f"  {t}: 대표님 {f1:+d} × {w['대표님']:.2f} + 손기자님 {f2:+d} × {w['손기자님']:.2f} = {v:+.2f}"
                   f" → {'오름' if v > 0 else ('내림' if v < 0 else '방향 없음')}")
    return f"합치는 방법: {how}\n" + "\n".join(out)
