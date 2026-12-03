"""홈페이지 'News Room' 화면(HTML) — '손기자님은 얼마나 컸나' (대표님 12/3 10:20 게임 형식).
계산 없음, 상자에 있는 숫자를 세어 보여 주기만. 레벨 기준만 제안(대표님 허락 필요, LEVELS 아래 설명).
게임화 틀: Werbach·Hunter(2012) 'For the Win'의 점수·배지·단계(PBL) — 점수=채점 끝난 사례, 배지=공부한 연구, 단계=진화 단계.
"""
import html
import json
import os
import re

import prices as P
import store as S

# 레벨 = 채점이 끝난(검증된) 사례 수. 문턱은 대략 3배씩(제안, 대표님 허락 필요). 이름은 신문사 직급.
LEVELS = [(0, "수습기자"), (1, "기자"), (3, "차장"), (10, "부장"), (30, "논설위원"), (100, "편집국장"), (300, "주필")]

# 공부한 연구 = 코드에 실제로 들어간 것만(배지). 잠김 = 아직 안 들어감.
STUDY = [
    ("제텔카스텐", "Luhmann 카드 상자", "2026-12-03", "카드 한 장 한 생각, 번호, 연결, 입구 카드", "store.py", True),
    ("사건 연구 채점", "MacKinlay 1997", "2026-12-03", "뉴스 뒤 시장 대비 초과 수익으로 맞음·틀림", "verify.py", True),
    ("층 기억", "FinMem 2024 (공개 코드)", "2026-12-03", "얕은·중간·깊은·되돌아보기 층, 잊기와 층 옮기기", "memory.py", True),
    ("인사이트 점수", "ExpeL 2024 (공개 코드)", "2026-12-03", "인사이트에 더하기·고치기·찬성·빼기 점수", "insights.py", True),
    ("복기", "Reflexion 2023", "2026-12-03", "틀린 판단을 글로 반성해 다음에 씀", "reflect.py", True),
    ("기술적 분석", "레드브릭스 차트 C01~C13", "2026-12-03", "관련 종목 숫자와 강함·약함", "bricks.py", True),
    ("스스로 기사 찾기", "단계 3", "", "카드가 충분히 쌓이고 대표님이 기준을 정하시면 열림", "", False),
    ("판단 훈련", "STaR 2022", "", "맞은 판단의 이유로 모델을 훈련(단계 4)", "", False),
]
STAGES = ["1. 대표님 결론 카드 쌓기·채점·복기·층 기억", "2. 인사이트 점수 관리(ExpeL)",
          "3. 스스로 기사 찾아 1차 의견(대표님 검수)", "4. 맞은 판단으로 훈련(STaR)"]

CSS = """<style>
.nr{font-size:1.08rem;line-height:1.75;color:#1f2937;--brick:#a0412d;--brick2:#c8664f;--soft:#fbf3ef}
.nr h4{font-size:1.25rem;margin:22px 0 8px}
.nr .hero{display:flex;gap:20px;align-items:center;flex-wrap:wrap;background:linear-gradient(135deg,#7a2f20,#a0412d 60%,#c8664f);
 color:#fff;border-radius:18px;padding:20px 22px}
.nr .face{width:132px;height:150px;flex:none;display:flex;align-items:center;justify-content:center;
 }
.nr .lv{font-size:0.95rem;opacity:.9}.nr .nm{font-size:1.7rem;font-weight:800;margin:2px 0}
.nr .xp{background:#ffffff40;border-radius:999px;height:14px;width:min(420px,70vw);overflow:hidden;margin-top:6px}
.nr .xp i{display:block;height:100%;background:#ffe7a3}
.nr .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-top:14px}
.nr .stat{border:1px solid #ecd9d2;border-radius:14px;padding:12px 16px;background:var(--soft)}
.nr .stat b{font-size:1.6rem;color:var(--brick)}.nr .stat small{display:block;color:#6b7280}
.nr .bar{background:#eee;border-radius:999px;height:8px;margin-top:6px;overflow:hidden}.nr .bar i{display:block;height:100%;background:var(--brick2)}
.nr .badges{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}
.nr .badge{border-radius:14px;padding:12px 14px;border:2px solid var(--brick);background:#fff}
.nr .badge.lock{border:2px dashed #cbd5e1;color:#94a3b8;background:#f8fafc}
.nr .badge .t{font-weight:800}.nr .badge .s{font-size:.9rem;color:#6b7280}
.nr .grow{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.nr .grow .g{border-radius:14px;padding:8px;text-align:center;background:#a0412d22;opacity:.45}.nr .grow .g.on{background:#a0412d;color:#fff;opacity:1}
.nr .grow .g.on .note{color:#ffe7d6}.nr .grow svg{width:100px;height:114px}
.nr .stages{display:flex;gap:8px;flex-wrap:wrap}.nr .stg{flex:1 1 200px;border-radius:12px;padding:10px 12px;background:#f3f4f6;color:#6b7280}
.nr .stg.on{background:var(--brick);color:#fff;font-weight:700}
.nr .quest{border-left:4px solid var(--brick);padding:4px 12px;margin:8px 0;background:#fff}
.nr .quest.ok{border-color:#16a34a}.nr .quest.no{border-color:#dc2626}.nr .quest.wait{border-color:#eab308}
.nr .ins{display:flex;gap:10px;align-items:flex-start;margin:8px 0}.nr .pt{min-width:54px;text-align:center;border-radius:10px;background:var(--brick);color:#fff;font-weight:800}
.nr details{border:1px solid #e5e7eb;border-radius:12px;margin:10px 0;padding:10px 16px;background:#fff}
.nr summary{cursor:pointer;font-weight:700}.nr .meta{color:#6b7280;font-weight:400;font-size:0.95rem}
.nr pre{white-space:pre-wrap;font-family:inherit;margin:4px 0 10px;background:#f9fafb;border-radius:8px;padding:8px 12px}
.nr .lbl{font-weight:700;margin-top:8px}.nr .note{color:#6b7280;font-size:.92rem}
</style>"""


