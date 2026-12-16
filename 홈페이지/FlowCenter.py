"""Flow Analysis Center (블록 2) — 읽기: L(지수·CFTC·업종 ETF·순매수) + 마켓 블록의 M10 → 계산: CTA·수급 표(flow) → 화면 조각
들어가는 것: ctx(U, L, Cl, 마켓 결과)  나오는 것: {"key": "2", "section", "card", "pages"}"""
import numpy as np
import pandas as pd

import page as P
from 공용 import MISS, WARN, cta

# ---------------------------------------------------------------- 수급
FLOW_US = [("CTA", "추세 추종 펀드 포지션 추정(σ), −3σ 이하 = 많이 판 상태", "깃랩 cta.py (가격 추세 재현)"),
           ("자산운용사 순매수 비율", "CFTC E-mini S&P500 자산운용사 (매수−매도)÷(매수+매도), %", "CFTC 보고서(주 1번)"),
           ("SPDR 업종 ETF 방어 대 성장", "방어(XLP·XLU·XLV) ÷ 성장(XLK·XLY·XLC) 가격 비율의 20일 변화, % (오르면 방어로 쏠림)", "자금 유입 자료가 없어 가격 비율로 봄"),
           ("미국 공매도 잔고 일수", "공매도 잔고 ÷ 하루 평균 거래량", "FINRA — 드라이브에 자료 없음"),
           ("미국 공매도 잔고 증감", "이번 ÷ 지난 결제일 − 1, %", "FINRA — 드라이브에 자료 없음"),
           ("미국 ETF 좌수", "상장 좌수 20일 변화, %", "드라이브에 자료 없음"),
           ("지수 국면 (수익이 높았던·낮았던 국면)", "S&P500·나스닥100·코스피 날마다 수익률로 하방 편차(로그)·소르티노 비율(반감기 5·10·21일) 6개를 만들어 "
            "점프 모델로 두 국면으로 나눔, 국면이 바뀔 때 벌점 λ=50. 수익이 높았던 쪽과 낮았던 쪽으로 이름 붙임", "Shu·Yu·Mulvey 2024, jumpmodels 패키지(Apache-2.0)")]


FLOW_KR = [("한국 외국인 순매수", "일별 순매수 금액(백만원)"), ("한국 기관 순매수", "일별 순매수 금액(백만원)"),
           ("한국 개인 순매수", "일별 순매수 금액(백만원)"), ("한국 외국인·기관 동시 순매수", "외국인·기관이 함께 산 종목"),
           ("한국 ETF 좌수", "드라이브에 자료 없음"), ("한국 공매도", "드라이브에 자료 없음")]


# 한투 가격은 분할 전후가 그대로 이어짐 → 분할 전 가격을 나눠 맞춤 (State Street 2025-11-20 발표, 2025-12-05부터 2대1)
DEF, GRO = ["XLP", "XLU", "XLV"], ["XLK", "XLY", "XLC"]


SPLIT = {"XLK": ("2025-12-05", 2), "XLY": ("2025-12-05", 2), "XLU": ("2025-12-05", 2)}


REGIME_IX = [("^GSPC", "S&P500"), ("^NDX", "나스닥100"), ("^KS11", "코스피")]


HLS, LAMBDA = (5, 10, 21), 50.0


def regime(Cl):
    """지수마다 강세(1)·약세(0) 국면. 지수 자료가 없으면 그 지수만 결측(빈 Series)."""
    from jumpmodels.jump import JumpModel
    from jumpmodels.preprocess import DataClipperStd, StandardScalerPD
    out = {}
    for t, nm in REGIME_IX:
        c = Cl[t].dropna() if t in Cl else pd.Series(dtype=float)
        if len(c) < 300:
            out[nm] = pd.Series(dtype=float)
            continue
        r = np.log(c).diff().dropna()
        f = {}
        for h in HLS:
            dd = np.sqrt((r.clip(upper=0) ** 2).ewm(halflife=h).mean())
            f[f"dd_{h}"] = np.log(dd)
            f[f"sortino_{h}"] = r.ewm(halflife=h).mean() / dd
        X = pd.DataFrame(f).replace([np.inf, -np.inf], np.nan).dropna()
        X = StandardScalerPD().fit_transform(DataClipperStd(mul=3.0).fit_transform(X))
        jm = JumpModel(n_components=2, jump_penalty=LAMBDA, random_state=0)
        jm.fit(X, ret_ser=r.reindex(X.index), sort_by="cumret")   # 0 = 누적 수익 높은 쪽(강세)
        out[nm] = (jm.predict_online(X) == 0).astype(float)
    return out


