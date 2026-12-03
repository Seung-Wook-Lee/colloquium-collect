"""근거 찾기 · 확률 예측 · 채점 — 연구 그대로 옮긴 부분 모음 (대표님 12/3 10:45 "지금 나온 이론들을 대부분 다 활용").

1) 근거 찾기 = Halawi 외(2024, NeurIPS) 'Approaching Human-Level Forecasting with Language Models'
   공개 코드: https://github.com/dannyallover/llm_forecasting (ranking.py, ensemble.py)
   단계: 검색어 만들기 → 기사 모으기 → 관련도 1~6 매기기 → 4 이상만 남김(relevance_rating_threshold=4) → 요약 → 여러 번 추론 → 합치기
   이 방: 검색·관련도·요약·추론은 이 방의 클로드가 하고(근거.json), 거르기·합치기·저장은 이 코드가 함.
   합치기 = calculate_normalized_weighted_trimmed_mean 그대로(중앙값에서 가장 먼 예측의 무게를 반으로, 나머지에 나눔).
2) 채점 = Brier(1950) 점수 (확률 − 실제 0/1)², 낮을수록 좋음. 비교 기준 = 기본 확률(지금까지 '오름'이 나온 비율)만 쓴 예측
   — Good Judgment Project(Mellers 외 2014, Psychological Science)와 Halawi 2024가 쓰는 방식.
   실제 = 20거래일 비정상 누적 수익(MacKinlay 1997, verify.py) > 0 이면 1.
3) 바깥 시각(기본 확률) = Tetlock·Gardner(2015) 'Superforecasting': 같은 종류 사건의 과거 결과부터 봄.
4) 닮음 기록 = TwinVoice(2025, arXiv 2510.25536)의 '의견 일관성' 칸을 코드로 셀 수 있는 부분만: 방향 같음, 종목 겹침(자카드).
"""
import json
import re

import numpy as np

import memory as M
import store as S
import verify as V

RELEVANCE_MIN = 4          # ranking.py relevance_rating_threshold=4 (1~6 척도)
EVID_LAYER = {"분기": "중간", "연간": "깊은", "배경": "얕은"}   # FinMem: 10-Q→mid, 10-K→long, 뉴스→short


def trimmed_mean(predictions):
    """ensemble.py calculate_normalized_weighted_trimmed_mean 그대로."""
    predictions = np.asarray(predictions, dtype=float)
    if len(predictions) == 1:
        return float(predictions[0])
    median_prediction = np.median(predictions)
    distances = np.abs(predictions - median_prediction)
    max_distance = np.max(distances)
    weights = np.ones(len(predictions))
    weights[distances == max_distance] *= 0.5
    saved_weight = (1.0 - 0.5) / (len(predictions) - 1)
    weights[distances != max_distance] += saved_weight
    return float(np.average(predictions, weights=weights))


# ---------------- 1. 근거 카드 ----------------
def add_evidence(cid, items):
    """근거.json: [{"제목","출처","날짜","주소","관련도"(1~6),"요약","종류"(분기·연간·배경)}] → 4 이상만 근거 카드로, 층 기억에 넣음."""
    kept, dropped = [], []
    seen = {e.get("주소") for e in S.cards("근거")}
    for it in items:
        try:
            r = int(it.get("관련도", 0))
        except (TypeError, ValueError):
            r = 0
        if r < RELEVANCE_MIN or (it.get("주소") and it["주소"] in seen):
            dropped.append(f"{it.get('제목', '')[:40]}(관련도 {r})")
            continue
        n = 1 + max([int(c.id.split("-")[-1]) for c in S.cards("근거") if c.id.startswith(f"근거-{cid}-")] or [0])
        eid = f"근거-{cid}-{n:02d}"
        kind = it.get("종류", "배경")
        E = S.Card({"번호": eid, "층": "근거", "상태": "근거", "날짜": it.get("날짜", ""), "제목": it.get("제목", "")[:80],
                    "출처": it.get("출처", ""), "주소": it.get("주소", ""), "관련도": r, "근거종류": kind, "만든때": S.now()},
                   body=f"[요약]\n{it.get('요약', '').strip()}\n")
        E.save()
        S.link(cid, eid, "근거", f"관련도 {r}/6")
        M.add(E, EVID_LAYER.get(kind, "얕은"))
        seen.add(it.get("주소"))
        kept.append(f"{eid} {E['제목']} (관련도 {r}, {kind} → {EVID_LAYER.get(kind, '얕은')} 층)")
    return kept, dropped


# ---------------- 2. 확률 · Brier ----------------
def set_probability(c, js):
    """결론.json의 '예측들'(여러 번 추론한 오름 확률 0~1) → 합친 확률. '확률'을 직접 주면 그대로."""
    preds = [float(x) for x in (js.get("예측들") or []) if x not in (None, "")]
    if js.get("확률") not in (None, ""):
        c["확률"] = round(float(js["확률"]), 3)
        c["확률근거"] = "결론에서 직접"
    elif preds:
        c["확률"] = round(trimmed_mean(preds), 3)
        c["확률근거"] = f"예측 {len(preds)}개 가중 절사 평균(Halawi 2024): " + ", ".join(f"{p:.2f}" for p in preds)


