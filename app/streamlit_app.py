"""스튜디오 톰앤수 회의 화면 (스트림릿)

드라이브 '콜로키움 수집데이터/1_data/가격10년_시장지표.csv.gz' 한 파일만 읽는다.
수집은 source/market/collect.py가 한다(매일 그날 것만 덧붙임).
7개 자료를 움직이는 차트로, 일봉·주봉·월봉으로 바꿔 본다.
"""
import base64
import io
import json
import os
import sys

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests
import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "source", "market"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cta as CTA  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "analysis", "market_index"))
import vote as VOTE  # noqa: E402

_AN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "analysis")
for _d in ("", "chart", "value", "quant", "flow", os.path.join("flow", "kr"), os.path.join("flow", "us")):
    sys.path.insert(0, os.path.join(_AN, _d))
import chart as CHART  # noqa: E402
import grid as GRID  # noqa: E402
import value as VALUE  # noqa: E402
import flow_kr as FLOW_KR  # noqa: E402
import flow_us as FLOW_US  # noqa: E402
import four as FOUR  # noqa: E402
import quant as QUANT  # noqa: E402

import style as S  # noqa: E402

# 스트림릿 서버는 한 번 불러온 모듈을 기억해 두므로, 새 코드가 올라오면 바로 쓰도록 매번 다시 불러온다
import importlib  # noqa: E402
for _m in (CTA, VOTE, S, CHART, GRID, VALUE, FLOW_KR, FLOW_US, FOUR, QUANT):
    importlib.reload(_m)

st.set_page_config(page_title="Studio Tom & Soo Daily Meeting", layout="wide")
st.markdown(S.CSS, unsafe_allow_html=True)

DB = "콜로키움 수집데이터/1_data/가격10년_시장지표.csv.gz"
RULE = {"일봉": None, "주봉": "W-FRI", "월봉": "ME"}


def secret(k):
    try:
        return st.secrets[k]
    except Exception:
        return os.environ.get(k)


@st.cache_data(ttl=600, show_spinner="드라이브에서 자료를 읽는 중")
def load(path=DB):
    body = {"token": secret("DRIVE_TOKEN"), "action": "get", "path": path}
    out = requests.post(secret("DRIVE_URL"), data=json.dumps(body), timeout=300).json()
    if not out.get("ok") or not out.get("found"):
        raise RuntimeError(out.get("error") or f"없음: {path}")
    df = pd.read_csv(io.BytesIO(base64.b64decode(out["data"])), compression="gzip", index_col=0)
    df.index = pd.to_datetime(df.index, errors="coerce")
    df = df[df.index.notna()].sort_index()
    import drive as _DR   # analysis/drive.py: 10년치 고정 파일 + 연·월·하루치 파일
    return _DR.DAILY.add(path, df, _DR.call)


@st.cache_data(ttl=600, show_spinner=False)
def load_flow(path="콜로키움 수집데이터/1_data/가격10년_국내수급.csv.gz"):
    """MI19 외국인 순매수(날짜·코드 줄 형식이라 load()와 따로 읽음)"""
    body = {"token": secret("DRIVE_TOKEN"), "action": "get", "path": path}
    out = requests.post(secret("DRIVE_URL"), data=json.dumps(body), timeout=300).json()
    if not out.get("ok") or not out.get("found"):
        raise RuntimeError(out.get("error") or f"없음: {path}")
    import drive as _DR
    d = pd.read_csv(io.BytesIO(base64.b64decode(out["data"])), compression="gzip", dtype={"코드": str, "날짜": str})
    return _DR.DAILY.add_gen(path, d, _DR.call)   # 11/30까지 고정 + 하루치 (12/3)


def bar(s, rule):
    s = s.dropna()
    return s if rule is None else s.resample(rule).last().dropna()


AXIS = dict(showgrid=True, gridcolor=S.GRID, zeroline=False, linecolor="#d1d5db", tickfont=dict(size=11, color=S.MUTED))
FONT = dict(family="Noto Sans KR, sans-serif", size=12, color="#111827")
CONFIG = {"displayModeBar": False, "scrollZoom": False}
PERIOD = {"1개월": pd.DateOffset(months=1), "3개월": pd.DateOffset(months=3), "6개월": pd.DateOffset(months=6),
          "1년": pd.DateOffset(years=1), "3년": pd.DateOffset(years=3), "5년": pd.DateOffset(years=5),
          "10년": pd.DateOffset(years=10), "전체": None}


def period(key, default="3년"):
    """그래프 위 기간 단추. 고른 기간만 잘라 그려서 세로 눈금이 그 기간에 맞게 잡힌다.
    처음 값 3년(의장 11/27), 공포와 탐욕 지수만 1년."""
    v = st.segmented_control("기간", list(PERIOD), default=default, key=f"p_{key}", label_visibility="collapsed")
    return PERIOD[v or default]


def cut(s, off):
    s = s.dropna()
    return s if off is None or s.empty else s[s.index >= s.index[-1] - off]


def yrange(*ss, pad=0.06):
    v = pd.concat([x.dropna() for x in ss])
    lo, hi = float(v.min()), float(v.max())
    d = (hi - lo) * pad or abs(hi) * 0.05 or 1
    return [lo - d, hi + d]


def chart(series, title, unit="", lines=(), bands=(), height=330, key=None, yfix=None, default="3년"):
    """series: {이름: pd.Series}. lines: (값, 글). bands: (아래, 위, 색, 글)."""
    series = {k: v for k, v in series.items() if len(v)}
    if not series:
        st.info(f"{title}: 아직 자료가 없습니다.")
        return
    off = period(key or title, default)
    series = {k: cut(v, off) for k, v in series.items()}
    fig = go.Figure()
    for lo, hi, color, text in bands:
        fig.add_hrect(y0=lo, y1=hi, fillcolor=color, opacity=0.09, line_width=0, layer="below",
                      annotation_text=text, annotation_position="left", annotation_font=dict(size=10, color=S.MUTED))
    for name, s in series.items():
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=name, mode="lines", line=dict(width=1.8, color=S.LINE),
                                 hovertemplate="%{x|%Y-%m-%d}  %{y:,.2f}" + unit + "<extra></extra>"))
        fig.add_trace(go.Scatter(x=[s.index[-1]], y=[s.values[-1]], mode="markers", hoverinfo="skip",
                                 marker=dict(size=7, color=S.LINE, line=dict(width=2, color="#ffffff"))))
    for v, text in lines:
        fig.add_hline(y=v, line_dash="dot", line_color=S.UP, line_width=1.2, annotation_text=text,
                      annotation_font=dict(size=10, color=S.UP))
    yr = yfix or yrange(*series.values(), pd.Series([v for v, _ in lines], dtype=float))
    fig.update_layout(
        template="plotly_white", font=FONT, paper_bgcolor="#ffffff", plot_bgcolor=S.PLOT_BG, height=height,
        title=dict(text=title, font=dict(size=13, color="#374151"), x=0.0, y=0.98, yanchor="top"),
        margin=dict(l=8, r=8, t=36, b=8), hovermode="x unified", showlegend=False, dragmode=False,
        hoverlabel=dict(bgcolor="#111827", font=dict(color="#ffffff", size=12), bordercolor="#111827"),
        xaxis=dict(AXIS, rangeslider=dict(visible=False), fixedrange=True),
        yaxis=dict(AXIS, ticksuffix=unit, side="right", range=yr, fixedrange=True))
    st.plotly_chart(fig, width="stretch", config=CONFIG)


def change_table(s, unit="", digits=2):
    """최근 값, 전일·1주 전·1달 전·3달 전·1년 전과 비교 (일봉 기준)."""
    s = s.dropna()
    if s.empty:
        st.caption("자료 없음")
        return
    last_d, last = s.index[-1], s.iloc[-1]
    newest = D.index[D.drop(columns=[c for c in ("공포탐욕",) if c in D.columns]).notna().any(axis=1)][-1]
    if (newest - last_d).days > 3:
        st.markdown(f"<div class='warn'>{last_d:%Y-%m-%d} 이후 자료 없음 (다른 자료는 {newest:%Y-%m-%d}까지)</div>",
                    unsafe_allow_html=True)
    rows = [{"구분": "최근", "날짜": f"{last_d:%Y-%m-%d}", "값": f"{last:,.{digits}f}{unit}", "지금과 차이": ""}]
    for name, off in (("전일", None), ("1주 전", pd.Timedelta(days=7)), ("1달 전", pd.DateOffset(months=1)),
                      ("3달 전", pd.DateOffset(months=3)), ("1년 전", pd.DateOffset(years=1))):
        p = s.iloc[:-1] if off is None else s[s.index <= last_d - off]
        if len(p):
            c = last - p.iloc[-1]
            rows.append({"구분": name, "날짜": f"{p.index[-1]:%Y-%m-%d}", "값": f"{p.iloc[-1]:,.{digits}f}{unit}",
                         "지금과 차이": f"{c:+,.{digits}f}{unit}".replace("-", "−")})
    st.markdown(S.table(pd.DataFrame(rows), color_cols=("지금과 차이",), dim_cols=("날짜",)), unsafe_allow_html=True)


