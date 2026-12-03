"""손기자님 인사이트 = ExpeL(Zhao 외, AAAI 2024) 공개 코드 그대로.

출처 코드: https://github.com/LeapLabTHU/ExpeL  agent/expel.py (update_rules·parse_rules), configs/agent/expel.yaml (max_num_rules: 20),
          prompts/templates/human.py (연산 설명)
연산(원래 코드 그대로):
  ADD    새 인사이트: 점수 2
  AGREE  기존 인사이트가 맞음: +1
  EDIT   기존 인사이트를 고쳐 씀: 글 바꾸고 +1
  REMOVE 기존 인사이트가 틀림·중복: −1 (목록이 꽉 차면 −3, 꽉 참 = 인사이트 수 ≥ 20+5)
  적용 순서: REMOVE → AGREE → EDIT → ADD, 점수 0 이하면 목록에서 빠짐, 점수 높은 순 정렬
  한 번에 연산 4개까지, 인사이트마다 연산 1개(원래 지시문)
원래와 다른 점(밝힘):
  ① 연산을 원래는 AI가 바로 반영 → 여기서는 클로드가 제안하고 대표님이 승인한 것만 반영(대표님 12/3 지시).
  ② 점수 0 이하 → 원래는 지움 → 여기서는 지우지 않고 상태 '빠짐'(기억도 '쉼').
  ③ 원래는 성공·실패 과제 비교로 연산을 만듦 → 여기서는 (가) 결론 때 논의에서 나온 것, (나) 20거래일 채점 뒤 맞은 카드·틀린 카드 비교(검토).
"""
import json
import os
import re

import memory as M
import store as S

MAX_RULES = 20
MAX_OPS = 4


def _fp():
    return S.path("인사이트_제안.json")


def _pending():
    fp = _fp()
    return json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}


def live():
    cs = [c for c in S.cards("인사이트") if c.get("상태") == "살아 있음"]
    return sorted(cs, key=lambda c: (-int(c.get("점수", 0)), c.id))


def table():
    return "\n".join(f"  {c.id} (점수 {c.get('점수')}) {c.section('인사이트')}"
                     + (f" [조건 {c.get('조건', '-')} · 기간 {c.get('기간', '-')} · 확률 {c['확률']}]" if c.get("확률") else "")
                     for c in live())


