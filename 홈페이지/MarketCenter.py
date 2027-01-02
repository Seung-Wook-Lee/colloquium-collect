"""Market Center (블록 1) — 마켓 센터와 옛 수급 센터를 합친 화면 (대표님 12/20 21:21~23:39)

읽기: 사본 긴 표 L (시장지표_·move_배당_·가격·수급_) + 종가 표 Cl
계산: 지표마다 값과 신호등(켜짐·꺼짐·회색 = 기준 대기 또는 자료 없음)
화면: '1. 미국 시장' · '2. 한국 시장' 두 묶음. 묶음마다 신호등 표(짙은 남색 판, 두 단) → 그래프 카드(왼쪽 정보칸, 오른쪽 넓은 3년 그래프, 한 줄에 하나)
저장: everydaydata/MarketCenter_daily_날짜.parquet (지표마다 마지막 날 값·켜짐)
들어가는 것: ctx(L, Cl)  나오는 것: {"key": "1", "section", "top", "pages"}

신호등: 빨강 = 켜짐, 초록 = 꺼짐, 회색 = 기준 대기·자료 없음.
기준 (대표님 12/20 22:24 확정 — S&P500 저점 2020-03-23·2022-10-12·2025-04-08·2026-03-30·2026-11-20 앞뒤 5거래일에 켜지게):
  Fear & Greed ≤16 · CTA ≤−3σ, 과열은 4시그마 뒤 3시그마 하향 돌파(23:37) · 자산운용사 26주 COT 지수 ≤20/≥90 ·
  Put/Call 하루 ≥0.9 또는 10일 평균 ≤0.5 · VIX 30 켜짐 25 꺼짐 · VIX÷VIX3M ≥1 · MOVE ≥106 5거래일 이어짐 · OVX ≥54 · High Yield ≥3.7%
  위험 경고(기준 그대로): US 10Y ≥4.8% · SOFR−IORB >0.3%p · 장단기 금리차(기준 대기) · USD/JPY >160
한국: KOSPI 50일 이격도 >130 과열 · <80 기회. 외국인·기관·연기금 = 오늘 순매수 − 어제 순매수가 마이너스면 켜짐,
  개인은 반대(개인이 많이 팔면 바닥, 대표님 12/20 22:57). 미국 값(F&G·CTA·Put/Call·VIX·MOVE)은 미국 기준 그대로.
"""
import io

import pandas as pd

import page as P
from 공용 import COLS, MISS, NOW, OUT, cta, put_bytes

RED_TXT, GREEN_TXT = "#b91c1c", "#0b5a35"   # 켜진 값 진한 빨강, 꺼진(좋은) 값 짙은 녹색
W_, H_ = 900, 250                          # 그래프 그림 크기 (viewBox)
BREAK_TXT = "4시그마 뒤 3시그마 하향 돌파"


# ---------------------------------------------------------------- 읽기
def series(L, tick, item):
    """L에서 한 줄짜리 시계열. 없으면 빈 Series + 결측 목록에 적음 (대원칙: 비워 두고 넘어감)"""
    x = L[(L["티커"] == tick) & (L["항목"] == item)]
    if x.empty:
        MISS.append(f"마켓: 드라이브 1_data에 {tick} {item} 없음")
        return pd.Series(dtype=float)
    return x.drop_duplicates("날짜", keep="last").set_index("날짜")["값"].astype(float).sort_index()


def latch(x, on, off):
    """on 이상이면 켜지고, 켜진 뒤 off 아래로 내려와야 꺼짐 (VIX 30 / 25)"""
    out, lit = [], False
    for a in x.values:
        if a >= on:
            lit = True
        elif lit and a < off:
            lit = False
        out.append(lit)
    return pd.Series(out, index=x.index)


def cot_index(L):
    """CFTC E-mini S&P500 자산운용사 (매수−매도)÷(매수+매도) → 26주 COT 지수 (Williams: 26주 최저 0 ~ 최고 100)"""
    lg, sh = series(L, "13874A", "매수 계약"), series(L, "13874A", "매도 계약")
    r = ((lg - sh) / (lg + sh) * 100).dropna()
    r = r[~pd.PeriodIndex(r.index, freq="W").duplicated(keep="last")]   # 2027년부터 1주일에 2번 나와도 주마다 마지막 값 하나로 26주를 셈
    lo, hi = r.rolling(26, min_periods=26).min(), r.rolling(26, min_periods=26).max()
    return ((r - lo) / (hi - lo) * 100).dropna()


