"""MI 초록불과 켜진 비율 (의장 11/27)

바닥을 찾는다: 바닥 조건에 맞으면 초록불(1), 아니면 꺼짐(0). 켜진 비율(%) = 켜진 수 ÷ 자료가 있는 기준 수 × 100.
19:27 "과반수가 아니라 %로", 19:44·19:54 기준 확정.
  MI01 공포와 탐욕 ≤ 15
  MI02 CTA 근사값 ≤ −3.3σ
  MI03 VIX ≥ 30, 켜진 날부터 5거래일 유지
  MI04 하이일드 스프레드 ≥ 3%
  MI05 10년 금리 − 연준 기준금리(IOER, 2021-07-29부터 IORB) ≥ +0.52%p
  MI06 MOVE ≥ 105(20:24), 켜진 날부터 5거래일 유지
  MI07 원유 변동성 지수(Cboe OVX) ≥ OVX_ON (20:54 '유가를 유가변동성지수로', WTI 80달러 대신)
  MI08 낙폭(1년 최고 대비): S&P500 ≤ −10%, 나스닥100 ≤ −15%, 코스피 ≤ −20% (19:55 "작은 조정도 잡게")
       미국은 S&P500·나스닥100 둘 중 하나라도 맞으면 켜짐, 한국은 코스피
  MI09 뺌(19:54) — 과매도 지표 검토 중
  MI10 VIX ÷ VIX3M ≥ 1
  MI11 주식 풋콜 비율(Cboe) ≥ 1.0
  MI12 코스피 50일 이격도 ≤ 93 (한국만)
  MI13 외국인 순매도(한국만, 의장 20:06·20:10): 한국 유니버스 개별주 외국인 순매수 합을 주별(월~금)로 더해,
       전주가 순매도였고 이번 주 순매도가 전주보다 줄었으면(매수로 돈 경우 포함) 그 주 거래일에 초록불.
       이번 주는 그날까지 더한 값으로 전주와 비교한다.
  MI14 QQQM vs RSP Anchored VWAP (미국만, 20:12): QQQM ÷ RSP 비율이 주황선(2023-08-11 저점부터의 RSP 거래량 가중 평균)
       위 10% 안(비율 ≤ 주황선 × 1.10)이면 초록불.
  MI15 맥클렐런 오실레이터(유니버스판, 20:12 역산값): 오른 종목 수 A·내린 종목 수 D로 (A − D) ÷ (A + D) × 1000의
       19일 지수이동평균 − 39일 지수이동평균. 미국 유니버스 ≤ −50, 한국 유니버스 ≤ −80이면 초록불.
  신용잔고는 기준에서 뺌(20:06).
  MI16~MI22 (11/30, 미국만): 골드만삭스 '바닥 형성 세 조건' 그래프에서. 위 RULES 참고. MI23(RSP÷SPYM)은 일반 기준값이 없어 값만.
미국 = MI01~MI08·MI10·MI11·MI14~MI22, 한국 = MI01~MI07·MI08(코스피)·MI10~MI13·MI15(한국 유니버스).
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "source", "market"))
import cta as C  # noqa: E402

OVX_ON = 50             # MI07 원유 변동성 지수 기준(의장 11/28 0:17 확정, 10년 저점 절반을 맞히는 역산값)
RULES = [  # (번호, 이름, 기준 글)
    ("MI01", "공포와 탐욕 지수", "15 이하"),
    ("MI02", "CTA 근사값", "−3.3σ 이하"),
    ("MI03", "VIX", "30 이상, 5거래일 유지"),
    ("MI04", "하이일드 스프레드", "3% 이상"),
    ("MI05", "10년 금리 − 연준 기준금리", "+0.52%p 이상"),
    ("MI06", "MOVE", "105 이상, 5거래일 유지"),
    ("MI07", "원유 변동성 지수", f"{OVX_ON:g} 이상"),
    ("MI08", "지수 낙폭 (1년 최고 대비)", "S&P −10% 또는 나스닥 −15% / 코스피 −20%"),
    ("MI10", "VIX ÷ VIX3M", "1 이상"),
    ("MI11", "주식 풋콜 비율", "1.0 이상"),
    ("MI12", "코스피 50일 이격도", "93 이하 (한국만)"),
    ("MI13", "외국인 순매수 (주별 합)", "전주 순매도보다 이번 주 매도가 줄면 (한국만)"),
    ("MI14", "QQQM vs RSP Anchored VWAP", "비율이 주황선 위 10% 안 (미국만)"),
    ("MI15", "맥클렐런 오실레이터 (유니버스)", "미국 −50 이하 / 한국 −80 이하"),
    # 11/30 의장 "코딩해서 넣어" — 골드만삭스 '바닥 형성 세 조건'(투자심리·연준 완화·포지션 축소) 그래프에서 (미국만)
    ("MI16", "S&P 500 동일 가중(RSP) 낙폭", "1년 최고 대비 −10% 이하 (조정의 표준 정의, 하락 확산)"),
    ("MI17", "2년 금리 − 연준 기준금리", "−1.0%p 이하 (2년 금리가 기준금리보다 1%p 넘게 낮으면 곧 인하, Tillberg 관찰)"),
    ("MI18", "미국 주식 ETF 자금 흐름 (SPYM + SPDR 섹터 11개, 4주 합)", "순유출 (0 미만)"),
    ("MI19", "섹터 자금 방어 쏠림 (4주 합)", "방어(필수소비재·유틸리티·헬스케어) 유입 + 이면서 기술·임의소비재·통신 유출 −"),
    ("MI20", "자산운용사 S&P 500 선물 순매수 (CFTC, 총포지션 대비 %)", "10년 백분위 10 이하 (포지션 극단 하위 10%, 업계 관행 90/10)"),
    ("MI21", "개인투자자 강세 − 약세 (AAII 조사)", "10년 평균 − 2 표준편차 이하 (LPL Research 극단 비관 기준)"),
    ("MI22", "S&P 500 향후 12개월 PER (S&P 다우존스 이익 전망)", "15배 이하 (골드만 그래프의 과거 저점 14~15배)"),
    ("MI23", "RSP ÷ S&P 500(SPYM) 비율", "일반 기준값 없음 — 값만 (의장 11/30 '일단 코딩')"),
    # 11/30 16:39 의장 "1번은 바로 MI에" — check_sector_ratio.py 시험 1위(10년 바닥 구간 8/33, 켜진 날 62%가 구간 안)
    ("MI24", "성장주 ÷ 현금 (SPYG ÷ BIL)", "26주(126거래일) 최저 (신저가 규칙, 의장 결정 대기: 26주·52주)"),
]
# 의장이 기준값을 정하기 전에는 값만 보여 주고 켜진 수·자료 수에 넣지 않는다(None)
MI17_ON = -1.0    # 2년 금리 − 기준금리 %p 이하 (Seeking Alpha, J. Tillberg "Watch The 2-Year Treasury Yield For Fed Cut Insights")
MI20_ON = 10      # CFTC 자산운용사 순매수 10년 백분위 이하 (포지션 지표 90/10 백분위 관행)
MI21_SD = 2       # AAII 강세 − 약세가 10년 이동 평균 − 2 표준편차 이하 (LPL Research)
MI23_ON = None    # RSP ÷ SPYM: 일반 기준값을 못 찾음 → 값만
MI22_ON = 15      # 향후 12개월 PER 이하
MI24_W = 126      # SPYG ÷ BIL 신저가 기간(거래일). 26주 = 바닥 구간 14/33·켜진 날 45% 구간 안, 52주 = 8/33·62%
ETF_ALL = ["SPYM", "XLK", "XLC", "XLY", "XLF", "XLI", "XLB", "XLE", "XLV", "XLP", "XLU", "XLRE"]
ETF_DEF = ["XLP", "XLU", "XLV"]          # 방어
ETF_GRO = ["XLK", "XLY", "XLC"]          # 기술·임의소비재·통신
FLOW_DAYS = 20                            # 4주
ANCHOR = "2023-08-11"   # MI14 주황선 시작일 (QQQM ÷ RSP 2023년 하반기 저점)


def anchored_vwap(px, vol, start=ANCHOR):
    """시작일부터 거래량 가중 평균"""
    w = px[start:]
    v = vol.reindex(w.index).fillna(0)
    return (w * v).cumsum() / v.cumsum()


def mcclellan(P, cols):
    """유니버스판 맥클렐런 오실레이터 (비율 조정)"""
    X = P[cols].astype(float)
    X = X[X.notna().sum(axis=1) >= len(cols) * 0.5]  # 그 시장이 열린 날만
    ch = X.diff()
    a, d = (ch > 0).sum(axis=1), (ch < 0).sum(axis=1)
    rana = ((a - d) / (a + d).where(a + d > 0) * 1000).dropna()
    return rana.ewm(span=19, adjust=False).mean() - rana.ewm(span=39, adjust=False).mean()


US_COLS = lambda P: [c for c in P.columns if not c.startswith("^") and not c.endswith((".KS", ".KQ"))]
KR_COLS = lambda P: [c for c in P.columns if c.endswith((".KS", ".KQ"))]


def hold(s, n):
    """켜진 날부터 n거래일 유지 (켜진 날 포함)"""
    return s.astype(int).rolling(n, min_periods=1).max() > 0


def rate_gap(m):
    """10년 금리 − 연준 기준금리(지급준비금 이자율 IOER, 2021-07-29부터 IORB = 목표 범위 위쪽), %p"""
    tn = m["DGS10"].dropna()
    pol = pd.concat([m["IOER"].dropna(), m["IORB"].dropna()]).sort_index()
    pol = pol[~pol.index.duplicated(keep="last")].reindex(tn.index, method="ffill")
    return (tn - pol).dropna()


def foreign_week(F):
    """F: 가격10년_국내수급(날짜·코드·외국인 …, 백만원) → 주별 외국인 순매수 합(억원), 날짜별 MI13 켜짐"""
    F = F.copy()
    F["날짜"] = pd.to_datetime(F["날짜"].astype(str))
    F = F.drop_duplicates(["날짜", "코드"], keep="last")
    day = F.groupby("날짜")["외국인"].sum() / 100
    wk = day.groupby(day.index.to_period("W-FRI"))
    to_date = wk.cumsum()                       # 이번 주 그날까지의 합
    full = wk.sum()                             # 주 전체 합
    prev = pd.Series(full.shift(1).reindex(day.index.to_period("W-FRI")).values, index=day.index)
    on = (to_date > prev) & (prev < 0)
    return full, on.astype(float)


def etf_flow(E):
    """가격10년_ETF좌수일별 → 날짜 × ETF 하루 자금 유입(억 달러) = 좌수 변화 × NAV (SPDR 공식 이력)"""
    E = E[E["코드"].isin(ETF_ALL)].copy()
    E["날짜"] = pd.to_datetime(E["수집일"].astype(str))
    E = E.drop_duplicates(["날짜", "코드"], keep="last")
    sh = E.pivot(index="날짜", columns="코드", values="상장좌수").astype(float)
    nav = E.pivot(index="날짜", columns="코드", values="NAV").astype(float)
    return sh.diff() * nav / 1e8


def weekly_daily(s):
    """주 1번 자료(CFTC·AAII)를 다음 발표까지 날마다 이어 씀"""
    s = s.dropna()
    s.index = pd.to_datetime(s.index)
    return s.resample("D").ffill(limit=8) if len(s) else s


def values(m, P=None, Vol=None, E=None):
    """기준에 쓰는 값(그날 숫자)"""
    spx = m["SPX"].dropna()
    v = {"MI01": m["공포탐욕"].dropna(), "MI02": C.cta(m[["SPX", "NDX", "RUT"]])["CTA σ"],
         "MI03": m["VIX"].dropna(), "MI04": m["BAMLH0A0HYM2"].dropna(), "MI05": rate_gap(m),
         "MI06": m["MOVE"].dropna(), "MI07": m["OVX"].dropna() if "OVX" in m else pd.Series(dtype=float),
         "MI08": (spx / spx.rolling(252, min_periods=1).max() - 1) * 100,
         "MI08 나스닥100": (lambda n: (n / n.rolling(252, min_periods=1).max() - 1) * 100)(m["NDX"].dropna()),
         "MI10": (m["VIX"] / m["VIX3M"]).dropna(), "MI11": m["CPCE"].dropna()}
    if P is not None and "^KS11" in P:
        ks = P["^KS11"].dropna()
        v["MI08 코스피"] = (ks / ks.rolling(252, min_periods=1).max() - 1) * 100
        v["MI12"] = ks / ks.rolling(50).mean() * 100
    if P is not None:
        v["MI15"] = mcclellan(P, US_COLS(P))
        v["MI15 한국"] = mcclellan(P, KR_COLS(P))
        if Vol is not None and {"QQQM", "RSP"} <= set(P.columns) and "RSP" in Vol:
            r = (P["QQQM"] / P["RSP"]).dropna()
            v["MI14 비율"] = r
            v["MI14 주황선"] = anchored_vwap(r, Vol["RSP"])
            v["MI14"] = (r / v["MI14 주황선"] - 1).dropna() * 100   # 주황선 대비 %
    if P is not None and "RSP" in P:
        rsp = P["RSP"].dropna()
        v["MI16"] = (rsp / rsp.rolling(252, min_periods=1).max() - 1) * 100
    if P is not None and {"RSP", "SPYM"} <= set(P.columns):
        v["MI23"] = (P["RSP"] / P["SPYM"]).dropna()
    if P is not None and {"SPYG", "BIL"} <= set(P.columns):
        r = (P["SPYG"] / P["BIL"]).dropna()
        v["MI24"] = r
        v["MI24 최저"] = r.rolling(MI24_W, min_periods=int(MI24_W * 0.95)).min()
    if "DGS2" in m and m["DGS2"].notna().any():
        pol = pd.concat([m["IOER"].dropna(), m["IORB"].dropna()]).sort_index()
        pol = pol[~pol.index.duplicated(keep="last")]
        two = m["DGS2"].dropna()
        v["MI17"] = (two - pol.reindex(pol.index.union(two.index)).ffill().reindex(two.index)).dropna()
    if E is not None:
        fl = etf_flow(E)
        if len(fl):
            v["MI18"] = fl.sum(axis=1, min_count=1).rolling(FLOW_DAYS).sum().dropna()
            v["MI19 방어"] = fl[[c for c in ETF_DEF if c in fl]].sum(axis=1).rolling(FLOW_DAYS).sum().dropna()
            v["MI19 성장"] = fl[[c for c in ETF_GRO if c in fl]].sum(axis=1).rolling(FLOW_DAYS).sum().dropna()
            v["MI19"] = (v["MI19 방어"] - v["MI19 성장"]).dropna()
    if {"CFTC_AM_LONG", "CFTC_AM_SHORT"} <= set(m.columns):
        L, S_ = m["CFTC_AM_LONG"].dropna(), m["CFTC_AM_SHORT"].dropna()
        net = ((L - S_) / (L + S_) * 100).dropna()
        v["MI20"] = weekly_daily(net)
        v["MI20 백분위"] = weekly_daily(net.rolling(520, min_periods=104).rank(pct=True) * 100)   # 10년(520주)
    if {"AAII_BULL", "AAII_BEAR"} <= set(m.columns):
        sp = (m["AAII_BULL"] - m["AAII_BEAR"]).dropna()
        v["MI21"] = weekly_daily(sp)
        v["MI21 문턱"] = weekly_daily(sp.rolling(520, min_periods=104).mean() - MI21_SD * sp.rolling(520, min_periods=104).std())
    if "SP_FWD_EPS" in m and m["SP_FWD_EPS"].notna().any():
        eps = m["SP_FWD_EPS"].dropna()
        v["MI22"] = (spx / eps.reindex(eps.index.union(spx.index)).ffill(limit=10).reindex(spx.index)).dropna()
    return v


def _count(D):
    cols = [c for c in D.columns if c.startswith("MI")]
    D["켜진 수"] = D[cols].sum(axis=1)
    D["자료 수"] = D[cols].notna().sum(axis=1)
    D["켜진 비율"] = D["켜진 수"] / D["자료 수"] * 100
    return D


def signals(m, P=None, Vol=None, E=None):
    """기준마다 켜짐(1)·꺼짐(0) — 각 자료의 날짜 그대로. 미국용 MI08과 한국용 MI08 코스피·MI12."""
    v = values(m, P, Vol, E)
    f = lambda b: b.astype(float)
    ndx = v["MI08 나스닥100"]
    us08 = pd.concat([v["MI08"] <= -10, ndx <= -15], axis=1).ffill(limit=3).fillna(False).any(axis=1)
    S = {"MI01": f(v["MI01"] <= 15), "MI02": f(v["MI02"] <= -3.3), "MI03": f(hold(v["MI03"] >= 30, 5)),
         "MI04": f(v["MI04"] >= 3), "MI05": f(v["MI05"] >= 0.52), "MI06": f(hold(v["MI06"] >= 105, 5)),
         "MI07": f(v["MI07"] >= OVX_ON), "MI08": f(us08), "MI10": f(v["MI10"] >= 1), "MI11": f(v["MI11"] >= 1)}
    if "MI12" in v:
        S["MI08 코스피"] = f(v["MI08 코스피"] <= -20)
        S["MI12"] = f(v["MI12"] <= 93)
    if "MI15" in v:
        S["MI15"] = f(v["MI15"] <= -50)
        S["MI15 한국"] = f(v["MI15 한국"] <= -80)
    if "MI14" in v:
        S["MI14"] = f(v["MI14"] <= 10)
    # 11/30 MI16~MI22 (기준값이 없는 것은 값이 있어도 비워 둠 → 켜진 수·자료 수에 안 들어감)
    nan = lambda x: x * float("nan")
    if "MI16" in v:
        S["MI16"] = f(v["MI16"] <= -10)
    if "MI17" in v:
        S["MI17"] = f(v["MI17"] <= MI17_ON) if MI17_ON is not None else nan(v["MI17"])
    if "MI18" in v:
        S["MI18"] = f(v["MI18"] < 0)
        S["MI19"] = f((v["MI19 방어"] > 0) & (v["MI19 성장"] < 0))
    if "MI20" in v:
        S["MI20"] = f(v["MI20 백분위"] <= MI20_ON) if MI20_ON is not None else nan(v["MI20"])
    if "MI21" in v:
        S["MI21"] = f(v["MI21"] <= v["MI21 문턱"].reindex(v["MI21"].index))
    if "MI22" in v:
        S["MI22"] = f(v["MI22"] <= MI22_ON)
    if "MI23" in v:
        S["MI23"] = nan(v["MI23"])
    if "MI24" in v:
        lo = v["MI24 최저"]
        S["MI24"] = f(v["MI24"] <= lo).where(lo.notna())
    return S


def _table(S, idx, cols):
    D = pd.DataFrame({k: S[k] for k in cols})
    D = D.reindex(D.index.union(idx)).ffill(limit=3).reindex(idx)
    return _count(D)


def table(m, P=None, Vol=None, E=None):
    """미국: 날마다 MI 켜짐(1)·꺼짐(0), 켜진 수, 켜진 비율(%). 날짜 = S&P500 거래일."""
    S = signals(m, P, Vol, E)
    cols = ["MI01", "MI02", "MI03", "MI04", "MI05", "MI06", "MI07", "MI08", "MI10", "MI11"]
    cols += [c for c in ("MI14", "MI15", "MI16", "MI17", "MI18", "MI19", "MI20", "MI21", "MI22", "MI23", "MI24") if c in S]
    return _table(S, m["SPX"].dropna().index, cols)


def table_kr(m, P, F=None, Vol=None):
    """한국: 미국 것에서 MI08을 코스피 낙폭으로 바꾸고 MI12(코스피 50일 이격도)·MI13(외국인)을 더함. 날짜 = 코스피 거래일.
    F = 가격10년_국내수급(없으면 MI13 빼고)."""
    S = signals(m, P, Vol)
    S["MI08"] = S.pop("MI08 코스피")
    S["MI15"] = S.pop("MI15 한국")
    cols = ["MI01", "MI02", "MI03", "MI04", "MI05", "MI06", "MI07", "MI08", "MI10", "MI11", "MI12"]
    if F is not None:
        S["MI13"] = foreign_week(F)[1]
        cols.append("MI13")
    cols.append("MI15")
    return _table(S, P["^KS11"].dropna().index, cols)


if __name__ == "__main__":
    import check_episodes as E
    m, P = E.load("가격10년_시장지표"), E.load("가격10년_종가")
    print(table(m).tail(8).to_string())
    print(table_kr(m, P).tail(8).to_string())
