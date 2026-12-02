"""센터 지표 검증 — 알파렌즈(alphalens-reloaded) (의장 12/1 19:58 "그런 수단을 통해서 검증이란 걸 해봐라").

무엇을: 차트 지표 C01~C10(차트센터 analysis/chart/chart.py와 같은 식), 밸류 지표 V01~V11(analysis/value/value.py 그대로,
       공시일 기준으로 그날 알 수 있던 재무만)이 뒤따른 1·5·20거래일 수익률을 맞혔는가.
어떻게: 달마다 마지막 거래일에 지표를 계산 → 알파렌즈 get_clean_factor_and_forward_returns(5분위)
       → 정보계수(지표 순위와 뒤 수익률 순위의 스피어만 상관) 평균·t값, 5분위(가장 높은 묶음) − 1분위 수익률 차.
범위: 최근 10년, 유니버스 개별주, 미국·한국 따로(의장 11/28 "완전 다른 시장").
판정은 하지 않음. 표준 기준 방향(예: RSI 낮을수록 반등 = 정보계수 음수 기대)과 결과 부호를 나란히 적기만 함.

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/verify/factor_check.py --out out
"""
import argparse
import os
import sys
import warnings

import numpy as np
import pandas as pd

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("", "report", "value", "chart"):
    sys.path.insert(0, os.path.join(A, d))
import a4  # noqa: E402
import chart as CHART  # noqa: E402
import drive as DR  # noqa: E402
import rules as R  # noqa: E402
import value as VALUE  # noqa: E402

warnings.filterwarnings("ignore")
PERIODS = (1, 5, 20)
YEARS = 10
# 표준 기준에서 '값이 클수록 뒤 수익이 좋다'면 +1, '작을수록 좋다'면 −1 (chart.py RULES·value.py RULES 글 그대로 옮김)
EXPECT = {"C01": -1, "C02": 1, "C03": -1, "C04": -1, "C05": 1, "C06": 1, "C07": 1, "C08": 1, "C09": 1, "C10": 1, "C13": 1,
          "V01": -1, "V02": 1, "V03": 1, "V04": 1, "V05": -1, "V06": 1, "V07": -1, "V08": 1, "V09": 1, "V10": 1, "V11": 1}
NAME = {no: nm for no, nm, _, _ in CHART.RULES + VALUE.RULES}


def chart_factors(C, H, L, V, days):
    """차트 지표를 날마다(넓은 표) 계산 → {번호: 날짜×종목}, chart.one과 같은 식.
    다른 시장 휴장일 줄은 빼고, 창의 90%만 있어도 계산(종목별 휴장 하루로 빈칸이 되지 않게)."""
    out = {"C01": CHART.rsi(C)}
    macd = C.ewm(span=12, adjust=False).mean() - C.ewm(span=26, adjust=False).mean()
    out["C02"] = (macd - macd.ewm(span=9, adjust=False).mean()) / C * 100
    m, s = C.rolling(20, min_periods=18).mean(), C.rolling(20, min_periods=18).std()
    out["C03"] = (C - (m - 2 * s)) / (4 * s)
    lo, hi = L.rolling(14, min_periods=12).min(), H.rolling(14, min_periods=12).max()
    out["C04"] = ((C - lo) / (hi - lo) * 100).rolling(3, min_periods=2).mean()
    out["C05"] = (C.rolling(50, min_periods=45).mean() / C.rolling(200, min_periods=180).mean() - 1) * 100
    mo = C.resample("ME").last()
    out["C06"] = ((mo / mo.rolling(5, min_periods=4).mean() - 1) * 100).reindex(C.index, method="ffill")   # 달 끝에서만 씀
    out["C07"] = (C / C.rolling(252, min_periods=226).max() - 1) * 100
    out["C08"] = (C.shift(21) / C.shift(252) - 1) * 100
    obv = (V.fillna(0) * np.sign(C.diff().fillna(0))).cumsum()
    out["C09"] = (obv - obv.shift(20)) / (V.rolling(20, min_periods=18).mean() * 20) * 100
    n = pd.Series([120 if str(t).endswith((".KS", ".KQ")) else 150 for t in C.columns], index=C.columns)
    out["C10"] = pd.concat({t: (C[t] / C[t].rolling(int(n[t]), min_periods=int(n[t] * 0.9)).mean() - 1) * 100 for t in C.columns}, axis=1)
    out["C13"] = (C / C.rolling(200, min_periods=180).mean() - 1) * 100
    return {k: v.reindex(days) for k, v in out.items()}