def etf_flow(L):
    """업종 ETF 자금 유입 정도 (방어 − 성장): State Street 일별 상장 좌수·NAV (시장지표_, 출처 ssga.com navhist)
    하루 유입 = (오늘 좌수 − 어제 좌수) × 오늘 NAV. 좌수가 하루에 1.8배 넘게 늘거나 0.56배 아래로 줄면 분할로 보고 그날은 0.
    방어(XLP·XLU·XLV) 합 − 성장(XLK·XLY·XLC) 합의 20거래일 합, 억 달러."""
    def one(t):
        s, n = series(L, t, "상장 좌수"), series(L, t, "NAV")
        if s.empty or n.empty:
            return None
        ch = s / s.shift(1)
        f = (s - s.shift(1)) * n.reindex(s.index)
        return f.where((ch < 1.8) & (ch > 0.56), 0.0)
    parts = {t: one(t) for t in ("XLP", "XLU", "XLV", "XLK", "XLY", "XLC")}
    if any(v is None for v in parts.values()):
        return pd.Series(dtype=float)
    D = pd.DataFrame(parts)
    D = D[D.index >= max(v.dropna().index.min() for v in parts.values())].fillna(0.0)
    net = D[["XLP", "XLU", "XLV"]].sum(axis=1) - D[["XLK", "XLY", "XLC"]].sum(axis=1)
    return (net.rolling(20, min_periods=20).sum() / 1e8).dropna()


def flow(L, who):
    """코스피 시장 투자자 순매수 (백만원 → 억원)"""
    return series(L, "KOSPI", f"{who} 순매수(백만원)") / 100


# ---------------------------------------------------------------- 지표 하나
def ind(name, desc, s, unit, dec, on, refs, rule, **kw):
    """지표 하나: 이름·작은 설명·값 시리즈·단위·소수 자리·켜짐 시리즈(None = 기준 대기)·기준선·기준 글"""
    return dict(n=name, f=desc, s=s.dropna() if s is not None else pd.Series(dtype=float), u=unit, d=dec,
                on=on, refs=refs, rule=rule, **kw)


def state(x):
    """마지막 날 켜짐(True)·꺼짐(False)·회색(None)"""
    if x["on"] is None or x["s"].empty:
        return None
    o = x["on"].reindex(x["s"].index).dropna()
    return bool(o.iloc[-1]) if len(o) else None


def fmt(x, v, sign=False):
    if v is None or v != v:
        return "—"
    return (f"{v:+,.{x['d']}f}" if sign else f"{v:,.{x['d']}f}") + x["u"]


