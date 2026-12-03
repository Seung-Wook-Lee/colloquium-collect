"""기사를 넣으면 손기자님이 묻고, 관리 방법을 제안하고, 대표님 답을 받아 카드에 적는다.

연구 접목
 - 인터뷰로 본인 판단을 배움: Park 외(2024) 1,052명 인터뷰 → 본인 응답의 85% 수준 재현.
 - 빈칸만 묻기: 대표님이 이미 적은 칸은 묻지 않는다(질문은 적을수록 좋음).
 - 제텔카스텐 연결 질문: 비슷한 옛 카드를 보여 주고 '비슷함·반대·이어짐·없음'을 대표님이 정함(루만은 연결을 손으로 했음).
 - 틀린 예상은 복기 질문(Reflexion 2023: 왜 틀렸는지 글로 남겨 다음 판단에 씀).
 숫자(수익률·횟수)는 코드가, 문장 다듬기와 자유 답 읽기만 제미나이가 한다.
"""
import re

import llm
import prices as P
import recall as R
import store as S

PERSONA = ("너는 '손기자님'이다. 25년 경력 기자 출신 대표님의 뉴스 보조. 존댓말 다나까체('~습니다', '~습니까'), "
           "질문은 '~해도 되겠습니까?' 꼴로 공손하게. 약자·영어 약어 금지, 지어낸 용어 금지. 짧게. "
           "숫자는 주어진 것만 쓰고 새로 만들지 않는다. 대표님이 고른 뉴스의 판단을 배우는 것이 목표.")

KEYS = {"관련": ["관련", "기업", "종목", "섹터"], "방향": ["방향", "판단"], "기간": ["기간"],
        "대표님이유": ["이유", "고른이유", "고른 이유"], "지켜볼점": ["지켜볼점", "지켜볼 점"],
        "사건종류": ["사건종류", "사건 종류", "종류"], "기준일": ["기준일"], "출처": ["출처"], "제목": ["제목"], "사실": ["사실"], "날짜": ["날짜", "날짜·시각"]}


# ---------------- 1. 기사 읽기 ----------------
def _template(text):
    """대표님 양식 [칸] 값 을 읽음."""
    got = {}
    pat = r"^\s*(?:\[([^\]]+)\]|([가-힣 ·]{1,8})\s*[:：])\s*(.*)$"   # [관련] NVDA 또는 관련: NVDA
    for m in re.finditer(pat, text, re.M):
        k, v = (m.group(1) or m.group(2)).replace(" ", ""), m.group(3).strip()
        for f, names in KEYS.items():
            if k in [n.replace(" ", "") for n in names] and v:
                got[f] = v
    return got


OPINION = re.compile(r"(?im)^.*?(opinion|대표님\s*의견|내\s*의견|의견)\s*[:：]")


def split_opinion(text):
    """'shon's opinion :' / '의견:' 뒤는 대표님 의견(가장 값진 학습 자료)으로 따로 떼어 그대로 보관."""
    m = OPINION.search(text)
    if not m:
        return text, ""
    return text[:m.start()].rstrip(), text[m.end():].strip()


