"""Market Center (블록 1) — 읽기: 사본 긴 표 L(시장지표·지수·MOVE) → 계산: M01~M10 켜짐 → 화면 조각 + everydaydata 하루 파일
들어가는 것: ctx(L, NOW)  나오는 것: {"key": "1", "section", "card", "pages", "val"} (val은 수급 블록이 M10을 씀)"""
import io

import numpy as np
import pandas as pd

import page as P
from 공용 import COLS, MISS, NOW, OUT, cta, put_bytes

NAMES = {"M01": "Fear & Greed", "M02": "CPCE", "M03": "CTA", "M04": "VIX", "M05": "VIX ÷ VIX3M",
         "M06": "MOVE", "M07": "OVX", "M08": "High Yield Spread", "M09": "US 10Y Treasury", "M10": "자산운용사 순매수 비율"}


RULE = {"M01": "15 이하", "M02": "0.7 이상", "M03": "−3σ 이하", "M04": "30 이상 켜짐, 25 아래 꺼짐", "M05": "1 이상",
        "M06": "99.75 이상, 5거래일 유지", "M07": "47.5 이상", "M08": "3.7% 이상", "M09": "4.8% 이상", "M10": "최근 52주 하위 10%"}


WANT = {"^GSPC", "^NDX", "^RUT", "^MOVE", "VIX", "VIX3M", "OVX", "CPCE", "DGS10", "BAMLH0A0HYM2", "13874A", "CNN_FG"}


def market_wide(L):
    x = L[L["티커"].isin(WANT)]
    return x.pivot(index="날짜", columns=["티커", "항목"], values="값").sort_index()


def col(W, tick, item):
    """자료가 없으면 결측(빈 줄)으로 두고 넘어감 (대원칙)"""
    if (tick, item) not in W:
        MISS.append(f"마켓: 드라이브 1_data에 {tick} {item} 없음")
        return pd.Series(dtype=float)
    return W[(tick, item)].dropna()


def latch(x, on, off):
    out, lit = [], False
    for a in x.values:
        if a >= on:
            lit = True
        elif lit and a < off:
            lit = False
        out.append(lit)
    return pd.Series(out, index=x.index, dtype=float)


def compute(W):
    spx = col(W, "^GSPC", "종가")
    days = spx.index
    fill = lambda s: s.reindex(s.index.union(days)).ffill(limit=3).reindex(days)   # 빈 날은 전날 값(최대 3거래일)
    m = pd.DataFrame({"SPX": spx, "NDX": col(W, "^NDX", "종가"), "RUT": col(W, "^RUT", "종가")})
    m = m.reindex(m.index.union(days)).ffill(limit=3).reindex(days).dropna()
    vix, vix3m = col(W, "VIX", "종가"), col(W, "VIX3M", "종가")
    L, S_ = col(W, "13874A", "매수 계약"), col(W, "13874A", "매도 계약")
    ratio = ((L - S_) / (L + S_) * 100).dropna()          # 자산운용사 순매수 비율
    pct = ratio.rolling(52, min_periods=47).rank(pct=True) * 100
    raw = {"M01": col(W, "CNN_FG", "값"), "M02": col(W, "CPCE", "값"), "M03": cta(m)["CTA σ"],
           "M04": vix, "M05": (vix / vix3m).dropna(), "M06": col(W, "^MOVE", "종가"), "M07": col(W, "OVX", "종가"),
           "M08": col(W, "BAMLH0A0HYM2", "값"), "M09": col(W, "DGS10", "값"),
           "M10": ratio.reindex(ratio.index.union(days)).ffill(limit=8).reindex(days)}   # 주 1번 자료 → 다음 발표까지
    v = {k: (fill(s) if k != "M10" else s) for k, s in raw.items()}
    p10 = pct.reindex(pct.index.union(days)).ffill(limit=8).reindex(days)
    on = {"M01": v["M01"] <= 15, "M02": v["M02"] >= 0.7, "M03": v["M03"] <= -3.0,
          "M04": fill(latch(raw["M04"], 30, 25)) > 0, "M05": v["M05"] >= 1,
          "M06": fill((raw["M06"] >= 99.75).astype(int).rolling(5, min_periods=1).max()) > 0,
          "M07": v["M07"] >= 47.5, "M08": v["M08"] >= 3.7, "M09": v["M09"] >= 4.8, "M10": p10 <= 10}
    lit = pd.DataFrame({k: on[k].astype(float).where(v[k].notna() if k != "M10" else p10.notna()) for k in NAMES})
    val = pd.DataFrame(v)
    rows = []
    for k in NAMES:
        rows += [(k, NAMES[k], k, d, "값", float(x)) for d, x in val[k].dropna().items()]
        rows += [(k, NAMES[k], k, d, "켜짐", float(x)) for d, x in lit[k].dropna().items()]
    cnt, have = lit.sum(axis=1, min_count=1), lit.notna().sum(axis=1)
    for d in days:
        if have[d]:
            rows += [("M", "MarketCenter", "M", d, "켜진 수", float(cnt[d])), ("M", "MarketCenter", "M", d, "자료 수", float(have[d]))]
    out = pd.DataFrame(rows, columns=COLS)
    out["날짜"] = out["날짜"].dt.strftime("%Y-%m-%d")
    return out, val, lit, p10


