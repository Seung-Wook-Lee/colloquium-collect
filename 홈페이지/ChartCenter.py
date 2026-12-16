"""Chart Center (블록 4) — 읽기: L(가격) → 계산: 차트 기준 표(chart) + 바닥 찾기 그래프 7장(turn_draw) + 종목 보고서(report) → 화면 조각
들어가는 것: ctx(U, L, Cl, Hi, Lo, Vo)  나오는 것: {"key": "4", "section", "card", "pages"}

[종목 보고서]
하는 일: 유니버스 50종목마다 차트 보고서 자료를 만든다. 홈페이지 차트 센터(ui/chartcenter.js)가 이 자료로 그린다.
  1. 판정  : 정의가 숫자로 정해진 것만 코드가 판정하고 출처를 붙인다 (Weinstein 단계, Wilder ADX 등).
  2. 사실  : 월봉 → 주봉 → 일봉 → 거래량 → 가격 지도 순서로 숫자를 문장에 넣는다 (해석 없이 숫자만).
  3. 기록부: 이 종목 10년에서 신호(지표 26개 + 캔들 61개, 매도 쪽 6개 + 캔들)가 난 뒤 1·3·6개월에 올랐는지 (절대 수익률).
  4. 닮은 장면: 50종목 10년에서 지금 주봉 상태와 가장 닮은 장면 20개와 그 뒤 26주 (최근접 이웃, Nakagawa 외 2018).
  5. 한계  : 지금 켜진 신호가 반대로 간 날짜·수익, 닮은 장면 중 반대로 간 수.
  6. 의견  : 코드는 의견을 쓰지 않는다. 의견/티커.md 가 있으면 '의견'으로 그대로 싣고, 없으면 비워 둔다.

자료: 홈페이지 build.py가 읽은 긴 표 L(티커·날짜·항목·값)과 유니버스 U. 다른 곳에서 받지 않는다.
대원칙: 자료가 짧거나 없으면 그 칸만 비우고(결측) 나머지는 만든다.

[바닥 찾기 그래프]
차트센터 바닥 찾기 그래프 (대표님 11/22~11/23 '변곡점 판' 그대로, 원본 app/block33/turning.py).
대표님 12/14 00:52: 기존 차트 기준은 그대로 두고 캡처 그래프 7장 추가. 2-1(닷컴 붕괴)·4-1(2000년 이평 묶음)은 독자 기준이 아니라
바로 위 그래프와 비교용 — 우리 DB가 2016년부터라 1994~2002년은 다시 그릴 수 없어, 그때 받은 그림(그림/비교_*.png)을 그대로 보여 준다.
입력 D: 날짜 색인, 칸 SPX·SPX_HIGH·SPX_LOW·QQQ·RSP·QQQ_VOL·NVDA·NVDA_HIGH·NVDA_LOW·NVDA_VOL·SPYG·BIL·IWF·IWD·MGK·MGK_HIGH·MGK_LOW
draw(D, out) → out/turn_N.png, 결과 {번호: '그림'|'결측: …'} (★대원칙: 자료가 없으면 그 그림만 비움)
"""
import base64
import json
import os
import time
import warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import talib as ta  # noqa: E402

import page as P  # noqa: E402
from 공용 import MISS, PRICE, WARN, safe  # noqa: E402

# ================= 종목 보고서
warnings.filterwarnings("ignore")


class ChartStop(Exception):
    """★안전장치 1번 (대표님 12/15 04:52): 자료가 없거나 오류가 나면 다시 시도하지 않고 멈추고, 까닭을 클로드에게 보낸다.
    (상장한 지 얼마 안 돼 자료가 짧은 종목만 비워 두고 넘어감 — 대표님 12/14 01:15)"""
HERE = os.path.dirname(os.path.abspath(__file__))
IXT = {"미국": "^NDX", "한국": "^KS200"}
IXN = {"미국": "나스닥100", "한국": "코스피200"}
HZ = (("1개월", 21), ("3개월", 63), ("6개월", 126))
ONLY_ON = {"CDLDOJI", "CDLLONGLEGGEDDOJI", "CDLRICKSHAWMAN", "CDLGRAVESTONEDOJI", "CDLDRAGONFLYDOJI"}
FEAT = ["p_w30", "w30_sl", "wh", "wm_sl", "w_rsi", "mrs", "dd52", "r13", "r4", "p_m20"]


