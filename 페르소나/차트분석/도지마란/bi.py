"""도지마 란 BI (Bottom Index): 지수·섹터 ETF마다 0~100점. 100: 최대 과매수, 0: 최대 과매도 구간 (대표님 12/24 02:46).

만드는 법 (대표님 12/24 확정, 계산법은 화면에 쓰지 않음 — 02:53 "우리만 알고 있고"):
  1. 주봉(마지막으로 끝난 주까지, 대표님 12/24 23:14)으로 보조지표 85개(지표.zones) 가운데 그 ETF의 바닥(앞뒤 1주)에 모두 켜진 것을 고른다.
  2. 잘 알려진 지표(FAME) 먼저, 그다음 바닥 점수가 낮은 순으로 넣되, 이미 넣은 것과 켜진 날 상관 0.86 이상이면 뺀다. 50개까지.
  3. 지표마다 0점 = 바닥 주의 깊이 값 평균, 100점 = 각 바닥 앞 26주 최고 종가 주 깊이 값 평균, 사이는 직선, 0~100 밖은 자름.
  4. 고른 지표 점수의 평균 = BI.
바닥 날: 나스닥 계열은 QQQM 바닥(2022-10-10·2025-04-07·2026-03-30·2026-11-20 앞뒤 5영업일 안 최저 종가 날),
  방어 섹터(XLP·XLU·XLV)는 그 뒤 26주 안 최저 종가 날 (대표님 12/24 06:41 "위기 때 잘 버티고 그 뒤에 바닥이 왔을 텐데").
들어가는 것: ctx(L, Cl, Hi, Lo, Vo)   나오는 것: {"key": "6", "section"} (첫 화면 도지마 란 명함을 누르면 열림)
"""
import html
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 지표 as Z  # noqa: E402

BI = (("QQQ", "QQQM", "나스닥100"), ("SPY", "SPYM", "S&P500"), ("SOXQ", "SOXQ", "반도체"), ("XLK", "XLK", "기술"), ("XLC", "XLC", "통신"),
      ("XLY", "XLY", "경기소비재"), ("XLP", "XLP", "필수소비재"), ("XLU", "XLU", "유틸리티"), ("XLV", "XLV", "헬스케어"))
QW = ("2022-10-10", "2025-04-07", "2026-03-30", "2026-11-20")
BOTTOM = {"XLP": ("2022-10-14", "2025-04-08", "2026-10-01"),
          "XLU": ("2022-10-14", "2025-04-08", "2026-09-28"),
          "XLV": ("2022-10-20", "2025-05-14", "2026-04-29")}
# 구글드라이브 가격이 분할을 조정하지 않은 것: 이 계산에서만 분할 앞 가격 ÷ k, 거래량 × k (드라이브 파일은 그대로)
PSPLIT = {"XLK": (("2025-12-05", 2),), "XLY": (("2025-12-05", 2),), "XLU": (("2025-12-05", 2),)}
FAME = ("RSI(14) 30 이하", "MACD 0 아래", "스토캐스틱 슬로 %K 20 이하", "볼린저 하단 아래", "CCI(20) −100 이하", "MFI(14) 20 이하",
        "SMA(200) 아래", "SMA(50) 아래", "SMA(20) 아래", "OBV 20일 평균 아래", "ADX DI− > DI+", "일목 구름 아래", "일목 전환선 < 기준선",
        "파라볼릭 SAR 가격 위(매도 쪽)", "ROC(12) 0 아래", "Momentum(10) 0 아래", "MACD 히스토그램 0 아래", "켈트너 하단 아래",
        "돈치안 채널 하단 터치", "CMF(20) 0 아래", "A/D Line 20일 평균 아래", "스토캐스틱 패스트 %K 20 이하", "StochRSI 20 이하",
        "Ultimate Oscillator 30 이하", "TRIX 0 아래", "Aroon Down > Up", "Supertrend 매도 쪽", "Elder-Ray Bear Power 0 아래",
        "Chaikin Oscillator 0 아래", "Force Index(13) 0 아래", "Coppock 0 아래", "KST 0 아래", "Awesome Oscillator 0 아래",
        "TSI −25 이하", "Vortex VI− > VI+")
ROWS = (("MACD 0 아래", "MACD"), ("스토캐스틱 슬로 %K 20 이하", "Slow Stochastic %K"), ("CCI(20) −100 이하", "CCI(20)"),
        ("SMA(20) 아래", "20주선"), ("SMA(50) 아래", "50주선"))
