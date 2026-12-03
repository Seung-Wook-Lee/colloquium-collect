"""급등 종목 사전 신호 검증 (대표 12/2 06:13~06:16 "블룸에너지 급등, 팔란티어 급등을 찾아낼 수 있었던 모든 방법을 찾아.
50개가 되든 100개가 되든. 서로 교란이 있는지 없는지도 확인. 그 사인을 가지고 내가 다른 급등 종목을 던질 건데 그게 맞아야 함." · "마이크론 마벨도 포함")

무엇을: 표준 기법(각 줄에 출처)을 종목마다 날마다 켜짐/꺼짐으로 계산 → 사례(종목·기준일) 앞뒤에 켜졌는지 날짜로.
기준일: 대표가 준 날짜(BE 2026-11-25), 'auto'면 최근 30거래일 종가 최저일.
10년 성적: 미국 유니버스 개별주, 신호 다음 날 시가에 사서 20거래일 뒤 종가. 같은 날 유니버스 평균을 뺀 초과 수익률
          (시장 전체가 오른 덕을 빼기 위함). t값은 날짜로 묶은 표준오차(같은 날 여러 종목이 함께 켜지는 것 반영).
교란: ① 같이 켜지는 정도 = 신호끼리 파이 계수(0/1 상관, Yule 1912) → 계층 군집(평균 연결, 1 − 파이 ≤ 0.5면 같은 무리)
     ② 다른 신호를 모두 함께 넣은 다중 회귀(최소제곱, 날짜 군집 표준오차) → 그래도 남는 효과(t값).
판정은 하지 않음. 지표 계산은 TA-Lib(표준 라이브러리) 기본값 그대로.

실행: python analysis/verify/surge_signals.py --cases "BE:2026-11-25,PLTR:auto,MU:auto,MRVL:auto" --out out
자료: 드라이브 가격10년_시가·고가·저가·종가·거래량·유니버스·시장지표·SEC재무·배당·13F·공매도 (읽기만)
"""
import argparse
import os
import sys
import warnings

import numpy as np
import pandas as pd
import talib

A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("", "report", "value", "chart"):
    sys.path.insert(0, os.path.join(A, d))
import a4  # noqa: E402,F401  (한글 글꼴 설정)
import drive as DR  # noqa: E402

warnings.filterwarnings("ignore")
np.seterr(all="ignore")
YEARS = 10
HOLD = 20            # 거래일
BEFORE, AFTER = 10, 2  # 기준일 앞뒤 거래일 창

# ───────────── 기법 목록: (키, 이름, 켜지는 조건, 출처, 제안 센터) ─────────────
M = []


def reg(key, name, rule, src, center):
    M.append(dict(키=key, 이름=name, 조건=rule, 출처=src, 센터=center))


