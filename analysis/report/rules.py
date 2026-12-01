"""보고서 공용: 그날 의미 있는 것을 고르는 세 규칙과 숫자 쓰기 (의장 12/1 10:55 대책, 12:54 허락).

규칙 1 상태 변화: 전 거래일과 오늘의 상태(켜짐·꺼짐, 강함·약함, 부호)가 다름.
규칙 2 10년 극단: 오늘 값이 자기 지난 10년 기록의 하위 5% 또는 상위 5% 안(백분위).
규칙 3 큰 움직임: 오늘 변화가 자기 지난 1년 변화 표준편차의 2배를 넘음.
"""
import math

import numpy as np
import pandas as pd

EXT, MOVE_K = 5, 2.0


def fmt(v, d=1, plus=False):
    if isinstance(v, str):
        return v
    if v is None or (isinstance(v, float) and math.isnan(v)) or pd.isna(v):
        return "–"
    s = f"{v:+,.{d}f}" if plus else f"{v:,.{d}f}"
    return s.replace("-", "−")


def pctile(s, day=None):
    """→ (백분위 0~100, 10년 최저, 최고, 자료 햇수). 자료 250개 미만이면 None들."""
    s = s.dropna()
    if day is not None:
        s = s[s.index <= day]
    if not len(s):
        return None, None, None, None
    w = s[s.index > s.index[-1] - pd.Timedelta(days=3652)]
    if len(w) < 250:
        return None, None, None, None
    return float((w <= w.iloc[-1]).mean() * 100), float(w.min()), float(w.max()), (w.index[-1] - w.index[0]).days / 365.25


def extreme(pct):
    """규칙 2: 'low' / 'high' / None, 그리고 보여 줄 % (1 이상 정수)"""
    if pct is None:
        return None, None
    if pct <= EXT:
        return "low", max(1, math.ceil(pct))
    if pct >= 100 - EXT:
        return "high", max(1, math.ceil(100 - pct))
    return None, None


def period(yrs):
    return "10년" if yrs is None or yrs >= 9.5 else f"{yrs:.1f}년(자료가 있는 기간)"


def big_move(ch):
    """규칙 3: 변화 시계열 ch(마지막 = 오늘) → 표준편차 배수(넘으면) 또는 None"""
    ch = ch.dropna()
    if len(ch) < 120:
        return None
    sd = ch.iloc[-253:-1].std()
    if not sd or np.isnan(sd):
        return None
    k = abs(ch.iloc[-1]) / sd
    return k if k > MOVE_K else None


def drop_last(X):
    """종목마다 마지막 값 하나를 지움 → '전 거래일' 기준 표를 만들 때 씀(시장마다 마지막 날이 달라서 칸별로)"""
    X = X.copy()
    for c in X.columns:
        i = X[c].last_valid_index()
        if i is not None:
            X.loc[i, c] = np.nan
    return X


def updown(v):
    """한국 관례: 오름 빨강, 내림 파랑(의장 11/27)"""
    if v is None or pd.isna(v) or v == 0:
        return None
    return {"color": "#e0313b" if v > 0 else "#1f5fd6"}