def avatar(lv):
    """손기자님 캐릭터(SVG). 레벨이 오르면 장비가 늘어남: 0 수습(메모장) → 1 기자 모자·PRESS → 3 넥타이 → 5 금 만년필, 별 = 레벨."""
    hat = ("<path d='M28 52 Q66 30 104 52 L96 56 Q66 44 36 56Z' fill='#3b2a24'/>"
           "<path d='M40 50 Q42 22 66 22 Q90 22 92 50Z' fill='#4a342c'/>"
           "<rect x='41' y='42' width='50' height='8' fill='#a0412d'/>"
           "<rect x='56' y='40' width='20' height='11' rx='2' fill='#fff7e6'/>"
           "<text x='66' y='48.5' font-size='6.5' text-anchor='middle' font-family='Arial' font-weight='700' fill='#a0412d'>PRESS</text>") if lv >= 1 else \
          "<path d='M42 58 Q44 30 66 30 Q88 30 90 58 Q84 44 66 42 Q48 44 42 58Z' fill='#2b211d'/>"
    tie = "<path d='M66 112 L60 122 L66 146 L72 122Z' fill='#a0412d'/>" if lv >= 3 else ""
    pen = "#d4a62a" if lv >= 5 else "#1f2937"
    stars = "".join(f"<text x='{18 + i * 14}' y='16' font-size='13' fill='#ffe7a3'>★</text>" for i in range(min(lv, 7)))
    return ("<svg viewBox='0 0 132 150' width='132' height='150' role='img' aria-label='손기자님'>"
            "<circle cx='66' cy='84' r='62' fill='#ffffff22'/>"
            # 몸(트렌치코트)
            "<path d='M22 150 Q24 112 66 106 Q108 112 110 150Z' fill='#d8c3a5'/>"
            "<path d='M66 106 L50 150 L36 150 Q38 118 52 110Z' fill='#c7ad8a'/><path d='M66 106 L82 150 L96 150 Q94 118 80 110Z' fill='#c7ad8a'/>"
            "<path d='M58 108 L66 118 L74 108Z' fill='#fff'/>" + tie +
            # 얼굴
            "<rect x='58' y='92' width='16' height='16' rx='6' fill='#f1c9a5'/>"
            "<ellipse cx='66' cy='72' rx='24' ry='27' fill='#f6d5b5'/>"
            "<ellipse cx='42' cy='74' rx='4' ry='6' fill='#f1c9a5'/><ellipse cx='90' cy='74' rx='4' ry='6' fill='#f1c9a5'/>"
            # 안경·눈·입
            "<circle cx='56' cy='72' r='8' fill='none' stroke='#2b211d' stroke-width='2.2'/>"
            "<circle cx='77' cy='72' r='8' fill='none' stroke='#2b211d' stroke-width='2.2'/>"
            "<line x1='64' y1='72' x2='69' y2='72' stroke='#2b211d' stroke-width='2.2'/>"
            "<circle cx='56' cy='73' r='2.2' fill='#2b211d'/><circle cx='77' cy='73' r='2.2' fill='#2b211d'/>"
            "<path d='M58 87 Q66 93 74 87' fill='none' stroke='#8a4b3a' stroke-width='2.2' stroke-linecap='round'/>"
            "<path d='M50 62 Q56 59 62 62' stroke='#2b211d' stroke-width='2' fill='none'/><path d='M71 62 Q77 59 83 62' stroke='#2b211d' stroke-width='2' fill='none'/>"
            + hat +
            # 수첩과 펜
            "<rect x='86' y='118' width='26' height='30' rx='3' fill='#fff7e6' stroke='#a0412d' stroke-width='2'/>"
            "<line x1='90' y1='127' x2='108' y2='127' stroke='#c7ad8a' stroke-width='1.5'/><line x1='90' y1='133' x2='108' y2='133' stroke='#c7ad8a' stroke-width='1.5'/>"
            "<line x1='90' y1='139' x2='102' y2='139' stroke='#c7ad8a' stroke-width='1.5'/>"
            f"<line x1='78' y1='146' x2='96' y2='120' stroke='{pen}' stroke-width='4' stroke-linecap='round'/>"
            + stars + "</svg>")