def read_article(text, date8):
    got = _template(text)
    article, mine = split_opinion(text)
    cols = list(P.names().keys())
    ask = (f"다음 기사(대표님이 고른 뉴스)를 읽고 JSON으로만 답하라.\n"
           f"키: 제목, 출처, 사실(목록: 한 줄에 사실 하나, 주어를 생략하지 말고 그 줄만 읽어도 뜻이 통하게, 숫자 포함), "
           f"의견(목록: 기사 속 전망·평가, 누가 말했는지 포함), 사건종류후보(목록, 짧은 한국어 낱말: 예 관세·금리·전쟁·실적·규제·인공지능투자), "
           f"관련후보(목록: 다음 티커 중에서만 고름 {cols}), "
           f"대표님판단(객체: 관련=대표님 의견에 나온 기업 티커 목록(위 티커 중), 방향=오름/내림/관련 중 하나, 이유=대표님 의견을 한 줄로 줄인 것(대표님 말투 살려서), "
           f"가격목표=목록[{{티커, 가격, 날짜(YYYY-MM-DD, '1년 뒤'면 기사 날짜+1년, '5년 뒤'면 +5년)}}] — 대표님이 말한 기간마다 하나씩 모두, '이상'은 그 가격, 확인요청=대표님이 찾아 달라거나 확인이 필요하다고 한 것 목록). "
           f"대표님 의견이 없으면 대표님판단은 빈 객체. 기사 날짜는 {date8}.\n"
           f"기사 안에 없는 사실을 지어내지 말 것. 사실은 기사 본문에서만, 대표님 의견은 사실에 넣지 말 것. 지수·티커·회사 이름은 원문 표기 그대로(S&P500을 한글로 바꾸지 말 것). 답은 JSON 객체 하나.\n\n"
           f"기사:\n{article[:8000]}\n\n대표님 의견:\n{mine[:4000] or '(없음)'}")
    js = llm.ask_json(ask, system=PERSONA) or {}
    if isinstance(js, list):   # 가끔 목록 하나에 싸서 줌
        js = js[0] if js and isinstance(js[0], dict) else {}
    me = js.get("대표님판단") if isinstance(js.get("대표님판단"), dict) else {}
    facts = js.get("사실") or ([got["사실"]] if got.get("사실") else
                               [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("[")][:5])
    ops = js.get("의견") or []
    return {
        "제목": got.get("제목") or js.get("제목") or text.strip().splitlines()[0][:80],
        "출처": got.get("출처") or js.get("출처", ""),
        "날짜": _date(got.get("날짜")) or date8_to_iso(date8),
        "관련": got.get("관련") or ", ".join(t for t in (me.get("관련") or []) if t in cols),
        "방향": _dir(got.get("방향", "")) or (me.get("방향") if me.get("방향") in ("오름", "내림", "관련") else ""),
        "기간": got.get("기간", ""),
        "대표님이유": got.get("대표님이유") or (me.get("이유") or ""), "지켜볼점": got.get("지켜볼점", ""),
        "가격목표": "; ".join(f"{g.get('티커')} {g.get('가격')} @{g.get('날짜')}" for g in (me.get("가격목표") or [])
                          if isinstance(g, dict) and g.get("티커") and g.get("가격") and g.get("날짜")),
        "_확인요청": me.get("확인요청") or [], "_대표님의견": mine,
        "사건종류": got.get("사건종류", ""), "기준일": _date(got.get("기준일")) or "",
        "_사실": facts, "_의견": ops,
        "_종류후보": js.get("사건종류후보") or [], "_관련후보": [t for t in (js.get("관련후보") or []) if t in cols],
        "_원문": text.strip(),
    }


def date8_to_iso(d8):
    return f"{d8[:4]}-{d8[4:6]}-{d8[6:8]}"


