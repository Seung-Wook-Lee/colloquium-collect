"""마켓센터 홈페이지 HTML (plotly, 그래프 기본 3년·공포와 탐욕 1년, 켜진 날 빨강 막대, 기준선)"""
import pandas as pd
import plotly.graph_objects as go

LINE = {"M01": [15], "M02": [0.7], "M03": [-3.0], "M04": [30, 25], "M05": [1.0], "M06": [99.75],
        "M07": [47.5], "M08": [3.7], "M09": [4.8], "M10": []}
RED, GREY, INK = "#d62728", "#b9b9b9", "#333333"


def fmt(k, x):
    if pd.isna(x):
        return "—"
    return f"{x:.2f}" if k in ("M02", "M05") else f"{x:.1f}"


def chart(k, name, rule, s, lit, now):
    yrs = 1 if k == "M01" else 3
    s = s.dropna()
    s = s[s.index >= now - pd.DateOffset(years=yrs)]
    on = lit.reindex(s.index).fillna(0) > 0
    fig = go.Figure(go.Bar(x=s.index, y=s.values, marker_color=[RED if o else GREY for o in on], marker_line_width=0,
                           hovertemplate="%{x|%Y-%m-%d}<br>%{y:.2f}<extra></extra>"))
    for y in LINE[k]:
        fig.add_hline(y=y, line_dash="dash", line_color=INK, line_width=1)
    lo, hi = float(s.min()), float(s.max())
    pad = (hi - lo) * 0.08 or 1
    fig.update_layout(title=dict(text=f"{k} {name} <span style='font-size:13px;color:#777'>켜짐: {rule} · 최근 {yrs}년</span>", x=0),
                      height=300, margin=dict(l=40, r=20, t=50, b=30), plot_bgcolor="white", paper_bgcolor="white",
                      bargap=0, showlegend=False, font=dict(family="Pretendard, Noto Sans KR, sans-serif", size=13))
    fig.update_yaxes(range=[min(lo, *(LINE[k] or [lo])) - pad, max(hi, *(LINE[k] or [hi])) + pad], gridcolor="#eee")
    fig.update_xaxes(gridcolor="#eee")
    return fig.to_html(full_html=False, include_plotlyjs=False, config={"displayModeBar": False})


def build(val, lit, p10, names, rule, now):
    last = val.dropna(how="all").index.max()
    lt = lit.loc[last]
    n_on, n_have = int(lt.sum()), int(lt.notna().sum())
    rows = ""
    for k in names:
        v = val[k].dropna()
        d = v.index.max() if len(v) else None
        x = v.iloc[-1] if len(v) else float("nan")
        extra = f" (52주 백분위 {p10.dropna().iloc[-1]:.0f})" if k == "M10" and p10.notna().any() else ""
        o = lt[k]
        mark = "<b style='color:#d62728'>켜짐</b>" if o == 1 else ("꺼짐" if o == 0 else "—")
        rows += (f"<tr><td>{k}</td><td>{names[k]}</td><td>{rule[k]}</td><td class='n'>{fmt(k, x)}{extra}</td>"
                 f"<td>{d:%m-%d}</td><td>{mark}</td></tr>" if d is not None else "")
    charts = "".join(chart(k, names[k], rule[k], val[k], lit[k], now) for k in names)
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Studio Tom & Soo Daily Meeting</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
body{{font-family:Pretendard,'Noto Sans KR',sans-serif;margin:24px;color:#222;background:#fafafa;line-height:1.6}}
.top{{font-size:14px;color:#777}} h1{{font-size:28px;margin:4px 0 12px}}
.card{{background:white;border-radius:10px;padding:16px 20px;margin:14px 0;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.big{{font-size:40px;font-weight:700}} table{{border-collapse:collapse;width:100%;font-size:15px}}
td,th{{padding:7px 10px;border-bottom:1px solid #eee;text-align:left}} td.n{{text-align:right}}
</style></head><body>
<div class="top">Studio Tom & Soo Daily Meeting</div>
<h1>Market Center</h1>
<div class="card"><div class="big">{n_on} / {n_have}</div>
<div>켜진 기준 수 / 자료 있는 기준 수 · 기준일 {last:%Y-%m-%d} (S&P500 거래일) · 만든 때 {now:%Y-%m-%d %H:%M} 서울</div></div>
<div class="card"><table><tr><th>번호</th><th>지표</th><th>켜짐 기준</th><th>값</th><th>날짜</th><th>오늘</th></tr>{rows}</table></div>
{''.join(f'<div class="card">{c}</div>' for c in [charts])}
<div class="top">자료: 구글 드라이브 '콜로키움 수집데이터/1_data'만 읽음. 기준: 깃랩 MarketCenter/vote.py.</div>
</body></html>"""