# 퀀트센터 (대표 12/2 "RSI는 퀀트센터")
reg("rsi30", "RSI(14) 과매도", "RSI 30 이하", "Wilder, 1978", "퀀트")
reg("rsi30x", "RSI(14) 30 위로 복귀", "어제 30 이하 → 오늘 30 초과", "Wilder, 1978", "퀀트")
reg("rsidiv", "RSI 강세 다이버전스", "저가가 3~20일 전 저점보다 낮은데 RSI는 높음(그 저점 RSI 35 이하)", "Murphy, 1999", "퀀트")
reg("rsi2", "RSI(2) 10 이하", "2일 RSI 10 이하", "Connors·Alvarez, 2009", "퀀트")
reg("rsi2f", "RSI(2) 10 이하 + 200일선 위", "원래 규칙 그대로(200일선 위 조건)", "Connors·Alvarez, 2009", "퀀트")
reg("stochrsi", "스토캐스틱 RSI 20 아래 교차", "StochRSI(14) %K가 20 아래에서 %D 위로", "Chande·Kroll, 1994", "퀀트")
reg("stoch", "스토캐스틱 슬로우 교차", "%K가 %D 위로, %D 20 이하", "Lane, 1984", "퀀트")
reg("willr", "윌리엄스 %R 복귀", "−80 아래 → 위로", "Williams, 1973", "퀀트")
reg("cci", "CCI(20) −100 복귀", "−100 아래 → 위로", "Lambert, 1980", "퀀트")
reg("mfi", "MFI(14) 과매도", "20 이하", "Quong·Soudack, 1989", "퀀트")
reg("ultosc", "얼티밋 오실레이터 과매도", "30 이하", "Williams, 1985", "퀀트")
reg("cmo", "CMO(14) 과매도", "−50 이하", "Chande·Kroll, 1994", "퀀트")
reg("macdx", "MACD 신호선 교차", "MACD(12·26·9)가 신호선 위로", "Appel, 1979", "퀀트")
reg("macdx0", "MACD 신호선 교차(0 아래)", "0 아래에서 신호선 위로", "Appel, 2005", "퀀트")
reg("macdh", "MACD 막대 반등", "막대가 0 아래에서 이틀 연속 커짐", "Elder, 1993", "퀀트")
reg("macddiv", "MACD 강세 다이버전스", "저가 더 낮은데 MACD 막대는 덜 낮음(0 아래)", "Murphy, 1999", "퀀트")
reg("trix", "TRIX 신호선 교차", "TRIX(15)가 9일 신호선 위로", "Hutson, 1983", "퀀트")
reg("mom", "모멘텀(10) 0 위로", "10일 모멘텀 0 아래 → 위로", "Murphy, 1999", "퀀트")
reg("aroon", "아룬 교차", "아룬(25) 상승선이 하락선 위로", "Chande, 1995", "퀀트")
reg("dmi", "DMI 교차", "+DI(14)가 −DI 위로", "Wilder, 1978", "퀀트")
reg("sar", "파라볼릭 SAR 전환", "SAR가 주가 위 → 아래", "Wilder, 1978", "퀀트")
reg("bear", "엘더 베어 파워", "13일 지수이평 상승 + 베어 파워 0 아래에서 커짐", "Elder, 1993", "퀀트")
reg("force", "강도 지수(13) 0 위로", "강도 지수 13일 지수이평 0 아래 → 위로", "Elder, 1993", "퀀트")
reg("td9", "TD 매수 셋업 9", "종가가 4일 전보다 낮은 날 9일 연속", "DeMark, 1994", "퀀트")
reg("strev", "1주 반전(하위 10%)", "5일 수익률 유니버스 하위 10%", "Lehmann, 1990", "퀀트")
reg("m1rev", "1달 반전(하위 10%)", "21일 수익률 유니버스 하위 10%", "Jegadeesh, 1990", "퀀트")
reg("resrev", "잔차 반전(하위 10%)", "S&P500 베타를 뺀 21일 잔차 수익률 하위 10%", "Blitz·Huij·Martens, 2011", "퀀트")
reg("loser3y", "3년 패자(하위 10%)", "3년 수익률 유니버스 하위 10%", "De Bondt·Thaler, 1985", "퀀트")
reg("drop10", "하루 10% 이상 급락", "종가 전일 대비 −10% 이하", "Bremer·Sweeney, 1991", "퀀트")
reg("crsi", "코너스 RSI 10 이하", "RSI(3)·연속 상승일 RSI(2)·100일 등락 백분위 평균 ≤ 10", "Connors·Alvarez·Radtke, 2012", "퀀트")
reg("fisher", "피셔 변환 교차", "피셔(10)가 0 아래에서 하루 전 값 위로", "Ehlers, 2002", "퀀트")
reg("vortex", "보텍스 교차", "VI+(14)가 VI− 위로", "Botes·Siepman, 2010", "퀀트")
reg("tsi", "TSI 신호선 교차", "TSI(25·13)가 7일 신호선 위로, 0 아래", "Blau, 1995", "퀀트")
reg("kst", "KST 신호선 교차", "KST가 9일 신호선 위로, 0 아래", "Pring, 1992", "퀀트")
reg("impulse", "엘더 임펄스 녹색 전환", "13일 지수이평과 MACD 막대가 함께 오름(전날은 아님)", "Elder, 2002", "퀀트")
reg("adxx", "ADX 40 위에서 꺾임", "ADX(14) 40 이상에서 하락 전환", "Murphy, 1999", "퀀트")
reg("stochf", "패스트 스토캐스틱 20 위로", "%K(14) 20 아래 → 위", "Lane, 1984", "퀀트")
reg("wvf", "윌리엄스 VIX 픽스", "WVF(22)가 20일 볼린저 위 띠 이상", "Williams, 2007", "퀀트")
# 차트센터
reg("hull", "헐 이동평균 상승 전환", "HMA(20) 내리다 오름", "Hull, 2005", "차트")
reg("kama", "카우프만 적응 이평 돌파", "종가가 KAMA(10) 아래 → 위", "Kaufman, 1995", "차트")
reg("mass", "매스 인덱스 반전 혹", "매스 인덱스(25) 27 위 → 26.5 아래", "Dorsey, 1992", "차트")
reg("tsoup", "터틀 수프", "앞 20일 최저가(4일 이상 전)를 깼다가 종가는 그 위", "Raschke·Connors, 1995", "차트")
reg("bbl", "볼린저 아래 띠 밖", "종가 < 20일 평균 − 2표준편차", "Bollinger, 2001", "차트")
reg("bbre", "볼린저 아래 띠 안으로 복귀", "어제 아래 띠 밖 → 오늘 안", "Bollinger, 2001", "차트")
reg("squeeze", "볼린저 수축", "띠 폭이 6개월(125일) 최저", "Bollinger, 2001", "차트")
reg("kelt", "켈트너 아래 띠 밖", "종가 < 20일 지수이평 − 2×ATR(10)", "Keltner, 1960 · Raschke", "차트")
reg("disp", "이격도 90 이하", "종가 ÷ 20일선 ≤ 90%", "Nison, 1994", "차트")
reg("ma20x", "20일선 위로", "종가가 20일선 아래 → 위", "Granville, 1960", "차트")
reg("gcross", "골든크로스", "50일선이 200일선 위로", "Murphy, 1999", "차트")
reg("ichitk", "일목 전환선·기준선 교차", "전환선(9)이 기준선(26) 위로", "Hosoda, 1969", "차트")
reg("ichicl", "일목 구름 위로", "종가가 구름 위로 올라섬", "Hosoda, 1969", "차트")
reg("wein", "와인스타인 30주선 돌파", "주봉 종가가 30주선 아래 → 위", "Weinstein, 1988", "차트")
reg("supert", "슈퍼트렌드 전환", "ATR(10)×3 선 위로 돌아섬", "Seban, 2008", "차트")
reg("heikin", "평균족 양봉 전환", "음봉 3개 뒤 첫 양봉", "Valcu, 2004", "차트")
reg("donch", "돈치안 20일 고가 돌파", "종가 > 앞 20일 최고가", "Donchian, 1960", "차트")
reg("keyrev", "주요 반전일", "앞 20일 최저가 아래로 갔다가 종가는 전일보다 높음", "Schwager, 1996", "차트")
reg("nr7", "NR7(7일 중 가장 좁은 날)", "오늘 고저 폭이 7일 중 최소", "Crabel, 1990", "차트")
reg("dbot", "쌍바닥 두 번째 바닥", "10~60일 전 저점과 4% 안, 그 사이 10% 이상 반등", "Bulkowski, 2005", "차트")
reg("gapup", "상승 갭", "시가와 종가 모두 전날 고가 위", "Edwards·Magee, 1948", "차트")
# 수급센터
reg("obvdiv", "OBV 강세 다이버전스", "저가 더 낮은데 OBV는 높음", "Granville, 1963", "수급")
reg("addiv", "A/D 선 강세 다이버전스", "저가 더 낮은데 누적 분배선은 높음", "Chaikin, 1980년대", "수급")
reg("cmf", "차이킨 자금 흐름 0 위로", "CMF(20) 0 아래 → 위", "Chaikin, 1980년대", "수급")
reg("adosc", "차이킨 오실레이터 0 위로", "ADOSC(3·10) 0 아래 → 위", "Chaikin, 1980년대", "수급")
reg("hivol", "거래량 50일 중 상위 10%", "오늘 거래량이 50일 중 5위 안", "Gervais·Kaniel·Mingelgrin, 2001", "수급")
reg("spring", "와이코프 스프링", "앞 20일 최저가 아래로 갔다가 종가는 그 위", "Pruden, 2007", "수급")
reg("pocket", "포켓 피벗", "오른 날 거래량 > 앞 10일 내린 날 최대 거래량", "Morales·Kacher, 2010", "수급")
reg("klinger", "클링거 오실레이터 교차", "KVO(34·55)가 13일 신호선 위로", "Klinger, 1997", "수급")
reg("nvi", "NVI 255일선 위로", "음의 거래량 지수가 255일 지수이평 아래 → 위", "Fosback, 1976", "수급")
reg("emv", "이즈 오브 무브먼트 0 위로", "EMV(14) 0 아래 → 위", "Arms, 1996", "수급")
reg("climax", "매도 절정", "거래량 50일 중 최대 + 종가 하락", "Wyckoff · Pruden, 2007", "수급")
# 시장 신호(종목 고르기 아님, 마켓센터 MI 담당과 겹침 → 10년 초과 수익은 0, 날짜만 봄)
MKT = [("vix30", "VIX 30 이상", "VIX 종가 30 이상", "Whaley, 2000", "마켓"),
       ("vixst", "VIX 늘어남", "VIX가 10일 평균보다 5% 이상 높은 날 3일 연속", "Connors·Alvarez, 2009", "마켓"),
       ("fg25", "공포와 탐욕 25 이하", "CNN Fear & Greed 0~24(Extreme Fear)", "CNN", "마켓")]
for k in MKT:
    reg(*k)

# 캔들(TA-Lib 61개 중 상승 신호 +100을 내는 것 전부) — Nison, 1991 / Bulkowski, 2008
CDL_KO = {"CDL2CROWS": "까마귀 둘", "CDL3INSIDE": "세 안쪽 상승", "CDL3LINESTRIKE": "세 선 반격", "CDL3OUTSIDE": "세 바깥 상승",
          "CDL3STARSINSOUTH": "남쪽 세 별", "CDL3WHITESOLDIERS": "적삼병", "CDLABANDONEDBABY": "버려진 아기",
          "CDLBELTHOLD": "띠 잡기", "CDLBREAKAWAY": "이탈", "CDLCONCEALBABYSWALL": "숨은 아기 제비",
          "CDLCOUNTERATTACK": "반격선", "CDLDOJISTAR": "도지 별", "CDLDRAGONFLYDOJI": "잠자리 도지", "CDLENGULFING": "상승 장악형",
          "CDLGAPSIDESIDEWHITE": "갭 나란한 양봉", "CDLHAMMER": "망치형", "CDLHARAMI": "잉태형", "CDLHARAMICROSS": "십자 잉태형",
          "CDLHIKKAKE": "히카케", "CDLHIKKAKEMOD": "수정 히카케", "CDLHOMINGPIGEON": "귀소 비둘기", "CDLINVERTEDHAMMER": "역망치형",
          "CDLKICKING": "박차기", "CDLKICKINGBYLENGTH": "박차기(길이)", "CDLLADDERBOTTOM": "사다리 바닥", "CDLLONGLINE": "긴 양봉",
          "CDLMARUBOZU": "민머리 양봉", "CDLMATCHINGLOW": "같은 저가", "CDLMATHOLD": "매트 홀드", "CDLMORNINGDOJISTAR": "샛별 도지",
          "CDLMORNINGSTAR": "샛별형", "CDLPIERCING": "관통형", "CDLRISEFALL3METHODS": "상승 세 방법", "CDLSEPARATINGLINES": "갈림길",
          "CDLSTICKSANDWICH": "막대 샌드위치", "CDLTAKURI": "타쿠리", "CDLTASUKIGAP": "타스키 갭", "CDLTRISTAR": "세 별",
          "CDLUNIQUE3RIVER": "특이한 세 강", "CDLXSIDEGAP3METHODS": "갭 세 방법", "CDLCLOSINGMARUBOZU": "종가 민머리",
          "CDLHIGHWAVE": "높은 파도", "CDLRICKSHAWMAN": "인력거꾼", "CDLSPINNINGTOP": "팽이", "CDLLONGLEGGEDDOJI": "긴 다리 도지",
          "CDLDOJI": "도지", "CDLSHORTLINE": "짧은 양봉", "CDLTHRUSTING": "밀어넣기", "CDLINNECK": "목 안", "CDLONNECK": "목 위",
          "CDLSTALLEDPATTERN": "멈춤", "CDLADVANCEBLOCK": "전진 막힘", "CDLUPSIDEGAP2CROWS": "위 갭 까마귀 둘",
          "CDLIDENTICAL3CROWS": "같은 까마귀 셋", "CDL3BLACKCROWS": "흑삼병", "CDLEVENINGSTAR": "저녁별", "CDLEVENINGDOJISTAR": "저녁 도지별",
          "CDLDARKCLOUDCOVER": "먹구름", "CDLGRAVESTONEDOJI": "비석 도지", "CDLHANGINGMAN": "교수형", "CDLSHOOTINGSTAR": "유성형"}