# ---------------------------------------------------------------- 공용
def R(x, n=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if not np.isfinite(x) else round(x, n)


def ser(s, n=2):
    return [R(x, n) for x in s]


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def frames(L):
    """긴 표 → 티커별 일봉 표 (o h l c v)"""
    x = L[L["항목"].isin(["시가", "고가", "저가", "종가", "거래량"])]
    P = x.pivot_table(index=["티커", "날짜"], columns="항목", values="값", aggfunc="last")
    P = P.rename(columns={"시가": "o", "고가": "h", "저가": "l", "종가": "c", "거래량": "v"})
    out = {}
    for t, g in P.groupby(level=0):
        g = g.droplevel(0).sort_index().dropna(subset=["c"])
        for k in ("o", "h", "l"):
            g[k] = g[k].fillna(g["c"]) if k in g else g["c"]
        g["v"] = g["v"].fillna(0) if "v" in g else 0.0
        out[t] = g[["o", "h", "l", "c", "v"]].astype(float)
    return out


def agg(d, rule):
    return d.resample(rule).agg({"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna()


def opinion(t):
    """의견/티커.md : 첫 줄 '작성 YYYY-MM-DD · 자료 기준 YYYY-MM-DD', 그 아래 문단 (빈 줄로 나눔)"""
    p = os.path.join(HERE, "의견", f"{t}.md")
    if not os.path.exists(p):
        return None
    txt = open(p, encoding="utf-8").read().strip().split("\n")
    return {"meta": txt[0].strip(), "p": [s.strip() for s in "\n".join(txt[1:]).split("\n\n") if s.strip()]}


# ---------------------------------------------------------------- 닮은 장면용 주봉 특징 (50종목 전체)
def feats(d, ix):
    W = d["c"].resample("W-FRI").last().dropna()
    if len(W) < 80:
        return None
    w30 = W.rolling(30).mean()
    wm = ema(W, 12) - ema(W, 26)
    wh = wm - ema(wm, 9)
    rp = W / ix.resample("W-FRI").last().reindex(W.index).ffill()
    M = d["c"].resample("ME").last()
    f = pd.DataFrame({"p_w30": W / w30 - 1, "w30_sl": w30 / w30.shift(5) - 1, "wh": wh / W, "wm_sl": wm.diff() / W,
                      "w_rsi": pd.Series(ta.RSI(W.values, 14), index=W.index) / 100, "mrs": rp / rp.rolling(52).mean() - 1,
                      "dd52": W / W.rolling(52).max() - 1, "r13": W / W.shift(13) - 1, "r4": W / W.shift(4) - 1,
                      "p_m20": (M / M.rolling(20).mean() - 1).reindex(W.index, method="ffill")}).dropna()
    a = W.values
    n = len(a)
    for k, h in (("f1", 4), ("f3", 13), ("f6", 26)):
        f[k] = (W.shift(-h) / W - 1).reindex(f.index)
    lo = [a[i + 1:i + 27].min() / a[i] - 1 if i + 27 <= n else np.nan for i in range(n)]
    f["lo6"] = pd.Series(lo, index=W.index).reindex(f.index)
    return f


# ---------------------------------------------------------------- 신호 (지표·캔들) 와 기록부
def signals(d, W, M):
    o, h, l, c, v = (d[k].values for k in "ohlcv")
    idx = d.index
    S = lambda a: pd.Series(a, index=idx)   # noqa: E731
    C, H, Lo = d["c"], d["h"], d["l"]

    def up(a, b):
        a = a if isinstance(a, pd.Series) else S(a)
        if np.isscalar(b):
            return (a > b) & (a.shift() <= b)
        b = b if isinstance(b, pd.Series) else S(b)
        return (a > b) & (a.shift() <= b.shift())

    def dn(a, b):
        a = a if isinstance(a, pd.Series) else S(a)
        if np.isscalar(b):
            return (a < b) & (a.shift() >= b)
        b = b if isinstance(b, pd.Series) else S(b)
        return (a < b) & (a.shift() >= b.shift())
    ma = lambda n: C.rolling(n).mean()   # noqa: E731
    rsi = ta.RSI(c, 14)
    m, ms, _ = ta.MACD(c, 12, 26, 9)
    _, _, bl = ta.BBANDS(c, 20, 2, 2)
    sk, sd = ta.STOCH(h, l, c, 14, 3, 0, 3, 0)
    pdi, mdi, adx = ta.PLUS_DI(h, l, c, 14), ta.MINUS_DI(h, l, c, 14), ta.ADX(h, l, c, 14)
    sar = S(ta.SAR(h, l))
    ten = (H.rolling(9).max() + Lo.rolling(9).min()) / 2
    kij = (H.rolling(26).max() + Lo.rolling(26).min()) / 2
    top = np.maximum(((ten + kij) / 2).shift(26), ((H.rolling(52).max() + Lo.rolling(52).min()) / 2).shift(26))
    td_b, td_s = np.zeros(len(c)), np.zeros(len(c))
    for i in range(4, len(c)):
        td_b[i] = td_b[i - 1] + 1 if c[i] < c[i - 4] else 0
        td_s[i] = td_s[i - 1] + 1 if c[i] > c[i - 4] else 0

    def wk(e):   # 주봉·월봉 신호 → 그 주(달) 마지막 거래일
        out = pd.Series(False, index=idx)
        for dt in e[e].index:
            k = idx[idx <= dt]
            if len(k):
                out[k[-1]] = True
        return out
    wc = W["c"]
    wm = ema(wc, 12) - ema(wc, 26)
    sl = wm.diff()
    w30 = wc.rolling(30).mean()
    mc = M["c"]
    m5 = mc.rolling(5).mean()
    willr, cci, mfi, uo = ta.WILLR(h, l, c, 14), ta.CCI(h, l, c, 20), ta.MFI(h, l, c, v, 14), ta.ULTOSC(h, l, c)
    roc = ta.ROC(c, 12)
    bu, _, _ = ta.BBANDS(c, 20, 2, 2)
    bot = np.minimum(((ten + kij) / 2).shift(26), ((H.rolling(52).max() + Lo.rolling(52).min()) / 2).shift(26))
    # 지표마다 (매수 신호, 매도 신호) 짝. 매수 신호가 나오면 반대(매도) 신호가 나올 때까지 '매수 구간'으로 봄 (대표님 12/16 04:16)
    PAIRS = [
        ("RSI(14)", "RSI 30 상향 돌파", up(rsi, 30), "RSI 70 하향 이탈", dn(rsi, 70)),
        ("MACD 시그널", "MACD 시그널 상향 교차", up(m, ms), "MACD 시그널 하향 교차", dn(m, ms)),
        ("MACD 0선", "MACD 0선 상향 돌파", up(m, 0), "MACD 0선 하향 이탈", dn(m, 0)),
        ("스토캐스틱", "스토캐스틱 20 아래 골든크로스", up(sk, sd) & (S(sk) < 20), "스토캐스틱 80 위 데드크로스", dn(sk, sd) & (S(sk) > 80)),
        ("윌리엄스 %R", "윌리엄스 %R −80 상향", up(willr, -80), "윌리엄스 %R −20 하향", dn(willr, -20)),
        ("CCI", "CCI −100 상향", up(cci, -100), "CCI +100 하향", dn(cci, 100)),
        ("MFI", "MFI 20 상향", up(mfi, 20), "MFI 80 하향", dn(mfi, 80)),
        ("Ultimate Oscillator", "Ultimate Oscillator 30 상향", up(uo, 30), "Ultimate Oscillator 70 하향", dn(uo, 70)),
        ("DMI", "DMI +DI 상향 교차 (ADX>20)", up(pdi, mdi) & (S(adx) > 20), "DMI −DI 상향 교차 (ADX>20)", up(mdi, pdi) & (S(adx) > 20)),
        ("파라볼릭 SAR", "파라볼릭 SAR 매수 전환", (sar < Lo) & (sar.shift() > Lo.shift()), "파라볼릭 SAR 매도 전환", (sar > H) & (sar.shift() < H.shift())),
        ("볼린저 밴드", "볼린저 하단 이탈 뒤 복귀", up(c, bl), "볼린저 상단 돌파 뒤 복귀", dn(c, bu)),
        ("20일선", "20일선 상향 돌파", up(C, ma(20)), "20일선 하향 이탈", dn(C, ma(20))),
        ("50일선", "50일선 상향 돌파", up(C, ma(50)), "50일선 하향 이탈", dn(C, ma(50))),
        ("150일선", "150일선 상향 돌파", up(C, ma(150)), "150일선 하향 이탈", dn(C, ma(150))),
        ("200일선", "200일선 상향 돌파", up(C, ma(200)), "200일선 하향 이탈", dn(C, ma(200))),
        ("50/200일 교차", "골든크로스 50/200일", up(ma(50), ma(200)), "데드크로스 50/200일", dn(ma(50), ma(200))),
        ("20/60일 교차", "골든크로스 20/60일", up(ma(20), ma(60)), "데드크로스 20/60일", dn(ma(20), ma(60))),
        ("일목 구름", "일목 구름 위 돌파", up(C, top), "일목 구름 아래 이탈", dn(C, bot)),
        ("일목 전환선·기준선", "일목 전환선 > 기준선 교차", up(ten, kij), "일목 전환선 < 기준선 교차", dn(ten, kij)),
        ("TD 셋업", "TD 매수 셋업 9", S(td_b == 9), "TD 매도 셋업 9", S(td_s == 9)),
        ("돈치안 20일", "20일 신고가 돌파 (돈치안)", up(C, H.rolling(20).max().shift()), "20일 신저가 이탈 (돈치안)", dn(C, Lo.rolling(20).min().shift())),
        ("52주 고가·저가", "52주 신고가 돌파", up(C, C.rolling(252).max().shift()), "52주 신저가 이탈", dn(C, C.rolling(252).min().shift())),
        ("ROC(12)", "ROC(12) 0선 상향", up(roc, 0), "ROC(12) 0선 하향", dn(roc, 0)),
        ("주봉 MACD 기울기", "주봉 MACD 기울기 양 전환", wk((sl > 0) & (sl.shift() <= 0)), "주봉 MACD 기울기 음 전환", wk((sl < 0) & (sl.shift() >= 0))),
        ("주봉 30주선 (Weinstein)", "주봉 30주선 돌파 (선 상승, Weinstein 2단계)", wk((wc > w30) & (wc.shift() <= w30.shift()) & (w30.diff() > 0)),
         "주봉 30주선 이탈 (선 하락, Weinstein 4단계)", wk((wc < w30) & (wc.shift() >= w30.shift()) & (w30.diff() < 0))),
        ("월봉 5개월선", "월봉 5개월선 상향 돌파", wk((mc > m5) & (mc.shift() <= m5.shift())), "월봉 5개월선 하향 이탈", wk((mc < m5) & (mc.shift() >= m5.shift())))]
    B = {bk: be for _, bk, be, _, _ in PAIRS}
    Sl = {sk_: se for _, _, _, sk_, se in PAIRS}
    pairs = [(nm, bk, sk_, "지표") for nm, bk, _, sk_, _ in PAIRS]
    for f in ta.get_function_groups()["Pattern Recognition"]:
        z = getattr(ta, f)(o, h, l, c)
        if f in ONLY_ON:   # 방향이 없는 모양: TA-Lib이 늘 +100으로 표시 → '나타남'으로만 셈 (구간에는 넣지 않음)
            B[f"캔들 {f[3:]} (나타남)"] = S(z != 0)
            continue
        B[f"캔들 {f[3:]} (상승형)"] = S(z > 0)
        Sl[f"캔들 {f[3:]} (하락형)"] = S(z < 0)
        pairs.append((f"캔들 {f[3:]}", f"캔들 {f[3:]} (상승형)", f"캔들 {f[3:]} (하락형)", "캔들"))
    return B, Sl, pairs


def zones(d, B, Sl, pairs):
    """신호가 나온 날만 세지 않고, 반대 신호가 나올 때까지를 그 신호의 구간으로 셈 (대표님 12/16 04:16).
    날마다 매수 구간·매도 구간인 지표 수, 지금 구간과 시작일, 지금과 비슷한 비율이던 날의 6개월 뒤 결과"""
    idx, c = d.index, d["c"].values
    st, now = {}, []
    for nm, bk, sk_, kind in pairs:
        x = pd.Series(np.nan, index=idx)
        x[B[bk].fillna(False).astype(bool).values] = 1
        x[Sl[sk_].fillna(False).astype(bool).values] = -1
        z = x.ffill()
        st[nm] = z
        if z.notna().any() and z.iloc[-1] == z.iloc[-1]:
            k = z.values
            i = len(k) - 1
            while i > 0 and k[i - 1] == k[-1]:
                i -= 1
            now.append({"k": nm, "s": int(k[-1]), "kind": kind, "since": f"{idx[i]:%Y-%m-%d}", "sig": bk if k[-1] > 0 else sk_})
    out = {"now": now}
    for kind in ("지표", "캔들"):
        cols = [nm for nm, _, _, kd in pairs if kd == kind]
        Z = pd.DataFrame({nm: st[nm] for nm in cols})
        b, s_ = (Z == 1).sum(axis=1), (Z == -1).sum(axis=1)
        out[kind] = {"t": [f"{x:%Y-%m-%d}" for x in idx[-260:]], "b": b.values[-260:].astype(int).tolist(), "s": s_.values[-260:].astype(int).tolist()}
        if kind == "지표":
            sh = b / (b + s_).replace(0, np.nan)
            p0 = sh.iloc[-1]
            hz = 126
            ok = [i for i in range(len(sh) - hz) if sh.iloc[i] == sh.iloc[i] and abs(sh.iloc[i] - p0) <= 0.05]
            out["hist"] = {"share": R(100 * p0, 0) if p0 == p0 else None, "n": len(ok),
                           "up": R(100 * np.mean([c[i + hz] > c[i] for i in ok]), 0) if ok else None,
                           "avg": R(100 * np.mean([c[i + hz] / c[i] - 1 for i in ok]), 1) if ok else None}
    return out


def record(d, B, Sl):
    """신호 뒤 1·3·6개월 절대 수익 (같은 신호 20거래일 안 반복은 한 번)"""
    c, l, idx = d["c"].values, d["l"].values, d.index
    out = []
    for side, D, sgn in (("매수", B, 1), ("매도", Sl, -1)):
        for k, e in D.items():
            ev = e.fillna(False).astype(bool).values
            pos, keep, last = np.where(ev)[0], [], -99
            for p in pos:
                if p - last >= 20:
                    keep.append(p)
                    last = p
            r = {"k": k, "side": side, "n": len(keep), "last": f"{idx[keep[-1]]:%Y-%m-%d}" if keep else "",
                 "on": bool(ev[-5:].any())}   # 최근 5거래일 안에 켜짐 (반복 제거 전)
            for nm, hz in HZ:
                rs = np.array([c[p + hz] / c[p] - 1 for p in keep if p + hz < len(c)])
                r[nm] = [len(rs), R(100 * np.mean(rs * sgn > 0), 1) if len(rs) else None, R(100 * rs.mean(), 1) if len(rs) else None]
            dd = [l[p + 1:p + 64].min() / c[p] - 1 for p in keep if p + 63 < len(c)]
            r["dd"] = R(100 * np.mean(dd), 1) if dd else None
            r["fail"] = [] if not r["on"] else [[f"{idx[p]:%Y-%m-%d}", R(100 * (c[p + 126] / c[p] - 1), 1)] for p in keep
                         if p + 126 < len(c) and (c[p + 126] / c[p] - 1) * sgn < 0][-10:]   # 반대로 간 최근 10번
            r["all"] = [] if not r["on"] else [[f"{idx[p]:%Y-%m-%d}", R(100 * (c[p + 126] / c[p] - 1), 1)] for p in keep if p + 126 < len(c)]   # 켜진 신호의 지난 모든 사례 (한계 그래프)
            out.append(r)
    return out


# ---------------------------------------------------------------- 종목 하나
def one(t, name, mkt, d, ix, FALL, Z, rrg_q):
    rep = {"t": t, "n": name, "m": mkt, "ixn": IXN[mkt], "op": opinion(t)}
    c = d["c"]
    rep["date"] = f"{c.index[-1]:%Y-%m-%d}"
    rep["close"], rep["chg"] = R(c.iloc[-1]), R(100 * (c.iloc[-1] / c.iloc[-2] - 1), 1) if len(c) > 1 else None
    nd = 0 if mkt == "한국" else 2
    # ---- 일봉 1년 (그림)
    D = d.copy()
    for n in (20, 60, 150, 200):
        D[f"ma{n}"] = c.rolling(n).mean()
    H, Lo = D["h"], D["l"]
    ten = (H.rolling(9).max() + Lo.rolling(9).min()) / 2
    kij = (H.rolling(26).max() + Lo.rolling(26).min()) / 2
    D["sa"], D["sb"] = ((ten + kij) / 2).shift(26), ((H.rolling(52).max() + Lo.rolling(52).min()) / 2).shift(26)
    D["rsi"] = ta.RSI(c.values, 14)
    D["m"], D["ms"], D["mh"] = ta.MACD(c.values, 12, 26, 9)
    Y = D.iloc[-260:]
    rep["daily"] = {"t": [f"{x:%Y-%m-%d}" for x in Y.index], "v": ser(Y["v"], 0),
                    **{k: ser(Y[k], nd if k in "ohlc" or k.startswith(("ma", "s")) else 2)
                       for k in ["o", "h", "l", "c", "ma20", "ma60", "ma150", "ma200", "sa", "sb", "rsi", "m", "ms", "mh"]}}
    if len(d) < 300:
        rep["short"] = len(d)
        return rep
    o_, h_, l_, c_, v_ = (d[k].values for k in "ohlcv")
    W, M = agg(d, "W-FRI"), agg(d, "ME")
    wc, mc = W["c"], M["c"]
    # ---- 주봉
    w30, w10 = wc.rolling(30).mean(), wc.rolling(10).mean()
    wm = ema(wc, 12) - ema(wc, 26)
    ws = ema(wm, 9)
    rp = wc / ix.resample("W-FRI").last().reindex(wc.index).ffill()
    mrs = (rp / rp.rolling(52).mean() - 1) * 100
    Wd = W.iloc[-156:]
    rep["weekly"] = {"t": [f"{x:%Y-%m-%d}" for x in Wd.index], **{k: ser(Wd[k], nd) for k in "ohlc"},
                     "w30": ser(w30.reindex(Wd.index), nd), "w10": ser(w10.reindex(Wd.index), nd), "m": ser(wm.reindex(Wd.index)),
                     "s": ser(ws.reindex(Wd.index)), "rs": ser(mrs.reindex(Wd.index))}
    # ---- 월봉
    Mf = M.copy()
    for n in (5, 10, 20):
        Mf[f"m{n}"] = mc.rolling(n).mean()
    rep["monthly"] = {"t": [f"{x:%Y-%m}-01" for x in Mf.index], **{k: ser(Mf[k], nd) for k in ["o", "h", "l", "c", "m5", "m10", "m20"]}}
    # ---- 사실표
    F = {}
    m20 = mc.rolling(20).mean()
    F["m20"], F["m20p"] = R(m20.iloc[-1], nd), R(m20.iloc[-2], nd)
    F["m5"] = R(mc.rolling(5).mean().iloc[-1], nd)
    F["m10"] = R(mc.rolling(10).mean().iloc[-1], nd)
    F["mrsi"] = R(ta.RSI(mc.values, 14)[-1], 1)
    s30 = w30.diff()
    F["w30"], F["w30sl"] = R(w30.iloc[-1], nd), R(100 * (w30.iloc[-1] / w30.iloc[-6] - 1), 1)
    F["pw30"] = R(100 * (wc.iloc[-1] / w30.iloc[-1] - 1), 1)
    F["pw30_8"] = R(100 * (wc.iloc[-9] / w30.iloc[-9] - 1), 1) if len(wc) > 9 else None
    side = wc < w30
    F["w30side"] = "아래" if side.iloc[-1] else "위"
    F["w30run"] = int((side[::-1] == side.iloc[-1]).cumprod().sum())
    stg = None
    if np.isfinite(s30.iloc[-1]):
        upv, above = s30.iloc[-1] > 0, wc.iloc[-1] > w30.iloc[-1]
        stg = 2 if (upv and above) else 4 if (not upv and not above) else 3 if (upv and not above) else 1
    F["stage"] = stg
    wsl = wm.diff()
    sg = np.sign(wsl)
    F["wslope"] = "양" if sg.iloc[-1] > 0 else "음"
    F["wrun"] = int((sg[::-1] == sg.iloc[-1]).cumprod().sum())
    F["wturn"] = F["wrun"] == 1
    F["whist"] = [R(x) for x in (wm - ws).iloc[-2:]]
    F["wrsi"] = R(ta.RSI(wc.values, 14)[-1], 1)
    F["mrs"], F["mrs13"] = R(mrs.iloc[-1], 1), R(mrs.iloc[-14], 1) if len(mrs) > 14 else None
    for n in (20, 50, 150, 200):
        F[f"d{n}"] = R(c.rolling(n).mean().iloc[-1], nd)
    F["rsi"] = R(D["rsi"].iloc[-1], 1)
    F["macd"], F["mh"] = R(D["m"].iloc[-1]), R(D["mh"].iloc[-1])
    F["mcross"] = bool(D["mh"].iloc[-1] > 0 >= D["mh"].iloc[-2]) if len(D) > 2 else False
    F["adx"], F["pdi"], F["mdi"] = (R(x[-1], 1) for x in (ta.ADX(h_, l_, c_, 14), ta.PLUS_DI(h_, l_, c_, 14), ta.MINUS_DI(h_, l_, c_, 14)))
    bu, _, bl = ta.BBANDS(c_, 20, 2, 2)
    F["bbu"], F["bbl"] = R(bu[-1], nd), R(bl[-1], nd)
    F["atr"], F["atr1y"] = R(100 * ta.ATR(h_, l_, c_, 14)[-1] / c_[-1], 1), R(100 * ta.ATR(h_, l_, c_, 14)[-253] / c_[-253], 1)
    F["cloud"] = [R(min(D["sa"].iloc[-1], D["sb"].iloc[-1]), nd), R(max(D["sa"].iloc[-1], D["sb"].iloc[-1]), nd)]
    y1 = c.iloc[-252:]
    F["hi52"], F["hi52d"], F["lo52"], F["lo52d"] = R(y1.max(), nd), f"{y1.idxmax():%Y-%m-%d}", R(y1.min(), nd), f"{y1.idxmin():%Y-%m-%d}"
    # 거래량 (1년 안에서만: 분할 전 옛 단위가 섞인 10년 거래량은 쓰지 않음)
    r_, vv = c.diff(), d["v"]
    dv = vv.iloc[-50:][r_.iloc[-50:] < 0].sum()
    F["udv"] = R(vv.iloc[-50:][r_.iloc[-50:] > 0].sum() / dv, 2) if dv > 0 else None
    F["vx"] = R(vv.iloc[-1] / vv.iloc[-21:-1].mean(), 2) if vv.iloc[-21:-1].mean() > 0 else None
    # 가격대별 거래량 1년
    Yv = d.iloc[-252:]
    tp = ((Yv["h"] + Yv["l"] + Yv["c"]) / 3).values
    bins = np.linspace(Yv["l"].min(), Yv["h"].max(), 41)
    ib = np.clip(np.digitize(tp, bins) - 1, 0, 39)
    vol = np.bincount(ib, weights=Yv["v"].values, minlength=40)
    mids = (bins[:-1] + bins[1:]) / 2
    poc = None
    if vol.sum() > 0:
        order, acc, va = np.argsort(vol)[::-1], 0, []
        for i in order:
            acc += vol[i]
            va.append(i)
            if acc >= 0.7 * vol.sum():
                break
        poc = R(mids[vol.argmax()], nd)
        rep["vp"] = {"p": ser(mids, nd), "v": ser(vol / vol.max() * 100, 1), "poc": poc, "val": R(mids[min(va)], nd), "vah": R(mids[max(va)], nd)}
    F["poc"] = poc
    # ---- 가격 지도: 1년 스윙(앞뒤 10거래일), 이동평균, 피보나치(2년 최저 → 그 뒤 최고), POC, 메우지 않은 갭
    lv = []
    n = len(d)
    for i in range(max(10, n - 252), n - 10):
        if h_[i] == h_[i - 10:i + 11].max():
            lv.append([R(h_[i], nd), f"고점 {d.index[i]:%m/%d}"])
        if l_[i] == l_[i - 10:i + 11].min():
            lv.append([R(l_[i], nd), f"저점 {d.index[i]:%m/%d}"])
    lv += [[F["w30"], "30주선"], [F["d150"], "150일선"], [F["d200"], "200일선"], [F["d50"], "50일선"]]
    lo_i = c.iloc[-504:].idxmin()
    hi_i = c.loc[lo_i:].idxmax()
    a, b = c[lo_i], c[hi_i]
    if b > a * 1.15:
        for rr in (0.382, 0.5, 0.618):
            lv.append([R(b - (b - a) * rr, nd), f"피보나치 {rr * 100:.1f}%"])
    if poc:
        lv.append([poc, "거래 밀집(POC)"])
    gaps = []
    for i in range(max(1, n - 252), n):
        if l_[i] > h_[i - 1] and (i == n - 1 or l_[i:].min() > h_[i - 1]):
            gaps.append([f"{d.index[i]:%Y-%m-%d}", R(h_[i - 1], nd), R(l_[i], nd), "상승 갭"])
        if h_[i] < l_[i - 1] and (i == n - 1 or h_[i:].max() < l_[i - 1]):
            gaps.append([f"{d.index[i]:%Y-%m-%d}", R(h_[i], nd), R(l_[i - 1], nd), "하락 갭"])
    for g in gaps[-4:]:
        lv.append([g[1] if g[3] == "하락 갭" else g[2], f"{g[3]} {g[0][5:].replace('-', '/')}"])
    px0 = c_[-1]
    lv = [x for x in lv if x[0]]
    above = sorted([x for x in lv if x[0] > px0 * 1.002], key=lambda x: x[0])[:4]
    below = sorted([x for x in lv if x[0] < px0 * 0.998], key=lambda x: -x[0])[:4]
    rep["levels"] = {"up": [[p, nm, R(100 * (p / px0 - 1), 1)] for p, nm in above], "dn": [[p, nm, R(100 * (p / px0 - 1), 1)] for p, nm in below]}
    rep["gaps"] = gaps[-4:]
    # ---- 판정 (정의가 숫자로 정해진 것만, 출처)
    V = []
    fm = lambda x: "—" if x is None else (f"{x:,.0f}" if nd == 0 else f"{x:,.2f}")   # noqa: E731  한국 원 단위는 정수
    lt = "상승" if (F["m20"] and F["m20p"] and F["m20"] > F["m20p"] and px0 > F["m20"]) else "하락" if (F["m20"] and F["m20p"] and F["m20"] < F["m20p"] and px0 < F["m20"]) else "혼조"
    V.append(["장기 추세 (월봉)", lt, "up" if lt == "상승" else "dn" if lt == "하락" else "nt",
              f"20개월선 {fm(F['m20p'])}→{fm(F['m20'])}, 종가 {'위' if px0 > (F['m20'] or 0) else '아래'} (Murphy: 장기 이동평균의 방향과 위치)"])
    SN = {1: "1단계 · 바닥 다지기", 2: "2단계 · 상승", 3: "3단계 · 천장 다지기", 4: "4단계 · 하락"}
    if stg:
        V.append(["중기 단계 (주봉)", SN[stg], "up" if stg == 2 else "dn" if stg == 4 else "nt",
                  f"30주선 5주 {F['w30sl']:+.1f}%, 종가가 선 {F['w30side']} {F['w30run']}주째 (Weinstein 1988)"])
    V.append(["30주선 거리", f"{F['pw30']:+.1f}%", "nt", f"8주 전 {F['pw30_8']:+.1f}%" if F["pw30_8"] is not None else ""])
    ad = F["adx"] or 0
    V.append(["추세 강도 (일봉)", "추세 없음" if ad < 20 else ("상승 추세" if (F["pdi"] or 0) > (F["mdi"] or 0) else "하락 추세") + (" · 강함" if ad >= 25 else ""),
              "nt" if ad < 20 else ("up" if (F["pdi"] or 0) > (F["mdi"] or 0) else "dn"),
              f"ADX {F['adx']} ({'20 미만' if ad < 20 else '20 이상'}), +DI {F['pdi']} · −DI {F['mdi']} (Wilder 1978)"])
    V.append(["주봉 모멘텀", ("이번 주 상승 전환" if F["wslope"] == "양" else "이번 주 하락 전환") if F["wturn"] else f"{'상승' if F['wslope'] == '양' else '하락'} {F['wrun']}주째",
              "up" if F["wslope"] == "양" else "dn", "주봉 MACD(12·26·9) 기울기 (Appel)"])
    if F["mrs"] is not None:
        V.append(["상대 강도", f"{IXN[mkt]}보다 {'강함' if F['mrs'] > 0 else '약함'}", "up" if F["mrs"] > 0 else "dn",
                  f"Mansfield RS {F['mrs']:+.1f} (13주 전 {F['mrs13']:+.1f}), 0 위 = 지수보다 강함 (Weinstein)" if F["mrs13"] is not None else f"Mansfield RS {F['mrs']:+.1f}"])
    if t in rrg_q:
        qn, x_, y_ = rrg_q[t]
        V.append(["시장 안 위치", qn, {"Leading": "up", "Improving": "up", "Weakening": "dn", "Lagging": "dn"}[qn],
                  f"상대 회전 그래프 강도 {x_} · 가속 {y_} (de Kempenaer RRG, 공개 근사식)"])
    if F["udv"] is not None:
        V.append(["거래량", "상승일 우위" if F["udv"] > 1 else "하락일 우위", "up" if F["udv"] > 1 else "dn",
                  f"50일 상승일 ÷ 하락일 거래량 {F['udv']} (Granville)"])
    if poc:
        V.append(["가격대", "거래 밀집 위" if px0 > poc else "거래 밀집 아래", "up" if px0 > poc else "dn",
                  f"종가 {fm(px0)} vs 1년 POC {fm(poc)} (Steidlmayer Market Profile)"])
    rz = F["rsi"] or 50
    V.append(["일봉 RSI", "과매수 (70 이상)" if rz >= 70 else "과매도 (30 이하)" if rz <= 30 else "중립", "dn" if rz >= 70 else "up" if rz <= 30 else "nt",
              f"RSI(14) {F['rsi']} (Wilder 1978)"])
    rep["verdict"] = V
    rep["F"] = F
    # ---- 기록부
    B, Sl, pairs = signals(d, W, M)
    rec = record(d, B, Sl)
    rep["zone"] = zones(d, B, Sl, pairs)
    rep["rec"] = [r for r in rec if r["n"] >= 8 or r["on"]]
    cdl_n = lambda D: sum(1 for k in D if str(k).startswith("캔들"))   # noqa: E731
    rep["nsig"] = {"buy": len(B), "sell": len(Sl), "cdl": int(cdl_n(B) + cdl_n(Sl))}   # 몇 개 중 몇 개 켜졌는지 (대표님 12/15 21:47)
    # ---- 닮은 장면 20개
    if FALL is not None and t in set(FALL["t"]):
        now = FALL[FALL["t"] == t].index.max()
        q = Z[(FALL["t"] == t).values & (FALL.index == now)].iloc[0]
        cand = FALL.assign(dist=np.sqrt(((Z - q) ** 2).sum(axis=1)).values)
        cand = cand[cand["f6"].notna() & ~((cand["t"] == t) & (cand.index > now - pd.Timedelta(days=200)))].sort_values("dist")
        pick = []
        for dt, r in cand.iterrows():
            if any(p[1] == r["t"] and abs((p[0] - dt).days) < 120 for p in pick):
                continue
            pick.append((dt, r["t"], r))
            if len(pick) == 20:
                break
        rep["analog_pick"] = [(dt, tt) for dt, tt, _ in pick]
        rep["analog_rows"] = [{"d": f"{dt:%Y-%m-%d}", "t": tt, "r1": R(100 * r["f1"], 1), "r3": R(100 * r["f3"], 1), "r6": R(100 * r["f6"], 1),
                               "lo": R(100 * r["lo6"], 1), "yr": dt.year} for dt, tt, r in pick]
        cur = c.resample("W-FRI").last().dropna()
        rep["analog_cur"] = ser(cur.iloc[-27:] / cur.iloc[-1] * 100, 1)
    return rep


def rrg(fr, U):
    """시장마다 상대 회전 그래프 (지수 대비, 공개 근사식): RS=종목/지수, RS-Ratio=100+10·z52(RS/SMA10(RS)), RS-Mom=100+10·z52(4주 변화)"""
    out, q = {}, {}
    # 미국은 나스닥100과 S&P500 두 장 (대표님 12/15 04:17 "S&P500도 만들어서 함께")
    for key, mkt, ixt in (("미국", "미국", "^NDX"), ("미국|^GSPC", "미국", "^GSPC"), ("한국", "한국", "^KS200")):
        if ixt not in fr:
            continue
        b0 = fr[ixt]["c"].resample("W-FRI").last()
        pts = {}
        for t in U.loc[U["시장"] == mkt, "티커"]:
            if t not in fr:
                continue
            s = fr[t]["c"].resample("W-FRI").last().dropna()
            if len(s) < 80:
                continue
            rs = s / b0.reindex(s.index).ffill()
            r1 = rs / rs.rolling(10).mean()
            rr = 100 + 10 * (r1 - r1.rolling(52).mean()) / r1.rolling(52).std()
            mo = rr.diff(4)
            rm = 100 + 10 * (mo - mo.rolling(52).mean()) / mo.rolling(52).std()
            k = pd.DataFrame({"x": rr, "y": rm}).dropna().iloc[-8:]
            if not len(k):
                continue
            pts[t] = {"x": ser(k["x"], 1), "y": ser(k["y"], 1), "w": [f"{x:%m/%d}" for x in k.index]}
            x_, y_ = k["x"].iloc[-1], k["y"].iloc[-1]
            if key != mkt:
                continue
            q[t] = ("Leading" if x_ >= 100 and y_ >= 100 else "Weakening" if x_ >= 100 else "Improving" if y_ >= 100 else "Lagging", R(x_, 1), R(y_, 1))
        out[key] = pts
    return out, q


NAMES = {}


def report(U, L):
    """유니버스 50종목 보고서 자료 (JSON 문자열) + 첫 화면 칸에 쓸 요약"""
    fr = frames(L)
    U = U.copy()
    U["티커"] = U["티커"].astype(str)
    nm = dict(zip(U["티커"], U["기업이름"]))
    NAMES.update(nm)
    for m, t in IXT.items():
        if t not in fr or fr[t].empty:
            raise ChartStop(f"지수 {t} 가격 자료 없음")
    lost = [t for t in U["티커"] if t not in fr]   # 가격이 아예 없는 종목은 그 종목만 비움 (대표님 12/16 21:36)
    IX = {m: fr[t]["c"] for m, t in IXT.items()}
    parts = []
    for _, r in U.iterrows():
        t = r["티커"]
        if t in fr and r["시장"] in IX:
            f = feats(fr[t], IX[r["시장"]])
            if f is not None:
                parts.append(f.assign(t=t))
    FALL = pd.concat(parts) if parts else None
    Z = (FALL[FEAT] - FALL[FEAT].mean()) / FALL[FEAT].std() if FALL is not None else None
    RRG, rq = rrg(fr, U)
    reps, miss = [], []
    for no, (_, r) in enumerate(U.iterrows(), 1):
        t, mkt = r["티커"], r["시장"]
        base = {"no": no, "t": t, "n": r["기업이름"], "m": mkt, "e": r["구분"] == "ETF"}
        if mkt not in IX or t in lost:   # 모르는 시장·가격 없음 → 그 종목만 비움
            reps.append({**base, "none": 1})
            miss.append(f"차트 센터: {t} " + ("가격 자료 없음" if t in lost else f"모르는 시장 '{mkt}'") + " (비워 둠)")
            continue
        if len(fr[t]) < 30:   # 상장한 지 얼마 안 됨 → 비워 두고 넘어감 (대표님 12/14 01:15)
            reps.append({**base, "none": 1})
            miss.append(f"차트 센터: {t} 상장 뒤 {len(fr[t])}거래일뿐 (비워 둠)")
            continue
        try:
            rep = one(t, r["기업이름"], mkt, fr[t], IX[mkt], FALL, Z, rq)
        except Exception as e:   # noqa: BLE001   그 종목만 비우고 나머지는 계속
            reps.append({**base, "none": 1})
            miss.append(f"차트 센터: {t} 계산 오류 {type(e).__name__}: {str(e)[:200]} (비워 둠)")
            continue
        # 닮은 장면 26주 경로 → 분포 띠
        pick = rep.pop("analog_pick", [])
        paths = []
        for dt, tt in pick:
            s = fr[tt]["c"].resample("W-FRI").last().dropna()
            i = s.index.get_loc(dt)
            seg = (s.iloc[i:i + 27] / s.iloc[i] * 100).values
            if len(seg) == 27:
                paths.append(seg)
        if paths:
            P = np.array(paths)
            rows = rep.pop("analog_rows")
            for x in rows:
                x["n"] = nm.get(x["t"], x["t"])
            rep["cone"] = {**{f"p{q}": ser(np.percentile(P, q, axis=0), 1) for q in (10, 25, 50, 75, 90)},
                           "cur": rep.pop("analog_cur"), "rows": rows, "n": len(P)}
        else:
            rep.pop("analog_rows", None)
            rep.pop("analog_cur", None)
        try:   # 요약 (그래프+해석 문장). 실패해도 나머지 보고서는 그대로 (대원칙)
            ET = dict(zip(U["티커"], U["구분"] == "ETF"))
            cand = [z for z in U["티커"] if z != t and z in fr and U.set_index("티커").loc[z, "시장"] == mkt and ET[z] == ET[t] and len(fr[z]) > 260]
            cr = pd.DataFrame({z: fr[z]["c"].iloc[-260:] for z in [t] + cand}).pct_change().corr()[t].drop(t).dropna()
            peers = list(cr.sort_values(ascending=False).index[:2])
            rep["S"] = summary(t, nm[t] if mkt == "한국" else t, mkt, fr[t], fr, peers, IXT[mkt])
        except Exception as e:   # noqa: BLE001   요약만 비우고 나머지 보고서는 그대로
            miss.append(f"차트 센터: {t} 요약 오류 {type(e).__name__}: {str(e)[:200]} (요약 비워 둠)")
        rep.update(base)
        reps.append(rep)
    ok = [x for x in reps if "verdict" in x]
    summ = {"n": len(ok), "date": max((x["date"] for x in ok), default=""),
            "s2": [x["t"] if x["m"] == "미국" else x["n"] for x in ok if x["F"].get("stage") == 2],
            "turn": [x["t"] if x["m"] == "미국" else x["n"] for x in ok if x["F"].get("wturn") and x["F"].get("wslope") == "양"],
            "op": sum(1 for x in ok if x.get("op"))}
    js = json.dumps({"reps": reps, "rrg": RRG}, ensure_ascii=False, separators=(",", ":"), default=lambda o: o.item() if hasattr(o, "item") else str(o)).replace("</", "<\\/")
    return js, summ, miss


# ---------------------------------------------------------------- 요약 (대표님 12/15 04:12~04:16)
# 앞부분 요약 = 그래프와 해석 문장. 숫자 나열 금지, 주제마다 줄바꿈, 지표 이름은 색 꼬리표, 핵심 구절은 강조.
def _nice(x):
    """읽기 쉬운 어림값 (338.07 → 340, 175,200 → 175,000)"""
    if x is None or not np.isfinite(x) or x <= 0:
        return x
    step = 10 ** (np.floor(np.log10(x)) - 1) / 2
    return round(x / step) * step


def _ichi(x, freq):
    hi, lo = x["h"], x["l"]
    cv = (hi.rolling(9).max() + lo.rolling(9).min()) / 2
    bs = (hi.rolling(26).max() + lo.rolling(26).min()) / 2
    a = ((cv + bs) / 2).values
    b = ((hi.rolling(52).max() + lo.rolling(52).min()) / 2).values
    fut = pd.date_range(x.index[-1], periods=27, freq=freq)[1:]
    idx = x.index.append(fut)
    A = pd.Series(np.r_[np.full(26, np.nan), a][:len(idx)], index=idx)
    B = pd.Series(np.r_[np.full(26, np.nan), b][:len(idx)], index=idx)
    return cv, bs, A, B, x["c"].shift(-26)


def _macd(c):
    m = ema(c, 12) - ema(c, 26)
    s = ema(m, 9)
    return m, s, m - s


def _dmi(adx, pdi, mdi):
    """뜻 먼저, 그다음 지금 상태 (대표님 12/15 21:46 "DMI ADX 설명하고 무슨 의미인지 써줘야"). 기준: Wilder 1978, ADX 20."""
    K = lambda s: s   # noqa: E731
    s = ("DMI는 " + K("오르는 힘(+DI, 빨강)") + "과 " + K("내리는 힘(−DI, 파랑)") + "을 견주고, "
         + K("ADX(검정)") + "는 방향과 상관없이 추세가 얼마나 센지를 보여 줍니다. ADX가 20 위면 추세가 있다고 봅니다(Wilder).<br>")
    lead = pdi[-1] > mdi[-1]
    sg = np.sign(pdi - mdi)
    k = 0
    while k + 1 < len(sg) and sg[-1 - k] == sg[-1] and k < 400:
        k += 1
    side = "오르는 힘" if lead else "내리는 힘"
    s += (f"지금은 {K(side + '이 막 앞섰습니다')}({k}거래일 전 교차). " if k <= 10 else f"지금은 {K(side + '이 앞서 있습니다')}. ")
    up = adx[-1] > adx[-6]
    if adx[-1] < 20:
        s += "다만 ADX가 20 아래라 " + K("아직 뚜렷한 추세는 없습니다") + "."
    elif up:
        s += "ADX가 20 위에서 오르고 있어 " + K(("상승" if lead else "하락") + " 추세가 힘을 얻는 중") + "입니다."
    elif k <= 10:
        s += "ADX는 20 위에서 내려오고 있어, " + K("앞선 " + ("하락" if lead else "상승") + " 추세의 힘이 빠지는 단계") + "이고 새 추세가 자리 잡은 것은 아직 아닙니다."
    else:
        s += "ADX는 20 위에서 내려오고 있어 " + K("추세의 힘이 빠지는 중") + "입니다."
    return s


def _rsi(c, n=14):
    r = pd.Series(ta.RSI(c.values.astype(float), n), index=c.index)
    return r, r.rolling(6).mean()


def _levels(W):
    w = W.iloc[-104:]
    pts = []
    for i in range(2, len(w) - 2):
        if w["h"].iloc[i] == w["h"].iloc[i - 2:i + 3].max():
            pts.append(w["h"].iloc[i])
        if w["l"].iloc[i] == w["l"].iloc[i - 2:i + 3].min():
            pts.append(w["l"].iloc[i])
    cl = []
    for p in sorted(pts):
        if cl and p <= cl[-1][0] * 1.03:
            cl[-1].append(p)
        else:
            cl.append([p])
    return [(float(np.median(g)), len(g)) for g in cl]


def _j(w, a, b):
    """받침에 따라 조사 고르기: _j('삼성전자', '은', '는') → '삼성전자는'"""
    ch = w.strip()[-1] if w.strip() else "가"
    if "가" <= ch <= "힣":
        bat = (ord(ch) - 0xAC00) % 28 != 0
    elif ch.isdigit():
        bat = ch in "0136789"
    else:
        bat = ch.upper() in "LMNR"
    return w + (a if bat else b)


def _dt(ix):
    return [x.strftime("%Y-%m-%d") for x in ix]


def summary(t, name, mkt, d, fr, peers, ixt):
    """요약 절의 글(문단 목록)과 그래프 자료. 자료가 짧으면 None."""
    if len(d) < 400:
        return None
    K = lambda s: s                                             # noqa: E731 (04:19 강조는 머리 한 줄만)
    I = lambda s, k: ""                                         # noqa: E731
    cur = "달러" if mkt == "미국" else "원"
    fp = lambda x: (f"{_nice(x):,.0f}" if mkt == "한국" or _nice(x) >= 100 else f"{_nice(x):,.1f}") + cur   # noqa: E731
    W, M = agg(d, "W-FRI"), agg(d, "ME")
    c = float(d["c"].iloc[-1])
    cv, bs, A, B, lag = _ichi(W, "W-FRI")
    wm, wsg, wh = _macd(W["c"])
    wr, wrs = _rsi(W["c"])
    w30 = W["c"].rolling(30).mean()
    P = []
    # 0. 미국 기업·ETF: 130주선 (대표님 12/15 04:44 "강한 것들은 반드시 그 위에서 노는 경향" → 이 이야기로 풀어 감)
    w130 = W["c"].rolling(130).mean()
    t130 = None
    if mkt == "미국" and w130.notna().sum() >= 26:
        ok_ = w130.notna()
        ab = (W["c"] > w130)[ok_]
        share = float(ab.mean())
        yrs, st_ = [], []
        for dt_, v in list(ab.items()) + [(None, True)]:
            if not v:
                st_.append(dt_)
            else:
                if len(st_) >= 8:   # 두 달(8주) 넘게 아래에 머문 구간의 모든 해
                    yrs += list(range(st_[0].year, st_[-1].year + 1))
                st_ = []
        yrs = sorted(set(yrs))
        a130 = c > w130.iloc[-1]
        gap = c / w130.iloc[-1] - 1
        r130 = 0
        for v in (W["c"] > w130).iloc[::-1]:
            if v == a130:
                r130 += 1
            else:
                break
        t130 = ("상향 돌파" if a130 else "하향 이탈") if r130 <= 2 else None
        how = "거의 언제나" if share > 0.85 else "대부분" if share > 0.65 else "절반쯤" if share > 0.4 else "대부분 아래에 있었고, 위에 있었던 때는 일부"
        y0 = w130.first_valid_index().year
        grp = []
        for y in yrs:
            if grp and y == grp[-1][1] + 1:
                grp[-1][1] = y
            else:
                grp.append([y, y])
        yl = "·".join(f"{a}" if a == b else f"{a}~{b}" for a, b in grp)
        below = (f"두 달 넘게 아래로 내려가 머문 것은 {yl}년{'뿐' if len(grp) <= 2 and share > 0.65 else ''}이었습니다." if 0 < len(grp) <= 4 else
                 "두 달 넘게 아래로 내려가 머문 적이 없습니다." if not grp else "여러 해에 걸쳐 아래로 자주 내려갔습니다.")
        s = f"강한 종목은 130주선 위에서 놀고, 130주선 아래로 내려가면 큰 흐름이 꺾입니다. {_j(name, '은', '는')} 130주선이 생긴 {y0}년 이후 {how} 그 위에 있었고, {below} "
        if a130:
            s += ("지금은 130주선 위에 있지만 선에 바짝 붙어 있어, 그 선을 지지로 시험하는 자리입니다." if gap < 0.03 else
                  "지금은 130주선 조금 위에 있습니다." if gap < 0.12 else "지금은 130주선보다 한참 위에 있어 강한 자리에 있습니다.")
            if r130 <= 2:
                s += " 막 다시 올라섰습니다."
        else:
            s += "지금은 130주선 아래에 있어, 강한 종목의 자리에서 벗어나 있습니다." + (" 막 내려왔습니다." if r130 <= 2 else "")
        P.append(["130주 이동평균선", "w130", s])
    # 1. 주봉: 30주선의 과거와 지금
    x = pd.DataFrame({"r": W["c"].pct_change().shift(-1), "a": W["c"] > w30}).iloc[-156:-1].dropna()
    ra, rb = x.loc[x["a"], "r"].mean(), x.loc[~x["a"], "r"].mean()
    above = c > w30.iloc[-1]
    run = 0
    for v in (W["c"] > w30).iloc[::-1]:
        if v == above:
            run += 1
        else:
            break
    if ra > 0 > rb:
        hist = f"최근 3년 동안 {_j(name, '은', '는')} {K('30주선을 타고 갈 때는 올랐고, 30주선 아래로 내려오면 하락세')}였습니다."
    elif ra > rb:
        hist = f"최근 3년 동안 30주선 위에 있을 때가 아래에 있을 때보다 흐름이 좋았습니다."
    else:
        hist = f"최근 3년 동안은 30주선 위아래와 흐름이 잘 맞지 않았습니다."
    now = (f"지금은 {K('30주선 위')}에 있습니다" + (" — 막 올라섰습니다." if run <= 3 else ".")) if above else \
          (f"지금은 {K('30주선 아래')}에 있습니다" + (" — 막 내려왔습니다." if run <= 3 else "."))
    P.append(["150일선 · 30주선" if mkt == "미국" else "30주 이동평균선", "w30", f"{hist} {now}"])
    # 미국: 200일선 (대표님 12/15 05:02 "150일선·30주선을 제일 앞, 그다음 200일선") — 미국 기관이 가장 많이 보는 장기선
    d200 = d["c"].rolling(200).mean()
    t200, a200 = None, None
    if mkt == "미국" and d200.notna().sum() >= 60:
        a200 = c > d200.iloc[-1]
        y = pd.DataFrame({"r": d["c"].pct_change(21).shift(-21), "a": d["c"] > d200}).iloc[-756:-21].dropna()
        r_a, r_b = y.loc[y["a"], "r"].mean(), y.loc[~y["a"], "r"].mean()
        r200 = 0
        for v in (d["c"] > d200).iloc[::-1]:
            if v == a200:
                r200 += 1
            else:
                break
        t200 = ("상향 돌파" if a200 else "하향 이탈") if r200 <= 5 else None
        g200 = c / d200.iloc[-1] - 1
        h = ("최근 3년 동안 200일선 위에 있을 때는 올랐고, 아래로 내려가면 빠졌습니다." if r_a > 0 > r_b else
             "최근 3년 동안 200일선 위에 있을 때가 아래에 있을 때보다 흐름이 좋았습니다." if r_a > r_b else
             "최근 3년 동안은 200일선 위아래와 흐름이 잘 맞지 않았습니다.")
        nw = ("지금은 200일선 위에 있습니다" + (" — 막 올라섰습니다." if r200 <= 5 else ("." if g200 > 0.03 else ", 다만 선에 바짝 붙어 있습니다.")))\
            if a200 else ("지금은 200일선 아래에 있습니다" + (" — 막 내려왔습니다." if r200 <= 5 else "."))
        P.append(["200일선", "d200", f"200일선은 미국 기관이 가장 많이 보는 장기선입니다. {h} {nw}"])
    if mkt == "미국":   # 순서: 150일선·30주선 → 200일선 → 130주선
        order = {"w30": 0, "d200": 1, "w130": 2}
        P.sort(key=lambda z: order.get(z[1], 9))
    # 2. 주봉: 지지·저항과 구름대
    LV = [z for z in _levels(W) if z[1] >= 2]
    lv = min(LV, key=lambda z: abs(z[0] - c) / c - z[1] * 0.01)[0] if LV else None
    top, bot = max(A.loc[W.index[-1]], B.loc[W.index[-1]]), min(A.loc[W.index[-1]], B.loc[W.index[-1]])
    if lv:
        gap = abs(c / lv - 1)
        how = "바로 근처" if gap < 0.015 else "조금" if gap < 0.06 else "꽤" if gap < 0.15 else "한참"
        P.append(["지지선 · 저항선", "lv", f"주봉을 보면 {K(fp(lv) + ' 부근')}이 지지선이자 저항선 역할을 해 왔습니다. 지금은 그보다 {how}{'' if how == '바로 근처' else (' 위' if c > lv else ' 아래')}에 있습니다."])
    s = ""
    ok_line = cv.iloc[-1] > bs.iloc[-1]
    if c > top:
        s += f"{I('일목균형표', 'ic')}<br>{K('구름대를 뚫고 올라서 있고')}, " + ("전환선도 기준선 위에 있어 흐름이 좋습니다." if ok_line else "다만 전환선이 기준선 아래로 내려와 힘이 빠지는 중입니다.")
    else:
        s += f"{I('일목균형표', 'ic')}<br>{K('구름대는 ' + ('안에 들어와 있지만 아직 뚫고 나가지 못했습니다' if c > bot else '아직 뚫지 못했습니다'))}. " + \
             (f"그래도 {K('전환선이 기준선보다 위')}에 있어 아주 나쁜 흐름은 아닙니다." if ok_line else "전환선도 기준선 아래에 있어 아직 약합니다.")
    up_w = wm.iloc[-1] > wm.iloc[-2]
    P.append(["일목균형표", "ic", s.replace("<br>", "")])
    # 오실레이터(MACD − 시그널) 방향을 먼저 (대표님 12/15 21:45 "0을 향해 올라가고 있다, 이게 중요한 게 아닌가")
    h0, h1 = wh.iloc[-1], wh.iloc[-2]
    n_up = 0
    while n_up + 2 <= len(wh) and np.sign(wh.iloc[-1 - n_up] - wh.iloc[-2 - n_up]) == np.sign(h0 - h1) and n_up < 52:
        n_up += 1
    nwk = f"{n_up}주째 " if n_up >= 2 else ""
    if h0 > 0 >= h1:
        s = f"오실레이터가 {K('이번 주 0선 위로 올라섰습니다')}. MACD선이 시그널선을 위로 뚫었습니다."
    elif h0 < 0 <= h1:
        s = f"오실레이터가 {K('이번 주 0선 아래로 내려왔습니다')}. MACD선이 시그널선을 아래로 뚫었습니다."
    elif h0 < 0:
        s = (f"오실레이터가 0선 아래에서 {nwk}{K('0을 향해 올라오고 있습니다')}. 내려가는 힘이 줄고 있습니다." if h0 > h1 else
             f"오실레이터가 0선 아래에서 {nwk}{K('더 깊어지고 있습니다')}. 내려가는 힘이 아직 커지는 중입니다.")
    else:
        s = (f"오실레이터가 0선 위에서 {nwk}{K('커지고 있습니다')}. 오르는 힘이 붙는 중입니다." if h0 > h1 else
             f"오실레이터가 0선 위에서 {nwk}{K('줄어들고 있습니다')}. 오르는 힘이 빠지는 중입니다.")
    s += f" MACD선은 0선 {'위' if wm.iloc[-1] > 0 else '아래'}에서 {'올라가는' if up_w else '내려가는'} 중입니다."
    P.append(["주봉 MACD", "wm", s])
    # 3. 비교
    r3 = lambda z: float(fr[z]["c"].iloc[-1] / fr[z]["c"].iloc[-64] - 1)   # noqa: E731
    me = r3(t)
    pn = [p for p in peers if p in fr]
    if pn:
        pr = np.mean([r3(p) for p in pn])
        lab = "·".join(p if mkt == "미국" else NAMES.get(p, p) for p in pn)
        fall = all(fr[p]["c"].iloc[-1] < fr[p]["c"].rolling(150).mean().iloc[-1] for p in pn)
        s = f"함께 움직이는 {K(lab)}(최근 1년 하루 등락이 가장 비슷한 종목)와 비교하면, 최근 3개월 동안 {_j(name, '이', '가')} " + \
            (K("덜 빠졌습니다") if me > pr and me < 0 else K("더 올랐습니다") if me > pr else K("더 빠졌습니다") if me < 0 else K("덜 올랐습니다")) + ". " + \
            (f"{_j(lab, '은', '는')} 150일선 아래로 흘러내리는 중입니다. " if fall else "")
        s += f"{IXN[mkt]}보다는 {K('강했습니다' if me > r3(ixt) else '약했습니다')}."
        P.append(["함께 움직이는 종목과 비교", "cmp", s])
    # 4. 월봉
    m5, m20, m60 = (M["c"].rolling(n).mean() for n in (5, 20, 60))
    a, b, e = m5.iloc[-1], m20.iloc[-1], m60.iloc[-1]
    if a > b > e:
        s = f"월봉은 {K('정배열')}(5개월선 > 20개월선 > 60개월선)입니다."
    elif a < b < e:
        s = f"월봉은 {K('역배열')}입니다. 큰 흐름이 아직 아래를 향합니다."
    else:
        near = abs(a / b - 1) < 0.04 and m5.iloc[-1] > m5.iloc[-2]
        s = f"월봉은 {K('아직 정배열이 아닙니다')}." + (f" 다만 5개월선이 20개월선에 바짝 붙어 올라오고 있어 {K('곧 정배열')}이 될 수 있습니다." if near and b > e else "")
    hi, lo = d["h"].iloc[-252:].max(), d["l"].iloc[-252:].min()
    if c / hi - 1 < -0.15 and c / lo - 1 > 0.08:
        s += f"<br>최근 1년 동안 {K('크게 올랐다가 크게 떨어진 뒤')}, 바닥에서 다시 올라오는 중입니다."
    elif c / hi - 1 > -0.05:
        s += f"<br>1년 최고가 바로 아래에 있습니다."
    P.append(["월봉 이동평균", "mon", s.replace("<br>", " ")])
    # 5. 일봉
    dm, dsg, dh = _macd(d["c"])
    rising = dh.iloc[-1] > dh.iloc[-2] > dh.iloc[-3]
    falling = dh.iloc[-1] < dh.iloc[-2] < dh.iloc[-3]
    s = f"{I('일봉 MACD', 'mc')}<br>" + (K("단기적으로 슬슬 올라가고 있습니다") if rising else K("아직 꺾여 내려오고 있습니다") if falling else "방향을 정하지 못하고 있습니다") + \
        f" (0선 {'위' if dm.iloc[-1] > 0 else '아래'})."
    P.append(["일봉 MACD", "dmc", s.replace("<br>", "")])
    # 6. 보조지표
    cc = d["c"].values.astype(float)
    hh, ll, vv = d["h"].values.astype(float), d["l"].values.astype(float), d["v"].values.astype(float)
    bu, bm, bl = ta.BBANDS(cc, 20, 2, 2)
    k_, d_ = ta.STOCH(hh, ll, cc, 14, 3, 0, 3, 0)
    adx, pdi, mdi = ta.ADX(hh, ll, cc, 14), ta.PLUS_DI(hh, ll, cc, 14), ta.MINUS_DI(hh, ll, cc, 14)
    obv = ta.OBV(cc, vv)
    obm = pd.Series(obv).rolling(20).mean().values
    pb = (cc[-1] - bl[-1]) / (bu[-1] - bl[-1])
    IND = [
        ["볼린저 밴드", "bb", ("밴드 " + K("하단 가까이") + " 내려와 있고" if pb < 0.2 else "밴드 " + K("상단 가까이") + " 붙어 있고" if pb > 0.8 else "밴드 가운데 부근이고")
         + (", 밴드가 넓어져 흔들림이 큰 상태입니다." if (bu - bl)[-1] > np.nanmean((bu - bl)[-63:]) * 1.3 else ", 밴드 폭은 보통입니다.")],
        ["스토캐스틱", "st", (K("침체 구간") if k_[-1] < 20 else K("과열 구간") if k_[-1] > 80 else "중간 구간") + "이고, " + ("%K가 %D 위로 올라와 있습니다." if k_[-1] > d_[-1] else "%K가 %D 아래에 있습니다.")],
        ["DMI · ADX", "dm", _dmi(adx, pdi, mdi)],
        ["OBV", "ob", ("거래량 흐름이 " + K("가격을 받쳐 주고 있습니다") if obv[-1] > obm[-1] else "거래량 흐름은 " + K("아직 약합니다")) + "."],
    ]
    # 7. 지켜볼 것
    yh = d["h"].iloc[-504:].max()
    s = f"{K('일목 구름대(약 ' + fp(top) + ')를 뚫고 올라갈지')}" if c < top else f"{K('구름대 위(약 ' + fp(top) + ')에서 버틸지')}"
    s += f", {K(_j('지지선 ' + fp(lv), '을', '를') + ' 지킬지')}" if lv and c > lv else (f", {K(_j('저항선 ' + fp(lv), '을', '를') + ' 넘을지')}" if lv else "")
    s += " 지켜봐야 합니다."
    if c < yh * 0.9:
        s += f"<br>그 위로는 {K('예전 최고점 약 ' + fp(yh))}{'이' if _j(fp(yh), 'x', 'y')[-1] == 'x' else '가'} 다음 고비입니다."
    WATCH = s.replace("<br>", " ")
    # 그래프 자료 (주봉 2년 + 앞 26주 구름, 월봉 3년, 비교 6개월, 일봉 보조지표 6개월)
    n0 = W.index[-110]
    cut = lambda z: z[z.index >= n0]   # noqa: E731
    Wv = cut(W)
    g = {"w": {"t": _dt(Wv.index), "o": ser(Wv["o"]), "h": ser(Wv["h"]), "l": ser(Wv["l"]), "c": ser(Wv["c"]),
               "cv": ser(cut(cv)), "bs": ser(cut(bs)), "lag": ser(cut(lag)), "w30": ser(cut(w30)),
               "ta": _dt(cut(A).index), "A": ser(cut(A)), "B": ser(cut(B)),
               "m": ser(cut(wm)), "s": ser(cut(wsg)), "hs": ser(cut(wh)), "r": ser(cut(wr), 1), "rs": ser(cut(wrs), 1),
               "lv": R(lv) if lv else None}}
    Mv = M.iloc[-36:]
    g["m"] = {"t": _dt(Mv.index), "o": ser(Mv["o"]), "h": ser(Mv["h"]), "l": ser(Mv["l"]), "c": ser(Mv["c"]),
              "m5": ser(m5.iloc[-36:]), "m20": ser(m20.iloc[-36:]), "m60": ser(m60.iloc[-36:])}
    cmp = [t] + pn + [ixt]
    base = d.index[-126]
    g["c"] = {"n": [(z if mkt == "미국" else NAMES.get(z, z)) if not z.startswith("^") else IXN[mkt] for z in cmp],
              "s": [[_dt(fr[z]["c"][fr[z].index >= base].index), ser(fr[z]["c"][fr[z].index >= base] / fr[z]["c"][fr[z].index >= base].iloc[0] * 100, 1)] for z in cmp]}
    q = slice(-126, None)
    g["i"] = {"t": _dt(d.index[q]), "c": ser(cc[q]), "bu": ser(bu[q]), "bm": ser(bm[q]), "bl": ser(bl[q]), "k": ser(k_[q], 1), "d": ser(d_[q], 1),
              "adx": ser(adx[q], 1), "pdi": ser(pdi[q], 1), "mdi": ser(mdi[q], 1), "obv": ser(obv[q], 0), "obm": ser(obm[q], 0)}
    # 머리 한 줄: 가장 중요한 변화 하나만 (대표님 12/15 04:19 "META 차트 분석 : 주봉 기준 MACD 상승 전환" 처럼)
    sl_up = wm.iloc[-1] > wm.iloc[-2]            # MACD 선 기울기 (Appel)
    wturn = sl_up != (wm.iloc[-2] > wm.iloc[-3])
    if mkt == "미국" and run <= 1:
        hd = "주봉 기준 30주선 " + ("상향 돌파" if above else "하향 이탈")
    elif mkt == "미국" and t200:
        hd = "일봉 기준 200일선 " + t200
    elif wturn:
        hd = "주봉 기준 MACD " + ("상승 전환" if sl_up else "하락 전환")
    elif t130:
        hd = "주봉 기준 130주선 " + t130
    elif run <= 1:
        hd = "주봉 기준 30주선 " + ("상향 돌파" if above else "하향 이탈")
    elif c > top and (W["c"].iloc[-2] <= max(A.loc[W.index[-2]], B.loc[W.index[-2]])):
        hd = "주봉 기준 일목 구름대 상향 돌파"
    elif lv and abs(c / lv - 1) < 0.03:
        hd = f"주봉 기준 지지·저항선 {fp(lv)} 부근"
    else:
        hd = "주봉 기준 " + ("30주선 위 " if above else "30주선 아래 ") + ("MACD 상승 중" if sl_up else "MACD 하락 중")
    if mkt == "미국" and d200.notna().sum() >= 60:
        q2 = slice(-504, None)
        g["d200"] = {"t": _dt(d.index[q2]), "c": ser(d["c"].iloc[q2]), "m": ser(d200.iloc[q2]), "m150": ser(d["c"].rolling(150).mean().iloc[q2])}
    if mkt == "미국" and w130.notna().sum() >= 26:
        Wl = W.iloc[-260:]
        g["w130"] = {"t": _dt(Wl.index), "o": ser(Wl["o"]), "h": ser(Wl["h"]), "l": ser(Wl["l"]), "c": ser(Wl["c"]),
                     "m": ser(w130.iloc[-260:]), "m30": ser(w30.iloc[-260:])}
    for nm_, k_i, tx in IND:
        P.append([nm_, k_i, tx])
    g["i"].update({"dm": ser(dm.iloc[-126:]), "ds": ser(dsg.iloc[-126:]), "dh": ser(dh.iloc[-126:])})
    return {"head": hd, "p": P, "watch": WATCH, "g": g}


# ================= 차트 기준 표 (centers.py에서 옮김)
# ---------------------------------------------------------------- 차트
CHART = [("RSI(14일)", "30 이하 과매도 · 70 이상 과매수", "Wilder, 1978"),
         ("MACD(12·26·9일)", "MACD선 − 신호선, 종가 대비 % (0 위 = 위로 뚫은 상태)", "Appel, 1979"),
         ("볼린저 밴드 위치", "0 아래 = 아래 띠 아래 · 1 위 = 위 띠 위 (20일, 2표준편차)", "Bollinger, 2001"),
         ("스토캐스틱(14·3일)", "20 이하 과매도 · 80 이상 과매수", "Lane, 1950년대"),
         ("50일선 − 200일선", "50일선 ÷ 200일선 − 1, % (0 위 = 골든크로스 상태)", "Murphy, 1999"),
         ("5개월선 대비", "종가 ÷ 월봉 5개월 평균 − 1, %", ""),
         ("52주 최고가 대비", "종가 ÷ 52주 최고가 − 1, %", "George·Hwang, 2004"),
         ("12개월 모멘텀", "최근 1개월 뺀 12개월 수익률, %", "Jegadeesh·Titman, 1993"),
         ("OBV 20일 변화", "OBV 20일 변화 ÷ 20일 거래량, %", "Granville, 1963"),
         ("장기선 대비 (미국 150일·한국 120일)", "종가 ÷ 장기 이동평균 − 1, %", "Weinstein, 1988"),
         ("업종 안 순위", "같은 층 안 3달 수익률 순위 (1 = 가장 강함)", "Moskowitz·Grinblatt, 1999"),
         ("200일선 대비", "종가 ÷ 200일선 − 1, %", "Murphy, 1999")]


def _chart_rsi(c, n=14):
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def _chart_one(c, h, l, v, kr):
    c = c.dropna()
    h, l, v = h.reindex(c.index).fillna(c), l.reindex(c.index).fillna(c), v.reindex(c.index)
    if len(c) < 30:
        return {}
    o = {"RSI(14일)": _chart_rsi(c).iloc[-1]}
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    o["MACD(12·26·9일)"] = (macd - macd.ewm(span=9, adjust=False).mean()).iloc[-1] / c.iloc[-1] * 100
    m, s = c.rolling(20).mean(), c.rolling(20).std()
    o["볼린저 밴드 위치"] = ((c - (m - 2 * s)) / (4 * s)).iloc[-1]
    k = (c - l.rolling(14).min()) / (h.rolling(14).max() - l.rolling(14).min()) * 100
    o["스토캐스틱(14·3일)"] = k.rolling(3).mean().iloc[-1]
    o["50일선 − 200일선"] = (c.rolling(50).mean() / c.rolling(200).mean() - 1).iloc[-1] * 100 if len(c) >= 200 else np.nan
    mo = c.resample("ME").last()
    o["5개월선 대비"] = (c.iloc[-1] / mo.iloc[-5:].mean() - 1) * 100 if len(mo) >= 5 else np.nan
    o["52주 최고가 대비"] = (c.iloc[-1] / c.iloc[-252:].max() - 1) * 100
    o["12개월 모멘텀"] = (c.iloc[-22] / c.iloc[-253] - 1) * 100 if len(c) >= 253 else np.nan
    obv = (np.sign(c.diff()).fillna(0) * v.fillna(0)).cumsum()
    avg = v.iloc[-20:].mean()
    o["OBV 20일 변화"] = (obv.iloc[-1] - obv.iloc[-21]) / (avg * 20) * 100 if avg and avg == avg and len(obv) > 21 else np.nan
    n = 120 if kr else 150
    o["장기선 대비 (미국 150일·한국 120일)"] = (c.iloc[-1] / c.iloc[-n:].mean() - 1) * 100 if len(c) >= n else np.nan
    o["200일선 대비"] = (c.iloc[-1] / c.iloc[-200:].mean() - 1) * 100 if len(c) >= 200 else np.nan
    o["3달"] = (c.iloc[-1] / c.iloc[-64] - 1) * 100 if len(c) > 64 else np.nan
    o["기준일"] = c.index[-1].strftime("%Y-%m-%d")
    return o


def chart(uni, Cl, Hi, Lo, Vo):
    rows = []
    for _, u in uni.iterrows():
        t = str(u["티커"])
        r = {"티커": t, "이름": u["기업이름"], "시장": u["시장"], "구분": u["구분"], "층": str(u["번호"]).split("-")[0]}
        if t in Cl:
            r.update(_chart_one(Cl[t], Hi.get(t, Cl[t]), Lo.get(t, Cl[t]), Vo.get(t, pd.Series(dtype=float)), u["시장"] == "한국"))
        rows.append(r)
    T = pd.DataFrame(rows)
    if "3달" in T:
        T["업종 안 순위"] = T.groupby("층")["3달"].rank(ascending=False)
        T["업종 안 수"] = T.groupby("층")["3달"].transform("count")
    return T


# ================= 바닥 찾기 그래프 7장 (turning.py에서 옮김)
CTM_W = dict(BB=8, PC=0, RSI=3, BO=0)


def ctm(D, k='SPX'):
    c = D[k].dropna()
    h = D[f'{k}_HIGH'].reindex(c.index).fillna(c) if f'{k}_HIGH' in D else c
    l = D[f'{k}_LOW'].reindex(c.index).fillna(c) if f'{k}_LOW' in D else c
    C, Hh, L = c.resample('W-FRI').last().dropna(), h.resample('W-FRI').max().dropna(), l.resample('W-FRI').min().dropna()
    if len(C) < 110:
        return pd.Series(dtype=float)
    def pb(x, n):
        m = C.rolling(n).mean(); s = C.rolling(n).std()
        return ((x - (m - 2 * s)) / (4 * s)).clip(0, 1)
    BB = pd.concat([pb(x, n) for n in (20, 50, 75, 100) for x in (Hh, L, C)], axis=1).mean(axis=1)
    z = (C - C.shift(1)) / C.diff().rolling(100).std(); PC = ((z + 2) / 4).clip(0, 1)
    d = C.diff(); up = d.clip(lower=0).ewm(alpha=1 / 14).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / 14).mean(); RSI = up / (up + dn)
    BO = pd.Series(np.where(C > Hh.shift(1).rolling(2).max(), 1.0, np.where(C < L.shift(1).rolling(2).min(), 0.0, 0.5)), index=C.index)
    w = CTM_W; tw = sum(w.values())
    return 100 * (w['BB'] * BB + w['PC'] * PC + w['RSI'] * RSI + w['BO'] * BO) / tw


TURN_NAMES = ['QQQ:RSP 앵커드 VWAP', 'S&P 2023~2026 + CTM', 'S&P 1994~2002 + CTM', 'NVDA AVWAP·피보나치', 'S&P 1999~2000 이평 묶음',
         'S&P 2026 이평 묶음', 'SPYG:BIL 일목', 'IWF:IWD 월봉 + 2016 추세선', 'MGK 주봉 + CTM-MGK']


# 그림 2·3의 이평 19개(원본 범례 순서·색)
MA19 = [(425, '#c0392b'), (235, '#8e1b3a'), (410, '#1e6b2e'), (225, '#7d7d7d'), (230, '#1c1f5c'), (125, '#a0a0a0'), (98, '#7b4a2b'), (159, '#d4a017'),
        (190, '#9b8b6b'), (143, '#222222'), (208, '#5dade2'), (169, '#58d68d'), (137, '#2c3e50'), (100, '#8b0000'), (70, '#6c3483'), (121, '#9b59b6'),
        (109, '#af7ac5'), (360, '#b9770e'), (64, '#c8a2c8')]


TURN_THICK = {230: 1.6, 410: 1.4, 425: 1.4}


def _real(r, s):
    """주봉·월봉의 마지막 칸 이름을 실제 마지막 거래일로(11/26 의장 "27일이 오지 않았는데 27일 기준?").
    W-FRI·ME로 묶으면 진행 중인 주(월)가 아직 오지 않은 금요일(말일) 날짜로 찍힘."""
    if len(r) and len(s) and r.index[-1] > s.index[-1]:
        r = r.rename(index={r.index[-1]: s.index[-1]})
    return r


def _wk(s, how='last'):
    s = s.dropna()
    return _real(getattr(s.resample('W-FRI'), how)().dropna(), s)


def _raw(D, k):   # StockCharts 비율은 배당 고친 값(IWF:IWD 0.41·일목 값이 원본과 같음 확인) → 고친 값 그대로
    return D[k]


def _hlc(ax, C, H, L, color='#1c1f5c', w=2.0):
    x = C.index
    ax.vlines(x, L.reindex(x), H.reindex(x), color=color, lw=.7)
    ax.hlines(C, x - pd.Timedelta(days=w), x + pd.Timedelta(days=w), color=color, lw=.7)


CAL_A, CAL_B = 8.45, 0.935   # 11/22 원본 그림 16곳으로 맞춘 눈금(ctm_calib.py): 원본 ≈ 8.45 + 0.935 × 우리. 기준(30 등)은 우리 눈금 그대로(의장 승인).


def _ctm_panel(ax, T, a, b, label):
    for lo, hi, c in ((70, 100, '#d5f0d5'), (50, 70, '#e9f7e3'), (30, 50, '#fdfbe3'), (0, 30, '#fde4e4')):
        ax.axhspan(lo, hi, color=c, lw=0)
    for y in (30, 35, 40, 45, 50, 55):
        ax.axhline(y, color='#555', lw=.5, ls=(0, (2, 2)))
    z = T.loc[a:b]; ax.plot(z.index, z, color='k', lw=.9); ax.set_ylim(0, 100); ax.set_yticks([10, 30, 50, 70, 90])
    ax.set_xlim(pd.Timestamp(a), pd.Timestamp(b) if b else z.index[-1] + pd.Timedelta(days=21)); ax.text(.005, .9, f'{label} {z.iloc[-1]:.2f}  (original-chart scale ~{CAL_A + CAL_B * z.iloc[-1]:.1f})', transform=ax.transAxes, fontsize=6.5)


# 11/23 의장: 그림마다 밑에 "대상 값·기준선 값·닿음/돌파" 표 → 그림을 그리면서 같은 선으로 기록(TURN_ROWS), turn_draw()가 turn_lines.csv로 남김
TURN_ROWS = []


TOUCH = 1.0   # 선과 ±1% 안이면 '닿음'


CROSS_N = 4   # 돌파는 돌파한 봉부터 4봉 동안(64·109주선 상태와 같은 규칙), 그 사이 같은 쪽에 있을 때


def turn_state(P, S):
    """대상 P와 기준선 S(같은 날짜 칸)로 상태: 상향 돌파 / 하향 돌파 / 위에서 닿음 / 아래에서 닿음 / 위 / 아래"""
    x = pd.concat([P, S], axis=1, keys=['p', 's']).dropna()
    if not len(x):
        return None, None
    up = x['p'] >= x['s']; gap = (x['p'].iloc[-1] / x['s'].iloc[-1] - 1) * 100
    k = up.iloc[-(CROSS_N + 1):]
    if len(k) > 1 and (k != k.iloc[-1]).any():
        return ('상향 돌파' if up.iloc[-1] else '하향 돌파'), gap
    if abs(gap) <= TOUCH:
        return ('위에서 닿음' if up.iloc[-1] else '아래에서 닿음'), gap
    return ('위' if up.iloc[-1] else '아래'), gap


def _rec(n, who, P, line, S, fmt='{:,.2f}'):
    """기준선 S는 Series(이평·VWAP 등) 또는 숫자(피보·CTM 30 등). CTM은 점수라 차이를 '점'으로."""
    P = P.dropna()
    if not isinstance(S, pd.Series):
        S = pd.Series(float(S), index=P.index)
    st_, gap = turn_state(P, S)
    sv = S.reindex(P.index).dropna()
    if who.startswith('CTM'):
        gap_s = f'{P.iloc[-1] - sv.iloc[-1]:+.1f}점' if len(sv) else ''
    else:
        gap_s = '' if gap is None else f'{gap:+.1f}%'
    TURN_ROWS.append({'그림': n, '기준일': str(P.index[-1].date()), '대상': who, '대상 값': fmt.format(P.iloc[-1]), '기준선': line,
                 '선 값': fmt.format(sv.iloc[-1]) if len(sv) else '', '차이': gap_s, '상태': st_})


def _avwap(P, V, a):
    return ((P * V).loc[a:].cumsum() / V.loc[a:].cumsum())


def _save(fig, out, n):
    fig.savefig(f'{out}/turn_{n}.png', dpi=110, bbox_inches='tight'); plt.close(fig)


# 1 ── QQQ:RSP 일봉 + 앵커드 VWAP 7개(원본 범례 순서·색). 앵커는 원본 선이 시작하는 자리(비율의 저점·고점).
QR_ANCHORS = [('2020-09-01', '#1f3a93'), ('2022-12-28', '#8b0000'), ('2023-05-31', '#29a9e0'), ('2023-08-11', '#f07f1a'),
              ('2019-01-29', '#7d3c98'), ('2021-11-30', '#5b2c6f'), ('2023-01-05', '#e0306e')]


def fig1(D, out):
    x = pd.concat([_raw(D, 'QQQ'), _raw(D, 'RSP'), D['QQQ_VOL']], axis=1, keys=['q', 'r', 'v']).dropna()
    R = x['q'] / x['r']; z = R.loc['2017-01-01':]
    fig, ax = plt.subplots(figsize=(11, 5.6)); ax.plot(z.index, z, color='k', lw=.8, label=f'QQQ:RSP (Daily) {R.iloc[-1]:.2f}')
    for a, c in QR_ANCHORS:
        t = R.loc[a:].index[0]; s = _avwap(R, x['v'], t); ax.plot(s.index, s, color=c, lw=1.1, label=f'Anchored VWAP {s.iloc[-1]:.2f}')
        _rec(1, 'QQQ:RSP', R, f'앵커드 VWAP({t:%Y-%m-%d})', s.reindex(R.index), '{:.3f}')
    pk = R.loc['2020-06':'2021-06'].max(); _rec(1, 'QQQ:RSP', R, '2021 고점선', pk, '{:.3f}'); ax.axhline(pk, color='#1f5fbf', lw=1.6, ls=(0, (6, 3))); ax.text(z.index[-1], pk, f' {pk:.2f}', va='bottom', fontsize=6.5)
    ax.set_yscale('log'); ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:.2f}')); ax.yaxis.set_minor_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:.2f}')); ax.yaxis.tick_right()
    ax.set_title(f'QQQ:RSP - Invesco QQQ Trust/Invesco S&P 500 Equal Weight ETF   {R.index[-1]:%d-%b-%Y}', loc='left', fontsize=8)
    ax.legend(loc='upper left', fontsize=6, framealpha=.9); ax.text(.45, .06, 'NASDAQ 100 vs. EQ-WT S&P 500', transform=ax.transAxes, color='#1f5fbf', fontsize=12, weight='bold')
    _save(fig, out, 1)


