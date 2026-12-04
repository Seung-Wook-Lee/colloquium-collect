"""원문 기억 — 대표님 글(기사 의견, asker 질문에 대한 답, 올린 기사 원문)은 AI가 요약·쪼개기·고치기 없이 전문 그대로 저장하고,
회상할 때도 전문 그대로 꺼낸다 (대표님 12/4 "요약말고 원문그대로 기억하게 코딩").

저장: 손기자님/원문기억.jsonl — 한 줄 = {"번호", "때", "누구", "출처", "글"(전문 그대로)}. 같은 글은 한 번만.
찾기용 벡터만 글을 1,500자씩 나눠 만든다(제미나이 임베딩 한 번에 넣을 수 있는 길이 때문). 꺼낼 때는 언제나 전문.
벡터가 안 되면 글자 두 개씩 겹침으로 찾음. 출처: Park 외 2024 "Generative Agent Simulations of 1,000 People"(인터뷰 원문 전체를 기억으로 씀).
"""
import glob
import hashlib
import json
import math
import os
import re

import store as S

CHUNK, STEP = 1500, 1200


def _fp():
    return S.path("원문기억.jsonl")


def _key(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:16]


def all_items():
    fp = _fp()
    if not os.path.exists(fp):
        return []
    return [json.loads(x) for x in open(fp, encoding="utf-8") if x.strip()]


def remember(who, text, src=""):
    """대표님 글 전문을 그대로 남김(앞뒤 빈 줄만 뗌). 이미 있으면 그대로 둠."""
    t = (text or "").strip("\n")
    if not t.strip():
        return None
    k = _key(t)
    if any(it["번호"] == k for it in all_items()):
        return k
    with open(_fp(), "a", encoding="utf-8") as f:
        f.write(json.dumps({"번호": k, "때": S.now(), "누구": who, "출처": src, "글": t}, ensure_ascii=False) + "\n")
    return k


def sync():
    """받는곳의 기사 파일 전문과 대화 파일의 대표님 글 전문을 모두 원문 기억에 넣음."""
    n = 0
    for fp in sorted(glob.glob(S.path("받는곳", "*.txt"))):
        n += remember("대표님(올린 글)", open(fp, encoding="utf-8").read(), os.path.relpath(fp, S.HOME)) is not None
    for fp in sorted(glob.glob(S.path("대화", "*.txt"))):
        if fp.endswith(".asker.txt"):
            continue
        for blk in re.split(r"(?m)^===== ", open(fp, encoding="utf-8").read()):
            head, _, txt = blk.partition("\n")
            who = head.split(" ", 2)[-1] if head.count(" ") >= 2 else ""
            if who.startswith("대표님"):
                n += remember(who, txt, os.path.relpath(fp, S.HOME)) is not None
    return n


def _chunks(t):
    return [t[i:i + CHUNK] for i in range(0, max(1, len(t)), STEP)] or [t]


def _vectors(items):
    import llm
    fp = S.path("원문벡터.json")
    cache = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}
    need = [(it["번호"], i, c) for it in items for i, c in enumerate(_chunks(it["글"])) if f"{it['번호']}:{i}" not in cache]
    for s in range(0, len(need), 50):
        part = need[s:s + 50]
        vs = llm.embed([c for _, _, c in part])
        if vs is None:
            return None
        for (k, i, _), v in zip(part, vs):
            cache[f"{k}:{i}"] = v
    if need:
        json.dump(cache, open(fp, "w", encoding="utf-8"))
    return cache


def _cos(a, b):
    num = sum(x * y for x, y in zip(a, b))
    return num / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) + 1e-12)


def _bigram(a, b):
    g = lambda s: {s[i:i + 2] for i in range(len(s) - 1)}   # noqa: E731
    A, B = g(re.sub(r"\s", "", a)), g(re.sub(r"\s", "", b))
    return len(A & B) / (len(A | B) or 1)


def recall(query, k=3):
    """질문과 가장 가까운 대표님 글 k개를 전문 그대로 돌려줌. 점수 = 그 글 조각들 중 가장 가까운 조각의 코사인 유사도."""
    items = all_items()
    if not items:
        return []
    score = {}
    cache = _vectors(items)
    qv = None
    if cache is not None:
        import llm
        q = llm.embed([query])
        qv = q[0] if q else None
    for it in items:
        if qv is not None:
            score[it["번호"]] = max(_cos(qv, cache[f"{it['번호']}:{i}"]) for i in range(len(_chunks(it["글"]))))
        else:
            score[it["번호"]] = _bigram(query, it["글"])
    return sorted(items, key=lambda it: -score[it["번호"]])[:k]


def show(items):
    return "\n\n".join(f"===== {it['때']} {it['누구']} (출처 {it['출처']})\n{it['글']}" for it in items)