def _e(x):
    return html.escape(str(x or ""))


def _names(v):
    nm = P.names()
    return ", ".join(nm.get(t.strip(), t.strip()) for t in (v or "").split(",") if t.strip())


def _hits():
    hit = tot = 0
    for c in S.cards("사례"):
        for a, b in re.findall(r"(\d+)개 맞음 / (\d+)개", c.get("결과", "")):
            hit, tot = hit + int(a), tot + int(b)
    return hit, tot


def _memory():
    fp = S.path("기억.json")
    m = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {"기억": {}}
    cnt = {}
    for r in m["기억"].values():
        k = "쉼" if r.get("쉼") else r["층"]
        cnt[k] = cnt.get(k, 0) + 1
    return cnt


def stats():
    cases = S.cards("사례")
    news = S.cards("뉴스")
    graded = len([c for c in cases if c.get("결과")])
    lv = max(i for i, (n, _) in enumerate(LEVELS) if graded >= n)
    nxt = LEVELS[lv + 1][0] if lv + 1 < len(LEVELS) else None
    ins = [c for c in S.cards("인사이트") if c.get("상태") == "살아 있음"]
    return {"graded": graded, "lv": lv, "title": LEVELS[lv][1], "next": nxt, "cards": len(cases) + len(news),
            "hits": _hits(), "reviews": len([c for c in cases if c.section("복기")]),
            "insights": ins, "lessons": [L for L in S.cards("교훈") if L.get("상태") == "승인"], "mem": _memory(),
            "talks": len([f for f in os.listdir(S.path("대화")) if f.endswith(".txt")]) if os.path.isdir(S.path("대화")) else 0}


