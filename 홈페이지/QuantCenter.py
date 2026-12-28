"""Quant Center (블록 5) — 읽기: 종가·거래량·재무 → 계산: 공식 11개 그날 의견 → 화면 조각 + everydaydata 퀀트 하루 파일
들어가는 것: ctx(U, Cl, Vo, F)  나오는 것: {"key": "4", "section", "card"}

퀀트센터: 공식 11개가 종목마다 날마다 의견(매수 1 · 중립 0 · 매도 −1)을 냄 (대표님 12/14 04:37~04:42)

대원칙: 자료가 모자라거나 비면 그 칸만 결측(빈칸)으로 두고 넘어감. 다시 묻지 않음.
1/3 나누기는 같은 날, 같은 시장(미국·한국) 안에서 함. 50종목 모두(지수 ETF 포함).

 1 Time-Series Momentum      Moskowitz·Ooi·Pedersen 2012 JFE   12개월 수익률 > 0 매수, < 0 매도
 2 Maximum Drawdown Momentum Choi 2021 JRFM                    12개월 최대 낙폭 작은 1/3 매수, 큰 1/3 매도
 3 Residual Momentum         Blitz·Huij·Martens 2011 JEF       36개월 시장 회귀 잔차의 12-1개월 합 ÷ 표준편차, 상위 1/3 매수
 4 150-Day Moving Average    Brock·Lakonishok·LeBaron 1992 JF  종가 > 150일선 매수(초록불), 아래 매도
 5 Frog-in-the-Pan           Da·Gurun·Warachka 2014 RFS        12-1개월 오른 종목 중 꾸준한 쪽 매수, 내린 종목 중 꾸준한 쪽 매도
 6 Return Seasonality        Heston·Sadka 2008 JFE             지난 해들(최대 9개 해, 최소 3개 해) 같은 달 평균 수익률 상위 1/3 매수
 7 Trend Factor              Han·Zhou·Zhu 2016 JFE             이동평균 11개(3~1000일)÷가격으로 월마다 횡단 회귀, 지난 12개월 계수 평균 × 오늘 값 = 기대 수익, 상위 1/3 매수
 8 High-Volume Return Premium Gervais·Kaniel·Mingelgrin 2001 JF 오늘 거래량이 최근 50거래일 중 가장 큼 매수, 가장 작음 매도
 9 Price Momentum and Trading Volume Lee·Swaminathan 2000 JF   6개월 상위 1/3 중 회전율 낮은 쪽 매수, 하위 1/3 중 회전율 높은 쪽 매도 (회전율 = 거래량 ÷ 주식 수)
 10 Downside Beta           Ang·Chen·Xing 2006 RFS            12개월 일별, 지수가 그 기간 평균보다 떨어진 날만의 베타, 상위 1/3 매수
 11 Momentum Crashes         Daniel·Moskowitz 2016 JFE         지수 24개월 < 0 이고 6개월 변동성이 중앙값보다 높으면 공황: 12-1개월 패자 매수·승자 매도, 평상시 반대
 참고 Hierarchical Risk Parity López de Prado 2016 JPM          매수 의견이 많은 종목들 사이의 비중 (1년 상관)
"""
import io
import os

import numpy as np
import pandas as pd

import page as P
import 규칙 as R
from 공용 import MISS, OUT, WARN, drive, put_bytes

NAMES = {1: "Time-Series Momentum", 2: "Maximum Drawdown Momentum", 3: "Residual Momentum", 4: "150-Day Moving Average",
         5: "Frog-in-the-Pan", 6: "Return Seasonality", 7: "Trend Factor", 8: "High-Volume Return Premium",
         9: "Price Momentum and Trading Volume", 10: "Downside Beta", 11: "Momentum Crashes"}


KO = {1: "시계열 모멘텀", 2: "최대 낙폭 모멘텀", 3: "잔차 모멘텀", 4: "150일 이동평균선", 5: "꾸준함 모멘텀", 6: "수익률 계절성",
      7: "추세 요인", 8: "거래량 급증 프리미엄", 9: "거래량 모멘텀",
      10: "하방 베타", 11: "공황 상태 전환"}


