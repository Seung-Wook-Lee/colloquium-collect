"""5. 퀀트센터 — 22개 모델이 종목마다 따로 판정(매수·중립·매도). 서로 합치지 않음 (대표 12/4 "22개의 독립적인 평가").

이전 Q01(S&P 500 주봉 묶음)·Q02(RSI 강세 다이버전스)는 대표 12/4 지시로 지움.

모델 번호 = Q01~Q22 (회의 창에서 정한 순서). 논문에 적힌 정의를 그대로 코드로 옮긴 것만 '구현'이고,
딥러닝·강화학습처럼 따로 학습이 필요한 모델은 '준비 중'(공개 코드 주소를 함께 적음).

자료: 드라이브 가격10년_종가·시가·EPS (11/30까지 고정 파일 + 하루치, analysis/drive.py). 한 실행에 파일마다 한 번만 받음.
시장 나누기: .KS·.KQ = 한국(기준 TIGER 200 102110.KS, 없으면 ^KS11), .T = 일본(^N225), 나머지 = 미국(SPYM, 없으면 ^GSPC).
판정 방식:
- 횡단면(CS) 모델: 같은 시장 안 순위 상위 1/3 = 매수, 하위 1/3 = 매도, 가운데 = 중립 (논문의 3분위 포트폴리오).
- 시계열(TS) 모델: 논문의 부호 규칙(예: 12개월 수익률 > 0 = 매수).
검증(validate): 2019-01 ~ 마지막 달, 달마다 마지막 거래일 점수와 다음 21거래일 '기준 대비 초과수익'의 순위 상관(IC, Spearman).
통과 = IC 평균의 t값 ≥ 2 그리고 승률(한 달 뒤 매수 = 올랐으면 승, 매도 = 내렸으면 승, 지수 비교 없음) > 50%. 시장별로 따로.
"""
import numpy as np
import pandas as pd

OOS = "2019-01-01"
H = 21   # 다음 21거래일(약 한 달)
BENCH = {"한국": ["102110.KS", "^KS11"], "미국": ["SPYM", "^GSPC"], "일본": ["1306.T", "^N225"]}