def price_cta(name, price, score, freq):
    """위: S&P500 가격, 아래: CTA 근사값(σ) 막대. 두 칸은 날짜 축을 같이 움직인다."""
    price = price.reindex(score.index.union(price.index)).dropna()
    if price.empty or score.empty:
        st.info(f"{name}: 아직 자료가 없습니다.")
        return
    off = period("cta")
    price, score = cut(price, off), cut(score, off)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06, row_heights=[0.55, 0.45],
                        subplot_titles=(f"{name} ({freq})", f"CTA 근사값 σ ({freq})"))
    fig.add_trace(go.Scatter(x=price.index, y=price.values, mode="lines", line=dict(width=1.8, color=S.LINE),
                             hovertemplate="%{x|%Y-%m-%d}  %{y:,.2f}<extra>S&P500</extra>"), row=1, col=1)
    fig.add_trace(go.Bar(x=score.index, y=score.values, marker_line_width=0,
                         marker_color=[S.UP if v >= 0 else S.DOWN for v in score.values],
                         hovertemplate="%{x|%Y-%m-%d}  %{y:.2f}σ<extra>CTA</extra>"), row=2, col=1)
    for v, txt in ((-4, "−4σ 바닥"), (4, "+4σ 고점")):
        fig.add_hline(y=v, line_dash="dot", line_color=S.MUTED, line_width=1, annotation_text=txt,
                      annotation_font=dict(size=10, color=S.MUTED), row=2, col=1)
    for v in (-3.0, 3.0):  # MI03 초록불 기준 −3.0σ (점선)
        fig.add_hline(y=v, line_dash="dash", line_color="#b6bcc6", line_width=0.8,
                      annotation_text=f"{v:+.1f}σ".replace("-", "−"), annotation_position="top left",
                      annotation_font=dict(size=9, color="#9ca3af"), row=2, col=1)
    fig.update_layout(template="plotly_white", font=FONT, paper_bgcolor="#ffffff", plot_bgcolor=S.PLOT_BG,
                      height=560, margin=dict(l=8, r=8, t=30, b=8), hovermode="x unified", showlegend=False,
                      bargap=0.15, dragmode=False,
                      hoverlabel=dict(bgcolor="#111827", font=dict(color="#ffffff", size=12)))
    fig.update_xaxes(AXIS, rangeslider=dict(visible=False), fixedrange=True)
    fig.update_yaxes(AXIS, side="right", fixedrange=True)
    fig.update_yaxes(range=[-6, 6], ticksuffix="σ", row=2, col=1)
    fig.update_yaxes(range=yrange(price), row=1, col=1)
    fig.update_annotations(selector=dict(xref="paper", yref="paper"), font=dict(size=13, color="#374151"),
                           x=0, xanchor="left")
    st.plotly_chart(fig, width="stretch", config=CONFIG)


def signal_light(no):
    """신호등: 그날 기준에 맞으면 초록 칸, 안 맞으면 빨강 칸만 켬 (MI01~MI07은 미국·한국 기준이 같아 가장 최근 날짜 값)"""
    ss = [T[no].dropna() for T in (globals().get("MI_US"), globals().get("MI_KR"))
          if T is not None and no in T.columns and T[no].notna().any()]
    if not no or not ss:
        return ""
    x = max(ss, key=lambda v: v.index[-1])   # 미국·한국 표 중 더 최근 날짜
    on = x.iloc[-1] > 0
    tip = f"{no} {'초록불' if on else '빨간불'} ({x.index[-1]:%Y-%m-%d})"
    return (f"<span class='tl' title='{tip}'><i class='tl-g{' lit' if on else ''}'></i>"
            f"<i class='tl-r{'' if on else ' lit'}'></i></span>")


def head(no, name, s, unit="", digits=2, note=""):
    """'1-1. 이름 : 날짜 / 숫자' 제목 (마지막 값, 전일 대비)"""
    s = s.dropna()
    if len(s):
        chg = ""
        if len(s) > 1:
            c = s.iloc[-1] - s.iloc[-2]
            cls = S.UP if c > 0 else (S.DOWN if c < 0 else S.MUTED)
            chg = f"<span class='chg' style='color:{cls}'>{'▲' if c > 0 else ('▼' if c < 0 else '')} {abs(c):,.{digits}f}</span>"
        tail = (f"<span class='dt'>: {s.index[-1]:%Y-%m-%d} /</span>"
                f"<span class='val'>{s.iloc[-1]:,.{digits}f}{unit}</span>{chg}")
    else:
        tail = "<span class='dt'>: 자료 없음</span>"
    st.markdown(f"<div class='hd'>{signal_light(no)}<span class='no'>{f'{no}. ' if no else ''}{name}</span>{tail}</div>"
                + (f"<div class='note'>{note}</div>" if note else ""), unsafe_allow_html=True)


def item(no, name, s, unit="", digits=2, note="", **kw):
    """한 칸: 제목 + 왼쪽 그래프 + 오른쪽 표"""
    with st.container(border=True, key=f"card_{no}_{name}"):
        head(no, name, s, unit, digits, note)
        c1, c2 = st.columns([1, 1], gap="medium")
        with c1:
            chart({name: bar(s, rule)}, kw.pop("title", name), unit=unit, key=f"{no}_{name}", **kw)
        with c2:
            change_table(s, unit=unit, digits=digits)


# ---------------- 화면 ----------------
st.title("Studio Tom & Soo Daily Meeting")
# 의장 11/30 15:12 "처음 열면 5개 센터가 보이고, 하나를 누르면 그 센터가 보이고, 닫고 다른 걸 누르면 다른 센터"
SEL = st.session_state.get("center", 0)
CENTERS = {1: "1. 마켓센터", 2: "2. 밸류센터", 3: "3. 차트센터",
           4: "4. 수급분석센터", 5: "5. 퀀트센터", 6: "6. 기타 (기준표)", 7: "7. News Room"}


def _open(n):
    st.session_state["center"] = n


MAP = st.empty()   # 맨 앞 센터 지도 — 모든 센터 계산이 끝난 뒤 맨 아래에서 채움
_HIDE = st.empty()  # 고르지 않은 센터는 여기에 그림(화면에 안 보이게, 마지막에 지움). 지도 숫자 계산은 그대로
_HID = _HIDE.container(key="hidden_centers")


def box(n):
    """고른 센터면 보이는 칸, 아니면 숨는 칸"""
    return st.container() if SEL == n else _HID


try:
    D = load()
except Exception as e:
    st.error(f"드라이브 자료를 읽지 못했습니다: {e}")
    st.stop()

top = (st.columns([2, 2, 1]) if SEL else _HID.columns([2, 2, 1]))
freq = top[0].radio("봉", list(RULE), horizontal=True, index=0, label_visibility="collapsed")
rule = RULE[freq]
top[1].caption(f"자료: 드라이브 가격10년_시장지표 · 마지막 날짜 {D.dropna(how='all').index[-1]:%Y-%m-%d}")
if top[2].button("자료 다시 읽기", width="stretch"):
    load.clear()
    st.rerun()

g = lambda k: D[k] if k in D.columns else pd.Series(dtype=float)

