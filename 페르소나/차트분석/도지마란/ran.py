"""도지마 란 (堂島 蘭) — 차트 분석 페르소나의 계산 코드 (대표님 12/14 19:15 이름, 19:17 폴더 '페르소나/차트분석/도지마란')

하는 일: 유니버스 50종목마다 차트 보고서 자료를 만든다. 홈페이지 'Dojima Ran' 메뉴가 이 자료로 그린다.
  1. 판정  : 정의가 숫자로 정해진 것만 코드가 판정하고 출처를 붙인다 (Weinstein 단계, Wilder ADX 등).
  2. 사실  : 월봉 → 주봉 → 일봉 → 거래량 → 가격 지도 순서로 숫자를 문장에 넣는다 (해석 없이 숫자만).
  3. 기록부: 이 종목 10년에서 신호(지표 26개 + 캔들 61개, 매도 쪽 6개 + 캔들)가 난 뒤 1·3·6개월에 올랐는지 (절대 수익률).
  4. 닮은 장면: 50종목 10년에서 지금 주봉 상태와 가장 닮은 장면 20개와 그 뒤 26주 (최근접 이웃, Nakagawa 외 2018).
  5. 한계  : 지금 켜진 신호가 반대로 간 날짜·수익, 닮은 장면 중 반대로 간 수.
  6. 의견  : 코드는 의견을 쓰지 않는다. 의견/티커.md 가 있으면 '도지마 란의 의견'으로 그대로 싣고, 없으면 비워 둔다.

자료: 홈페이지 build.py가 읽은 긴 표 L(티커·날짜·항목·값)과 유니버스 U. 다른 곳에서 받지 않는다.
대원칙: 자료가 짧거나 없으면 그 칸만 비우고(결측) 나머지는 만든다.
"""
import json
import os
import warnings

import numpy as np
import pandas as pd
import talib as ta

warnings.filterwarnings("ignore")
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
    B = {"RSI 30 상향 돌파": up(rsi, 30), "MACD 시그널 상향 교차": up(m, ms), "MACD 0선 상향 돌파": up(m, 0),
         "스토캐스틱 20 아래 골든크로스": up(sk, sd) & (S(sk) < 20), "윌리엄스 %R −80 상향": up(ta.WILLR(h, l, c, 14), -80),
         "CCI −100 상향": up(ta.CCI(h, l, c, 20), -100), "MFI 20 상향": up(ta.MFI(h, l, c, v, 14), 20),
         "Ultimate Oscillator 30 상향": up(ta.ULTOSC(h, l, c), 30), "DMI +DI 상향 교차 (ADX>20)": up(pdi, mdi) & (S(adx) > 20),
         "파라볼릭 SAR 매수 전환": (sar < Lo) & (sar.shift() > Lo.shift()), "볼린저 하단 이탈 뒤 복귀": up(c, bl),
         "20일선 상향 돌파": up(C, ma(20)), "50일선 상향 돌파": up(C, ma(50)), "150일선 상향 돌파": up(C, ma(150)),
         "200일선 상향 돌파": up(C, ma(200)), "골든크로스 50/200일": up(ma(50), ma(200)), "골든크로스 20/60일": up(ma(20), ma(60)),
         "일목 구름 위 돌파": up(C, top), "일목 전환선 > 기준선 교차": up(ten, kij), "TD 매수 셋업 9": S(td_b == 9),
         "20일 신고가 돌파 (돈치안)": up(C, H.rolling(20).max().shift()), "52주 신고가 돌파": up(C, C.rolling(252).max().shift()),
         "ROC(12) 0선 상향": up(ta.ROC(c, 12), 0), "주봉 MACD 기울기 양 전환": wk((sl > 0) & (sl.shift() <= 0)),
         "주봉 30주선 돌파 (선 상승, Weinstein 2단계)": wk((wc > w30) & (wc.shift() <= w30.shift()) & (w30.diff() > 0)),
         "월봉 5개월선 상향 돌파": wk((mc > m5) & (mc.shift() <= m5.shift()))}
    Sl = {"RSI 70 하향 이탈": dn(rsi, 70), "MACD 시그널 하향 교차": dn(m, ms), "데드크로스 50/200일": dn(ma(50), ma(200)),
          "150일선 하향 이탈": dn(C, ma(150)), "주봉 MACD 기울기 음 전환": wk((sl < 0) & (sl.shift() >= 0)), "TD 매도 셋업 9": S(td_s == 9)}
    for f in ta.get_function_groups()["Pattern Recognition"]:
        z = getattr(ta, f)(o, h, l, c)
        if f in ONLY_ON:   # 방향이 없는 모양: TA-Lib이 늘 +100으로 표시 → '나타남'으로만 셈
            B[f"캔들 {f[3:]} (나타남)"] = S(z != 0)
            continue
        B[f"캔들 {f[3:]} (상승형)"] = S(z > 0)
        Sl[f"캔들 {f[3:]} (하락형)"] = S(z < 0)
    return B, Sl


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
        V.append(["시장 안 위치", qn, {"선도": "up", "개선": "up", "약화": "dn", "부진": "dn"}[qn],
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
    B, Sl = signals(d, W, M)
    rec = record(d, B, Sl)
    rep["rec"] = [r for r in rec if r["n"] >= 8 or r["on"]]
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
    for mkt, ixt in IXT.items():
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
            q[t] = ("선도" if x_ >= 100 and y_ >= 100 else "약화" if x_ >= 100 else "개선" if y_ >= 100 else "부진", R(x_, 1), R(y_, 1))
        out[mkt] = pts
    return out, q


def report(U, L):
    """유니버스 50종목 보고서 자료 (JSON 문자열) + 첫 화면 칸에 쓸 요약"""
    fr = frames(L)
    U = U.copy()
    U["티커"] = U["티커"].astype(str)
    nm = dict(zip(U["티커"], U["기업이름"]))
    IX = {m: fr[t]["c"] for m, t in IXT.items() if t in fr}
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
        if t not in fr or mkt not in IX or len(fr[t]) < 30:
            reps.append({**base, "none": 1})
            miss.append(f"도지마 란: {t} 가격 자료 없음 또는 30거래일 미만 (결측)")
            continue
        try:
            rep = one(t, r["기업이름"], mkt, fr[t], IX[mkt], FALL, Z, rq)
        except Exception as e:   # noqa: BLE001  한 종목이 실패해도 나머지는 만든다 (대원칙)
            reps.append({**base, "none": 1})
            miss.append(f"도지마 란: {t} 계산 못 함 ({type(e).__name__}: {str(e)[:120]})")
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
        rep.update(base)
        reps.append(rep)
    ok = [x for x in reps if "verdict" in x]
    summ = {"n": len(ok), "date": max((x["date"] for x in ok), default=""),
            "s2": [x["t"] if x["m"] == "미국" else x["n"] for x in ok if x["F"].get("stage") == 2],
            "turn": [x["t"] if x["m"] == "미국" else x["n"] for x in ok if x["F"].get("wturn") and x["F"].get("wslope") == "양"],
            "op": sum(1 for x in ok if x.get("op"))}
    js = json.dumps({"reps": reps, "rrg": RRG}, ensure_ascii=False, separators=(",", ":"), default=lambda o: o.item() if hasattr(o, "item") else str(o)).replace("</", "<\\/")
    return js, summ, miss
