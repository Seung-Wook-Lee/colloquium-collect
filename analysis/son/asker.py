"""asker — 첫 질문을 맡는 페르소나(대표님 12/3 15:53).

대표님이 기사를 올리면 asker가 제미나이와 클로드를 따로 돌려, 각자의 검색 내용에 기반한 질문·반박·의견을 3개씩 냅니다.
같은 실수(검색 한 번, 해석 확인 없음)를 어느 분야에서든 막으려고, 두 AI의 근거 사실을 서로 맞대 봅니다.

방법(연구 그대로)
 - 사실 단위 검증: Chain-of-Verification(Dhuliawala 외 2023) — 글을 사실 문장으로 쪼개고, 원래 글을 보지 않은 채 따로 확인.
 - 다른 출처로 확인: SAFE(Wei 외 2024) — 사실 하나씩 검색 결과와 맞대 '뒷받침됨/아님/자료에 없음'.
 - 두 AI 교차: 한쪽 AI의 사실을 다른 쪽 AI가 찾은 자료로 판정(Du 외 2023 '여러 AI 토론'의 사실성 개선).

흐름
 1. 검색어:  제미나이가 기사·올린 이유만 읽고 자기 검색어를 만듦(클로드 검색어와 따로).
 2. 자료:    검색 실행 결과(매체·날짜·주소·원문 발췌)를 쪽마다 따로 저장.
             제미나이 쪽은 깃허브 자동화(asker.yml → asker_gemini.py)에서 제미나이가 혼자 검색·읽기·질문(클로드 안 낌).
             클로드 쪽은 이 방에서 클로드가 따로 검색.
 3. 질문:    쪽마다 3개(종류: 질문·반박·의견), 근거 사실마다 자료 번호와 숫자 기준.
 4. 교차:    각 사실을 상대쪽 자료로 판정 + 숫자 검문(숫자에 기준·자료 번호가 없으면 걸림).
             하나라도 '틀림'·'걸림'이면 그 질문은 '엇갈림 — 대표님 말씀을 반박하는 근거로 못 씀'.
 5. 보기:    대표님께 보이는 글(토의 원문에도 남음).
"""
import json
import os
import re

import llm
import store as S

SIDES = ("제미나이", "클로드")
KINDS = ("질문", "반박", "의견")


def _fp(cid):
    return S.path("대화", f"{cid}.asker.json")


def load(cid):
    fp = _fp(cid)
    if os.path.exists(fp):
        return json.load(open(fp, encoding="utf-8"))
    return {"번호": cid, "검색어": {}, "자료": {}, "질문": {}, "교차": {}}


def save(d):
    fp = _fp(d["번호"])
    tmp = fp + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, fp)


def _article(cid):
    c = S.get(cid)
    sec = dict(c.sections())
    return (sec.get("기사 원문", "") or c.get("본문", ""))[:12000], sec.get("올린 이유", "")


def _numbers(t):
    return bool(re.search(r"\d", t or ""))


# ---------------- 1. 검색어 ----------------
def queries(cid):
    art, why = _article(cid)
    js = llm.ask_json(
        f"[기사]\n{art}\n\n[대표님이 올린 이유]\n{why}\n\n"
        "이 기사와 이유를 검증하고 반박할 거리를 찾기 위한 웹 검색어를 6개 만드세요. "
        "회사의 실제 고객·제품·경쟁사·숫자의 정의처럼 '사실을 잘못 알기 쉬운 곳'을 우선하세요. "
        "한국어 3개, 영어 3개. JSON: {\"검색어\": [\"...\"], \"확인할 점\": [\"...\"]}",
        system="당신은 asker의 제미나이 쪽입니다. 검색어만 만들고 결론을 내리지 않습니다.")
    if not js or not js.get("검색어"):
        return None
    d = load(cid)
    d["검색어"]["제미나이"] = js
    save(d)
    return js


