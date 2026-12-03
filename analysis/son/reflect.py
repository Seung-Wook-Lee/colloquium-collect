"""되돌아보기 (FinMem 2024의 층별 되돌아보기를 옮김) + 채점 + 복기.

 매일: 기간이 찬 예상을 채점 → [결과] 적기 → 20거래일이 차면 사례 카드로 올림 → 틀린 종목이 있으면 복기 질문
 매주(금): 그 주에 채점된 것, 사건 종류별 '몇 개 맞음 / 몇 개'
 매월: 같은 사건 종류 사례가 3장 이상이면 교훈 카드 후보(근거 카드 번호 + 숫자는 코드 계산, 문장 초안만 제미나이) → 대표님 승인해야 깊은 층
 되돌아보기 기억은 '틀린 생각이 굳어지는 위험'이 있음(2026 기억 연구 정리) → 교훈은 근거 카드 번호와 숫자를 반드시 달고, 승인 없이는 회상에 안 씀.
"""
import datetime as dt

import pandas as pd

import interview as I
import llm
import prices as P
import store as S
import verify as V

MIN_CASES = 3   # 교훈 후보를 만들 최소 사례 수(초안, 대표님 허락 필요)


def daily(px, asof=None):
    out = []
    for c in S.cards("뉴스") + S.cards("사례"):
        if c.get("상태") not in ("검증대기", "사례", "복기대기"):
            continue
        df = V.card(px if asof is None else px[px.index <= pd.Timestamp(asof)], c)
        if df.empty:
            continue
        tg = V.targets(px, c) if c.get("가격목표") else ""
        c.set_section("결과", V.fmt(df) + (f"\n  [가격 목표]\n{tg}" if tg else ""))
        if c.get("손기자님관련"):   # 손기자님 자기 예상도 같은 코드로 따로 채점
            dfa = V.card(px if asof is None else px[px.index <= pd.Timestamp(asof)], c, who="손기자님")
            if len(dfa):
                c.set_section("손기자님 예상 결과", V.fmt(dfa))
                va = V.verdict(dfa)
                if va:
                    c["손기자님결과"] = va
        v = V.verdict(df)
        if v:
            c["결과"] = v
            if c["층"] == "뉴스":
                c["층"] = "사례"
                wrong = df[(df["거래일"] == 20) & (df["상태"] == "끝") & (~df["맞음"].astype(bool))]
                if len(wrong):
                    c["상태"] = "복기대기"
                    q = review_questions(c, wrong)
                    I._log(c.id, "손기자님", q)
                    out.append(q)
                else:
                    c["상태"] = "사례"
                    out.append(f"손기자님: {c.id} '{c.get('제목')}' 20거래일 채점 — {v}. 사례 카드로 올렸습니다.")
        c.save()
    S.rebuild_entries()
    return out


def review_questions(c, wrong):
    names = P.names()
    w = "; ".join(f"{names.get(r['종목'], r['종목'])} 비정상 누적 수익 {r['초과수익']:+.1%}(t {r['t']:+.2f})" for _, r in wrong.iterrows())
    return (f"손기자님: {c.id} '{c.get('제목')}' 20거래일 채점에서 예상(방향: {c.get('방향')})과 다른 결과가 나왔습니다. {w}.\n"
            f"대표님 이유는 '{c.get('대표님이유', '')}'였습니다.\n"
            f"[복기] 왜 달랐는지 말씀해 주실 수 있겠습니까? 보기는 초안이니 말로 답해 주셔도 됩니다.\n"
            f"  1) 시장 전체가 크게 움직여 이 뉴스가 묻힘\n  2) 이미 가격에 반영돼 있었음\n  3) 관련 기업을 다르게 봐야 했음\n"
            f"  4) 기간이 달랐음(더 길게 봐야 함)\n  5) 뒤에 다른 사건이 덮음\n  6) 기타\n"
            f"그리고 다음에 비슷한 뉴스가 오면 손기자님이 어떻게 말하면 좋을지 알려 주실 수 있겠습니까?")