RULES = [(f"{NAMES[i]} ({KO[i]})", r, s) for i, r, s in [
    (1, "12개월 수익률 > 0 매수, < 0 매도", "Moskowitz·Ooi·Pedersen (2012), Time Series Momentum, JFE"),
    (2, "12개월 최대 낙폭이 같은 시장 안 작은 1/3 매수, 큰 1/3 매도", "Choi (2021), Maximum Drawdown, Recovery, and Momentum, JRFM"),
    (3, "36개월 시장 회귀 잔차의 12-1개월 합 ÷ 표준편차, 같은 시장 안 상위 1/3 매수·하위 1/3 매도", "Blitz·Huij·Martens (2011), Residual Momentum, J. Empirical Finance"),
    (4, "종가가 150일선 위 매수(초록불), 아래 매도", "Brock·Lakonishok·LeBaron (1992), Simple Technical Trading Rules…, JF"),
    (5, "12-1개월 오른 종목 중 꾸준히 오른 쪽(정보 불연속성 ID 낮은 쪽) 매수, 내린 종목 중 꾸준히 내린 쪽 매도", "Da·Gurun·Warachka (2014), Frog in the Pan, RFS"),
    (6, "지난 해들(최대 9개 해, 최소 3개 해) 같은 달 평균 수익률이 같은 시장 안 상위 1/3 매수·하위 1/3 매도", "Heston·Sadka (2008) JFE; Keloharju·Linnainmaa·Nyberg (2016) JF"),
    (7, "이동평균 11개(3·5·10·20·50·100·200·400·600·800·1000일) ÷ 가격으로 월마다 횡단 회귀, 지난 12개월 계수 평균으로 기대 수익, 상위 1/3 매수·하위 1/3 매도", "Han·Zhou·Zhu (2016), A Trend Factor, JFE"),
    (8, "오늘 거래량이 최근 50거래일 중 가장 큼 매수, 가장 작음 매도", "Gervais·Kaniel·Mingelgrin (2001), The High-Volume Return Premium, JF"),
    (9, "6개월 수익률 상위 1/3 중 회전율 낮은 쪽 매수, 하위 1/3 중 회전율 높은 쪽 매도. 회전율 = 거래량 ÷ 주식 수(기업자료_), 주식 수 없는 종목은 결측", "Lee·Swaminathan (2000), Price Momentum and Trading Volume, JF"),
    (10, "지난 12개월 일별 수익률 중 지수(미국 S&P500·한국 코스피)가 그 기간 평균보다 떨어진 날만 모아 구한 베타, 같은 시장 안 상위 1/3 매수·하위 1/3 매도", "Ang·Chen·Xing (2006), Downside Risk, RFS"),
    (11, "지수 24개월 수익률 < 0 이고 6개월 변동성이 과거 중앙값보다 높으면 공황 상태: 12-1개월 패자 1/3 매수·승자 1/3 매도. 평상시는 승자 매수·패자 매도. '높음'의 선은 논문에 없어 과거 중앙값을 씀", "Daniel·Moskowitz (2016), Momentum Crashes, JFE"),
]]


IDX = {"미국": "^GSPC", "한국": "^KS11"}


TF_L = [3, 5, 10, 20, 50, 100, 200, 400, 600, 800, 1000]


KEEP = 1300   # 하루 계산에 쓰는 거래일 수: 1000일선 + 12개월 계수 + 여유 (계절성은 이 안의 지난 해들만)


def tert(S):
    """같은 날 안에서 상위 1/3 = 1, 하위 1/3 = −1, 가운데 0, 결측 그대로"""
    r = S.rank(axis=1, pct=True)
    n = S.notna().sum(axis=1)
    o = pd.DataFrame(np.where(r > 2 / 3, 1.0, np.where(r <= 1 / 3, -1.0, 0.0)), index=S.index, columns=S.columns)
    o[S.isna()] = np.nan
    o[n < 3] = np.nan
    return o


def below_median(S, mask):
    """mask 안 종목끼리 당일 중앙값 이하인가"""
    med = S.where(mask).median(axis=1)
    return S.le(med, axis=0)