def flow(uni, L, Cl, cta_df, ratio):
    out = {"cta": cta_df["CTA σ"] if cta_df is not None and len(cta_df) else pd.Series(dtype=float), "ratio": ratio}
    out["regime"] = regime(Cl)
    out["ix"] = {nm: Cl[t].dropna() for t, nm in REGIME_IX if t in Cl}
    E = Cl.reindex(columns=DEF + GRO).copy()
    for t, (day, k) in SPLIT.items():
        E.loc[E.index < day, t] /= k
    d, g = E[DEF], E[GRO]
    if d.notna().any().all() and g.notna().any().all():
        dg = (d / d.bfill().iloc[0]).mean(axis=1, skipna=False) / (g / g.bfill().iloc[0]).mean(axis=1, skipna=False)
        out["dg"] = dg.dropna()
    else:
        out["dg"] = pd.Series(dtype=float)
    K = L[L["항목"].isin(["외국인 순매수(백만원)", "기관 순매수(백만원)", "개인 순매수(백만원)"])]
    out["kr_day"] = None
    out["kr_stock"] = pd.DataFrame()
    out["kr_per"] = {}
    if len(K):
        day = K["날짜"].max()
        out["kr_day"] = day
        x = K[K["날짜"] == day].pivot_table(index="티커", columns="항목", values="값", aggfunc="last")
        x.columns = [c.split(" ")[0] for c in x.columns]
        mk = x.reindex(["KOSPI", "KOSDAQ"]).dropna(how="all")
        # 시장별 외국인·기관·개인 순매수 합: 1일·1주일·1개월·1년 (대표님 12/14 16:04). 자료가 그 기간보다 짧으면 있는 날만 더하고 날 수를 적음
        H = K[K["티커"].isin(["KOSPI", "KOSDAQ"])].pivot_table(index=["티커", "날짜"], columns="항목", values="값", aggfunc="last")
        H.columns = [c.split(" ")[0] for c in H.columns]
        per = {}
        for m in ("KOSPI", "KOSDAQ"):
            if m not in H.index.get_level_values(0):
                continue
            h = H.loc[m].sort_index()
            for nm, since in (("1일", day), ("1주일", day - pd.Timedelta(days=7)), ("1개월", day - pd.DateOffset(months=1)), ("1년", day - pd.DateOffset(years=1))):
                w = h[h.index >= since] if nm == "1일" else h[h.index > since]
                full = nm == "1일" or h.index.min() <= since
                per[(m, nm)] = (w.sum(min_count=1), len(w), full)
        out["kr_per"] = per
        st = x.drop(index=mk.index, errors="ignore")
        names = dict(zip(uni["티커"].astype(str), uni["기업이름"]))
        st.insert(0, "이름", [names.get(t, t) for t in st.index])
        out["kr_stock"] = st
    return out


