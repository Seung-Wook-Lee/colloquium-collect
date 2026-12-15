"""밸류·차트·수급·퀀트 센터 계산 (대표님 12/14 00:52~01:34 정한 목록 그대로). 드라이브 1_data 사본만 읽는다.

★대원칙 (대표님 12/14 01:37): 비어 있거나 없으면 결측치로 비워 둔다. 멈추지 않고, 다른 곳에서 찾지 않는다.

기준 원본
  밸류: 깃허브 1795d93 analysis/value/value.py (V05·V07·V09 뺌, 대표님 00:50)
  차트: 깃허브 1795d93 analysis/chart/chart.py (C01~C13 그대로) + 바닥 찾기 그래프(app/block33/turning.py, 11/22~11/23)
  수급: 미국장 먼저(CTA·자산운용사·SPDR 업종 ETF), 한국장 다음(외국인·기관·개인 일별 순매수) (대표님 01:01·01:34)
  퀀트: 깃랩 #quant_test(12/9) 2번 시계열 모멘텀, 4번 150일선(4-A 돌파·4-B 되돌림). 1번·3번은 학습 모델이라 아직 없음.
"""
import numpy as np
import pandas as pd

# ---------------------------------------------------------------- 공용
def wide(L, item):
    x = L[L["항목"] == item]
    return x.pivot_table(index="날짜", columns="티커", values="값", aggfunc="last").sort_index()


def last_ok(s):
    s = s.dropna()
    return (s.iloc[-1], s.index[-1]) if len(s) else (np.nan, None)


# ---------------------------------------------------------------- 밸류
VALUE = [("PER", "주가 ÷ 희석EPS(4분기 합), 적자면 결측", "Basu, 1977"),
         ("PBR", "시가총액 ÷ 자본", "Fama·French, 1992"),
         ("ROE", "순이익(4분기 합) ÷ 자본, %", "듀폰 분석"),
         ("매출 증가율", "매출(4분기 합) ÷ 1년 전 4분기 합 − 1, %", "표준 재무비율"),
         ("영업이익률", "영업이익 ÷ 매출(4분기 합), %", "표준 재무비율"),
         ("배당수익률", "지난 1년 주당 배당 합 ÷ 주가, %", "표준"),
         ("총이익 ÷ 총자산", "매출총이익(4분기 합) ÷ 자산, %", "Novy-Marx, 2013"),
         ("피오트로스키 F점수", "재무 건전성 9개 항목 중 맞는 수 (0~9)", "Piotroski, 2000"),
         ("상대 강도 (나스닥100)", "종목 3개월 수익률 − 나스닥100 3개월 수익률, %p (미국만)", "Levy, 1967 / Jegadeesh·Titman, 1993"),
         ("상대 강도 (SPYM)", "종목 3개월 수익률 − SPYM 3개월 수익률, %p (미국만)", "Levy, 1967 / Jegadeesh·Titman, 1993")]


def _quarters(F, t):
    x = F[F["티커"].astype(str) == t]
    if x.empty:
        return pd.DataFrame()
    q = x.pivot_table(index="날짜", columns="항목", values="값", aggfunc="last")
    q.index = pd.to_datetime(q.index.astype(str).str[:10])
    return q.sort_index()


def _ttm(q, k, lag=0):
    if k not in q:
        return np.nan
    s = q[k].dropna()
    s = s.iloc[: len(s) - lag] if lag else s
    return s.iloc[-4:].sum() if len(s) >= 4 else np.nan


def _bal(q, k, lag=0):
    if k not in q:
        return np.nan
    s = q[k].dropna()
    return s.iloc[-1 - lag] if len(s) > lag else np.nan


def _fscore(q):
    ni, ni0, cfo = _ttm(q, "순이익"), _ttm(q, "순이익", 4), _ttm(q, "영업현금흐름")
    a, a0 = _bal(q, "자산"), _bal(q, "자산", 4)
    if any(v != v for v in (ni, cfo, a)):
        return np.nan
    roa, roa0 = ni / a, (ni0 / a0 if a0 == a0 and a0 else np.nan)
    lev = lambda g: _bal(q, "장기부채", g) / _bal(q, "자산", g)
    cr = lambda g: _bal(q, "유동자산", g) / _bal(q, "유동부채", g)
    gm = lambda g: _ttm(q, "매출총이익", g) / _ttm(q, "매출", g)
    at = lambda g: _ttm(q, "매출", g) / _bal(q, "자산", g)
    tests = [roa > 0, cfo > 0, roa > roa0, cfo > ni, lev(0) < lev(4), cr(0) > cr(4),
             _bal(q, "주식수") <= _bal(q, "주식수", 4), gm(0) > gm(4), at(0) > at(4)]
    return float(sum(bool(x) for x in tests))


