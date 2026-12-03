"""검증 기준 — 기사와 논박을 나중에 누가 봐도 맞음·틀림이 갈리게 판정하는 기준(대표님 12/3 14:32 순서 2단계).

표준: 예측 대회의 '판정 기준(resolution criteria)' — Good Judgment Project(Mellers 외 2014), Tetlock·Gardner(2015)의
'명확성 시험(clarity test)': 기한·대상·맞음 조건이 분명해야 채점할 수 있음. 확률이 붙은 기준은 Brier(1950)로 채점.
순서: 클로드가 기준.json 제안 → 대표님이 손봐서 OK(승인) → 마감일이 되면 매일 자동화가 채점.

기준 종류
  가격     : 기준일 뒤 마감일까지 종가가 한 번이라도 값 이상(>=)·이하(<=)에 닿으면 그날 바로 맞음, 못 닿고 마감되면 틀림.
  초과수익 : 기준일 뒤 N거래일 비정상 누적 수익(MacKinlay 1997, verify.py)이 방향대로인가. 코드가 채점.
  사건     : 숫자로 못 재는 것(발표·순위 등). 마감일에 코드가 알리고 대표님이 맞음·틀림을 정함(son.py 판정).
기준.json 예:
  [{"기준": "NVDA 1년 뒤 250달러 이상", "종류": "가격", "종목": "NVDA", "비교": ">=", "값": 250, "마감": "2027-12-03", "확률": 0.6},
   {"기준": "20거래일 안 S&P500보다 더 오름", "종류": "초과수익", "종목": "NVDA", "방향": "오름", "기간": 20, "확률": 0.5},
   {"기준": "엔비디아 시가총액 세계 1위 탈환", "종류": "사건", "마감": "2027-06-03", "확률": 0.5}]
상자: 검증기준.csv (한 줄 = 기준 하나, 지우지 않음. 버린 것은 상태 '버림')
"""
import csv
import os

import pandas as pd

import prices as P
import store as S

COLS = ["번호", "카드", "기준", "종류", "종목", "비교", "값", "방향", "기간", "마감", "확률", "인사이트", "상태", "결과", "실제", "채점일", "만든때"]


def _fp():
    return S.path("검증기준.csv")


def load():
    if not os.path.exists(_fp()):
        return []
    return list(csv.DictReader(open(_fp(), encoding="utf-8-sig")))


def save(rows):
    with open(_fp(), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in COLS} for r in rows)


def of(cid):
    return [r for r in load() if r["카드"] == cid]


def _line(r):
    pr = f" · 확률 {float(r['확률']):.0%}" if r.get("확률") not in (None, "") else ""
    due = r.get("마감") or (f"기준일 뒤 {r['기간']}거래일" if r.get("기간") else "")
    res = f" → {r['결과']}" + (f" ({r['실제']})" if r.get("실제") else "") if r.get("결과") else ""
    return f"  {r['번호']} [{r['상태']}] {r['기준']} ({r['종류']}, {due}{pr}){res}"


def table(cid):
    return "\n".join(_line(r) for r in of(cid) if r["상태"] != "버림")


def propose(cid, items):
    """클로드 제안 → 상태 '제안'. 같은 카드의 아직 승인 안 된 제안은 '버림'으로 바꾸고 새로 씀(고친 안)."""
    rows = load()
    for r in rows:
        if r["카드"] == cid and r["상태"] == "제안":
            r["상태"] = "버림"
    n = len([r for r in rows if r["카드"] == cid])
    c = S.get(cid)
    cols = list(P.names().keys())
    for it in items:
        n += 1
        t = it.get("종목", "")
        rows.append({"번호": f"기준-{cid}-{n:02d}", "카드": cid, "기준": it.get("기준", ""), "종류": it.get("종류", "사건"),
                     "종목": (P.resolve(t, cols) or t) if t else "", "비교": it.get("비교", ""), "값": it.get("값", ""),
                     "방향": it.get("방향", c.get("방향", "")), "기간": it.get("기간", ""), "마감": it.get("마감", ""),
                     "확률": it.get("확률", ""), "인사이트": ", ".join(it["인사이트"]) if isinstance(it.get("인사이트"), list) else it.get("인사이트", ""),
                     "상태": "제안", "만든때": S.now()})
    save(rows)
    return "[검증 기준 제안] 손보실 곳을 말씀해 주시거나 OK 해 주시면 승인합니다.\n" + table(cid)


def approve(cid):
    rows = load()
    k = 0
    for r in rows:
        if r["카드"] == cid and r["상태"] == "제안":
            r["상태"] = "승인"
            k += 1
    save(rows)
    _to_card(cid)
    return f"손기자님: {cid} 검증 기준 {k}개를 승인했습니다. 마감일이 되면 매일 자동화가 채점합니다.\n" + table(cid)


def judge(no, text):
    """사건형: 대표님 판정 '맞음'·'틀림'."""
    rows = load()
    for r in rows:
        if r["번호"] == no:
            r["결과"] = "틀림" if ("틀" in text or "아니" in text or "않" in text) else "맞음"
            r["실제"] = f"대표님 판정: {text.strip()}"
            r["상태"] = "채점끝"
            r["채점일"] = S.now()[:10]
            save(rows)
            _to_card(r["카드"])
            learn(r)
            return f"손기자님: {no}을 '{r['결과']}'으로 적었습니다."
    return f"손기자님: {no} 기준이 없습니다."


def _to_card(cid):
    try:
        c = S.get(cid)
    except KeyError:
        return
    c.set_section("검증 기준", table(cid) or "  (없음)")
    c.save()


def _close(s, day):
    s = s.dropna()
    s = s[s.index <= pd.Timestamp(day)]
    return (float(s.iloc[-1]), s.index[-1]) if len(s) else (None, None)


