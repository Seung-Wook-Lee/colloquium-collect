"""MI 초록불과 켜진 비율

바닥을 찾는다: 바닥 조건에 맞으면 초록불(1), 아니면 꺼짐(0). 켜진 비율(%) = 켜진 수 ÷ 자료가 있는 기준 수 × 100.
번호(12/2 새로 매김, 관련된 것끼리): 기준 글은 아래 RULES.
  MI01 공포와 탐욕 · MI02 풋콜 · MI03 CTA · MI04 VIX · MI05 VIX÷VIX3M · MI06 MOVE · MI07 원유 변동성
  MI08 하이일드 · MI09 10년 금리 − 기준금리 · MI10 자산운용사 S&P 선물 · MI11 지수 낙폭 · MI12 코스피 이격도(한국만)
  MI13 맥클렐런(유니버스) · MI14 섹터 폭 · MI15 RSP÷SPYM(값만) · MI16 나스닥100÷RSP · MI17 QQQM vs RSP 주황선
  MI18 SPYG÷BIL · MI19 IWF÷IWD · MI20 섹터 자금 방어 쏠림 · MI21 외국인 순매수(한국만) · MI22 PER
  MI11 낙폭: 미국은 S&P500 ≤ −10% 또는 나스닥100 ≤ −15%, 한국은 코스피 ≤ −20%.
  MI21 외국인: 한국 유니버스 개별주 외국인 순매수 합을 주별로 더해, 전주가 순매도였고 이번 주 순매도가 줄면 초록불.
  MI17 주황선 = 2023-08-11 저점부터의 RSP 거래량 가중 평균.
  MI13 맥클렐런: (A − D) ÷ (A + D) × 1000의 19일 − 39일 지수이동평균. 미국 ≤ −50, 한국 ≤ −80.
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "source", "market"))
import cta as C  # noqa: E402

OVX_ON = 47.5           # MI07 원유 변동성 지수 기준 (50에서 5% 느슨하게, 12/2)
RULES = [  # (번호, 이름, 기준 글)
    ("MI01", "공포와 탐욕 지수", "15 이하"),
    ("MI03", "CTA 근사값", "−3.0σ 이하"),
    ("MI04", "VIX", "30 이상이면 켜지고, 25 아래로 내려올 때까지 유지"),
    ("MI08", "하이일드 스프레드", "3.7% 이상"),
    ("MI09", "미국채 10년 금리", "4.8% 이상이면 켜짐 (FRED DGS10)"),
    ("MI06", "MOVE", "99.75 이상, 5거래일 유지 (105에서 5% 느슨하게)"),
    ("MI07", "원유 변동성 지수", f"{OVX_ON:g} 이상"),
    ("MI11", "지수 낙폭 (1년 최고 대비)", "S&P −10% 또는 나스닥 −15% / 코스피 −20%"),
    ("MI05", "VIX ÷ VIX3M", "1 이상"),
    ("MI02", "주식 풋콜 비율", "0.7 이상"),
    ("MI12", "코스피 50일 이격도", "93 이하 (한국만)"),
    ("MI21", "외국인 순매수 (주별 합)", "전주 순매도보다 이번 주 매도가 줄면 (한국만)"),
    ("MI17", "QQQM ÷ RSP 주황선(2023-08-11부터 거래량 가중 평균)", "QQQM ÷ RSP 비율이 주황선(2023-08-11부터 RSP 거래량으로 가중한 비율 평균)보다 1.5% 이상 아래 (미국만)"),
    ("MI13", "맥클렐런 오실레이터 (유니버스)", "미국 −50 이하 / 한국 −80 이하"),
    # 골드만삭스 '바닥 형성 세 조건'(투자심리·연준 완화·포지션 축소) 그래프에서 (미국만)
    ("MI20", "섹터 자금 방어 쏠림 (4주 합)", "방어(필수소비재·유틸리티·헬스케어) 유입 + 이면서 기술·임의소비재·통신 유출 −"),
    ("MI10", "자산운용사 S&P 500 선물 순매수 (CFTC, 총포지션 대비 %)", "최근 52주 중 하위 10% (2024년부터 순매수 수준이 25~45%대에서 65~75%대로 바뀌어 1년만 봄)"),
    ("MI22", "S&P 500 향후 12개월 PER (팩트셋 주간 보고서)", "17.5배 이하"),
    ("MI15", "RSP ÷ S&P 500(SPYM) 비율", "일반 기준값 없음 — 값만"),
    # check_sector_ratio.py 시험 1위(10년 바닥 구간 8/33, 켜진 날 62%가 구간 안)
    ("MI18", "성장주 ÷ 현금 (SPYG ÷ BIL)", "26주 최저"),
    # check_sector_ratio.py에서 켜진 날 중 바닥 구간 안 10% 넘은 비율 (미국만)
    ("MI14", "섹터 폭", "SPDR 섹터 11개 중 200일선 아래 6개 이상"),
    ("MI16", "나스닥100 ÷ RSP", "52주 최저에서 0.5% 위까지 (대형 기술주가 같은 비중보다 약함)"),
    ("MI19", "성장 ÷ 가치 (IWF ÷ IWD)", "52주 최저에서 1% 안"),
]
RULES.sort(key=lambda r: r[0])
# 기준값을 정하기 전에는 값만 보여 주고 켜진 수·자료 수에 넣지 않는다(None)
MI20_ON = 10      # MI10 CFTC 자산운용사 순매수 52주 백분위 이하
VIX_ON = 30       # MI04: 30 이상이면 켜짐
VIX_OFF = 25      # MI04: 25 아래로 내려오면 꺼짐
MI23_ON = None    # RSP ÷ SPYM: 일반 기준값을 못 찾음 → 값만
MI22_ON = 17.5    # 향후 12개월 PER 이하
MI24_W = 126      # SPYG ÷ BIL 신저가 기간(거래일). 26주 = 바닥 구간 14/33·켜진 날 45% 구간 안, 52주 = 8/33·62%
ETF_ALL = ["SPYM", "XLK", "XLC", "XLY", "XLF", "XLI", "XLB", "XLE", "XLV", "XLP", "XLU", "XLRE"]
ETF_DEF = ["XLP", "XLU", "XLV"]          # 방어
ETF_GRO = ["XLK", "XLY", "XLC"]          # 기술·임의소비재·통신
SECTORS = ["XLK", "XLC", "XLY", "XLF", "XLI", "XLB", "XLE", "XLV", "XLP", "XLU", "XLRE"]
FLOW_DAYS = 20                            # 4주
ANCHOR = "2023-08-11"   # MI17 주황선 시작일 (QQQM ÷ RSP 2023년 하반기 저점)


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


def latch(x, on, avg):
    """x ≥ on 이면 켜지고, x가 avg(평균) 아래로 내려올 때까지 계속 켜짐"""
    out, lit = [], False
    for a, b in zip(x.values, avg.reindex(x.index).values):
        if a >= on:
            lit = True
        elif lit and b == b and a < b:
            lit = False
        out.append(lit)
    return pd.Series(out, index=x.index)


def rate_gap(m):
    """10년 금리 − 연준 기준금리(지급준비금 이자율 IOER, 2021-07-29부터 IORB = 목표 범위 위쪽), %p"""
    tn = m["DGS10"].dropna()
    pol = pd.concat([m["IOER"].dropna(), m["IORB"].dropna()]).sort_index()
    pol = pol[~pol.index.duplicated(keep="last")].reindex(tn.index, method="ffill")
    return (tn - pol).dropna()


def foreign_week(F):
    """F: 가격10년_국내수급(날짜·코드·외국인 …, 백만원) → 주별 외국인 순매수 합(억원), 날짜별 MI21 켜짐"""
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
    v = {"MI01": m["공포탐욕"].dropna(), "MI03": C.cta(m[["SPX", "NDX", "RUT"]])["CTA σ"],
         "MI04": m["VIX"].dropna(), "MI08": m["BAMLH0A0HYM2"].dropna(), "MI09": m["DGS10"].dropna(),
         "MI06": m["MOVE"].dropna(), "MI07": m["OVX"].dropna() if "OVX" in m else pd.Series(dtype=float),
         "MI11": (spx / spx.rolling(252, min_periods=1).max() - 1) * 100,
         "MI11 나스닥100": (lambda n: (n / n.rolling(252, min_periods=1).max() - 1) * 100)(m["NDX"].dropna()),
         "MI05": (m["VIX"] / m["VIX3M"]).dropna(), "MI02": m["CPCE"].dropna()}
    if P is not None and "^KS11" in P:
        ks = P["^KS11"].dropna()
        v["MI11 코스피"] = (ks / ks.rolling(252, min_periods=1).max() - 1) * 100
        v["MI12"] = ks / ks.rolling(50).mean() * 100
    if P is not None:
        v["MI13"] = mcclellan(P, US_COLS(P))
        v["MI13 한국"] = mcclellan(P, KR_COLS(P))
        if Vol is not None and {"QQQM", "RSP"} <= set(P.columns) and "RSP" in Vol:
            r = (P["QQQM"] / P["RSP"]).dropna()
            v["MI17 비율"] = r
            v["MI17 주황선"] = anchored_vwap(r, Vol["RSP"])
            v["MI17"] = (r / v["MI17 주황선"] - 1).dropna() * 100   # 주황선 대비 %
    if P is not None and {"RSP", "SPYM"} <= set(P.columns):
        v["MI15"] = (P["RSP"] / P["SPYM"]).dropna()
    if P is not None and {"SPYG", "BIL"} <= set(P.columns):
        r = (P["SPYG"] / P["BIL"]).dropna()
        v["MI18"] = r
        v["MI18 최저"] = r.rolling(MI24_W, min_periods=int(MI24_W * 0.95)).min()
    if P is not None and set(SECTORS + ["RSP", "^NDX", "IWF", "IWD"]) <= set(P.columns):
        X = P[SECTORS]
        ma = X.rolling(200, min_periods=180).mean()
        v["MI14"] = (X < ma).sum(axis=1).where((ma.notna().sum(axis=1) >= 10) & (X.notna().sum(axis=1) >= 10)).dropna()
        v["MI16"] = (P["^NDX"] / P["RSP"]).dropna()
        v["MI19"] = (P["IWF"] / P["IWD"]).dropna()
    if E is not None:
        fl = etf_flow(E)
        if len(fl):
            v["MI20 방어"] = fl[[c for c in ETF_DEF if c in fl]].sum(axis=1).rolling(FLOW_DAYS).sum().dropna()
            v["MI20 성장"] = fl[[c for c in ETF_GRO if c in fl]].sum(axis=1).rolling(FLOW_DAYS).sum().dropna()
            v["MI20"] = (v["MI20 방어"] - v["MI20 성장"]).dropna()
    if {"CFTC_AM_LONG", "CFTC_AM_SHORT"} <= set(m.columns):
        L, S_ = m["CFTC_AM_LONG"].dropna(), m["CFTC_AM_SHORT"].dropna()
        net = ((L - S_) / (L + S_) * 100).dropna()
        v["MI10"] = weekly_daily(net)
        v["MI10 백분위"] = weekly_daily(net.rolling(52, min_periods=47).rank(pct=True) * 100)   # 최근 52주(2024년부터 수준이 크게 바뀜)
    if "SP_FWD_PE" in m and m["SP_FWD_PE"].notna().any():   # 팩트셋 주간 보고서 S&P500 향후 12개월 PER(금요일) → 다음 보고서까지 그대로
        pe = m["SP_FWD_PE"].dropna()
        v["MI22"] = pe.reindex(pe.index.union(spx.index)).ffill(limit=10).reindex(spx.index).dropna()
    elif "SP_FWD_EPS" in m and m["SP_FWD_EPS"].notna().any():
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
    """기준마다 켜짐(1)·꺼짐(0) — 각 자료의 날짜 그대로. 미국용 MI08과 한국용 MI11 코스피·MI12."""
    v = values(m, P, Vol, E)
    f = lambda b: b.astype(float)
    ndx = v["MI11 나스닥100"]
    us08 = pd.concat([v["MI11"] <= -10, ndx <= -15], axis=1).ffill(limit=3).fillna(False).any(axis=1)
    S = {"MI01": f(v["MI01"] <= 15), "MI03": f(v["MI03"] <= -3.0), "MI04": f(latch(v["MI04"], VIX_ON, v["MI04"] * 0 + VIX_OFF)),
         "MI08": f(v["MI08"] >= 3.7), "MI09": f(v["MI09"] >= 4.8), "MI06": f(hold(v["MI06"] >= 99.75, 5)),
         "MI07": f(v["MI07"] >= OVX_ON), "MI11": f(us08), "MI05": f(v["MI05"] >= 1), "MI02": f(v["MI02"] >= 0.7)}
    if "MI12" in v:
        S["MI11 코스피"] = f(v["MI11 코스피"] <= -20)
        S["MI12"] = f(v["MI12"] <= 93)
    if "MI13" in v:
        S["MI13"] = f(v["MI13"] <= -50)
        S["MI13 한국"] = f(v["MI13 한국"] <= -80)
    if "MI17" in v:
        S["MI17"] = f(v["MI17"] <= -1.5)
    # 기준값이 없는 것은 값이 있어도 비워 둠 → 켜진 수·자료 수에 안 들어감
    nan = lambda x: x * float("nan")
    if "MI20 방어" in v:
        S["MI20"] = f((v["MI20 방어"] > 0) & (v["MI20 성장"] < 0))
    if "MI10" in v:
        S["MI10"] = f(v["MI10 백분위"] <= MI20_ON) if MI20_ON is not None else nan(v["MI10"])
    if "MI22" in v:
        S["MI22"] = f(v["MI22"] <= MI22_ON)
    if "MI15" in v:
        S["MI15"] = nan(v["MI15"])
    if "MI18" in v:
        lo = v["MI18 최저"]
        S["MI18"] = f(v["MI18"] <= lo).where(lo.notna())
    for k, hi in (("MI14", True), ("MI16", False), ("MI19", False)):
        if k in v:
            x = v[k]
            ext = x.rolling(252, min_periods=240).max() if hi else x.rolling(252, min_periods=240).min()
            if k == "MI14":
                ok = x >= 6                  # 200일선 아래 섹터 6개 이상
            elif hi:
                ok = x >= ext
            else:
                ok = x <= ext * (1.005 if k == "MI16" else 1.01)   # 52주 최저에서 MI16 0.5%, MI19 1% 위까지
            S[k] = f(ok).where(ext.notna())
    return S


def _table(S, idx, cols):
    cols = sorted(cols)
    D = pd.DataFrame({k: S[k] for k in cols})
    D = D.reindex(D.index.union(idx)).ffill(limit=3).reindex(idx)
    return _count(D)


def table(m, P=None, Vol=None, E=None):
    """미국: 날마다 MI 켜짐(1)·꺼짐(0), 켜진 수, 켜진 비율(%). 날짜 = S&P500 거래일."""
    S = signals(m, P, Vol, E)
    cols = ["MI01", "MI03", "MI04", "MI08", "MI09", "MI06", "MI07", "MI11", "MI05", "MI02"]
    cols += [c for c in ("MI17", "MI13", "MI20", "MI10", "MI22", "MI15", "MI18", "MI14", "MI16", "MI19") if c in S]
    return _table(S, m["SPX"].dropna().index, cols)


def table_kr(m, P, F=None, Vol=None):
    """한국: 미국 것에서 MI08을 코스피 낙폭으로 바꾸고 MI12(코스피 50일 이격도)·MI21(외국인)을 더함. 날짜 = 코스피 거래일.
    F = 가격10년_국내수급(없으면 MI21 빼고)."""
    S = signals(m, P, Vol)
    S["MI11"] = S.pop("MI11 코스피")
    S["MI13"] = S.pop("MI13 한국")
    cols = ["MI01", "MI03", "MI04", "MI08", "MI09", "MI06", "MI07", "MI11", "MI05", "MI02", "MI12"]
    if F is not None:
        S["MI21"] = foreign_week(F)[1]
        cols.append("MI21")
    cols.append("MI13")
    return _table(S, P["^KS11"].dropna().index, cols)


def zigzag(px, th=0.05):
    """종가 지그재그 5%: 직전 고점에서 5% 이상 빠졌다가 저점에서 5% 이상 오르면 저점 하나 → [(고점일, 저점일)]"""
    out, pk, tr = [], px.index[0], None
    for d, x in px.items():
        if x > px[pk] and tr is None:
            pk = d
        if x <= px[pk] * (1 - th) and (tr is None or x < px[tr]):
            tr = d
        if tr is not None and x >= px[tr] * (1 + th):
            out.append((pk, tr))
            pk, tr = d, None
        elif tr is not None and x > px[pk]:
            pk, tr = d, None
    return out


def zones(px):
    """바닥 구간: 저점마다 고점~저점 폭을 1로 놓은 아래쪽 0.1 안의 날들 → [날짜들]"""
    out = []
    for pk, tr in zigzag(px):
        line = px[tr] + 0.1 * (px[pk] - px[tr])
        after = px[tr:]
        up = after[after > line].index
        w = px[pk:up[0]] if len(up) else px[pk:]
        out.append(w[w <= line].index)
    return out


def precision(D, px, start="2016-11-21"):
    """기준마다 지난 10년: 켜진 날 중 바닥 구간 안 비율(%), 잡은 바닥 구간 수 / 자료가 있던 구간 수.
    D = table() 또는 table_kr(), px = 그 시장 지수 종가(미국 S&P 500, 한국 코스피).
    → (표, 아무 날 기준 비율 %)"""
    px = px.dropna()[start:]
    zs = zones(px)
    inz = pd.Series(False, index=px.index)
    for z in zs:
        inz[inz.index.isin(z)] = True
    rows = {}
    for c in [c for c in D.columns if c.startswith("MI")]:
        s = D[c].reindex(px.index)
        on = s == 1
        lit, out = int(on.sum()), int((on & ~inz).sum())
        zz = [z for z in zs if s.reindex(z).notna().any()]
        rows[c] = {"켜진 날": lit, "구간 안 %": round(100 * (lit - out) / lit, 1) if lit else None,
                   "잡은 바닥": sum(1 for z in zz if on.reindex(z).any()), "바닥 수": len(zz)}
    return pd.DataFrame(rows).T, round(100 * inz.mean(), 1)


if __name__ == "__main__":
    import check_episodes as E
    m, P = E.load("가격10년_시장지표"), E.load("가격10년_종가")
    print(table(m).tail(8).to_string())
    print(table_kr(m, P).tail(8).to_string())
