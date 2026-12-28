"""예즈추 부장 채점 (대표님 12/27 23:50 "확률로 채점", 12/28 13:52 "고치라고 모두 고쳐").
자료: 드라이브 1_data/예즈추_채점.parquet (기업·티커·쓴 날·채점 대상·조건·기준일·확률·식·결과·점수). 바깥 요청 없음.
- 식이 있는 줄(주가로만 가리는 가설)은 Run workflow 때마다 사본의 종가로 코드가 가림. 기준일이 지나고 그날 종가가 있을 때만.
- 식이 없는 줄(실적·콜·통계)은 클로드가 드라이브 파일의 결과(1 맞음, 0 틀림)를 채움. 코드는 쓰인 값을 그대로 보여 줌.
- 점수 = (확률 − 결과)²: 0에 가까울수록 잘 맞힘.
식 모양: 종가>X · 종가<X · 최고>X(쓴 날~기준일 사이 한 번이라도 넘으면) · A/B>X(두 주가 나눈 값) · 하루>B(그날 하루 수익률이 B보다 높음) · 수익률<B|시작날(시작날~기준일)"""
import os
import re

import pandas as pd


def _at(s, d):
    """d날 또는 그 앞 마지막 거래일 종가. 아직 d까지 종가가 없으면 None"""
    s = s.dropna()
    if not len(s) or s.index.max() < d:
        return None
    return s[s.index <= d]


def judge(x, price):
    """한 줄을 가림 → 1(맞음)·0(틀림)·None(아직 또는 식 없음)"""
    m = re.fullmatch(r"(종가|최고|하루|수익률|[\w.]+/[\w.]+)([<>])([\w.\-]+)(?:\|([\d-]+))?", str(x.식 or ""))
    if not m:
        return None
    k, op, v, since = m.groups()
    d = pd.Timestamp(x.기준일)
    big = (lambda a, b: a > b) if op == ">" else (lambda a, b: a < b)   # noqa: E731
    try:
        s = _at(price(x.티커), d)
        if k == "최고":
            s0 = price(x.티커).dropna()
            hit = (s0[(s0.index > pd.Timestamp(x.쓴날)) & (s0.index <= d)] > float(v)).any()
            return 1 if hit else (0 if s is not None else None)
        if s is None:
            return None
        if k == "종가":
            return int(big(s.iloc[-1], float(v)))
        if k == "하루":
            b = _at(price(v), d)
            return None if b is None else int(big(s.iloc[-1] / s.iloc[-2], b.iloc[-1] / b.iloc[-2]))
        if k == "수익률":
            b, t0 = _at(price(v), d), pd.Timestamp(since)
            r = lambda z: z.iloc[-1] / z[z.index <= t0].iloc[-1]   # noqa: E731
            return None if b is None else int(big(r(s), r(b)))
        a, b2 = k.split("/")
        sa, sb = _at(price(a), d), _at(price(b2), d)
        return None if sa is None or sb is None else int(big(sa.iloc[-1] / sb.iloc[-1], float(v)))
    except (KeyError, IndexError):   # 그 주가가 사본에 없으면 가리지 않음 (클로드가 채움)
        return None


def load(copy="사본"):
    p = os.path.join(copy, "예즈추_채점.parquet")
    return pd.read_parquet(p).rename(columns={"쓴 날": "쓴날", "채점 대상": "채점_대상"}) if os.path.exists(p) else None


def mark(tk, html, price, sc):
    """시안 '채점 후보' 상자마다 가려진 결과를 한 줄 붙임 (아직이면 붙이지 않음)"""
    if sc is None:
        return html
    for x in sc[sc["티커"] == tk].itertuples():
        r = x.결과 if pd.notna(x.결과) else judge(x, price)
        if r is None:
            continue
        at = html.find(f"채점 대상</b> : {x.채점_대상}")
        end = html.find("</div>", at)
        if at < 0 or end < 0:
            continue
        txt = f"<br><span style='font-size:12px;color:var(--mut)'>결과 : {'맞음' if int(r) else '틀림'} · 점수 {(x.확률 - int(r)) ** 2:.2f}</span>"
        html = html[:end] + txt + html[end:]
    return html
