"""홈페이지 'News Room' 화면(HTML) — 손기자님 상자를 그대로 보여 줌. 계산 없음, 읽기만.
의장 원칙: 글씨 크게, 줄 간격 넉넉히, 그래프·숫자 먼저, 단순 나열 금지(카드마다 접어 둠)."""
import html
import os
import re

import prices as P
import store as S

CSS = """<style>
.nr{font-size:1.08rem;line-height:1.75;color:#1f2937}
.nr h4{font-size:1.25rem;margin:18px 0 8px}
.nr .score{display:flex;gap:14px;flex-wrap:wrap;margin:6px 0 14px}
.nr .score div{border:1px solid #e5e7eb;border-radius:12px;padding:10px 16px;background:#fafaf9}
.nr .score b{font-size:1.5rem;color:#a0412d}
.nr details{border:1px solid #e5e7eb;border-radius:12px;margin:10px 0;padding:10px 16px;background:#fff}
.nr summary{cursor:pointer;font-weight:700}
.nr .meta{color:#6b7280;font-weight:400;font-size:0.95rem}
.nr .tag{display:inline-block;border-radius:999px;padding:0 10px;margin-right:6px;font-size:0.85rem;background:#f3f4f6}
.nr .tag.ok{background:#dcfce7}.nr .tag.no{background:#fee2e2}.nr .tag.wait{background:#fef9c3}
.nr pre{white-space:pre-wrap;font-family:inherit;margin:4px 0 10px;background:#f9fafb;border-radius:8px;padding:8px 12px}
.nr .lbl{font-weight:700;margin-top:8px}
</style>"""


def _e(x):
    return html.escape(str(x or ""))


def _names(v):
    nm = P.names()
    return ", ".join(nm.get(t.strip(), t.strip()) for t in (v or "").split(",") if t.strip())


def _sum(col):
    hit = tot = 0
    for c in S.cards("사례"):
        for a, b in re.findall(r"(\d+)개 맞음 / (\d+)개", c.get(col, "")):
            hit, tot = hit + int(a), tot + int(b)
    return hit, tot


def page():
    cs = sorted(S.cards("뉴스") + S.cards("사례"), key=lambda c: (c.get("날짜", ""), c.id), reverse=True)
    me, ai = _sum("결과"), _sum("손기자님결과")
    out = [CSS, "<div class='nr'>",
           "<div class='score'>"
           f"<div>카드<br><b>{len(cs)}</b>장</div>"
           f"<div>채점 끝난 사례<br><b>{len(S.cards('사례'))}</b>장</div>"
           f"<div>대표님 예상(20거래일)<br><b>{me[0]}</b> / {me[1]}개 맞음</div>"
           f"<div>손기자님 자기 예상<br><b>{ai[0]}</b> / {ai[1]}개 맞음</div></div>"]
    lessons = [L for L in S.cards("교훈") if L.get("상태") == "승인"]
    if lessons:
        out.append("<h4>승인된 교훈</h4>")
        for L in lessons:
            out.append(f"<details><summary>{_e(L.id)} · {_e(L.get('사건종류'))}</summary>"
                       f"<pre>{_e(L.section('교훈 초안'))}</pre><div class='lbl'>숫자(코드 계산)</div><pre>{_e(L.section('숫자(코드 계산)'))}</pre></details>")
    out.append("<h4>뉴스 카드 (최근 것 먼저, 눌러서 펼침)</h4>")
    for c in cs:
        st = c.get("상태", "")
        cls = "wait" if st in ("질문중", "검증대기") else ("no" if st == "복기대기" else "ok")
        res = c.get("결과") or "채점 전"
        out.append(f"<details><summary><span class='tag {cls}'>{_e(st)}</span>{_e(c.get('제목'))} "
                   f"<span class='meta'>· {_e(c.get('날짜'))} · {_e(c.get('출처'))} · {_e(c.id)}번</span></summary>")
        out.append(f"<div class='lbl'>대표님 판단</div><pre>관련: {_e(_names(c.get('관련')))} / 방향: {_e(c.get('방향'))}\n"
                   f"이유: {_e(c.get('대표님이유'))}" + (f"\n가격 목표: {_e(c.get('가격목표'))}" if c.get("가격목표") else "") + "</pre>")
        if c.get("손기자님관련"):
            out.append(f"<div class='lbl'>손기자님 자기 예상 (기사만 읽고)</div><pre>관련: {_e(_names(c.get('손기자님관련')))} / "
                       f"방향: {_e(c.get('손기자님방향'))}\n이유: {_e(c.get('손기자님이유'))}</pre>")
        out.append(f"<div class='lbl'>채점</div><pre>대표님: {_e(res)}\n손기자님: {_e(c.get('손기자님결과') or '채점 전')}</pre>")
        for sec in ("결과", "손기자님 예상 결과", "복기", "사실", "대표님 의견(원문 그대로)", "손기자님 의견", "확인 결과(12/3 클로드 조사, 출처 표시)", "대표님 생각"):
            t = c.section(sec)
            if t:
                out.append(f"<div class='lbl'>{_e(sec)}</div><pre>{_e(t)}</pre>")
        rel = S.neighbors(c.id)
        if rel:
            out.append("<div class='lbl'>연결된 카드</div><pre>" + _e("\n".join(f"{r} → {o}  {w}" for o, r, w in rel)) + "</pre>")
        out.append("</details>")
    if not cs:
        out.append("<p>아직 카드가 없습니다. 대표님 기사를 기다립니다.</p>")
    out.append("</div>")
    return "".join(out)


def page_from_zip(raw):
    """드라이브 상자.zip(bytes) → 임시 폴더에 풀어 화면 만들기."""
    import tempfile
    import zipfile
    import io
    d = tempfile.mkdtemp(prefix="son_")
    zipfile.ZipFile(io.BytesIO(raw)).extractall(d)
    old = S.HOME
    S.HOME = d
    try:
        return page()
    finally:
        S.HOME = old
