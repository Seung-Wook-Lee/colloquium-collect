"""손기자님 층 기억 = FinMem(Yu 외, 2024, ICLR LLM Agents 워크숍·AAAI 봄 심포지엄) 공개 코드 그대로.

출처 코드: https://github.com/pipiku915/FinMem-LLM-StockTrading
  puppy/memorydb.py (add_memory·query·update_access_count_with_feed_back·_decay·_clean_up·prepare_jump·step)
  puppy/memory_functions/ (importance_score.py·recency.py·compound_score.py·decay.py·access_counter.py)
  config/tsla_gpt_config.toml (아래 CFG 숫자) · puppy/portfolio.py get_feedback_response (되먹임 ±1)

층 4개(원래 이름 short·mid·long·reflection → 얕은 층·중간 층·깊은 층·되돌아보기 층):
  얕은 층  = 뉴스 카드(원래: 매일 뉴스)
  중간 층  = 분기 근거 카드(원래: 10-Q 분기 보고서)
  깊은 층  = 연간 근거 카드(원래: 10-K 연간 보고서)
  되돌아보기 층 = 대표님이 승인한 인사이트·교훈(원래: 에이전트가 스스로 쓴 되돌아보기. 여기서는 대표님 허락을 받은 것만)
계산(원래 코드 그대로):
  처음 중요도 = 층별 확률로 뽑음(얕은 50·70·90 = 0.5·0.45·0.05, 중간 40·60·80 = 0.05·0.8·0.15, 깊은·되돌아보기 40·60·80 = 0.05·0.15·0.8)
  최근성 처음 1.0, 하루 지날 때마다 δ+=1, 최근성 = exp(−δ/Q), 중요도 ×= 감쇠(Q: 얕은 3·중간 90·깊은 365, 감쇠 0.92·0.967·0.988)
  찾기 점수 = 코사인 유사도 + 최근성 + min(중요도,100)/100, 층마다 위 3개(top_k=3)
  되먹임: 결정 뒤 7거래일 가격 변화 × 방향(오름 +1·내림 −1·관련 0)의 부호 → 그 결정에 쓴 기억의 접근 수 += ±1, 중요도 += 접근 수×5
  층 옮기기: 얕은→중간 중요도 ≥60, 중간→깊은 ≥80, 중간→얕은 <60, 깊은→중간 <80
  정리: 최근성 <0.05 또는 중요도 <5 → 원래 코드는 지움. 여기서는 지우지 않고 '쉼'으로 표시만 하고 찾기에서 뺌(대표님 규칙: 지우기는 허락).
바꾼 것(밝힘): 문장 벡터는 OpenAI ada-002 대신 제미나이 gemini-embedding-001(비용 0원 원칙, 연결된 것이 제미나이뿐).
  처음 중요도 뽑기는 카드 번호로 씨앗을 정해 다시 돌려도 같게(원래는 매번 무작위).
"""
import datetime as dt
import hashlib
import json
import math
import os

import numpy as np

import store as S

CFG = {  # config/tsla_gpt_config.toml 그대로
    "얕은": {"recency_factor": 3.0, "importance_factor": 0.92, "up": 60, "down": None,
             "init": ([50.0, 70.0, 90.0], [0.5, 0.45, 0.05])},
    "중간": {"recency_factor": 90.0, "importance_factor": 0.967, "up": 80, "down": 60,
             "init": ([40.0, 60.0, 80.0], [0.05, 0.8, 0.15])},
    "깊은": {"recency_factor": 365.0, "importance_factor": 0.988, "up": None, "down": 80,
             "init": ([40.0, 60.0, 80.0], [0.05, 0.15, 0.8])},
    "되돌아보기": {"recency_factor": 365.0, "importance_factor": 0.988, "up": None, "down": None,
              "init": ([40.0, 60.0, 80.0], [0.05, 0.15, 0.8])},
}
ORDER = ["얕은", "중간", "깊은"]
TOP_K = 3
LOOKBACK = 7          # look_back_window_size = 7
CLEAN = {"recency_threshold": 0.05, "importance_threshold": 5}
CARD_LAYER = {"뉴스": "얕은", "사례": "얕은", "근거분기": "중간", "근거연간": "깊은", "인사이트": "되돌아보기", "교훈": "되돌아보기"}


def _fp():
    return S.path("기억.json")


def load():
    fp = _fp()
    return json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {"기억": {}, "마지막걸음": ""}