def _rel(c, b, n=63):
    c, b = c.dropna(), b.dropna()
    if len(c) <= n or not len(b) or b.index[0] > c.index[-1 - n]:
        return np.nan
    return ((c.iloc[-1] / c.iloc[-1 - n]) - (b.asof(c.index[-1]) / b.asof(c.index[-1 - n]))) * 100


def value(uni, F, Cl, DIV):
    rows = []
    for _, u in uni.iterrows():
        t, kr = str(u["티커"]), u["시장"] == "한국"
        q = _quarters(F, t)
        price, day = last_ok(Cl[t]) if t in Cl else (np.nan, None)
        r = {"번호": u.get("번호", ""), "티커": t, "이름": u["기업이름"], "시장": u["시장"], "구분": u["구분"]}
        if not q.empty and price == price:
            eps = _ttm(q, "희석EPS")
            sh = _ttm(q, "순이익") / eps if eps == eps and abs(eps) > 1e-9 else _bal(q, "주식수")
            if not (sh == sh and sh > 0):
                sh = _bal(q, "주식수")
            cap = price * sh if sh == sh else np.nan
            eq, sales = _bal(q, "자본"), _ttm(q, "매출")
            pos = lambda v: v if v == v and v > 0 else np.nan
            r.update({"PER": price / pos(eps), "PBR": cap / pos(eq), "ROE": _ttm(q, "순이익") / pos(eq) * 100,
                      "매출 증가율": (sales / pos(_ttm(q, "매출", 4)) - 1) * 100,
                      "영업이익률": _ttm(q, "영업이익") / pos(sales) * 100,
                      "총이익 ÷ 총자산": _ttm(q, "매출총이익") / pos(_bal(q, "자산")) * 100,
                      "피오트로스키 F점수": _fscore(q) if "자산" in q else np.nan,
                      "재무 분기": q.index[-1].strftime("%Y-%m-%d")})
        if not kr and day is not None and DIV is not None:
            d = DIV.get(t)
            paid = float(d[(d.index > day - pd.Timedelta(days=365)) & (d.index <= day)].sum()) if d is not None else 0.0
            r["배당수익률"] = paid / price * 100 if price > 0 else np.nan
        if not kr and t in Cl:
            r["상대 강도 (나스닥100)"] = _rel(Cl[t], Cl.get("^NDX", pd.Series(dtype=float)))
            r["상대 강도 (SPYM)"] = _rel(Cl[t], Cl.get("SPYM", pd.Series(dtype=float)))
        rows.append(r)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 차트
CHART = [("RSI(14일)", "30 이하 과매도 · 70 이상 과매수", "Wilder, 1978"),
         ("MACD(12·26·9일)", "MACD선 − 신호선, 종가 대비 % (0 위 = 위로 뚫은 상태)", "Appel, 1979"),
         ("볼린저 밴드 위치", "0 아래 = 아래 띠 아래 · 1 위 = 위 띠 위 (20일, 2표준편차)", "Bollinger, 2001"),
         ("스토캐스틱(14·3일)", "20 이하 과매도 · 80 이상 과매수", "Lane, 1950년대"),
         ("50일선 − 200일선", "50일선 ÷ 200일선 − 1, % (0 위 = 골든크로스 상태)", "Murphy, 1999"),
         ("5개월선 대비", "종가 ÷ 월봉 5개월 평균 − 1, %", ""),
         ("52주 최고가 대비", "종가 ÷ 52주 최고가 − 1, %", "George·Hwang, 2004"),
         ("12개월 모멘텀", "최근 1개월 뺀 12개월 수익률, %", "Jegadeesh·Titman, 1993"),
         ("OBV 20일 변화", "OBV 20일 변화 ÷ 20일 거래량, %", "Granville, 1963"),
         ("장기선 대비 (미국 150일·한국 120일)", "종가 ÷ 장기 이동평균 − 1, %", "Weinstein, 1988"),
         ("업종 안 순위", "같은 층 안 3달 수익률 순위 (1 = 가장 강함)", "Moskowitz·Grinblatt, 1999"),
         ("200일선 대비", "종가 ÷ 200일선 − 1, %", "Murphy, 1999")]


