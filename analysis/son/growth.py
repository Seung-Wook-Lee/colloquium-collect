"""성장 일지 — 손기자님이 날마다 무엇을 배웠고 어떻게 달라졌는지(대표님 12/3 16:05 "페르소나 발전을 매일 볼 수 있어야").

코드가 상자를 날마다 사진 찍듯 세어(스냅샷) 어제 사진과 비교합니다. AI가 쓰지 않습니다.
 - 배운 것: 새 기사 카드(올린 이유·토의 원문), 새 근거 카드, 새로 승인된 인사이트·교훈, 헌장 변경, asker 질문.
 - 달라진 것: 인사이트 점수 변화(ExpeL), 검증 기준 채점 결과(맞음·틀림), 복기, 기억 층 이동(FinMem), 점수판(Brier·닮음).
저장: 성장/스냅샷_YYYYMMDD.json(그날 사진), 성장/일지.json(날마다 한 줄씩 쌓임, 홈페이지 News Room이 읽음), 성장/일지_YYYYMMDD.txt.
"""
import datetime as dt
import glob
import json
import os
import re

import store as S

KST = dt.timezone(dt.timedelta(hours=9))


def _today():
    return dt.datetime.now(KST).strftime("%Y%m%d")


def _dir():
    d = S.path("성장")
    os.makedirs(d, exist_ok=True)
    return d


