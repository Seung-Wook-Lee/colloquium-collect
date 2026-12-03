"""검증 = 사건 연구(Event Study).
표준: MacKinlay, A. C. (1997) "Event Studies in Economics and Finance", Journal of Economic Literature 35(1):13-39.
 - 초과 수익 = 종목 수익률 − 시장(비교 지수) 수익률  (MacKinlay의 '시장 조정 수익률' 모형, 가장 단순한 표준형)
 - 기준가 = 뉴스가 나오기 전 마지막 종가. 대표님 뉴스는 아침(한국 시간)에 오므로
     미국 종목: 한국 날짜 전날(미국 날짜)의 종가까지는 이미 알려진 값으로 보지 않고, 그 전 거래일 종가를 기준가로 둔다.
     → 카드에 '기준일'(뉴스 직전 장이 끝난 날)을 적으면 그 날 종가를 기준가로 씀(날짜만 있으면 보수적으로 하루 앞).
     한국 종목: 기사 날짜 전 거래일 종가.
 - 기간(거래일): 1·5·20(뉴스 효과, 사건 연구에서 흔히 쓰는 짧은 창) + 20·60·130(프로젝트 지침 4·12·26주).
 - 맞음 기준(대표님 허락 필요한 초안):
     방향 '오름' → 초과 수익 > 0 이면 맞음 / '내림' → < 0 이면 맞음
     방향 없이 '관련' → |초과 수익| 이 지난 1년 같은 길이 |초과 수익|의 중앙값보다 크면 '반응 있음'(맞음)
 - 종가로 계산. 기간이 아직 안 찼으면 '대기'.
"""
import pandas as pd

import prices as P

WINDOWS = [1, 5, 20, 60, 130, 250]   # 거래일 (250 = 1년, 대표님 예상 기간이 1년일 때)
WIN_NAME = {1: "1일", 5: "5일", 20: "20일(4주)", 60: "60일(12주)", 130: "130일(26주)", 250: "250일(1년)"}


def base_index(s, news_date, us, base_date=None):
    """뉴스 전 마지막 종가의 위치."""
    if base_date:
        idx = s.index[s.index <= pd.Timestamp(base_date)]
        return len(idx) - 1 if len(idx) else None
    d = pd.Timestamp(news_date)
    cut = d - pd.Timedelta(days=1) if us else d
    idx = s.index[s.index < cut]
    return len(idx) - 1 if len(idx) else None


def event(px, ticker, news_date, direction="관련", windows=WINDOWS, base_date=None):
    """한 종목 한 뉴스의 기간별 결과 표."""
    b = P.bench(ticker)
    if ticker not in px or b not in px:
        return pd.DataFrame()
    both = px[[ticker, b]].dropna()
    i0 = base_index(both, news_date, us=(b == "^GSPC"), base_date=base_date)
    if i0 is None:
        return pd.DataFrame()
    rows = []
    for h in windows:
        if i0 + h >= len(both):
            rows.append({"종목": ticker, "기간": WIN_NAME[h], "거래일": h, "상태": "대기"})
            continue
        r = both.iloc[i0 + h] / both.iloc[i0] - 1
        ar = r[ticker] - r[b]
        # 지난 1년(250거래일) 같은 길이 |초과 수익|의 중앙값 — '평소 크기'
        past = both.iloc[max(0, i0 - 250):i0 + 1]
        pr = past.pct_change(h).dropna()
        usual = (pr[ticker] - pr[b]).abs().median() if len(pr) > 20 else float("nan")
        if direction == "오름":
            hit = ar > 0
        elif direction == "내림":
            hit = ar < 0
        else:
            hit = abs(ar) > usual
        rows.append({"종목": ticker, "기간": WIN_NAME[h], "거래일": h, "상태": "끝",
                     "기준일": both.index[i0].date(), "끝날": both.index[i0 + h].date(),
                     "종목수익률": r[ticker], "지수수익률": r[b], "초과수익": ar, "평소크기": usual,
                     "맞음": bool(hit)})
    return pd.DataFrame(rows)


def card(px, c):
    """카드 한 장(관련 종목 여러 개)의 결과."""
    tick = [t.strip() for t in c.get("관련", "").split(",") if t.strip()]
    out = [event(px, P.resolve(t, px.columns) or t, c["날짜"], c.get("방향", "관련"),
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
                lines.append(f"    {r['기간']:<10} 종목 {r['종목수익률']:+.1%} / 지수 {r['지수수익률']:+.1%} → 초과 {r['초과수익']:+.1%}"
                             f"  (평소 {r['평소크기']:.1%})  {ok}")
    return "\n".join(lines)


def verdict(df, main_days=20):
    """대표 판정: 20거래일(4주) 기준, 종목 여럿이면 과반이 아니라 '몇 개 / 몇 개'로 적는다."""
    d = df[(df["거래일"] == main_days) & (df["상태"] == "끝")]
    if d.empty:
        return None
    return f"{int(d['맞음'].sum())}개 맞음 / {len(d)}개 (20거래일, 초과 수익 중앙값 {d['초과수익'].median():+.1%})"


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
