"""회의 원고(의장 11/30 "회의 예약도 코딩으로"): 드라이브 자료 → 다섯 센터의 주요 결과를 글로 출력.

- 계산은 모두 analysis/ 코드(스트림릿과 같은 코드)로만. AI가 고르거나 해석하지 않는다.
- 숫자는 %가 아니라 '바닥권 기준 몇 개'(의장 11/30). 종목 추천 문장 없음, 값만.
- 실행: 워크플로 meeting.yml (아침 10시 화~토, 밤 10시 월~금, 손으로도). 결과는 실행 기록(로그)에 남고,
  회의 창(스튜디오 톰앤수 회의)은 그 출력을 그대로 옮겨 올린다.

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/meeting.py [--when 아침|저녁]
"""
import argparse
import os
import sys

import pandas as pd

A = os.path.dirname(os.path.abspath(__file__))
for d in ("", "market_index", "value", "chart", "quant", "flow", os.path.join("flow", "kr"), os.path.join("flow", "us")):
    sys.path.insert(0, os.path.join(A, d))
import chart as CHART  # noqa: E402
import drive as DR  # noqa: E402
import flow_kr as FLOW_KR  # noqa: E402
import flow_us as FLOW_US  # noqa: E402
import quant as QUANT  # noqa: E402
import value as VALUE  # noqa: E402
import vote as VOTE  # noqa: E402
from watchlist import KR, US  # noqa: E402

LINK = "https://colloquium-tom.streamlit.app"
NAME = dict(US + KR)
STALE_DAYS = 4   # 마지막 값이 이 날수(달력)보다 오래되면 '자료 멈춤'으로 알림


def opt(f):
    try:
        return f()
    except Exception as e:  # 한 센터가 실패해도 나머지는 발표
        print(f"[계산 실패] {e}", file=sys.stderr)
        return None


def sg(v, d=1):
    return f"{v:+.{d}f}".replace("-", "−")


def names(s, fmt=lambda v: sg(v)):
    return ", ".join(f"{NAME.get(t, t)} {fmt(v)}" for t, v in s.items())


def market(m, P, V, F):
    E = opt(lambda: DR.long("가격10년_ETF좌수일별", dtype={"코드": str}))
    us, kr = VOTE.table(m, P, V, E), VOTE.table_kr(m, P, F, V)
    rn = {no: nm for no, nm, _ in VOTE.RULES}
    out = ["**1. 마켓센터 (미스터 마켓): 바닥 가능성**", "", "| 시장 | 날짜 | 바닥권 기준 | 전 거래일 | 켜진 기준 |", "|---|---|---|---|---|"]
    for nm, t in (("미국", us), ("한국", kr)):
        t = t.dropna(subset=["켜진 수"])
        z, p = t.iloc[-1], t.iloc[-2]
        on = [c for c in t.columns if c.startswith("MI") and z[c] == 1]
        out.append(f"| {nm} | {t.index[-1]:%m-%d} | {int(z['켜진 수'])}개 / {int(z['자료 수'])}개 | {int(p['켜진 수'])}개 | "
                   + ", ".join(f"{c} {rn.get(c, '')}" for c in on) + " |")
    g = VOTE.values(m, P, V).get("MI12", pd.Series(dtype=float)).dropna()
    if len(g) and g.iloc[-1] >= 130:
        out.append(f"- 경고: 코스피 50일 이격도 {g.iloc[-1]:.1f}, 130 도착")
    return out


def valuation(P):
    r = VALUE.rel(P, [t for t, _ in US])["V12 3달"].dropna().drop(["QQQM", "SPYM"], errors="ignore").sort_values()
    k = VALUE.rel_kr(P, [t for t, _ in KR])["V12 3달"].dropna().sort_values()
    return ["**2. 밸류센터 (미스 밸류): 상대 강도 V12(3달, %포인트, 미국 = 나스닥100 지수 · 한국 = 코스피 대비)**",
            f"- 미국 약함: {names(r.head(3))}", f"- 한국 약함: {names(k.head(3))}",
            f"- 미국 강함: {names(r.tail(3).iloc[::-1])}", f"- 한국 강함: {names(k.tail(3).iloc[::-1])}"]


