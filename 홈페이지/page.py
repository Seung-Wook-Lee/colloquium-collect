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
.ts-sec h3{font-size:1.15rem;margin:0 0 4px}.ts-sec .sub{color:#64748b;font-size:.85rem;margin:0 0 16px}
.ts-sec h4{font-size:1.05rem;margin:26px 0 10px;padding-left:10px;border-left:4px solid var(--c,#334155)}
.ts-big{display:flex;gap:14px;flex-wrap:wrap;margin:0 0 8px}.ts-big .k{background:#fff;border-radius:12px;padding:12px 18px;box-shadow:0 2px 10px rgba(15,23,42,.06)}
.ts-big .k b{display:block;font-size:1.05rem;font-weight:800}.ts-big .k span{font-size:.8rem;color:#64748b}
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
.tw.mkw{display:block;max-width:760px}.t.mk{width:100%}.t.mk td,.t.mk th{white-space:normal;vertical-align:middle;padding:9px 12px}.t.mk td:first-child,.t.mk th:first-child{text-align:center;width:44px}.t.mk td:nth-child(2),.t.mk th:nth-child(2){text-align:left}.t.mk td:nth-child(3),.t.mk th:nth-child(3){text-align:right;width:34%}.t.mk td:nth-child(3) b{color:#0f172a}.t small.full{display:block;font-size:.68rem;color:#94a3b8;font-weight:400;margin-top:2px}.lamp{display:inline-block;width:16px;height:16px;border-radius:50%;vertical-align:middle}.lamp.on{background:radial-gradient(circle at 35% 35%,#2f8f5a,#0b5a35 60%,#14532d);box-shadow:0 0 6px #0b5a35}.lamp.off{background:radial-gradient(circle at 35% 35%,#fca5a5,#dc2626 60%,#7f1d1d);box-shadow:0 0 6px #ef4444}
.rl{font-size:.8rem;color:#475569;line-height:1.7;background:#fff;border-radius:12px;padding:12px 16px;margin:6px 0 0}
.rl i{color:#94a3b8}.ts-note{font-size:.85rem;color:#475569;background:#fffbeb;border-left:4px solid #f59e0b;padding:8px 12px;border-radius:6px;margin:8px 0 14px}
"""

# 센터 색은 번호가 아니라 센터 이름에 붙인다 (대표님 12/16 06:00 — 순서를 바꾸자 번호에 붙은 색이 섞였음).
# 파랑·빨강은 하락·상승에만 쓰므로 Value Center는 청록 (06:06).
CENTER = {"Market Center": ("#16a34a", "#4ade80"), "Flow Analysis Center": ("#ef4444", "#f87171"),
          "Value Center": ("#0d9488", "#2dd4bf"), "Chart Center": ("#eab308", "#facc15"), "Quant Center": ("#a855f7", "#c084fc")}
PERSONA = {"Chart Center": "#eab308", "News": "#0e7490"}   # 이름 쪽에 빨간색 쓰지 않음 (대표님 12/16 21:49)

# 첫 화면 (대표님 12/16 06:05~06:19): 회사 이름만, 세 제목(Analysis Centers·Meeting Room·Personas)은 같은 크기,
# 카드·판·명함·단추는 다크 모드, 센터 카드는 카드 안 위에서 센터 색 등이 비춤(위쪽 일직선 빛 띠 없음), 바탕은 한지(ui.css), 간격 넉넉하게.
HOME_CSS = """
#home .root{max-width:1400px;margin:0 auto;padding:40px 48px 72px}
#home .root>h1{font:700 1.6rem 'Libre Baskerville',Georgia,serif!important;color:#1c1917;margin:0 0 4px!important}
#home .made{font-size:.74rem;color:#78716c;margin:0 0 8px}
#home .hlab{display:flex;align-items:baseline;gap:10px;margin:56px 0 20px}
#home .hlab b{font:700 1.1rem 'Libre Baskerville',Georgia,serif;color:#1c1917}#home .hlab span{font-size:.74rem;color:#78716c}
#home .hcols,#home .hpeople{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:32px}
#home .hc{position:relative;display:flex;flex-direction:column;border-radius:16px;padding:24px 24px 22px;color:#fff;cursor:pointer;
  background:radial-gradient(90% 55% at 50% 0%,color-mix(in srgb,var(--a) 45%,#111a2c) 0%,#111a2c 70%);border:1px solid rgba(255,255,255,.06);
  box-shadow:0 16px 34px -12px rgba(28,25,23,.55);transition:transform .15s,box-shadow .15s}
#home .hc:hover{transform:translateY(-3px);box-shadow:0 22px 40px -12px rgba(28,25,23,.6)}
#home .hc .n{font:600 .68rem Inter,sans-serif;letter-spacing:.08em;color:var(--a2)}
#home .hc .w{font:700 1rem 'Libre Baskerville',Georgia,serif;margin-top:4px;line-height:1.35}
#home .hc .big{font:800 1.05rem Inter,'Noto Sans KR',sans-serif;margin-top:22px;line-height:1.4;letter-spacing:0;color:#f8fafc}
#home .hc .big small{font:500 .76rem Inter,'Noto Sans KR',sans-serif;color:#94a3b8;margin-left:4px;letter-spacing:0}
#home .hc .s{font-size:.76rem;color:#cbd5e1;margin-top:10px;line-height:1.5}
#home .hc .k{font-size:.68rem;color:#64748b;margin-top:20px;padding-top:14px;border-top:1px solid rgba(255,255,255,.08)}
#home .hc .v{font-size:.84rem;font-weight:700;margin-top:6px;line-height:1.6}
#home .hc .go{margin-top:auto;padding-top:16px;font-size:.74rem;font-weight:600;color:var(--a2)}
#home .hroom{display:flex;justify-content:space-between;align-items:center;gap:16px;border-radius:16px;padding:22px 30px;background:#111a2c;color:#fff;
  border:1px solid rgba(255,255,255,.06);box-shadow:0 16px 34px -12px rgba(28,25,23,.55)}
#home .hroom .rs{font-size:.86rem;color:#94a3b8}#home .hroom .rs b{color:#f8fafc;margin-left:10px}
#home .hroom button{background:#f8fafc!important;color:#0f172a!important;border:0!important;border-radius:999px!important;font:700 .86rem Inter,sans-serif!important;padding:11px 24px!important;cursor:pointer;white-space:nowrap;min-height:0!important}
#home .pp{position:relative;border-radius:16px;padding:22px 24px;background:#111a2c;color:#fff;border:1px solid rgba(255,255,255,.06);box-shadow:0 16px 34px -12px rgba(28,25,23,.55)}
#home .pp.go{cursor:pointer}#home .pp.go:hover{transform:translateY(-3px)}
#home .pp .mono{width:58px;height:58px;border-radius:50%;display:flex;align-items:center;justify-content:center;font:700 27px 'Noto Serif CJK JP','Noto Serif JP',serif;color:#fff;box-shadow:0 0 0 2px #111a2c,0 0 0 4px var(--pc)}
#home .pp .tag{display:inline-block;margin-top:16px;font-size:.68rem;font-weight:700;color:var(--pc);border:1px solid color-mix(in srgb,var(--pc) 45%,transparent);border-radius:99px;padding:3px 10px}
#home .pp .nm{font:700 1.15rem 'Noto Serif CJK JP','Noto Serif JP',serif;margin-top:10px}#home .pp .en{font:.74rem Georgia,serif;color:#94a3b8}
#home .pp .today{font-size:.8rem;font-weight:700;margin-top:10px;line-height:1.5}#home .pp .today span{display:block;font-size:.68rem;font-weight:500;color:#64748b}
#home .pp .op{position:absolute;right:20px;top:22px;font-size:.72rem;font-weight:600;color:var(--pc)}
#home .pp.muted .nm,#home .pp.muted .today{color:#94a3b8}
@media(max-width:1100px){#home .hcols,#home .hpeople{grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}}
@media(max-width:760px){#home .root{padding:26px 18px 48px}#home .root>h1{font-size:1.35rem!important}#home .pp .op{display:none}#home .hlab{margin:40px 0 16px}
  #home .hcols{grid-template-columns:1fr;gap:18px}#home .hpeople{grid-template-columns:1fr 1fr;gap:14px}#home .hroom{padding:18px 20px}#home .hroom .rs b{display:block;margin:4px 0 0}}
"""


def card(n, title, big, small, sub, rows):
    """센터 카드 하나. n = 센터 화면 번호(누르면 그 화면), 색은 센터 이름으로."""
    a, b = CENTER.get(title, ("#64748b", "#94a3b8"))
    rr = "".join(f"<div class='k'>{esc(k)}</div><div class='v'>{esc(v)}</div>" for k, v in rows[:1])
    return (f"<div class='hc' data-open='{n}' role='button' tabindex='0' style='--a:{a};--a2:{b}'>"
            f"<div class='n'>{n:02d}</div><div class='w'>{esc(title)}</div>"
            f"<div class='big'>{esc(big)}<small>{esc(small)}</small></div><div class='s'>{esc(sub)}</div>{rr}"
            f"<div class='go'>Open ↗</div></div>")


def person(k, name, en, role, line, grad, n=None):
    """페르소나 명함 (다크). n이 있으면 누르면 그 센터 화면. 맡은 센터 색 = 얼굴 둘레·꼬리표."""
    pc = next((c for key, c in PERSONA.items() if key in role), "#94a3b8")
    tag, _, rest = role.partition(" · ")
    go = f" go' data-open='{n}" if n else " muted"
    today = f"<span>오늘</span>{esc(line)}" if n else f"<span>{esc(rest or line)}</span>"
    op = "<div class='op'>Open ↗</div>" if n else ""
    return (f"<div class='pp{go}' style='--pc:{pc}'><div class='mono' style='background:linear-gradient(135deg,{grad})'>{esc(k)}</div>"
            f"<div class='tag'>{esc(tag)}</div><div class='nm'>{esc(name)}</div><div class='en'>{esc(en)}</div>"
            f"<div class='today'>{today}</div>{op}</div>")


def home(cards, staff=(), meet="", port=""):
    """첫 화면 짜임을 여기 한 곳에서 다 만든다 (예전에는 ui.js가 나중에 뜯어고침)."""
    lab = lambda en, ko: f"<div class='hlab'><b>{en}</b><span>{ko}</span></div>"   # noqa: E731
    room = (f"<div class='hroom'><div class='rs'>오늘 회의<b>{esc(meet)}</b></div>"
            f"<button onclick='openMeet()'>Enter ↗</button></div>")
    return (f"<style>{HOME_CSS}</style><div class='root'><h1>Studio Tom &amp; Soo</h1>"
            f"{lab('Analysis Centers', '분석 센터')}<div class='hcols'>{''.join(cards)}</div>"
            f"{lab('Portfolio', '포트폴리오') if port else ''}{port}"
            f"{lab('Meeting Room', '미팅 룸')}{room}"
            f"{lab('Personas', '페르소나')}<div class='hpeople'>{''.join(staff)}</div></div>")


BASE = None   # 자료 기준일 (build.main이 넣음)


def section(n, title, body):
    sub = f"자료 기준 : {BASE:%Y.%m.%d}" if BASE is not None and BASE == BASE else ""
    c = CENTER.get(title, ("#334155",))[0]
    return (f"<style>{CSS}</style><div class='ts-sec' style='--c:{c}'><h3>{esc(title)}</h3>"
            f"<div class='sub'>{esc(sub)}</div>{body}</div>")


def ui():
    d = os.path.join(HERE, "ui")
    r = lambda f: open(os.path.join(d, f), encoding="utf-8").read()   # noqa: E731
    return {"css": r("ui.css"), "js": r("ui.js"), "chart": r("chart.js"), "chartcenter": r("chartcenter.js"), "lwc": r("lightweight-charts.js")}


UI_HOOK = ("<style id='ui-css'>{css}</style>"
           "<img alt='' hidden src='data:image/png;base64,AA' onerror=\"if(typeof D!=='undefined'&&D.ui)new Function(D.ui.js)()\">")