def _date(v):
    if not v:
        return None
    m = re.search(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", v)
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None


def _dir(v):
    v = v or ""
    if re.search(r"오름|상승|좋|긍정|호재|매수", v):
        return "오름"
    if re.search(r"내림|하락|나쁨|부정|악재|매도", v):
        return "내림"
    return "관련" if v else ""


# ---------------- 2. 카드 만들고 질문 ----------------
IMPORTANCE = ("다음 뉴스가 주식시장에 얼마나 중요한지 1~10으로 매겨라. 1은 시장에 거의 영향 없는 일상 소식, "
              "10은 시장 전체를 흔드는 사건(예: 전면 관세 발표, 기준금리 깜짝 변경, 전쟁 발발). "
              "(Generative Agents 2023의 중요도 질문을 시장 뉴스로 옮김) JSON {\"중요도\": 숫자}")


def own_view(article, cols):
    """손기자님 자기 예상: 대표님 의견을 보기 전에, 기사 본문만 읽고 적는다. 대표님 예상과 따로 채점."""
    js = llm.ask_json(f"너는 손기자님이다. 아래 기사 본문만 읽고(다른 사람 의견 없이) 네 예상을 적어라. "
                      f"관련=영향을 가장 크게 받을 종목 1~3개(이 티커 중에서만 {cols}), 방향=그 종목들이 지수보다 '오름'/'내림'/'관련' 중 하나, "
                      f"이유=한 줄(다나까체). JSON {{\"관련\": [...], \"방향\": \"...\", \"이유\": \"...\"}}\n\n기사:\n{article[:6000]}",
                      system=PERSONA)
    if not isinstance(js, dict):
        return {}
    return {"손기자님관련": ", ".join(t for t in (js.get("관련") or []) if t in cols),
            "손기자님방향": js.get("방향") if js.get("방향") in ("오름", "내림", "관련") else "관련",
            "손기자님이유": js.get("이유", "")}


def intake(text, date8, parent=None, sample=False):
    a = read_article(text, date8)
    article, _ = split_opinion(text)
    mine = own_view(article, list(P.names().keys()))
    imp = llm.ask_json(IMPORTANCE + f"\n\n뉴스:\n{article[:3000]}")
    try:
        imp = int(round(float((imp or {}).get("중요도"))))
    except (TypeError, ValueError):
        imp = ""
    cid = S.branch_id(parent) if parent else S.new_id(date8)
    c = S.Card({"번호": cid, "층": "뉴스", "상태": "질문중", "날짜": a["날짜"], "제목": a["제목"], "출처": a["출처"],
                "사건종류": a["사건종류"], "관련": _norm_tickers(a["관련"]), "방향": a["방향"], "기간": a["기간"],
                "대표님이유": a["대표님이유"], "지켜볼점": a["지켜볼점"], "기준일": a["기준일"], "가지": parent or "",
                "견본": "예(클로드가 만든 시험용, 대표님 판단 아님)" if sample else "", "만든때": S.now(),
                "중요도": imp, **mine})
    c.set_section("사실", "\n".join(f"- {f}" for f in a["_사실"]))
    if a["_의견"]:
        c.set_section("의견", "\n".join(f"- {o}" for o in a["_의견"]))
    if a["_대표님의견"]:
        c.set_section("대표님 의견(원문 그대로)", a["_대표님의견"])
    if a["가격목표"]:
        c["가격목표"] = a["가격목표"]
    if a["_확인요청"]:
        c.set_section("확인 요청", "\n".join(f"- {x}" for x in a["_확인요청"]))
    c.set_section("원문", a["_원문"])
    if c.get("관련") and c.get("방향") and c.get("대표님이유"):
        c["상태"] = "검증대기"   # 꼭 필요한 세 칸이 차면 채점 시작(연결·생각 질문은 답이 없어도 됨)
    c.save()
    if parent:
        S.link(parent, cid, "이어짐", "가지 번호로 이어 붙임")
    qs = questions(c, a)
    save_questions(cid, qs)
    text_ = render(c, qs)
    _log(cid, "손기자님", text_)
    op = text_.split("[손기자님 의견]\n", 1)[-1].split("\n\n[여쭙겠습니다]")[0].split("\n\n[관리 제안]")[0]
    c = S.get(cid)
    c.set_section("손기자님 의견", op)   # 홈페이지 News Room에 그대로 보임
    c.save()
    return c, qs


def _norm_tickers(v):
    cols = list(P.names().keys())
    out = []
    for w in re.split(r"[,·/\s]+", v or ""):
        if w:
            out.append(P.resolve(w, cols) or w)
    return ", ".join(dict.fromkeys(out))


def questions(c, a):
    """빈칸 질문 + 연결 질문 + 생각 질문 1개 + 관리 제안."""
    qs = []
    names = P.names()
    if not c.get("관련"):
        cand = ", ".join(f"{names.get(t, t)}({t})" for t in a["_관련후보"][:5]) or "없음"
        qs.append(("관련", f"이 뉴스와 관련된 기업·섹터를 적어 주실 수 있겠습니까? 제가 본 후보는 {cand}입니다."))
    if not c.get("방향"):
        qs.append(("방향", "그 기업·섹터가 지수보다 오를 쪽인지 내릴 쪽인지 적어 주실 수 있겠습니까? (오름 / 내림 / 방향은 모르고 관련만)"))
    if not c.get("대표님이유"):
        qs.append(("대표님이유", "이 뉴스를 고르신 이유를 한 줄로 적어 주실 수 있겠습니까? 손기자님이 가장 많이 배우는 칸입니다."))
    if not c.get("사건종류"):
        known = sorted(S.rebuild_entries().keys())
        cand = ", ".join(a["_종류후보"][:3]) or "없음"
        qs.append(("사건종류", f"사건 종류는 제 후보({cand}) 가운데 하나로 적으려 합니다"
                              + (f" (이미 있는 입구 카드: {', '.join(known)})" if known else "") + ". 이 말로 적어도 되겠습니까?"))
    sims = R.similar(c, k=3)
    done = {o for o, _, _ in S.neighbors(c.id)}
    asked = 0
    for score, base, o in sims:
        if o.id in done or asked >= 2:
            continue
        asked += 1
        res = o.get("결과", "검증 전")
        qs.append((f"연결:{o.id}", f"옛 {o.id}번 카드('{o.get('제목', '')}', {o.get('날짜', '')})와 비슷해 보입니다(결과: {res}). "
                                  f"비슷함 / 반대 / 이어짐 / 없음 중 어느 것으로 연결해도 되겠습니까?"))
    if not c.get("지켜볼점"):
        qs.append(("지켜볼점", "무엇이 나오면 대표님 판단이 맞았다고 볼 수 있을지 한 줄 적어 주실 수 있겠습니까? (없으면 '없음')"))
    think = llm.ask_json(
        f"대표님이 고른 뉴스다. 대표님의 투자 판단을 날카롭게 만들 질문 하나만 만들어라(이미 가격에 반영됐는지, 누가 이기고 지는지, 반대 해석 등). 끝은 반드시 '~라고 봐도 되겠습니까?' 또는 '~말씀해 주실 수 있겠습니까?' 꼴. '~합니까/~하십니까/~될까요' 금지. "
        f"JSON {{\"질문\": \"...\"}}. 숫자를 지어내지 말 것.\n제목: {c.get('제목')}\n사실:\n{c.section('사실')}", system=PERSONA)
    if isinstance(think, dict) and think.get("질문"):
        q = re.sub(r"(다고|라고) 보십니까\?\s*$", r"\1 봐도 되겠습니까?", think["질문"].strip())
        q = re.sub(r"(합니까|하십니까|될까요)\?\s*$", "는지 말씀해 주실 수 있겠습니까?", q)
        qs.append(("생각", q))
    return qs


def opinion(c):
    """손기자님 의견 = 코드가 계산한 회상 + 하락 횟수. 문장은 고정 틀."""
    lines = []
    sims = R.similar(c, k=3)
    if sims:
        lines.append("제가 볼 때는 예전 일이 떠오릅니다.")
        for score, base, o in sims:
            lines.append(f"  · {o.get('날짜', '')} {o.get('제목', '')} ({o.id}번 카드, 뜻이 비슷한 정도 {base:.2f}"
                         + (", 같은 사건 종류" if set(S.kinds(o)) & set(S.kinds(c)) else "") + ")")
            if o.get("결과"):
                lines.append(f"    그때 결과: {o['결과']}")
            if o.section("복기"):
                lines.append(f"    그때 대표님 복기: {o.section('복기').splitlines()[0]}")
    else:
        lines.append("비슷한 옛 카드가 아직 없습니다. 이 카드가 첫 사례가 됩니다.")
    kinds = set(S.kinds(c)) | {k for _, _, o in sims for k in S.kinds(o)}
    for L in S.cards("교훈"):
        if L.get("상태") == "승인" and L.get("사건종류") in kinds:
            ev = ", ".join(o for o, rel, _ in S.neighbors(L.id) if rel == "근거")
            lines.append(f"  [승인된 교훈 {L.id}] {L.section('교훈 초안')}")
            lines.append(f"    숫자: {L.section('숫자(코드 계산)')} / 근거 카드: {ev}")
    try:
        px = P.load(_PRICES[0])
        for idx in ("^GSPC", "^KS11"):
            if idx in px:
                txt, _ = R.drawdown_story(px, idx, asof=c.get("기준일") or c.get("날짜"))
                lines.append(txt)
    except Exception as e:  # noqa: BLE001
        lines.append(f"  (가격 자료를 읽지 못해 하락 횟수는 건너뜀: {e})")
    return "\n".join(lines)


_PRICES = [None]   # son.py 가 --prices 로 바꿈


def plan(c):
    names = P.names()
    tick = [t.strip() for t in c.get("관련", "").split(",") if t.strip()]
    who = ", ".join(f"{names.get(t, t)}(비교 {names.get(P.bench(t), P.bench(t))})" for t in tick) or "(대표님이 정해 주실 종목)"
    kinds = c.get("사건종류") or "(정해 주실 사건 종류)"
    return (f"이렇게 관리하겠습니다. {c.id}번 카드를 '{kinds}' 입구 카드 밑에 두고, {who}를 "
            f"{c.get('기간') or '1·5·20·60·130·250'}거래일 뒤 종가로 채점하겠습니다. 20거래일 결과가 나오면 사례 카드로 올리고, "
            f"틀리면 대표님께 복기를 여쭙겠습니다. 이렇게 해도 되겠습니까?")


def render(c, qs):
    out = [f"손기자님: '{c.get('제목')}' 기사를 {c.id}번 카드로 받았습니다.", "", "[제가 읽은 사실]", c.section("사실"), ""]
    if c.get("관련") or c.get("방향") or c.get("대표님이유"):
        names = P.names()
        rel = ", ".join(names.get(t.strip(), t.strip()) for t in c.get("관련", "").split(",") if t.strip())
        out += ["[제가 적은 대표님 판단]", f"관련: {rel or '(빈칸)'} / 방향: {c.get('방향') or '(빈칸)'}",
                f"이유: {c.get('대표님이유') or '(빈칸)'}"]
        if c.get("가격목표"):
            out.append(f"가격 목표: {c['가격목표']} (그 날짜가 오면 종가로 확인)")
        out.append("")
    if c.get("손기자님관련"):
        names = P.names()
        rel = ", ".join(names.get(t.strip(), t.strip()) for t in c["손기자님관련"].split(",") if t.strip())
        out += ["[손기자님 자기 예상] (대표님 의견을 보기 전, 기사만 읽고 적음 — 따로 채점)",
                f"관련: {rel} / 방향: {c.get('손기자님방향')} / 이유: {c.get('손기자님이유', '')}",
                f"중요도: {c.get('중요도', '')} / 10", ""]
    if c.section("확인 요청"):
        out += ["[대표님이 확인을 부탁하신 것]", c.section("확인 요청"), ""]
    out += ["[손기자님 의견]", opinion(c), ""]
    if qs:
        out.append("[여쭙겠습니다] 번호로 답해 주시면 됩니다.")
        out += [f"{i}) {q}" for i, (_, q) in enumerate(qs, 1)]
        out.append("")
    out += ["[관리 제안]", plan(c)]
    return "\n".join(out)


# ---------------- 3. 대표님 답 받기 ----------------
def answer(cid, text, qs=None):
    c = S.get(cid)
    qs = qs or load_questions(cid)
    parts = dict((int(m.group(1)), m.group(2).strip()) for m in re.finditer(r"(?m)^\s*(\d+)[\).]\s*(.+)$", text))
    if not parts:   # 번호 없이 말로 답하면 제미나이가 칸에 나눔
        js = llm.ask_json(f"질문 목록과 대표님 답이다. 각 질문 번호에 해당하는 답만 뽑아 JSON {{\"1\": \"...\"}}로. 답이 없으면 빼라.\n"
                          f"질문: {[q for _, q in qs]}\n답: {text}", system=PERSONA) or {}
        parts = {int(k): v for k, v in js.items() if str(k).isdigit()}
    said = []
    for i, (key, q) in enumerate(qs, 1):
        v = parts.get(i)
        if not v:
            continue
        if key.startswith("연결:"):
            rel = next((r for r in ("비슷함", "반대", "이어짐") if r in v), None)
            if rel:
                S.link(cid, key.split(":", 1)[1], rel, v)
                said.append(f"{key.split(':', 1)[1]}번 카드와 '{rel}' 관계로 연결했습니다.")
        elif key == "생각":
            c.set_section("대표님 생각", f"질문: {q}\n답: {v}")
            said.append("생각 질문의 답을 카드에 적었습니다.")
        elif key == "관련":
            c["관련"] = _norm_tickers(v)
        elif key == "방향":
            c["방향"] = _dir(v) or "관련"
        else:
            c[key] = v
    if re.search(r"(관리|제안).*(좋|네|그렇게|오케이|ok)|^\s*(네|좋습니다|좋아요)", text, re.I | re.M) or "그렇게" in text:
        said.append("관리 제안대로 하겠습니다.")
    missing = [k for k in ("관련", "방향", "대표님이유") if not c.get(k)]
    c["상태"] = "검증대기" if not missing else "질문중"
    c.save()
    S.rebuild_entries()
    msg = f"손기자님: {cid}번 카드에 적었습니다. " + " ".join(said)
    msg += (" 아직 빈칸: " + ", ".join(missing) + "." if missing else
            f" 관련은 {c['관련']}, 방향은 '{c['방향']}'입니다. 채점을 기다리겠습니다.")
    _log(cid, "대표님", text)
    _log(cid, "손기자님", msg)
    return msg


# ---------------- 대화 기록 ----------------
def _log(cid, who, text):
    S.ensure()
    with open(S.path("대화", f"{cid}.txt"), "a", encoding="utf-8") as f:
        f.write(f"===== {S.now()} {who}\n{text.strip()}\n\n")


def save_questions(cid, qs):
    import json
    json.dump(qs, open(S.path("대화", f"{cid}.질문.json"), "w", encoding="utf-8"), ensure_ascii=False)


def load_questions(cid):
    import json
    return [tuple(x) for x in json.load(open(S.path("대화", f"{cid}.질문.json"), encoding="utf-8"))]