with box(1):   # 의장 11/30: 고른 센터만 보임
    st.markdown("<div id='sec-1' class='anchor'></div>", unsafe_allow_html=True)
    MKT_HEAD = st.empty()   # 제목 + 코스피 이격도 130 경고(계산 뒤 채움)
    MKT_HEAD.subheader("1. 마켓센터")
    st.markdown("<div class='role'>역할: 바닥 가능성 — 우리가 기다리는 바닥권 기준(MI)이 몇 개 켜졌는지</div>", unsafe_allow_html=True)


    def mi_data(D):
        """MI 계산 (analysis/market_index/vote.py): 미국·한국 표, 값, 외국인 수급"""
        P = load("콜로키움 수집데이터/1_data/가격10년_종가.csv.gz")
        try:
            Vol = load("콜로키움 수집데이터/1_data/가격10년_거래량.csv.gz")
        except Exception:
            Vol = None
        try:
            F = load_flow()
        except Exception:
            F = None
        try:   # 섹터 자금 방어 쏠림(가격10년_ETF좌수일별)
            E = load_flow("콜로키움 수집데이터/1_data/가격10년_ETF좌수일별.csv.gz")
        except Exception:
            E = None
        us = VOTE.table(D, P, Vol, E)
        kr = VOTE.table_kr(D, P, F, Vol)
        # 의장 11/30 16:40 "켜진 날 중 구간 안에 있을 확률을 전부 따로 표기" — 지난 10년 바닥 구간(미국 S&P 500, 한국 코스피)
        try:
            globals()["MI_PREC"] = (VOTE.precision(us, D["SPX"]), VOTE.precision(kr, P["^KS11"]))
        except Exception:
            globals()["MI_PREC"] = None
        return us, kr, VOTE.values(D, P, Vol, E), F


    def gauge_html(name, t):
        """바닥권 기준 몇 개 켜졌는지(의장 11/30 "%가 아니라 몇 개인지만") + 막대 + 기준별 신호등 목록"""
        t = t.dropna(subset=["켜진 수"])
        last = t.iloc[-1]
        d = t.index[-1]
        n, m = int(last["켜진 수"]), int(last["자료 수"])
        prev = int(t["켜진 수"].iloc[-2]) if len(t) > 1 else n
        ch = n - prev
        chs = (f"<span style='color:{S.UP}'>▲ {ch}개</span>" if ch > 0 else
               f"<span style='color:{S.DOWN}'>▼ {abs(ch)}개</span>" if ch < 0 else "<span>변화 없음</span>")
        names = {no: nm for no, nm, _ in VOTE.RULES}
        rows = []
        for c in [c for c in t.columns if c.startswith("MI")]:
            v = last[c]
            st_ = "na" if pd.isna(v) else ("on" if v >= 1 else "off")
            lab = "자료 없음" if st_ == "na" else ""   # 초록불·빨간불은 색으로만 (의장 20:36)
            rows.append(f"<div class='g-row {st_}'><span class='g-no'>{c}</span><span class='g-nm'>{names.get(c, '')}</span>"
                        f"<span class='g-lab'>{lab}</span></div>")
        chips = "".join(rows)
        return (f"<div class='gauge'><div class='g-top'><span class='g-name'>{name}</span>"
                f"<span class='g-dt'>{d:%Y-%m-%d}</span></div>"
                f"<div class='g-val'>{n}<span class='g-unit'>/ {m}개 바닥권</span></div>"
                f"<div class='g-sub'>자료가 있는 기준 {m}개 중 {n}개가 바닥권 · 전 거래일 대비 {chs}</div>"
                f"<div class='g-bar'><div class='g-fill' style='width:{n / m * 100 if m else 0:.1f}%'></div></div>"
                f"<div class='g-list'>{chips}</div></div>")


    def ratio_chart(nm, t):
        """바닥권 기준 개수 막대 그래프 (의장 11/30: %가 아니라 개수)"""
        off = period(f"mi_ratio_{nm}", "1년")
        r = cut(t["켜진 수"].dropna(), off)
        top_ = int(t["자료 수"].max())
        fig = go.Figure(go.Bar(x=r.index, y=r.values, marker_color="#22c55e", marker_line_width=0,
                               hovertemplate="%{x|%Y-%m-%d}  %{y:.0f}개<extra></extra>"))
        dark = dict(AXIS, gridcolor="rgba(255,255,255,0.07)", linecolor="rgba(255,255,255,0.15)",
                    tickfont=dict(size=11, color="#94a3b8"))
        fig.update_layout(template="plotly_dark", font=dict(FONT, color="#e5e7eb"), paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(255,255,255,0.03)", height=300, margin=dict(l=8, r=8, t=10, b=8),
                          hovermode="x", dragmode=False, bargap=0.1, showlegend=False,
                          hoverlabel=dict(bgcolor="#111827", font=dict(color="#ffffff", size=12)),
                          xaxis=dict(dark, fixedrange=True),
                          yaxis=dict(dark, ticksuffix="개", side="right", range=[0, top_], dtick=2, fixedrange=True))
        st.plotly_chart(fig, width="stretch", config=CONFIG)


    def criteria_table(us, kr, vals, F):
        """맨 아래 기준표: 번호·지표·초록불 기준·최근 값·미국/한국 초록불"""
        dot = lambda t, c: "" if t is None or c not in t or pd.isna(t[c].dropna().iloc[-1] if len(t[c].dropna()) else float("nan")) \
            else ("🟢" if t[c].dropna().iloc[-1] >= 1 else "⚪")
        fmt = {"MI01": "{:.1f}", "MI03": "{:+.2f}σ", "MI04": "{:.2f}", "MI08": "{:.2f}%", "MI09": "{:.2f}%",
               "MI06": "{:.1f}", "MI07": "{:.1f}", "MI05": "{:.2f}", "MI02": "{:.2f}", "MI12": "{:.1f}",
               "MI20": "{:.1f}배", "참고1": "{:.4f}", "MI17": "{:.2f}",
               "MI14": "{:.0f}개", "MI15": "{:.3f}", "MI18": "{:.3f}"}
        last = lambda k: vals.get(k, pd.Series(dtype=float)).dropna()

        def prec(i, no):
            PR = globals().get("MI_PREC")
            if not PR or no not in PR[i][0].index:
                return ""
            if no == "참고1":
                return "값만"
            r = PR[i][0].loc[no]
            return "켜진 적 없음" if pd.isna(r["구간 안 %"]) else f"{r['구간 안 %']:.0f}% ({int(r['잡은 바닥'])}/{int(r['바닥 수'])})"
        rows = []
        for no, name, rule_txt in VOTE.RULES:
            v = last(no)
            if no == "MI19":
                if F is None:
                    val, dt = "자료 없음", ""
                else:
                    full, _ = VOTE.foreign_week(F)
                    val = f"이번 주 {full.iloc[-1]:+,.0f}억 · 전주 {full.iloc[-2]:+,.0f}억"
                    dt = f"{pd.to_datetime(F['날짜'].astype(str)).max():%m-%d}"
            elif no == "MI11":
                parts = [("S&P", last("MI11")), ("나스닥", last("MI11 나스닥100")), ("코스피", last("MI11 코스피"))]
                val = " · ".join(f"{n} {x.iloc[-1]:+.1f}%" for n, x in parts if len(x))
                dt = f"{v.index[-1]:%m-%d}"
            elif no == "MI16":
                r, o = last("MI16 비율"), last("MI16 평균선")
                val = f"비율 {r.iloc[-1]:.4f} · 거래량 가중 평균선 {o.iloc[-1]:.4f} ({v.iloc[-1]:+.1f}%)" if len(v) else "자료 없음"
                dt = f"{v.index[-1]:%m-%d}" if len(v) else ""
            elif no == "MI10":
                k = last("MI10 백분위")
                val = f"{v.iloc[-1]:+.1f}% · 10년 백분위 {k.iloc[-1]:.0f}" if len(v) and len(k) else "자료 없음"
                dt = f"{v.index[-1]:%m-%d}" if len(v) else ""
            elif no == "MI13":
                k = last("MI13 한국")
                val = f"미국 {v.iloc[-1]:+.0f} · 한국 {k.iloc[-1]:+.0f}" if len(v) and len(k) else "자료 없음"
                dt = f"{v.index[-1]:%m-%d}" if len(v) else ""
            else:
                val = fmt[no].format(v.iloc[-1]) if len(v) else "자료 없음"
                dt = f"{v.index[-1]:%m-%d}" if len(v) else ""
            rows.append({"번호": no, "지표": name, "미국 바닥 확률": prec(0, no), "한국 바닥 확률": prec(1, no),
                         "초록불 기준": rule_txt, "최근 값": val, "날짜": dt, "미국": dot(us, no), "한국": dot(kr, no)})
        st.markdown(S.table(pd.DataFrame(rows), dim_cols=("날짜",)), unsafe_allow_html=True)
        PR = globals().get("MI_PREC")
        if PR:
            st.markdown(f"<div class='note'>바닥 확률 = 지난 10년 그 기준이 켜진 날 가운데 바닥 구간(저점마다 고점~저점 폭의 아래쪽 0.1) 안에 있던 날의 비율, "
                        f"괄호는 잡은 바닥 수 / 바닥 수(지그재그 5%). 아무 날이나 고르면 미국 {PR[0][1]}%, 한국 {PR[1][1]}%. "
                        f"계산 vote.precision</div>", unsafe_allow_html=True)


    try:
        MI_US, MI_KR, MI_VALS, MI_F = mi_data(D)
        # 코스피 50일 이격도 130 이상(의장 19:20 '130 고점', 20:41 "발생하면 마켓 옆에 큰 글씨로")
        _g = MI_VALS.get("MI12", pd.Series(dtype=float)).dropna()
        if len(_g) and _g.iloc[-1] >= 130:
            MKT_HEAD.markdown(f"<h3 class='mkt-h'>1. 마켓센터<span class='top-alert'>코스피 50일 이격도 "
                              f"{_g.iloc[-1]:.1f} · 130 도착 ({_g.index[-1]:%Y-%m-%d})</span></h3>",
                              unsafe_allow_html=True)
    except Exception as e:
        MI_US = None
        st.error(f"초록불 계산 실패: {e}")
    if MI_US is not None:
        with st.container(border=True, key="card_mi_lights"):
            st.markdown("<div class='hd'><span class='no'>지금 바닥 근처인가?</span></div>"
                        "<div class='note'>바닥권 조건에 맞으면 초록불 · 큰 숫자 = 바닥권에 들어온 기준 수 · "
                        "기준은 맨 아래 6. 기타 표</div>", unsafe_allow_html=True)
            for i, (nm, t) in enumerate((("미국", MI_US), ("한국", MI_KR))):
                if i:
                    st.markdown("<hr style='margin:10px 0 14px 0;border:none;border-top:1px solid rgba(255,255,255,0.12)'>",
                                unsafe_allow_html=True)
                c1, c2 = st.columns([5, 6], gap="large")
                with c1:
                    st.markdown(gauge_html(nm, t), unsafe_allow_html=True)
                with c2:
                    ratio_chart(nm, t)
    # 1-1 공포와 탐욕 (CNN 구간: 0~25 극단적 공포, 25~45 공포, 45~55 중립, 55~75 탐욕, 75~100 극단적 탐욕)
    item("MI01", "공포와 탐욕 지수", g("공포탐욕"), digits=1, title="공포와 탐욕 지수 (CNN)", yfix=[0, 100], default="1년", bands=[
        (0, 25, "#dc2626", "극단적 공포"), (25, 45, "#f97316", "공포"), (45, 55, "#9ca3af", "중립"),
        (55, 75, "#84cc16", "탐욕"), (75, 100, "#16a34a", "극단적 탐욕")])

    # 1-2 CTA
    cta_d = CTA.cta(pd.DataFrame({k: g(k) for k in ("SPX", "NDX", "RUT")}))
    cta_s = cta_d["CTA σ"]
    with st.container(border=True, key="card_1-2"):
        head("MI03", "CTA 근사값", cta_s, unit="σ",
             note="S&P500 20%·나스닥100 60%·러셀2000 20% 가격 추세로 계산. −4σ 바닥·+4σ 고점 기준(11/23 회의), −3.0σ 이하 초록불.")
        cs = cta_s if rule is None else cta_s.resample(rule).last().dropna()
        c1, c2 = st.columns([1, 1], gap="medium")
        with c1:
            price_cta("S&P500", bar(g("SPX"), rule), cs, freq)
        with c2:
            t = cta_d.tail(14).iloc[::-1]
            tt = pd.DataFrame({"날짜": t.index.strftime("%Y-%m-%d"),
                               "CTA σ": [f"{v:+.2f}".replace("-", "−") for v in t["CTA σ"]],
                               "5일 변화": [f"{v:+.2f}".replace("-", "−") for v in t["CTA σ 5일 변화"]],
                               "추세 신호 매수 수": [f"{int(v)}/3" for v in t["추세 신호 매수 수"]]})
            st.markdown("<div class='note'>최근 14일 · 추세 신호 = S&P500이 21·63·100일 전보다 높은 개수</div>",
                        unsafe_allow_html=True)
            st.markdown(S.table(tt, color_cols=("CTA σ", "5일 변화")), unsafe_allow_html=True)

    item("MI04", "VIX", g("VIX"), title="VIX (Cboe)", lines=[(30, "30 이상 켜짐"), (25, "25 아래로 내려오면 꺼짐")])
    item("MI06", "MOVE 지수", g("MOVE"), title="MOVE 지수 (미국채 변동성)", lines=[(99.75, "99.75 이상 5거래일 초록불")])
    item("MI07", "원유 변동성 지수", g("OVX"), title="원유 변동성 지수 (Cboe OVX)",
         lines=[(VOTE.OVX_ON, f"{VOTE.OVX_ON:g} 이상 초록불")])
    item("MI08", "하이일드 스프레드", g("BAMLH0A0HYM2"), unit="%", lines=[(3.7, "3.7% 이상 초록불")],
         note="ICE BofA 미국 하이일드 옵션조정 스프레드(FRED BAMLH0A0HYM2). FRED 공개가 최근 3년치뿐.")
    item("MI09", "미국채 10년 금리", g("DGS10"), unit="%", title="미국채 10년 금리 (FRED DGS10)", lines=[(4.8, "4.8% 이상 초록불")])
    _mv = lambda k: MI_VALS.get(k, pd.Series(dtype=float)) if MI_US is not None else pd.Series(dtype=float)
    item("MI10", "자산운용사 S&P 500 선물 순매수", _mv("MI10"), unit="%", digits=1, title="CFTC 자산운용사 (매수 − 매도) ÷ (매수 + 매도)",
         note="주 1번(화요일 기준). 골드만 그래프 12. 초록불 = 최근 52주 중 하위 10%.")
    _note = "52주(252거래일) 신고가·신저가 규칙(check_sector_ratio.py에서 켜진 날 중 바닥 구간 안 10% 넘은 것)."
    item("MI14", "섹터 폭 (200일선 아래 섹터 수)", _mv("MI14"), unit="개", digits=0, title="SPDR 섹터 11개 중 200일 이동평균 아래 수",
         note="200일선 아래 섹터 6개 이상이면 초록불. " + _note)
    item("MI15", "나스닥100 ÷ RSP", _mv("MI15"), digits=3, title="나스닥100 지수 ÷ S&P 500 동일 가중(RSP)",
         note="52주 최고 대비 −11.9% 이하이면 초록불(대형 기술주가 나머지보다 약함).")
    _lo = _mv("MI17 최저").dropna()
    item("MI17", "성장주 ÷ 현금 (SPYG ÷ BIL)", _mv("MI17"), digits=2, title="S&P 500 성장주(SPYG) ÷ 단기 국채(BIL)",
         lines=[(float(_lo.iloc[-1]), f"{VOTE.MI24_W // 5}주 최저(여기 닿으면 초록불)")] if len(_lo) else (),
         note=f"성장주가 현금보다 {VOTE.MI24_W // 5}주 중 가장 약해진 날 초록불. 10년 시험: 26주 최저 = 바닥 구간 33개 중 14개, 켜진 날 45%가 구간 안 / "
              "52주 최저 = 8개, 62%(analysis/market_index/check_sector_ratio.py). 골드만 그래프 SPYG:BIL.")
    item("MI18", "성장 ÷ 가치 (IWF ÷ IWD)", _mv("MI18"), digits=3, title="러셀1000 성장(IWF) ÷ 러셀1000 가치(IWD)",
         note="52주 최저에서 1% 안이면 초록불. " + _note)
    item("MI20", "S&P 500 향후 12개월 PER", _mv("MI20"), unit="배", digits=1, title="팩트셋 주간 보고서(Earnings Insight)의 S&P 500 향후 12개월 PER",
         lines=[(VOTE.MI20_ON, f"{VOTE.MI20_ON:g}배 이하 초록불")],
         note="S&P 다우존스 지수 공식 전망 엑셀. 과거 전망 이력이 없어 11/30부터 쌓음. 골드만 그래프 5.")
    # 고객예탁금: 값만 보여 줌. 신용잔고는 기준에서 빼서 화면에서 뺌(수집은 계속).
    item("참고1", "RSP ÷ S&P 500(SPYM) 비율", _mv("참고1"), digits=4, title="동일 가중 ÷ 시가총액 가중",
         note="낮을수록 대형주 몇 개만 오르는 시장(쏠림). 일반 기준값을 찾지 못해 값만 보여 줍니다(켜진 수에 안 들어감).")
    item("", "고객예탁금", g("고객예탁금"), unit="억원", digits=0, title="고객예탁금 (억원)",
         note="한투 증시자금 종합(금융투자협회 자료). 기준 없이 값만 봅니다.")


