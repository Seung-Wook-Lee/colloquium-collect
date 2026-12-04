"""기사 → 논의 → 결론 → 카드. 글쓰기는 이 방의 클로드, 숫자는 코드. (대표님 12/3 10:14·10:16·10:18)

순서
 1. 받기   : 대표님이 올린 기사 원문을 카드로(상태 '논의중'). 코드가 층 기억(FinMem)과 인사이트(ExpeL 점수 순)를 꺼내 보여 줌
 2. 기록   : 주고받은 글을 누가 썼는지 꼬리표를 달아 원문 그대로 보관(클로드 1차 글, 대표님 의견, 이어진 대화)
 3. 결론   : 대표님이 결론을 내리면 클로드가 결론.json을 만들어 넣음 → 손기자님 판단 한 칸(관련·방향·이유 …) → 채점 시작
             인사이트 제안(ExpeL 연산 ADD·EDIT·AGREE·REMOVE)은 대표님 승인 뒤에만 반영(insights.py)
손기자님은 한 사람(12/3 10:16 "대표님과 손기자님을 구분하지 마세요"). 판단·채점·성적표는 하나.
"""
import json
import re

import bricks as B
import memory as M
import prices as P
import store as S

FIELDS_IN = ["제목", "출처", "날짜", "기준일", "분야", "사건종류", "관련", "방향", "기간", "이유", "지켜볼점", "가격목표"]


def date8_to_iso(d8):
    return f"{d8[:4]}-{d8[4:6]}-{d8[6:8]}"


def _dir(v):
    v = v or ""
    if re.search(r"오름|상승|좋|긍정|호재|매수", v):
        return "오름"
    if re.search(r"내림|하락|나쁨|부정|악재|매도", v):
        return "내림"
    return "관련" if v else ""


def _norm_tickers(v):
    cols = list(P.names().keys())
    out = []
    for w in re.split(r"[,·/\s]+", v or ""):
        if w:
            out.append(P.resolve(w, cols) or w)
    return ", ".join(dict.fromkeys(out))


# ---------------- 1. 받기 ----------------
def intake(text, date8, parent=None, field="", why=""):
    cid = S.branch_id(parent) if parent else S.new_id(date8)
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    m = re.search(r"(?m)^\s*\[제목\]\s*(.+)$", text)
    first = (m.group(1) if m else re.sub(r"^\[[^\]]+\]\s*", "", first)).strip()[:80]
    c = S.Card({"번호": cid, "층": "뉴스", "상태": "논의중", "날짜": date8_to_iso(date8), "제목": first,
                "가지": parent or "", "만든때": S.now()})
    c.set_section("기사 원문", text.strip())
    if field:                                   # 분류 디렉토리는 대표님이 정한 그대로(AI 손대지 않음)
        c["분야"] = field
    if why:
        c.set_section("올린 이유", why.strip())
    c.save()
    log(cid, "대표님(기사)", text)
    if parent:
        S.link(parent, cid, "이어짐", "가지 번호로 이어 붙임")
    return c


def recall_text(c):
    """클로드가 1차 글을 쓰기 전에 읽는 재료(코드가 꺼냄): 층 기억 + 인사이트 점수 순."""
    import insights as X
    import charter as H
    import forecast as F
    mems = M.query(c)
    c["회상카드"] = ", ".join(o.id for _, _, _, o in mems)
    c.save()
    out = ["[스타일 헌장] (Constitutional AI, 대표님 승인본. 매 기사 첫머리에 먼저 읽음)", H.current() or "  (아직 승인본 없음)", ""]
    out.append("[바깥 시각: 같은 종류 사건의 지난 결과] (Tetlock·Gardner 2015, 사건 종류는 비슷한 카드에서)")
    kinds = {k for _, _, _, o in mems for k in S.kinds(o)}
    out += [F.base_rate(k) for k in sorted(kinds)] or ["  (비슷한 사건 종류의 지난 사례 없음)"]
    out.append("")
    used = sorted({k for o in S.cards("뉴스") + S.cards("사례") for k in S.kinds(o)})
    out.append("[지금까지 쓴 사건 종류] (기준 사례군 예측: 비슷하면 같은 이름을 씀) " + (" / ".join(used) or "(없음)"))
    out.append("")
    out.append("[손기자님 기억에서 떠오른 것] (FinMem 층 기억, 층마다 위 3개)")
    for layer, sc, sim, o in mems:
        line = f"  {layer} 층 {o.id} {o.get('날짜', '')} {o.get('제목', '')} (점수 {sc:.2f}, 유사도 {sim:.2f})"
        if o.get("층") == "근거":
            line += f"\n    {o.get('출처', '')} {o.get('주소', '')}\n    {o.section('요약')[:200]}"
        elif o.get("층") not in ("인사이트", "교훈"):
            line += f"\n    판단: {o.get('관련', '')} {o.get('방향', '')} / 이유: {o.get('이유', '')} / 결과: {o.get('결과', '검증 전')}"
            if o.section("복기"):
                line += f"\n    복기: {o.section('복기').splitlines()[0]}"
        else:
            line += f"\n    {o.section('인사이트') or o.section('교훈 초안')}"
        out.append(line)
    if not mems:
        out.append("  (아직 떠오르는 기억 없음)")
    out.append("")
    out.append("[손기자님 인사이트] (ExpeL 점수 높은 순)")
    out.append(X.table() or "  (아직 없음)")
    out.append("")
    out.append(FIRST_DRAFT)
    return "\n".join(out)