def _j(fp, default):
    try:
        return json.load(open(fp, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def snapshot():
    snap = {"카드": {}, "근거": [], "인사이트": {}, "교훈": {}, "헌장": "", "기준": {}, "기억": {}, "asker": [], "점수판": {}, "복기": {}}
    for lay in ("뉴스", "사례"):
        for c in S.cards(lay):
            snap["카드"][c.id] = {"제목": c.get("제목", ""), "층": lay, "분야": c.get("분야", ""), "결과": c.section("결과")[:300]}
            r = c.section("복기")
            if r:
                snap["복기"][c.id] = r[:300]
    snap["근거"] = sorted(c.id for c in S.cards("근거"))
    for c in S.cards("인사이트"):
        snap["인사이트"][c.id] = {"글": c.section("인사이트"), "점수": int(c.get("점수", 0) or 0), "상태": c.get("상태", "")}
    for c in S.cards("교훈"):
        snap["교훈"][c.id] = {"글": c.section("교훈") or c.get("제목", ""), "상태": c.get("상태", "")}
    hp = S.path("헌장.txt")
    snap["헌장"] = open(hp, encoding="utf-8").read().strip() if os.path.exists(hp) else ""
    try:
        import criteria as C
        for r in C.load():
            snap["기준"][r["번호"]] = {"기준": r.get("기준", ""), "상태": r.get("상태", ""), "결과": r.get("결과", ""), "카드": r.get("카드", "")}
    except Exception:  # noqa: BLE001
        pass
    for k, v in _j(S.path("기억.json"), {}).get("기억", {}).items():
        snap["기억"][k] = {"층": v.get("층", ""), "쉼": bool(v.get("쉼"))}
    snap["asker"] = sorted(os.path.basename(f).split(".")[0] for f in glob.glob(S.path("대화", "*.asker.json")))
    snap["점수판"] = _j(S.path("점수판.json"), {})
    return snap


def _prev(date8):
    fs = sorted(f for f in glob.glob(os.path.join(_dir(), "스냅샷_*.json")) if re.search(r"(\d{8})", f).group(1) < date8)
    return _j(fs[-1], None) if fs else None


def diff(old, new):
    old = old or {"카드": {}, "근거": [], "인사이트": {}, "교훈": {}, "헌장": "", "기준": {}, "기억": {}, "asker": [], "점수판": {}, "복기": {}}
    learn, change = [], []
    for k, v in new["카드"].items():
        if k not in old["카드"]:
            learn.append(f"기사 카드 {k}: {v['제목']}" + (f" ({v['분야']})" if v.get("분야") else ""))
    nev = [x for x in new["근거"] if x not in old["근거"]]
    if nev:
        learn.append(f"근거 카드 {len(nev)}장")
    for k, v in new["인사이트"].items():
        o = old["인사이트"].get(k)
        if o is None:
            learn.append(f"{k} 승인: {v['글']}")
        else:
            if v["글"] != o["글"]:
                change.append(f"{k} 고쳐 씀: {v['글']}")
            if v["점수"] != o["점수"]:
                change.append(f"{k} 점수 {o['점수']} → {v['점수']}")
            if v["상태"] != o["상태"]:
                change.append(f"{k} {o['상태']} → {v['상태']}")
    for k, v in new["교훈"].items():
        if k not in old["교훈"]:
            learn.append(f"교훈 {k}: {v['글']}")
    if new["헌장"] != old["헌장"]:
        (learn if not old["헌장"] else change).append(f"스타일 헌장 {'승인' if not old['헌장'] else '바뀜'} ({len(new['헌장'].splitlines())}줄)")
    for k in new["asker"]:
        if k not in old["asker"]:
            learn.append(f"asker 질문(제미나이·클로드 각자 3개): {k}")
    for k, v in new["기준"].items():
        o = old["기준"].get(k, {})
        if v["상태"] != o.get("상태"):
            if v["상태"] in ("맞음", "틀림"):
                change.append(f"검증 기준 {k} {v['상태']}: {v['기준']}" + (f" ({v['결과']})" if v.get("결과") else ""))
            elif v["상태"] == "승인":
                learn.append(f"검증 기준 {k} 승인: {v['기준']}")
    for k, v in new["복기"].items():
        if old["복기"].get(k) != v:
            change.append(f"복기 {k}: {v}")
    for k, v in new["카드"].items():
        o = old["카드"].get(k)
        if o and v["결과"] and v["결과"] != o.get("결과"):
            change.append(f"채점 {k}: {v['결과'].splitlines()[0]}")
    for k, v in new["기억"].items():
        o = old["기억"].get(k)
        if o and (v["층"] != o["층"] or v["쉼"] != o["쉼"]):
            change.append(f"기억 {k}: {o['층']} → {'쉼' if v['쉼'] else v['층']} 층")
    ob, nb = old["점수판"], new["점수판"]
    for key, name in (("Brier", "확률 채점 Brier"), ("방향같음", "닮음(방향 같음)")):
        if nb.get(key) is not None and nb.get(key) != ob.get(key):
            change.append(f"{name} {ob.get(key, '–')} → {nb[key]}")
    return learn, change


def report(date8=None):
    date8 = date8 or _today()
    new = snapshot()
    old = _prev(date8)
    learn, change = diff(old, new)
    json.dump(new, open(os.path.join(_dir(), f"스냅샷_{date8}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    tot = {"기사 카드": len(new["카드"]), "근거": len(new["근거"]),
           "인사이트": sum(1 for v in new["인사이트"].values() if v["상태"] == "살아 있음"),
           "인사이트 점수 합": sum(v["점수"] for v in new["인사이트"].values() if v["상태"] == "살아 있음"),
           "교훈": len(new["교훈"]), "헌장 줄": len(new["헌장"].splitlines()),
           "기준 맞음": sum(1 for v in new["기준"].values() if v["상태"] == "맞음"),
           "기준 틀림": sum(1 for v in new["기준"].values() if v["상태"] == "틀림")}
    fp = os.path.join(_dir(), "일지.json")
    log = [x for x in _j(fp, []) if x.get("날짜") != date8]
    log.append({"날짜": date8, "만든때": S.now(), "처음": old is None, "배운 것": learn, "달라진 것": change, "누적": tot})
    log.sort(key=lambda x: x["날짜"])
    json.dump(log, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    txt = text(log[-1] if log[-1]["날짜"] == date8 else [x for x in log if x["날짜"] == date8][0])
    open(os.path.join(_dir(), f"일지_{date8}.txt"), "w", encoding="utf-8").write(txt)
    return txt


def text(e):
    d = e["날짜"]
    out = [f"손기자님 성장 일지 {d[:4]}-{d[4:6]}-{d[6:]}" + (" (첫 기록: 지금까지 전부를 오늘 배운 것으로 셈)" if e.get("처음") else "")]
    out.append("\n[배운 것]")
    out += [f"{i}. {x}" for i, x in enumerate(e["배운 것"], 1)] or ["없음"]
    out.append("\n[달라진 것]")
    out += [f"{i}. {x}" for i, x in enumerate(e["달라진 것"], 1)] or ["없음"]
    out.append("\n[누적] " + " · ".join(f"{k} {v}" for k, v in e["누적"].items()))
    return "\n".join(out)


def entries():
    return _j(os.path.join(_dir(), "일지.json"), [])