# ---------------- 2. 종목 ----------------
PX = "콜로키움 수집데이터/1_data/가격10년_종가.csv.gz"
from watchlist import US, KR  # noqa: E402  (analysis/watchlist.py, 회의 원고와 같은 목록)


def rsi14(c):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def last_val(V, t):
    if V is None or t not in V.columns:
        return float("nan")
    v = V[t].dropna()
    return v.iloc[-1] if len(v) else float("nan")


def fmt(v, d=2):
    return "" if pd.isna(v) else f"{v:,.{d}f}"


def stock_table(P, VAL, names, money):
    rows = []
    for t, n in names:
        c = P[t].dropna() if t in P.columns else pd.Series(dtype=float)
        if len(c) < 2:
            rows.append({"종목": n, "날짜": "", "가격": "자료 없음", "전일 대비": "", "PER": "", "EPS": "", "PEG": "",
                         "RSI(14일)": ""})
            continue
        ch = (c.iloc[-1] / c.iloc[-2] - 1) * 100
        rows.append({"종목": n, "날짜": f"{c.index[-1]:%m-%d}", "가격": money(c.iloc[-1]),
                     "전일 대비": f"{ch:+.2f}%".replace("-", "−"),
                     "PER": fmt(last_val(VAL["PER"], t), 1), "EPS": money(last_val(VAL["EPS"], t))
                     if not pd.isna(last_val(VAL["EPS"], t)) else "",
                     "PEG": fmt(last_val(VAL["PEG"], t), 2), "RSI(14일)": f"{rsi14(c).iloc[-1]:.1f}"})
    st.markdown(S.table(pd.DataFrame(rows), color_cols=("전일 대비",), dim_cols=("날짜",)),
                unsafe_allow_html=True)