esc = html.escape


def frame(ctx, t):
    o = ctx["Op"][t] if t in ctx["Op"] else ctx["Cl"][t]
    d = pd.DataFrame({"o": o, "h": ctx["Hi"][t], "l": ctx["Lo"][t], "c": ctx["Cl"][t], "v": ctx["Vo"][t]}).dropna().astype(float)
    for day, k in PSPLIT.get(t, ()):
        m = d.index < day
        d.loc[m, ["o", "h", "l", "c"]] /= k
        d.loc[m, "v"] *= k
    return d


def weekly(d):
    """주봉. 아직 끝나지 않은 주는 뺌 (금요일이 휴장이면 다음 주 자료가 들어온 뒤에 더해짐)"""
    w = d.resample("W-FRI").agg({"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna()
    return w[w.index <= d.index[-1]]


def one(day, t):
    if t in BOTTOM:
        days = [pd.Timestamp(x) for x in BOTTOM[t]]
    else:
        ii = [day.index.searchsorted(pd.Timestamp(x)) for x in QW]
        days = [day["c"].iloc[i - 5:i + 6].idxmin() for i in ii]
    d = weekly(day)
    c, n = d["c"].values, len(d)
    zs = Z.zones(d)[0]
    lo = [int(d.index.searchsorted(x)) for x in days]
    hi = [max(0, j - 26) + int(np.argmax(c[max(0, j - 26):j])) for j in lo]
    lit = [k for k in zs if all(np.asarray(zs[k])[max(0, j - 1):min(n, j + 2)].any() for j in lo)]
    vals = Z.allv(d, list(zs))
    sc = {}
    for k in zs:
        if k not in vals:
            continue
        x = vals[k].values
        a, b = np.nanmean(x[lo]), np.nanmean(x[hi])
        if a > b:
            sc[k] = np.clip(100 * (a - x) / (a - b), 0, 100)
    bs = {k: np.mean(s[lo]) for k, s in sc.items()}
    on = [k for k in lit if k in sc]
    order = [k for k in FAME if k in on] + sorted([k for k in on if k not in FAME], key=lambda k: bs[k])
    cor = pd.DataFrame({k: np.asarray(zs[k]).astype(float) for k in sc}).corr()
    keep = []
    for k in order:
        if all(abs(cor.loc[k, q]) < 0.86 for q in keep):
            keep.append(k)
    keep = keep[:50]
    E = np.nanmean(np.array([sc[k] for k in keep]), axis=0)
    return {"d": d, "day": day, "E": E, "lo": lo, "keep": keep, "sc": sc}


# ---------------------------------------------------------------- 화면
CSS = """.bi{max-width:960px;font-size:13px;color:#e5e7eb}.bi input{display:none}.bi .tabs{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 16px}
.bi .tabs label{cursor:pointer;padding:6px 12px;border-radius:6px;background:#1c1c1e;color:#a8a29e;font-size:12px}
.bi .pane{display:none}.bi .card{background:#1c1c1e;border-radius:10px;padding:22px 26px;margin-bottom:16px;box-shadow:0 6px 24px rgba(0,0,0,.18);position:relative;overflow:hidden}
.bi .card:before{content:"";position:absolute;inset:0;background:radial-gradient(ellipse at 50% -20%,rgba(234,179,8,.14),transparent 60%);pointer-events:none}
.bi .lab{font-size:11px;letter-spacing:.08em;color:#9ca3af}.bi .top{display:flex;align-items:flex-end;gap:36px}
.bi .t{font-size:12px;color:#9ca3af;margin-bottom:4px}.bi .s{font-size:64px;font-weight:300;line-height:1;color:#fafafa}
.bi .scale{margin-top:10px;font-size:12px;color:#a8a29e}.bi .gauge{flex:1;padding-bottom:8px}
.bi .track{position:relative;height:8px;border-radius:4px;background:linear-gradient(90deg,#1f5fd6,#3f3f46 50%,#e0313b)}
.bi .pin{position:absolute;top:-5px;width:2px;height:18px;background:#fafafa}.bi .ends{display:flex;justify-content:space-between;font-size:11px;color:#9ca3af;margin-top:6px}
.bi svg text{font-family:inherit}.bi .ax{fill:#78716c;font-size:10px}.bi .ml{fill:#93c5fd;font-size:10px}.bi .g{stroke:#2e2e33;stroke-width:1}
.bi table{width:100%;border-collapse:collapse;margin-top:10px}.bi td{padding:9px 6px;border-bottom:1px solid #2e2e33;white-space:nowrap}
.bi td.n{text-align:right;width:70px;color:#fafafa}.bi td.v{text-align:right;color:#a8a29e;width:300px}
.bi th{font-weight:400;color:#78716c;font-size:11px;text-align:left;padding:6px}.bi th.r{text-align:right}
.bi .sp{display:inline-flex;align-items:center;gap:12px}.bi .sv{display:inline-flex;flex-direction:column;text-align:right;line-height:1.4}
.bi .sv b{font-weight:400;color:#fafafa}.bi .sv i{font-style:normal;font-size:11px}
.bi .m p{margin:6px 0;color:#d6d3d1;line-height:1.7}.bi .m p.h{margin-top:16px;color:#fafafa;font-weight:500}"""


def chart(d, E, lo):
    st = max(0, len(E) - 52)
    xs, ys = d.index[st:], E[st:]
    w_, h_ = 880, 260
    px = lambda i: 40 + i * (w_ - 60) / max(1, len(ys) - 1)   # noqa: E731
    py = lambda v: 20 + (100 - v) * (h_ - 50) / 100            # noqa: E731
    path = "M" + " L".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(ys))
    grid = "".join(f"<line x1='40' x2='{w_ - 20}' y1='{py(v)}' y2='{py(v)}' class='g'/><text x='32' y='{py(v) + 4}' text-anchor='end' class='ax'>{v}</text>"
                   for v in (0, 25, 50, 75, 100))
    mon = "".join(f"<text x='{px(i):.1f}' y='{h_ - 8}' text-anchor='middle' class='ax'>{x:%y.%m}</text>"
                  for i, x in enumerate(xs) if i > 0 and xs[i - 1].month != x.month)
    mk = "".join(f"<circle cx='{px(j - st):.1f}' cy='{py(ys[j - st]):.1f}' r='4' fill='#1f5fd6' stroke='#1c1c1e' stroke-width='2'/>"
                 f"<text x='{px(j - st):.1f}' y='{py(ys[j - st]) + 18:.1f}' text-anchor='{'end' if j - st > len(ys) - 4 else 'middle'}' class='ml'>{d.index[j]:%m.%d} 바닥</text>"
                 for j in lo if j >= st)
    tip = "".join(f"<rect x='{px(i) - 8:.1f}' y='20' width='16' height='{h_ - 50}' fill='transparent'><title>{x:%Y-%m-%d}  {v:.0f}</title></rect>"
                  for i, (x, v) in enumerate(zip(xs, ys)))
    return f"<svg viewBox='0 0 {w_} {h_}' width='100%'>{grid}<path d='{path}' fill='none' stroke='#fafafa' stroke-width='2'/>{mk}{mon}{tip}</svg>"


def spark(c, ma, col, n):
    p, m = c[-63:], ma[-63:]
    lo_, hi_ = min(p.min(), np.nanmin(m)), max(p.max(), np.nanmax(m))
    f = lambda a: " ".join(f"{i * 150 / 62:.1f},{2 + (hi_ - v) * 30 / (hi_ - lo_ or 1):.1f}" for i, v in enumerate(a))   # noqa: E731
    return (f"<span class='sp'><svg width='150' height='34'><polyline points='{f(m)}' fill='none' stroke='{col}' stroke-width='1.5'/>"
            f"<polyline points='{f(p)}' fill='none' stroke='#fafafa' stroke-width='1.5'/></svg>"
            f"<span class='sv'><b>{c[-1]:.2f}</b><i style='color:{col}'>{n}주선 {ma[-1]:.2f}</i></span></span>")


def panel(d, kind, nd=104):
    """해석 칸 그래프: 해석에 나오는 지표를 그대로 보여 줌 (대표님 12/24 22:32, HTS 그림처럼).
    stoch = Slow Stochastic %K·%D, 20/80선 / cci = CCI(20), ±100선 / price = 주가·50일선·200일선 / macd = MACD·시그널·막대"""
    import talib as ta
    c, h, l_ = (d[k].values for k in ("c", "h", "l"))
    xs = d.index[-nd:]
    bars, fill = None, None
    if kind == "stoch":
        k_, dd = ta.STOCH(h, l_, c, 14, 3, 0, 3, 0)
        S = ((k_, "#2a9d8f", "%K"), (dd, "#e0313b", "%D"))
        lo_, hi_, lines, fill = 0, 100, (20, 50, 80), ("below", 20)
        lab = "Slow Stochastic (14, 3, 3) 주봉"
    elif kind == "cci":
        cc = ta.CCI(h, l_, c, 20)
        S = ((cc, "#2a9d8f", "CCI"),)
        m = max(150, np.nanmax(np.abs(cc[-nd:])) * 1.1)
        lo_, hi_, lines, fill = -m, m, (-100, 0, 100), ("below", -100)
        lab = "CCI(20) 주봉"
    elif kind == "price":
        S = ((c, "#fafafa", "주가"), (ta.SMA(c, 50), "#16a34a", "50일선"), (ta.SMA(c, 200), "#e0313b", "200일선"))
        allv = np.concatenate([x[-nd:] for x, _, _ in S])
        lo_, hi_ = np.nanmin(allv) * 0.98, np.nanmax(allv) * 1.02
        lines = ()
        lab = "주가와 이동평균 일봉"
    else:
        a, b, hh = ta.MACD(c)
        S = ((a, "#2a9d8f", "MACD"), (b, "#e0313b", "시그널"))
        bars = hh[-nd:]
        m = np.nanmax(np.abs(np.concatenate([a[-nd:], b[-nd:], bars]))) * 1.1 or 1
        lo_, hi_, lines = -m, m, (0,)
        lab = "MACD (12, 26, 9) 주봉"
    w_, h_ = 880, 150
    px = lambda i: 40 + i * (w_ - 60) / (nd - 1)                       # noqa: E731
    py = lambda v: 10 + (hi_ - v) * (h_ - 34) / (hi_ - lo_)            # noqa: E731
    out = ""
    if bars is not None:
        bw = (w_ - 60) / nd * 0.7
        for i, v in enumerate(bars):
            if v == v:
                y0, y1 = py(0), py(v)
                out += f"<rect x='{px(i) - bw / 2:.1f}' y='{min(y0, y1):.1f}' width='{bw:.1f}' height='{abs(y1 - y0):.1f}' fill='{'#2a9d8f' if v >= 0 else '#e0313b'}' opacity='.75'/>"
    if fill:
        lv = fill[1]
        a0 = S[0][0][-nd:]
        poly = [(px(i), py(min(v, lv))) for i, v in enumerate(a0) if v == v]
        if poly:
            out += "<polygon fill='#e0313b' opacity='.55' points='" + " ".join(f"{x:.1f},{y:.1f}" for x, y in poly) + \
                   f" {poly[-1][0]:.1f},{py(lv):.1f} {poly[0][0]:.1f},{py(lv):.1f}'/>"
    ref = (20, 80, -100, 100) if kind in ("stoch", "cci") else (0,)   # 기준선은 밝게, 가운데 선은 흐리게 (대표님 12/24 22:35)
    grid = "".join(f"<line x1='40' x2='{w_ - 20}' y1='{py(v):.1f}' y2='{py(v):.1f}' stroke='{'#c4c0ba' if v in ref else '#45454c'}'"
                   f" stroke-width='{1.2 if v in ref else 1}' stroke-dasharray='{'6 4' if v in ref and v else 'none'}'/>"
                   f"<text x='32' y='{py(v) + 4:.1f}' text-anchor='end' font-size='11' fill='{'#fafafa' if v in ref else '#78716c'}'>{v:+g}</text>".replace("+0<", "0<")
                   for v in lines)
    if kind == "stoch":
        grid = grid.replace(">+", ">")
    if kind == "price":
        grid = "".join(f"<text x='32' y='{py(v) + 4:.1f}' text-anchor='end' class='ax'>{v:.0f}</text>"
                       for v in np.linspace(lo_, hi_, 4)[1:3])
    pl = ""
    for s_, col, _ in S:
        pts = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(s_[-nd:]) if v == v)
        pl += f"<polyline fill='none' stroke='{col}' stroke-width='1.6' points='{pts}'/>"
    mon = "".join(f"<text x='{px(i):.1f}' y='{h_ - 6}' text-anchor='middle' class='ax'>{x:%y.%m}</text>"
                  for i, x in enumerate(xs) if i > 0 and xs[i - 1].month != x.month)
    a0 = S[0][0][-nd:]
    tip = "".join(f"<rect x='{px(i) - 3.3:.1f}' y='10' width='6.6' height='{h_ - 34}' fill='transparent'><title>{x:%Y-%m-%d}  "
                  + "  ".join(f"{nm} {s_[-nd:][i]:.1f}" for s_, _, nm in S if s_[-nd:][i] == s_[-nd:][i]) + "</title></rect>"
                  for i, x in enumerate(xs) if a0[i] == a0[i])
    key = " ".join(f"<span style='color:{col}'>━ {nm}</span>" for _, col, nm in S)
    return (f"<div style='margin:10px 0 4px;font-size:11px;color:#9ca3af'>{lab} {key}</div>"
            f"<svg viewBox='0 0 {w_} {h_}' width='100%'>{out}{grid}{pl}{mon}{tip}</svg>")