# 클로드 1차 글 순서(연구 그대로). 숫자 계산은 쓰지 않음(레드브릭스가 함).
FIRST_DRAFT = """[순서] (대표님 12/3 14:32)
 ① 대표님: 기사 + 분류 디렉토리·날짜·올리는 이유 → asker: 제미나이 검색 기반 3개 + 클로드 검색 기반 3개 → 대표님 답
    (asker검색어 → 제미나이 검색어로 찾은 원문은 asker자료 --쪽 제미나이, 클로드가 따로 찾은 원문은 --쪽 클로드
     → asker질문 --쪽 제미나이 / --쪽 클로드 → asker보기 --text 기록. 두 쪽은 서로 보지 않음, 판단은 대표님)
 ② 클로드: 검증 기준 제안(son.py 기준제안) → 대표님 손봐서 OK(son.py 기준승인)
 ③ 결론 카드 → 손기자님 공부(채점·기억·인사이트)
[클로드 쪽 질문·반박 3개 쓰는 법]
 1. 헌장을 먼저 읽음(Constitutional AI).
 2. 바깥 시각: 같은 종류 사건의 지난 결과부터 봄(Tetlock·Gardner 2015).
 3. 근거 찾기(Halawi 2024): 검색어 → 기사 모으기 → 관련도 1~6 → 4 이상만 요약 → 근거.json → son.py 근거 번호 --file 근거.json.
    찾기는 넓게(여러 검색어, 매체 제한 없이), 인용·근거 카드는 허용 매체와 공시만. 숫자로 반박할 때는 그 숫자의 기준(배송지·고객 본사·최종 수요 등)을 먼저 확인해 첫 줄에.
 4. 반대 의견(TradingAgents 2024의 강세·약세 토론): 질문·반박을 딱 3개, 대표님 이유의 가장 약한 곳부터.
 5. 확률로 말함(Good Judgment): '20거래일 안에 시장보다 오를 확률' 여러 번 추론 → 예측들(가중 절사 평균은 코드가 함).
 6. 1차 예상(관련 종목·방향)을 결론.json '1차 예상'에 그대로 남김 → 대표님 결론과 닮음 기록(TwinVoice).
 7. 검증 기준(Good Judgment 판정 기준): 대상·기한·맞음 조건이 분명하게. 숫자로 재는 것은 가격·초과수익, 못 재는 것은 사건."""


# ---------------- 2. 기록 ----------------
def log(cid, who, text):
    S.ensure()
    fp = S.path("대화", f"{cid}.txt")
    with open(fp, "a", encoding="utf-8") as f:
        f.write(f"===== {S.now()} {who}\n{text.strip()}\n\n")
    if who.startswith("대표님"):       # 대표님 글은 전문 그대로 원문 기억에도 (12/4)
        import verbatim as V
        V.remember(who, text, f"대화/{cid}.txt")
    try:
        c = S.get(cid)
    except KeyError:
        return
    c.set_section("토의 원문", discussion(open(fp, encoding="utf-8").read()))
    c.save()


SKIP_WHO = ("대표님(기사)", "클로드(결론 정리)", "손기자님")   # 기사 원문은 따로 있고, 결론 정리·옛 제미나이 글은 기계용


def discussion(raw):
    """대화 파일 → 토의 원문(클로드 글·대표님 글만, 원문 그대로). 단락 머리처럼 보이는 줄은 〈〉로."""
    out = []
    for blk in re.split(r"(?m)^===== ", raw):
        if not blk.strip():
            continue
        head, _, txt = blk.partition("\n")
        who = head.split(" ", 2)[-1] if head.count(" ") >= 2 else head
        if who in SKIP_WHO:
            continue
        txt = re.sub(r"(?m)^\[([^\]\n]+)\]\s*$", r"〈\1〉", txt.strip())
        out.append(f"── {head.strip()}\n{txt}")
    return "\n\n".join(out)


