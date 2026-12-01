"""종목 하나 돌리기 (의장 11/30 15:22 "니가 평가하는 게 아니라 돌려야지. 코딩으로.")

종목 이름이나 코드를 넣으면 드라이브 자료로 밸류·차트·수급 센터 코드를 그대로 돌려 값과 기준을 표로 낸다.
AI가 고르거나 해석하지 않는다. 기준 글은 각 센터 RULES 그대로.
- 미국 종목: 밸류 V01~V13, 차트 C01~C12, 미국 수급 FLOW01~05
- 한국 종목: 밸류 V01~V11, 차트 C01~C12, 한국 수급 FLOW01~07 (11/29 의장: 한국은 상대 강도·퀀트 안 함)
- 유니버스(드라이브 가격10년_유니버스) 밖이면 "유니버스에 없음"만 낸다.

실행: DRIVE_URL=… DRIVE_TOKEN=… python analysis/stock.py 삼성중공업  (또는 010140, 010140.KS, NVDA)
"""
import os
import sys

import pandas as pd

A = os.path.dirname(os.path.abspath(__file__))
for d in ("", "value", "chart", os.path.join("flow", "kr"), os.path.join("flow", "us")):
    sys.path.insert(0, os.path.join(A, d))
import chart as CHART  # noqa: E402
import drive as DR  # noqa: E402
import flow_kr as FLOW_KR  # noqa: E402
import flow_us as FLOW_US  # noqa: E402
import value as VALUE  # noqa: E402


def find(q):
    """이름·코드 → (티커, 유니버스 줄)"""
    u = DR.long("가격10년_유니버스", dtype=str)
    key = u["yfinance 티커"].fillna(u["코드"])
    q0 = q.strip().upper()
    hit = u[(key.str.upper() == q0) | (u["코드"].str.upper() == q0) | (u["정식 종목명"] == q.strip())
            | (u["원본 표기"].str.upper() == q0)]
    if hit.empty:
        hit = u[u["정식 종목명"].str.contains(q.strip(), na=False, regex=False)]
    if hit.empty:
        return None, None
    r = hit.iloc[0]
    return (r["yfinance 티커"] if pd.notna(r["yfinance 티커"]) else r["코드"]), r


def fmt(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "자료 없음"
    if isinstance(v, (int, float)):
        return f"{v:,.2f}".replace("-", "−")
    return str(v)


def block(title, rules, row, rule_col="기준"):
    out = [f"**{title}**", "", f"| 번호 | 이름 | 값 | {rule_col} | 출처 |", "|---|---|---|---|---|"]
    for no, nm, rule, src in rules:
        v = row.get(no) if row is not None else None
        why = row.get(f"{no} 빈칸 이유") if row is not None else None
        out.append(f"| {no} | {nm} | {why if why and (v is None or v != v) else fmt(v)} | {rule} | {src} |")
    return out


def main(q):
    t, r = find(q)
    if t is None:
        print(f"'{q}': 유니버스에 없음")
        return
    kr = t.endswith((".KS", ".KQ"))
    P = DR.wide("가격10년_종가")
    c = P[t].dropna() if t in P else pd.Series(dtype=float)
    out = [f"**{r['정식 종목명']} ({t})** · {r['번호']} {r['층 이름']} · 마지막 종가 {c.index[-1]:%Y-%m-%d} {c.iloc[-1]:,.2f}"
           if len(c) else f"**{r['정식 종목명']} ({t})** · 가격 자료 없음", ""]
    # 밸류
    try:
        try:
            DIV = DR.long("가격10년_배당")
        except Exception:  # noqa: BLE001
            DIV = None
        V = VALUE.table(DR.long("가격10년_SEC재무"), DR.long("가격10년_DART재무"), P, [t], DIV)
        row = V.loc[t].to_dict() if t in V.index else None
        rules = [x for x in VALUE.RULES if x[0] not in ("V12", "V13")]
        out += block("2. 밸류센터 (미스 밸류)", rules, row, "계산") + [""]
        if not kr:
            R = VALUE.rel(P, [t])
            out += ["| 상대 강도 | 3달 | 6달 | 12달 |", "|---|---|---|---|"]
            for no in ("V12", "V13"):
                out.append(f"| {no} ({VALUE.REL[no]} 대비, %포인트) | " + " | ".join(fmt(R.loc[t].get(f'{no} {k}')) for k in ("3달", "6달", "12달")) + " |")
            out.append("")
    except Exception as e:
        out += [f"(밸류 계산 실패: {e})", ""]
    # 차트
    try:
        H, L, Vol = DR.wide("가격10년_고가"), DR.wide("가격10년_저가"), DR.wide("가격10년_거래량")
        C = CHART.table(P, H, L, Vol, [x for x in P.columns if not x.startswith("^")], DR.layers())
        row = C.loc[t].to_dict()
        out += block("3. 차트센터 (미스 차트)", CHART.RULES, row)
        out += [f"(C12: 같은 층 {int(row.get('C12 수', 0))}종목 중 순위)", ""]
    except Exception as e:
        out += [f"(차트 계산 실패: {e})", ""]
    # 수급
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
        if kr:
            F = FLOW_KR.table(DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str}), P,
                              DR.wide("가격10년_거래량"), E, [t])
            out += block("4. 수급분석센터 (한국)", FLOW_KR.RULES, F.loc[t].to_dict() if t in F.index else None, "계산")
        else:
            try:
                I13 = DR.long("가격10년_13F", dtype={"cusip": str})
            except Exception:  # noqa: BLE001
                I13 = None
            F = FLOW_US.table(DR.long("가격10년_공매도"), DR.wide("가격10년_거래량"), E, [t], I13)
            out += block("4. 수급분석센터 (미국)", FLOW_US.RULES, F.loc[t].to_dict() if t in F.index else None, "계산")
    except Exception as e:
        out += [f"(수급 계산 실패: {e})"]
    print("\n".join(out))


if __name__ == "__main__":
    main(" ".join(sys.argv[1:]) or "삼성중공업")