def _rsi(c, n=14):
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def _chart_one(c, h, l, v, kr):
    c = c.dropna()
    h, l, v = h.reindex(c.index).fillna(c), l.reindex(c.index).fillna(c), v.reindex(c.index)
    if len(c) < 30:
        return {}
    o = {"RSI(14일)": _rsi(c).iloc[-1]}
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    o["MACD(12·26·9일)"] = (macd - macd.ewm(span=9, adjust=False).mean()).iloc[-1] / c.iloc[-1] * 100
    m, s = c.rolling(20).mean(), c.rolling(20).std()
    o["볼린저 밴드 위치"] = ((c - (m - 2 * s)) / (4 * s)).iloc[-1]
    k = (c - l.rolling(14).min()) / (h.rolling(14).max() - l.rolling(14).min()) * 100
    o["스토캐스틱(14·3일)"] = k.rolling(3).mean().iloc[-1]
    o["50일선 − 200일선"] = (c.rolling(50).mean() / c.rolling(200).mean() - 1).iloc[-1] * 100 if len(c) >= 200 else np.nan
    mo = c.resample("ME").last()
    o["5개월선 대비"] = (c.iloc[-1] / mo.iloc[-5:].mean() - 1) * 100 if len(mo) >= 5 else np.nan
    o["52주 최고가 대비"] = (c.iloc[-1] / c.iloc[-252:].max() - 1) * 100
    o["12개월 모멘텀"] = (c.iloc[-22] / c.iloc[-253] - 1) * 100 if len(c) >= 253 else np.nan
    obv = (np.sign(c.diff()).fillna(0) * v.fillna(0)).cumsum()
    avg = v.iloc[-20:].mean()
    o["OBV 20일 변화"] = (obv.iloc[-1] - obv.iloc[-21]) / (avg * 20) * 100 if avg and avg == avg and len(obv) > 21 else np.nan
    n = 120 if kr else 150
    o["장기선 대비 (미국 150일·한국 120일)"] = (c.iloc[-1] / c.iloc[-n:].mean() - 1) * 100 if len(c) >= n else np.nan
    o["200일선 대비"] = (c.iloc[-1] / c.iloc[-200:].mean() - 1) * 100 if len(c) >= 200 else np.nan
    o["3달"] = (c.iloc[-1] / c.iloc[-64] - 1) * 100 if len(c) > 64 else np.nan
    o["기준일"] = c.index[-1].strftime("%Y-%m-%d")
    return o


def chart(uni, Cl, Hi, Lo, Vo):
    rows = []
    for _, u in uni.iterrows():
        t = str(u["티커"])
        r = {"티커": t, "이름": u["기업이름"], "시장": u["시장"], "구분": u["구분"], "층": str(u["번호"]).split("-")[0]}
        if t in Cl:
            r.update(_chart_one(Cl[t], Hi.get(t, Cl[t]), Lo.get(t, Cl[t]), Vo.get(t, pd.Series(dtype=float)), u["시장"] == "한국"))
        rows.append(r)
    T = pd.DataFrame(rows)
    if "3달" in T:
        T["업종 안 순위"] = T.groupby("층")["3달"].rank(ascending=False)
        T["업종 안 수"] = T.groupby("층")["3달"].transform("count")
    return T


# ---------------------------------------------------------------- 수급
FLOW_US = [("CTA", "추세 추종 펀드 포지션 추정(σ), −3σ 이하 = 많이 판 상태", "깃랩 cta.py (가격 추세 재현)"),
           ("자산운용사 순매수 비율", "CFTC E-mini S&P500 자산운용사 (매수−매도)÷(매수+매도), %", "CFTC 보고서(주 1번)"),
           ("SPDR 업종 ETF 방어 대 성장", "방어(XLP·XLU·XLV) ÷ 성장(XLK·XLY·XLC) 가격 비율의 20일 변화, % (오르면 방어로 쏠림)", "자금 유입 자료가 없어 가격 비율로 봄"),
           ("미국 공매도 잔고 일수", "공매도 잔고 ÷ 하루 평균 거래량", "FINRA — 드라이브에 자료 없음"),
           ("미국 공매도 잔고 증감", "이번 ÷ 지난 결제일 − 1, %", "FINRA — 드라이브에 자료 없음"),
           ("미국 ETF 좌수", "상장 좌수 20일 변화, %", "드라이브에 자료 없음"),
           ("지수 국면 (수익이 높았던·낮았던 국면)", "S&P500·나스닥100·코스피 날마다 수익률로 하방 편차(로그)·소르티노 비율(반감기 5·10·21일) 6개를 만들어 "
            "점프 모델로 두 국면으로 나눔, 국면이 바뀔 때 벌점 λ=50. 수익이 높았던 쪽과 낮았던 쪽으로 이름 붙임", "Shu·Yu·Mulvey 2024, jumpmodels 패키지(Apache-2.0)")]