def outcomes(px):
    """채점 끝난 카드: (카드, 확률, 실제 0/1). 실제 = 관련 종목 20거래일 비정상 누적 수익 중앙값 > 0."""
    rows = []
    for c in S.cards("뉴스") + S.cards("사례"):
        df = V.card(px, c)
        if df.empty:
            continue
        d = df[(df["거래일"] == 20) & (df["상태"] == "끝")]
        if d.empty:
            continue
        rows.append((c, c.get("확률"), 1.0 if d["초과수익"].median() > 0 else 0.0))
    return rows


def brier_report(px):
    rows = outcomes(px)
    import criteria as C
    if not rows and not C.scored():
        return "Brier 점수: 아직 채점이 끝난 카드·검증 기준이 없습니다."
    ys = [y for _, _, y in rows]
    out = []
    import criteria as C
    with_p = [(float(p), y) for _, p, y in rows if p not in (None, "")] + C.scored()
    ys = ys + [y for _, y in C.scored()]
    if with_p:
        base = float(np.mean(ys))   # 기본 확률 = 지금까지 맞음(오름) 비율
        b = np.mean([(p - y) ** 2 for p, y in with_p])
        b0 = np.mean([(base - y) ** 2 for _, y in with_p])
        out.append(f"Brier 점수(낮을수록 좋음): 손기자님 {b:.3f} / 기본 확률만({base:.0%}) {b0:.3f} · {len(with_p)}건")
    ins = {}
    for c, _, y in rows:   # 인사이트별 채점: 결론에서 '쓴 인사이트'로 적힌 것
        for iid in [x.strip() for x in (c.get("쓴인사이트") or "").split(",") if x.strip()]:
            try:
                L = S.get(iid)
            except KeyError:
                continue
            if L.get("확률") in (None, ""):
                continue
            ins.setdefault(iid, []).append((float(L["확률"]) - y) ** 2)
    for iid, bs in ins.items():
        out.append(f"  {iid}: Brier {np.mean(bs):.3f} ({len(bs)}건)")
    return "\n".join(out) or "Brier 점수: 확률이 적힌 카드가 아직 없습니다."


# ---------------- 3. 바깥 시각(기본 확률) ----------------
def base_rate(kind):
    cs = [c for c in S.cards("사례") if kind and kind in S.kinds(c) and c.get("결과")]
    if not cs:
        return f"  '{kind or '(사건 종류 미정)'}' 사건의 지난 사례: 아직 없음"
    hits = [tuple(map(int, m)) for c in cs for m in re.findall(r"(\d+)개 맞음 / (\d+)개", c.get("결과", ""))]
    h, t = sum(a for a, _ in hits), sum(b for _, b in hits)
    up = sum(1 for c in cs if c.get("방향") == "오름")
    return f"  '{kind}' 사건의 지난 사례 {len(cs)}장: 맞음 {h}/{t}개, 그때 '오름' 판단 {up}장"


# ---------------- 4. 닮음 기록 ----------------
def similarity(c, first):
    """1차 예상(클로드, 대표님 의견 보기 전) vs 최종 판단: 방향 같음 여부, 종목 겹침(자카드)."""
    if not first:
        return None
    a = {t.strip() for t in str(first.get("관련", "")).split(",") if t.strip()}
    b = {t.strip() for t in c.get("관련", "").split(",") if t.strip()}
    jac = len(a & b) / len(a | b) if a | b else 0.0
    same = "같음" if first.get("방향") == c.get("방향") else "다름"
    return f"방향 {same}, 종목 겹침 {jac:.2f} (1차 {', '.join(sorted(a)) or '-'} {first.get('방향', '-')} → 결론 {c.get('관련')} {c.get('방향')})"


def similarity_report():
    rows = [c.get("닮음") for c in S.cards("뉴스") + S.cards("사례") if c.get("닮음")]
    if not rows:
        return "닮음 기록: 아직 없음"
    same = sum(1 for r in rows if r.startswith("방향 같음"))
    jac = [float(m.group(1)) for r in rows for m in [re.search(r"겹침 ([\d.]+)", r)] if m]
    return f"닮음 기록(TwinVoice 의견 일관성 칸): 방향 같음 {same}/{len(rows)}건, 종목 겹침 평균 {np.mean(jac):.2f}"


# ---------------- 5. 점수판(홈페이지용, 자동화가 매일 씀) ----------------
def scoreboard(px):
    import criteria as C
    rows = outcomes(px)
    with_p = [(float(p), y) for _, p, y in rows if p not in (None, "")] + C.scored()
    sims = [c.get("닮음") for c in S.cards("뉴스") + S.cards("사례") if c.get("닮음")]
    js = {"만든때": S.now(), "채점끝": len(rows), "확률있음": len(with_p),
          "Brier": round(float(np.mean([(p - y) ** 2 for p, y in with_p])), 3) if with_p else None,
          "기본확률": round(float(np.mean([y for _, y in with_p])), 3) if with_p else None,
          "닮음건수": len(sims), "방향같음": sum(1 for r in sims if r.startswith("방향 같음"))}
    if with_p:
        js["기본Brier"] = round(float(np.mean([(js["기본확률"] - y) ** 2 for _, y in with_p])), 3)
    json.dump(js, open(S.path("점수판.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return brier_report(px) + "\n" + similarity_report()


def load_json(fp):
    return json.load(open(fp, encoding="utf-8"))