def build(L, Cl):
    """미국·한국 지표 목록 (화면 순서 그대로)"""
    spx = Cl["^GSPC"].dropna() if "^GSPC" in Cl else pd.Series(dtype=float)
    ksp = Cl["^KS11"].dropna() if "^KS11" in Cl else pd.Series(dtype=float)
    m = pd.DataFrame({"SPX": Cl.get("^GSPC"), "NDX": Cl.get("^NDX"), "RUT": Cl.get("^RUT")}).ffill(limit=3).dropna()
    c = cta(m)["CTA σ"] if len(m) > 300 else pd.Series(dtype=float)
    hi60 = c.rolling(60, min_periods=1).max()
    brk = (c < 3) & (c.shift(1) >= 3) & (hi60 >= 4)                                # 4σ를 찍은 뒤 3σ 아래로 내려온 날
    c_on = (c <= -3) | (brk.astype(float).rolling(20, min_periods=1).max() > 0)    # 하향 돌파 뒤 20거래일 켜 둠

    fg = series(L, "CNN_FG", "값")
    cot = cot_index(L)
    pc = series(L, "CPCE", "값")
    pc10 = pc.rolling(10, min_periods=10).mean()
    vix, v3 = series(L, "VIX", "종가"), series(L, "VIX3M", "종가")
    vr = (vix / v3.reindex(vix.index)).dropna()
    mv = series(L, "^MOVE", "종가")
    ovx = series(L, "OVX", "종가")
    hy = series(L, "BAMLH0A0HYM2", "값")
    t10, t2 = series(L, "DGS10", "값"), series(L, "DGS2", "값")
    sofr, iorb = series(L, "SOFR", "값"), series(L, "IORB", "값")
    so = ((sofr - iorb.reindex(sofr.index.union(iorb.index)).ffill().reindex(sofr.index)).dropna()
          if len(sofr) and len(iorb) else pd.Series(dtype=float))
    spr = (t10 - t2.reindex(t10.index)).dropna()
    jpy = series(L, "JPY=X", "종가")
    dxy = series(L, "DX-Y.NYB", "종가")
    ef = etf_flow(L)

    us = [ind("Fear & Greed", "CNN 공포와 탐욕 지수", fg, "", 0, fg <= 16, [16], "16 이하"),
          ind("CTA", "Commodity Trading Advisor · 추세 추종 펀드 포지션 추정", c, "σ", 2, c_on, [3, -3],
              f"−3σ 이하 바닥 · {BREAK_TXT} (20거래일)", kind="cta", ov=spx, ovname="S&P 500", brk=brk),
          ind("자산운용사 순매수 비율", "CFTC E-mini S&P500 · 26주 COT 지수 (주 1번)", cot, "", 0,
              (cot <= 20) | (cot >= 90), [90, 20], "20 이하 바닥, 90 이상 과열", kind="band"),
          ind("Cboe Equity Put/Call Ratio", "주식 옵션 풋 ÷ 콜 거래량", pc, "", 2, (pc >= 0.9) | (pc10 <= 0.5), [0.9, 0.5],
              "하루 0.9 이상, 10일 평균 0.5 이하", kind="pcr", ma=pc10),
          ind("VIX", "Cboe Volatility Index · S&P500 30일 예상 변동성", vix, "", 2, latch(vix, 30, 25), [30, 25], "30 이상이면 공포, 25 아래로 내려오면 끝"),
          ind("VIX ÷ VIX3M", "VIX3M = 3개월 예상 변동성", vr, "", 2, vr >= 1, [1], "1 이상"),
          ind("MOVE", "ICE BofA MOVE Index · 미국 국채 예상 변동성", mv, "", 1,
              (mv >= 106).astype(float).rolling(5, min_periods=5).min() > 0, [106], "106 이상, 5거래일 이어짐"),
          ind("OVX", "Cboe Crude Oil Volatility Index · 원유 예상 변동성", ovx, "", 1, ovx >= 54, [54], "54 이상"),
          ind("High Yield Spread", "FRED · 하이일드 채권 금리 − 국채 금리", hy, "%", 2, hy >= 3.7, [3.7], "3.7% 이상"),
          ind("US 10Y Treasury", "FRED · 미국채 10년 금리", t10, "%", 2, t10 >= 4.8, [], "4.8% 이상",   # 4.8 선은 긋지 않음 (대표님 1/2 01:08), 신호등 기준은 그대로
              guides=[(5.5, "#7c3aed"), (5.0, "#dc2626"), (4.5, "#166534"), (4.0, "#111827"), (3.5, "#111827")]),   # 보조선 (대표님 1/1 18:40)
          ind("SOFR − IORB", "FRED · 단기 자금 금리 − 지급준비금 이자율 (플러스 = 자금 빡빡함)", so, "%p", 2, so > 0.3, [0.3, 0],
              "+0.3%p 넘으면", sign=True),
          ind("장단기 금리차 (10Y − 2Y)", "FRED DGS10 − DGS2 · 마이너스 = 역전", spr, "%p", 2, None, [0], "기준 정하는 중", sign=True),
          ind("USD/JPY", "야후 JPY=X · 1달러당 엔", jpy, "", 2, jpy > 160, [160], "160 넘으면"),
          ind("US Dollar Index", "야후 DX-Y.NYB · ICE 미국 달러지수", dxy, "", 2, None, [], "기준 정하는 중"),
          ind("업종 ETF 자금 유입 정도 (방어 − 성장)", "State Street 방어(XLP·XLU·XLV) − 성장(XLK·XLY·XLC) · 20거래일 합", ef, "억$", 1,
              ef > 0, [0], "플러스 = 방어 쪽으로 돈이 몰림", sign=True, noband=True),
          ind("미국 공매도 잔고 증감", "유니버스 미국 종목 중앙값 · 지난번 대비", None, "%", 1, None, [], "FINRA 자료 수집 전"),
          ind("미국 공매도 잔고 일수", "유니버스 미국 종목 중앙값 · 보름마다", None, "일", 2, None, [], "FINRA 자료 수집 전")]

    dsp = (ksp / ksp.rolling(50, min_periods=50).mean() * 100).dropna()

    def kflow(who, reverse=False):
        s = flow(L, who)
        d = s.diff()
        on = ((d > 0) if reverse else (d < 0)).where(d.notna())
        desc = ("오늘 순매수 − 어제 순매수 · 마이너스 초록 (개인이 많이 팔면 바닥)" if reverse
                else "오늘 순매수 − 어제 순매수 · 플러스 초록")
        return ind(f"{who} 순매수", desc, s, "억", 0, on, [0], "어제보다 순매수 늘면" if reverse else "어제보다 순매수 줄면",
                   kind="flow", sign=True)

    kr = [ind("KOSPI 50일 이격도", "종가 ÷ 50일 평균 × 100", dsp, "", 1, (dsp > 130) | (dsp < 80), [130, 80], "130 넘으면 과열, 80 아래면 기회"),
          kflow("외국인"),
          dict(us[0], f="미국 값 · CNN 공포와 탐욕 지수"),
          dict(us[1], f="미국 값 · Commodity Trading Advisor", ov=ksp, ovname="KOSPI"),
          dict(us[3], f="미국 값 · 주식 옵션 풋 ÷ 콜 거래량"),
          dict(us[4], f="미국 값 · S&P500 30일 예상 변동성"),
          dict(us[6], f="미국 값 · 미국 국채 예상 변동성"),
          kflow("연기금"), kflow("기관"), kflow("개인", reverse=True)]
    return us, kr