def review(cid, text):
    c = S.get(cid)
    c.set_section("복기", f"{S.now()} 대표님: {text.strip()}")
    c["상태"] = "사례"
    c.save()
    I._log(cid, "대표님", text)
    msg = f"손기자님: {cid}번 카드에 복기를 적었습니다. 비슷한 뉴스가 오면 이 복기를 함께 말씀드리겠습니다."
    I._log(cid, "손기자님", msg)
    return msg


def weekly(asof=None):
    asof = pd.Timestamp(asof or dt.date.today())
    rows = []
    for c in S.cards("사례"):
        for k in S.kinds(c) or ["(종류 없음)"]:
            rows.append({"종류": k, "카드": c.id, "결과": c.get("결과", ""), "날짜": c.get("날짜", "")})
    if not rows:
        return "손기자님 주간 정리: 아직 채점이 끝난 사례가 없습니다."
    score = lambda col: [tuple(map(int, m)) for c in S.cards("사례")
                         for m in __import__("re").findall(r"(\d+)개 맞음 / (\d+)개", c.get(col, ""))]
    me, ai = score("결과"), score("손기자님결과")
    d = pd.DataFrame(rows)
    lines = [f"손기자님 주간 정리 ({asof.date()})",
             f"  성적표(20거래일): 대표님 예상 {sum(a for a, _ in me)}개 맞음 / {sum(b for _, b in me)}개, "
             f"손기자님 자기 예상 {sum(a for a, _ in ai)}개 맞음 / {sum(b for _, b in ai)}개"]
    for k, g in d.groupby("종류"):
        hit = g["결과"].str.extract(r"(\d+)개 맞음 / (\d+)개").dropna().astype(int)
        lines.append(f"  {k}: 사례 {len(g)}장, 종목 기준 {hit[0].sum()}개 맞음 / {hit[1].sum()}개")
    _save("주간", asof, "\n".join(lines))
    return "\n".join(lines)


def monthly(px, asof=None):
    asof = pd.Timestamp(asof or dt.date.today())
    out = []
    by = {}
    for c in S.cards("사례"):
        for k in S.kinds(c):
            by.setdefault(k, []).append(c)
    have = {c.get("사건종류") for c in S.cards("교훈")}
    for k, cs in by.items():
        if len(cs) < MIN_CASES or k in have:
            continue
        stats, evid = [], []
        for c in cs:
            df = V.card(px, c)
            d = df[(df["상태"] == "끝")] if len(df) else df
            for h in (5, 20, 60):
                x = d[d["거래일"] == h]["초과수익"] if len(d) else []
                if len(x):
                    stats.append({"카드": c.id, "방향": c.get("방향", "관련"), "거래일": h, "초과": float(pd.Series(x).median())})
            evid.append(f"{c.id} {c.get('날짜')} {c.get('제목')} / 결과 {c.get('결과', '')} / 복기 {c.section('복기')[:80]}")
        st = pd.DataFrame(stats)
        # 방향(오름·내림 예상)이 다른 카드를 섞으면 숫자가 서로 지워지므로 방향별로 따로 셈
        num = " / ".join(f"[{dr} 예상 카드] " + "; ".join(f"{h}거래일 비정상 누적 수익 중앙값 {g['초과'].median():+.1%}({len(g)}장)"
                                                    for h, g in sd.groupby("거래일"))
                         for dr, sd in st.groupby("방향")) if len(st) else ""
        js = llm.ask_json(f"사건 종류 '{k}' 사례들과 코드가 계산한 숫자다. 다음에 비슷한 뉴스가 오면 쓸 교훈 한 문장 초안을 만들어라. 평서문 '~다'로 끝낼 것, 질문 금지. 대표님 복기가 있으면 그 말을 살릴 것. "
                          f"숫자는 주어진 것만. JSON {{\"교훈\": \"...\"}}\n숫자: {num}\n사례:\n" + "\n".join(evid), system=I.PERSONA) or {}
        lid = S.next_lesson_id()
        L = S.Card({"번호": lid, "층": "교훈", "상태": "후보(대표님 승인 전)", "날짜": str(asof.date()),
                    "제목": f"{k} 교훈 후보", "사건종류": k, "만든때": S.now()})
        L.set_section("교훈 초안", js.get("교훈", "(제미나이가 답하지 않음 — 대표님이 직접 적어 주셔야 함)"))
        L.set_section("숫자(코드 계산)", num or "없음")
        L.set_section("근거 카드", "\n".join(evid))
        L.save()
        for c in cs:
            S.link(lid, c.id, "근거", "교훈 후보의 근거 사례")
        out.append(f"손기자님: '{k}' 사례가 {len(cs)}장 모여 교훈 후보({lid})를 만들었습니다.\n  초안: {L.section('교훈 초안')}\n"
                   f"  숫자: {num}\n  이 교훈을 깊은 층에 올려도 되겠습니까?")
    S.rebuild_entries()
    _save("월간", asof, "\n\n".join(out) or "교훈 후보 없음")
    return out


