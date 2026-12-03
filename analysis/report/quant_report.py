"""5. 퀀트센터 A4 보고서 — 22개 모델(analysis/quant/quant.py)이 관심 종목마다 따로 낸 판정과 2019년 이후 검증.
판정·검증 파일은 analysis/quant/run.py가 드라이브 2_quant에 남긴 것을 읽기만 함. 모델끼리 합치지 않음.
"""
import a4
import drive as DR
import quant as QUANT
from watchlist import KR, US

COL = {"매수": "#b91c1c", "매도": "#1d4ed8", "중립": "#6b7280"}


def make(D, when, path):
    T, V = QUANT.read(DR.call, "퀀트판정.csv"), QUANT.read(DR.call, "퀀트검증.csv")
    day = T["기준일"].max() if T is not None and len(T) else "자료 없음"
    pg = a4.Page(5, "5. 퀀트센터", f"{when} 보고서 · 22개 모델 따로 판정 · 기준일 {day}")
    done = QUANT.DONE
    if T is None or T.empty:
        pg.empty(["오늘 판정 자료가 없습니다 (드라이브 2_quant/퀀트판정.csv)."])
        return pg.save(path)

    pg.section(f"① 관심 종목 판정 (구현 {len(done)}개 모델: " + " ".join(q[1:] for q in done) + ")")
    head = ["종목"] + [q[1:] for q in done] + ["매수", "매도"]
    rows, styles = [], []
    for t, nm in US + KR:
        g = T[T["종목"] == t].set_index("모델")
        if g.empty:
            continue
        js = [g.at[q, "판정"] if q in g.index else "" for q in done]
        rows.append([nm] + js + [str(js.count("매수")), str(js.count("매도"))])
        styles.append([None] + [dict(color=COL.get(j, a4.GREY), weight="bold" if j != "중립" else "normal") for j in js]
                      + [dict(color=COL["매수"], weight="bold"), dict(color=COL["매도"], weight="bold")])
    pg.table(head, rows, [1.25] + [0.5] * len(done) + [0.45, 0.45], gap=0.17, styles=styles)

    pg.section("② 검증 (2019년 이후, 달마다 다음 21거래일 기준 대비 초과수익)")
    vr = []
    for q in done:
        line = [q, QUANT.NAME[q]]
        for mk in ("미국", "한국"):
            r = V[(V["모델"] == q) & (V["시장"] == mk)] if V is not None and len(V) else []
            if len(r):
                r = r.iloc[0]
                line.append((f"t {r['IC t값']:.2f} · " if r["IC t값"] == r["IC t값"] else "")
                            + (f"{r['적중률%']:.1f}% · " if r["적중률%"] == r["적중률%"] else "") + r["통과"])
            else:
                line.append("검증 전")
        vr.append(line)
    pg.table(["번호", "모델", "미국 (IC t값 · 적중률 · 결과)", "한국"], vr, [0.6, 2.3, 2.4, 2.4], gap=0.17)

    pg.section("③ 기준과 출처")
    pg.para("횡단면 모델은 같은 시장 안 순위 상위 1/3 매수·하위 1/3 매도, 시계열 모델(Q02·Q06·Q08)은 논문의 부호 규칙. "
            "통과 = IC 평균 t값 2 이상 그리고 적중률 50% 초과. 준비 중: " + " ".join(q[1:] for q, *_ in QUANT.MODELS if q not in done)
            + " (딥러닝·강화학습, 공개 코드로 학습 예정).", gap=0.24)
    pg.foot("계산: analysis/quant/quant.py·run.py (깃허브). 모델 정의는 각 논문 그대로, AI 해석 없음.")
    return pg.save(path)