# (번호, 이름, 기준·계산, 출처, 구현 여부, 방식)
MODELS = [
    ("Q01", "Momentum Transformer", "LSTM + 시간 어텐션이 60일 자료로 포지션(−1~1)을 내고, 손실 = −샤프 비율. 2019년 전 학습", "Wood·Roberts·Zohren 2022, github.com/kieranjwood/trading-momentum-transformer (MIT)", True, "학습"),
    ("Q02", "시계열 모멘텀(TSMOM)", "지난 12개월 수익률 > 0 매수, < 0 매도. 점수 = 12개월 수익률 ÷ 연 변동성", "Moskowitz·Ooi·Pedersen 2012, JFE", True, "TS"),
    ("Q03", "동적 모멘텀", "12-1개월 모멘텀 순위 × 가중치(약세장·시장 분산으로 예측한 모멘텀 기대수익 ÷ 모멘텀 분산). 가중치가 음수면 순위를 뒤집음", "Daniel·Moskowitz 2016, JFE", True, "CS"),
    ("Q04", "차트 그림 CNN", "20일 OHLC·이동평균·거래량 그림(64×60)을 CNN(논문 I20 구조)으로 읽어 21일 뒤 기준보다 오를 확률. 2019년 전 학습", "Jiang·Kelly·Xiu 2023, JF; github.com/lich99/Stock_CNN", True, "학습"),
    ("Q05", "Kronos", "사전학습 모델(Kronos-mini)이 128일 봉으로 21일 뒤 종가를 예측 → 예측 수익률. 학습 없음 (석 달마다 + 오늘)", "Shi 외 2025, github.com/shiyu-coder/Kronos (MIT)", True, "학습"),
    ("Q06", "통계적 점프 모델", "하방 편차·소르티노 비율(반감기 5·10·21일)로 강세·약세 국면 구분. 강세 = 매수, 약세 = 매도", "Shu·Yu·Mulvey 2024, jumpmodels 패키지(Apache-2.0)", True, "TS"),
    ("Q07", "수익률 계절성", "같은 달의 지난 10년 평균 수익률 − 다른 달 평균", "Keloharju·Linnainmaa·Nyberg 2016, JF", True, "CS"),
    ("Q08", "변동성 조절", "비중 = (1 ÷ 지난달 실현분산) ÷ 그 값의 3년 평균. 1 이상 매수, 1 미만 매도", "Moreira·Muir 2017, JF", True, "TS"),
    ("Q09", "MAX(복권 주식)", "지난 21거래일 하루 최대 수익률이 낮을수록 좋음", "Bali·Cakici·Whitelaw 2011, JFE", True, "CS"),
    ("Q10", "Frog-in-the-pan", "12-1개월 수익률 순위와 정보 불연속성 ID = 부호(수익률) × (하락일 비율 − 상승일 비율). ID 하위 절반에서 수익률 상위 1/3 매수, 하위 1/3 매도", "Da·Gurun·Warachka 2014, RFS", True, "CS"),
    ("Q11", "밤사이 수익률", "지난 12개월 밤사이(전일 종가→시가) 수익률 합", "Lou·Polk·Skouras 2019, JFE", True, "CS"),
    ("Q12", "이익 모멘텀(SUE)", "(EPS − 1년 전 EPS) ÷ 그 변화의 2년 표준편차", "Novy-Marx 2015, NBER w20984", True, "CS"),
    ("Q13", "DoubleEnsemble", "LightGBM 6개를 표본 무게 다시 주기·특성 고르기로 쌓음. 특성 = qlib Alpha158 일부 60개. 2019년 전 학습", "Zhang 외 2020, ICDM; microsoft/qlib (MIT)", True, "학습"),
    ("Q14", "MASTER", "시장 정보 문 → 종목 안 시간 어텐션 → 종목 사이 어텐션. 2019년 전 학습", "Li 외 2024, AAAI; github.com/SJTU-DMTai/MASTER", True, "학습"),
    ("Q15", "StockMixer", "MLP로 지표 섞기 → 여러 크기 시간 섞기 → 종목 섞기(숨은 시장 상태 8개). 2019년 전 학습", "Fan·Shen 2024, AAAI; github.com/SJTU-DMTai/StockMixer", True, "학습"),
    ("Q16", "Adv-ALSTM", "어텐션 LSTM + 잠재 표현에 적대적 흔들림을 더한 학습. 2019년 전 학습", "Feng 외 2019, IJCAI; github.com/fulifeng/Adv-ALSTM", True, "학습"),
    ("Q17", "THGNN", "GRU 시간 인코더 + 60일 상관 그래프(양·음 관계 따로) 어텐션. 2019년 전 학습", "Xiang 외 2022, CIKM; github.com/finint/THGNN", True, "학습"),
    ("Q18", "BAB(낮은 베타)", "베타 = 5년 상관(3일 수익률) × 1년 변동성 비율, 0.6×베타 + 0.4로 줄임. 낮을수록 좋음", "Frazzini·Pedersen 2014, JFE", True, "CS"),
    ("Q19", "AlphaGen 방식", "공식 알파 후보 60개를 2019년 전 IC로 평가해 상위 10개를 묶고 무게를 맞춤. 원 논문의 강화학습 생성 대신 후보 전부 평가(대체)", "Yu 외 2023, KDD; github.com/RL-MLDM/alphagen", True, "학습"),
    ("Q20", "FinRL 방식", "PPO 에이전트(stable-baselines3, FinRL이 쓰는 것)가 사기·안 사기를 고름, 보상 = 다음 날 초과수익. 점수 = 살 확률", "Liu 외 2020, github.com/AI4Finance-Foundation/FinRL (MIT)", True, "학습"),
    ("Q21", "JPX 대회 상위 해법 방식", "1등 코드는 공개 안 됨 → 공개 상위 해법이 쓴 LightGBM 순위 학습(lambdarank)으로 날마다 종목 순위", "Kaggle JPX Tokyo Stock Exchange Prediction 2022", True, "학습"),
    ("Q22", "M6 대회 투자 1등(AutoTS)", "AutoTS가 여러 시계열 모델 중 검증으로 고른 모델로 21일 뒤 가격 예측 → 예측 수익률 (석 달마다 + 오늘)", "Catlin, M6 Financial Forecasting 2023; github.com/winedarksea/AutoTS (MIT)", True, "학습"),
]
RULES = [(n, a, b, c) for n, a, b, c, _, _ in MODELS]   # 6. 기타 기준표용
NAME = {m[0]: m[1] for m in MODELS}
DONE = [m[0] for m in MODELS if m[4]]
ML = [m[0] for m in MODELS if m[5] == "학습"]   # analysis/quant/ml.py가 학습·예측해 드라이브 모델_Qxx.csv로 남김
ML_TPL = {"Q04": "21일 뒤 기준보다 오를 확률 {:.0f}%", "Q05": "예측 21일 수익률 {:+.1f}%", "Q22": "예측 21일 수익률 {:+.1f}%",
          "Q20": "살 확률 {:.0f}%"}


def market(t):
    t = str(t)
    if t.endswith((".KS", ".KQ")):
        return "한국"
    if t.endswith(".T"):
        return "일본"
    return "미국"


def bench(C, mk):
    for b in BENCH[mk]:
        if b in C and C[b].dropna().size > 500:
            return C[b]
    return None


def stocks(C):
    return [c for c in C.columns if not str(c).startswith("^")]


def cs_rank(S, cols):
    """시장 안 순위(0~1). 같은 날 3종목 이상일 때만."""
    X = S[cols]
    R = X.rank(axis=1, pct=True)
    return R.where(X.notna().sum(axis=1) >= 3, axis=0)