with box(2):   # 의장 11/30: 고른 센터만 보임
    st.markdown("<div id='sec-2' class='anchor'></div>", unsafe_allow_html=True)
    st.subheader("2. 밸류센터")
    st.markdown("<div class='role'>역할: 기업 보고 — 가격·이익·재무 건전성, 미국 종목은 지수 대비 상대 강도</div>", unsafe_allow_html=True)
    try:
        P = load(PX)
    except Exception as e:
        st.error(f"종가 파일을 읽지 못했습니다: {e}")
        st.stop()
    VAL = {}
    for k in ("PER", "EPS", "PEG"):
        try:
            VAL[k] = load(f"콜로키움 수집데이터/1_data/가격10년_{k}.csv.gz")
        except Exception:
            VAL[k] = None
    # ---------------- 2-2·3·4. 밸류·차트·수급 센터 (analysis/value·chart·flow) ----------------
    @st.cache_data(ttl=600, show_spinner=False)
    def load_long(name, dtype=None):
        body = {"token": secret("DRIVE_TOKEN"), "action": "get", "path": f"콜로키움 수집데이터/1_data/{name}.csv.gz"}
        out = requests.post(secret("DRIVE_URL"), data=json.dumps(body), timeout=300).json()
        if not out.get("ok") or not out.get("found"):
            raise RuntimeError(out.get("error") or f"없음: {name}")
        import drive as _DR
        d = pd.read_csv(io.BytesIO(base64.b64decode(out["data"])), compression="gzip", low_memory=False, dtype=dtype)
        return _DR.DAILY.add_gen(name, d, _DR.call)   # 11/30까지 고정 + 하루치 (12/3)


    def opt(f):
        try:
            return f()
        except Exception:
            return None


    def num_table(T, names, cols, digits, color=(), note=""):
        """T(줄 = 종목) → 화면 표. cols = [(칸 번호, 칸 제목)]"""
        rows = []
        for t, n in names:
            r = {"종목": n}
            for k, title in cols:
                v = T.at[t, k] if (T is not None and t in T.index and k in T.columns) else None
                d = digits.get(k, 1)
                r[title] = "" if v is None or pd.isna(v) else (f"{v:+,.{d}f}".replace("-", "−") if k in color else f"{v:,.{d}f}")
            rows.append(r)
        if note:
            st.markdown(f"<div class='note'>{note}</div>", unsafe_allow_html=True)
        st.markdown(S.table(pd.DataFrame(rows), color_cols=tuple(t for k, t in cols if k in color)), unsafe_allow_html=True)


    def two_markets(fn):
        c1, c2 = st.columns([1, 1], gap="medium")
        with c1:
            st.markdown("<div class='note'><b>미국</b></div>", unsafe_allow_html=True)
            fn(US)
        with c2:
            st.markdown("<div class='note'><b>한국</b></div>", unsafe_allow_html=True)
            fn(KR)


    ALL = US + KR
    H_ = opt(lambda: load("콜로키움 수집데이터/1_data/가격10년_고가.csv.gz"))
    L_ = opt(lambda: load("콜로키움 수집데이터/1_data/가격10년_저가.csv.gz"))
    V_ = opt(lambda: load("콜로키움 수집데이터/1_data/가격10년_거래량.csv.gz"))
    LAYER = opt(lambda: (lambda u: pd.DataFrame({"층": u["층"].values}, index=u["yfinance 티커"].fillna(u["코드"]).values))(
        load_long("가격10년_유니버스", dtype=str)))

    # 2-2 밸류 V01~V11
    VT = opt(lambda: VALUE.table(load_long("가격10년_SEC재무"), load_long("가격10년_DART재무"), P, [t for t, _ in ALL], opt(lambda: load_long("가격10년_배당"))))
    with st.container(border=True, key="card_2-2"):
        st.markdown("<div class='hd'><span class='no'>2-1. 밸류 판정 V01~V11</span></div>", unsafe_allow_html=True)
        if VT is None:
            st.markdown("<div class='warn'>재무 자료를 읽지 못했습니다</div>", unsafe_allow_html=True)
        else:
            vc = [("V01", "V01 PBR"), ("V02", "V02 ROE%"), ("V03", "V03 매출증가%"), ("V04", "V04 영업이익률%"),
                  ("V05", "V05 부채비율%"), ("V06", "V06 배당%"), ("V07", "V07 EV/EBITDA"), ("V08", "V08 총이익/자산%"),
                  ("V09", "V09 FCF수익률%"), ("V10", "V10 F점수"), ("V11", "V11 예상밖이익")]
            dg = {"V01": 1, "V07": 1, "V10": 0, "V11": 2}
            st.markdown("<div class='note'>미국 SEC 공시 · 한국 DART 공시. 손익·현금흐름은 최근 4분기 합, 자본·자산·부채·현금은 최근 분기말 잔액"
                        "(한국 재무상태표는 12/3부터 DART에서 받음). 기준·출처는 맨 아래 6. 기타</div>",
                        unsafe_allow_html=True)
            st.markdown("<div class='note'><b>미국</b></div>", unsafe_allow_html=True)
            num_table(VT, US, vc, dg, color=("V03", "V09", "V11"))
            st.markdown("<div class='note'><b>한국</b></div>", unsafe_allow_html=True)
            num_table(VT, KR, vc, dg, color=("V03", "V09", "V11"))

    # 2-2 상대 강도 V12·V13 — 미국만 (11/29 의장: QQQM 대신 나스닥100 지수, 한국 종목은 상대 강도 없음)
    RT = opt(lambda: VALUE.rel(P, [t for t, _ in US]))
    RK = opt(lambda: VALUE.rel_kr(P, [t for t, _ in KR]))
    with st.container(border=True, key="card_2-3"):
        st.markdown("<div class='hd'><span class='no'>2-2. 상대 강도 V12·V13 (미국)</span></div>", unsafe_allow_html=True)
        if RT is None:
            st.markdown("<div class='warn'>종가 자료를 읽지 못했습니다</div>", unsafe_allow_html=True)
        else:
            rc = [(f"{no} {k}", f"{no} {k}") for no in ("V12", "V13") for k in ("3달", "6달", "12달")]
            num_table(RT, US, rc, {}, color=tuple(k for k, _ in rc),
                      note="종목 수익률 − 기준 수익률(%포인트). V12 기준 = 나스닥100 지수(^NDX), V13 기준 = SPYM. "
                           "3달 = 63거래일, 6달 = 126거래일, 12달 = 252거래일. 지수보다 강한·약한 종목(3달) 정리는 3. 차트센터")

    # 2-3 주요 종목 상황 — 12/3 의장: 밸류센터 첫 화면은 V01~V13 판정 중심, 가격 표는 뒤로
    with st.container(border=True, key="card_2-1"):
        st.markdown("<div class='hd'><span class='no'>2-3. 주요 종목 상황 (가격·PER·EPS·PEG)</span></div>"
                    "<div class='note'>가격 = 드라이브 10년치 종가 파일 마지막 값 · 전일 대비 = 앞 거래일 종가 대비 · "
                    "PER·EPS = 한투, PEG = PER ÷ EPS 증가율(최근 사업연도, 미국은 SEC 공시, 증가율 0 이하면 빈칸) · "
                    "RSI = 14일 와일더 방식</div>", unsafe_allow_html=True)
        c1, c2 = st.columns([1, 1], gap="medium")
        with c1:
            st.markdown("<div class='note'><b>미국</b> (달러)</div>", unsafe_allow_html=True)
            stock_table(P, VAL, US, lambda v: f"{v:,.2f}")
        with c2:
            st.markdown("<div class='note'><b>한국</b> (원)</div>", unsafe_allow_html=True)
            stock_table(P, VAL, KR, lambda v: f"{v:,.0f}")


def last_day(ts):
    """종목들의 마지막 종가 날짜(가장 늦은 날)"""
    d = [P[t].last_valid_index() for t in ts if t in P.columns and P[t].notna().any()]
    return max(d) if d else None


