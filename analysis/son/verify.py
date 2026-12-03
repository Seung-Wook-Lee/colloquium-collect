"""검증 = 사건 연구(Event Study) — 표준 그대로 옮김.
표준: MacKinlay, A. C. (1997) "Event Studies in Economics and Finance", Journal of Economic Literature 35(1):13-39.
 - 시장 모형: 종목 수익률 = α + β × 시장 수익률 + 오차. 추정 기간 250거래일, 사건 기간과 20거래일 띄움
   (MacKinlay 본문 예시: 추정 [-270, -21], 사건 [-20, +20]의 앞쪽을 우리 기준일에 맞춤).
 - 비정상 수익(AR) = 실제 − (α + β × 시장), 누적 비정상 수익(CAR) = AR 합, 분산 = 기간 길이 × 추정 오차 분산,
   검정 통계량 = CAR ÷ 표준편차 (MacKinlay 식 (13)~(15)의 큰 표본형). 공개 패키지 eventstudy(파이썬, MacKinlay 기반)와 같은 계산.
 - 맞음 기준: '오름' → CAR > 0, '내림' → CAR < 0, '관련만' → 5% 유의수준에서 CAR가 0과 다름(양쪽 검정).
 - 기준일 = 뉴스 직전 마지막 종가 날. 카드에 '기준일'이 있으면 그 날, 없으면 한국 뉴스는 전 거래일, 미국은 하루 더 앞.
 - 기간(거래일): 1·5·20·60·130(프로젝트 지침 4·12·26주 포함) + 250(1년, 대표님 예상 기간이 1년일 때).
 - 비교 지수: 미국 S&P500(^GSPC), 한국 코스피(^KS11), 코스닥 종목은 코스닥(^KQ11).
"""
import math

import numpy as np
import pandas as pd

import prices as P

WINDOWS = [1, 5, 20, 60, 130, 250]
WIN_NAME = {1: "1일", 5: "5일", 20: "20일(4주)", 60: "60일(12주)", 130: "130일(26주)", 250: "250일(1년)"}
EST, GAP = 250, 20   # 추정 기간, 띄움


def _p_two_sided(tstat, df):
    try:
        from scipy.stats import t
        return float(2 * (1 - t.cdf(abs(tstat), df)))
    except ImportError:   # 자유도 249에서 t분포와 정규분포 차이는 소수 셋째 자리 아래
        return float(math.erfc(abs(tstat) / math.sqrt(2)))


def base_index(s, news_date, us, base_date=None):
    """뉴스 전 마지막 종가의 위치."""
    if base_date:
        idx = s.index[s.index <= pd.Timestamp(base_date)]
        return len(idx) - 1 if len(idx) else None
    d = pd.Timestamp(news_date)
    cut = d - pd.Timedelta(days=1) if us else d
    idx = s.index[s.index < cut]
    return len(idx) - 1 if len(idx) else None


def market_model(r, rm):
    """최소제곱 α, β와 오차 분산(MacKinlay 식 (7)~(9))."""
    x, y = np.asarray(rm), np.asarray(r)
    beta = np.cov(x, y, ddof=1)[0, 1] / np.var(x, ddof=1)
    alpha = y.mean() - beta * x.mean()
    resid = y - alpha - beta * x
    var = (resid ** 2).sum() / (len(y) - 2)
    return alpha, beta, var