# ---------------- 2. 자료 ----------------
def add_sources(cid, side, items):
    """items: [{"검색어","매체","날짜","주소","발췌"}] — 발췌는 원문 그대로(요약 금지)."""
    assert side in SIDES
    d = load(cid)
    have = d["자료"].setdefault(side, [])
    seen = {x.get("주소") for x in have}
    for it in items:
        if it.get("주소") in seen or not it.get("발췌"):
            continue
        it = dict(it)
        it["번호"] = f"{'G' if side == '제미나이' else 'C'}{len(have) + 1}"
        have.append(it)
        seen.add(it.get("주소"))
    save(d)
    return have


def receive(cid, js):
    """깃허브 자동화(asker_gemini.py)가 만든 제미나이 쪽 결과를 그대로 받음 — 클로드는 고치지 않음."""
    d = load(cid)
    d["검색어"]["제미나이"] = {"방법": js.get("방법", ""), "검색어": js.get("검색어", [])}
    d["자료"]["제미나이"] = js.get("자료", [])
    d["질문"]["제미나이"] = js.get("질문", [])[:3]
    save(d)
    return d


def _src_text(srcs):
    return "\n\n".join(f"[{s['번호']}] {s.get('매체','')} {s.get('날짜','')} {s.get('주소','')}\n{s['발췌'][:3000]}" for s in srcs)


# ---------------- 3. 질문 ----------------
SCHEMA = ('JSON: {"질문": [{"종류": "질문|반박|의견", "글": "대표님께 드리는 한두 문장(다나까체)", '
          '"근거": [{"사실": "사실 한 문장", "자료": "G1", "숫자 기준": "숫자가 있으면 무엇을 기준으로 잰 값인지(예: 배송지, 고객 본사, 회계연도), 없으면 빈칸"}]}]}')


def ask_gemini(cid):
    d = load(cid)
    srcs = d["자료"].get("제미나이", [])
    art, why = _article(cid)
    js = llm.ask_json(
        f"[기사]\n{art}\n\n[대표님이 올린 이유]\n{why}\n\n[자료]\n{_src_text(srcs) or '(자료 없음)'}\n\n"
        "대표님께 드릴 질문·반박·의견을 정확히 3개 만드세요. 대표님 이유의 가장 약한 곳부터. "
        "근거 사실은 [자료]에 있는 것만 쓰고, 자료 번호를 붙이세요(기사에서 온 사실은 자료를 '기사'로). 단위 주의: $B·billion은 십억 달러($69.9B = 699억 달러). 자료에 없는 것은 근거로 쓰지 마세요. "
        "숫자는 그 숫자가 무엇을 기준으로 잰 것인지 자료에서 확인해 '숫자 기준'에 적고, 확인이 안 되면 '확인 안 됨'이라고 적으세요. " + SCHEMA,
        system="당신은 asker의 제미나이 쪽입니다. 한국어, 다나까체. 추측을 사실처럼 쓰지 않습니다.")
    if not js or not js.get("질문"):
        return None
    d["질문"]["제미나이"] = js["질문"][:3]
    save(d)
    return d["질문"]["제미나이"]


def set_claude(cid, items):
    d = load(cid)
    d["질문"]["클로드"] = items[:3]
    save(d)
    return d["질문"]["클로드"]


# ---------------- 4. 교차 ----------------
def _gate(f, own_ids):
    """숫자 검문: 숫자가 있는 사실은 자료 번호와 숫자 기준이 있어야 함."""
    if f.get("자료") != "기사" and f.get("자료") not in own_ids:
        return "걸림: 자료 번호 없음"
    if _numbers(f.get("사실")) and (not f.get("숫자 기준") or "확인 안 됨" in f.get("숫자 기준", "")):
        return "걸림: 숫자 기준 없음"
    return ""


