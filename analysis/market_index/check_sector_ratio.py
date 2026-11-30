"""시험(의장 11/30 16:34 "돌려봐"): 섹터·투자 방식 ETF 비율이 지난 10년 S&P 500 바닥 구간을 잡는가.

바닥 구간 = check_reverse2.zones(S&P 500 종가, 2016-11-21~): 지그재그 5% 저점마다 고점~저점 폭의 아래쪽 0.1.
비율마다 '겁먹은 쪽' 값 x를 만들고(클수록 위험 회피), 일반 기술적 분석 규칙 세 개로 켜짐을 본다.
  가. 52주 최고: x가 지난 252거래일 최고값 (52주 신고가·신저가, 표준 규칙)
  나. 2 표준편차: x가 지난 252거래일 평균 + 2 표준편차 이상 (볼린저 밴드 2σ와 같은 관례)
  다. 되돌림: 지난 60거래일 안에 52주 최고를 찍은 뒤 x가 50일 이동평균 아래로 내려옴 (이동평균 교차, 표준 규칙)
맞음 = 바닥 구간 안에서 하루라도 켜짐. 헛신호 = 바닥 구간 밖에서 켜진 날 수.
방향이 정해지지 않은 비율(나스닥100÷RSP, IWF÷IWD, RSP÷SPYM)은 양쪽 방향을 모두 시험한다.

실행: python analysis/market_index/check_sector_ratio.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
from check_reverse2 import zones  # noqa: E402

START = "2016-11-21"
DEF = ["XLP", "XLU", "XLV"]                                # 방어
CYC = ["XLK", "XLY", "XLC", "XLF", "XLI", "XLB", "XLE"]    # 경기민감
SEC = DEF + CYC + ["XLRE"]
GRO = ["XLK", "XLY", "XLC"]                               # 기술·경기소비재·통신


def ew(P, cols):
    """같은 비중 지수(그날 있는 종목의 일간 수익률 평균을 누적)"""
    r = P[cols].pct_change(fill_method=None).mean(axis=1, skipna=True)
    return (1 + r.fillna(0)).cumprod()


def rrg_lagging(P, bench="SPYM"):
    """상대 강도 회전 그래프(de Kempenaer) 근사, 주봉: 상대 강도 = 섹터÷기준, 비율 = 상대 강도÷26주 평균,
    속도 = 비율÷4주 전. 비율<1·속도<1(침체 칸)인 섹터 수 → 일별로 채움"""
    W = P[SEC + [bench]].resample("W-FRI").last()
    rs = W[SEC].div(W[bench], axis=0)
    ratio = rs / rs.rolling(26).mean()
    mom = ratio / ratio.shift(4)
    lag = ((ratio < 1) & (mom < 1)).sum(axis=1).where(ratio.notna().sum(axis=1) >= 10)
    return lag.reindex(P.index, method="ffill")


def series(P):
    """→ {이름: 겁먹은 쪽 값 x}"""
    S = {}
    rel3 = P[CYC].pct_change(63, fill_method=None).sub(P["SPYM"].pct_change(63, fill_method=None), axis=0)
    S["1 섹터 상대 강도: 경기민감 7개의 3달 S&P 대비 수익 평균(낮을수록)"] = -rel3.mean(axis=1)
    S["2 상대 강도 회전 그래프: 침체 칸 섹터 수(11개 중)"] = rrg_lagging(P)
    S["3 방어÷경기민감(필수소비재·유틸리티·헬스케어 ÷ 기술·경기소비재·통신)"] = ew(P, DEF) / ew(P, GRO)
    ma = P[SEC].rolling(200, min_periods=180).mean()
    S["4 섹터 폭: 200일선 아래 섹터 수(11개 중)"] = (P[SEC] < ma).sum(axis=1).where(ma.notna().sum(axis=1) >= 10)
    S["5 RSP÷SPYM 내려감(같은 비중 약함)"] = P["SPYM"] / P["RSP"]
    S["5 RSP÷SPYM 올라감(같은 비중 강함)"] = P["RSP"] / P["SPYM"]
    S["6 나스닥100÷RSP 내려감"] = P["RSP"] / P["^NDX"]
    S["6 나스닥100÷RSP 올라감"] = P["^NDX"] / P["RSP"]
    S["7 SPYG÷BIL 내려감(성장주가 현금보다 약함)"] = P["BIL"] / P["SPYG"]
    S["8 IWF÷IWD 내려감(성장이 가치보다 약함)"] = P["IWD"] / P["IWF"]
    S["8 IWF÷IWD 올라감(성장이 가치보다 강함)"] = P["IWF"] / P["IWD"]
    return {k: v.dropna() for k, v in S.items()}


def rules(x):
    hi = x.rolling(252, min_periods=240).max()
    a = x >= hi
    mu, sd = x.rolling(252, min_periods=240).mean(), x.rolling(252, min_periods=240).std()
    b = x >= mu + 2 * sd
    recent = a.astype(int).rolling(60, min_periods=1).max() > 0
    m50 = x.rolling(50, min_periods=45).mean()
    c = recent & (x < m50) & (x.shift(1) >= m50.shift(1))
    ok = hi.notna()
    return {"가. 52주 최고": a & ok, "나. 2 표준편차": b & ok, "다. 되돌림": c & ok}


def run(P, spx):
    zs = zones(spx[START:])
    inz = pd.Series(False, index=spx[START:].index)
    for _, _, z in zs:
        inz[inz.index.isin(z)] = True
    rows = []
    for nm, x in series(P).items():
        for rn, on in rules(x).items():
            on = on.reindex(inz.index).fillna(False)
            have = x.rolling(252, min_periods=240).max().reindex(inz.index).notna()
            zz = [z for _, _, z in zs if have.reindex(z).any()]
            hit = sum(1 for z in zz if on.reindex(z).any())
            lit = int(on.sum())
            out = int((on & ~inz).sum())
            rows.append({"비율": nm, "규칙": rn, "잡은 구간": f"{hit}/{len(zz)}", "켜진 날": lit,
                         "구간 밖": out, "구간 안 비율(%)": round(100 * (lit - out) / lit, 1) if lit else None,
                         "오늘": "켜짐" if bool(on.iloc[-1]) else "꺼짐"})
    base = round(100 * inz[inz.index >= "2017-11-20"].mean(), 1)
    return pd.DataFrame(rows), len(zs), base


if __name__ == "__main__":
    P = DR.wide("가격10년_종가")
    m = DR.wide("가격10년_시장지표")
    spx = m["SPX"].dropna() if "SPX" in m else P["^GSPC"].dropna()
    t, n, base = run(P, spx)
    pd.set_option("display.width", 300)
    pd.set_option("display.max_colwidth", 80)
    print(f"바닥 구간 {n}개, 아무 날이나 고르면 구간 안일 비율 {base}% (2017-11-20 이후, 52주 자료가 생긴 뒤)")
    print(t.to_string(index=False))