FLOW_KR = [("한국 외국인 순매수", "일별 순매수 금액(백만원)"), ("한국 기관 순매수", "일별 순매수 금액(백만원)"),
           ("한국 개인 순매수", "일별 순매수 금액(백만원)"), ("한국 외국인·기관 동시 순매수", "외국인·기관이 함께 산 종목"),
           ("한국 ETF 좌수", "드라이브에 자료 없음"), ("한국 공매도", "드라이브에 자료 없음")]
DEF, GRO = ["XLP", "XLU", "XLV"], ["XLK", "XLY", "XLC"]
# 한투 가격은 분할 전후가 그대로 이어짐 → 분할 전 가격을 나눠 맞춤 (State Street 2025-11-20 발표, 2025-12-05부터 2대1)
SPLIT = {"XLK": ("2025-12-05", 2), "XLY": ("2025-12-05", 2), "XLU": ("2025-12-05", 2)}


REGIME_IX = [("^GSPC", "S&P500"), ("^NDX", "나스닥100"), ("^KS11", "코스피")]
HLS, LAMBDA = (5, 10, 21), 50.0


def regime(Cl):
    """지수마다 강세(1)·약세(0) 국면. 지수 자료가 없으면 그 지수만 결측(빈 Series)."""
    from jumpmodels.jump import JumpModel
    from jumpmodels.preprocess import DataClipperStd, StandardScalerPD
    out = {}
    for t, nm in REGIME_IX:
        c = Cl[t].dropna() if t in Cl else pd.Series(dtype=float)
        if len(c) < 300:
            out[nm] = pd.Series(dtype=float)
            continue
        r = np.log(c).diff().dropna()
        f = {}
        for h in HLS:
            dd = np.sqrt((r.clip(upper=0) ** 2).ewm(halflife=h).mean())
            f[f"dd_{h}"] = np.log(dd)
            f[f"sortino_{h}"] = r.ewm(halflife=h).mean() / dd
        X = pd.DataFrame(f).replace([np.inf, -np.inf], np.nan).dropna()
        X = StandardScalerPD().fit_transform(DataClipperStd(mul=3.0).fit_transform(X))
        jm = JumpModel(n_components=2, jump_penalty=LAMBDA, random_state=0)
        jm.fit(X, ret_ser=r.reindex(X.index), sort_by="cumret")   # 0 = 누적 수익 높은 쪽(강세)
        out[nm] = (jm.predict_online(X) == 0).astype(float)
    return out


def flow(uni, L, Cl, cta_df, ratio):
    out = {"cta": cta_df["CTA σ"] if cta_df is not None and len(cta_df) else pd.Series(dtype=float), "ratio": ratio}
    out["regime"] = regime(Cl)
    out["ix"] = {nm: Cl[t].dropna() for t, nm in REGIME_IX if t in Cl}
    E = Cl.reindex(columns=DEF + GRO).copy()
    for t, (day, k) in SPLIT.items():
        E.loc[E.index < day, t] /= k
    d, g = E[DEF], E[GRO]
    if d.notna().any().all() and g.notna().any().all():
        dg = (d / d.bfill().iloc[0]).mean(axis=1, skipna=False) / (g / g.bfill().iloc[0]).mean(axis=1, skipna=False)
        out["dg"] = dg.dropna()
    else:
        out["dg"] = pd.Series(dtype=float)
    K = L[L["항목"].isin(["외국인 순매수(백만원)", "기관 순매수(백만원)", "개인 순매수(백만원)"])]
    out["kr_day"] = None
    out["kr_stock"] = pd.DataFrame()
    out["kr_per"] = {}
    if len(K):
        day = K["날짜"].max()
        out["kr_day"] = day
        x = K[K["날짜"] == day].pivot_table(index="티커", columns="항목", values="값", aggfunc="last")
        x.columns = [c.split(" ")[0] for c in x.columns]
        mk = x.reindex(["KOSPI", "KOSDAQ"]).dropna(how="all")
        # 시장별 외국인·기관·개인 순매수 합: 1일·1주일·1개월·1년 (대표님 12/14 16:04). 자료가 그 기간보다 짧으면 있는 날만 더하고 날 수를 적음
        H = K[K["티커"].isin(["KOSPI", "KOSDAQ"])].pivot_table(index=["티커", "날짜"], columns="항목", values="값", aggfunc="last")
        H.columns = [c.split(" ")[0] for c in H.columns]
        per = {}
        for m in ("KOSPI", "KOSDAQ"):
            if m not in H.index.get_level_values(0):
                continue
            h = H.loc[m].sort_index()
            for nm, since in (("1일", day), ("1주일", day - pd.Timedelta(days=7)), ("1개월", day - pd.DateOffset(months=1)), ("1년", day - pd.DateOffset(years=1))):
                w = h[h.index >= since] if nm == "1일" else h[h.index > since]
                full = nm == "1일" or h.index.min() <= since
                per[(m, nm)] = (w.sum(min_count=1), len(w), full)
        out["kr_per"] = per
        st = x.drop(index=mk.index, errors="ignore")
        names = dict(zip(uni["티커"].astype(str), uni["기업이름"]))
        st.insert(0, "이름", [names.get(t, t) for t in st.index])
        out["kr_stock"] = st
    return out