def _ma_ctm(D, out, n, a, b, title, sub, notes=()):
    c, h, l = D['SPX'], D.get('SPX_HIGH', D['SPX']), D.get('SPX_LOW', D['SPX'])
    C, H, L = _wk(c), _wk(h.fillna(c), 'max'), _wk(l.fillna(c), 'min'); T = ctm(D, 'SPX')
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(11, 6.2), gridspec_kw={'height_ratios': [3.3, 1]}, sharex=True)
    z = slice(a, b); _hlc(ax, C.loc[z], H.loc[z], L.loc[z])
    for p, col in MA19:
        m = C.rolling(p).mean().loc[z]; ax.plot(m.index, m, color=col, lw=TURN_THICK.get(p, .6), ls='-' if p in TURN_THICK else (0, (1, 1.2)), label=f'MA({p}) {m.iloc[-1]:.2f}')
        _rec(n, 'S&P 주봉', C.loc[z], f'{p}주선', C.rolling(p).mean().loc[z])
    for y in (30, 50):
        _rec(n, 'CTM-$SPX', T.loc[a:b], f'CTM {y}', y)
    if n == 3: ax.set_yscale('log')
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:,.0f}')); ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter()); ax.yaxis.tick_right()
    lo = min(L.loc[z].min(), C.rolling(230).mean().loc[z].min()) * .97; ax.set_ylim(lo, H.loc[z].max() * 1.03)
    ax.legend(loc='upper left', fontsize=5, ncol=1, framealpha=.85, handlelength=1.5)
    ax.text(.12, .9, title, transform=ax.transAxes, fontsize=13, weight='bold'); ax.text(.12, .84, sub, transform=ax.transAxes, fontsize=8, weight='bold')
    for t, y, s, col in notes:
        ax.annotate(s, (pd.Timestamp(t), y), fontsize=7, color=col, weight='bold', bbox=dict(fc='w', ec='#888', lw=.5))
    ax.set_title(f'$SPX S&P 500 Large Cap Index (Weekly) {C.loc[z].iloc[-1]:.2f}   {C.loc[z].index[-1]:%d-%b-%Y}', loc='left', fontsize=8)
    _ctm_panel(bx, T, a, b, 'CTM-$SPX'); fig.tight_layout(h_pad=.2); _save(fig, out, n)