def facts(d, day):
    import talib as ta
    c, h, l_ = (d[k].values for k in ("c", "h", "l"))
    return {"macd": ta.MACD(c)[0][-1], "stoch": ta.STOCH(h, l_, c, 14, 3, 0, 3, 0)[0][-1], "cci": ta.CCI(h, l_, c, 20)[-1],
            "w20": ta.SMA(c, 20), "w50": ta.SMA(c, 50), "wc": c,
            "ma50": ta.SMA(day["c"].values, 50), "ma200": ta.SMA(day["c"].values, 200), "c": day["c"].values}


def words(name, r, f):
    """해석 칸: 숫자에 따라 문장을 고름 (차차 다듬음, 대표님 12/24 02:55)"""
    E, d = r["E"], r["d"]
    s, s20 = E[-1], E[-5] if len(E) > 5 else E[0]
    band = ("최대 과매도 구간 근처" if s <= 20 else "과매도 쪽" if s <= 40 else "중간" if s < 60 else "과매수 쪽" if s < 80 else "최대 과매수 구간 근처")
    mv = f"한 달 전 {s20:.0f}에서 {abs(s - s20):.0f}점 {'올라왔습니다' if s >= s20 else '내려왔습니다'}."
    last_lo = max(r["lo"])
    if last_lo >= len(E) - 26:
        mv += f"<br>{d.index[last_lo]:%m월 %d일}에 끝난 주의 바닥({E[last_lo]:.0f})" + (f" 뒤 {len(E) - 1 - last_lo}주가 지났습니다." if len(E) - 1 > last_lo else "이 가장 최근 바닥입니다.")
    st, cc = f["stoch"], f["cci"]
    sh = [f"주봉 Slow Stochastic %K는 {st:.0f}로, " + ("과매수 기준선 80 위입니다." if st >= 80 else "과매도 기준선 20 아래입니다." if st <= 20 else "20과 80 사이입니다."),
          f"주봉 CCI(20)는 {cc:+.0f}로, " + ("과매수 기준선 +100 위입니다." if cc >= 100 else "과매도 기준선 −100 아래입니다." if cc <= -100 else "±100 사이입니다.")]
    c, m50, m200 = f["c"][-1], f["ma50"][-1], f["ma200"][-1]
    tr = [f"주가 {c:.2f}은 50일선({m50:.2f}) {'위' if c >= m50 else '아래'}에 있습니다.",
          f"200일선({m200:.2f})은 {'넘어 있습니다' if c >= m200 else '아직 넘지 못했습니다'}.",
          f"주봉 MACD는 {f['macd']:+.2f}로 0 {'위' if f['macd'] >= 0 else '아래'}입니다."]
    if s <= 30:
        sm = "바닥 구간에 있습니다."
    elif s < 60:
        sm = "바닥 구간은 벗어났고, 아직 과매수는 아닙니다."
    else:
        sm = "바닥 구간과 거리가 멉니다." + (" 중기 추세는 200일선을 넘기 전까지 회복 단계입니다." if c < m200 else "")
    p = lambda h_, b: f"<p class='h'>{h_}</p><p>{b}</p>"   # noqa: E731
    return (f"<div class='card m'><div class='lab'>해석</div>{p('1. 지금 위치: ' + band, f'{name} BI는 {s:.0f}입니다.<br>' + mv)}"
            f"{p('2. 과매수·과매도 지표', sh[0])}{panel(d, 'stoch')}<p>{sh[1]}</p>{panel(d, 'cci')}{p('3. 추세 지표', '<br>'.join(tr[:2]))}{panel(r['day'], 'price', 126)}<p>{tr[2]}</p>{panel(d, 'macd')}{p('4. 정리', sm)}</div>")