def charts(P, H, L, V):
    C = CHART.table(P, H, L, V, [c for c in P.columns if not c.startswith("^")], DR.layers())
    u, k = C.reindex([t for t, _ in US]), C.reindex([t for t, _ in KR])
    both = C.reindex([t for t, _ in US + KR])
    return ["**3. 차트센터 (미스 차트)**",
            f"- 5개월선 위: 미국 {int((u['C06'] > 0).sum())}개 / {int(u['C06'].notna().sum())}개, "
            f"한국 {int((k['C06'] > 0).sum())}개 / {int(k['C06'].notna().sum())}개",
            f"- 52주 고가에 가장 가까움(%): {names(both['C07'].dropna().sort_values().tail(3).iloc[::-1])}",
            f"- 5개월선 아래 가장 깊음(%): {names(both['C06'].dropna().sort_values().head(3))}"]


def flows(P, V):
    E = opt(lambda: DR.long("가격10년_ETF좌수일별", dtype={"코드": str}))
    F = DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str})
    out = ["**4. 수급분석센터**"]
    k = FLOW_KR.table(F, P, V, E, [t for t, _ in KR])
    f = k["FLOW01"].dropna().sort_values()
    d = pd.to_datetime(F["날짜"].astype(str)).max()
    out += [f"- 한국 외국인 20일 순매수(거래대금 대비 %, {d:%m-%d}까지): 순매수 {int((f > 0).sum())}개 / {len(f)}개",
            f"  - 사는 쪽: {names(f.tail(2).iloc[::-1])}", f"  - 파는 쪽: {names(f.head(2))}"]
    u = opt(lambda: FLOW_US.table(DR.long("가격10년_공매도"), V, E, [t for t, _ in US]))
    if u is not None and "FLOW01" in u:
        c = u["FLOW01"].dropna().sort_values().tail(3).iloc[::-1]
        out.append(f"- 미국 공매도 커버일수 큰 종목: {names(c, lambda v: f'{v:.1f}일')}")
    return out


def quant(P):
    T = QUANT.q01(P["^GSPC"])
    z, p = T.iloc[-1], T.iloc[-2]
    return ["**5. 퀀트센터 (뚜지): Q01 S&P 500 주봉 이동평균 묶음**",
            f"- 이번 주({T.index[-1]:%m-%d}): {int(z['단계'])}. {z['단계 이름']} · S&P 500 {z['S&P 500']:,.1f} · "
            f"가장 위 선 대비 {sg(z['가장 위 선 대비%'])}% · 오르는 선 {int(z['오르는 선'])}/6",
            f"- 지난주({T.index[-2]:%m-%d}): {int(p['단계'])}. {p['단계 이름']}"] + q02_lines(P)


def q02_lines(P):
    try:
        Q = QUANT.q02(P, DR.wide("가격10년_저가"))
    except Exception:  # noqa: BLE001
        return ["- Q02 RSI 강세 다이버전스: 자료 없음"]
    if Q.empty:
        return ["- Q02 RSI 강세 다이버전스 (최근 5거래일): 없음"]
    return ["- Q02 RSI 강세 다이버전스 (최근 5거래일): " +
            " · ".join(f"{NAME.get(r['종목'], r['종목'])}({r['켜진 날']:%m-%d})" for _, r in Q.iterrows())]


