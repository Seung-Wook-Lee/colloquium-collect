"""손기자님 — 대표님 뉴스 보조. 실행 창구 하나.

  python analysis/son/son.py 받기 --file 기사.txt(또는 .hwp·.hwpx) [--date 20261203] [--parent 20261203-01]
        기사를 카드로 만들고, 손기자님 의견·질문·관리 제안을 출력
  python analysis/son/son.py 답 20261203-01 --file 답.txt     (또는 --text "1) NVDA 2) 오름 …")
        대표님 답을 카드에 적고 연결
  python analysis/son/son.py 대화 [--date 20261203]
        터미널에서 기사 붙여 넣기 → 질문 → 답을 바로 주고받기
  python analysis/son/son.py 매일 [--asof 2026-12-31]     기간이 찬 예상 채점, 사례로 올림, 틀리면 복기 질문
  python analysis/son/son.py 복기 20261203-01 --text "…"
  python analysis/son/son.py 매주 / 매월 / 승인 교훈-001
  python analysis/son/son.py 인사이트 20261203-01 --text "1 승인, 2 버림"   손기자님 인사이트 후보 승인(되돌아보기 층)
  python analysis/son/son.py 의견 20261203-01                손기자님 의견·인사이트 후보·레드브릭스 차트 다시 쓰기
  python analysis/son/son.py 기억                           층 기억 표(FinMem: 층·중요도·최근성·접근 수)
  python analysis/son/son.py 회상 --text "새 뉴스 한 줄"     층마다 떠오르는 카드(FinMem 찾기)
  python analysis/son/son.py 보기 20261203-01               카드와 연결 보기

  python analysis/son/son.py 묶기 / 채점반영 --file 채점.json      (이 방)
  python analysis/son/son.py 드라이브받기 / 드라이브올리기         (깃허브 자동화)

  공통: --prices 가격.csv (견본 시험용. 없으면 드라이브 가격10년_종가), 상자 위치는 SON_HOME
"""
import argparse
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
    ap.add_argument("일", choices=["받기", "답", "대화", "매일", "복기", "매주", "매월", "승인", "인사이트", "의견", "기억", "회상", "보기",
                                     "묶기", "채점반영", "드라이브받기", "드라이브올리기"])
    ap.add_argument("번호", nargs="?")
    ap.add_argument("--file")
    ap.add_argument("--text")
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d"))
    ap.add_argument("--parent")
    ap.add_argument("--asof")
    ap.add_argument("--prices")
    ap.add_argument("--sample", action="store_true", help="견본 표시(대표님 판단 아님)")
    a = ap.parse_args()
    I._PRICES[0] = a.prices
    S.ensure()

    if a.일 == "받기":
        c, qs = I.intake(_text(a), a.date, parent=a.parent, sample=a.sample)
        print(I.render(c, qs))
    elif a.일 == "답":
        print(I.answer(a.번호, _text(a)))
    elif a.일 == "대화":
        print("손기자님: 기사를 붙여 넣고, 마지막 줄에 '끝'을 적어 주십시오.")
        body = []
        for line in sys.stdin:
            if line.strip() == "끝":
                break
            body.append(line)
        c, qs = I.intake("".join(body), a.date, sample=a.sample)
        print(I.render(c, qs))
        print("\n손기자님: 번호로 답해 주시고, 마지막 줄에 '끝'을 적어 주십시오.")
        ans = []
        for line in sys.stdin:
            if line.strip() == "끝":
                break
            ans.append(line)
        print(I.answer(c.id, "".join(ans)))
    elif a.일 == "매일":
        px = P.load(a.prices)
        out = F.daily(px, a.asof)
        for cid, fb in M.feedback_due(px, a.asof):     # FinMem 되먹임(7거래일)
            out.append(f"손기자님: {cid} 7거래일 되먹임 {fb:+d} → 그때 떠올린 기억의 중요도에 반영했습니다.")
        for i, frm, to in M.step(a.asof):               # FinMem 하루 걸음(감쇠·층 옮김)
            out.append(f"손기자님: 기억 {i} {frm} 층 → {to}" + (" (원래 코드는 지움, 여기서는 쉼 표시만)" if to == "쉼" else " 층"))
        print("\n\n".join(out) or "손기자님: 오늘은 기간이 찬 예상이 없습니다.")
    elif a.일 == "복기":
        print(F.review(a.번호, _text(a)))
    elif a.일 == "매주":
        print(F.weekly(a.asof))
    elif a.일 == "매월":
        print("\n\n".join(F.monthly(P.load(a.prices), a.asof)) or "손기자님: 교훈 후보를 만들 만큼 쌓인 사건 종류가 아직 없습니다.")
    elif a.일 == "승인":
        print(F.approve(a.번호, a.text or ""))
    elif a.일 == "인사이트":
        print(F.insight(a.번호, _text(a)))
    elif a.일 == "의견":
        print(I.refresh(a.번호))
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
        import json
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