with box(3):   # 의장 11/30: 고른 센터만 보임
    # 3. 차트 C01~C13 (업종 안 순위는 유니버스 개별주 전체로)
    st.markdown("<div id='sec-3' class='anchor'></div>", unsafe_allow_html=True)
    st.subheader("3. 차트센터")
    st.markdown("<div class='role'>역할: 차트 보고 — 가격 그래프와 표준 기술적 지표로 강한 종목·약한 종목</div>", unsafe_allow_html=True)
    nm_ = dict(US + KR)

    # 3-1 지수보다 강한 종목·약한 종목 (3달) — 12/3 의장: 밸류센터에서 옮김, 강함 먼저·약함 뒤, 기준 날짜 표시
    def strong_weak(s, idx_name, day):
        s = s.dropna().drop(["QQQM", "SPYM"], errors="ignore").sort_values(ascending=False)
        sg_ = lambda v: f"<span class='{'up' if v > 0 else 'down'}'>{v:+.1f}%p</span>".replace("-", "−")
        li = lambda x: "".join(f"<div class='sw-r'><b>{nm_.get(t, t)}</b> {sg_(v)}</div>" for t, v in x.items()) or "<div class='sw-r dim'>없음</div>"
        st.markdown(f"<div class='note'><b>{idx_name}</b> · 기준 날짜 {day:%Y-%m-%d} (마지막 종가) · 강함 {int((s > 0).sum())}개 · 약함 {int((s < 0).sum())}개</div>"
                    f"<div class='sw'><div><div class='sw-t up'>강한 종목</div>{li(s[s > 0])}</div>"
                    f"<div><div class='sw-t down'>약한 종목</div>{li(s[s < 0].sort_values())}</div></div>", unsafe_allow_html=True)

    with st.container(border=True, key="card_3-1"):
        st.markdown("<div class='hd'><span class='no'>3-1. 지수보다 강한 종목 · 약한 종목 (3달)</span></div>"
                    "<div class='note'>종목 3달(63거래일) 수익률 − 기준 지수 수익률(%포인트). 미국 = 나스닥100 지수(^NDX), 한국 = 코스피(^KS11). "
                    "강한 종목은 큰 순서, 약한 종목은 약한 순서</div>"
                    "<style>.sw{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:4px 0 14px}.sw-t{font-weight:700;margin-bottom:4px}"
                    ".sw-t.up,.sw .up{color:#e0313b}.sw-t.down,.sw .down{color:#1f5fd6}.sw-r{padding:3px 0;border-bottom:1px solid #f0f1f4}"
                    ".sw-r.dim{color:#9ca3af}</style>", unsafe_allow_html=True)
        c1, c2 = st.columns([1, 1], gap="medium")
        with c1:
            if RT is not None and "V12 3달" in RT:
                strong_weak(RT["V12 3달"], "미국 (나스닥100 대비)", last_day([t for t, _ in US]))
            else:
                st.markdown("<div class='warn'>미국 종가 자료를 읽지 못했습니다</div>", unsafe_allow_html=True)
        with c2:
            if RK is not None and "V12 3달" in RK:
                strong_weak(RK["V12 3달"], "한국 (코스피 대비)", last_day([t for t, _ in KR]))
            else:
                st.markdown("<div class='warn'>한국 종가 자료를 읽지 못했습니다</div>", unsafe_allow_html=True)

    # 3-2 가격 그래프 격자 — 12/3 의장: 종목별 작은 가격 그래프(기본 3년, 이동평균), 누르면 큰 그래프 새 창
    with st.container(border=True, key="card_3-2"):
        try:
            _gb_us, _lg, _ju = GRID.grid_html(P, US)
            _gb_kr, _, _jk = GRID.grid_html(P, KR)
            _px = GRID.data_tag(_ju, _jk)
            st.markdown(GRID.CSS + "<div class='hd'><span class='no'>3-2. 가격 그래프 (3년 일봉, 이동평균)</span></div>"
                        "<div class='note'>누르면 큰 그래프가 새 창으로 열림(기간 1년~10년). 선 색: 종가 = 3년 전보다 오르면 빨강·내리면 파랑</div>"
                        f"<div class='note spk-lg'><b>미국</b> · {_lg['us']}</div><div class='spk-grid'>{_gb_us}</div>"
                        f"<div class='note spk-lg'><b>한국</b> · {_lg['kr']}</div><div class='spk-grid'>{_gb_kr}</div>{_px}",
                        unsafe_allow_html=True)
        except Exception as _e:  # noqa: BLE001
            st.markdown(f"<div class='warn'>가격 그래프를 만들지 못했습니다: {_e}</div>", unsafe_allow_html=True)

    CT = None
    if H_ is not None and L_ is not None and V_ is not None:
        _uni = [c for c in P.columns if not c.startswith("^")]
        CT = opt(lambda: CHART.table(P, H_, L_, V_, _uni, LAYER))
    with st.container(border=True, key="card_3-3"):
        st.markdown("<div class='hd'><span class='no'>3-3. 차트 C01~C13</span></div>", unsafe_allow_html=True)
        if CT is None:
            st.markdown("<div class='warn'>가격 자료를 읽지 못했습니다</div>", unsafe_allow_html=True)
        else:
            cc = [("C01", "C01 RSI"), ("C02", "C02 MACD%"), ("C03", "C03 볼린저"), ("C04", "C04 스토캐스틱"),
                  ("C05", "C05 50−200일%"), ("C06", "C06 5개월선%"), ("C07", "C07 52주고가%"), ("C08", "C08 12−1달%"),
                  ("C09", "C09 OBV%"), ("C10", "C10 장기선%(미국150·한국120일)"), ("C13", "C13 200일선%"), ("C12", "C12 업종순위")]
            dg = {"C02": 2, "C03": 2, "C12": 0}
            st.markdown("<div class='note'>드라이브 10년치 시가·고가·저가·종가·거래량. C11 상대 강도는 밸류 2-2(V12·V13)로 옮김. "
                        "C12 = 같은 층(업종 묶음) 유니버스 종목 안 3달 수익률 순위(1 = 가장 강함)</div>", unsafe_allow_html=True)
            col = ("C02", "C05", "C06", "C07", "C08", "C09", "C10", "C13")
            st.markdown("<div class='note'><b>미국</b></div>", unsafe_allow_html=True)
            num_table(CT, US, cc, dg, color=col)
            st.markdown("<div class='note'><b>한국</b></div>", unsafe_allow_html=True)
            num_table(CT, KR, cc, dg, color=col)

with box(4):   # 의장 11/30: 고른 센터만 보임
    # 4. 수급 — 한국·미국 따로 (의장 "완전 다른 시장")
    st.markdown("<div id='sec-4' class='anchor'></div>", unsafe_allow_html=True)
    st.subheader("4. 수급분석센터")
    st.markdown("<div class='role'>역할: 누가 사고 파는가 — 한국(외국인·기관·개인)과 미국(공매도)을 나눠서</div>", unsafe_allow_html=True)
    # 4-1 한국 4주체 순매수 (12/3 의장: 개인은 팔고 기관·외국인은 사는 모습 + 연기금, 맨 위)
    with st.container(border=True, key="card_4-0"):
        st.markdown("<div class='hd'><span class='no'>4-1. 개인 · 기관 · 외국인 · 연기금 순매수 (한국)</span></div>", unsafe_allow_html=True)
        try:
            import drive as _DR
            _MF = _DR.DAILY.add_gen("가격10년_시장수급", pd.DataFrame({c: pd.Series(dtype=str if c in ("날짜", "코드") else float)
                                    for c in ["날짜", "코드", "외국인", "기관", "개인", "연기금"]}), _DR.call)
            st.markdown(FOUR.table(_MF, opt(load_flow), KR), unsafe_allow_html=True)
        except Exception as _e:  # noqa: BLE001
            st.markdown(f"<div class='warn'>4주체 표를 만들지 못했습니다: {_e}</div>", unsafe_allow_html=True)
    ETF_ = opt(lambda: load_long("가격10년_ETF좌수일별", dtype={"코드": str}))
    FK = opt(lambda: FLOW_KR.table(load_flow(), P, V_, ETF_, [t for t, _ in KR]))
    FU = opt(lambda: FLOW_US.table(load_long("가격10년_공매도"), V_, ETF_, [t for t, _ in US]))
    with st.container(border=True, key="card_4-1"):
        st.markdown("<div class='hd'><span class='no'>4-2. 한국 수급</span></div>", unsafe_allow_html=True)
        if FK is None:
            st.markdown("<div class='warn'>국내수급 자료를 읽지 못했습니다</div>", unsafe_allow_html=True)
        else:
            num_table(FK, KR, [("FLOW01", "FLOW01 외국인%"), ("FLOW02", "FLOW02 기관%"), ("FLOW03", "FLOW03 동반 순매수일"),
                               ("FLOW04", "FLOW04 개인%"), ("FLOW05", "FLOW05 거래량배"), ("FLOW06", "FLOW06 ETF좌수%"),
                               ("FLOW07", "FLOW07 공매도")],
                      {"FLOW03": 0, "FLOW05": 2}, color=("FLOW01", "FLOW02", "FLOW04", "FLOW06"),
                      note="20거래일 순매수 합 ÷ 20일 거래대금(%) · 가격10년_국내수급(한투) · FLOW07 공매도는 자료 없음")
    with st.container(border=True, key="card_4-2"):
        st.markdown("<div class='hd'><span class='no'>4-3. 미국 수급</span></div>", unsafe_allow_html=True)
        if FU is None:
            st.markdown("<div class='warn'>공매도 자료를 읽지 못했습니다</div>", unsafe_allow_html=True)
        else:
            last = FU["공매도 결제일"].dropna().max() if "공매도 결제일" in FU else ""
            num_table(FU, US, [("FLOW01", "FLOW01 공매도 커버일수"), ("FLOW02", "FLOW02 공매도 변화%"),
                               ("FLOW03", "FLOW03 거래량배"), ("FLOW04", "FLOW04 ETF좌수%"), ("FLOW05", "FLOW05 13F")],
                      {"FLOW01": 2, "FLOW03": 2}, color=("FLOW02", "FLOW04"),
                      note=f"FINRA 공매도 잔고(2주마다, 마지막 결제일 {last}) · FLOW05 13F는 자료 없음")