def residual_monthly(C, ix):
    M = C.resample("ME").last().pct_change(fill_method=None)
    m = ix.resample("ME").last().pct_change(fill_method=None)
    out = pd.DataFrame(np.nan, index=M.index, columns=M.columns)
    for i in range(36, len(M)):
        x = m.iloc[i - 35:i + 1]
        for t in M.columns:
            y = M[t].iloc[i - 35:i + 1]
            ok = x.notna() & y.notna()
            if ok.sum() < 36:
                continue
            b = np.polyfit(x[ok], y[ok], 1)
            e = (y - (b[1] + b[0] * x))[ok]
            e = e.iloc[-12:-1]
            sd = e.std()
            out.iloc[i, out.columns.get_loc(t)] = e.sum() / sd if sd else np.nan
    return out


def seasonal_monthly(C):
    M = C.resample("ME").last().pct_change(fill_method=None)
    lags = [M.shift(12 * k) for k in range(1, 10)]
    st = pd.concat(lags, keys=range(9)).groupby(level=1)
    avg, cnt = st.mean(), st.count()
    return avg.where(cnt >= 3)   # 그 달 끝 기준: 지난 해들 같은 달 평균 (그 달 안의 날에 씀)


def trend_daily(C):
    A = {L: C.rolling(L, min_periods=L).mean() / C for L in TF_L}
    me = C.resample("ME").last().index
    days = C.index
    last = [days[days <= d].max() for d in me if (days <= d).any()]
    R1 = C.reindex(last).pct_change(fill_method=None).shift(-1)   # 다음 달 수익
    betas = {}
    for d in last:
        X = np.column_stack([A[L].loc[d].values for L in TF_L])
        y = R1.loc[d].values
        ok = np.isfinite(X).all(axis=1) & np.isfinite(y)
        if ok.sum() < len(TF_L) + 3:
            continue
        Xo = np.column_stack([np.ones(ok.sum()), X[ok]])
        betas[d] = np.linalg.lstsq(Xo, y[ok], rcond=None)[0][1:]
    if len(betas) < 12:
        return pd.DataFrame(np.nan, index=C.index, columns=C.columns)
    B = pd.DataFrame(betas, index=TF_L).T.sort_index()
    Bm = B.rolling(12, min_periods=12).mean().shift(1)   # 그 달 회귀는 다음 달 수익을 알아야 하므로 한 달 늦게 씀
    Bd = Bm.reindex(C.index, method="ffill")
    E = sum(A[L].mul(Bd[L], axis=0) for L in TF_L)
    return E


def downside_beta(R, rm, days):
    """10번: days 날마다 지난 252거래일 중 지수 수익률이 그 기간 평균보다 낮은 날만의 베타 (당일 값만 계산)"""
    out = pd.DataFrame(np.nan, index=days, columns=R.columns)
    pos = {d: i for i, d in enumerate(R.index)}
    for d in days:
        i = pos[d]
        if i < 251:
            continue
        w, m = R.iloc[i - 251:i + 1], rm.iloc[i - 251:i + 1]
        dn = m < m.mean()
        for t in R.columns:
            a, z = w[t][dn], m[dn]
            ok = a.notna() & z.notna()
            if ok.sum() > 60:
                out.at[d, t] = np.cov(a[ok], z[ok])[0, 1] / z[ok].var()
    return out