# ---------------------------------------------------------------- 화면
def lamp(st):
    return "<span class='lp na'></span>" if st is None else f"<span class='lp {'on' if st else 'off'}'></span>"


def table(xs, last, pre):
    """신호등 표: 짙은 남색 판, 넓은 화면 두 단 (신호 · 이름+작은 설명 · 값+기준).
    줄을 누르면 그 줄 아래에 그래프 카드가 열림 (대표님 1/1 18:41). 카드는 처음에 접어 둠, 여닫기는 ui.js"""
    rows = []
    for i, x in enumerate(xs):
        st, s = state(x), x["s"]
        v = fmt(x, s.iloc[-1], x.get("sign", False)) if len(s) else "—"
        note = x["rule"]
        if x.get("kind") == "flow" and len(s) > 1:
            note = f"어제 대비 {s.iloc[-1] - s.iloc[-2]:+,.0f}억"
        if len(s):   # 모든 값에 기준 날짜 (대표님 12/26)
            note += f" · {s.index[-1].month}/{s.index[-1].day}"
        cd = card(x, f"{pre}{i}")
        rows.append(f"<div class='r{' hot' if st else ''}{' op-able' if cd else ''}'>{lamp(st)}<span class=n>{P.esc(x['n'])}<small>{P.esc(x['f'])}</small></span>"
                    f"<b>{P.esc(v)}</b><small class=c>{P.esc(note)}</small></div>" + (f"<div class=cw>{cd}</div>" if cd else ""))
    return "<div class=dk>" + "".join(rows) + "</div>"


