"""3. 차트센터 가격 그래프 격자 (12/3 의장: 표 대신 종목별 작은 가격 그래프, 기본 3년, 이동평균 포함, 누르면 큰 그래프 새 창)

- 작은 그래프: 최근 3년 일봉 종가와 이동평균(미국 150·200일선, 한국 120·200일선 — 의장 12/2 기준), SVG로 그려 HTML에 넣음.
- 큰 그래프 자료: 10년치 일봉 종가를 같은 HTML 안 <script type="application/json" id="pxdata">에 넣음.
  홈페이지(site_src/ui.js)가 새 창(#g종목)에서 이것으로 큰 그래프를 그린다(이동평균은 화면에서 같은 기준으로 계산).
"""
import html
import json

import numpy as np
import pandas as pd

MA = {"us": (150, 200), "kr": (120, 200)}
UP, DOWN, LINE = "#e0313b", "#1f5fd6", "#111827"
MA_COLOR = ("#f59e0b", "#7c3aed")


def _mk(t):
    return "kr" if t.endswith((".KS", ".KQ")) else "us"


def _path(s, x0, x1, lo, hi, W, H):
    s = s.dropna()
    if s.empty:
        return ""
    span = (x1 - x0).total_seconds() or 1
    xs = (s.index - x0).total_seconds().values / span * W
    ys = H - (s.values - lo) / ((hi - lo) or 1) * H
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))


def svg(c, mk, W=240, H=84):
    """3년 종가 + 이동평균 두 개 → SVG 글자"""
    c = c.dropna()
    if len(c) < 30:
        return "<div class='spk-none'>자료 없음</div>"
    mas = [c.rolling(n).mean() for n in MA[mk]]
    start = c.index[-1] - pd.DateOffset(years=3)
    cut = lambda s: s[s.index >= start]
    c3, m3 = cut(c), [cut(m) for m in mas]
    vals = pd.concat([c3] + [m.dropna() for m in m3])
    lo, hi = float(vals.min()), float(vals.max())
    pad = (hi - lo) * 0.05 or abs(hi) * 0.05 or 1
    lo, hi = lo - pad, hi + pad
    x0, x1 = c3.index[0], c3.index[-1]
    step = max(1, len(c3) // 260)   # 작은 그림은 점을 줄임
    p = lambda s: _path(s.iloc[::step] if len(s) > 2 else s, x0, x1, lo, hi, W, H)
    up = c3.iloc[-1] >= c3.iloc[0]
    lines = "".join(f"<path d='{p(m)}' fill='none' stroke='{col}' stroke-width='1' opacity='.9'/>" for m, col in zip(m3, MA_COLOR))
    return (f"<svg viewBox='0 0 {W} {H}' preserveAspectRatio='none' class='spk-svg'>{lines}"
            f"<path d='{p(c3)}' fill='none' stroke='{UP if up else DOWN}' stroke-width='1.4'/></svg>")


def grid_html(C, names):
    """names = [(티커, 이름)] → 격자 HTML(작은 그래프) + 큰 그래프 자료(JSON)"""
    cells, data, dates = [], {}, {}
    for t, n in names:
        if t not in C or C[t].notna().sum() < 30:
            cells.append(f"<div class='spk'><div class='spk-h'><b>{html.escape(n)}</b></div><div class='spk-none'>자료 없음</div></div>")
            continue
        c = C[t].dropna()
        mk = _mk(t)
        r3 = c.iloc[-1] / c[c.index >= c.index[-1] - pd.DateOffset(years=3)].iloc[0] - 1
        d1 = c.iloc[-1] / c.iloc[-2] - 1 if len(c) > 1 else np.nan
        cls = "up" if d1 > 0 else ("down" if d1 < 0 else "")
        price = f"{c.iloc[-1]:,.0f}" if mk == "kr" else f"{c.iloc[-1]:,.2f}"
        cells.append(
            f"<div class='spk' data-g='{html.escape(t)}' role='button' tabindex='0' title='눌러서 큰 그래프 (새 창)'>"
            f"<div class='spk-h'><b>{html.escape(n)}</b><span class='{cls}'>{price} ({f'{d1 * 100:+.1f}'.replace('-', '−')}%)</span></div>"
            f"{svg(c, mk)}<div class='spk-f'><span>{c.index[-1]:%Y-%m-%d}</span><span>3년 {f'{r3 * 100:+.0f}'.replace('-', '−')}%</span></div></div>")
        c10 = c[c.index >= c.index[-1] - pd.DateOffset(years=10)]
        dates.setdefault(mk, set()).update(c10.index)
        data[t] = (n, mk, c10)
    idx = {mk: pd.DatetimeIndex(sorted(v)) for mk, v in dates.items()}
    js = {"ma": MA, "dates": {mk: [f"{d:%Y-%m-%d}" for d in ix] for mk, ix in idx.items()}, "s": {}}
    for t, (n, mk, c) in data.items():
        v = c.reindex(idx[mk])
        js["s"][t] = {"n": n, "m": mk, "c": [None if x != x else float(f"{x:.5g}") for x in v.values]}
    legend = {mk: f"{a}일선 <i style='background:{MA_COLOR[0]}'></i> · {b}일선 <i style='background:{MA_COLOR[1]}'></i>"
              for mk, (a, b) in MA.items()}
    return "".join(cells), legend, js


def data_tag(*jss):
    """큰 그래프 자료 여러 묶음(미국·한국)을 합쳐 <script type='application/json'> 하나로"""
    out = {"ma": MA, "dates": {}, "s": {}}
    for j in jss:
        out["dates"].update(j["dates"])
        out["s"].update(j["s"])
    payload = json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"<script type='application/json' id='pxdata'>{payload}</script>"


CSS = """<style>
.spk-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px;margin:8px 0 14px}
.spk{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:8px 10px 6px;cursor:pointer;transition:box-shadow .12s,transform .12s}
.spk:hover{box-shadow:0 6px 18px rgba(15,23,42,.12);transform:translateY(-2px)}
.spk-h{display:flex;justify-content:space-between;gap:6px;font-size:.95rem;margin-bottom:4px}
.spk-h span{font-size:.85rem;font-variant-numeric:tabular-nums}.spk-h .up{color:#e0313b}.spk-h .down{color:#1f5fd6}
.spk-svg{display:block;width:100%;height:84px}
.spk-f{display:flex;justify-content:space-between;font-size:.75rem;color:#6b7280;margin-top:2px}
.spk-none{color:#9ca3af;font-size:.85rem;padding:30px 0;text-align:center}
.spk-lg i{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-left:3px}
</style>"""