def fig2(D, out):
    _ma_ctm(D, out, 2, '2023-01-01', None, 'S&P 500 2023-2026', 'COMPARE TO 1994-2002 PERIOD')


# 4 ── NVDA 주봉 + 앵커드 VWAP 7개(원본 값과 맞춘 앵커, 대표가격 (H+L+C)/3) + 피보나치(2022 저점 → 이번 고점)
NV_ANCHORS = [('2021-11-04', '#1f3a93', '-'), ('2022-09-15', '#8b0000', '-'), ('2023-08-25', '#29a9e0', '-'), ('2023-08-03', '#f07f1a', '-'),
              ('2023-10-20', '#5b2c6f', '-'), ('2025-01-06', '#7d3c98', ':'), ('2025-03-26', '#e0306e', ':')]


def fig4(D, out):
    x = D[['NVDA', 'NVDA_VOL', 'NVDA_HIGH', 'NVDA_LOW']].dropna(); x = x[x['NVDA_VOL'] > 0]
    P = (x['NVDA_HIGH'] + x['NVDA_LOW'] + x['NVDA']) / 3; C = _wk(x['NVDA']); z = C.loc['2021-01-01':]
    fig, ax = plt.subplots(figsize=(11, 5.4)); ax.plot(z.index, z, color='k', lw=.9, label=f'NVDA (Weekly) {C.iloc[-1]:.2f}')
    for a, c, ls in NV_ANCHORS:
        s = _wk(_avwap(P, x['NVDA_VOL'], a)); ax.plot(s.index, s, color=c, lw=1.2 if ls == '-' else .8, ls=ls, label=f'Anchored VWAP {s.iloc[-1]:.2f}')
        _rec(4, 'NVDA 주봉', C, f'앵커드 VWAP({a})', s.reindex(C.index))
    lo, lt = C.loc['2022-06':'2023-01'].min(), C.loc['2022-06':'2023-01'].idxmin(); hi = C.loc['2023':].max()   # 원본 피보는 주봉 종가
    ax.axvspan(pd.Timestamp('2022-07-01'), lt, color='#ddd', alpha=.6)
    for r in (0, .382, .5, .618, 1):
        y = hi - (hi - lo) * r; ax.hlines(y, pd.Timestamp('2022-07-01'), lt, color='k', lw=.8); ax.text(lt, y, f'{r * 100:.2f}%', fontsize=6, ha='right', va='bottom')
        _rec(4, 'NVDA 주봉', C, f'피보 {r * 100:.1f}%', y)
        if r in (.5, .618):
            ax.axhline(y, color='#1f5fbf', lw=1.8, ls=(0, (5, 3))); ax.text(z.index[-1] + pd.Timedelta(days=30), y, f'{y:.2f}', fontsize=7, va='bottom')
    ax.set_yscale('log'); ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:.0f}')); ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter()); ax.yaxis.tick_right()
    ax.set_xlim(pd.Timestamp('2021-01-01'), z.index[-1] + pd.Timedelta(days=160))
    ax.legend(loc='upper left', fontsize=6, framealpha=.9); ax.text(.6, .12, 'NVDA 2021-2026\nWEEKLY AWAPS & FIBS', transform=ax.transAxes, fontsize=13, weight='bold')
    ax.set_title(f'NVDA - NVIDIA Corp.   {C.index[-1]:%d-%b-%Y}', loc='left', fontsize=8); _save(fig, out, 4)