def event(px, ticker, news_date, direction="관련", windows=WINDOWS, base_date=None):
    """한 종목 한 뉴스의 기간별 결과 표."""
    b = P.bench(ticker)
    if ticker not in px or b not in px:
        return pd.DataFrame()
    both = px[[ticker, b]].dropna()
    ret = both.pct_change()
    i0 = base_index(both, news_date, us=(b == "^GSPC"), base_date=base_date)
    if i0 is None or i0 - GAP - EST < 1:
        return pd.DataFrame()
    est = ret.iloc[i0 - GAP - EST:i0 - GAP]
    a, be, var = market_model(est[ticker], est[b])
    rows = []
    for h in windows:
        if i0 + h >= len(both):
            rows.append({"종목": ticker, "기간": WIN_NAME[h], "거래일": h, "상태": "대기"})
            continue
        w = ret.iloc[i0 + 1:i0 + h + 1]
        ar = w[ticker] - (a + be * w[b])
        car = float(ar.sum())
        tstat = car / math.sqrt(h * var)
        p = _p_two_sided(tstat, EST - 2)
        raw = both.iloc[i0 + h] / both.iloc[i0] - 1
        if direction == "오름":
            hit = car > 0
        elif direction == "내림":
            hit = car < 0
        else:
            hit = p < 0.05
        rows.append({"종목": ticker, "기간": WIN_NAME[h], "거래일": h, "상태": "끝",
                     "기준일": both.index[i0].date(), "끝날": both.index[i0 + h].date(),
                     "종목수익률": raw[ticker], "지수수익률": raw[b], "베타": be,
                     "초과수익": car, "t": tstat, "p": p, "맞음": bool(hit)})
    return pd.DataFrame(rows)


def card(px, c, who="대표님"):
    """카드 한 장(관련 종목 여러 개)의 결과. who='손기자님'이면 손기자님 자기 예상을 채점."""
    rel, dr = ("관련", "방향") if who == "대표님" else ("손기자님관련", "손기자님방향")
    tick = [t.strip() for t in c.get(rel, "").split(",") if t.strip()]
    out = [event(px, P.resolve(t, px.columns) or t, c["날짜"], c.get(dr, "관련") or "관련",
                 base_date=c.get("기준일") or None) for t in tick]
    out = [o for o in out if len(o)]
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def fmt(df):
    if df.empty:
        return "  (가격 자료에 없는 종목이라 계산하지 못함)"
    lines = []
    nm = P.names()
    for t, g in df.groupby("종목", sort=False):
        lines.append(f"  {nm.get(t, t)} ({t}, 비교 {nm.get(P.bench(t), P.bench(t))})")
        for _, r in g.iterrows():
            if r["상태"] == "대기":
                lines.append(f"    {r['기간']:<10} 대기(아직 기간이 안 참)")
            else:
                ok = "맞음" if r["맞음"] else "틀림"
                star = "유의(5%)" if r["p"] < 0.05 else "유의하지 않음"
                lines.append(f"    {r['기간']:<10} 종목 {r['종목수익률']:+.1%} / 지수 {r['지수수익률']:+.1%} → 비정상 누적 {r['초과수익']:+.1%}"
                             f" (t {r['t']:+.2f}, {star})  {ok}")
    return "\n".join(lines)


def verdict(df, main_days=20):
    """대표 판정: 20거래일(4주) 기준, 종목 여럿이면 과반이 아니라 '몇 개 / 몇 개'로 적는다."""
    d = df[(df["거래일"] == main_days) & (df["상태"] == "끝")]
    if d.empty:
        return None
    return f"{int(d['맞음'].sum())}개 맞음 / {len(d)}개 (20거래일, 비정상 누적 수익 중앙값 {d['초과수익'].median():+.1%})"


def targets(px, c):
    """가격 목표 'NVDA 250 @2027-12-03' → 날짜가 지났으면 그날(또는 직전) 종가와 비교."""
    out = []
    for part in [p.strip() for p in c.get("가격목표", "").split(";") if p.strip()]:
        m = __import__("re").match(r"(\S+)\s+([\d.,]+)\s*@(\d{4}-\d{2}-\d{2})", part)
        if not m:
            continue
        t, goal, day = P.resolve(m.group(1), px.columns) or m.group(1), float(m.group(2).replace(",", "")), m.group(3)
        if t not in px or pd.Timestamp(day) > px[t].dropna().index[-1]:
            out.append(f"  {part}: 대기(날짜 전)")
            continue
        s = px[t].dropna()
        v = s[s.index <= pd.Timestamp(day)].iloc[-1]
        out.append(f"  {part}: 그날 종가 {v:,.2f} → {'도달' if v >= goal else '미달'}")
    return "\n".join(out)
