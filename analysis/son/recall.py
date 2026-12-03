"""회상 = 새 뉴스와 비슷한 옛 카드 찾기 + '이 정도 하락이 지난 10년에 몇 번' 세기.

비슷한 카드 찾기: Generative Agents(2023) 공식 그대로(아래 similar 설명).

하락 횟수 (손기자님이 기억으로 말하지 않고 코드로 셈) — 표준 정의 없음(대표님 허락 필요):
 - 오늘 지수가 최근 20거래일 최고 종가에서 몇 % 내려와 있는지 계산
 - 지난 10년에 같은 폭 이상 내려온 '첫날'들을 찾음(앞 사례 뒤 20거래일 안의 날은 같은 사례로 봄)
 - 그 뒤 5·20·60거래일 수익률의 중앙값과 오른 비율, 그 사이 더 떨어진 폭의 중앙값
"""
import hashlib
import json
import math
import os
import re

import pandas as pd

import llm
import prices as P
import store as S


def _vec_cache():
    fp = S.path("벡터.json")
    return (json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}), fp


def _key(text):
    return hashlib.md5(text.encode()).hexdigest()[:12]


def _text(c):
    # 문장 벡터에 넣는 칸만(겹치는 칸·옛 기록은 넣지 않음). 인사이트는 본문, 근거는 요약.
    return (f"{c.get('제목', '')}\n{c.get('사건종류', '')}\n{c.get('관련', '')}\n{c.section('사실')}\n{c.get('이유', '')}\n"
            f"{c.section('인사이트')}{c.section('요약')}")


def vectors(cs):
    cache, fp = _vec_cache()
    need = [c for c in cs if cache.get(c.id, {}).get("k") != _key(_text(c))]
    if need:
        vs = llm.embed([_text(c) for c in need])
        if vs is None:
            return None
        for c, v in zip(need, vs):
            cache[c.id] = {"k": _key(_text(c)), "v": v}
        json.dump(cache, open(fp, "w", encoding="utf-8"))
    return {c.id: cache[c.id]["v"] for c in cs}


def _cos(a, b):
    num = sum(x * y for x, y in zip(a, b))
    return num / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) + 1e-12)


def _bigram(a, b):
    g = lambda s: {s[i:i + 2] for i in range(len(s) - 1)}
    A, B = g(re.sub(r"\s", "", a)), g(re.sub(r"\s", "", b))
    return len(A & B) / (len(A | B) or 1)


def similar(card, k=3):
    """Generative Agents(Park 외 2023) 회상 공식 그대로:
       점수 = 최근성 + 중요도 + 관련성 (셋 다 0~1로 최소-최대 정규화, 무게 1:1:1 = 논문 기본값).
       - 최근성: 0.99^(최근 순서). 공개 코드 scratch.py 의 recency_decay = 0.99 를 그대로 씀(최신이 1번).
       - 중요도: 카드를 만들 때 제미나이가 매긴 1~10 (논문 poignancy 질문을 시장 뉴스로 옮김), 없으면 5.
       - 관련성: 뜻 벡터 코사인 유사도(제미나이 임베딩). 안 되면 글자 두 개씩 겹침.
       출처: https://github.com/joonspk-research/generative_agents (retrieve.py, scratch.py)
       문턱값 없이 위 k장을 보여 줌(논문도 상위 k개를 꺼냄)."""
    others = [c for c in S.cards() if c.id != card.id and c["층"] in ("뉴스", "사례")]
    if not others:
        return []
    vecs = vectors(others + [card])
    rel = {c.id: (_cos(vecs[card.id], vecs[c.id]) if vecs else _bigram(_text(card), _text(c))) for c in others}
    order = sorted(others, key=lambda c: (c.get("날짜", ""), c.id), reverse=True)
    rec = {c.id: 0.99 ** i for i, c in enumerate(order, 1)}
    imp = {c.id: float(c.get("중요도") or 5) for c in others}

    def norm(d):
        lo, hi = min(d.values()), max(d.values())
        return {k: (0.5 if hi == lo else (v - lo) / (hi - lo)) for k, v in d.items()}
    nrec, nimp, nrel = norm(rec), norm(imp), norm(rel)
    out = [(round(nrec[c.id] + nimp[c.id] + nrel[c.id], 3), round(rel[c.id], 3), c) for c in others]
    out.sort(key=lambda x: -x[0])
    return out[:k]


def drawdown_now(s, lookback=20):
    s = s.dropna()
    peak = s.iloc[-lookback:].max()
    return s.iloc[-1] / peak - 1, s.index[-1].date()


def episodes(s, depth, lookback=20, gap=20, years=10, asof=None):
    """지난 10년(최근 날 제외) 최근 20거래일 최고가 대비 depth(음수) 이상 내려온 첫날들과 그 뒤 성적."""
    s = s.dropna()
    if asof is not None:
        s = s[s.index <= pd.Timestamp(asof)]
    s = s[s.index >= s.index[-1] - pd.DateOffset(years=years)]
    dd = s / s.rolling(lookback, min_periods=1).max() - 1
    hits, last = [], -10**9
    for i, (d, v) in enumerate(dd.items()):
        if v <= depth and i - last > gap and i < len(s) - 1:
            hits.append(i)
            last = i
        elif v <= depth:
            last = i
    rows = []
    for i in hits:
        r = {"날짜": s.index[i].date(), "낙폭": dd.iloc[i]}
        for h in (5, 20, 60):
            r[f"{h}일뒤"] = s.iloc[i + h] / s.iloc[i] - 1 if i + h < len(s) else float("nan")
        r["20일안_더하락"] = s.iloc[i:i + 21].min() / s.iloc[i] - 1
        rows.append(r)
    return pd.DataFrame(rows)


def drawdown_story(px, index="^GSPC", depth=None, asof=None):
    s = px[index].dropna()
    if asof is not None:
        s = s[s.index <= pd.Timestamp(asof)]
    now_dd, d = drawdown_now(s)
    use = depth if depth is not None else min(now_dd, -0.03)   # 지금이 덜 빠졌으면 -3% 사례로 참고
    ep = episodes(s.iloc[:-1], use, asof=None)
    nm = P.names().get(index, index)
    lines = [f"  {nm}: {d} 종가가 최근 20거래일 최고 종가보다 {now_dd:+.1%}" + (" (덜 빠져서 -3% 사례로 참고)" if depth is None and now_dd > -0.03 else "") + ".",
             f"  지난 10년에 20거래일 최고가보다 {use:.1%} 이상 내려온 경우: {len(ep)}번"]
    if len(ep):
        for h in (5, 20, 60):
            col = ep[f"{h}일뒤"].dropna()
            if len(col):
                lines.append(f"    그 뒤 {h}거래일: 중앙값 {col.median():+.1%}, 오른 경우 {int((col > 0).sum())}번 / {len(col)}번")
        lines.append(f"    그 사이 20거래일 안에 더 떨어진 폭 중앙값 {ep['20일안_더하락'].median():+.1%}")
        f60 = lambda v: "아직" if v != v else f"{v:+.1%}"
        lines.append("    최근 다섯 번: " + ", ".join(f"{r['날짜']}({r['낙폭']:+.1%} → 60일 뒤 {f60(r['60일뒤'])})"
                                                for _, r in ep.tail(5).iterrows()))
    return "\n".join(lines), ep