CL6 = [(50, '#1f3a93'), (55, '#a93226'), (60, '#0b5a35'), (65, '#d63384'), (70, '#9b59b6'), (75, '#e67e22')]


def _cluster(D, out, n, a, b, title, notes=(), fib=None):
    C = _wk(D['SPX']); z = C.loc[a:b]
    fig, ax = plt.subplots(figsize=(11, 5.2)); ax.plot(z.index, z, color='k', lw=1, label=f'$SPX (Weekly) {z.iloc[-1]:.2f}')
    for p, c in CL6:
        m = C.rolling(p).mean().loc[a:b]; ax.plot(m.index, m, color=c, lw=1.1, label=f'MA({p}) {m.iloc[-1]:.2f}')
        _rec(n, 'S&P 주봉', z, f'{p}주선', C.rolling(p).mean().loc[a:b])
    _rec(n, 'S&P 주봉', z, '110주선', C.rolling(110).mean().loc[a:b])
    m = C.rolling(110).mean().loc[a:b]; ax.plot(m.index, m, color='#8b0000', lw=1.1, ls=(0, (1, 1.5)), label=f'MA(110) {m.iloc[-1]:.2f}')
    if fib:
        lo, hi = fib
        for r in (0, .382, .5, .618, 1):
            y = hi - (hi - lo) * r; _rec(n, 'S&P 주봉', z, f'피보 {r * 100:.1f}%', y); ax.axhline(y, color='#777', lw=.6, ls=(0, (2, 2)), xmin=.82); ax.text(z.index[int(len(z) * .83)], y, f'{r * 100:.1f}%: {y:.2f}', fontsize=6, color='#555')
    for t, y, s, col in notes:
        ax.annotate(s, (pd.Timestamp(t), y), fontsize=8, color=col, weight='bold', bbox=dict(fc='w', ec='#888', lw=.5))
    ax.yaxis.tick_right(); ax.legend(loc='upper left', fontsize=6, framealpha=.9)
    ax.text(.03 if not fib else .2, .06 if not fib else .86, title, transform=ax.transAxes, fontsize=14, weight='bold')
    ax.set_title(f'$SPX S&P 500 Large Cap Index   {z.index[-1]:%d-%b-%Y}', loc='left', fontsize=8); _save(fig, out, n)