FULL = {"M02": "Cboe Equity Put/Call Ratio · 주식 옵션 풋 ÷ 콜 거래량",
        "M03": "Commodity Trading Advisor · 추세 추종 펀드 포지션 추정",
        "M04": "Cboe Volatility Index · S&P500 30일 예상 변동성",
        "M05": "VIX3M = 3개월 예상 변동성",
        "M06": "ICE BofA MOVE Index · 미국 국채 예상 변동성",
        "M07": "Cboe Crude Oil Volatility Index · 원유 예상 변동성"}   # 약자 풀이 (대표님 12/15 15:48)


def mk_table(T, last):
    """신호등 → 지표(약자 풀이 작게) → 오늘 값(굵게, 아래에 켜짐 기준 작게). 번호·날짜 칸 없음 — 휴대폰 한 화면에 세 칸 (대표님 12/19 09:14)
    날짜는 맨 위 한 번만, 마지막 날과 다른 지표만 값 아래에 작게 적음"""
    trs = []
    for _, r in T.iterrows():
        lamp = {"@ON@": "<span class='lamp on' title='켜짐'></span>", "@OFF@": "<span class='lamp off' title='꺼짐'></span>"}.get(r["신호"], "<span class=na>—</span>")
        k = r["번호"]
        full = f"<small class='full'>{P.esc(FULL[k])}</small>" if k in FULL else ""
        v, _, extra = r["값"].partition(" (")   # M10 '(52주 백분위 N)'은 값 아래 작은 줄로
        note = r["켜짐 기준"] + (f" · {extra.rstrip(')')}" if extra else "") + (f" · {r['날짜']}" if r["날짜"] and r["날짜"] != f"{last:%Y-%m-%d}" else "")
        val = f"<b>{P.esc(v)}</b>" if v else "<span class=na>—</span>"
        trs.append(f"<tr><td>{lamp}</td><td><span>{P.esc(NAMES[k])}</span>{full}</td>"
                   f"<td>{val}<small class='full'>{P.esc(note)}</small></td></tr>")
    return ("<div class='tw mkw'><table class='t mk'><thead><tr><th>신호</th><th>지표</th><th>값</th></tr></thead><tbody>"
            + "".join(trs) + "</tbody></table></div>")


def section_market(val, lit, p10, now):
    last = val.dropna(how="all").index.max()
    lt = lit.loc[last] if last is not None and last == last else pd.Series(dtype=float)
    rows = []
    for k in NAMES:
        v = val[k].dropna()
        o = lt.get(k, np.nan)
        rows.append({"번호": k, "지표": NAMES[k], "켜짐 기준": RULE[k],
                     "값": (f"{v.iloc[-1]:.2f}" if len(v) else "") + (f" (52주 백분위 {p10.dropna().iloc[-1]:.0f})" if k == "M10" and p10.notna().any() else ""),
                     "날짜": f"{v.index[-1]:%Y-%m-%d}" if len(v) else "", "신호": "@ON@" if o == 1 else ("@OFF@" if o == 0 else "")})
    T = pd.DataFrame(rows)
    imgs = [P.bars(k, NAMES[k], RULE[k], val[k], lit[k], now) for k in NAMES]
    n_on, n_have = int(lt.sum()) if len(lt) else 0, int(lt.notna().sum()) if len(lt) else 0
    body = (f"<div class='ts-big'><div class='k'><b>{n_on} / {n_have}</b><span>켜짐 · {last:%m/%d} 종가</span></div>"
            f"<div class='k'><b>Sandass</b><span>바닥 신호</span></div></div>"
            + mk_table(T, last)
            + "<h4>그래프 (켜진 날 빨간 막대, 점선 = 켜짐 기준)</h4><div class='ts-grid'>" + "".join(P.img(b, NAMES[k]) for b, k in zip(imgs, NAMES)) + "</div>")
    card = P.card(1, "Market Center", f"{n_on}", f"/{n_have}", f"켜짐 ({last:%m/%d} 종가)",
                  [("켜진 것", ", ".join(NAMES[k] for k in NAMES if lt.get(k) == 1) or "없음")])
    return P.section(1, "Market Center", body), card, [b for b in imgs if b]


def run(ctx):
    out, val, lit, p10 = compute(market_wide(ctx["L"]))
    day_ = out["날짜"].max()   # 그날 하루 줄만 올림 (10년치 통째로 다시 올리지 않음 — 대표님 12/16 21:27)
    buf = io.BytesIO()
    out[out["날짜"] == day_].to_parquet(buf, index=False, compression="zstd")
    nm_ = f"MarketCenter_daily_{day_.replace('-', '')}.parquet"
    if put_bytes(f"{OUT}/{nm_}", buf.getvalue()):
        print(f"[저장] everydaydata/{nm_} {int((out['날짜'] == day_).sum())}줄", flush=True)
    last = val.dropna(how="all").index.max()
    print(f"[마켓 마지막 날 {last:%Y-%m-%d}] 켜진 수 {int(lit.loc[last].sum())} / 자료 수 {int(lit.loc[last].notna().sum())}", flush=True)
    section, card, pages = section_market(val, lit, p10, NOW)
    return {"key": "1", "section": section, "card": card, "pages": {"no": 1, "name": "Market Center", "url": "", "pages": pages}, "val": val}