# 하락 신호만 내는 것(−100만), 방향 없는 망설임 캔들, 그냥 긴·짧은 봉은 뺌
NOT_BULL = {"CDL2CROWS", "CDL3BLACKCROWS", "CDLADVANCEBLOCK", "CDLDARKCLOUDCOVER", "CDLEVENINGDOJISTAR", "CDLEVENINGSTAR",
            "CDLHANGINGMAN", "CDLIDENTICAL3CROWS", "CDLINNECK", "CDLONNECK", "CDLSHOOTINGSTAR", "CDLSTALLEDPATTERN",
            "CDLTHRUSTING", "CDLUPSIDEGAP2CROWS", "CDLGRAVESTONEDOJI", "CDLDOJI", "CDLLONGLEGGEDDOJI", "CDLRICKSHAWMAN",
            "CDLHIGHWAVE", "CDLSPINNINGTOP", "CDLLONGLINE", "CDLSHORTLINE"}
CDLS = [f for f in talib.get_function_groups()["Pattern Recognition"] if f not in NOT_BULL]
for f in CDLS:
    reg("c_" + f, "캔들 " + CDL_KO.get(f, f[3:].lower()), f"TA-Lib {f} 상승(+100)", "Nison, 1991 · Bulkowski, 2008", "차트")

NAME = {m["키"]: m["이름"] for m in M}


# ───────────── 계산 ─────────────
def _div(low, ind, ind_cap=None):
    """Murphy 다이버전스: 오늘 저가 < 3~20거래일 전 최저 저가, 오늘 지표 > 그날 지표 (그날 지표 ≤ ind_cap)"""
    lv = np.where(np.isnan(low), np.inf, low)
    out = np.zeros(len(low), bool)
    if len(low) < 25:
        return out
    from numpy.lib.stride_tricks import sliding_window_view
    W = sliding_window_view(lv, 18)               # W[k] = lv[k:k+18] → i = k+20 의 3~20일 전
    j = np.argmin(W, axis=1) + np.arange(len(W))
    i = np.arange(len(W)) + 20
    ok = i < len(low)
    i, j = i[ok], j[ok]
    cond = (low[i] < low[j]) & (ind[i] > ind[j])
    if ind_cap is not None:
        cond &= ind[j] <= ind_cap
    out[i] = cond
    return out


def _x_up(a, b):
    """a가 b를 아래에서 위로 (오늘 a > b, 어제 a ≤ b)"""
    a = pd.Series(np.asarray(a, dtype="float64"))
    b = pd.Series(np.full(len(a), float(b))) if np.isscalar(b) else pd.Series(np.asarray(b, dtype="float64"))
    return ((a > b) & (a.shift(1) <= b.shift(1))).values