with box(5):   # 의장 11/30: 고른 센터만 보임
    # 5. 퀀트센터 — 하루에 하나씩(의장 11/29), 미국만
    st.markdown("<div id='sec-5' class='anchor'></div>", unsafe_allow_html=True)
    st.subheader("5. 퀀트센터")
    st.markdown("<div class='role'>역할: 투자전략 — 의장 그래프를 숫자 신호로, 하루에 하나씩(미국만)</div>", unsafe_allow_html=True)
    Q1 = opt(lambda: QUANT.q01(P["^GSPC"]))
    Q2 = opt(lambda: QUANT.q02(P, L_)) if L_ is not None else None
    with st.container(border=True, key="card_5-2"):
        st.markdown("<div class='hd'><span class='no'>Q02. RSI 강세 다이버전스 (최근 5거래일, 유니버스)</span></div>", unsafe_allow_html=True)
        st.markdown("<div class='note'>오늘 저가가 3~20거래일 전 저점보다 낮은데 RSI(14)는 그 저점 날보다 높음, 그 저점 날 RSI ≤ 35 "
                    "(Murphy, 1999). 저가(장중) 기준</div>", unsafe_allow_html=True)
        if Q2 is None or Q2.empty:
            st.markdown("<div class='note'>최근 5거래일 켜진 종목 없음</div>", unsafe_allow_html=True)
        else:
            q = Q2.copy()
            q["종목"] = q["종목"].map(lambda t: dict(US + KR).get(t, t))
            q["켜진 날"] = pd.to_datetime(q["켜진 날"]).dt.strftime("%m-%d")
            q["저가"] = q["저가"].map(lambda x: f"{x:,.2f}")
            q["RSI"] = q["RSI"].map(lambda x: f"{x:.1f}")
            st.markdown(S.table(q[["종목", "켜진 날", "저가", "RSI"]]), unsafe_allow_html=True)
    with st.container(border=True, key="card_5-1"):
        st.markdown("<div class='hd'><span class='no'>Q01. S&P 500 주봉 이동평균 묶음 상태</span></div>", unsafe_allow_html=True)
        if Q1 is None or Q1.empty:
            st.markdown("<div class='warn'>S&P 500 자료를 읽지 못했습니다</div>", unsafe_allow_html=True)
        else:
            z = Q1.iloc[-1]
            st.markdown(f"<div class='mkt-h'>{int(z['단계'])}. {z['단계 이름']}</div>", unsafe_allow_html=True)
            st.markdown("<div class='note'>묶음 = 50·55·60·65·70·75주 이동평균, 기울기 = 4주 전 대비. 단계 이름은 의장 제공 그래프에 적힌 글 그대로 "
                        "(1 묶음 위·6개 모두 상승 / 2 묶음 안 / 3 이번 주 묶음 아래로 뚫음 / 4 아래·일부 선 하락 / 5 아래·6개 모두 하락)</div>",
                        unsafe_allow_html=True)
            q = Q1.tail(8).iloc[::-1].reset_index().rename(columns={"index": "주"})
            q["주"] = pd.to_datetime(q["주"]).dt.strftime("%m-%d")
            for c in ["S&P 500", "50주선", "75주선", "110주선"]:
                q[c] = q[c].map(lambda x: f"{x:,.1f}")
            for c in ["가장 위 선 대비%", "가장 아래 선 대비%"]:
                q[c] = q[c].map(lambda x: f"{x:+.1f}".replace("-", "−"))
            q["오르는 선"] = q["오르는 선"].map(lambda x: f"{int(x)}/6")
            q["단계"] = q["단계"].astype(int).astype(str) + ". " + q["단계 이름"]
            cols = ["주", "S&P 500", "50주선", "75주선", "110주선", "위치", "오르는 선", "가장 위 선 대비%", "가장 아래 선 대비%", "단계"]
            st.markdown(S.table(q[cols], color_cols=("가장 위 선 대비%", "가장 아래 선 대비%")), unsafe_allow_html=True)

with box(6):   # 의장 11/30: 고른 센터만 보임
    # ---------------- 맨 아래: MI 기준 ----------------
    st.markdown("<div id='sec-6' class='anchor'></div>", unsafe_allow_html=True)
    st.subheader("6. 기타")
    if MI_US is not None:
        with st.container(border=True, key="card_mi_rules"):
            st.markdown("<div class='hd'><span class='no'>MI 초록불 기준</span></div>", unsafe_allow_html=True)
            st.markdown("<div class='note'>미국 18개(MI01~MI11·MI13~MI18·MI20) + 참고1 값만, 한국(MI01~MI09·MI11·MI12·MI13·MI19, "
                        "MI11은 코스피, MI13은 한국 유니버스) · 계산 analysis/market_index/vote.py</div>",
                        unsafe_allow_html=True)
            criteria_table(MI_US, MI_KR, MI_VALS, MI_F)

    for _key, _title, _rules in (("card_v_rules", "밸류 V01~V13 기준", VALUE.RULES), ("card_c_rules", "차트 C01~C13 기준", CHART.RULES),
                                 ("card_fk_rules", "한국 수급 FLOW01~FLOW07 기준", FLOW_KR.RULES),
                                 ("card_fu_rules", "미국 수급 FLOW01~FLOW05 기준", FLOW_US.RULES),
                                 ("card_q_rules", "퀀트 Q01~ 기준", QUANT.RULES)):
        with st.container(border=True, key=_key):
            st.markdown(f"<div class='hd'><span class='no'>{_title}</span></div>", unsafe_allow_html=True)
            st.markdown(S.table(pd.DataFrame(_rules, columns=["번호", "이름", "기준·계산", "출처"])), unsafe_allow_html=True)


with box(7):   # 의장 12/3 "레드브릭스 옆에 News Room" — 손기자님 카드 상자(드라이브 손기자님/상자.zip) 그대로
    st.markdown("<div id='sec-7' class='anchor'></div>", unsafe_allow_html=True)
    st.subheader("7. News Room")
    try:
        def _get(p):
            _o = requests.post(secret("DRIVE_URL"), data=json.dumps({"token": secret("DRIVE_TOKEN"), "action": "get", "path": p}),
                               timeout=300).json()
            return _o if _o.get("ok") and _o.get("found") else None
        _out = _get("콜로키움 수집데이터/손기자님/상자.zip")
        if _out is None:   # 첫 채점 전: 이 방이 올린 입력 묶음 중 가장 새것
            _n = 1
            while (_x := _get(f"콜로키움 수집데이터/손기자님/입력/입력_{_n:04d}.zip")) is not None and _n < 200:
                _out, _n = _x, _n + 1
        if _out is not None:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis", "son"))
            import view as SON_VIEW  # noqa: E402
            st.markdown(SON_VIEW.page_from_zip(base64.b64decode(_out["data"])), unsafe_allow_html=True)
        else:
            st.markdown("<p>손기자님 상자가 아직 드라이브에 없습니다.</p>", unsafe_allow_html=True)
    except Exception as _e:  # noqa: BLE001
        st.markdown(f"<p>News Room을 만들지 못했습니다: {_e}</p>", unsafe_allow_html=True)