def fig6(D, out):
    C = _wk(D['SPX']); lo = C.loc['2026-02':'2026-05'].min(); hi = C.loc['2026-03':].max()   # 주봉 종가
    _cluster(D, out, 6, '2023-11-24', None, 'S&P 500 SAME CHART TODAY', fib=(lo, hi))


def _turn_ichi(C, H, L):
    mid = lambda n: (H.rolling(n).max() + L.rolling(n).min()) / 2
    return mid(9), mid(26), ((mid(9) + mid(26)) / 2).shift(26), mid(52).shift(26)


def _cloud(ax, C, H, L, a, b, freq):
    ten, kij, A, B = _turn_ichi(C, H, L)
    ext = pd.date_range(C.index[-1], periods=27, freq=freq)[1:]   # 구름은 26칸 앞까지
    mid = lambda n: (H.rolling(n).max() + L.rolling(n).min()) / 2
    fA = ((mid(9) + mid(26)) / 2).iloc[-26:]; fB = mid(52).iloc[-26:]; fA.index = ext[:26]; fB.index = ext[:26]
    A2, B2 = pd.concat([A, fA]).loc[a:b], pd.concat([B, fB]).loc[a:b]
    ax.fill_between(A2.index, A2, B2, where=A2 >= B2, color='#9fd89f', alpha=.55, lw=0, interpolate=True)
    ax.fill_between(A2.index, A2, B2, where=A2 < B2, color='#f4a6a6', alpha=.55, lw=0, interpolate=True)
    lag = C.shift(-26).loc[a:b]
    ax.plot(ten.loc[a:b].index, ten.loc[a:b], color='#1f3a93', lw=.8); ax.plot(kij.loc[a:b].index, kij.loc[a:b], color='#8b0000', lw=.8)
    ax.plot(lag.index, lag, color='#0b5a35', lw=.7)
    return ten, kij, A2, B2


