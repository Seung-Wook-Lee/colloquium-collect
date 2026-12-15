"""홈페이지 묶음 만들기 — 예전 잠금 홈페이지(site/index.html, 대표님 12/14 01:29 "예전 잠금 그대로")가 읽는 모양 그대로.

묶음(JSON): {made, meeting: {home, sections{"1".."5"}, figs[], bong[], script{}}, reports: {when, made, centers[{no,name,url,pages[png]}]}, ui: {css, js}}
- 첫 화면(home): 센터 칸 다섯 개. 칸 제목은 잠금 화면이 "n. Market Center"처럼 붙이고, 모두 한 줄(대표님 01:33 "가운데만 2줄 거슬림").
- 센터 화면(sections): 그래프는 그림(PNG)으로 넣음 — 인터넷 글꼴·그래프 프로그램이 안 열려도 늘 보이게.
- Meeting Room(reports): 센터마다 그래프 그림을 한 장씩.
"""
import base64
import html
import io
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams.update({"font.family": ["NanumGothic", "NanumBarunGothic", "DejaVu Sans"], "axes.unicode_minus": False, "font.size": 10})
HERE = os.path.dirname(os.path.abspath(__file__))
RED, GREY, INK, BLUE = "#d62728", "#c4c4c4", "#333333", "#1f5fbf"
COLOR = {1: ("#064e2f", "#137a4b"), 2: ("#1d4ed8", "#3b82f6"), 3: ("#a16207", "#eab308"), 4: ("#b91c1c", "#ef4444"), 5: ("#6d28d9", "#a855f7"), 6: ("#111111", "#4b5563")}
LINE = {"M01": [15], "M02": [0.7], "M03": [-3.0], "M04": [30, 25], "M05": [1.0], "M06": [99.75],
        "M07": [47.5], "M08": [3.7], "M09": [4.8], "M10": []}