def section_flow(Fd):
    cta = Fd["cta"]
    dg = Fd["dg"]
    dg20 = (dg / dg.shift(20) - 1) * 100 if len(dg) else dg
    c_last = cta.dropna().iloc[-1] if len(cta.dropna()) else np.nan
    RG, IX = Fd.get("regime", {}), Fd.get("ix", {})
    rg_g = ""
    for nm, s in RG.items():
        px = IX.get(nm, pd.Series(dtype=float))
        if len(s):
            run = int((s[::-1] == s.iloc[-1]).cumprod().sum())
            # 대표님 12/15 15:43: '강세·약세' 큰 굵은 글자는 촌스럽고 단정적 → 큰 글자 없이 모델이 나눈 기준(수익이 높았던/낮았던 국면) 그대로 작게
            big = ("", f"점프 모델 · {'수익이 높았던' if s.iloc[-1] == 1 else '수익이 낮았던'} 국면 {run}거래일째 ({s.index[-1]:%m-%d})")
            px = px[px.index >= s.index[0]]
        else:
            big, px = ("", f"{nm} 국면 (자료 없음, 결측)"), pd.Series(dtype=float)
        rg_g += P.lw(px, nm, "", 0 if nm == "코스피" else 2, "regime", reg=s if len(s) else None, big=big)
    r_ = Fd["ratio"].dropna()
    dg_last, dg20_last = (dg.dropna().iloc[-1] if len(dg.dropna()) else np.nan), (dg20.dropna().iloc[-1] if len(dg20.dropna()) else np.nan)
    us = ("<div class='lwrow'>"
          + P.lw(cta, "CTA (σ)", "σ", 2, ref=[-3.0, 3.0], band=[[3.0, "rgba(11,90,53,.55)", 1], [-3.0, "rgba(219,39,119,.50)", 0]],
                 big=(P.num(c_last, "{:.2f}σ") or "—", "CTA (−3σ 아래 = 많이 판 상태, +3σ 위 = 많이 산 상태)"))
          + P.lw(r_, "자산운용사 순매수 비율", "%", 1, big=(P.num(r_.iloc[-1] if len(r_) else np.nan, "{:.1f}%") or "—", "자산운용사 순매수 비율"))
          + P.lw(dg, "SPDR 방어 ÷ 성장", "", 3,
                 big=(P.num(dg_last, "{:.3f}") or "—", "방어(XLP·XLU·XLV) ÷ 성장(XLK·XLY·XLC), 오르면 방어 쏠림", f"20일 변화 {P.num(dg20_last, '{:+.1f}%') or '—'}"))
          + "</div>"
          + "<h4 class='en sm'>Market Regime — Jump Model <span style='font-size:.8rem;font-weight:500;color:#64748b'>배경: 초록 = 수익이 높았던 국면 · 분홍 = 낮았던 국면</span></h4>"
          + "<div class='lwrow'>" + rg_g + "</div>"
          + "<div class='ts-note'>미국 공매도 잔고 일수·증감(FINRA)과 미국 ETF 좌수는 드라이브에 자료가 없어 결측입니다. "
            "SPDR 업종 ETF는 자금 유입 자료가 없어 가격 비율로 봅니다. XLK·XLY·XLU는 2025-12-05 2대1 분할 전 가격을 2로 나눠 맞췄습니다.</div>")
    day = Fd["kr_day"]
    if day is None:
        kr = "<div class='ts-note'>한국장 수급(외국인·기관·개인 일별 순매수)은 월요일 저녁 8시 수집 뒤 채워집니다. 한투가 오후 3시 40분 전에는 이 자료를 주지 않습니다.</div>"
        kr_n, kr_sub = "—", "저녁 8시 수집 뒤 채움"
    else:
        st = Fd["kr_stock"]
        both = st[(st.get("외국인", 0) > 0) & (st.get("기관", 0) > 0)]["이름"].tolist() if len(st) else []
        per, bx = Fd.get("kr_per", {}), ""
        for m_ in ("KOSPI", "KOSDAQ"):
            row = ""
            for nm in ("1일", "1주일", "1개월", "1년"):
                if (m_, nm) not in per:
                    continue
                v, n, full = per[(m_, nm)]
                row += P.vbars(f"{m_} {nm}", [(w, v.get(w, np.nan)) for w in ("외국인", "기관", "개인")], "백만원",
                              "" if full else f"자료가 {n}거래일뿐이라 그만큼만 더함")
            if row:
                bx += f"<div class='bxrow'>{row}</div>"
        kr = (f"<div class='ts-sub'>기준일 {day:%Y-%m-%d}</div>" + bx
              + "<div class='ts-grid'>" + "".join(P.img(P.hbar(st.set_index("이름")[who], f"{who} 순매수 {day:%m-%d}"), who)
                                                  for who in ("외국인", "기관", "개인") if who in st) + "</div>"
              + f"<div class='ts-note'>외국인·기관 동시 순매수: {', '.join(both) or '없음'}. 한국 ETF 좌수·공매도는 드라이브에 자료가 없어 결측입니다.</div>")
        n_buy = int((st.get("외국인", pd.Series(dtype=float)) > 0).sum()) if len(st) else 0
        kr_n, kr_sub = f"{n_buy}", f"한국 외국인 순매수 종목 수 ({day:%m-%d})"
    body = ("<h4 class='en'>1. US Market Flow</h4>" + us
            + "<h4 class='en'>2. Korea Market Flow</h4>" + kr
            + "<h4>기준</h4>" + P.rules(FLOW_US + [(a, b) for a, b in FLOW_KR]))
    card = P.card(2, "Flow Analysis Center", f"{P.num(c_last, '{:.1f}')}σ", "", "CTA (미국장 먼저)",
                  [("한국장", f"{kr_n} · {kr_sub}")])
    return P.section(2, "Flow Analysis Center", body), card, []


def run(ctx):
    Cl = ctx["Cl"]
    try:
        m = pd.DataFrame({"SPX": Cl.get("^GSPC"), "NDX": Cl.get("^NDX"), "RUT": Cl.get("^RUT")}).ffill(limit=3).dropna()
        cta_df = cta(m)
    except Exception as e:   # noqa: BLE001   CTA만 비우고 수급 표는 만듦
        MISS.append(f"CTA: 계산 못 함 ({e})")
        WARN.append(f"CTA: 코드 오류 {type(e).__name__}: {str(e)[:150]}")
        cta_df = None
    mk = ctx.get("마켓") or {}
    Lg = mk["val"].get("M10") if "val" in mk else None
    Fd = flow(ctx["U"], ctx["L"], Cl, cta_df, Lg if Lg is not None else pd.Series(dtype=float))
    section, card, pages = section_flow(Fd)
    return {"key": "2", "section": section, "card": card, "pages": {"no": 2, "name": "Flow Analysis Center", "url": "", "pages": pages}}