# ---------------- 3. 결론 ----------------
def conclude(cid, js, csv_path=None):
    """결론.json(클로드가 대표님 결론대로 만든 것) → 카드. 숫자 칸(채점·레드브릭스·기억)은 코드가 채움.
    js 예: {"제목": "...", "출처": "...", "분야": "Company News"(World News·Market News·Company News·Etc), "사건종류": "인공지능 규제", "관련": "NVDA, SPCX", "방향": "오름", "기간": "250",
            "이유": "...", "지켜볼점": "...", "가격목표": "NVDA 250 @2027-12-03", "사실": ["..."],
            "인사이트 제안": [{"연산": "ADD", "글": "...", "조건": "...", "기간": "20거래일", "확률": 0.6}, {"연산": "AGREE", "번호": "인사이트-001"}],
            "예측들": [0.6, 0.65, 0.55] 또는 "확률": 0.6 (20거래일 안에 시장보다 오를 확률), "1차 예상": {"관련": "NVDA", "방향": "오름"},
            "쓴 인사이트": ["인사이트-001"]}"""
    import forecast as F
    import insights as X
    c = S.get(cid)
    for k in FIELDS_IN:
        if k == "분야" and c.get("분야"):          # 대표님이 받기 때 정한 분류는 그대로
            continue
        if js.get(k):
            c[k] = str(js[k]).strip()
    if js.get("관련"):
        c["관련"] = _norm_tickers(js["관련"])
    if js.get("방향"):
        c["방향"] = _dir(js["방향"]) or "관련"
    if js.get("쓴 인사이트"):
        v = js["쓴 인사이트"]
        c["쓴인사이트"] = ", ".join(v) if isinstance(v, list) else str(v)
    F.set_probability(c, js)                         # Halawi 2024 가중 절사 평균
    sim = F.similarity(c, js.get("1차 예상"))        # TwinVoice 의견 일관성
    if sim:
        c["닮음"] = sim
    if js.get("사실"):
        c.set_section("사실", "\n".join(f"- {x}" for x in js["사실"]))
    # 12/4 대표님 "요약말고 원문그대로": AI가 쓴 '논의 요약' 칸은 만들지 않음(토의 원문 칸이 전문)
    later = "(드라이브 가격 표를 열 수 없어 자동화가 다음 실행 때 기준일 값으로 채움)"
    try:
        c.set_section("레드브릭스 차트", B.section(c, csv_path, c.get("기준일") or None))
    except Exception:  # noqa: BLE001
        c.set_section("레드브릭스 차트", later)
    try:
        B.record_day(c, csv_path, c.get("기준일") or None)      # 그날 자료(대표님 12/3 12:35)
    except Exception:  # noqa: BLE001
        pass
    missing = [k for k in ("관련", "방향", "이유") if not c.get(k)]
    c["상태"] = "검증대기" if not missing else "논의중"
    c.save()
    M.add(c)
    log(cid, "클로드(결론 정리)", json.dumps(js, ensure_ascii=False, indent=1))
    prop = X.propose(cid, js.get("인사이트 제안") or [])
    S.rebuild_entries()
    msg = [f"손기자님: {cid}번 카드를 정리했습니다. " + (f"아직 빈칸: {', '.join(missing)}." if missing else
                                                 f"관련 {c['관련']}, 방향 '{c['방향']}'으로 채점을 시작합니다.")]
    if prop:
        msg.append(prop)
    return "\n".join(msg)


def show(c):
    names = P.names()
    rel = ", ".join(names.get(t.strip(), t.strip()) for t in c.get("관련", "").split(",") if t.strip())
    out = [f"손기자님 카드 {c.id}: {c.get('제목')}", f"판단: {rel} / {c.get('방향', '')} / 기간 {c.get('기간') or '1·5·20·60·130·250거래일'}",
           f"이유: {c.get('이유', '')}"]
    if c.get("가격목표"):
        out.append(f"가격 목표: {c['가격목표']}")
    if c.get("확률"):
        out.append(f"확률: {c['확률']} ({c.get('확률근거', '')})")
    if c.get("닮음"):
        out.append(f"닮음: {c['닮음']}")
    for sec in ("사실", "레드브릭스 차트", "그날 자료"):
        if c.section(sec):
            out += [f"[{sec}]", c.section(sec)]
    return "\n".join(out)