def svg(x, k):
    """3년 그래프 (SVG). 켜진 날 붉은 띠, 기준선은 회색 실선. CTA는 +3σ 위 초록·−3σ 아래 분홍으로 칠하고 지수를 옅게 겹침"""
    s = x["s"].rolling(20, min_periods=1).sum() if x.get("kind") == "flow" else x["s"]   # 순매수는 20거래일 누적으로 그림
    yrs = 1 if x.get("kind") == "band" else 3          # 자산운용사는 1년 (대표님 12/22 01:14), Put/Call은 3년 (대표님 12/24 23:42)
    s = s[s.index >= s.index[-1] - pd.DateOffset(years=yrs)]
    refs = x["refs"]
    r_ = x["ma"].reindex(s.index) if x.get("kind") == "pcr" else s   # Put/Call은 10일 평균에 맞춘 눈금 (하루 튄 값에 눌리지 않게)
    gv = [v for v, _ in x.get("guides", [])]
    lo, hi = min([r_.min()] + refs + gv), max([r_.max()] + refs + gv)
    pad = (hi - lo) * 0.08 or 1
    lo, hi = lo - pad, hi + pad
    n = len(s)
    X = lambda i: i * W_ / max(n - 1, 1)                       # noqa: E731
    Y = lambda v: 10 + (hi - v) / (hi - lo) * (H_ - 34)        # noqa: E731
    m = x["ma"].reindex(s.index) if x.get("kind") == "pcr" else s   # 진한 선 = Put/Call은 10일 평균, 나머지는 값 그대로
    f0 = next((i for i, v in enumerate(m.values) if v == v), 0)
    pts = " L".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(m.values) if v == v)
    pos = {d: i for i, d in enumerate(s.index)}
    g = []
    for t in (lo + (hi - lo) * q for q in (0.25, 0.5, 0.75)):   # 눈금
        g.append(f"<line x1='0' x2='{W_}' y1='{Y(t):.1f}' y2='{Y(t):.1f}' stroke='#f1f5f9'/>"
                 f"<text x='{W_ - 2}' y='{Y(t) - 4:.1f}' text-anchor='end' class='ax'>{t:,.{x['d']}f}</text>")
    pv = None
    for i, d in enumerate(s.index):                             # 해 바뀌는 곳 (1년 그래프는 달 바뀌는 곳)
        k_ = d.month if yrs == 1 else d.year
        if pv is not None and k_ != pv:
            lab = (f"{d.year}.{d.month:02d}" if d.month == 1 else f"{d.month:02d}") if yrs == 1 else f"{d.year}"
            g.append(f"<line x1='{X(i):.1f}' x2='{X(i):.1f}' y1='10' y2='{H_ - 24}' stroke='#f1f5f9'/>"
                     f"<text x='{X(i):.1f}' y='{H_ - 6}' class='ax' text-anchor='middle'>{lab}</text>")
        pv = k_
    if x["on"] is not None and x.get("kind") not in ("flow", "cta", "pcr", "band") and not x.get("noband"):   # 켜진 날 붉은 띠
        on = x["on"].reindex(s.index).fillna(False).astype(bool).values
        b = None
        for i, v in enumerate(list(on) + [False]):
            if v and b is None:
                b = i
            if not v and b is not None:
                g.append(f"<rect x='{X(b):.1f}' y='10' width='{max(X(i - 1) - X(b), 1.6):.1f}' height='{H_ - 34}' fill='rgba(220,38,38,.18)'/>")
                b = None
    if x.get("ov") is not None and len(x["ov"]):                # 지수 옅게 겹침 (자기 눈금)
        o = x["ov"].reindex(s.index).ffill().dropna()
        if len(o):
            olo, ohi = o.min(), o.max()
            op = (ohi - olo) * 0.06 or 1
            OY = lambda v: 10 + (ohi + op - v) / (ohi - olo + 2 * op) * (H_ - 34)   # noqa: E731
            g.append("<path d='M" + " L".join(f"{X(pos[d]):.1f},{OY(v):.1f}" for d, v in o.items())
                     + "' fill='none' stroke='#d6dbe3' stroke-width='2.4'/>")
    if x.get("kind") in ("cta", "pcr", "band") and n > 1:      # 위 기준선 위 초록, 아래 기준선 아래 분홍 (대표님 12/20 23:38 옛 수급 센터 색, 12/22 01:14 Put/Call·자산운용사도)
        top, bot = Y(max(refs)), Y(min(refs))
        area = lambda yb: f"M{X(f0):.1f},{yb:.1f} L{pts} L{X(n - 1):.1f},{yb:.1f} Z"   # noqa: E731
        g.append(f"<clipPath id='u{k}'><rect x='0' y='0' width='{W_}' height='{top:.1f}'/></clipPath>"
                 f"<clipPath id='d{k}'><rect x='0' y='{bot:.1f}' width='{W_}' height='{H_ - bot:.1f}'/></clipPath>"
                 f"<path d='{area(top)}' fill='rgba(11,90,53,.55)' clip-path='url(#u{k})'/>"
                 f"<path d='{area(bot)}' fill='rgba(219,39,119,.50)' clip-path='url(#d{k})'/>")
    if x.get("kind") == "pcr":                                  # 하루 값이 0.9를 넘은 날만 초록 점 (눈금보다 높으면 맨 위에)
        for i, v in enumerate(s.values):
            if v >= max(refs):
                g.append(f"<circle cx='{X(i):.1f}' cy='{Y(min(v, hi)):.1f}' r='3' fill='rgba(11,90,53,.9)'/>")
    for r in ([min(refs)] if x.get("kind") == "pcr" else refs):   # Put/Call은 0.9 선을 긋지 않음 (대표님 1/1 18:40), 기준선: 회색 실선 (점선·경고색은 잘 안 보인다 하심, 12/20 23:37)
        g.append(f"<line x1='0' x2='{W_}' y1='{Y(r):.1f}' y2='{Y(r):.1f}' stroke='#475569' stroke-width='1'/>")
    for v, col in x.get("guides", []):                         # 보조선: 값마다 색 (대표님 1/1 18:40)
        g.append(f"<line x1='0' x2='{W_}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='{col}' stroke-width='1'/>")
    if x.get("kind") == "cta":                                  # 4시그마 뒤 3시그마 하향 돌파 날
        lx = -1e9
        for d in x["brk"][x["brk"]].index:
            if d in pos:
                g.append(f"<line x1='{X(pos[d]):.1f}' x2='{X(pos[d]):.1f}' y1='10' y2='{H_ - 24}' stroke='{RED_TXT}' stroke-width='1.6'/>")
                if X(pos[d]) - lx > 190:                        # 글이 겹치면 선만 긋고 글은 앞의 것 하나
                    g.append(f"<text x='{X(pos[d]) + 4:.1f}' y='22' class='ax' style='fill:{RED_TXT}'>{BREAK_TXT}</text>")
                    lx = X(pos[d])
    st = state(x)
    dot = "#94a3b8" if st is None else (RED_TXT if st else GREEN_TXT)
    g.append(f"<path d='M{pts}' fill='none' stroke='#111827' stroke-width='{2.1 if x.get('kind') in ('cta', 'pcr', 'band') else 1.5}'/>"
             f"<circle cx='{X(n - 1):.1f}' cy='{Y(m.iloc[-1]):.1f}' r='4' fill='{dot}'/>")
    # 커서를 대면 날짜·값이 나오도록 그린 값을 그림에 붙여 둠 (대표님 12/22 01:06). 날짜 = 첫날 + 며칠 뒤, 그리는 일은 ui.js
    dd = ",".join(str((d - s.index[i - 1]).days) if i else "0" for i, d in enumerate(s.index))
    vv = ",".join(f"{v:.{x['d']}f}" for v in s.values)
    nm = "하루" if x.get("kind") == "pcr" else x['n'] + (' 20일 누적' if x.get('kind') == 'flow' else '')
    hv = f" data-t0='{s.index[0]:%Y-%m-%d}' data-dd='{dd}' data-v='{vv}' data-n='{P.esc(nm)}' data-u='{P.esc(x['u'])}' data-k='{x['d']}'" + (" data-s='1'" if x.get("sign") else "")
    if x.get("kind") == "pcr":
        hv += " data-mn='10일 평균' data-m='" + ",".join("" if v != v else f"{v:.{x['d']}f}" for v in m.values) + "'"
    if x.get("ov") is not None and len(x["ov"]):
        o = x["ov"].reindex(s.index).ffill()
        hv += f" data-on='{P.esc(x['ovname'])}' data-o='" + ",".join("" if v != v else f"{v:.0f}" for v in o.values) + "'"
    return f"<svg viewBox='0 0 {W_} {H_}' preserveAspectRatio='none' width='100%' height='{H_}'{hv}>{''.join(g)}</svg>"