def png(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=130, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()


def img(b64, alt=""):
    return f"<img class='g' alt='{html.escape(alt)}' src='data:image/png;base64,{b64}'>" if b64 else ""


def esc(x):
    return html.escape(str(x))


def num(x, f="{:.1f}"):
    return "" if x is None or (isinstance(x, float) and np.isnan(x)) else f.format(x)


# ---------------------------------------------------------------- 그래프
def bars(k, name, rule, s, lit, now):
    """마켓센터 기준 하나: 켜진 날 빨강 막대, 기준선 점선, 최근 3년(공포와 탐욕 1년)"""
    yrs = 1 if k == "M01" else 3
    s = s.dropna()
    if s.empty:
        return ""
    s = s[s.index >= now - pd.DateOffset(years=yrs)]
    if s.empty:
        return ""
    on = lit.reindex(s.index).fillna(0) > 0
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    ax.bar(s.index, s.values, width=1.0 if yrs == 1 else 1.6, color=np.where(on, RED, GREY), linewidth=0)
    for y in LINE[k]:
        ax.axhline(y, color=INK, lw=1, ls=(0, (4, 3)))
    lo, hi = min(s.min(), *(LINE[k] or [s.min()])), max(s.max(), *(LINE[k] or [s.max()]))
    pad = (hi - lo) * 0.08 or 1
    ax.set_ylim(lo - pad if (lo < 0 or k in ("M05", "M08", "M09")) else 0, hi + pad)
    ax.set_title(f"{name}   (켜짐: {rule} · 최근 {yrs}년)", loc="left", fontsize=11, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#eee")
    ax.text(1, 1.02, f"{s.index[-1]:%Y-%m-%d}  {s.iloc[-1]:.2f}", transform=ax.transAxes, ha="right", fontsize=9,
            color=RED if on.iloc[-1] else INK)
    return png(fig)


def lw(s, name, unit="", dec=2, kind="band", ref=None, band=None, reg=None, years=3, big=None):
    """커서를 대면 값이 뜨는 그래프 자리 (ui/chart.js lwDraw). 자료는 5년만 실음, 처음 보이는 기간 = years"""
    s = s.dropna()
    top = (f"<div class='lwb'>" + (f"<b>{esc(big[0])}</b>" if big[0] else "") + f"<span>{esc(big[1])}</span>" + (f"<small>{esc(big[2])}</small>" if len(big) > 2 and big[2] else "")
           + "</div>") if big else ""
    if s.empty:
        return f"<div class='lw'>{top}<div class='lwh'>{esc(name)}</div><div class='ts-note'>결측: 자료가 비어 그리지 못했습니다.</div></div>"
    s = s[s.index >= s.index[-1] - pd.DateOffset(years=5)]
    if reg is not None:
        r = reg.reindex(s.index)
        d = [[f"{i:%Y-%m-%d}", round(float(v), dec), None if g != g else int(g)] for i, v, g in zip(s.index, s.values, r.values)]
    else:
        d = [[f"{i:%Y-%m-%d}", round(float(v), dec)] for i, v in zip(s.index, s.values)]
    spec = json.dumps({"kind": kind, "name": name, "unit": unit, "dec": dec, "ref": ref or [], "band": band or [], "years": years, "d": d},
                      ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (f"<div class='lw'>{top}<div class='lwh'>{esc(name)}<span>{s.index[-1]:%Y-%m-%d} · {s.iloc[-1]:.{dec}f}{esc(unit)}</span></div>"
            f"<div class='lwc'></div><div class='tip'></div><script type='application/json'>{spec}</script></div>")


def vbars(title, items, unit="", note=""):
    """세로 막대 (HTML): 플러스 초록, 마이너스 분홍 (대표님 12/14 16:04). items = [(이름, 값)]"""
    v = [x for _, x in items if x == x and x is not None]
    top = max([abs(x) for x in v] or [1]) or 1
    cols = ""
    for nm, x in items:
        if x != x or x is None:
            cols += f"<div class='bc'><div class='bv na'>—</div><div class='bt'></div><div class='bz'></div><div class='bb'></div><div class='bl'>{esc(nm)}</div></div>"
            continue
        h = max(2, round(abs(x) / top * 100))
        bar = f"<i class='{'p' if x >= 0 else 'm'}' style='height:{h}%'></i>"
        cols += (f"<div class='bc'><div class='bv {'p' if x >= 0 else 'm'}'>{x:+,.0f}</div><div class='bt'>{bar if x >= 0 else ''}</div><div class='bz'></div>"
                 f"<div class='bb'>{bar if x < 0 else ''}</div><div class='bl'>{esc(nm)}</div></div>")
    return (f"<div class='bx'><div class='lwh'>{esc(title)}<span>{esc(unit)}</span></div><div class='bg'>{cols}</div>"
            + (f"<div class='bn'>{esc(note)}</div>" if note else "") + "</div>")


def hbar(v, title, unit="백만원"):
    """한국 순매수 막대: 플러스 초록, 마이너스 분홍 (대표님 12/14 16:04)"""
    v = pd.Series(v).dropna().sort_values()
    if v.empty:
        return ""
    fig, ax = plt.subplots(figsize=(7.2, max(2.2, 0.32 * len(v) + 0.8)))
    ax.barh(v.index, v.values, color=np.where(v.values >= 0, "#0b5a35", "#ec4899"))
    ax.axvline(0, color=INK, lw=.8)
    ax.set_title(f"{title} ({unit})", loc="left", fontsize=11, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#eee")
    return png(fig)


# ---------------------------------------------------------------- 표
def table(df, cols, fmt=None, hi=None, bars=(), detail=None):
    """df 줄 = 종목. hi(칸, 값) → 'up'(빨강)/'dn'(파랑)/''. bars = 값 뒤에 가는 막대(0 기준, 플러스 짙은 녹색·마이너스 짙은 분홍)를 그릴 칸"""
    fmt = fmt or {}
    span = {c: float(np.nanmax(np.abs(pd.to_numeric(df[c], errors="coerce")))) if c in df and pd.to_numeric(df[c], errors="coerce").notna().any() else 0 for c in bars}
    # 번호 칸은 작고 옅게, 이름·결과는 굵게 (대표님 12/16 04:17 "번호는 작게 결과와 제목은 두껍게")
    th = "".join(f"<th class='no'>{esc(c)}</th>" if c == "번호" else f"<th>{esc(c)}</th>" for c in cols)
    trs = []
    for _, r in df.iterrows():
        tds = []
        for c in cols:
            x = r.get(c, np.nan)
            isnum = not isinstance(x, str) and pd.notna(x)
            cls = hi(c, x) if (hi and isnum) else ""
            cls = (cls + " no").strip() if c == "번호" else cls
            s = x if isinstance(x, str) else (num(x, fmt.get(c, "{:.1f}")) if isnum else "")
            dv = f" data-v='{float(x)}'" if isnum else ""   # 정렬용 값 (대표님 12/15 15:45 "솔팅이 되어야지")
            bar = ""
            if isnum and span.get(c):
                w = min(abs(float(x)) / span[c], 1) * 26   # 막대는 칸 왼쪽(가운데선 30%), 숫자는 오른쪽 — 겹치지 않게
                bar = (f"<i class='bar {'p' if x >= 0 else 'n'}' style='{'left:30%' if x >= 0 else 'right:70%'};width:{w:.1f}%'></i><i class='zero'></i>")
            tds.append(f"<td class='{cls}{' b' if bar else ''}'{dv}>{bar}<span>{esc(s)}</span></td>" if s != '' else f"<td class='{cls}'><span class=na>—</span></td>")
        if detail:   # 줄을 누르면 그 기업의 모든 값이 아래 표로 펼쳐짐 (대표님 12/15 21:44)
            sub = table(pd.DataFrame([r]), detail, fmt, hi).replace("<div class='tw'><table class='t'>", "<div class='tw'><table class='t sub'>")
            trs.append("<tr class='rw'>" + "".join(tds) + f"</tr><tr class='dt' hidden><td colspan='{len(cols)}'>{sub}</td></tr>")
            continue
        trs.append("<tr>" + "".join(tds) + "</tr>")
    return f"<div class='tw'><table class='t'><thead><tr>{th}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>"


def rules(items):
    out = []
    for i, it in enumerate(items, 1):
        a, b = it[0], it[1]
        c = f" <i>({esc(it[2])})</i>" if len(it) > 2 and it[2] else ""
        out.append(f"<div><b>{i}. {esc(a)}</b> — {esc(b)}{c}</div>")
    return "<div class='rl'>" + "".join(out) + "</div>"


CSS = """
.t tr.rw{cursor:pointer}.t tr.rw.op td{background:#f6f8fa}.t tr.dt>td{padding:4px 12px 14px;background:#f6f8fa;text-align:left}
.t tr.dt .tw{margin:0;border-color:#e5e7eb}.t.sub{font-size:.75rem}.t.sub th{position:static}
.ts-sec h3{font-size:1.5rem;margin:0 0 4px}.ts-sec .sub{color:#64748b;font-size:.85rem;margin:0 0 16px}
.ts-sec h4{font-size:1.05rem;margin:26px 0 10px;padding-left:10px;border-left:4px solid var(--c,#334155)}
.ts-big{display:flex;gap:14px;flex-wrap:wrap;margin:0 0 8px}.ts-big .k{background:#fff;border-radius:12px;padding:12px 18px;box-shadow:0 2px 10px rgba(15,23,42,.06)}
.ts-big .k b{display:block;font-size:1.8rem}.ts-big .k span{font-size:.8rem;color:#64748b}
.ts-sec img.g{width:100%;max-width:860px;display:block;background:#fff;border-radius:12px;box-shadow:0 2px 10px rgba(15,23,42,.06);margin:0 0 14px;padding:6px}
.ts-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(440px,1fr));gap:14px}.ts-grid img.g{margin:0}
.tw{overflow-x:auto;margin:0 0 18px;background:#fff;border:1px solid #e5e7eb;display:inline-block;max-width:100%}.t{border-collapse:collapse;background:#fff;font-size:.8rem;font-variant-numeric:tabular-nums}
.t th,.t td{border-bottom:1px solid #f1f3f6;padding:7px 16px;text-align:right;white-space:nowrap}
.t th{background:#fff;color:#64748b;font-size:.7rem;font-weight:600;letter-spacing:.02em;border-bottom:1px solid #d1d5db;cursor:pointer;user-select:none;position:sticky;top:0}
.t th:hover{color:#0f172a}.t th.s{color:#0f172a}.t th.s::after{content:' ▼';font-size:.6rem}.t th.s.a::after{content:' ▲'}
.t td:first-child{font-weight:700;color:#0f172a}.t td.b{position:relative;min-width:150px}.t td.b .zero{position:absolute;left:30%;top:22%;height:56%;width:1px;background:#cbd5e1}.t td.b span{position:relative}
.t td.b .bar{position:absolute;top:32%;height:36%;opacity:.55;border-radius:0}.t td.b .bar.p{background:#0b5a35}.t td.b .bar.n{background:#be185d}.t tbody tr:hover td{background:#f8fafc}.t tbody tr:last-child td{border-bottom:0}
.t td:first-child,.t th:first-child,.t td:nth-child(2),.t th:nth-child(2){text-align:left}
.t td.up{color:#c0392b;font-weight:700}.t td.g{color:#0b5a35;font-weight:700}.t td.qb{background:#dcfce7;color:#0b5a35;font-weight:700}.t td.qs{background:#fce7f3;color:#be185d;font-weight:700}.t td.dn{color:#1f5fbf;font-weight:700}.na{color:#cbd5e1}
.t.mk td:nth-child(2),.t.mk th:nth-child(2){text-align:center}.t.mk td:nth-child(3),.t.mk th:nth-child(3){text-align:left;padding-right:40px}.t small.full{display:block;font-size:.68rem;color:#94a3b8;font-weight:400;margin-top:2px}.lamp{display:inline-block;width:16px;height:16px;border-radius:50%;vertical-align:middle}.lamp.on{background:radial-gradient(circle at 35% 35%,#2f8f5a,#0b5a35 60%,#14532d);box-shadow:0 0 6px #0b5a35}.lamp.off{background:radial-gradient(circle at 35% 35%,#fca5a5,#dc2626 60%,#7f1d1d);box-shadow:0 0 6px #ef4444}
.rl{font-size:.8rem;color:#475569;line-height:1.7;background:#fff;border-radius:12px;padding:12px 16px;margin:6px 0 0}
.rl i{color:#94a3b8}.ts-note{font-size:.85rem;color:#475569;background:#fffbeb;border-left:4px solid #f59e0b;padding:8px 12px;border-radius:6px;margin:8px 0 14px}
"""

HOME_CSS = """
.root>h1{margin:6px 0 2px}
.cols{display:grid;grid-template-columns:repeat(5,minmax(0,1fr))}
.c{background:#fff;border-radius:14px;overflow:hidden;box-shadow:0 2px 10px rgba(15,23,42,.07)}
.c .head{color:#fff;padding:10px 14px}
#home .c .head .t{white-space:nowrap!important;overflow:hidden;font-size:clamp(.7rem,1vw,1rem)!important;min-width:0}
.c .body{padding:12px 14px 14px}.c .big{font-size:1.75rem;font-weight:800;line-height:1.1}.c .big small{font-size:.85rem;color:#94a3b8;font-weight:600}
.c .sub{font-size:.75rem;color:#475569;margin:4px 0 10px}.c .rows{display:flex;flex-direction:column;gap:6px}
.c .row{background:#f8fafc;border-radius:8px;padding:6px 10px}.c .row .k{font-size:.68rem;color:#64748b}.c .row .v{font-size:.8rem;line-height:1.45}
@media (max-width:1100px){.cols{grid-template-columns:repeat(2,minmax(0,1fr))}}
#staff{display:flex;flex-wrap:wrap;gap:16px;justify-content:center;margin:22px 0 10px}
#staff .pa{width:330px;background:#fff;border-radius:16px;box-shadow:0 2px 10px rgba(15,23,42,.07);display:flex;gap:14px;padding:16px;align-items:center;text-align:left}
#staff .pa.go{cursor:pointer}#staff .pa.go:hover{box-shadow:0 4px 16px rgba(15,23,42,.16)}
#staff .mono{flex:none;width:76px;height:76px;border-radius:50%;display:flex;align-items:center;justify-content:center;font:700 38px 'Noto Serif CJK JP','Noto Serif JP',serif;color:#fff}
#staff .nm{font:700 22px 'Noto Serif CJK JP','Noto Serif JP',serif;color:#0f172a}#staff .en{font:400 13px Georgia,serif;color:#475569}
#staff .role{font-size:12px;color:#64748b;margin-top:4px}#staff .st{font-size:12px;margin-top:6px;background:#f8fafc;border-radius:8px;padding:5px 8px;color:#334155}
#staff .muted{opacity:.55}
"""


def card(n, title, big, small, sub, rows):
    a, b = COLOR[n]
    rr = "".join(f"<div class='row'><div class='k'>{esc(k)}</div><div class='v'>{esc(v)}</div></div>" for k, v in rows)
    return (f"<div data-testid='stColumn'><div class='c'><div class='head' style='background:linear-gradient(90deg,{a},{b})'>"
            f"<span class='t'>{esc(title)}</span></div><div class='body'><div class='big'>{esc(big)}<small>{esc(small)}</small></div>"
            f"<div class='sub'>{esc(sub)}</div><div class='rows'>{rr}</div></div></div>"
            f"<div class='st-key-open_{n}'><button data-open='{n}'>열기</button></div></div>")


def person(k, name, en, role, line, grad, n=None):
    """페르소나 인물 카드 (대표님 12/15 00:09 A안, '첫 직원' 글자 없음). n이 있으면 누르면 그 화면."""
    go = f" go' onclick='openCenter({n})" if n else " muted"
    return (f"<div class='pa{go}'><div class='mono' style='background:linear-gradient(135deg,{grad})'>{esc(k)}</div>"
            f"<div><div class='nm'>{esc(name)}</div><div class='en'>{esc(en)}</div><div class='role'>{esc(role)}</div>"
            f"<div class='st'>{esc(line)}</div></div></div>")


def home(cards, staff=()):
    st = f"<div id='staff'>{''.join(staff)}</div>" if staff else ""
    return (f"<style>{HOME_CSS}</style><div class='root'><h1>Studio Tom &amp; Soo Daily Meeting</h1>"
            f"<div class='cols'>{''.join(cards)}</div>{st}</div>")


BASE = None   # 자료 기준일 (build.main이 넣음)


def section(n, title, body):
    sub = f"자료 기준 : {BASE:%Y.%m.%d}" if BASE is not None and BASE == BASE else ""
    return (f"<style>{CSS}</style><div class='ts-sec' style='--c:{COLOR[n][0]}'><h3>{esc(title)}</h3>"
            f"<div class='sub'>{esc(sub)}</div>{body}</div>")


def ui():
    d = os.path.join(HERE, "ui")
    r = lambda f: open(os.path.join(d, f), encoding="utf-8").read()   # noqa: E731
    return {"css": r("ui.css"), "js": r("ui.js"), "chart": r("chart.js"), "ran": r("ran.js"), "lwc": r("lightweight-charts.js")}


UI_HOOK = ("<style id='ui-css'>{css}</style>"
           "<img alt='' hidden src='data:image/png;base64,AA' onerror=\"if(typeof D!=='undefined'&&D.ui)new Function(D.ui.js)()\">")