# ---------------------------------------------------------------- 퀀트
QUANT = [("1 Momentum Transformer", "학습 모델 — 아직 학습 전"),
         ("2 시계열 모멘텀", "지난 12개월(252거래일) 수익률 > 0 이면 매수 (Moskowitz·Ooi·Pedersen, 2012)"),
         ("3 차트 그림 CNN", "학습 모델 — 아직 학습 전"),
         ("4-A 150일선 돌파", "어제 종가 ≤ 150일선, 오늘 종가 > 150일선 → 당일 매수"),
         ("4-B 150일선 되돌림(2%)", "돌파 뒤 150일선 아래 마감 없이 저가가 선 +2% 안에 닿은 뒤, 종가가 전날보다 오른 날 매수")]


def _ma150(C, L):
    M = C.rolling(150, min_periods=150).mean()
    A = (C.shift(1) <= M.shift(1)) & (C > M)
    B = pd.DataFrame(False, index=C.index, columns=C.columns)
    for t in C.columns:
        c, lo, m, a = C[t].values, L[t].reindex(C.index).values, M[t].values, A[t].values
        alive = touched = False
        o = np.zeros(len(c), bool)
        for i in range(1, len(c)):
            if np.isnan(m[i]) or np.isnan(c[i]):
                continue
            if c[i] < m[i]:
                alive = touched = False
                continue
            if a[i]:
                alive, touched = True, False
                continue
            if not alive:
                continue
            if touched and c[i] > c[i - 1]:
                o[i] = True
                touched = False
            if not np.isnan(lo[i]) and lo[i] <= m[i] * 1.02:
                touched = True
        B[t] = o
    return A, B, M


def quant(uni, Cl, Lo):
    ts = [str(t) for t in uni["티커"] if str(t) in Cl]
    rows = []
    for mkt in ("미국", "한국"):
        tk = [t for t in ts if uni.set_index(uni["티커"].astype(str)).loc[t, "시장"] == mkt]
        if not tk:
            continue
        C = Cl[tk].dropna(how="all")
        C = C.ffill(limit=3).where(C.notna() | C.ffill().notna())
        Lw = Lo.reindex(index=C.index, columns=tk)
        A, B, M = _ma150(C, Lw)
        mom = C / C.shift(252) - 1
        names = dict(zip(uni["티커"].astype(str), uni["기업이름"]))
        for t in tk:
            c = C[t].dropna()
            if c.empty:
                continue
            d = c.index[-1]
            on_a = A[t].loc[:d]
            on_b = B[t].loc[:d]
            last_a = on_a[on_a].index.max() if on_a.any() else None
            last_b = on_b[on_b].index.max() if on_b.any() else None
            rows.append({"티커": t, "이름": names.get(t, t), "시장": mkt, "기준일": d.strftime("%Y-%m-%d"),
                         "2 시계열 모멘텀": (np.nan if pd.isna(mom[t].get(d)) else float(mom[t].get(d) > 0)),
                         "12개월 수익률": mom[t].get(d) * 100 if pd.notna(mom[t].get(d)) else np.nan,
                         "150일선 대비": (c.iloc[-1] / M[t].get(d) - 1) * 100 if pd.notna(M[t].get(d)) else np.nan,
                         "4-A 오늘": float(bool(A[t].get(d))) if pd.notna(M[t].get(d)) else np.nan,
                         "4-B 오늘": float(bool(B[t].get(d))) if pd.notna(M[t].get(d)) else np.nan,
                         "4-A 마지막": last_a.strftime("%Y-%m-%d") if last_a is not None else "",
                         "4-B 마지막": last_b.strftime("%Y-%m-%d") if last_b is not None else ""})
    return pd.DataFrame(rows)
