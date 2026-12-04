"""손기자님 — 대표님의 분신(뉴스 판단). 실행 창구 하나. 글은 이 방의 클로드, 숫자는 코드.

  흐름(대표님 12/3 10:14): 기사 올림 → 클로드 1차 글 → 대표님 의견 → 논의 → 대표님 결론 → 클로드가 결론.json → 카드 → 코드(채점·기억·인사이트)
  python analysis/son/son.py 받기 --file 기사.txt(.hwp·.hwpx) [--date 20261203] [--parent 20261203-01]
  python analysis/son/son.py 원문기억 / 원문회상 --text "워런 의원"   (대표님 글은 요약 없이 전문 그대로, verbatim.py)
        기사 원문을 카드로(논의중) + 층 기억·인사이트를 꺼내 보여 줌(클로드가 1차 글 쓸 재료)
  python analysis/son/son.py asker검색어 번호 / asker자료 번호 --쪽 제미나이|클로드 --file 자료.json / asker질문 번호 --쪽 제미나이 (또는 --쪽 클로드 --file 질문.json) / asker보기 번호 [--text 기록]
        asker: 제미나이·클로드 각자 검색 기반 질문 3개씩, 서로 보지 않고 따로(대표님 12/3 15:53·16:04)
  python analysis/son/son.py 기록 20261203-01 --who 클로드 --file 글.txt     주고받은 글 원문 보관(누가 썼는지 꼬리표)
  python analysis/son/son.py 결론 20261203-01 --file 결론.json               대표님 결론 → 손기자님 판단 한 칸, 채점 시작
  python analysis/son/son.py 받기 --file 기사.txt --분야 "Company News" --이유 "올린 이유"   (대표님 12/3 14:32 순서 ①)
  python analysis/son/son.py 기준제안 20261203-01 --file 기준.json / 기준승인 20261203-01 / 기준 20261203-01   (순서 ②)
  python analysis/son/son.py 판정 기준-20261203-01-03 --text 맞음                 사건형 기준 대표님 판정
  python analysis/son/son.py 근거 20261203-01 --file 근거.json               Halawi 2024: 관련도 4 이상만 근거 카드로(층 기억)
  python analysis/son/son.py 헌장 / 헌장제안 --file 헌장.txt / 헌장승인 [--text …]   스타일 헌장(Constitutional AI), 승인본만 씀
  python analysis/son/son.py 성장 [YYYYMMDD]                                성장 일지: 그날 배운 것·달라진 것(매일에 포함, 홈페이지 News Room)
  python analysis/son/son.py 점수판                                         Brier(기본 확률 대비)·닮음 → 점수판.json
  python analysis/son/son.py 인사이트 --text "1 승인, 2 버림, 3 고침: …"      ExpeL 연산 제안 승인
  python analysis/son/son.py 검토 [--done 20261203-01,…]                    20거래일 채점 끝난 카드 비교 재료(ExpeL)
  python analysis/son/son.py 매일 [--asof 2026-12-31]     채점(MacKinlay), FinMem 되먹임·하루 걸음, 틀리면 복기 질문
  python analysis/son/son.py 복기 20261203-01 --text "…"
  python analysis/son/son.py 매주(Brier·닮음 포함) / 매월 / 승인 교훈-001 --text "교훈 문장"
  python analysis/son/son.py 기억 / 회상 --text "…" / 보기 20261203-01
  python analysis/son/son.py 묶기 / 채점반영 --file 채점.json      (이 방)
  python analysis/son/son.py 드라이브받기 / 드라이브올리기         (깃허브 자동화)

  공통: --prices 가격.csv (견본 시험용. 없으면 드라이브 가격10년_종가), 상자 위치는 SON_HOME
"""
import argparse
import json
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import interview as I  # noqa: E402
import memory as M  # noqa: E402
import prices as P  # noqa: E402
import reflect as F  # noqa: E402
import store as S  # noqa: E402


def _text(a):
    if getattr(a, "file", None):
        import hwp
        return hwp.read_any(a.file)   # txt·hwp·hwpx 모두
    if getattr(a, "text", None):
        return a.text
    return sys.stdin.read()