def value_factors(F, C, DIV, tickers, days, kr):
    """밸류 지표 → {번호: 날짜×종목}. 그날까지 공시된 분기만(공시일 ≤ 날짜)."""
    rows = []
    F = F.copy()
    F["공시일"] = pd.to_datetime(F["공시일"], errors="coerce")
    for t in tickers:
        key = t if kr else t.replace("-", ".")
        x = F[F["ticker"] == key]
        if x.empty and not kr:
            x = F[F["ticker"] == t]
        if x.empty or t not in C:
            continue
        c = C[t]
        for d in days:
            xx = x[x["공시일"] <= d]
            if xx.empty or pd.isna(c.get(d)):
                continue
            q = xx.sort_values("공시일").pivot_table(index="분기말", columns="항목", values="값", aggfunc="last")
            q.index = pd.to_datetime(q.index)
            r = VALUE.one(q.sort_index(), c[d], VALUE.div_ttm(DIV, t, d))
            if r:
                r = {k: v for k, v in r.items() if k.startswith("V") and " " not in k}
                rows.append(dict(r, 날짜=d, 종목=t))
    D = pd.DataFrame(rows)
    if D.empty:
        return {}
    return {k: D.pivot(index="날짜", columns="종목", values=k).astype(float) for k in D.columns if k.startswith("V")}


def check(fac, prices):
    """알파렌즈 → 표 한 줄"""
    import alphalens as al
    f = fac.stack().dropna()
    f.index.names = ["date", "asset"]
    f = f[np.isfinite(f)]
    if f.empty or f.groupby(level=0).size().median() < 10:
        return None
    # 같은 값이 많은 지표(F점수 0~9 등)는 묶음 나누기가 안 되므로 묶음은 순위로, 정보계수는 원래 값으로
    fr = f.groupby(level=0).rank(method="first")
    fd = al.utils.get_clean_factor_and_forward_returns(fr, prices, quantiles=5, periods=PERIODS, max_loss=0.6)
    fd["factor"] = f.reindex(fd.index)
    ic = al.performance.factor_information_coefficient(fd)
    mq, _ = al.performance.mean_return_by_quantile(fd, by_date=False)
    out = {"표본 달": int(ic.shape[0]), "종목 수(달 평균)": float(fd.groupby(level=0).size().mean())}
    for p in ic.columns:
        n = len(ic[p].dropna())
        out[f"IC {p}"] = ic[p].mean()
        out[f"t {p}"] = ic[p].mean() / ic[p].std() * np.sqrt(n) if n > 1 and ic[p].std() else np.nan
        out[f"5-1 {p}"] = (mq.loc[5, p] - mq.loc[1, p]) * 100 if {1, 5} <= set(mq.index) else np.nan
    return out


def run(market, C, H, L, V, F, DIV, tickers):
    C = C[[t for t in tickers if t in C]].dropna(how="all")   # 이 시장이 쉬는 날(다른 시장만 연 날) 줄은 뺌
    end = C.dropna(how="all").index[-1]
    start = end - pd.DateOffset(years=YEARS)
    Cw = C[C.index >= start - pd.DateOffset(years=3)]   # 109주선·200일선 계산용 앞 자료
    days = Cw[Cw.index >= start].groupby(Cw[Cw.index >= start].index.to_period("M")).apply(lambda x: x.index[-1]).tolist()
    days = [d for d in days if d <= end - pd.Timedelta(days=35)]   # 20거래일 뒤 수익이 있는 달만
    print(f"[{market}] 종목 {C.shape[1]}개, 달 {len(days)}개 ({days[0]:%Y-%m} ~ {days[-1]:%Y-%m})")
    facs = chart_factors(Cw, H.reindex(columns=Cw.columns).reindex(Cw.index), L.reindex(columns=Cw.columns).reindex(Cw.index),
                         V.reindex(columns=Cw.columns).reindex(Cw.index), days)
    if F is not None:
        facs.update(value_factors(F, Cw, DIV, list(Cw.columns), days, market == "한국"))
    prices = Cw[Cw.index >= start]
    rows = []
    for no in sorted(facs, key=lambda k: (k[0] != "C", int(k[1:]))):
        try:
            r = check(facs[no], prices)
        except Exception as e:  # noqa: BLE001
            print(f"[{market} {no}] 실패: {e}")
            r = None
        if r:
            rows.append(dict(r, 시장=market, 번호=no, 이름=NAME.get(no, no), 기대=EXPECT.get(no, 0)))
            print(f"[{market} {no}] IC20 {r['IC 20D']:+.3f} t {r['t 20D']:+.2f} 5-1 {r['5-1 20D']:+.2f}%")
    return pd.DataFrame(rows)