def fig7(D, out):
    g = _raw(D, 'SPYG').dropna(); b = _raw(D, 'BIL').reindex(g.index).ffill(); R = (g / b).dropna()
    C, H, L = _wk(R), _wk(R, 'max'), _wk(R, 'min'); a, e = '2021-05-01', C.index[-1] + pd.Timedelta(days=200)
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(11, 6), gridspec_kw={'height_ratios': [3, 1.1]}, sharex=True)
    ten, kij, A2, B2 = _cloud(ax, C, H, L, a, e, 'W-FRI'); z = C.loc[a:]
    for nm_, L_ in (('전환선', ten), ('기준선', kij), ('구름 위끝', pd.concat([A2, B2], axis=1).max(axis=1)), ('구름 아래끝', pd.concat([A2, B2], axis=1).min(axis=1))):
        _rec(7, 'SPYG:BIL 주봉', z, f'일목 {nm_}', L_.reindex(z.index), '{:.3f}')
    ax.plot(z.index, z, color='k', lw=1.1, label=f'SPYG:BIL (Weekly) {C.iloc[-1]:.3f}')
    ax.plot([], [], color='#0b5a35', label=f'ICHIMOKU(9,26,52) {ten.iloc[-1]:.3f}, {kij.iloc[-1]:.3f}, {A2.dropna().iloc[-1]:.3f}, {B2.dropna().iloc[-1]:.3f}')
    ax.yaxis.tick_right(); ax.legend(loc='upper left', fontsize=6); ax.text(.45, .9, 'LC GROWTH vs. 1-3 MONTH T-BILLS', transform=ax.transAxes, fontsize=13, weight='bold')
    ax.set_title(f'SPYG:BIL SPDR S&P 500 Growth ETF/SPDR Bloomberg 1-3 Month T-Bill ETF   {C.index[-1]:%d-%b-%Y}  (inverted BIL:SPYG = {1 / C.iloc[-1]:.3f})', loc='left', fontsize=8)
    s = _wk(D['SPX']).loc[a:]; bx.plot(s.index, s, color='k', lw=.9); bx.yaxis.tick_right(); bx.text(.005, .85, f'$SPX {s.iloc[-1]:.2f}', transform=bx.transAxes, fontsize=6.5)
    bx.set_xlim(pd.Timestamp(a), e); fig.tight_layout(h_pad=.2); _save(fig, out, 7)