def one(o, h, l, c, v):
    """한 종목(날짜 정렬, 빈칸 없음) → 날짜 × 기법 0/1 표"""
    idx = c.index
    O, Hh, L, Cc, V = (x.values.astype("float64") for x in (o, h, l, c, v))
    s = {}
    r14 = talib.RSI(Cc, 14)
    s["rsi30"] = r14 <= 30
    s["rsi30x"] = _x_up(r14, 30)
    s["rsidiv"] = _div(L, r14, 35)
    r2 = talib.RSI(Cc, 2)
    ma200 = talib.SMA(Cc, 200)
    s["rsi2"] = r2 <= 10
    s["rsi2f"] = (r2 <= 10) & (Cc > ma200)
    fk, fd = talib.STOCHRSI(Cc, 14, 5, 3, 0)
    s["stochrsi"] = _x_up(fk, fd) & (fk <= 20)
    sk, sd = talib.STOCH(Hh, L, Cc, 14, 3, 0, 3, 0)
    s["stoch"] = _x_up(sk, sd) & (sd <= 20)
    s["willr"] = _x_up(talib.WILLR(Hh, L, Cc, 14), -80)
    s["cci"] = _x_up(talib.CCI(Hh, L, Cc, 20), -100)
    s["mfi"] = talib.MFI(Hh, L, Cc, V, 14) <= 20
    s["ultosc"] = talib.ULTOSC(Hh, L, Cc) <= 30
    s["cmo"] = talib.CMO(Cc, 14) <= -50
    macd, sig, hist = talib.MACD(Cc, 12, 26, 9)
    s["macdx"] = _x_up(macd, sig)
    s["macdx0"] = s["macdx"] & (macd < 0)
    hs = pd.Series(hist)
    s["macdh"] = ((hs < 0) & (hs > hs.shift(1)) & (hs.shift(1) > hs.shift(2))).values
    s["macddiv"] = _div(L, hist, 0)
    tr = talib.TRIX(Cc, 15)
    s["trix"] = _x_up(tr, talib.SMA(tr, 9))
    s["mom"] = _x_up(talib.MOM(Cc, 10), 0)
    ad_, au_ = talib.AROON(Hh, L, 25)
    s["aroon"] = _x_up(au_, ad_)
    s["dmi"] = _x_up(talib.PLUS_DI(Hh, L, Cc, 14), talib.MINUS_DI(Hh, L, Cc, 14))
    sar = talib.SAR(Hh, L)
    s["sar"] = ((sar < Cc) & (pd.Series(sar).shift(1).values > pd.Series(Cc).shift(1).values))
    e13 = talib.EMA(Cc, 13)
    bp = pd.Series(L - e13)
    s["bear"] = ((bp < 0) & (bp > bp.shift(1)) & (pd.Series(e13) > pd.Series(e13).shift(1))).values
    fi = talib.EMA(np.nan_to_num(np.r_[np.nan, np.diff(Cc)] * V), 13)
    s["force"] = _x_up(fi, 0)
    dn = pd.Series(Cc < pd.Series(Cc).shift(4).values)
    run = dn.groupby((~dn).cumsum()).cumsum()
    s["td9"] = (run == 9).values
    s["drop10"] = (pd.Series(Cc).pct_change() <= -0.10).values
    up, mid, lo = talib.BBANDS(Cc, 20, 2, 2)
    s["bbl"] = Cc < lo
    below = Cc < lo
    s["bbre"] = (Cc >= lo) & np.r_[False, below[:-1]]
    bw = pd.Series((up - lo) / mid)
    s["squeeze"] = (bw <= bw.rolling(125).min()).values
    e20, atr10 = talib.EMA(Cc, 20), talib.ATR(Hh, L, Cc, 10)
    s["kelt"] = Cc < e20 - 2 * atr10
    ma20 = talib.SMA(Cc, 20)
    s["disp"] = Cc / ma20 <= 0.90
    s["ma20x"] = _x_up(Cc, ma20)
    s["gcross"] = _x_up(talib.SMA(Cc, 50), ma200)
    hS, lS = pd.Series(Hh), pd.Series(L)
    tk = ((hS.rolling(9).max() + lS.rolling(9).min()) / 2).values
    kj = ((hS.rolling(26).max() + lS.rolling(26).min()) / 2).values
    sa = pd.Series((tk + kj) / 2).shift(26).values
    sb = ((hS.rolling(52).max() + lS.rolling(52).min()) / 2).shift(26).values
    top = np.fmax(sa, sb)
    s["ichitk"] = _x_up(tk, kj)
    s["ichicl"] = _x_up(Cc, top)
    cs = pd.Series(Cc, index=idx)
    wk = cs.groupby(cs.index.to_period("W-FRI")).agg(["last"])
    wk_d = cs.groupby(cs.index.to_period("W-FRI")).apply(lambda x: x.index[-1])
    wl = pd.Series(wk["last"].values, index=wk_d.values)
    w30 = wl.rolling(30).mean()
    wx = (wl > w30) & (wl.shift(1) <= w30.shift(1))
    s["wein"] = wx.reindex(idx).fillna(False).values
    atr = talib.ATR(Hh, L, Cc, 10)
    hl2 = (Hh + L) / 2
    ub, lb = hl2 + 3 * atr, hl2 - 3 * atr
    fu, fl, dirn = ub.copy(), lb.copy(), np.ones(len(Cc))
    for i in range(1, len(Cc)):
        if np.isnan(atr[i - 1]):
            continue
        fu[i] = ub[i] if (ub[i] < fu[i - 1] or Cc[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lb[i] if (lb[i] > fl[i - 1] or Cc[i - 1] < fl[i - 1]) else fl[i - 1]
        dirn[i] = 1 if (dirn[i - 1] == -1 and Cc[i] > fu[i - 1]) else (-1 if (dirn[i - 1] == 1 and Cc[i] < fl[i - 1]) else dirn[i - 1])
    s["supert"] = (dirn == 1) & (np.r_[1, dirn[:-1]] == -1)
    hc = (O + Hh + L + Cc) / 4
    ho = np.empty(len(Cc))
    ho[0] = (O[0] + Cc[0]) / 2
    for i in range(1, len(Cc)):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    bull = hc > ho
    b1, b2, b3 = (np.r_[[True] * k, bull[:-k]] for k in (1, 2, 3))
    s["heikin"] = bull & ~b1 & ~b2 & ~b3
    s["donch"] = Cc > hS.rolling(20).max().shift(1).values
    low20 = lS.rolling(20).min().shift(1).values
    s["keyrev"] = (L < low20) & (Cc > np.r_[np.nan, Cc[:-1]])
    rng = pd.Series(Hh - L)
    s["nr7"] = (rng <= rng.rolling(7).min()).values
    db = np.zeros(len(Cc), bool)
    for i in range(70, len(Cc)):
        seg = L[i - 60:i - 9]
        j = i - 60 + int(np.nanargmin(seg))
        lj = L[j]
        if abs(L[i] / lj - 1) <= 0.04 and np.nanmax(Hh[j:i]) >= lj * 1.10 and L[i] <= np.nanmin(L[j + 1:i]):
            db[i] = True
    s["dbot"] = db
    ph = np.r_[np.nan, Hh[:-1]]
    s["gapup"] = (O > ph) & (Cc > ph)
    obv = talib.OBV(Cc, V)
    s["obvdiv"] = _div(L, obv)
    adl = talib.AD(Hh, L, Cc, V)
    s["addiv"] = _div(L, adl)
    mfv = np.where(Hh > L, ((Cc - L) - (Hh - Cc)) / (Hh - L), 0) * V
    cmf = pd.Series(mfv).rolling(20).sum() / pd.Series(V).rolling(20).sum()
    s["cmf"] = _x_up(cmf.values, 0)
    s["adosc"] = _x_up(talib.ADOSC(Hh, L, Cc, V, 3, 10), 0)
    vs = pd.Series(V)
    s["hivol"] = (vs.rolling(50).rank() >= 46).values
    s["spring"] = (L < low20) & (Cc > low20)
    downv = vs.where(pd.Series(Cc).diff() < 0)
    s["pocket"] = (pd.Series(Cc).diff() > 0).values & (V > downv.shift(1).rolling(10, min_periods=1).max().values)
    s["climax"] = (vs >= vs.rolling(50).max()).values & (pd.Series(Cc).diff() < 0).values
    cS = pd.Series(Cc)
    streak = np.zeros(len(Cc))
    for i in range(1, len(Cc)):
        streak[i] = (max(streak[i - 1], 0) + 1) if Cc[i] > Cc[i - 1] else ((min(streak[i - 1], 0) - 1) if Cc[i] < Cc[i - 1] else 0)
    pr = cS.pct_change().rolling(101).apply(lambda x: (x[:-1] < x[-1]).mean() * 100, raw=True).values
    s["crsi"] = (talib.RSI(Cc, 3) + talib.RSI(streak, 2) + pr) / 3 <= 10
    hl = (Hh + L) / 2
    mx, mn = pd.Series(hl).rolling(10).max().values, pd.Series(hl).rolling(10).min().values
    val = np.zeros(len(Cc))
    fs = np.zeros(len(Cc))
    for i in range(1, len(Cc)):
        if np.isnan(mx[i]) or mx[i] == mn[i]:
            continue
        val[i] = np.clip(0.33 * 2 * ((hl[i] - mn[i]) / (mx[i] - mn[i]) - 0.5) + 0.67 * val[i - 1], -0.999, 0.999)
        fs[i] = 0.5 * np.log((1 + val[i]) / (1 - val[i])) + 0.5 * fs[i - 1]
    s["fisher"] = _x_up(fs, np.r_[np.nan, fs[:-1]]) & (fs < 0)
    tr_ = talib.TRANGE(Hh, L, Cc)
    vmp = pd.Series(np.abs(Hh - np.r_[np.nan, L[:-1]])).rolling(14).sum()
    vmm = pd.Series(np.abs(L - np.r_[np.nan, Hh[:-1]])).rolling(14).sum()
    trs = pd.Series(tr_).rolling(14).sum()
    s["vortex"] = _x_up((vmp / trs).values, (vmm / trs).values)
    mtm = cS.diff()
    tsi = 100 * mtm.ewm(span=25, adjust=False).mean().ewm(span=13, adjust=False).mean() / \
        mtm.abs().ewm(span=25, adjust=False).mean().ewm(span=13, adjust=False).mean()
    s["tsi"] = _x_up(tsi.values, tsi.ewm(span=7, adjust=False).mean().values) & (tsi.values < 0)
    roc = lambda n: (cS / cS.shift(n) - 1) * 100
    kst = roc(10).rolling(10).mean() + 2 * roc(15).rolling(10).mean() + 3 * roc(20).rolling(10).mean() + 4 * roc(30).rolling(15).mean()
    s["kst"] = _x_up(kst.values, kst.rolling(9).mean().values) & (kst.values < 0)
    e13s, hs2 = pd.Series(e13), pd.Series(hist)
    green = ((e13s > e13s.shift(1)) & (hs2 > hs2.shift(1))).values
    s["impulse"] = green & ~np.r_[True, green[:-1]]
    adx = pd.Series(talib.ADX(Hh, L, Cc, 14))
    s["adxx"] = ((adx.shift(1) >= 40) & (adx < adx.shift(1)) & (adx.shift(1) >= adx.shift(2))).values
    fk2, _ = talib.STOCHF(Hh, L, Cc, 14, 3, 0)
    s["stochf"] = _x_up(fk2, 20)
    wvf = (cS.rolling(22).max() - pd.Series(L)) / cS.rolling(22).max() * 100
    s["wvf"] = (wvf >= wvf.rolling(20).mean() + 2 * wvf.rolling(20).std()).values
    wma = lambda x, n: talib.WMA(np.asarray(x, dtype="float64"), n)
    hma = pd.Series(wma(2 * wma(Cc, 10) - wma(Cc, 20), 4))
    s["hull"] = ((hma > hma.shift(1)) & (hma.shift(1) <= hma.shift(2))).values
    s["kama"] = _x_up(Cc, talib.KAMA(Cc, 10))
    er = pd.Series(Hh - L).ewm(span=9, adjust=False).mean()
    mi = (er / er.ewm(span=9, adjust=False).mean()).rolling(25).sum()
    s["mass"] = ((mi < 26.5) & (mi.rolling(10).max() > 27)).values & ~np.r_[False, ((mi < 26.5) & (mi.rolling(10).max() > 27)).values[:-1]]
    lowpos = pd.Series(L).rolling(20).apply(lambda x: len(x) - 1 - np.argmin(x), raw=True).shift(1).values
    s["tsoup"] = (L < low20) & (Cc > low20) & (lowpos >= 3)
    dm = cS.diff()
    trend = np.sign((Hh + L + Cc) - np.r_[np.nan, (Hh + L + Cc)[:-1]])
    vf = pd.Series(V * trend * 100)
    kvo = vf.ewm(span=34, adjust=False).mean() - vf.ewm(span=55, adjust=False).mean()
    s["klinger"] = _x_up(kvo.values, kvo.ewm(span=13, adjust=False).mean().values)
    vS = pd.Series(V)
    nvi = (1 + cS.pct_change().where(vS < vS.shift(1), 0).fillna(0)).cumprod() * 1000
    s["nvi"] = _x_up(nvi.values, nvi.ewm(span=255, adjust=False).mean().values)
    box = np.where(Hh > L, (V / 1e6) / (Hh - L), np.nan)
    emv = pd.Series(((Hh + L) / 2 - np.r_[np.nan, ((Hh + L) / 2)[:-1]]) / box).rolling(14).mean()
    s["emv"] = _x_up(emv.values, 0)
    del dm
    for f in CDLS:
        try:
            s["c_" + f] = getattr(talib, f)(O, Hh, L, Cc) > 0
        except Exception:  # noqa: BLE001
            s["c_" + f] = np.zeros(len(Cc), bool)
    D = pd.DataFrame({k: np.asarray(x, dtype=bool) for k, x in s.items()}, index=idx)
    return D


def cross_section(C, us):
    """유니버스 단면 신호(하위 10%) → {키: 날짜×종목 0/1}"""
    P = C[us]
    out = {}
    rk = lambda X: X.rank(axis=1, pct=True) <= 0.10
    out["strev"] = rk(P / P.shift(5) - 1)
    out["m1rev"] = rk(P / P.shift(21) - 1)
    out["loser3y"] = rk(P / P.shift(756) - 1)
    r = P.pct_change()
    m = C["^GSPC"].pct_change().reindex(P.index)
    beta = r.rolling(252, min_periods=200).cov(m).div(m.rolling(252, min_periods=200).var(), axis=0)
    e = r.sub(beta.shift(21).mul(m, axis=0))
    out["resrev"] = rk(e.rolling(21).sum())
    return {k: v.where(P.notna()) for k, v in out.items()}


def market_signals(MK, idx):
    out = {}
    vix = MK["VIX"].dropna() if "VIX" in MK else pd.Series(dtype=float)
    if len(vix):
        out["vix30"] = vix >= 30
        st = vix >= vix.rolling(10).mean() * 1.05
        out["vixst"] = st & st.shift(1, fill_value=False) & st.shift(2, fill_value=False)
    fg = MK["공포탐욕"].dropna() if "공포탐욕" in MK else pd.Series(dtype=float)
    if len(fg):
        out["fg25"] = fg <= 24
    return {k: v.reindex(idx, method="ffill").fillna(False).astype(bool) for k, v in out.items()}


def prep(O, H, L, C, V, t):
    c = C[t].dropna()
    c = c[c > 0]
    o = O[t].reindex(c.index).fillna(c) if t in O else c
    h = H[t].reindex(c.index) if t in H else c
    l = L[t].reindex(c.index) if t in L else c
    h, l = np.fmax(h.fillna(c), c), np.fmin(l.fillna(c), c)
    h, l = np.fmax(h, o), np.fmin(l, o)
    v = V[t].reindex(c.index).fillna(0) if t in V else c * 0
    return o, h, l, c, v


def auto_date(c, n=30):
    x = c.dropna().iloc[-n:]
    return x.idxmin()


# ───────────── 10년 성적·교란 ─────────────
def backtest(SIG, C, O, us, mk_keys):
    end = C[us].dropna(how="all").index[-1]
    start = end - pd.DateOffset(years=YEARS)
    P = C[us]
    fwd = P.shift(-HOLD) / O.reindex(index=P.index, columns=us).shift(-1) - 1
    fwd = fwd.where(fwd.abs() < 3)
    ex = fwd.sub(fwd.mean(axis=1), axis=0) * 100
    rows, keys = [], [m["키"] for m in M if m["키"] not in mk_keys]
    Xs, ys, ds = [], [], []
    for t in us:
        if t not in SIG:
            continue
        S = SIG[t]
        S = S[(S.index >= start)]
        y = ex[t].reindex(S.index)
        ok = y.notna()
        Xs.append(S.loc[ok, keys].values)
        ys.append(y[ok].values)
        ds.append(S.index[ok].values)
    X = np.vstack(Xs)
    y = np.concatenate(ys)
    d = np.concatenate(ds)
    lo, hi = np.percentile(y, [1, 99])
    yw = np.clip(y, lo, hi)
    dcode = pd.factorize(d)[0]
    for j, k in enumerate(keys):
        on = X[:, j]
        n = int(on.sum())
        r = {"키": k, "10년 켜진 수": n, "켜진 비율 %": on.mean() * 100}
        if n >= 30:
            g = pd.Series(y[on]).groupby(pd.Series(dcode[on])).mean()
            r["20일 초과 %"] = y[on].mean()
            r["이긴 비율 %"] = (y[on] > 0).mean() * 100
            r["단순 t"] = g.mean() / g.std() * np.sqrt(len(g)) if len(g) > 2 and g.std() else np.nan
        rows.append(r)
    T = pd.DataFrame(rows).set_index("키")
    # 교란 ① 파이 계수(같이 켜짐)
    use = [k for k in keys if T.loc[k, "10년 켜진 수"] >= 200]
    Xu = X[:, [keys.index(k) for k in use]].astype("float32")
    PHI = pd.DataFrame(np.corrcoef(Xu, rowvar=False), index=use, columns=use)
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    Dm = np.array(1 - PHI.fillna(0).clip(-1, 1).values)
    np.fill_diagonal(Dm, 0)
    Z = linkage(squareform(Dm, checks=False), "average")
    grp = pd.Series(fcluster(Z, t=0.5, criterion="distance"), index=use)
    size = grp.map(grp.value_counts())
    T["무리"] = grp.where(size > 1)
    # 교란 ② 다중 회귀 — 사실상 같은 신호(파이 ≥ 0.95)는 앞의 것 하나만 넣음(예: 윌리엄스 %R −80 복귀 = 패스트 스토캐스틱 20 복귀, 같은 식)
    import statsmodels.api as sm
    keep = []
    for k in use:
        twin = [x for x in keep if PHI.loc[k, x] >= 0.95]
        if twin:
            T.loc[k, "같은 신호"] = twin[0]
        else:
            keep.append(k)
    Xr = sm.add_constant(Xu[:, [use.index(k) for k in keep]].astype("float64"))
    fit = sm.OLS(yw, Xr).fit(cov_type="cluster", cov_kwds={"groups": dcode})
    T.loc[keep, "함께 넣어도 남는 효과 %"] = fit.params[1:]
    T.loc[keep, "회귀 t"] = fit.tvalues[1:]
    info = {"시작": start, "끝": end, "종목": len(Xs), "관측": len(y), "모든 날 20일 평균(원 수익)": np.nanmean(fwd.loc[start:].values) * 100}
    return T, PHI, info


# ───────────── 밸류·수급 값(사례 날짜) ─────────────
def value_at(cases, C, us):
    try:
        import factor_check as FCK  # noqa: E402
        F = DR.long("가격10년_SEC재무")
        try:
            DIV = DR.long("가격10년_배당")
        except Exception:  # noqa: BLE001
            DIV = None
    except Exception as e:  # noqa: BLE001
        print("[밸류 실패]", e)
        return pd.DataFrame()
    rows = []
    for t, d in cases:
        f = FCK.value_factors(F, C, DIV, [x for x in us if x in C], [d], False)
        for k in ("V03", "V04", "V08", "V09", "V10", "V11"):
            if k not in f or t not in f[k]:
                continue
            col = f[k].loc[d].dropna()
            if t in col:
                rows.append({"종목": t, "날짜": d.date(), "번호": k, "값": col[t], "유니버스 백분위": (col <= col[t]).mean() * 100,
                             "유니버스 중앙값": col.median()})
    return pd.DataFrame(rows)


def flow_at(cases):
    rows = []
    try:
        I = DR.long("가격10년_13F")
        I = I[I["분기말"].astype(str).str[5:].isin(["03-31", "06-30", "09-30", "12-31"])]
        I["분기말"] = pd.to_datetime(I["분기말"])
    except Exception:  # noqa: BLE001
        I = None
    try:
        S = DR.long("가격10년_공매도")
        S["결제일"] = pd.to_datetime(S["결제일"])
    except Exception:  # noqa: BLE001
        S = None
    for t, d in cases:
        r = {"종목": t, "날짜": d.date()}
        if I is not None:
            x = I[(I["ticker"] == t) & (I["분기말"] + pd.Timedelta(days=45) <= d)].sort_values("분기말")
            if len(x) >= 2:
                a, b = x.iloc[-2], x.iloc[-1]
                r["13F 분기말"] = b["분기말"].date()
                r["13F 보유 변화 %"] = (b["보유주식"] / a["보유주식"] - 1) * 100 if a["보유주식"] else np.nan
                r["13F 기관 수 변화"] = b["기관수"] - a["기관수"]
        if S is not None:
            x = S[(S["ticker"] == t) & (S["결제일"] + pd.Timedelta(days=10) <= d)].sort_values("결제일")
            if len(x):
                b = x.iloc[-1]
                r["공매도 결제일"] = b["결제일"].date()
                r["커버 일수"] = b["커버일수"]
                r["공매도 잔고 변화 %"] = (b["공매도주식"] / b["전기공매도주식"] - 1) * 100 if b["전기공매도주식"] else np.nan
        rows.append(r)
    return pd.DataFrame(rows)


# ───────────── 보고서 ─────────────
import matplotlib.pyplot as plt  # noqa: E402

LW, LH, LM = 11.69, 8.27, 0.75     # 가로 A4, 여백
INK, GREY, LINE, ON, BAND = "#111827", "#6b7280", "#d1d5db", "#7c3aed", "#f3f4f6"
FS = 7.2


class LPage:
    def __init__(self, title, sub):
        self.fig = plt.figure(figsize=(LW, LH))
        self.fig.patches.append(plt.Rectangle((0, 1 - 0.6 / LH), 1, 0.6 / LH, transform=self.fig.transFigure, color=ON))
        self.t(LM, 0.22, title, color="white", weight="bold", size=10)
        self.t(LM, 0.43, sub, color="white", size=8)
        self.y = 0.9

    def t(self, x, y, s, size=FS, color=INK, weight="normal", ha="left"):
        self.fig.text(x / LW, 1 - y / LH, s, fontsize=size, color=color, weight=weight, ha=ha, va="center")

    def para(self, s, gap=0.2, color=INK, weight="normal"):
        self.t(LM, self.y, s, color=color, weight=weight, size=8)
        self.y += gap

    def table(self, head, rows, widths, gap=0.165, styles=None):
        tw = LW - 2 * LM
        widths = [w * tw / sum(widths) for w in widths]
        xs = np.r_[LM, LM + np.cumsum(widths)[:-1]]
        for x, hd in zip(xs, head):
            self.t(x + 0.03, self.y, hd, weight="bold", color=GREY)
        self.y += 0.09
        self.fig.add_artist(plt.Line2D([LM / LW, 1 - LM / LW], [1 - self.y / LH] * 2, color=INK, lw=0.6))
        self.y += gap * 0.6
        for i, r in enumerate(rows):
            if i % 2:
                self.fig.patches.append(plt.Rectangle((LM / LW, 1 - (self.y + gap / 2) / LH), 1 - 2 * LM / LW, gap / LH,
                                                      transform=self.fig.transFigure, color=BAND, zorder=0))
            for j, (x, val) in enumerate(zip(xs, r)):
                st = styles[i][j] if styles and styles[i][j] else {}
                self.t(x + 0.03, self.y, val, **st)
            self.y += gap

    def foot(self, s):
        import textwrap
        ls = textwrap.wrap(s, 150)
        for i, line in enumerate(ls):
            self.t(LM, LH - 0.3 - 0.16 * (len(ls) - 1 - i), line, color=GREY, size=7)

    def save(self, path):
        self.fig.savefig(path)
        plt.close(self.fig)
        return path


def reg_s(r):
    tw = r.get("같은 신호")
    if isinstance(tw, str) and tw:
        return "=" + NAME[tw][:8]
    return f1(r.get("회귀 t"), 1, True)


def grp_s(r):
    g = r.get("무리")
    return "—" if g is None or g != g else str(int(g))


def f1(x, d=1, sign=False):
    if x is None or x != x:
        return "—"
    return f"{x:+.{d}f}" if sign else f"{x:.{d}f}"


def build_pdf(out, cases, CASE, T, PHI, info, VAL, FLOW, PX, SHARE, mk_keys):
    from pypdf import PdfWriter
    pages = []
    meta = {m["키"]: m for m in M}
    names = [t for t, _ in cases]
    # 1 요약
    pg = LPage("급등 종목 사전 신호 검증", f"표준 기법 {len(M)}개 · 사례 {len(cases)}개 · 미국 유니버스 {info['종목']}종목 "
               f"{info['시작']:%Y-%m-%d}~{info['끝']:%Y-%m-%d} · 신호 다음 날 시가에 사서 {HOLD}거래일 뒤")
    pg.para("사례(기준일 = 그날 종가에 샀다고 봄)", weight="bold")
    rows = []
    for t, d in cases:
        c = PX[t]
        n_on = int(CASE[t]["당일"].sum())
        n_pre = int((CASE[t]["당일"] | CASE[t]["앞"]).sum())
        rows.append([t, f"{d:%Y-%m-%d}", f1(c[d], 2), f"{c.index[-1]:%m/%d}", f1(c.iloc[-1], 2), f1((c.iloc[-1] / c[d] - 1) * 100, 1, True),
                     str(n_on), str(n_pre), f1((c[d] / c.loc[:d].iloc[-252:].max() - 1) * 100, 1, True)])
    pg.table(["종목", "기준일", "그날 종가", "마지막 날", "종가", "그 뒤 %", "당일 켜진 수", "앞 10일~당일 켜진 수", "52주 최고 대비 %"],
             rows, [0.7, 1, 0.9, 0.8, 0.8, 0.8, 1, 1.4, 1.2])
    pg.y += 0.15
    pg.para("네 종목 모두(또는 셋 이상) 기준일 앞 10거래일~당일에 켜진 기법", weight="bold")
    allk = [k for k in meta if k not in mk_keys]
    cnt = pd.Series({k: sum(bool(CASE[t].loc[k, "당일"] or CASE[t].loc[k, "앞"]) for t in names) for k in allk})
    top = cnt[cnt >= max(3, len(names) - 1)].index.tolist()
    top = sorted(top, key=lambda k: (-cnt[k], -(T.loc[k, "단순 t"] if k in T.index and T.loc[k, "단순 t"] == T.loc[k, "단순 t"] else -99)))
    rows, sty = [], []
    for k in top[:22]:
        r = T.loc[k] if k in T.index else pd.Series(dtype=float)
        rows.append([meta[k]["이름"][:22], meta[k]["출처"][:24], meta[k]["센터"], f"{cnt[k]}/{len(names)}",
                     f1(r.get("켜진 비율 %"), 1), f1(r.get("20일 초과 %"), 2, True), f1(r.get("단순 t"), 1, True),
                     reg_s(r), grp_s(r)])
        sty.append([None] * 5 + [{"color": "#b91c1c" if (r.get("20일 초과 %") or 0) > 0 else "#1d4ed8"}, None, None, None])
    pg.table(["기법", "출처", "센터", "켜진 사례", "10년 켜진 비율 %", "20일 초과 %", "t값", "함께 넣은 t값", "무리"], rows,
             [2.4, 2.2, 0.6, 0.8, 1.1, 1.0, 0.7, 1.0, 0.6], styles=sty)
    pg.foot("초과 % = 같은 날 유니버스 평균을 뺀 20거래일 수익률(시장 반등 덕을 뺌). t값 = 날짜로 묶어 계산, 2 이상이면 우연으로 보기 어려움. "
            "함께 넣은 t값 = 다른 기법을 모두 같이 넣은 회귀에서 남는 효과. 무리 = 같이 켜지는 기법 묶음(같은 번호는 사실상 같은 신호).")
    pages.append(pg.save(os.path.join(out, "p1.pdf")))
    # 2 그림: 종목마다 6개월 종가 + 날마다 켜진 기법 수
    fig = plt.figure(figsize=(LW, LH))
    fig.patches.append(plt.Rectangle((0, 1 - 0.6 / LH), 1, 0.6 / LH, transform=fig.transFigure, color=ON))
    fig.text(LM / LW, 1 - 0.3 / LH, "종가(선)와 날마다 켜진 기법 수(막대) · 세로선 = 기준일", color="white", weight="bold", fontsize=10, va="center")
    n = len(cases)
    cols = 2 if n > 1 else 1
    rws = int(np.ceil(n / cols))
    gs = fig.add_gridspec(rws, cols, left=LM / LW, right=1 - LM / LW, top=1 - 1.0 / LH, bottom=0.9 / LH, hspace=0.45, wspace=0.25)
    for i, (t, d) in enumerate(cases):
        ax = fig.add_subplot(gs[i // cols, i % cols])
        c = PX[t].iloc[-130:]
        k = SHARE[t].reindex(c.index).fillna(0)
        ax.bar(c.index, k, color="#c4b5fd", width=1.0)
        ax.set_ylabel("켜진 수", fontsize=7, color=GREY)
        ax2 = ax.twinx()
        ax2.plot(c.index, c.values, color=INK, lw=1.2)
        ax2.axvline(d, color="#dc2626", lw=1)
        ax.set_title(f"{t} · 기준일 {d:%m/%d}", fontsize=9, loc="left")
        for a in (ax, ax2):
            a.tick_params(labelsize=7)
            for s in ("top",):
                a.spines[s].set_visible(False)
    pages.append(os.path.join(out, "p2.pdf"))
    fig.savefig(pages[-1])
    plt.close(fig)
    # 3~ 전체 표
    def cell(t, k):
        x = CASE[t].loc[k]
        if x["당일"]:
            s = "당일"
        elif x["앞"]:
            s = x["앞 날짜"]
        elif x["뒤"]:
            s = x["뒤 날짜"] + "(뒤)"
        else:
            return "—", None
        sh = x["유니버스 %"]
        return (f"{s} ({sh:.0f}%)" if sh == sh else s), {"color": ON, "weight": "bold"} if (x["당일"] or x["앞"]) else {"color": GREY}
    order = sorted([k for k in meta], key=lambda k: (k in mk_keys, -sum(bool(CASE[t].loc[k, "당일"] or CASE[t].loc[k, "앞"]) for t in names),
                                                     meta[k]["센터"], meta[k]["이름"]))
    per = 40
    for p in range(0, len(order), per):
        pg = LPage(f"전체 기법 표 ({p + 1}~{min(p + per, len(order))} / {len(order)})",
                   "칸: 켜진 날(기준일 앞 10거래일~당일, 보라) · (뒤) = 기준일 뒤 1~2거래일에만 켜짐 · 괄호 = 그날 유니버스에서 같이 켜진 종목 비율")
        rows, sty = [], []
        for k in order[p:p + per]:
            m = meta[k]
            r = T.loc[k] if k in T.index else pd.Series(dtype=float)
            cs = [cell(t, k) for t in names]
            rows.append([m["이름"][:20], m["출처"][:26], m["센터"]] + [c_[0] for c_ in cs] +
                        [f1(r.get("켜진 비율 %"), 1), f1(r.get("20일 초과 %"), 2, True), f1(r.get("단순 t"), 1, True),
                         reg_s(r), grp_s(r)])
            sty.append([None, {"color": GREY}, None] + [c_[1] for c_ in cs] + [None] * 5)
        pg.table(["기법", "출처", "센터"] + names + ["켜진 %", "초과 %", "t", "함께 t", "무리"], rows,
                 [2.0, 2.1, 0.5] + [1.05] * len(names) + [0.6, 0.6, 0.45, 0.55, 0.45], styles=sty, gap=0.16)
        pages.append(pg.save(os.path.join(out, f"p3_{p}.pdf")))
    # 교란: 무리 목록 + 상관 높은 짝
    pg = LPage("신호끼리 교란 확인", "① 같이 켜지는 정도(파이 계수, 0~1) ② 무리 = 계층 군집(평균 연결, 1 − 파이 ≤ 0.5) ③ 다른 기법과 함께 넣은 회귀")
    pg.para("같이 켜지는 짝(파이 0.5 이상) — 둘 중 하나만 세어야 함", weight="bold")
    pairs = []
    ks = PHI.index.tolist()
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            v = PHI.iloc[i, j]
            if v >= 0.5:
                pairs.append((v, ks[i], ks[j]))
    pairs.sort(reverse=True)
    rows = [[NAME[a][:24], NAME[b][:24], f"{v:.2f}"] for v, a, b in pairs[:26]]
    pg.table(["기법 1", "기법 2", "파이"], rows or [["없음", "", ""]], [3, 3, 0.8])
    pg.y += 0.1
    pg.para("무리별 기법", weight="bold")
    g = T["무리"].dropna()
    for gid, ks_ in g.groupby(g).groups.items():
        line = f"무리 {int(gid)}: " + " · ".join(NAME[k] for k in ks_)
        pg.para(line[:150], gap=0.18)
        if pg.y > LH - 0.8:
            break
    pg.foot("파이 = 두 신호의 0/1 상관(Yule, 1912). 회귀 = 최소제곱, 표준오차는 날짜로 묶음(같은 날 여러 종목). 판정 없음, 숫자만.")
    pages.append(pg.save(os.path.join(out, "p4.pdf")))
    # 밸류·수급 값
    pg = LPage("기준일에 알 수 있었던 밸류·수급 값", "그날까지 공시된 분기만(밸류), 13F는 분기말 + 45일, 공매도는 결제일 + 10일 뒤부터 안다고 봄")
    VN = {"V03": "매출 증가율 %", "V04": "영업이익률 %", "V08": "총이익 ÷ 총자산 %", "V09": "잉여현금흐름 수익률 %",
          "V10": "피오트로스키 F점수", "V11": "예상 밖 이익(SUE)"}
    if len(VAL):
        rows = [[r["종목"], str(r["날짜"]), f"{r['번호']} {VN.get(r['번호'], '')}", f1(r["값"], 2), f1(r["유니버스 백분위"], 0),
                 f1(r["유니버스 중앙값"], 2), "값이 비정상(자료 확인 필요)" if r["번호"] == "V09" and abs(r["값"]) > 50 else ""]
                for _, r in VAL.iterrows()]
        pg.table(["종목", "날짜", "지표", "값", "유니버스 백분위", "유니버스 중앙값", "비고"], rows, [0.8, 1, 2.4, 0.9, 1.1, 1.1, 2.0], gap=0.15)
    pg.y += 0.15
    if len(FLOW):
        cols = [c_ for c_ in FLOW.columns]
        rows = [[str(r.get(c_, "")) if not isinstance(r.get(c_), float) else f1(r.get(c_), 1, c_.endswith("%"))
                 for c_ in cols] for _, r in FLOW.iterrows()]
        pg.table(cols, rows, [1] * len(cols))
    pg.y += 0.15
    pg.para("자료가 없어 날짜로 확인하지 못한 기법(수집 허락이 필요함)", weight="bold")
    for s in ["뉴스·공시 사건(수주·실적 발표 반응) — Chan, 2003 · Tetlock, 2007", "내부자 매수(SEC 서식 4) — Seyhun, 1986 · Lakonishok·Lee, 2001",
              "옵션 이상 거래(콜 거래량·풋콜 비율 종목별) — Pan·Poteshman, 2006", "애널리스트 의견·목표가 상향 — Womack, 1996",
              "실적 예상치 상향(컨센서스 수정) — Chan·Jegadeesh·Lakonishok, 1996", "공매도 잔고 급감·숏 스퀴즈 — Asquith·Pathak·Ritter, 2005(결제일 2주 간격이라 위 표만)"]:
        pg.para("· " + s, gap=0.19)
    pg.foot("계산: analysis/verify/surge_signals.py (깃허브 검증 칸 '급등 신호'), 지표 = TA-Lib 기본값. 자료: 드라이브 1_data 가격10년 파일들.")
    pages.append(pg.save(os.path.join(out, "p5.pdf")))
    w = PdfWriter()
    for p in pages:
        w.append(p)
    day = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d")
    path = os.path.join(out, f"{day}_급등신호_{'_'.join(names)}.pdf")
    w.write(path)
    for p in pages:
        os.remove(p)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="BE:2026-11-25,PLTR:auto,MU:auto,MRVL:auto")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    O, H, L, C, V = (DR.wide(f"가격10년_{k}") for k in ("시가", "고가", "저가", "종가", "거래량"))
    MK = DR.wide("가격10년_시장지표")
    u = DR.long("가격10년_유니버스", dtype=str)
    us = [t for t in u[(u["구분"] == "개별주") & (u["시장"] == "미국")]["yfinance 티커"].dropna() if t in C]
    want = [x.split(":") for x in a.cases.split(",") if x.strip()]
    names = [w[0].strip() for w in want]
    for t in names:
        if t not in C:
            print(f"[없음] {t}: 드라이브 가격10년_종가에 없음")
    names = [t for t in names if t in C]
    pool = list(dict.fromkeys(us + names))
    print(f"미국 개별주 {len(us)}개 + 사례 {names}")
    XS = cross_section(C, pool)
    MS = market_signals(MK, C.index)
    mk_keys = [k[0] for k in MKT]
    SIG, PX = {}, {}
    for t in pool:
        o, h, l, c, v = prep(O, H, L, C, V, t)
        if len(c) < 260:
            continue
        D = one(o, h, l, c, v)
        for k, X in XS.items():
            D[k] = X[t].reindex(D.index).fillna(False).astype(bool).values if t in X else False
        for k in mk_keys:
            D[k] = MS[k].reindex(D.index).fillna(False).values if k in MS else False
        SIG[t] = D[[m["키"] for m in M]]
        PX[t] = c
    print(f"신호 계산 종목 {len(SIG)}개, 기법 {len(M)}개")
    # 사례
    cases = []
    for w in want:
        t = w[0].strip()
        if t not in SIG:
            continue
        c = PX[t]
        d = auto_date(c) if (len(w) < 2 or w[1].strip() == "auto") else c.index[c.index.get_indexer([pd.Timestamp(w[1])], method="pad")[0]]
        print(f"[기준일] {t} {d:%Y-%m-%d} 종가 {c[d]:.2f} (최근 30거래일 최저 종가일 {auto_date(c):%Y-%m-%d}) → 마지막 {c.index[-1]:%Y-%m-%d} {c.iloc[-1]:.2f} "
              f"({(c.iloc[-1] / c[d] - 1) * 100:+.1f}%)")
        cases.append((t, d))
    # 유니버스에서 같은 날 같이 켜진 비율
    allon = {}
    for t in us:
        if t in SIG:
            allon[t] = SIG[t]
    CASE, SHARE = {}, {}
    for t, d in cases:
        S = SIG[t]
        i = S.index.get_loc(d)
        pre = S.iloc[max(0, i - BEFORE):i]
        post = S.iloc[i + 1:i + 1 + AFTER]
        rows = {}
        U = pd.DataFrame({x: allon[x].loc[d] for x in allon if d in allon[x].index})
        shr = U.astype(float).mean(axis=1) * 100
        for k in S.columns:
            share = shr.get(k, np.nan)
            pd_ = pre.index[pre[k].values]
            po = post.index[post[k].values]
            rows[k] = {"당일": bool(S.iloc[i][k]), "앞": len(pd_) > 0, "앞 날짜": f"{pd_[-1]:%m/%d}" if len(pd_) else "",
                       "뒤": len(po) > 0, "뒤 날짜": f"{po[0]:%m/%d}" if len(po) else "", "유니버스 %": share}
        CASE[t] = pd.DataFrame(rows).T
        SHARE[t] = S.drop(columns=mk_keys).sum(axis=1)
        print(f"\n[{t} {d:%Y-%m-%d}] 당일 켜진 기법: " + ", ".join(NAME[k] for k in S.columns if S.loc[d, k]))
    T, PHI, info = backtest(SIG, C, O, us, mk_keys)
    print("\n10년 성적:", info)
    VAL = value_at(cases, C, us)
    FLOW = flow_at(cases)
    # 표 저장(csv)
    full = pd.DataFrame(M).set_index("키").join(T)
    for t, _ in cases:
        full[t] = [("당일" if CASE[t].loc[k, "당일"] else CASE[t].loc[k, "앞 날짜"] or (CASE[t].loc[k, "뒤 날짜"] + "(뒤)" if CASE[t].loc[k, "뒤"] else ""))
                   for k in full.index]
    day = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d")
    full.to_csv(os.path.join(a.out, f"{day}_급등신호_표.csv"), encoding="utf-8-sig")
    PHI.to_csv(os.path.join(a.out, f"{day}_급등신호_파이.csv"), encoding="utf-8-sig")
    pd.set_option("display.width", 300)
    pd.set_option("display.max_rows", 300)
    print(full.drop(columns=["조건"]).round(2).to_string())
    print(VAL.to_string())
    print(FLOW.to_string())
    print(build_pdf(a.out, cases, CASE, T, PHI, info, VAL, FLOW, PX, SHARE, mk_keys))


if __name__ == "__main__":
    main()