def card(x, k):
    """그래프 카드: 왼쪽 정보칸(값·켜짐 기준·1달·1년 변화·3년 중 위치) + 오른쪽 넓은 그래프"""
    s = x["s"]
    if s.empty:
        return ""
    st = state(x)

    def ch(days):
        old = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
        return fmt(x, s.iloc[-1] - old.iloc[-1], True) if len(old) else "—"
    s3 = s[s.index >= s.index[-1] - pd.DateOffset(years=3)]
    dl = [("옅은 선", x["ovname"])] if x.get("ov") is not None else []
    dl.append(("기준", x["rule"]))
    if x.get("kind") == "flow":
        dl += [("어제 대비", fmt(x, s.iloc[-1] - s.iloc[-2], True) if len(s) > 1 else "—"),
               ("20일 누적", fmt(x, s.iloc[-20:].sum(), True)), ("그래프", "20거래일 누적")]
    else:
        dl += [("1달 변화", ch(30)), ("1년 변화", ch(365)), ("3년 중 위치", f"아래에서 {(s3 <= s.iloc[-1]).mean() * 100:.0f}%")]
    cls = "na" if st is None else ("bad" if st else "good")
    dls = "".join(f"<dt>{P.esc(a)}</dt><dd>{P.esc(b)}</dd>" for a, b in dl)
    return (f"<div class=c4><div class=info><div class=nm>{lamp(st)}<b>{P.esc(x['n'])}</b></div><small>{P.esc(x['f'])}</small>"
            f"<b class='v {cls}'>{P.esc(fmt(x, s.iloc[-1], x.get('sign', False)))}</b><small class=dt>{s.index[-1]:%Y-%m-%d}</small>"
            f"<dl>{dls}</dl></div><div class=gr>{svg(x, k)}</div></div>")