def pane(code, tk, name, r):
    d, E = r["d"], r["E"]
    f = facts(d, r["day"])
    s = E[-1]
    rows = ""
    for k, nm in ROWS:
        v = f"{r['sc'][k][-1]:.0f}" if k in r["sc"] else "–"
        val = {"MACD": f"{f['macd']:+.2f}", "Slow Stochastic %K": f"{f['stoch']:.0f}", "CCI(20)": f"{f['cci']:+.0f}",
               "20주선": spark(f["wc"], f["w20"], "#16a34a", 20), "50주선": spark(f["wc"], f["w50"], "#e0313b", 50)}[nm]
        rows += f"<tr><td>{nm}</td><td class='n'>{v}</td><td class='v'>{val}</td></tr>"
    top = (f"<div class='card'><div class='top'><div><div class='t' style='letter-spacing:.08em'>Bottom Index</div><div class='t'>{d.index[-1]:%Y년 %m월 %d일}에 끝난 주 · {esc(tk)} 종가 {d['c'].iloc[-1]:.2f}</div>"
           f"<div class='lab'>{esc(code)} BI · {esc(name)}</div><div class='s'>{s:.0f}</div><div class='scale'>100: 최대 과매수, 0: 최대 과매도 구간</div></div>"
           f"<div class='gauge'><div class='track'><div class='pin' style='left:{s:.0f}%'></div></div>"
           f"<div class='ends'><span>0 과매도</span><span>50</span><span>100 과매수</span></div></div></div></div>")
    return (top + f"<div class='card'><div class='lab'>1년 흐름</div>{chart(d, E, r['lo'])}</div>"
            f"<div class='card'><div class='lab'>지표별 점수</div><table><tr><th>지표</th><th class='r'>점수</th>"
            f"<th class='r'>그 주 값 <span style='color:#fafafa'>━ 주가</span> <span style='color:#16a34a'>━ 20주선</span> <span style='color:#e0313b'>━ 50주선</span></th></tr>{rows}</table></div>"
            + words(code, r, f))