def grade(px, asof=None):
    """매일: 마감이 된 승인 기준을 채점. 돌려줌: 알릴 글 목록."""
    import verify as V
    asof = pd.Timestamp(asof or px.index.max())
    rows, out, touched = load(), [], set()
    for r in rows:
        if r["상태"] not in ("승인", "판정대기"):
            continue
        kind = r["종류"]
        if kind == "초과수익":
            c = S.get(r["카드"])
            n = int(float(r.get("기간") or 20))
            df = V.event(px[px.index <= asof], r["종목"], c.get("날짜"), r.get("방향") or "오름", windows=[n],
                         base_date=c.get("기준일") or None)
            if df.empty or df.iloc[0]["상태"] != "끝":
                continue
            ok = bool(df.iloc[0]["맞음"])
            r["실제"] = f"비정상 누적 수익 {df.iloc[0]['초과수익']:+.1%}"
        elif kind == "가격":   # 마감일까지 한 번이라도 종가가 닿으면 그날 바로 맞음, 마감일까지 못 닿으면 틀림
            if not r.get("마감") or r["종목"] not in px:
                continue
            c = S.get(r["카드"])
            start = pd.Timestamp(c.get("기준일") or c.get("날짜") or r["만든때"][:10])
            end = min(pd.Timestamp(r["마감"]), asof)
            s = px[r["종목"]].dropna()
            s = s[(s.index > start) & (s.index <= end)]
            want = float(r["값"])
            hit = s[s >= want] if r.get("비교", ">=") in (">=", ">") else s[s <= want]
            if len(hit):
                ok = True
                r["실제"] = f"{hit.index[0].date()} 종가 {hit.iloc[0]:,.2f}에 처음 닿음(마감 {r['마감']} 전)"
            elif pd.Timestamp(r["마감"]) <= asof:
                ok = False
                v, d = _close(px[r["종목"]], r["마감"])
                r["실제"] = f"마감일까지 못 닿음({pd.Timestamp(d).date()} 종가 {v:,.2f})" if v is not None else "마감일까지 못 닿음"
            else:
                continue
        else:   # 사건
            if r["상태"] == "승인" and r.get("마감") and pd.Timestamp(r["마감"]) <= asof:
                r["상태"] = "판정대기"
                touched.add(r["카드"])
                out.append(f"손기자님: {r['번호']} '{r['기준']}' 마감일이 됐습니다. 맞음·틀림을 판정해 주시겠습니까?")
            continue
        r["결과"], r["상태"], r["채점일"] = ("맞음" if ok else "틀림"), "채점끝", str(asof.date())
        touched.add(r["카드"])
        out.append(f"손기자님: {r['번호']} '{r['기준']}' → {r['결과']} ({r['실제']})")
        save(rows)
        out += learn(r)
    save(rows)
    for cid in touched:
        _to_card(cid)
    return out


def learn(r):
    """채점 결과로 배우기(연구 그대로, 반영은 모두 대표님 승인 뒤)
      FinMem  : 그 카드와 그때 떠올린 기억의 중요도 맞음 +1 / 틀림 −1 (memory.feedback)
      ExpeL   : 이 주장에 쓰인 인사이트에 맞음 → 찬성(AGREE +1), 틀림 → 빼기(REMOVE −1) 제안
      Reflexion: 틀림 → 복기 질문을 대화에 남기고 카드 상태 '복기대기'. 대표님 답은 카드 [복기]로, 다음 1차 글에 떠오름."""
    import insights as X
    import interview as I
    import memory as M
    out = []
    try:
        c = S.get(r["카드"])
    except KeyError:
        return out
    good = r["결과"] == "맞음"
    M.feedback([c.id] + [x.strip() for x in (c.get("회상카드") or "").split(",") if x.strip()], 1 if good else -1)
    ins = [x.strip() for x in (r.get("인사이트") or c.get("쓴인사이트") or "").split(",") if x.strip()]
    ops = [{"연산": "AGREE" if good else "REMOVE", "번호": i, "글": f"{r['번호']} {r['결과']}: {r['기준']}"} for i in ins]
    if ops:
        out.append(X.propose(c.id, ops))
    if not good:
        q = (f"손기자님: {r['번호']} '{r['기준']}'이(가) 틀렸습니다({r['실제']}).\n"
             f"[복기] 그때 이유는 '{c.get('이유', '')}'였습니다. 무엇이 달랐는지, 다음에 비슷한 일이 오면 어떻게 볼지 말씀해 주시겠습니까?")
        I.log(c.id, "손기자님", q)
        c = S.get(c.id)
        c["상태"] = "복기대기"
        c.save()
        out.append(q)
    return out


def scored():
    """Brier 재료: 확률이 있고 채점이 끝난 기준 [(확률, 0/1)]."""
    return [(float(r["확률"]), 1.0 if r["결과"] == "맞음" else 0.0) for r in load()
            if r["상태"] == "채점끝" and r.get("확률") not in (None, "")]


def merge(remote_text):
    """이 방: 자동화가 채점한 줄은 자동화 것으로, 이 방에서 새로 만든·바꾼 줄은 그대로."""
    import io
    remote = {r["번호"]: r for r in csv.DictReader(io.StringIO(remote_text.lstrip("﻿")))}
    rows = load()
    mine = {r["번호"] for r in rows}
    for r in rows:
        x = remote.get(r["번호"])
        if x and x.get("상태") in ("채점끝", "판정대기") and r["상태"] in ("승인", "판정대기"):
            r.update(x)
    rows += [x for k, x in remote.items() if k not in mine]
    save(rows)
    for cid in {r["카드"] for r in rows}:
        _to_card(cid)