def market_ops(C, V, ix, sh, since=None):
    """시장 하나(같은 달력)의 공식별 의견·점수 → {번호: (점수, 의견)}"""
    out = {}
    R = C.pct_change(fill_method=None)
    # 1
    s1 = C / C.shift(252) - 1
    out[1] = (s1, np.sign(s1).where(s1.notna()))
    # 2
    dd = C / C.rolling(252, min_periods=200).max() - 1
    s2 = dd.rolling(252, min_periods=200).min()
    out[2] = (s2, tert(s2))
    # 3
    s3 = residual_monthly(C, ix).reindex(C.index, method="ffill")
    out[3] = (s3, tert(s3))
    # 4
    ma = C.rolling(150, min_periods=150).mean()
    s4 = C / ma - 1
    out[4] = (s4, np.sign(s4).where(s4.notna()))
    # 5
    ret = C.shift(21) / C.shift(252) - 1
    pos = (R > 0).astype(float).where(R.notna()).rolling(231, min_periods=200).mean().shift(21)
    neg = (R < 0).astype(float).where(R.notna()).rolling(231, min_periods=200).mean().shift(21)
    ID = np.sign(ret) * (neg - pos)
    win, lose = ret > 0, ret < 0
    o5 = pd.DataFrame(0.0, index=C.index, columns=C.columns)
    o5[win & below_median(ID, win)] = 1.0
    o5[lose & below_median(ID, lose)] = -1.0
    o5[ID.isna()] = np.nan
    out[5] = (ID, o5)
    # 6
    sm = seasonal_monthly(C)
    per = C.index.to_period("M")
    s6 = sm.set_axis(sm.index.to_period("M")).reindex(per).set_axis(C.index)
    out[6] = (s6, tert(s6))
    # 7
    s7 = trend_daily(C)
    out[7] = (s7, tert(s7))
    # 8
    Vv = V.where(V > 0)
    hi, lo = Vv.rolling(50, min_periods=50).max(), Vv.rolling(50, min_periods=50).min()
    o8 = pd.DataFrame(0.0, index=C.index, columns=C.columns)
    o8[Vv >= hi] = 1.0
    o8[Vv <= lo] = -1.0
    o8[hi.isna() | Vv.isna()] = np.nan
    out[8] = (Vv / Vv.rolling(50, min_periods=50).mean(), o8)
    # 9
    r6 = C / C.shift(126) - 1
    shd = (sh.reindex(sh.index.union(C.index)).ffill().reindex(index=C.index, columns=C.columns)
           if len(sh) else pd.DataFrame(np.nan, index=C.index, columns=C.columns))
    to = (V / shd).rolling(126, min_periods=100).mean()
    t6 = tert(r6)
    lowto = below_median(to, to.notna())
    o9 = pd.DataFrame(0.0, index=C.index, columns=C.columns)
    o9[(t6 == 1) & lowto] = 1.0
    o9[(t6 == -1) & ~lowto & to.notna()] = -1.0
    o9[to.isna() | r6.isna()] = np.nan
    out[9] = (to, o9)
    # 10
    days = C.index if since is None else C.index[C.index > since]
    s10 = downside_beta(R, ix.pct_change(fill_method=None), days).reindex(C.index)
    out[10] = (s10, tert(s10))
    # 11
    r121 = C.shift(21) / C.shift(252) - 1
    v = ix.pct_change(fill_method=None).rolling(126, min_periods=126).var()
    panic = (ix / ix.shift(504) - 1 < 0) & (v > v.expanding(min_periods=126).median())
    t11 = tert(r121)
    out[11] = (r121, t11.mul(np.where(panic, -1.0, 1.0), axis=0))
    return out


def shares(F):
    s = F[F["항목"] == "주식수"].copy()
    if not len(s):
        return pd.DataFrame()
    s["날짜"] = pd.to_datetime(s["날짜"].astype(str).str[:10])
    s["티커"] = s["티커"].astype(str)
    return s.pivot_table(index="날짜", columns="티커", values="값", aggfunc="last").sort_index()


def compute(U, Cl, Vo, F, since=None):
    """긴 표(날짜·티커·기업이름·공식·점수·의견). since가 있으면 그 날 뒤만."""
    sh = shares(F)
    names = dict(zip(U["티커"].astype(str), U["기업이름"]))
    rows = []
    miss = []
    for mkt, ix_t in IDX.items():
        ts = [str(t) for t in U.loc[U["시장"] == mkt, "티커"] if str(t) in Cl]
        if ix_t not in Cl:
            miss.append(f"퀀트 {mkt}: 지수 {ix_t} 없음 → 3번 잔차 모멘텀 결측")
        base = Cl[ix_t].dropna().index if ix_t in Cl else Cl[ts].dropna(how="all").index
        C = Cl.reindex(index=base, columns=ts)
        V = Vo.reindex(index=base, columns=ts)
        ix = Cl[ix_t].reindex(base) if ix_t in Cl else pd.Series(np.nan, index=base)
        for k, (s, o) in market_ops(C, V, ix, sh, since).items():
            if since is not None:
                s, o = s[s.index > since], o[o.index > since]
            d = pd.DataFrame({"점수": s.stack(future_stack=True), "의견": o.reindex_like(s).stack(future_stack=True)}).reset_index()
            d.columns = ["날짜", "티커", "점수", "의견"]
            d = d[d["의견"].notna() | d["점수"].notna()]
            d["공식"] = k
            rows.append(d)
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["날짜", "티커", "점수", "의견", "공식"])
    out["기업이름"] = out["티커"].map(names)
    out["점수"] = out["점수"].astype("float32")
    out = out[["날짜", "티커", "기업이름", "공식", "점수", "의견"]].sort_values(["날짜", "공식", "티커"])
    return out, miss