CSS = """
.mc .dk{background:linear-gradient(160deg,#0f172a,#1e293b);border-radius:14px;padding:10px 18px;display:grid;grid-template-columns:1fr 1fr;column-gap:32px;box-shadow:0 6px 24px rgba(15,23,42,.25);margin:0 0 22px}
.mc .dk .r{display:grid;grid-template-columns:20px 1fr auto;column-gap:10px;align-items:center;padding:9px 4px;border-bottom:1px solid rgba(148,163,184,.12);color:#e2e8f0}
.mc .dk .n{font-size:.85rem}.mc .dk .n small{display:block;color:#64748b;font-size:.7rem}
.mc .dk .r>b{color:#f8fafc;font-size:.95rem;text-align:right;font-variant-numeric:tabular-nums}.mc .dk .c{grid-column:2/4;text-align:right;color:#64748b;font-size:.7rem}
.mc .dk .r.hot>b{color:#fca5a5;text-shadow:0 0 8px rgba(239,68,68,.6)}
.mc .dk{grid-auto-flow:row dense}.mc .dk .op-able{cursor:pointer}.mc .dk .op-able:hover,.mc .dk .r.op{background:rgba(148,163,184,.10)}
.mc .dk .cw{display:none;grid-column:1/-1;margin:10px 0 4px}.mc .dk .cw.op{display:block}.mc .dk .cw .c4{margin:0}
.mc .lp{display:inline-block;width:12px;height:12px;border-radius:50%;flex:none}
.mc .lp.on{background:radial-gradient(circle at 35% 35%,#fca5a5,#dc2626 60%,#7f1d1d);box-shadow:0 0 6px #ef4444}
.mc .lp.off{background:radial-gradient(circle at 35% 35%,#2f8f5a,#0b5a35 60%,#14532d);box-shadow:0 0 6px #0b5a35}
.mc .lp.na{background:#64748b;box-shadow:inset 0 0 0 2px #94a3b8}
.mc .c4{display:grid;grid-template-columns:230px 1fr;gap:18px;background:#fff;border-radius:12px;padding:16px 20px;margin:0 0 14px;box-shadow:0 2px 10px rgba(15,23,42,.06)}
.mc .c4 .info{border-right:1px solid #f1f5f9;padding-right:14px}.mc .c4 .nm{display:flex;gap:8px;align-items:center}
.mc .c4 small{display:block;margin:3px 0 10px;font-size:.7rem;color:#94a3b8}.mc .c4 small.dt{margin:-6px 0 10px}
.mc .c4 .v{display:block;font-size:1.05rem;margin-bottom:10px;font-variant-numeric:tabular-nums}
.mc .c4 .v.bad{color:#b91c1c}.mc .c4 .v.good{color:#0b5a35}.mc .c4 .v.na{color:#334155}
.mc .c4 dl{display:grid;grid-template-columns:auto 1fr;gap:4px 10px;margin:0;font-size:.75rem}.mc .c4 dt{color:#94a3b8}
.mc .c4 dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}.mc .c4 svg{display:block}.mc .ax{font-size:10px;fill:#94a3b8}
.mc .gr{position:relative;touch-action:pan-y}.mc .gr .vl{position:absolute;top:10px;bottom:24px;width:1px;background:#64748b;pointer-events:none}
.mc .gr .tip{position:absolute;top:0;background:#fff;border:1px solid #cbd5e1;border-radius:6px;padding:3px 8px;font-size:.72rem;color:#334155;white-space:nowrap;pointer-events:none;font-variant-numeric:tabular-nums;box-shadow:0 2px 8px rgba(15,23,42,.08)}
@media(max-width:700px){.mc .dk{grid-template-columns:1fr;padding:8px 12px}.mc .c4{grid-template-columns:1fr;padding:14px}.mc .c4 .info{border-right:0;padding:0}.mc .c4 svg{height:180px}}
"""