def run(ctx):
    if "Op" not in ctx:
        x = ctx["L"][ctx["L"]["항목"] == "시가"]
        ctx["Op"] = x.pivot_table(index="날짜", columns="티커", values="값", aggfunc="last").sort_index()
    done = []
    for code, tk, name in BI:
        try:
            done.append((code, tk, name, one(frame(ctx, tk), tk)))
        except Exception as e:   # noqa: BLE001   하나가 안 되면 그 BI만 빼고 나머지는 보임
            print(f"[BI] {code} 계산 못 함: {type(e).__name__}: {str(e)[:150]}", flush=True)
            if "WARN" in ctx:
                ctx["WARN"].append(f"BI {code}: {type(e).__name__}")
    if not done:
        raise RuntimeError("BI를 하나도 만들지 못함")
    radios = "".join(f"<input type='radio' name='bi' id='bi{i}'{' checked' if i == 0 else ''}>" for i in range(len(done)))
    tabs = "".join(f"<label for='bi{i}'>{esc(c)} {r['E'][-1]:.0f}</label>" for i, (c, _, _, r) in enumerate(done))
    panes = "".join(f"<div class='pane p{i}'>{pane(c, t, n, r)}</div>" for i, (c, t, n, r) in enumerate(done))
    sel = "".join(f".bi #bi{i}:checked~.panes .p{i}{{display:block}}.bi #bi{i}:checked~.tabs label[for=bi{i}]{{background:#eab308;color:#1c1c1e}}"
                  for i in range(len(done)))
    section = (f"<style>{CSS}{sel}</style><div class='bi'><div style='color:#1c1c1e;margin-bottom:14px'><b style='font-weight:600'>堂島 蘭 / Dojima Ran</b>"
               f" <span style='color:#57534e;font-size:12px'>Chart Center</span></div>{radios}<div class='tabs'>{tabs}</div><div class='panes'>{panes}</div></div>")
    for c, _, _, r in done:
        print(f"[BI] {c} {r['E'][-1]:.0f}점 (지표 {len(r['keep'])}개)", flush=True)
    return {"key": "6", "section": section, "score": {c: (f"{r['E'][-1]:.0f}", r["day"].index[-1]) for c, _, _, r in done}}