def page(T, path, info):
    pg = a4.Page(5, "지표 검증 (알파렌즈)", info)
    pg.section("읽는 법")
    for s in ["정보계수 = 달마다 지표 순위와 20거래일 뒤 수익률 순위의 상관(스피어만), 10년 평균. 0이면 관계 없음.",
              "t값 = 정보계수 평균 ÷ 표준편차 × √달 수. 2를 넘으면(절댓값) 우연으로 보기 어려움(통계 관례 5%).",
              "5−1 = 지표가 가장 높은 20% 종목과 가장 낮은 20% 종목의 20거래일 평균 수익률 차(%포인트).",
              "기대 = 표준 기준이 말하는 방향(+ 클수록 좋음, − 작을수록 좋음). 결과 부호가 같으면 '같음'."]:
        pg.para(s, width=95, gap=0.19)
    for mk in ("미국", "한국"):
        x = T[T["시장"] == mk]
        if x.empty:
            continue
        pg.section(f"{mk} (월말마다, 20거래일 뒤)")
        rows, sty = [], []
        for _, r in x.iterrows():
            same = "같음" if np.sign(r["IC 20D"]) == r["기대"] else "반대"
            sig = abs(r["t 20D"]) >= 2
            rows.append([r["번호"], r["이름"][:20], "+" if r["기대"] > 0 else "−", R.fmt(r["IC 20D"], 3, True), R.fmt(r["t 20D"], 2, True),
                         R.fmt(r["5-1 20D"], 2, True), same + (" · 뚜렷함" if sig else ""), f"{r['표본 달']} / {r['종목 수(달 평균)']:.0f}"])
            sty.append([None, None, None, R.updown(r["IC 20D"]), {"weight": "bold"} if sig else None, R.updown(r["5-1 20D"]), None, None])
        pg.table(["번호", "이름", "기대", "정보계수", "t값", "5−1 %p", "결과", "달 / 종목"], rows,
                 [0.5, 2.0, 0.4, 0.8, 0.65, 0.75, 1.2, 0.97], styles=sty, gap=0.185)
    pg.foot("계산: analysis/verify/factor_check.py (깃허브), 도구: alphalens-reloaded(퀀토피안 알파렌즈 후속). 자료: 드라이브 가격10년_종가·고가·저가·"
            "거래량·SEC재무·DART재무·배당. 밸류는 공시일 기준(그날 알 수 있던 재무만). 판정 없음, 숫자만.")
    return pg.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    C, H, L, V = (DR.wide(f"가격10년_{k}") for k in ("종가", "고가", "저가", "거래량"))
    u = DR.long("가격10년_유니버스", dtype=str)
    u = u[u["구분"] == "개별주"]
    us = u[u["시장"] == "미국"]["yfinance 티커"].dropna().tolist()
    kr = u[u["시장"] == "한국"]["yfinance 티커"].dropna().tolist()
    try:
        DIV = DR.long("가격10년_배당")
    except Exception:  # noqa: BLE001
        DIV = None
    T = pd.concat([run("미국", C, H, L, V, DR.long("가격10년_SEC재무"), DIV, us),
                   run("한국", C, H, L, V, DR.long("가격10년_DART재무"), DIV, kr)])
    os.makedirs(a.out, exist_ok=True)
    day = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d")
    T.to_csv(os.path.join(a.out, f"{day}_지표검증_알파렌즈.csv"), index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 250)
    print(T.round(3).to_string(index=False))
    print(page(T, os.path.join(a.out, f"{day}_지표검증_알파렌즈.pdf"),
               f"최근 {YEARS}년 · 유니버스 개별주 · 미국 {len(us)}·한국 {len(kr)}종목 · 월말마다"))


if __name__ == "__main__":
    main()