def save(m):
    json.dump(m, open(_fp(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _partial(rec):   # LinearCompoundScore.recency_and_importance_score
    return rec["recency_score"] + min(rec["important_score"], 100) / 100


def add(card, layer=None):
    """add_memory: 카드 한 장을 층에 넣음(이미 있으면 그대로)."""
    m = load()
    if card.id in m["기억"]:
        return m["기억"][card.id]
    if not layer and card.get("층") == "근거":   # forecast.EVID_LAYER: 분기→중간, 연간→깊은, 배경→얕은
        layer = {"분기": "중간", "연간": "깊은"}.get(card.get("근거종류"), "얕은")
    layer = layer or CARD_LAYER.get(card.get("층", "뉴스"), "얕은")
    scores, p = CFG[layer]["init"]
    rng = np.random.default_rng(int(hashlib.md5(card.id.encode()).hexdigest()[:8], 16))
    rec = {"층": layer, "important_score": float(rng.choice(scores, p=p)), "recency_score": 1.0, "delta": 0,
           "access_counter": 0, "date": card.get("날짜", ""), "쉼": False}
    rec["partial"] = _partial(rec)
    m["기억"][card.id] = rec
    save(m)
    return rec


def sync():
    """상자 안 카드 중 아직 기억에 없는 것을 넣음."""
    for lay in ("뉴스", "사례", "근거", "인사이트", "교훈"):
        for c in S.cards(lay):
            if lay == "인사이트" and c.get("상태") != "살아 있음":
                continue
            if lay == "교훈" and c.get("상태") != "승인":
                continue
            add(c)


def _get(i):
    try:
        return S.get(i)
    except KeyError:
        return None


def _cos(a, b):   # faiss IndexFlatIP + normalize_L2 = 코사인
    num = sum(x * y for x, y in zip(a, b))
    return num / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) + 1e-12)


def query(card, top_k=TOP_K):
    """query: 층마다 (1) 유사도 위 k개 (2) 부분 점수 정렬 앞 k개(원래 코드: SortedList 오름차순 앞 k개 그대로)
    → 합친 점수 = 유사도 + 부분 점수, 높은 순 k개, 같은 카드 하나만. 돌려줌: [(층, 점수, 유사도, 카드)]"""
    import recall as R   # 문장 벡터(제미나이) 창구
    sync()
    m = load()
    out = []
    for layer in ORDER + ["되돌아보기"]:
        ids = [i for i, r in m["기억"].items() if r["층"] == layer and not r["쉼"] and i != card.id]
        cs = [c for c in map(_get, ids) if c is not None]
        if not cs:
            continue
        vs = R.vectors(cs + [card])
        if vs is None:
            continue
        k = min(top_k, len(cs))
        sim = {c.id: _cos(vs[card.id], vs[c.id]) for c in cs}
        p1 = sorted(sim, key=sim.get, reverse=True)[:k]
        p2 = sorted((c.id for c in cs), key=lambda i: m["기억"][i]["partial"])[:k]
        cand = [(sim[i] + m["기억"][i]["partial"], i) for i in p1 + p2]
        seen, rank = set(), []
        for sc, i in sorted(cand, reverse=True)[:k]:
            if i not in seen:
                seen.add(i)
                rank.append((layer, sc, sim[i], _get(i)))
        out += rank
    return out


def feedback(ids, fb):
    """update_access_count_with_feed_back + LinearImportanceScoreChange(중요도 += 접근 수×5)"""
    m = load()
    for i in ids:
        r = m["기억"].get(i)
        if r is None:
            continue
        r["access_counter"] += fb
        r["important_score"] = r["important_score"] + r["access_counter"] * 5
        r["partial"] = _partial(r)
    save(m)


def step(today=None):
    """brain.step: 층마다 _decay → _clean_up, 그다음 jump(얕은→중간, 중간→깊은·얕은, 깊은→중간). 하루 한 번."""
    today = today or dt.date.today().isoformat()
    m = load()
    if m.get("마지막걸음") == today:
        return []
    moved = []
    for i, r in m["기억"].items():
        if r["쉼"]:
            continue
        cf = CFG[r["층"]]
        r["delta"] += 1                                             # ExponentialDecay
        r["recency_score"] = float(np.exp(-(r["delta"] / cf["recency_factor"])))
        r["important_score"] = r["important_score"] * cf["importance_factor"]
        r["partial"] = _partial(r)
        if r["recency_score"] < CLEAN["recency_threshold"] or r["important_score"] < CLEAN["importance_threshold"]:
            r["쉼"] = True                                          # 원래는 지움 → 여기서는 쉼 표시만
            moved.append((i, r["층"], "쉼"))
    for i, r in m["기억"].items():                                  # prepare_jump / accept_jump
        if r["쉼"] or r["층"] == "되돌아보기":
            continue
        cf, to = CFG[r["층"]], None
        if cf["up"] is not None and r["important_score"] >= cf["up"]:
            to = ORDER[ORDER.index(r["층"]) + 1]
        elif cf["down"] is not None and r["important_score"] < cf["down"]:
            to = ORDER[ORDER.index(r["층"]) - 1]
        if to:
            moved.append((i, r["층"], to))
            r["층"] = to                                            # 옮겨도 점수는 그대로 가져감(원래 코드와 같음)
    m["마지막걸음"] = today
    save(m)
    return moved


def feedback_due(px, asof=None):
    """portfolio.get_feedback_response: 결정(손기자님 판단 방향) 뒤 7거래일 가격 변화 × 방향의 부호 → 회상한 기억에 ±1. 카드마다 한 번."""
    import pandas as pd
    asof = pd.Timestamp(asof) if asof else px.index[-1]
    done = []
    for c in S.cards("뉴스") + S.cards("사례"):
        if c.get("되먹임") or not c.get("회상카드"):
            continue
        d = {"오름": 1, "내림": -1}.get(c.get("방향"), 0)
        base = pd.Timestamp(c.get("기준일") or c.get("날짜"))
        ticks = [t.strip() for t in c.get("관련", "").split(",") if t.strip() in px]
        if not ticks:
            continue
        s = px[ticks].loc[px.index >= base].dropna(how="all")
        if len(s.loc[:asof]) <= LOOKBACK:
            continue
        chg = (s.iloc[LOOKBACK] - s.iloc[0]).sum() * d
        fb = 1 if chg > 0 else (-1 if chg < 0 else 0)
        if fb:
            feedback([i.strip() for i in c["회상카드"].split(",")], fb)
        c["되먹임"] = f"{fb:+d} ({s.index[LOOKBACK].date()} 기준, 7거래일)"
        c.save()
        done.append((c.id, fb))
    return done


def table():
    m = load()
    rows = [f"{i}\t{r['층']}\t중요도 {r['important_score']:.1f}\t최근성 {r['recency_score']:.3f}\t접근 {r['access_counter']}"
            + ("\t쉼" if r["쉼"] else "") for i, r in sorted(m["기억"].items())]
    return "\n".join(rows) or "(기억 없음)"
