"""회의 원고(의장 11/30 "회의 예약도 코딩으로"): 드라이브 자료 → 다섯 센터의 주요 결과를 글로 출력.

- 계산은 모두 analysis/ 코드(스트림릿과 같은 코드)로만. AI가 고르거나 해석하지 않는다.
- 숫자는 %가 아니라 '바닥권 기준 몇 개'(의장 11/30). 종목 추천 문장 없음, 값만.
- 센터마다 짧은 발언(값)만 쓴다. 질문 줄은 없음(12/4 의장: 질문 준비 = 대표님 질문에 대한 대답 준비).
- 회의(10시·22시) 1시간 전까지: 홈페이지를 만드는 report.yml이 이 원고도 함께 만들어 홈페이지 첫 화면 맨 위에 올린다
  (analysis/site/build.py → script()). meeting.yml은 손으로 다시 볼 때만.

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

LINK = "https://seung-wook-lee.github.io/colloquium-collect/"
NAME = dict(US + KR)
STALE_DAYS = 4   # 마지막 값이 이 날수(달력)보다 오래되면 '자료 멈춤'으로 알림


def ask(q):
    """질문 줄은 쓰지 않음(12/4 의장: 준비는 '대표님 질문에 대한 대답 준비'를 뜻함, 내가 임의로 만든 질문은 근거 없음)"""
    return None


def opt(f):
    try:
        return f()
    except Exception as e:  # 한 센터가 실패해도 나머지는 발표
        print(f"[계산 실패] {e}", file=sys.stderr)
        return None


def sg(v, d=1):
    return f"{v:+.{d}f}".replace("-", "−")


def nm1(t):
    return NAME.get(t, t)


def names(s, fmt=lambda v: sg(v)):
    return ", ".join(f"{NAME.get(t, t)} {fmt(v)}" for t, v in s.items())


def market(m, P, V, F):
    E = opt(lambda: DR.long("가격10년_ETF좌수일별", dtype={"코드": str}))
    us, kr = VOTE.table(m, P, V, E), VOTE.table_kr(m, P, F, V)
    rn = {no: nm for no, nm, _ in VOTE.RULES}
    out = ["**1. 마켓센터: 바닥 가능성**", "", "| 시장 | 날짜 | 바닥권 기준 | 전 거래일 | 켜진 기준 |", "|---|---|---|---|---|"]
    qs = []
    for nm, t in (("미국", us), ("한국", kr)):
        t = t.dropna(subset=["켜진 수"])
        z, p = t.iloc[-1], t.iloc[-2]
        mi = [c for c in t.columns if c.startswith("MI")]
        on = [c for c in mi if z[c] == 1]
        out.append(f"| {nm} | {t.index[-1]:%m-%d} | {int(z['켜진 수'])}개 / {int(z['자료 수'])}개 | {int(p['켜진 수'])}개 | "
                   + ", ".join(f"{c} {rn.get(c, '')}" for c in on) + " |")
        new = [c for c in mi if z[c] == 1 and p[c] != 1]
        off = [c for c in mi if p[c] == 1 and z[c] != 1]
        if new or off:
            qs.append(f"{nm} " + " · ".join(x for x in (("새로 켜진 기준 " + ", ".join(new)) if new else "",
                                                        ("꺼진 기준 " + ", ".join(off)) if off else "") if x))
    out.append("")
    g = VOTE.values(m, P, V).get("MI12", pd.Series(dtype=float)).dropna()
    if len(g) and g.iloc[-1] >= 130:
        out.append(f"- 경고: 코스피 50일 이격도 {g.iloc[-1]:.1f}, 130 도착")
    out.append("- 바뀐 기준: " + "; ".join(qs) if qs else "- 바뀐 기준 없음")
    return out


def valuation(P):
    """3달과 1주 상대 강도를 나란히(12/4 의장 "코딩해서 2개를 비교, 석 달 전 떨어질 때 분위기만 나옴")."""
    U = VALUE.rel(P, [t for t, _ in US]).drop(["QQQM", "SPYM"], errors="ignore")
    K = VALUE.rel_kr(P, [t for t, _ in KR])
    out = ["**2. 밸류센터: 상대 강도 1주 · 3달 (%포인트, 미국 = 나스닥100 · 한국 = 코스피 대비)**", ""]
    for nm, T in (("미국", U), ("한국", K)):
        if "V12 1주" not in T or "V12 3달" not in T:
            continue
        T = T[["V12 1주", "V12 3달"]].dropna()
        out += [f"| {nm} 1주 강한 종목 | 1주 | 3달 |", "|---|---|---|"]
        out += [f"| {nm1(t)} | {sg(r['V12 1주'])} | {sg(r['V12 3달'])} |" for t, r in T.sort_values("V12 1주").tail(3).iloc[::-1].iterrows()]
        out += ["", f"| {nm} 1주 약한 종목 | 1주 | 3달 |", "|---|---|---|"]
        out += [f"| {nm1(t)} | {sg(r['V12 1주'])} | {sg(r['V12 3달'])} |" for t, r in T.sort_values("V12 1주").head(3).iterrows()]
        turn = T[(T["V12 3달"] < 0) & (T["V12 1주"] > 0)].sort_values("V12 1주", ascending=False)
        out += ["", f"- {nm} 3달 약했다가 1주 강해진 종목: " + (names(turn["V12 1주"].head(5)) if len(turn) else "없음"), ""]
    return out


def charts(P, H, L, V):
    C = CHART.table(P, H, L, V, [c for c in P.columns if not c.startswith("^")], DR.layers())
    u, k = C.reindex([t for t, _ in US]), C.reindex([t for t, _ in KR])
    both = C.reindex([t for t, _ in US + KR])
    return ["**3. 차트센터**",
            f"- 5개월선 위: 미국 {int((u['C06'] > 0).sum())}개 / {int(u['C06'].notna().sum())}개, "
            f"한국 {int((k['C06'] > 0).sum())}개 / {int(k['C06'].notna().sum())}개",
            f"- 52주 고가에 가장 가까움(%): {names(both['C07'].dropna().sort_values().tail(3).iloc[::-1])}",
            f"- 5개월선 아래 가장 깊음(%): {names(both['C06'].dropna().sort_values().head(3))}",
            ask(f"52주 고가에 가장 가까운 {nm1(both['C07'].dropna().idxmax())}와 5개월선 아래 가장 깊은 "
                f"{nm1(both['C06'].dropna().idxmin())}의 그래프를 보고드려도 되겠습니까?")]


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
    if len(f):
        out.append(ask(f"외국인이 가장 많이 산 {NAME.get(f.index[-1], f.index[-1])}와 가장 많이 판 "
                       f"{NAME.get(f.index[0], f.index[0])}의 수급 표를 보고드려도 되겠습니까?"))
    return out


def quant(P):
    """5. 퀀트센터: 22개 모델 판정(드라이브 2_quant/퀀트판정.csv, analysis/quant/run.py가 만듦). 모델끼리 합치지 않음."""
    T, V = QUANT.read(DR.call, "퀀트판정.csv"), QUANT.read(DR.call, "퀀트검증.csv")
    if T is None or T.empty:
        return ["**5. 퀀트센터: 22개 모델**", "- 오늘 판정 자료 없음"]
    w = T[T["종목"].isin(list(NAME))]
    c = w.groupby("종목")["판정"].agg(lambda x: f"매수 {(x == '매수').sum()} · 매도 {(x == '매도').sum()}")
    k = w.groupby("종목")["판정"].agg(lambda x: (x == "매수").sum() - (x == "매도").sum()).sort_values(ascending=False)
    ok = V[(V["통과"] == "통과") & (V.get("범위", "전체") == "전체")] if V is not None and len(V) else None
    out = [f"**5. 퀀트센터: 22개 모델 (구현 {len(QUANT.DONE)}개, 기준일 {T['기준일'].max()})**",
           "- 매수 판정이 많은 종목: " + " · ".join(f"{NAME.get(t, t)}({c[t]})" for t in k.index[:3]),
           "- 매도 판정이 많은 종목: " + " · ".join(f"{NAME.get(t, t)}({c[t]})" for t in k.index[::-1][:3]),
           "- 2019년 이후 검증 통과: " + (" · ".join(f"{r['모델']} {QUANT.NAME[r['모델']]}({r['시장']})" for _, r in ok.iterrows())
                                     if ok is not None and len(ok) else ("없음" if V is not None else "검증 전"))]
    if len(k):
        out.append(ask(f"{NAME.get(k.index[0], k.index[0])}의 모델별 판정과 근거를 보고드려도 되겠습니까?"))
    return out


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
    return (["**자료 점검**", "- 멈춘 자료: " + ", ".join(late), ask("멈춘 자료를 다시 받아도 되겠습니까?")] if late
            else ["**자료 점검**", "- 멈춘 자료 없음"])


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


def script(when=""):
    """회의 원고(마크다운 글) 하나를 만들어 돌려줌. 홈페이지(build.py)와 meeting.yml이 함께 씀."""
    m, P = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가")
    H, L, V = DR.wide("가격10년_고가"), DR.wide("가격10년_저가"), DR.wide("가격10년_거래량")
    F = opt(lambda: DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str}))
    now = pd.Timestamp.now(tz="Asia/Seoul")
    when = when or ("아침" if now.hour < 15 else "저녁")
    ok, want, miss = fresh(when, m, P, F)
    if not ok:   # 새 자료가 없으면 원고를 만들지 않음: 센터 칸을 모두 비움
        return "\n\n".join([
            f"**{when} 회의: 새 자료가 들어오지 않아 원고를 만들지 않았습니다 ({now:%m월 %d일})**\n"
            f"- 기다리는 자료 날짜: {want:%m-%d}\n- " + "\n- ".join(miss)]
            + [f"**{t}**\n(비어 있음: 새 자료 없음)" for t in
               ("1. 마켓센터", "2. 밸류센터", "3. 차트센터", "4. 수급분석센터", "5. 퀀트센터")])
    parts = [[f"**{when} 회의가 준비되었습니다 ({now:%m월 %d일} {now:%H:%M} 만듦)**", f"홈페이지: {LINK}"]]
    for f in (lambda: market(m, P, V, F), lambda: valuation(P), lambda: charts(P, H, L, V),
              lambda: flows(P, V), lambda: quant(P), lambda: stale(m, P, F)):
        r = opt(f)
        parts.append(r if r else ["(이 센터 계산 실패: 실행 기록 확인)"])
    return "\n\n".join("\n".join(x for x in p if x is not None) for p in parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--when", default="")
    print(script(ap.parse_args().when))


if __name__ == "__main__":
    main()