def terciles(R):
    J = pd.DataFrame(0.0, index=R.index, columns=R.columns)
    J[R >= 2 / 3] = 1
    J[R <= 1 / 3] = -1
    return J.where(R.notna())


# ---------------- 모델 점수 (높을수록 좋음) ----------------
def q02(C, ret, **_):
    r12 = C / C.shift(252) - 1
    vol = ret.ewm(com=60, min_periods=60).std() * np.sqrt(252)
    S = r12 / vol
    J = np.sign(r12).where(r12.notna())
    return S, J, r12 * 100, "12개월 수익률 {:+.1f}%"


def q03(C, ret, mk, B, **_):
    mom = C.shift(21) / C.shift(252) - 1
    S, J, W_ = [], [], []
    for m, cols in mk.items():
        R = cs_rank(mom, cols)
        lag = R.shift(1)
        wml = ret[cols].where(lag >= 0.7).mean(axis=1) - ret[cols].where(lag <= 0.3).mean(axis=1)
        b = B[m]
        if b is None:
            continue
        br = b.pct_change(fill_method=None)
        me = C.index.to_series().groupby(C.index.to_period("M")).max()
        bear = (b / b.shift(504) - 1 < 0).astype(float).reindex(me.values)
        var_m = (br.rolling(126, min_periods=100).var() * 252).reindex(me.values)
        x = (bear * var_m).values
        y = wml.groupby(C.index.to_period("M")).sum().shift(-1).values   # 다음 달 WML
        wvar = (wml.rolling(126, min_periods=100).var() * 21).reindex(me.values).values
        w = np.full(len(me), np.nan)
        for i in range(36, len(me)):   # 그 달까지 알던 것만으로 회귀(확장 창)
            xs, ys = x[:i], y[:i]
            ok = np.isfinite(xs) & np.isfinite(ys)
            if ok.sum() < 36 or not np.isfinite(x[i]) or not np.isfinite(wvar[i]) or wvar[i] <= 0:
                continue
            try:
                g1, g0 = np.polyfit(xs[ok], ys[ok], 1)
            except np.linalg.LinAlgError:
                continue
            w[i] = (g0 + g1 * x[i]) / wvar[i]
        wd = pd.Series(w, index=me.values).reindex(C.index).ffill()
        sgn = np.sign(wd)
        Rs = (R - 0.5).mul(sgn, axis=0)
        S.append(Rs)
        J.append(terciles(Rs + 0.5))
        W_.append(pd.DataFrame({c: wd for c in cols}))
    return pd.concat(S, axis=1), pd.concat(J, axis=1), pd.concat(W_, axis=1), "동적 가중치 {:+.2f}"