def main():
    ap = argparse.ArgumentParser(description="손기자님")
    ap.add_argument("일", choices=["받기", "asker검색어", "asker자료", "asker질문", "asker보기", "asker받기", "기록", "결론", "근거", "기준제안", "기준승인", "기준", "판정", "헌장", "헌장제안", "헌장승인", "점수판", "성장", "인사이트", "검토", "매일", "복기", "매주", "매월", "승인", "기억", "회상", "보기",
                                     "묶기", "채점반영", "드라이브받기", "드라이브올리기", "원문기억", "원문회상"])
    ap.add_argument("번호", nargs="?")
    ap.add_argument("--file")
    ap.add_argument("--text")
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d"))
    ap.add_argument("--parent")
    ap.add_argument("--asof")
    ap.add_argument("--prices")
    ap.add_argument("--who", default="클로드")
    ap.add_argument("--done")
    ap.add_argument("--분야", default="")        # World News·Market News·Company News·Etc (대표님이 정함)
    ap.add_argument("--쪽", default="클로드")      # asker: 제미나이·클로드
    ap.add_argument("--이유", default="")        # 대표님이 기사를 올린 이유
    a = ap.parse_args()
    S.ensure()

    if a.일 == "받기":
        import verbatim as V
        V.remember("대표님(올린 글)", _text(a), a.file or "")   # 12/4: 올린 글 전문 그대로
        c = I.intake(_text(a), a.date, parent=a.parent, field=a.분야, why=a.이유)
        print(f"손기자님: 기사를 {c.id}번 카드로 받았습니다(논의중).\n")
        print(I.recall_text(c))
    elif a.일 == "asker검색어":   # 제미나이가 자기 검색어를 만듦
        import asker as A
        js = A.queries(a.번호)
        print(json.dumps(js, ensure_ascii=False, indent=1) if js else "asker: 제미나이가 답하지 않았습니다.")
    elif a.일 == "asker자료":     # 검색 결과 원문 발췌(쪽마다 따로)
        import asker as A
        have = A.add_sources(a.번호, a.쪽, json.load(open(a.file, encoding="utf-8")))
        print(f"asker: {a.쪽} 쪽 자료 {len(have)}건")
    elif a.일 == "asker질문":     # 제미나이는 코드가 부름, 클로드는 --file
        import asker as A
        qs = A.set_claude(a.번호, json.load(open(a.file, encoding="utf-8"))) if a.쪽 == "클로드" else A.ask_gemini(a.번호)
        print(f"asker: {a.쪽} 질문 {len(qs or [])}개")
    elif a.일 == "원문기억":     # 받는곳·대화의 대표님 글 전문을 원문 기억에 (12/4)
        import verbatim as V
        print(f"손기자님: 대표님 글 {V.sync()}건을 원문 그대로 기억했습니다(전체 {len(V.all_items())}건).")
    elif a.일 == "원문회상":     # --text 질문 → 가까운 대표님 글 전문 그대로
        import verbatim as V
        print(V.show(V.recall(_text(a))))
    elif a.일 == "asker받기":     # 자동화가 만든 제미나이 쪽 결과(asker_제미나이.json)
        import asker as A
        A.receive(a.번호, json.load(open(a.file, encoding="utf-8")))
        print(f"asker: {a.번호} 제미나이 쪽 결과를 그대로 받았습니다.")
    elif a.일 == "asker보기":
        import asker as A
        t = A.show(a.번호)
        if a.text == "기록":
            I.log(a.번호, "asker", t)
        print(t)
    elif a.일 == "기록":
        I.log(a.번호, a.who, _text(a))
        print(f"손기자님: {a.번호}번 대화에 {a.who} 글을 원문 그대로 남겼습니다.")
    elif a.일 == "결론":
        print(I.conclude(a.번호, json.load(open(a.file, encoding="utf-8")), a.prices))
        print()
        print(I.show(S.get(a.번호)))
    elif a.일 == "근거":          # Halawi 2024: 클로드가 찾고 관련도 매긴 근거.json → 4 이상만 카드로
        import forecast as FC
        kept, dropped = FC.add_evidence(a.번호, FC.load_json(a.file))
        print(f"손기자님: {a.번호}번 근거 {len(kept)}장 넣음, {len(dropped)}건 버림(관련도 4 미만·중복).")
        print("\n".join("  " + x for x in kept + [f"버림 {d}" for d in dropped]))
    elif a.일 == "기준제안":      # 검증 기준(Good Judgment 판정 기준) 제안 → 대표님 OK 대기
        import criteria as C
        import forecast as FC
        print(C.propose(a.번호, FC.load_json(a.file)))
    elif a.일 == "기준승인":
        import criteria as C
        print(C.approve(a.번호))
    elif a.일 == "기준":
        import criteria as C
        print(C.table(a.번호) or "손기자님: 검증 기준이 없습니다.")
    elif a.일 == "판정":          # 사건형 기준: 대표님 판정
        import criteria as C
        print(C.judge(a.번호, a.text or ""))
    elif a.일 == "헌장":
        import charter as H
        print(H.current() or "손기자님: 아직 승인된 스타일 헌장이 없습니다.")
    elif a.일 == "헌장제안":
        import charter as H
        print(H.propose(_text(a)))
    elif a.일 == "헌장승인":
        import charter as H
        print(H.approve(a.text or (open(a.file, encoding="utf-8").read() if a.file else None)))
    elif a.일 == "점수판":
        import forecast as FC
        print(FC.scoreboard(P.load(a.prices)))
    elif a.일 == "성장":           # 성장 일지(대표님 12/3 16:05) — 번호 없으면 오늘, --date로 날짜
        import growth as G
        print(G.report(a.번호 or a.date))
    elif a.일 == "인사이트":
        import insights as X
        print(X.approve(_text(a)))
    elif a.일 == "검토":
        import insights as X
        if a.done:
            X.mark_reviewed([x.strip() for x in a.done.split(",") if x.strip()])
            print("손기자님: 검토 끝으로 적었습니다.")
        else:
            print(X.review_material()[0])
    elif a.일 == "매일":
        px = P.load(a.prices)
        out = F.daily(px, a.asof)
        for cid, fb in M.feedback_due(px, a.asof):     # FinMem 되먹임(7거래일)
            out.append(f"손기자님: {cid} 7거래일 되먹임 {fb:+d} → 그때 떠올린 기억의 중요도에 반영했습니다.")
        for i, frm, to in M.step(a.asof):               # FinMem 하루 걸음(감쇠·층 옮김)
            out.append(f"손기자님: 기억 {i} {frm} 층 → {to}" + (" (원래 코드는 지움, 여기서는 쉼 표시만)" if to == "쉼" else " 층"))
        import bricks as B
        for cid in B.backfill(a.prices):               # 이 방에서 못 채운 레드브릭스·그날 자료
            out.append(f"손기자님: {cid} 레드브릭스·그날 자료를 기준일 값으로 채웠습니다.")
        import criteria as C
        out += C.grade(px, a.asof)                       # 검증 기준 채점(마감된 것)
        import forecast as FC
        FC.scoreboard(px)                               # Brier·닮음 → 점수판.json(홈페이지가 읽음)
        import growth as G
        out.append(G.report())                          # 성장 일지: 오늘 배운 것·달라진 것(홈페이지 News Room)
        print("\n\n".join(out) or "손기자님: 오늘은 기간이 찬 예상이 없습니다.")
    elif a.일 == "복기":
        print(F.review(a.번호, _text(a)))
    elif a.일 == "매주":
        print(F.weekly(a.asof, P.load(a.prices)))
    elif a.일 == "매월":
        print("\n\n".join(F.monthly(P.load(a.prices), a.asof)) or "손기자님: 교훈 후보를 만들 만큼 쌓인 사건 종류가 아직 없습니다.")
    elif a.일 == "승인":
        print(F.approve(a.번호, a.text or ""))
    elif a.일 == "기억":
        M.sync()
        print(M.table())
    elif a.일 == "회상":
        tmp = S.Card({"번호": "회상", "층": "뉴스", "제목": _text(a)[:200]}, body=f"[사실]\n{_text(a)}")
        for layer, score, sim, o in M.query(tmp):
            print(f"[{layer} 층] {o.id} {o.get('날짜', '')} {o.get('제목', '')} (점수 {score:.2f}, 유사도 {sim:.2f}) 결과: {o.get('결과', '검증 전')}")
    elif a.일 == "묶기":        # 이 방: 드라이브에 올릴 입력 묶음
        import sync
        print(sync.snapshot(a.file or "/mnt/project-files/손기자님_올림"))
    elif a.일 == "채점반영":    # 이 방: 자동화가 올린 채점.json
        import sync
        print(f"손기자님: 카드 {sync.apply_scores(json.load(open(a.file, encoding='utf-8')))}장에 채점 결과를 반영했습니다.")
    elif a.일 == "드라이브받기":
        import sync
        sync.pull()
    elif a.일 == "드라이브올리기":
        import sync
        sync.push()
    elif a.일 == "보기":
        c = S.get(a.번호)
        print(c.text())
        print("[연결]")
        for o, rel, why in S.neighbors(c.id):
            print(f"  {rel} → {o}  {why}")


if __name__ == "__main__":
    main()