def cross(cid):
    d = load(cid)
    out = {}
    for side in SIDES:
        other = SIDES[1] if side == SIDES[0] else SIDES[0]
        own = {s["번호"]: s for s in d["자료"].get(side, [])}
        osrc = d["자료"].get(other, [])
        facts = [(qi, fi, f) for qi, q in enumerate(d["질문"].get(side, [])) for fi, f in enumerate(q.get("근거", []))]
        res = {}
        todo = []
        for qi, fi, f in facts:
            g = _gate(f, own)
            res[f"{qi}-{fi}"] = {"사실": f.get("사실", ""), "검문": g, "판정": "", "이유": ""}
            todo.append((f"{qi}-{fi}", f))
        if todo and osrc:
            lines = "\n".join(f"{k}: {f.get('사실','')} (숫자 기준: {f.get('숫자 기준','')})" for k, f in todo)
            js = llm.ask_json(
                f"[상대쪽 자료]\n{_src_text(osrc)}\n\n[확인할 사실]\n{lines}\n\n"
                "각 사실이 [상대쪽 자료]로 뒷받침되는지 판정하세요. 원래 글은 보지 않습니다. "
                "판정은 '맞음'(자료가 뒷받침), '틀림'(자료와 어긋남, 숫자의 기준이 다른 경우 포함), '자료에 없음' 중 하나. "
                'JSON: {"판정": [{"키": "0-0", "판정": "맞음|틀림|자료에 없음", "이유": "한 문장, 자료 번호 포함"}]}',
                system="당신은 사실 확인자입니다(Chain-of-Verification). 자료에 없는 것을 아는 척하지 않습니다.")
            js = js or {}
            rows = [js] if "키" in js else (js.get("판정") if isinstance(js.get("판정"), list) else [])
            for r in rows:
                if isinstance(r, dict) and r.get("키") in res:
                    res[r["키"]]["판정"] = r.get("판정", "")
                    res[r["키"]]["이유"] = r.get("이유", "")
        for k, v in res.items():
            if not v["판정"]:
                v["판정"] = "자료에 없음" if osrc else "상대 자료 없음"
        out[side] = res
    d["교차"] = out
    save(d)
    return out


def status(d, side, qi):
    """질문 하나의 상태: 일치 / 확인 필요 / 엇갈림(반박 근거로 못 씀)."""
    rs = [v for k, v in d.get("교차", {}).get(side, {}).items() if k.split("-")[0] == str(qi)]
    if not rs:
        return "교차 확인 전"
    if any(v["판정"] == "틀림" or v["검문"] for v in rs):
        return "엇갈림 — 대표님 말씀을 반박하는 근거로 못 씀"
    if all(v["판정"] == "맞음" for v in rs):
        return "두 자료 일치"
    return "확인 필요 — 반박 근거로 못 씀"


def usable(cid):
    """반박에 쓸 수 있는 질문만(코드 검문)."""
    d = load(cid)
    return {side: [q for i, q in enumerate(d["질문"].get(side, [])) if status(d, side, i) == "두 자료 일치" or q.get("종류") == "질문"]
            for side in SIDES}


# ---------------- 5. 보기 ----------------
def show(cid):
    d = load(cid)
    out = [f"〈asker — {cid}〉"]
    for side in SIDES:
        qs = d["질문"].get(side, [])
        out.append(f"\n[{side} 검색 기반 {len(qs)}개]")
        src = {s["번호"]: s for s in d["자료"].get(side, [])}
        for i, q in enumerate(qs):
            out.append(f"{i + 1}. ({q.get('종류','')}) {q.get('글','')}")
            st = status(d, side, i)
            out.append(f"   ▸ 교차 확인: {st}")
            for fi, f in enumerate(q.get("근거", [])):
                s = {"매체": "기사"} if f.get("자료") == "기사" else src.get(f.get("자료"), {})
                v = d.get("교차", {}).get(side, {}).get(f"{i}-{fi}", {})
                tag = v.get("검문") or v.get("판정", "")
                out.append(f"   - {f.get('사실','')} [{s.get('매체','?')} {s.get('날짜','')}] {('· 기준: ' + f['숫자 기준']) if f.get('숫자 기준') else ''} → {tag}"
                           + (f" ({v['이유']})" if v.get("이유") and v.get("판정") != "맞음" else ""))
    return "\n".join(out)