def updated(now):
    return f"최종 업데이트 : {now.year}년 {now.month}월 {now.day}일 {now.hour}시 {now.minute}분"


def section(us, kr, now):
    ends = sorted(x["s"].index[-1] for x in us if len(x["s"]))
    last = ends[len(ends) // 2] if ends else None   # 지표 대부분의 마지막 날 (가운데 값) — 이보다 4일 넘게 늦은 자료만 날짜를 적음
    body = (f"<style>{CSS}</style><div class=mc>"
            f"<h4 class=en>1. 미국 시장</h4>{table(us, last, 'us')}"
            + f"<h4 class=en>2. 한국 시장</h4>{table(kr, last, 'kr')}"
            + "<div class='ts-note'>신호등: 빨강 = 기준에 닿음, 초록 = 닿지 않음, 회색 = 기준 정하는 중 또는 자료 없음. "
              "외국인·기관·연기금은 어제보다 순매수가 줄면 빨강, 개인은 어제보다 순매수가 늘면 빨강입니다. "
              "줄을 누르면 그 아래에 그래프가 열리고, 한 번 더 누르면 닫힙니다. 그래프는 3년, 붉은 띠 = 기준에 닿았던 날, 회색 실선 = 기준. CTA는 +3σ 위 초록, −3σ 아래 분홍, 옅은 선 = 지수.</div></div>")
    X = {x["n"]: x["s"] for x in kr + us}
    one = lambda name, k, f: [(name, f.format(X[k].iloc[-1]).replace("-", "−"), X[k].index[-1]) if len(X[k]) else (name, "—", None)]   # noqa: E731
    top = {"m": one("CTA", "CTA", "{:+.1f}σ"), "f": one("외국인 순매수, 코스피", "외국인 순매수", "{:+,.0f}억")}   # 첫 화면 수치 (마켓·수급)
    return P.section(1, "Market Center", body, sub=updated(now)), top


def rows_today(us, kr):
    """everydaydata 하루 파일: 지표마다 마지막 날 값·켜짐"""
    rows = []
    for grp, xs in (("US", us), ("KR", kr)):
        for i, x in enumerate(xs, 1):
            if x["s"].empty:
                continue
            d, v, st, key = x["s"].index[-1], float(x["s"].iloc[-1]), state(x), f"{grp}{i:02d}"
            rows.append((key, x["n"], key, d, "값", v))
            if st is not None:
                rows.append((key, x["n"], key, d, "켜짐", float(st)))
    out = pd.DataFrame(rows, columns=COLS)
    out["날짜"] = pd.to_datetime(out["날짜"]).dt.strftime("%Y-%m-%d")
    return out


def run(ctx):
    us, kr = build(ctx["L"], ctx["Cl"])
    out = rows_today(us, kr)
    day_ = out["날짜"].max()
    buf = io.BytesIO()
    out.to_parquet(buf, index=False, compression="zstd")
    nm_ = f"MarketCenter_daily_{day_.replace('-', '')}.parquet"
    if put_bytes(f"{OUT}/{nm_}", buf.getvalue()):
        print(f"[저장] everydaydata/{nm_} {len(out)}줄", flush=True)
    print(f"[마켓] 미국 켜짐 {sum(1 for x in us if state(x))} · 한국 켜짐 {sum(1 for x in kr if state(x))}", flush=True)
    sec, top = section(us, kr, NOW)
    return {"key": "1", "section": sec, "top": top, "pages": {"no": 1, "name": "Market Center", "url": "", "pages": []}}
