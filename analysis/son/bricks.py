"""기술적 분석 = 레드브릭스 차트 C01~C13(analysis/chart/chart.py)을 관련 종목에 그대로 돌린 값. AI는 손대지 않는다."""
import os
import sys

import pandas as pd

import prices as P

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from chart import chart as CH  # noqa: E402

NAME = {r[0]: r[1] for r in CH.RULES}
WORD = {1: "강함", -1: "약함", 0: "보통"}


def _ohlv(csv_path):
    """운영은 드라이브 고가·저가·거래량도 읽음. 견본 csv(종가만)면 빈 표 → 스토캐스틱·거래량 누적은 빈칸."""
    if csv_path:
        return {}, {}, {}
    import drive as DR
    return tuple(DR.wide(f"가격10년_{k}") for k in ("고가", "저가", "거래량"))


def section(c, csv_path=None, asof=None):
    px = P.load(csv_path)
    if asof:
        px = px[px.index <= pd.Timestamp(asof)]
    tick = [P.resolve(t.strip(), px.columns) or t.strip()
            for t in c.get("관련", "").split(",") if t.strip()]
    tick = list(dict.fromkeys(t for t in tick if t in px))
    if not tick:
        return "  (관련 종목이 가격 자료에 없음)"
    H, L, Vo = _ohlv(csv_path)
    T = CH.table(px, H if len(H) else {}, L if len(L) else {}, Vo if len(Vo) else {}, tick)
    nm = P.names()
    lines = []
    for t, r in T.iterrows():
        lines.append(f"  {nm.get(t, t)} ({t}) {pd.Timestamp(r['날짜']).date()} 종가 {r['종가']:,.2f}")
        for no in [k for k, *_ in CH.RULES if k != "C12"]:
            v = r.get(no)
            if v is None or v != v:
                continue
            st = CH.state(no, v)
            lines.append(f"    {no} {NAME[no]}: {v:,.2f}" + (f" ({WORD[int(st)]})" if st == st else ""))
    return "\n".join(lines)


# ---------------- 그날 자료(대표님 12/3 12:35 "오늘의 주요 데이터를 기록에 남기는 것도 중요") ----------------
# 드라이브 10년치 표에 이미 모으는 값만 읽음(새로 받지 않음). 없는 칸은 건너뜀.
MARKET = [("S&P500", "SPX"), ("나스닥100", "NDX"), ("VIX", "VIX"), ("미국 10년 금리", "DGS10"), ("미국 2년 금리", "DGS2"),
          ("하이일드 스프레드", "BAMLH0A0HYM2"), ("공포와 탐욕(CNN)", "공포탐욕"), ("WTI 유가", "DCOILWTI")]
PRICE = [("코스피", "^KS11"), ("원달러", "KRW=X"), ("금", "GC=F")]


def _last(s, asof):
    s = s.dropna()
    if asof is not None:
        s = s[s.index <= pd.Timestamp(asof)]
    return (s.iloc[-1], s.index[-1]) if len(s) else (None, None)


def day_data(c, csv_path=None, asof=None):
    """[(항목, 값, 값 날짜)] — 관련 종목 종가 + 시장 값(기준일 또는 그 전 마지막 값)."""
    px = P.load(csv_path)
    m = pd.DataFrame()
    if not csv_path:
        import drive as DR
        m = DR.wide("가격10년_시장지표")
    nm = P.names()
    rows = []
    tick = [P.resolve(t.strip(), px.columns) or t.strip() for t in c.get("관련", "").split(",") if t.strip()]
    for t in dict.fromkeys(tick):
        if t in px:
            v, d = _last(px[t], asof)
            if v is not None:
                rows.append((f"{nm.get(t, t)} 종가", round(float(v), 2), d))
    for name, col in MARKET:
        if col in m:
            v, d = _last(pd.to_numeric(m[col], errors="coerce"), asof)
            if v is not None:
                rows.append((name, round(float(v), 2), d))
    for name, col in PRICE:
        if col in px:
            v, d = _last(px[col], asof)
            if v is not None:
                rows.append((name, round(float(v), 2), d))
    return rows


def record_day(c, csv_path=None, asof=None):
    """카드 [그날 자료] 칸 + 상자 그날자료.csv(카드, 기준일, 항목, 값, 값날짜)에 남김. 같은 카드·항목은 덮어씀."""
    import csv
    import store as S
    rows = day_data(c, csv_path, asof)
    if not rows:
        return False
    c.set_section("그날 자료", "\n".join(f"  {k}: {v:,} ({pd.Timestamp(d).date()})" for k, v, d in rows))
    fp = S.path("그날자료.csv")
    old = []
    if os.path.exists(fp):
        old = [r for r in csv.DictReader(open(fp, encoding="utf-8-sig")) if r["카드"] != c.id]
    cols = ["카드", "기준일", "항목", "값", "값날짜"]
    with open(fp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(old)
        w.writerows({"카드": c.id, "기준일": c.get("기준일", ""), "항목": k, "값": v, "값날짜": str(pd.Timestamp(d).date())}
                    for k, v, d in rows)
    return True


def backfill(csv_path=None):
    """자동화(드라이브 열쇠 있음): 이 방에서 못 채운 레드브릭스·그날 자료를 기준일 값으로 채움."""
    import store as S
    done = []
    for c in S.cards("뉴스") + S.cards("사례"):
        if not c.get("관련"):
            continue
        asof = c.get("기준일") or c.get("날짜") or None
        ch = c.section("레드브릭스 차트")
        changed = False
        if not ch or ch.lstrip().startswith("("):
            try:
                c.set_section("레드브릭스 차트", section(c, csv_path, asof))
                changed = True
            except Exception as e:  # noqa: BLE001
                print(f"[손기자님] {c.id} 레드브릭스 못 채움: {e}")
        if not c.section("그날 자료"):
            try:
                changed = record_day(c, csv_path, asof) or changed
            except Exception as e:  # noqa: BLE001
                print(f"[손기자님] {c.id} 그날 자료 못 채움: {e}")
        if changed:
            c.save()
            done.append(c.id)
    return done