# ---------------- 맨 앞 센터 지도 (의장 11/30: 각 센터의 역할과 주요 결과가 한눈에) ----------------
def _map():
    """맨 앞 센터 지도: 센터마다 색 칸 하나(역할·큰 숫자·주요 결과 줄), 아래 '열기' (의장 11/30 15:22 디자인)"""
    nm = dict(US + KR)
    sg = lambda v, d=1: (f"<span class='up'>{v:+.{d}f}</span>" if v > 0 else f"<span class='down'>{v:+.{d}f}</span>").replace("-", "−")
    cards = []

    def card(no, title, role, big, sub, rows):
        """rows: (이름, 값) — 한 줄에 하나"""
        rr = "".join(f"<div class='row'><span class='k'>{k}</span><span class='v'>{v}</span></div>" for k, v in rows)
        cards.append(f"<div class='c c{no}'><div class='head'><div class='t'>{no}. {title}</div></div>"
                     f"<div class='body'><div class='big'>{big}</div><div class='sub'>{sub}</div><div class='rows'>{rr}</div></div></div>")

    names = lambda s, f=lambda v: sg(v): "<br>".join(f"<b>{nm.get(t, t)}</b> {f(v)}" for t, v in s.items())
    # 1. 마켓
    try:
        tu, tk = MI_US.dropna(subset=["켜진 수"]), MI_KR.dropna(subset=["켜진 수"])
        a, b = tu.iloc[-1], tk.iloc[-1]
        card(1, "마켓센터", "바닥 가능성",
             f"{int(a['켜진 수'])}<small>/{int(a['자료 수'])}</small> <span class='sep'>·</span> {int(b['켜진 수'])}<small>/{int(b['자료 수'])}</small>",
             "바닥권 기준 중 켜진 수 (미국 · 한국)",
             [("미국", f"{int(a['켜진 수'])}개 켜짐 <span class='dim'>({tu.index[-1]:%m-%d}, 전 거래일 {int(tu['켜진 수'].iloc[-2])}개)</span>"),
              ("한국", f"{int(b['켜진 수'])}개 켜짐 <span class='dim'>({tk.index[-1]:%m-%d}, 전 거래일 {int(tk['켜진 수'].iloc[-2])}개)</span>")])
    except Exception:
        card(1, "마켓센터", "바닥 가능성", "—", "자료 없음", [])
    # 2. 밸류 — 12/3 의장: 첫 화면은 V01~V13 밸류 판정 중심 (지수보다 강한·약한 종목은 3. 차트센터로)
    try:
        u, k = VT.reindex([t for t, _ in US]), VT.reindex([t for t, _ in KR])
        f_hi = lambda T: T["V10"][T["V10"] >= 8]     # Piotroski(2000): 8~9점 = 재무 튼튼(높은 점수 묶음)
        f_lo = lambda T: T["V10"][T["V10"] <= 1]     # 0~1점 = 재무 약함(낮은 점수 묶음)
        both = VT.reindex([t for t, _ in US + KR])
        fs = lambda x: names(x.sort_values(ascending=False).head(4), lambda v: f"{v:.0f}점") if len(x) else "없음"
        card(2, "밸류센터", "기업 보고",
             f"{len(f_hi(u))}<small>/{int(u['V10'].notna().sum())}</small> <span class='sep'>·</span> "
             f"{len(f_hi(k))}<small>/{int(k['V10'].notna().sum())}</small>",
             "V10 F점수 8점 이상 종목 수 (미국 · 한국)",
             [("V10 F점수 8~9 (재무 튼튼)", fs(f_hi(both))),
              ("V10 F점수 0~1 (재무 약함)", fs(f_lo(both))),
              ("V11 예상 밖 이익 큰 종목", names(both["V11"].dropna().sort_values().tail(3).iloc[::-1], lambda v: sg(v, 2))),
              ("V09 잉여현금흐름 수익률 높은 종목", names(both["V09"].dropna().sort_values().tail(3).iloc[::-1], lambda v: f"{v:.1f}%"))])
    except Exception:
        card(2, "밸류센터", "기업 보고", "—", "자료 없음", [])
    # 3. 차트 — 지수보다 강한·약한 종목(3달)을 여기로 (12/3 의장: 강함 먼저, 기준 날짜)
    try:
        u, k = CT.reindex([t for t, _ in US]), CT.reindex([t for t, _ in KR])
        both = CT.reindex([t for t, _ in US + KR])
        r = RT["V12 3달"].dropna().drop(["QQQM", "SPYM"], errors="ignore").sort_values()
        kk = RK["V12 3달"].dropna().sort_values()
        du, dk = last_day([t for t, _ in US]), last_day([t for t, _ in KR])
        card(3, "차트센터", "차트 보고",
             f"{int((u['C06'] > 0).sum())}<small>/{int(u['C06'].notna().sum())}</small> <span class='sep'>·</span> "
             f"{int((k['C06'] > 0).sum())}<small>/{int(k['C06'].notna().sum())}</small>",
             "5개월선 위 종목 수 (미국 · 한국)",
             [(f"미국 지수보다 강함 (3달, {du:%m/%d})", names(r.tail(3).iloc[::-1])),
              (f"한국 지수보다 강함 (3달, {dk:%m/%d})", names(kk.tail(3).iloc[::-1])),
              ("미국 지수보다 약함", names(r.head(3))), ("한국 지수보다 약함", names(kk.head(3))),
              ("52주 고가 근접", names(both["C07"].dropna().sort_values().tail(3).iloc[::-1])),
              ("5개월선 아래 깊음", names(both["C06"].dropna().sort_values().head(3)))])
    except Exception:
        card(3, "차트센터", "차트 보고", "—", "자료 없음", [])
    # 4. 수급
    try:
        # 12/2 대표: 외국인 순매수는 자주 바뀌므로 오늘(가장 최근 하루) 기준, 억 원
        D = load_flow()
        D["코드"] = D["코드"].str.zfill(6)
        d0 = D["날짜"].max()
        code2t = {t.split(".")[0]: t for t, _ in KR}
        x = D[(D["날짜"] == d0) & D["코드"].isin(code2t)].drop_duplicates("코드", keep="last")
        f = pd.Series(x["외국인"].values / 100, index=[code2t[c] for c in x["코드"]]).sort_values()
        day = f"{pd.to_datetime(d0):%m/%d}"
        rows = [(f"외국인 순매수 ({day}, 억 원)", names(f.tail(3).iloc[::-1], lambda v: f"{v:+,.0f}")),
                (f"외국인 순매도 ({day}, 억 원)", names(f.head(3), lambda v: f"{v:+,.0f}"))]
        try:   # 외국인 보유 비율: 4개 기업만, 한 줄씩(12/2 대표). 과거치 = 한투·한국거래소(source/stock/foreign_hold.py)
            H = load_flow("콜로키움 수집데이터/1_data/가격10년_외국인보유율.csv.gz")
            H["날짜"] = pd.to_datetime(H["날짜"].astype(str))
            H = H[H["외국인보유율"] > 0].sort_values("날짜")   # 장 전 0 줄 빼기
            H["코드"] = H["코드"].astype(str).str.zfill(6)
            hs = []
            for c in ["005930", "000660", "278470"]:   # 12/2 대표: 삼성전자 · SK하이닉스 · 에이피알 순서, 3개만
                g = H[H["코드"] == c]
                if g.empty:
                    continue
                s_ = g.set_index("날짜")["외국인보유율"]
                v, t = s_.iloc[-1], s_.index[-1]
                m_ = s_[s_.index <= t - pd.DateOffset(months=1)]
                d1 = f"{v - s_.iloc[-2]:+.2f}%p" if len(s_) > 1 else "—"
                m1 = f"{v - m_.iloc[-1]:+.2f}%p" if len(m_) else "—"
                hs.append(f"{g['이름'].iloc[-1]} <b>{v:.2f}%</b><br>&nbsp;&nbsp;&nbsp;({d1} / {m1})")
            rows.append(("외국인 보유비율", "<br>".join(hs)))
        except Exception:  # noqa: BLE001
            rows.append(("외국인 보유비율", "자료 받는 중"))
        card(4, "수급분석센터", "누가 사고 파는가 · 한국·미국 따로",
             f"{int((f > 0).sum())}<small>/{len(f)}</small>", f"한국 외국인 순매수 종목 수 ({day})", rows)
    except Exception:
        card(4, "수급분석센터", "누가 사고 파는가", "—", "자료 없음", [])
    # 5. 퀀트
    try:
        z = Q1.iloc[-1]
        card(5, "퀀트센터", "투자전략 (미국)", f"{int(z['단계'])}<small>단계</small>",
             f"Q01 S&P 500 주봉 이동평균 묶음 ({Q1.index[-1]:%m-%d})",
             [("이번 주", f"<b>{z['단계 이름']}</b>"), ("가장 위 선 대비", f"{sg(z['가장 위 선 대비%'])}%"),
              ("오르는 선", f"{int(z['오르는 선'])}/6"), ("지난주", Q1['단계 이름'].iloc[-2]),
              ("Q02 RSI 강세 다이버전스 (최근 5거래일)",
               "<br>".join(f"<b>{nm.get(r['종목'], r['종목'])}</b> {pd.Timestamp(r['켜진 날']):%m/%d}" for _, r in Q2.head(6).iterrows())
               if Q2 is not None and not Q2.empty else "없음")])
    except Exception:
        card(5, "퀀트센터", "투자전략", "—", "자료 없음", [])
    with MAP.container():
        if SEL:
            c1, _ = st.columns([1, 5])
            c1.button("← 닫기 (다섯 센터로)", on_click=_open, args=(0,), width="stretch", key="close_center")
            return
        cols = st.columns(5, gap="small")
        for i, (col, html_) in enumerate(zip(cols, cards), start=1):
            with col:
                st.markdown(html_, unsafe_allow_html=True)
                st.button("열기", key=f"open_{i}", on_click=_open, args=(i,), width="stretch")
        st.button("6. 기타 · 기준표 열기", key="open_6", on_click=_open, args=(6,), width="stretch")
        st.button("News Room", key="open_7", on_click=_open, args=(7,), width="stretch")   # 의장 12/3


_map()
_HIDE.empty()   # 고르지 않은 센터는 지움
if SEL:   # 의장 11/30 15:21 "제일 아래에도 있어야지"
    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    _b, _ = st.columns([1, 5])
    _b.button("← 닫기 (다섯 센터로)", on_click=_open, args=(0,), width="stretch", key="close_center_bottom")