def latest(H, U):
    """시장마다 가장 최근 날의 의견 표 (행 = 종목, 열 = 공식 번호)"""
    tabs = {}
    for mkt in ("미국", "한국"):
        ts = set(U.loc[U["시장"] == mkt, "티커"].astype(str))
        h = H[H["티커"].isin(ts)]
        if not len(h):
            tabs[mkt] = (None, pd.DataFrame())
            continue
        day = h["날짜"].max()
        p = h[h["날짜"] == day].pivot_table(index="티커", columns="공식", values="의견", aggfunc="last")
        p = p.reindex(columns=list(NAMES))
        nm = dict(zip(U["티커"].astype(str), U["기업이름"]))
        p.insert(0, "이름", [nm.get(t, t) for t in p.index])
        p["매수 수"] = (p[list(NAMES)] == 1).sum(axis=1)
        p["매도 수"] = (p[list(NAMES)] == -1).sum(axis=1)
        p["계산된 수"] = p[list(NAMES)].notna().sum(axis=1)
        tabs[mkt] = (day, p.sort_values(["매수 수", "매도 수"], ascending=[False, True]))
    return tabs


def hrp(Cl, picks, day):
    """참고: HRP 비중 (López de Prado 2016). 1년 일별 수익률 상관."""
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import squareform
    R = Cl.reindex(columns=picks).loc[:day].pct_change(fill_method=None).iloc[-252:].dropna(axis=1, thresh=200).fillna(0)
    if R.shape[1] < 2:
        return pd.Series(dtype=float)
    cov, corr = R.cov(), R.corr()
    dist = np.sqrt(((1 - corr) / 2).clip(lower=0))
    order = list(R.columns[leaves_list(linkage(squareform(dist.values, checks=False), "single"))])
    w = pd.Series(1.0, index=order)
    stack = [order]
    while stack:
        c = stack.pop()
        if len(c) < 2:
            continue
        a, b = c[:len(c) // 2], c[len(c) // 2:]

        def cv(x):
            cc = cov.loc[x, x]
            iv = 1 / np.diag(cc)
            iv /= iv.sum()
            return float(iv @ cc.values @ iv)
        va, vb = cv(a), cv(b)
        al = 1 - va / (va + vb)
        w[a] *= al
        w[b] *= 1 - al
        stack += [a, b]
    return w.sort_values(ascending=False)


def quant_store(U, Cl, Vo, F):
    """당일 의견만 계산해 하루 파일 everydaydata/QuantCenter_daily_YYYYMMDD.parquet(약 600줄)로 올림.
    큰 저장본은 읽지도 올리지도 않음. 이미 당일 파일이 있으면 계산·올리기 모두 안 함 (대표님 12/14 05:00~05:06)"""
    day = Cl.dropna(how="all").index.max()
    name = f"QuantCenter_daily_{day:%Y%m%d}.parquet"
    if os.environ.get("COLLECT") == "아니오":   # 단추 '자료 수집: 아니오' = 화면만 새로 → 드라이브 0번
        have = {name}
    else:
        try:
            have = {f["name"] for f in drive("list", path=OUT).get("files", [])}
        except R.Fail as e:
            WARN.append(f"퀀트 하루 파일: everydaydata 목록 안 됨 ({e}) → 올리지 않음")
            have = {name}
    C = Cl.iloc[-KEEP:]   # 당일 계산에 필요한 기간만 (1000일선 + 12개월)
    V = Vo.reindex(C.index)
    since = min((C[i].dropna().index[-2] for i in IDX.values() if i in C), default=C.index[-2])   # 두 시장 지수의 마지막 거래일부터 (휴장일에 환율 한 줄만 있어도 비지 않게)
    H, miss = compute(U, C, V, F, since=since)
    H = H[H["날짜"] == H.groupby("티커")["날짜"].transform("max")] if len(H) else H   # 종목마다 마지막 거래일
    MISS.extend(miss)
    cap = len(U) * len(NAMES)   # 올릴 줄 수 한도: 종목 수 × 공식 수 (대표님 12/14 05:46 "또 70만줄 돌아가지 않게")
    if len(H) > cap:   # 한도를 넘으면 올리지 않고 퀀트 칸만 비움, 알림 (나머지 센터는 만듦 — 대표님 12/16 21:36)
        WARN.append(f"퀀트 하루 파일이 {len(H):,}줄로 한도 {cap:,}줄(종목 {len(U)} × 공식 {len(NAMES)})을 넘음 → 올리지 않고 퀀트 칸 비움")
        return None, None
    if os.environ.get("COLLECT") == "아니오":
        print(f"[퀀트] 자료 수집 '아니오' → {name} 올리지 않음", flush=True)
    elif name in have:
        print(f"[퀀트] {name} 이미 있음 → 올리지 않음", flush=True)
    else:
        buf = io.BytesIO()
        H.to_parquet(buf, index=False, compression="zstd")
        if put_bytes(f"{OUT}/{name}", buf.getvalue()):
            print(f"[저장] everydaydata/{name} {len(H)}줄", flush=True)
    tabs = latest(H, U)
    picks = [t for d, p in tabs.values() if d is not None for t in p.index[p["매수 수"] >= 5]]
    w = hrp(Cl.iloc[-300:], picks, day) if len(picks) >= 2 else None
    return tabs, w


def section_quant(tabs, w, U):
    cols = ["이름"] + [str(i) for i in NAMES] + ["매수 수", "매도 수"]
    word = {1.0: "매수", -1.0: "매도", 0.0: "—"}
    hi = lambda c, x: ""  # noqa: E731
    body = ""
    first = {}   # 시장마다 매수 의견이 가장 많은 종목
    for mkt in ("미국", "한국"):
        day, p = tabs.get(mkt, (None, pd.DataFrame()))
        if day is None or not len(p):
            body += f"<h4>{mkt}</h4><div class='ts-note'>자료 없음 (결측)</div>"
            continue
        t = p.copy()
        t.columns = [str(c) for c in t.columns]
        for i in NAMES:
            t[str(i)] = t[str(i)].map(lambda x: word.get(x, ""))
        html = P.table(t, cols, {"매수 수": "{:.0f}", "매도 수": "{:.0f}"}, hi)
        html = html.replace("<td class=''>매수</td>", "<td class='qb'>매수</td>").replace("<td class=''>매도</td>", "<td class='qs'>매도</td>")
        body += f"<h4>{mkt} — 기준일 {day:%Y-%m-%d}</h4>" + html
        first[mkt] = (p.iloc[0]["이름"], int(p.iloc[0]["매수 수"]), int(p.iloc[0]["매도 수"]), day)
    if w is not None and len(w):
        nm = dict(zip(U["티커"].astype(str), U["기업이름"]))
        kr = set(U.loc[U["시장"] == "한국", "티커"].astype(str))
        label = [nm.get(str(t), str(t)) if str(t) in kr else str(t) for t in w.index]   # 한국은 기업 이름, 미국은 티커 (대표님 12/15 00:07)
        wt = pd.DataFrame({"이름": label, "비중(%)": (w.values * 100)})
        body += ("<h4>참고 — Hierarchical Risk Parity (계층적 위험 균형)</h4>"
                 f"<div class='ts-note'>공식 {len(NAMES)}개 중 매수 의견 5개 이상인 종목들 사이의 비중입니다 (1년 일별 수익률 상관, López de Prado 2016).</div>"
                 + P.table(wt, ["이름", "비중(%)"], {"비중(%)": "{:.1f}"}))
    body += "<h4>공식</h4>" + P.rules(RULES)
    u, k = first.get("미국", ("—", 0, 0, None)), first.get("한국", ("—", 0, 0, None))
    card = P.card(4, "Quant Center", "매수 의견이 가장 많은 종목", u[0], f"매수 {u[1]}, 매도 {u[2]}",
                  [("한국 1위", k[0]), ("한국 1위의 매수 의견", k[1])], u[3])
    return P.section(4, "Quant Center", body), card


def run(ctx):
    tabs, w = quant_store(ctx["U"], ctx["Cl"], ctx["Vo"], ctx["F"])
    if not tabs:
        return None   # 한도 넘음 등: 퀀트 칸만 비움 (까닭은 WARN에)
    section, card = section_quant(tabs, w, ctx["U"])
    return {"key": "4", "section": section, "card": card}