def approve(lid, text=""):
    L = S.get(lid)
    L["상태"] = "승인"
    if text:
        L.set_section("대표님 고침", text)
    L.save()
    import memory as M
    M.add(L, "되돌아보기")
    return f"손기자님: 교훈 후보({lid})를 되돌아보기 층(승인된 교훈)에 올렸습니다. 이제 '{L.get('사건종류')}' 뉴스가 오면 이 교훈과 근거 카드를 함께 말씀드리겠습니다."


def insight(cid, text):
    """손기자님 인사이트 후보 → 대표님 '1 승인, 2 버림' → 승인한 것만 인사이트 카드(되돌아보기 층). 버린 것은 지우지 않고 '버림'으로 적어 둠."""
    import re
    import memory as M
    c = S.get(cid)
    cands = dict((int(m.group(1)), m.group(2).strip()) for m in re.finditer(r"인사이트 후보 (\d+): (.+)", c.section("인사이트 후보") or ""))
    if not cands:
        return f"손기자님: {cid}번 카드에 인사이트 후보가 없습니다."
    said, log = [], []
    for n, body in cands.items():
        m = re.search(rf"{n}\s*[).번]?\s*(승인|버림|고침\s*[:：]?\s*(.+?)(?=,\s*\d|$))", text)
        if not m:
            continue
        if m.group(1) == "버림":
            log.append(f"인사이트 후보 {n}: 버림 ({S.now()})")
            said.append(f"{n}번은 쓰지 않겠습니다.")
            continue
        final = m.group(2).strip() if m.group(2) else body
        ids = [int(x.id.split("-")[1]) for x in S.cards("인사이트")]
        iid = f"인사이트-{1 + max(ids or [0]):03d}"
        L = S.Card({"번호": iid, "층": "인사이트", "상태": "승인", "날짜": c.get("날짜", ""), "제목": final[:40], "사건종류": c.get("사건종류", ""),
                    "관련": c.get("관련", ""), "만든때": S.now()}, body=f"[인사이트]\n{final}\n\n[처음 후보(손기자님)]\n{body}\n")
        L.save()
        S.link(iid, cid, "근거", "대표님과 주고받은 뒤 승인")
        M.add(L, "되돌아보기")
        log.append(f"인사이트 후보 {n}: 승인 → {iid} ({S.now()})")
        said.append(f"{n}번을 {iid}로 되돌아보기 층에 저장했습니다.")
    if log:
        c.set_section("인사이트 결정", "\n".join(filter(None, [c.section("인사이트 결정"), *log])))
        c.save()
    return "손기자님: " + (" ".join(said) or "승인·버림을 읽지 못했습니다. '1 승인, 2 버림'처럼 적어 주실 수 있겠습니까?")


def _save(kind, asof, text):
    S.ensure()
    with open(S.path("되돌아보기", f"{asof:%Y%m%d}_{kind}.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