def page():
    s = stats()
    h, t = s["hits"]
    pct = f"{h / t:.0%}" if t else "–"
    prev = LEVELS[s["lv"]][0]
    xp = 100 if s["next"] is None else int(100 * (s["graded"] - prev) / max(1, s["next"] - prev))
    mem = s["mem"]
    stage = 2 if s["insights"] else 1
    out = [CSS, "<div class='nr'>",
           f"<div class='hero'><div class='face'>{avatar(s['lv'])}</div><div>"
           f"<div class='lv'>레벨 {s['lv']} · {_e(s['title'])}</div><div class='nm'>손기자님</div>"
           f"<div class='lv'>채점이 끝난 사례 {s['graded']}장"
           + (f" · 다음 레벨({_e(LEVELS[s['lv'] + 1][1])})까지 {s['next'] - s['graded']}장" if s["next"] is not None else "") + "</div>"
           f"<div class='xp'><i style='width:{xp}%'></i></div></div></div>",
           "<div class='stats'>"
           f"<div class='stat'><small>판단력 (20거래일 맞음)</small><b>{pct}</b> <span class='meta'>{h} / {t}개</span>"
           f"<div class='bar'><i style='width:{(100 * h / t) if t else 0:.0f}%'></i></div></div>"
           f"<div class='stat'><small>경험 (카드 / 채점 끝남)</small><b>{s['cards']}</b> <span class='meta'>/ {s['graded']}장</span></div>"
           f"<div class='stat'><small>기억 (얕은·중간·깊은·되돌아보기)</small><b>{mem.get('얕은', 0)}·{mem.get('중간', 0)}·{mem.get('깊은', 0)}·{mem.get('되돌아보기', 0)}</b>"
           f"<span class='meta'> 쉼 {mem.get('쉼', 0)}</span></div>"
           f"<div class='stat'><small>통찰 (살아 있는 인사이트 / 점수 합)</small><b>{len(s['insights'])}</b>"
           f" <span class='meta'>/ {sum(int(c.get('점수', 0)) for c in s['insights'])}점</span></div>"
           f"<div class='stat'><small>반성 (복기)</small><b>{s['reviews']}</b><span class='meta'> 번</span></div>"
           f"<div class='stat'><small>지혜 (승인된 교훈)</small><b>{len(s['lessons'])}</b><span class='meta'> 개</span></div>"
           "</div>",
           "<h4>진화 단계</h4><div class='stages'>"
           + "".join(f"<div class='stg{' on' if i < stage else ''}'>{_e(x)}</div>" for i, x in enumerate(STAGES)) + "</div>",
           "<h4>자라는 모습</h4><div class='grow'>"
           + "".join(f"<div class='g{' on' if s['lv'] >= l else ''}'>{avatar(l)}<div>레벨 {l}+ · {_e(LEVELS[l][1])}<br><span class='note'>{_e(w)}</span></div></div>"
                     for l, w in ((0, "메모장"), (1, "기자 모자·PRESS"), (3, "넥타이"), (5, "금 만년필"))) + "</div>",
           "<h4>공부한 것 (배지)</h4><div class='badges'>"
           + "".join(f"<div class='badge{'' if ok else ' lock'}'><div class='t'>{'🏅' if ok else '🔒'} {_e(n)}</div>"
                     f"<div class='s'>{_e(src)}{(' · ' + _e(d)) if d else ''}</div><div>{_e(what)}</div></div>"
                     for n, src, d, what, _, ok in STUDY) + "</div>"]
    out.append("<h4>인사이트 도감 (점수 높은 순)</h4>")
    if s["insights"]:
        for c in sorted(s["insights"], key=lambda c: -int(c.get("점수", 0))):
            out.append(f"<div class='ins'><div class='pt'>{_e(c.get('점수'))}</div><div>{_e(c.section('인사이트'))}"
                       f"<div class='note'>{_e(c.id)} · {_e(c.section('점수 기록').splitlines()[-1] if c.section('점수 기록') else '')}</div></div></div>")
    else:
        out.append("<p class='note'>아직 승인된 인사이트가 없습니다. 기사를 두고 대표님과 논의한 뒤 승인하시면 여기에 쌓입니다.</p>")
    out.append("<h4>취재 기록 (최근 것 먼저)</h4>")
    cs = sorted(S.cards("뉴스") + S.cards("사례"), key=lambda c: (c.get("날짜", ""), c.id), reverse=True)
    for c in cs:
        st = c.get("상태", "")
        res = c.get("결과", "")
        cls = "no" if st == "복기대기" else ("ok" if res and re.match(r"[1-9]", res) else "wait")
        out.append(f"<details class='quest {cls}'><summary>{_e(c.get('제목'))} <span class='meta'>· {_e(c.get('날짜'))} · {_e(st)}"
                   f"{(' · ' + _e(res)) if res else ''}</span></summary>")
        out.append(f"<div class='lbl'>손기자님 판단</div><pre>관련: {_e(_names(c.get('관련')))} / 방향: {_e(c.get('방향'))}\n"
                   f"이유: {_e(c.get('이유'))}" + (f"\n가격 목표: {_e(c.get('가격목표'))}" if c.get("가격목표") else "") + "</pre>")
        for sec in ("결과", "복기", "사실", "레드브릭스 차트"):
            if c.section(sec):
                out.append(f"<div class='lbl'>{_e(sec)}</div><pre>{_e(c.section(sec))}</pre>")
        rel = S.neighbors(c.id)
        if rel:
            out.append("<div class='lbl'>연결된 카드</div><pre>" + _e("\n".join(f"{r} → {o}  {w}" for o, r, w in rel)) + "</pre>")
        out.append("</details>")
    if not cs:
        out.append("<p class='note'>아직 기사가 없습니다.</p>")
    out.append("<p class='note'>레벨 = 채점이 끝난 사례 수(문턱 1·3·10·30·100·300, 제안 — 대표님 허락 필요). "
               "숫자는 모두 상자에서 센 것이고 AI가 매기지 않습니다.</p></div>")
    return "".join(out)


def page_from_zip(raw):
    """드라이브 상자.zip(bytes) → 임시 폴더에 풀어 화면 만들기."""
    import io
    import tempfile
    import zipfile
    d = tempfile.mkdtemp(prefix="son_")
    zipfile.ZipFile(io.BytesIO(raw)).extractall(d)
    old = S.HOME
    S.HOME = d
    try:
        return page()
    finally:
        S.HOME = old