def q06(C, ret, **_):
    from jumpmodels.jump import JumpModel
    from jumpmodels.preprocess import DataClipperStd, StandardScalerPD
    S = pd.DataFrame(index=C.index, columns=C.columns, dtype=float)
    for t in C.columns:
        r = np.log(C[t]).diff().dropna()
        if len(r) < 600:
            continue
        f = {}
        for h in (5, 10, 21):
            m = r.ewm(halflife=h).mean()
            dd = np.sqrt((r.clip(upper=0) ** 2).ewm(halflife=h).mean())
            f[f"r{h}"], f[f"d{h}"], f[f"s{h}"] = m, np.log(dd), m / dd
        X = pd.DataFrame(f).replace([np.inf, -np.inf], np.nan).iloc[21:].dropna()
        tr = X.loc[:pd.Timestamp(OOS) - pd.Timedelta(days=1)]
        if len(tr) < 750:          # 2019년 전 자료가 3년이 안 되면 앞 절반으로 학습(그 뒤만 판정)
            tr = X.iloc[:len(X) // 2]
        try:
            cl, sc = DataClipperStd(mul=3.0), StandardScalerPD()
            jm = JumpModel(n_components=2, jump_penalty=50.0)
            jm.fit(sc.fit_transform(cl.fit_transform(tr)), r.reindex(tr.index), sort_by="cumret")
            lab = pd.Series(jm.predict_online(sc.transform(cl.transform(X))), index=X.index)
        except Exception as e:  # noqa: BLE001
            print(f"[Q06] {t} 학습 못함 ({type(e).__name__})")
            continue
        mu = r.reindex(tr.index).groupby(lab.reindex(tr.index)).mean()   # 학습 기간 평균 수익률 높은 국면 = 강세
        bull = mu.idxmax()
        S.loc[lab.index[lab.index > tr.index[-1]], t] = np.where(lab[lab.index > tr.index[-1]] == bull, 1.0, -1.0)
    return S, S.copy(), S, "{:+.0f} (1 = 강세 국면, −1 = 약세 국면)"


def q07(C, **_):
    me = C.groupby(C.index.to_period("M")).last()
    R = me / me.shift(1) - 1                     # 달 수익률, 인덱스 = 그 달
    same = pd.concat([R.shift(12 * k) for k in range(1, 11)]).groupby(level=0).mean()
    allm = pd.concat([R.shift(j) for j in range(2, 121) if j % 12]).groupby(level=0).mean()
    cnt = pd.concat([R.shift(12 * k).notna() for k in range(1, 11)]).groupby(level=0).sum()
    Sm = (same - allm).where(cnt >= 3)
    tgt = (C.index + pd.offsets.BDay(10)).to_period("M")   # 앞으로 열흘 뒤가 속한 달을 맞힘
    S = Sm.reindex(tgt)
    S.index = C.index
    return S, None, S * 100, "그 달 평균 − 다른 달 평균 {:+.2f}%p"


def q08(C, ret, **_):
    inv = 1 / ret.rolling(21, min_periods=15).var()
    w = inv / inv.rolling(756, min_periods=252).mean()
    J = pd.DataFrame(np.where(w >= 1, 1.0, -1.0), index=w.index, columns=w.columns).where(w.notna())
    return np.log(w), J, w, "비중 {:.2f}배"


def q09(C, ret, **_):
    mx = ret.rolling(21, min_periods=15).max()
    return -mx, None, mx * 100, "21일 중 최대 하루 수익률 {:.1f}%"


def q10(C, ret, mk, **_):
    pret = C.shift(21) / C.shift(252) - 1
    r = ret.shift(21)
    pos = (r > 0).astype(float).where(r.notna()).rolling(231, min_periods=180).mean()
    neg = (r < 0).astype(float).where(r.notna()).rolling(231, min_periods=180).mean()
    ID = np.sign(pret) * (neg - pos)
    S, J = [], []
    for _m, cols in mk.items():
        RP, RI = cs_rank(pret, cols), cs_rank(ID, cols)
        cont = (RI <= 0.5).astype(float).where(RI.notna())
        S.append((RP - 0.5) * cont)
        j = terciles(RP) * cont
        J.append(j)
    return pd.concat(S, axis=1), pd.concat(J, axis=1), ID, "정보 불연속성 ID {:+.2f}"


def q11(C, O, **_):
    on = np.log(O / C.shift(1)).replace([np.inf, -np.inf], np.nan)
    s = on.rolling(252, min_periods=200).sum()
    return s, None, s * 100, "12개월 밤사이 수익률 합 {:+.1f}%"


def q12(C, E, **_):
    if E is None:
        return None
    E = E.reindex(C.index).ffill()
    dE = E - E.shift(252)
    sd = dE.rolling(504, min_periods=252).std()
    S = (dE / sd).replace([np.inf, -np.inf], np.nan)
    return S, None, S, "SUE {:+.2f}"


def q18(C, ret, mk, B, **_):
    S = []
    lr = np.log(C).diff()
    for m, cols in mk.items():
        b = B[m]
        if b is None:
            continue
        lb = np.log(b).diff()
        r3, b3 = lr[cols].rolling(3).sum(), lb.rolling(3).sum()
        rho = r3.rolling(1260, min_periods=750).corr(b3)
        sr = lr[cols].rolling(252, min_periods=120).std()
        sm = lb.rolling(252, min_periods=120).std()
        beta = 0.6 * rho * sr.div(sm, axis=0) + 0.4
        S.append(beta)
    beta = pd.concat(S, axis=1)
    return -beta, None, beta, "베타 {:.2f}"


FUNCS = {"Q02": q02, "Q03": q03, "Q06": q06, "Q07": q07, "Q08": q08, "Q09": q09, "Q10": q10, "Q11": q11, "Q12": q12, "Q18": q18}


def run(C, O=None, E=None, only=None, ext=None):
    """모든 구현 모델 → {번호: (점수, 판정 +1/0/−1, 근거 값, 근거 틀)}. 날짜 × 종목.
    시장마다 그 시장이 열린 날만으로 따로 계산(한국·미국 휴장일이 섞여 252줄이 1년이 아니게 되는 것을 막음, 12/4)."""
    C = C.sort_index()
    cols = stocks(C)
    mk = {}
    for t in cols:
        mk.setdefault(market(t), []).append(t)
    B = {m: bench(C, m) for m in mk}
    res = {}
    for m, mc in mk.items():
        X = C[mc].dropna(how="all")
        X = X[X.notna().sum(axis=1) >= max(1, X.notna().sum(axis=1).median() * 0.3)]   # 그 시장 휴장일(몇 종목만 값) 뺌
        ret = X.pct_change(fill_method=None)
        b = B[m].reindex(X.index) if B[m] is not None else None
        Om = O.reindex(index=X.index, columns=mc) if O is not None else None
        Em = E.reindex(columns=mc) if E is not None else None
        for q, f in FUNCS.items():
            if (only and q not in only) or (q == "Q11" and Om is None):
                continue
            try:
                r = f(C=X, ret=ret, mk={m: mc}, B={m: b}, O=Om, E=Em)
            except Exception as e:  # noqa: BLE001
                print(f"[퀀트] {m} {q} 계산 못함: {type(e).__name__} {e}")
                continue
            if r is None:
                continue
            S, J, V, tpl = r
            if J is None:
                J = terciles(cs_rank(S, mc))
            res.setdefault(q, []).append((S.reindex(columns=mc), J.reindex(columns=mc), V.reindex(columns=mc), tpl))
        for q, L in (ext or {}).items():   # 학습 모델: 드라이브 모델_Qxx.csv (달마지막·마지막 날 점수)
            if L is None or L.empty or (only and q not in only):
                continue
            Sx = L.assign(날짜=pd.to_datetime(L["날짜"])).pivot_table(index="날짜", columns="종목", values="점수", aggfunc="last")
            S = Sx.reindex(columns=mc).reindex(X.index.union(Sx.index)).ffill(limit=25).reindex(X.index)
            if S.notna().sum().sum() == 0:
                continue
            V = S * 100 if q in ML_TPL else S
            res.setdefault(q, []).append((S, terciles(cs_rank(S, mc)), V, ML_TPL.get(q, "점수 {:+.2f}")))
    out = {}
    for q, parts in res.items():
        S, J, V = (pd.concat([p[i] for p in parts], axis=1).reindex(index=C.index, columns=cols) for i in range(3))
        out[q] = (S, J, V, parts[0][3])
        n = sum(int(p[1].iloc[-1].notna().sum()) for p in parts)
        print(f"[퀀트] {q} {NAME[q]}: 시장별 마지막 날 판정 종목 {n}개")
    return out, mk, B


def today(out, C, tickers=None):
    """종목별 마지막 거래일 판정 표: 종목, 시장, 기준일, 모델, 판정, 점수, 근거"""
    rows = []
    for t in (tickers or stocks(C)):
        if t not in C:
            continue
        s = C[t].dropna()
        if s.empty:
            continue
        d = s.index[-1]
        for q, (S, J, V, tpl) in out.items():
            j, sc, v = J.at[d, t], S.at[d, t], V.at[d, t]
            if pd.isna(j):
                continue
            rows.append({"종목": t, "시장": market(t), "기준일": f"{d:%Y-%m-%d}", "모델": q,
                         "판정": {1: "매수", 0: "중립", -1: "매도"}[int(j)],
                         "점수": round(float(sc), 4) if pd.notna(sc) else None,
                         "근거": tpl.format(v) if pd.notna(v) else ""})
    return pd.DataFrame(rows)


def validate(out, mk, B, C, only=None):
    """2019~ 달마다: 점수와 다음 21거래일 초과수익의 순위 상관(IC), 승률. 시장별.
    only = 이 종목들만 채점(판정은 유니버스 안 순위 그대로). 승률 = 매수·매도 판정 중 21거래일 뒤 매수는 오른, 매도는 내린 비율(지수 비교 없음, 중립 뺌)."""
    C = C.sort_index()
    rows = []
    for m, cols in mk.items():
        b = B[m]
        if b is None:
            continue
        X = C[cols].dropna(how="all")
        X = X[X.notna().sum(axis=1) >= max(1, X.notna().sum(axis=1).median() * 0.3)]
        me = X.index.to_series().groupby(X.index.to_period("M")).max()
        me = me[(me >= OOS) & (me <= X.index[-1 - H])].values
        cols = [c for c in cols if c not in BENCH[m]]   # 기준 자신은 초과수익이 늘 0이라 뺌
        if only is not None:
            cols = [c for c in cols if c in set(only)]
        fwd = X[cols].shift(-H) / X[cols] - 1
        b = b.reindex(X.index)
        fb = b.shift(-H) / b - 1
        ex = fwd.sub(fb, axis=0)
        for q, (S, J, _V, _t) in out.items():
            ics, hit, n, bw, bn = [], 0, 0, 0, 0
            for d in me:
                s, e, j = S.loc[d, cols], ex.loc[d], J.loc[d, cols]
                ok = s.notna() & e.notna()
                if ok.sum() >= 5 and s[ok].nunique() > 1:
                    ics.append(s[ok].rank().corr(e[ok].rank()))
                jj = j[ok & j.notna() & (j != 0)]
                f = fwd.loc[d]   # 승률은 지수와 비교하지 않고 한 달 뒤 절대 수익률로(매수 = 올랐으면 승, 매도 = 내렸으면 승)
                hit += int(((jj > 0) & (f[jj.index] > 0)).sum() + ((jj < 0) & (f[jj.index] < 0)).sum())
                n += len(jj)
                bw += int(((jj > 0) & (f[jj.index] > 0)).sum())
                bn += int((jj > 0).sum())
            ics = pd.Series(ics).dropna()
            t = float(ics.mean() / ics.std() * np.sqrt(len(ics))) if len(ics) > 2 and ics.std() > 0 else np.nan
            hr = hit / n * 100 if n else np.nan
            rows.append({"범위": "전체" if only is None else "관심", "모델": q, "시장": m, "달 수": len(ics), "IC 평균": round(float(ics.mean()), 4) if len(ics) else None,
                         "IC t값": round(t, 2) if pd.notna(t) else None, "판정 수": n,
                         "승률%": round(hr, 1) if pd.notna(hr) else None,
                         "매수 수": bn, "매수 승률%": round(bw / bn * 100, 1) if bn else None,
                         "통과": "통과" if (pd.notna(t) and t >= 2 and pd.notna(hr) and hr > 50) else "불통과"})
    return pd.DataFrame(rows)


# ---------------- 홈페이지·보고서용 ----------------
DIR = "콜로키움 수집데이터/2_quant"


def read(call, name):
    """드라이브 2_quant 파일(퀀트판정.csv·퀀트검증.csv) → 표. 없으면 None."""
    import base64
    import io
    out = call("get", path=f"{DIR}/{name}")
    if not out.get("found"):
        return None
    return pd.read_csv(io.BytesIO(base64.b64decode(out["data"])), encoding="utf-8-sig", dtype={"종목": str})


CSS = ("<style>.qt{border-collapse:collapse;font-size:.78em;margin:6px 0 14px;width:100%;font-weight:400;color:#374151}"
       ".qt th,.qt td{border:1px solid #eef0f3;padding:3px 6px;text-align:center;white-space:nowrap}"
       ".qt th{background:#f8fafc;font-weight:600;color:#4b5563}.qt td.nm{text-align:left;font-weight:500;color:#111827;padding-left:8px}"
       ".qt .b{background:#fdf0f0;color:#c0262d;font-weight:500}.qt .s{background:#eef4fd;color:#1f5fd6;font-weight:500}"
       ".qt .n{color:#9ca3af}.qt .x{color:#e5e7eb}.qt .pass{color:#047857;font-size:.85em}.qt .fail{color:#b0b6bf;font-size:.85em}"
       ".qt .cnt{font-weight:600}.qt td.l{text-align:left;white-space:normal}</style>")


def _vrow(V, q, mk, scope=("관심", "전체")):
    if V is None or V.empty:
        return None
    for sc in scope:
        r = V[(V["모델"] == q) & (V["시장"] == mk)]
        if "범위" in V:
            r = r[r["범위"] == sc]
        if len(r):
            return r.iloc[0]
    return None


def _pass(V, q, mk):
    """칸에 적을 승률(관심 종목 채점이 있으면 그것, 없으면 전체)."""
    r = _vrow(V, q, mk)
    if r is None or pd.isna(r.get("승률%")):
        return ""
    return f"{r['승률%']:.1f}%"


def _cls(p):
    try:
        return "pass" if float(p.rstrip("%")) > 50 else "fail"
    except ValueError:
        return "fail"


def html_stocks(T, V, names, mk):
    """한 시장 관심 종목 × 22개 모델 판정 표. 행 = 모델 이름과 검증 결과, 열 = 종목 (대표 12/4 행·열 바꿈, 번호 대신 이름)."""
    import html as H_
    G = {t: (T[T["종목"] == t].set_index("모델") if T is not None else pd.DataFrame()) for t, _ in names}
    head = "<th>모델</th><th>승률<br><span class='fail'>2019~, 관심 종목</span></th>" + "".join(f"<th>{H_.escape(nm)}</th>" for _, nm in names)
    rows, nb, ns = [], {t: 0 for t, _ in names}, {t: 0 for t, _ in names}
    for q, n, rule, _src, done, _m in MODELS:
        p = _pass(V, q, mk) or ("준비 중" if not done else "검증 전")
        cells = []
        for t, _nm in names:
            g = G[t]
            if not done:
                cells.append("<td class='x'>—</td>")
            elif q in g.index:
                j, why = g.at[q, "판정"], g.at[q, "근거"]
                cls = {"매수": "b", "매도": "s"}.get(j, "n")
                nb[t] += j == "매수"
                ns[t] += j == "매도"
                cells.append(f"<td class='{cls}' title='{H_.escape(n + ': ' + str(why))}'>{j}</td>")
            else:
                cells.append("<td class='x'>자료 없음</td>")
        rows.append(f"<tr><td class='nm l' title='{H_.escape(rule)}'>{H_.escape(n)}</td>"
                    f"<td><span class='{_cls(p)}'>{p}</span></td>{''.join(cells)}</tr>")
    rows.append("<tr><td class='nm l'>매수 수</td><td></td>" + "".join(f"<td class='cnt b'>{nb[t]}</td>" for t, _ in names) + "</tr>")
    rows.append("<tr><td class='nm l'>매도 수</td><td></td>" + "".join(f"<td class='cnt s'>{ns[t]}</td>" for t, _ in names) + "</tr>")
    return CSS + f"<div style='overflow-x:auto'><table class='qt'><tr>{head}</tr>{''.join(rows)}</table></div>"


def html_models(V):
    """22개 모델 목록과 2019년 이후 검증 결과(시장별 IC t값·승률·통과)."""
    import html as H_
    head = ("<tr><th>번호</th><th>모델</th><th>기준·계산</th><th>출처</th><th>구현</th>"
            "<th>미국 IC t값</th><th>미국 승률(전체)</th><th>미국 승률(관심)</th><th>한국 IC t값</th><th>한국 승률(전체)</th><th>한국 승률(관심)</th></tr>")
    rows = []
    for q, n, rule, src, done, kind in MODELS:
        cs = []
        for mk in ("미국", "한국"):
            r, w = _vrow(V, q, mk, ("전체",)), _vrow(V, q, mk, ("관심",))
            hr = lambda x: f"{x['승률%']:.1f}%" if x is not None and pd.notna(x["승률%"]) else ""
            cs += [f"{r['IC t값']:.2f}" if r is not None and pd.notna(r["IC t값"]) else "", hr(r), hr(w)]
        rows.append(f"<tr><td>{q}</td><td class='nm'>{H_.escape(n)}</td><td class='l'>{H_.escape(rule)}</td>"
                    f"<td class='l'>{H_.escape(src)}</td><td>{'구현' + (' · ' + kind if kind else '') if done else '준비 중'}</td>"
                    + "".join(f"<td>{c}</td>" for c in cs) + "</tr>")
    return CSS + f"<table class='qt'>{head}{''.join(rows)}</table>"


DROP = {"BRK-B"}   # 기업 찾기에서 뺌

KIND_MEAN = {"CS": "같은 시장 종목들 사이 순위: 상위 1/3 = 매수, 하위 1/3 = 매도, 가운데 = 중립",
             "TS": "그 종목 하나의 부호 규칙(논문 기준): 좋으면 매수, 나쁘면 매도",
             "학습": "2019년 전 자료로 학습한 모델의 예측: 같은 시장 안 예측 순위 상위 1/3 = 매수, 하위 1/3 = 매도"}


def finder_data(T, V, U=None, G=None):
    """홈페이지 '종목 넣기' 칸 자료(대표 12/4): 유니버스 전 종목 × 22개 모델 판정·근거 + 모델 뜻. JSON 문자열."""
    import json
    names = {}
    if U is not None and len(U):
        key = U["yfinance 티커"].fillna(U["코드"])
        for k, r in zip(key, U.to_dict("records")):
            names[str(k)] = [str(r.get(c) or "") for c in ("정식 종목명", "코드", "원본 표기")]
    S = {}
    if T is not None and len(T):
        for t, g in T.groupby("종목"):
            if t in DROP:
                continue
            nm = names.get(t, [t, "", ""])
            S[t] = {"n": nm[0] or t, "k": [x for x in nm[1:] if x and x != "nan"], "m": g["시장"].iloc[0],
                    "d": g["기준일"].max(), "j": {r["모델"]: [r["판정"], str(r["근거"] or "")] for r in g.to_dict("records")}}
    M = [[q, n, rule, _pass(V, q, "미국") or ("준비 중" if not d else "검증 전"),
          _pass(V, q, "한국") or ("준비 중" if not d else "검증 전"), KIND_MEAN.get(kind, "")]
         for q, n, rule, _src, d, kind in MODELS]
    return json.dumps({"s": S, "q": M, "g": G or {}}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def html_finder(T, V, U=None, G=None):
    """종목 입력 칸 + 결과 자리 + 자료(JSON). 그리는 것은 site_src/ui.js(홈페이지)."""
    return ("<div class='qf' style='text-align:center;padding:26px 0 10px'>"
            "<div style='font-size:1.6em;font-weight:700;margin-bottom:14px;letter-spacing:.02em'>기업 찾기</div>"
            "<input id='qfind' list='qfind-l' autocomplete='off' placeholder='기업 이름 또는 티커 (예: 삼성전자, NVDA)' "
            "style='font-size:1.2em;padding:13px 22px;width:min(640px,92%);border:1px solid #d1d5db;border-radius:28px;"
            "box-shadow:0 1px 6px rgba(32,33,36,.18);outline:none'>"
            "<datalist id='qfind-l'></datalist></div><div id='qfind-out' style='margin-top:10px'></div>"
            f"<script type='application/json' id='qdata'>{finder_data(T, V, U, G)}</script>")


def ttm_eps(F, t):
    """분기 희석EPS(드라이브 SEC재무·DART재무, 3개월치) → 최근 4분기 합(TTM). 4분기가 1년 안에 이어질 때만."""
    if F is None or not len(F):
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    x = F[(F["ticker"] == t) & (F["항목"] == "희석EPS")].copy()
    x["분기말"] = pd.to_datetime(x["분기말"], errors="coerce")
    x["값"] = pd.to_numeric(x["값"], errors="coerce")
    x = x.dropna(subset=["분기말", "값"]).sort_values(["분기말", "공시일"]).drop_duplicates("분기말")   # 처음 공시한 값
    q = x.set_index("분기말")["값"]
    if len(q) < 4:   # 분기 공시가 없는 회사(20-F 연간만, ASML): 1년 값이 곧 최근 4분기 합
        y = F[(F["ticker"] == t) & (F["항목"] == "희석EPS연간")].copy()
        if len(y):
            y["분기말"] = pd.to_datetime(y["분기말"], errors="coerce")
            y["값"] = pd.to_numeric(y["값"], errors="coerce")
            y = y.dropna(subset=["분기말", "값"]).sort_values("분기말").drop_duplicates("분기말")
            return pd.Series(y["값"].values, index=pd.DatetimeIndex(y["분기말"]), dtype=float)
    out = {}
    for i in range(3, len(q)):
        w = q.iloc[i - 3:i + 1]
        if (w.index[-1] - w.index[0]).days <= 290:
            out[w.index[-1]] = float(w.sum())
    return pd.Series(out, dtype=float, index=pd.DatetimeIndex(list(out)))


def chart_data(P, F_us, F_kr, tickers, years=5):
    """종목 넣기 그래프 자료: 5년 주간 종가(금요일) + TTM EPS(분기말). {티커: {"p": [[날짜, 값]], "e": [[날짜, 값]]}}"""
    out = {}
    if P is None:
        return out
    P = P.copy()
    P.index = pd.to_datetime(P.index)
    for t in tickers:
        if t not in P:
            continue
        c = pd.to_numeric(P[t], errors="coerce").dropna()
        if c.empty:
            continue
        start = c.index[-1] - pd.DateOffset(years=years)
        w = c[c.index >= start].resample("W-FRI").last().dropna()
        if len(c) and (not len(w) or w.index[-1] != c.index[-1]):
            w = pd.concat([w[w.index < c.index[-1]], c.iloc[-1:]])
        F = F_kr if market(t) == "한국" else F_us
        e = ttm_eps(F, t.replace("-", ".") if F is F_us else t)
        if e.empty and F is F_us:
            e = ttm_eps(F, t)
        e = e[e.index >= start - pd.DateOffset(months=3)]
        out[t] = {"p": [[f"{d:%Y-%m-%d}", round(float(v), 4)] for d, v in w.items()],
                  "e": [[f"{d:%Y-%m-%d}", round(float(v), 4)] for d, v in e.items()]}
        if len(e) and e.iloc[-1] <= 0:
            out[t]["loss"] = 1   # 적자 기업: 띠 없음
        else:
            try:
                b = bands(w, e)
            except Exception as ex:  # noqa: BLE001 (한 종목 실패가 전체 그래프를 막지 않게)
                print(f"[기업 찾기] {t} 띠 실패: {ex}")
                b = None
            if b:
                out[t]["b"] = b
    return out


def bands(w, e, alpha=0.05):
    """주가와 EPS 회귀 띠(대표 12/4): log(주간 종가) = a + b·log(그때 EPS 최근 4분기 합), statsmodels OLS.
    get_prediction → 95% 신뢰구간(mean_ci, 평균 주가 범위)과 95% 예측구간(obs_ci, 하루하루 주가 범위)을 주가 단위로 되돌림.
    EPS는 분기말 값을 다음 분기말까지 그대로 씀. EPS ≤ 0인 주는 뺌. 점이 26주 미만이면 그리지 않음."""
    try:
        import statsmodels.api as sm
    except ImportError:
        return None
    if e is None or len(e) < 2:
        return None
    ew = e.sort_index().reindex(w.index, method="ffill")
    ok = ew.notna() & (ew > 0) & (w > 0)
    if ok.sum() < 26:
        return None
    x, y = np.log(ew[ok].values), np.log(w[ok].values)
    if np.unique(np.round(x, 9)).size < 3:   # EPS 값이 3개 미만이면 회귀가 안 됨
        return None
    X = sm.add_constant(x, has_constant="add")
    m = sm.OLS(y, X).fit()
    f = m.get_prediction(X).summary_frame(alpha=alpha)
    r = lambda a: [round(float(v), 4) for v in np.exp(a)]
    return {"x": [f"{d:%Y-%m-%d}" for d in w.index[ok]], "fit": r(f["mean"]), "cl": r(f["mean_ci_lower"]),
            "cu": r(f["mean_ci_upper"]), "pl": r(f["obs_ci_lower"]), "pu": r(f["obs_ci_upper"]),
            "r2": round(float(m.rsquared), 3), "slope": round(float(m.params[1]), 3)}