def fig8(D, out):
    R = (_raw(D, 'IWF') / _raw(D, 'IWD')).dropna()
    C, H, L = (_real(getattr(R.resample('ME'), f)(), R.dropna()) for f in ('last', 'max', 'min'))
    a, e = '2014-01-01', '2029-06-30'
    fig, ax = plt.subplots(figsize=(11, 5.4)); ten, kij, A2, B2 = _cloud(ax, C, H, L, a, e, 'ME')
    z = slice(a, None); up = C >= C.shift(1)
    for m, col in ((up, 'k'), (~up, '#c0392b')):
        cc = C.loc[z][m.loc[z]]; _hlc(ax, cc, H.reindex(cc.index), L.reindex(cc.index), color=col, w=9)
    t1, t2 = L.loc['2015-01':'2016-12'].idxmin(), L.loc['2022-01':'2023-12'].idxmin(); k = (L[t2] - L[t1]) / (t2 - t1).days
    xs = pd.date_range(t1, e, freq='ME'); ax.plot(xs, L[t1] + k * (xs - t1).days, color='#1f3cd1', lw=2)
    cz = C.loc[z]
    for nm_, L_ in (('전환선', ten), ('기준선', kij), ('구름 위끝', pd.concat([A2, B2], axis=1).max(axis=1)), ('구름 아래끝', pd.concat([A2, B2], axis=1).min(axis=1))):
        _rec(8, 'IWF:IWD 월봉', cz, f'일목 {nm_}', L_.reindex(cz.index), '{:.3f}')
    _rec(8, 'IWF:IWD 월봉', cz, '2016 추세선', pd.Series(L[t1] + k * (cz.index - t1).days, index=cz.index), '{:.3f}')
    ax.annotate('BEAR MARKET ENDS', (t2, L[t2]), xytext=(pd.Timestamp('2024-06-01'), L[t2] * .82), fontsize=12, color='#1f3cd1', weight='bold',
                bbox=dict(fc='w', ec='#888'), arrowprops=dict(arrowstyle='-', color='#888'))
    ax.text(.03, .85, 'GROWTH vs. VALUE\nMONTHLY', transform=ax.transAxes, fontsize=14, color='#1f3cd1', weight='bold'); ax.yaxis.tick_right()
    ax.set_xlim(pd.Timestamp(a), pd.Timestamp(e))
    ax.set_title(f'IWF:IWD iShares Russell 1000 Growth ETF/iShares Russell 1000 Value ETF (Monthly) {C.iloc[-1]:.2f}   ICHIMOKU(9,26,52) '
                 f'{ten.iloc[-1]:.2f}, {kij.iloc[-1]:.2f}, {A2.dropna().iloc[-1]:.2f}, {B2.dropna().iloc[-1]:.2f}   {R.index[-1]:%d-%b-%Y}', loc='left', fontsize=8)
    _save(fig, out, 8)


MGK_MA = [(80, '#a93226', '-'), (90, '#a93226', ':'), (100, '#0b5a35', '-'), (110, '#0b5a35', ':'), (120, '#1c1f5c', '-'), (130, '#1c1f5c', ':')]


def fig9(D, out):
    c = D['MGK'].dropna(); C = _wk(c); T = ctm(D, 'MGK'); a = '2017-01-01'
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(11, 6.2), gridspec_kw={'height_ratios': [3.3, 1]}, sharex=True)
    z = C.loc[a:]; ax.plot(z.index, z, color='#1c1f5c', lw=1, label=f'MGK (Weekly) {C.iloc[-1]:.2f}')
    for p, col, ls in MGK_MA:
        m = C.rolling(p).mean().loc[a:]; ax.plot(m.index, m, color=col, lw=.9, ls=ls, label=f'MA({p}) {m.iloc[-1]:.2f}')
        _rec(9, 'MGK 주봉', z, f'{p}주선', C.rolling(p).mean().loc[a:])
    t1, t2 = C.loc['2022-06':'2023-03'].idxmin(), C.loc['2025-03':'2025-05'].idxmin(); k = (C[t2] - C[t1]) / (t2 - t1).days
    xs = pd.date_range(t1, z.index[-1] + pd.Timedelta(days=60), freq='W-FRI'); ax.plot(xs, C[t1] + k * (xs - t1).days, color='#1f3cd1', lw=2.2)
    _rec(9, 'MGK 주봉', z, '2022~2025 저점 추세선', pd.Series(C[t1] + k * (z.index - t1).days, index=z.index).where(z.index >= t1))
    for (l0, l1), (h0, h1), x0 in ((('2020-02', '2020-04'), ('2021-06', '2022-01'), '2020-03-01'), (('2022-09', '2023-01'), ('2024-06', '2025-03'), '2022-12-01'),
                                   (('2025-03', '2025-05'), ('2025-06', None), '2025-04-01')):
        lo, hi = C.loc[l0:l1].min(), C.loc[h0:h1].max()   # 원본 피보는 주봉 종가
        for r in (0, .382, .5, .618, 1):
            y = hi - (hi - lo) * r; ax.hlines(y, pd.Timestamp(x0), pd.Timestamp(x0) + pd.Timedelta(days=640), color='#1c1f5c', lw=.8)
            if x0 == '2025-04-01':
                _rec(9, 'MGK 주봉', z, f'피보(2025) {r * 100:.1f}%', y)
            ax.text(pd.Timestamp(x0) + pd.Timedelta(days=640), y, f'{r * 100:.1f}%: {y:.2f}', fontsize=5.5, ha='right', va='bottom', color='#444')
    ax.set_yscale('log'); ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:.0f}')); ax.yaxis.set_minor_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:.0f}' if v in (15, 25, 35, 45, 55, 65, 75, 85) else '')); ax.yaxis.tick_right()
    ax.legend(loc='upper left', fontsize=6, framealpha=.9); ax.text(.1, .62, 'MGK (HEAVY MAG 7)\nWEEKLY 2017-2026', transform=ax.transAxes, fontsize=13, weight='bold')
    ax.set_title(f'MGK Vanguard Mega Cap Growth ETF   {C.index[-1]:%d-%b-%Y}', loc='left', fontsize=8)
    for y in (30, 50):
        _rec(9, 'CTM-MGK', T.loc[a:], f'CTM {y}', y)
    _ctm_panel(bx, T, a, None, 'CTM-MGK'); bx.set_xlim(pd.Timestamp(a), z.index[-1] + pd.Timedelta(days=60)); fig.tight_layout(h_pad=.2); _save(fig, out, 9)


TURN_FIGS = {1: fig1, 2: fig2, 4: fig4, 6: fig6, 7: fig7, 8: fig8, 9: fig9}   # 3·5는 1994~2002년(우리 DB 밖) → 비교 그림


def turn_draw(D, out):
    """그림 7개. 하나가 실패(자료 결측)해도 나머지는 그린다."""
    os.makedirs(out, exist_ok=True); D = D.sort_index(); res = {}; TURN_ROWS.clear()
    for i, f in TURN_FIGS.items():
        try:
            f(D, out); res[i] = '그림'
        except Exception as e:   # noqa: BLE001
            plt.close('all'); res[i] = f'결측: {str(e)[:120]}'
    return res, pd.DataFrame(TURN_ROWS)


# ================= 화면 조각·블록 실행
def turning_input(L):
    """바닥 찾기 그래프 입력 (바닥 찾기 그래프가 쓰는 칸 이름)"""
    W = L[L["항목"].isin(PRICE)].pivot_table(index="날짜", columns=["티커", "항목"], values="값", aggfunc="last").sort_index()
    D = pd.DataFrame(index=W.index)
    for t, k in (("^GSPC", "SPX"), ("QQQ", "QQQ"), ("RSP", "RSP"), ("NVDA", "NVDA"), ("SPYG", "SPYG"), ("BIL", "BIL"),
                 ("IWF", "IWF"), ("IWD", "IWD"), ("MGK", "MGK")):
        for it, suf in (("종가", ""), ("고가", "_HIGH"), ("저가", "_LOW"), ("거래량", "_VOL")):
            if (t, it) in W:
                D[k + suf] = W[(t, it)]
    return D


def section_chart(T, figs, lines, cc=None, rr=None):
    cols = ["이름", "티커"] + [n for n, *_ in CHART]
    up5 = int((T.get("5개월선 대비", pd.Series(dtype=float)) > 0).sum())
    have5 = int(T.get("5개월선 대비", pd.Series(dtype=float)).notna().sum())

    def hi(c, x):
        if c == "RSI(14일)":
            return "up" if x <= 30 else ("dn" if x >= 70 else "")
        if c == "스토캐스틱(14·3일)":
            return "up" if x <= 20 else ("dn" if x >= 80 else "")
        if c == "볼린저 밴드 위치":
            return "up" if x < 0 else ("dn" if x > 1 else "")
        if c in ("MACD(12·26·9일)", "50일선 − 200일선", "5개월선 대비", "OBV 20일 변화", "장기선 대비 (미국 150일·한국 120일)", "200일선 대비"):
            return "up" if x > 0 else "dn"
        return ""
    fmt = {"볼린저 밴드 위치": "{:.2f}", "업종 안 순위": "{:.0f}", "MACD(12·26·9일)": "{:.2f}"}
    TITLE = {1: "1. QQQ:RSP 앵커드 VWAP", 2: "2. S&P500 2023~2026 + CTM", 4: "3. NVDA 앵커드 VWAP·피보나치", 6: "4. S&P500 이동평균 묶음 (지금)",
             7: "5. SPYG:BIL 일목", 8: "6. IWF:IWD 월봉 + 2016 추세선", 9: "7. MGK 주봉 + CTM-MGK"}
    def near(z):
        """11/23 대표님 "너무 복잡하지 않게": 돌파·닿은 선 + 바로 위·아래 선만 (대상마다)"""
        out = []
        for _, g_ in z.groupby("대상", sort=False):
            gap = pd.to_numeric(g_["차이"].astype(str).str.replace("%", "").str.replace("점", ""), errors="coerce")
            keep = g_["상태"].astype(str).str.contains("돌파|닿음")
            up, dn = gap[gap > 0], gap[gap < 0]
            if len(up):
                keep |= g_.index == up.idxmin()
            if len(dn):
                keep |= g_.index == dn.idxmax()
            out.append(g_[keep])
        return pd.concat(out) if out else z.iloc[:0]
    g = ""
    for i in (1, 2, 4, 6, 7, 8, 9):
        g += f"<h4>{TITLE[i]}</h4>" + (P.img(figs[i], TITLE[i]) if figs.get(i) else "<div class='ts-note'>결측: 이 그래프에 쓸 자료가 비어 그리지 못했습니다.</div>")
        if lines is not None and len(lines):
            z = near(lines[lines["그림"] == i])
            if len(z):
                g += P.table(z, ["대상", "대상 값", "기준선", "선 값", "차이", "상태", "기준일"], hi=None)
        if i == 2:
            g += "<h4>2-1. 비교: S&P500 1994~2002 + CTM (닷컴 붕괴)</h4>" + P.img(figs.get("2-1"), "2-1")
        if i == 6:
            g += "<h4>4-1. 비교: S&P500 1999~2000 이동평균 묶음</h4>" + P.img(figs.get("4-1"), "4-1")
    # 차트 센터 = 종목 보고서 (ChartCenter.py·ui/chartcenter.js, 해석 글·큰 그래프 포함) → 맨 아래 회의용 바닥 찾기 그래프 (대표님 12/16 21:51)
    if rr:
        js, summ = rr
        top = ("<div id='chartcenter'><div class='rlist'></div><div class='rbody'></div></div>"
               f"<script type='application/json' id='chartcenterdata'>{js}</script>")
    else:
        top = "<div class='ts-note'>결측: 오늘 차트 센터 종목 보고서 계산이 안 되어 싣지 못했습니다. 클로드에게 알림이 갔습니다.</div>"
    body = (top + "<h4 style='font-size:1.25rem;margin-top:40px'>회의용 · 바닥 찾기 그래프 7장</h4>"
            + "<div class='ts-note'>2-1·4-1은 혼자 보는 기준이 아니라 바로 위 그래프와 비교하는 그림입니다. "
              "우리 DB가 2016년부터라 1994~2002년은 다시 그릴 수 없어 그때 받은 그림을 그대로 둡니다.</div>" + g)
    card = P.card(4, "Chart Center", f"{up5}", f"/{have5}", "5개월선 위 종목 수 (미국·한국)",
                  [("바닥 찾기 그래프", f"{sum(1 for i in (1, 2, 4, 6, 7, 8, 9) if figs.get(i))} / 7장 그림")])
    return P.section(4, "Chart Center", body), card


def chart_center(U, L):
    """차트 센터 종목 보고서 (ChartCenter.py). 안 되면 None — 그 칸만 비우고 알림"""
    try:
        js, summ, miss = report(U, L)
    except Exception as e:   # noqa: BLE001
        MISS.append(f"차트 센터 종목 보고서: 계산 못 함 ({type(e).__name__}: {str(e)[:150]})")
        WARN.append(f"차트 센터 종목 보고서: {type(e).__name__}: {str(e)[:150]}")
        return None
    MISS.extend(miss)
    WARN.extend(m for m in miss if "오류" in m or "가격 자료 없음" in m)   # 상장 직후 짧은 종목은 알림 아님
    return js, summ


def run(ctx):
    U, L = ctx["U"], ctx["L"]
    T = chart(U, ctx["Cl"], ctx["Hi"], ctx["Lo"], ctx["Vo"])
    tb = safe("바닥 찾기 그래프", turn_draw, turning_input(L), "그림_오늘")
    figs, lines = {}, None
    if tb:
        res, lines = tb
        for i, r in res.items():
            if r == "그림":
                figs[i] = base64.b64encode(open(f"그림_오늘/turn_{i}.png", "rb").read()).decode()
            else:
                MISS.append(f"바닥 찾기 그래프 {i}: {r}")
    here = os.path.dirname(os.path.abspath(__file__))
    for k, f in (("2-1", "비교_2-1_닷컴붕괴_1994-2002.png"), ("4-1", "비교_4-1_2000년_이평묶음.png")):
        figs[k] = base64.b64encode(open(os.path.join(here, "그림", f), "rb").read()).decode()
    t = time.time()
    ccv = chart_center(U, L)   # 종목 보고서: 안 되면 그 칸만 비움
    print(f"[시간] 차트 센터 종목 보고서 {time.time() - t:.1f}초", flush=True)
    section, card = section_chart(T, figs, lines, None, ccv)
    return {"key": "4", "section": section, "card": card,
            "pages": {"no": 4, "name": "Chart Center", "url": "", "pages": [figs[i] for i in (1, 2, "2-1", 4, 6, "4-1", 7, 8, 9) if figs.get(i)]}}