def stale(m, P, F):
    now = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None).normalize()
    cols = {"공포탐욕": "공포와 탐욕", "VIX": "VIX", "VIX3M": "VIX3M", "BAMLH0A0HYM2": "하이일드", "DGS10": "10년 금리",
            "IORB": "기준금리", "MOVE": "MOVE", "OVX": "원유 변동성", "CPCE": "풋콜", "SPX": "S&P 500"}
    late = []
    for c, nm in cols.items():
        if c in m and m[c].dropna().size and (now - m[c].dropna().index[-1]).days > STALE_DAYS:
            late.append(f"{nm} {m[c].dropna().index[-1]:%m-%d}")
    for t, nm in (("^KS11", "코스피"), ("^GSPC", "S&P 500 종가")):
        if t in P and (now - P[t].dropna().index[-1]).days > STALE_DAYS:
            late.append(f"{nm} {P[t].dropna().index[-1]:%m-%d}")
    if F is not None:
        d = pd.to_datetime(F["날짜"].astype(str)).max()
        if (now - d).days > STALE_DAYS:
            late.append(f"국내수급 {d:%m-%d}")
    return ["**자료 점검**", "- 멈춘 자료: " + ", ".join(late)] if late else ["**자료 점검**", "- 멈춘 자료 없음"]


def fresh(when, m, P, F):
    """새 자료 확인(의장 12/1 10:52 "새 자료 없이는 자료 만들지 않도록, 모든 게 다 비어 있어야 함").
    아침 = 지난밤 미국 장(한국 날짜 하루 전, 토요일 아침이면 금요일)의 S&P 500 종가가 시장지표·종가 파일 모두에 있어야 함.
    저녁 = 오늘 한국 장의 코스피 종가와 국내수급이 있어야 함.
    → (새 자료 있음?, 빠진 것 목록)"""
    today = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None).normalize()
    last = lambda s: s.dropna().index[-1].normalize() if s is not None and s.dropna().size else None  # noqa: E731
    if when == "아침":
        want = today - pd.Timedelta(days=1)
        checks = [("S&P 500(시장지표)", last(m.get("SPX"))), ("S&P 500 종가", last(P.get("^GSPC")))]
    else:
        want = today
        fd = pd.to_datetime(F["날짜"].astype(str)).max().normalize() if F is not None else None
        checks = [("코스피 종가", last(P.get("^KS11"))), ("국내수급", fd)]
    miss = [f"{nm} 마지막 {d:%m-%d}" if d is not None else f"{nm} 없음" for nm, d in checks if d is None or d < want]
    return not miss, want, miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--when", default="")
    a = ap.parse_args()
    m, P = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가")
    H, L, V = DR.wide("가격10년_고가"), DR.wide("가격10년_저가"), DR.wide("가격10년_거래량")
    F = opt(lambda: DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str}))
    now = pd.Timestamp.now(tz="Asia/Seoul")
    when = a.when or ("아침" if now.hour < 15 else "저녁")
    ok, want, miss = fresh(when, m, P, F)
    if not ok:   # 새 자료가 없으면 원고를 만들지 않음: 센터 칸을 모두 비움
        print("\n\n".join([
            f"**{when} 회의: 새 자료가 들어오지 않아 원고를 만들지 않았습니다 ({now:%m월 %d일})**\n"
            f"- 기다리는 자료 날짜: {want:%m-%d}\n- " + "\n- ".join(miss)]
            + [f"**{t}**\n(비어 있음: 새 자료 없음)" for t in
               ("1. 마켓센터 (미스터 마켓)", "2. 밸류센터 (미스 밸류)", "3. 차트센터 (미스 차트)", "4. 수급분석센터", "5. 퀀트센터 (뚜지)")]))
        return
    parts = [[f"**{when} 회의가 준비되었습니다 ({now:%m월 %d일})**", f"스트림릿: {LINK}"]]
    for f in (lambda: market(m, P, V, F), lambda: valuation(P), lambda: charts(P, H, L, V),
              lambda: flows(P, V), lambda: quant(P), lambda: stale(m, P, F)):
        r = opt(f)
        parts.append(r if r else ["(이 센터 계산 실패: 실행 기록 확인)"])
    print("\n\n".join("\n".join(p) for p in parts))


if __name__ == "__main__":
    main()