def propose(src, ops):
    """클로드 제안을 대기열에 넣음(번호를 붙여 대표님께 보여 줌). 반영은 approve 뒤."""
    if not ops:
        return ""
    ops = ops[:MAX_OPS]
    pend = _pending()
    lines = ["[인사이트 제안] 승인하실 번호를 말씀해 주시면 반영합니다(예: '1 승인, 2 버림'). 승인 전에는 쓰지 않습니다."]
    for op in ops:
        n = str(1 + max([int(k) for k in pend] or [0]))
        op = {"연산": op.get("연산", "ADD").upper(), "번호": op.get("번호", ""), "글": op.get("글", ""), "출처카드": src, "상태": "대기",
              "조건": op.get("조건", ""), "기간": op.get("기간", ""), "확률": op.get("확률", "")}   # Good Judgment: 확률 문장
        pend[n] = op
        target = f" {op['번호']}" if op["번호"] else ""
        pr = f" (조건 {op['조건'] or '-'} · 기간 {op['기간'] or '-'} · 확률 {op['확률']})" if op["확률"] not in ("", None) else ""
        lines.append(f"  제안 {n}: {op['연산']}{target} {op['글']}{pr}".rstrip())
    json.dump(pend, open(_fp(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return "\n".join(lines)


def _new_id():
    ids = [int(c.id.split("-")[1]) for c in S.cards("인사이트")]
    return f"인사이트-{1 + max(ids or [0]):03d}"


def approve(text):
    """'1 승인, 2 버림, 3 고침: …' → 승인된 연산만 update_rules 순서대로 적용."""
    pend = _pending()
    ok = []
    for n, op in pend.items():
        if op["상태"] != "대기":
            continue
        m = re.search(rf"(?<!\d){n}\s*[).번]?\s*(승인|버림|고침\s*[:：]\s*(.+?)(?=,\s*\d|$))", text)
        if not m:
            continue
        if m.group(1) == "버림":
            op["상태"] = f"버림 {S.now()}"
            continue
        if m.group(2):
            op["글"] = m.group(2).strip()
        op["상태"] = f"승인 {S.now()}"
        ok.append(op)
    full = len(live()) >= MAX_RULES + 5            # list_full = max_num_rules+5 <= len(rules)
    said = []
    for kind in ("REMOVE", "AGREE", "EDIT", "ADD"):   # Order is important (원래 코드)
        for op in [o for o in ok if o["연산"] == kind]:
            if kind == "ADD":
                iid = _new_id()
                L = S.Card({"번호": iid, "층": "인사이트", "상태": "살아 있음", "점수": 2, "날짜": S.now()[:10],
                            "제목": op["글"][:40], "만든때": S.now()}, body=f"[인사이트]\n{op['글']}\n")
                for k in ("조건", "기간", "확률"):
                    if op.get(k) not in ("", None):
                        L[k] = op[k]
                L.set_section("점수 기록", f"{S.now()} ADD +2 (출처 {op['출처카드']})")
                L.save()
                S.link(iid, op["출처카드"], "근거", "대표님 승인")
                M.add(L, "되돌아보기")
                said.append(f"{iid} 새로 넣음(점수 2)")
                continue
            try:
                L = S.get(op["번호"])
            except KeyError:
                said.append(f"{op['번호']} 없음 — 건너뜀")
                continue
            d = {"REMOVE": -3 if full else -1, "AGREE": 1, "EDIT": 1}[kind]
            if kind == "EDIT" and op["글"]:
                L.set_section("인사이트", op["글"])
            if kind == "EDIT":
                for k in ("조건", "기간", "확률"):
                    if op.get(k) not in ("", None):
                        L[k] = op[k]
            L["점수"] = int(L.get("점수", 0)) + d
            L.set_section("점수 기록", (L.section("점수 기록") + "\n" if L.section("점수 기록") else "")
                          + f"{S.now()} {kind} {d:+d} (출처 {op['출처카드']})")
            if L["점수"] <= 0:
                L["상태"] = "빠짐"                     # 원래는 지움 → 지우지 않고 빠짐
                m_ = M.load()
                if L.id in m_["기억"]:
                    m_["기억"][L.id]["쉼"] = True
                    M.save(m_)
            L.save()
            S.link(L.id, op["출처카드"], "근거", f"{kind}")
            said.append(f"{L.id} {kind} {d:+d} → 점수 {L['점수']}" + (" (빠짐)" if L["점수"] <= 0 else ""))
    json.dump(pend, open(_fp(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return "손기자님: " + ("; ".join(said) if said else "반영할 승인 연산이 없습니다.")


def review_material(px=None):
    """ExpeL 비교 재료: 20거래일 채점이 끝났는데 아직 검토하지 않은 카드(맞음·틀림) + 지금 인사이트. 클로드가 이걸 읽고 연산을 제안."""
    done, out = [], ["[검토 재료] 20거래일 채점이 끝난 카드 (ExpeL: 맞은 것과 틀린 것을 비교해 인사이트를 더하고·고치고·찬성·빼기)"]
    for c in S.cards("사례"):
        if c.get("인사이트검토"):
            continue
        out.append(f"  {c.id} {c.get('제목')} / 판단 {c.get('관련')} {c.get('방향')} / 이유 {c.get('이유', '')} / 결과 {c.get('결과', '')}"
                   + (f" / 복기 {c.section('복기')[:120]}" if c.section("복기") else ""))
        done.append(c.id)
    out.append("[지금 인사이트]")
    out.append(table() or "  (없음)")
    return "\n".join(out), done


def mark_reviewed(ids):
    for i in ids:
        c = S.get(i)
        c["인사이트검토"] = S.now()
        c.save()
