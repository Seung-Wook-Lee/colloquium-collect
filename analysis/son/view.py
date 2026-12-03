"""홈페이지 'News Room' 화면(HTML) — 맨 위 분야별 디렉토리(자료·인사이트), 아래 손기자님 프로필(게임 형식, 대표님 12/3 10:20·10:39).
계산 없음, 상자에 있는 숫자를 세어 보여 주기만. 레벨 기준만 제안(대표님 허락 필요, LEVELS 아래 설명).
게임화 틀: Werbach·Hunter(2012) 'For the Win'의 점수·배지·단계(PBL) — 점수=채점 끝난 사례, 배지=공부한 연구, 단계=진화 단계.
"""
import html
import json
import os
import re

import prices as P
import store as S

# 레벨 = 채점이 끝난(검증된) 사례 수. 문턱은 대략 3배씩(대표님 승인 12/3 10:35). 이름은 신문사 직급.
LEVELS = [(0, "수습기자"), (1, "기자"), (3, "차장"), (10, "부장"), (30, "논설위원"), (100, "편집국장"), (300, "주필")]

# 공부한 연구 = 코드에 실제로 들어간 것만(배지). 잠김 = 아직 안 들어감.
STUDY = [
    ("제텔카스텐", "Luhmann 카드 상자", "2026-12-03", "카드 한 장 한 생각, 번호, 연결, 입구 카드", "store.py", True),
    ("사건 연구 채점", "MacKinlay 1997", "2026-12-03", "뉴스 뒤 시장 대비 초과 수익으로 맞음·틀림", "verify.py", True),
    ("층 기억", "FinMem 2024 (공개 코드)", "2026-12-03", "얕은·중간·깊은·되돌아보기 층, 잊기와 층 옮기기", "memory.py", True),
    ("인사이트 점수", "ExpeL 2024 (공개 코드)", "2026-12-03", "인사이트에 더하기·고치기·찬성·빼기 점수", "insights.py", True),
    ("복기", "Reflexion 2023", "2026-12-03", "틀린 판단을 글로 반성해 다음에 씀", "reflect.py", True),
    ("기술적 분석", "레드브릭스 차트 C01~C13", "2026-12-03", "관련 종목 숫자와 강함·약함", "bricks.py", True),
    ("근거 찾기", "Halawi 2024 (공개 코드)", "2026-12-03", "기사마다 배경 자료를 찾아 관련도 4 이상만 근거 카드로", "forecast.py", True),
    ("확률로 말하기", "Good Judgment · Brier 1950", "2026-12-03", "오를 확률을 적고 기본 확률보다 잘 맞혔나 채점", "forecast.py", True),
    ("바깥 시각", "Tetlock 'Superforecasting' 2015", "2026-12-03", "같은 종류 사건의 지난 결과부터 봄", "forecast.py", True),
    ("스타일 헌장", "Constitutional AI 2022", "2026-12-03", "대표님 승인 원칙을 매 기사 첫머리에 읽음", "charter.py", True),
    ("반대 의견", "TradingAgents 2024", "2026-12-03", "찬성 이유와 반대 이유를 따로 씀", "interview.py", True),
    ("닮음 기록", "TwinVoice 2025", "2026-12-03", "1차 예상과 결론의 방향·종목 겹침", "forecast.py", True),
    ("원문 기억", "Park 2024 (1,000명 시뮬레이션)", "2026-12-03", "요약 대신 기사·대화 원문을 쌓음", "interview.py", True),
    ("스스로 기사 찾기", "단계 3", "", "카드가 충분히 쌓이고 대표님이 기준을 정하시면 열림", "", False),
    ("판단 훈련", "STaR 2022", "", "맞은 판단의 이유로 모델을 훈련(단계 4)", "", False),
]
# 분야 디렉토리(대표님 12/3 10:39). 카드 '분야' 칸 값 = 영어 이름. 비어 있으면 Etc(12/3 14:32 대표님 Others→Etc).
CATS = [("World News", "세계 정세·전쟁·정치"), ("Market News", "지수·금리·환율·원자재·수급"),
        ("Company News", "기업 실적·공시·경영진·제품"), ("Etc", "그 밖의 것")]

STAGES = ["1. 대표님 결론 카드 쌓기·채점·복기·층 기억", "2. 인사이트 점수 관리(ExpeL)",
          "3. 스스로 기사 찾아 1차 의견(대표님 검수)", "4. 맞은 판단으로 훈련(STaR)"]

CSS = """<style>
.nr{font-size:1.08rem;line-height:1.75;color:#1f2937;--brick:#a0412d;--brick2:#c8664f;--soft:#fbf3ef}
.nr h4{font-size:1.25rem;margin:22px 0 8px}
.nr .hero{display:flex;gap:20px;align-items:center;flex-wrap:wrap;background:linear-gradient(135deg,#7a2f20,#a0412d 60%,#c8664f);
 color:#fff;border-radius:18px;padding:20px 22px}
.nr .face{width:132px;height:160px;flex:none;display:flex;align-items:center;justify-content:center;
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
.nr .dirbar{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-bottom:12px}
.nr .dchip{display:block;text-decoration:none;color:inherit;border-radius:14px;padding:12px 14px;background:#a0412d;color:#fff}
.nr .dchip b{display:block;font-family:"Libre Baskerville",Georgia,serif;font-size:1.15rem}.nr .dchip span{font-size:.9rem;opacity:.9}
.nr details.dir{border:2px solid #a0412d;border-radius:16px;padding:12px 18px;margin:12px 0}
.nr .dn{font-family:"Libre Baskerville",Georgia,serif;font-size:1.35rem;color:#a0412d}
.nr .sub2{font-family:"Libre Baskerville",Georgia,serif;font-weight:700;margin:12px 0 4px;color:#7a2f20}
.nr h4.prof{font-family:"Libre Baskerville",Georgia,serif;font-size:1.5rem;margin-top:34px}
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
    """손기자님 캐릭터(SVG). 숱 많은 검은 머리, 둥근 안경, 트렌치코트. 레벨이 오르면 PRESS 목걸이(1), 넥타이(3), 금 만년필(5), 별 = 레벨."""
    press = ("<path d='M52 112 L66 132 L80 112' fill='none' stroke='#a0412d' stroke-width='2.5'/>"
             "<rect x='57' y='128' width='18' height='22' rx='2.5' fill='#fff' stroke='#a0412d' stroke-width='1.5'/>"
             "<rect x='57' y='128' width='18' height='6' rx='2' fill='#a0412d'/>"
             "<text x='66' y='133' font-size='4.6' text-anchor='middle' font-family='Arial' font-weight='700' fill='#fff'>PRESS</text>"
             "<rect x='60' y='137' width='12' height='2' fill='#c9b8a6'/><rect x='60' y='141' width='9' height='2' fill='#c9b8a6'/>") if lv >= 1 else ""
    tie = "<path d='M66 113 L61 120 L64 146 L66 150 L68 146 L71 120Z' fill='#7a2f20'/><path d='M61 113 L71 113 L69 119 L63 119Z' fill='#8e3a28'/>" if lv >= 3 else ""
    pen = "#d4a62a" if lv >= 5 else "#2b2b33"
    stars = "".join(f"<text x='{14 + i * 15}' y='14' font-size='13' fill='#ffd76a'>★</text>" for i in range(min(lv, 7)))
    return ("<svg viewBox='0 0 132 160' width='132' height='160' role='img' aria-label='손기자님'>"
            "<defs><linearGradient id='coat' x1='0' x2='0' y1='0' y2='1'><stop offset='0' stop-color='#cdb08a'/><stop offset='1' stop-color='#a88b66'/></linearGradient>"
            "<linearGradient id='skin' x1='0' x2='0' y1='0' y2='1'><stop offset='0' stop-color='#f8dcc0'/><stop offset='1' stop-color='#eec29c'/></linearGradient>"
            "<radialGradient id='hair' cx='.4' cy='.3' r='.8'><stop offset='0' stop-color='#3a2c26'/><stop offset='1' stop-color='#141012'/></radialGradient></defs>"
            "<circle cx='66' cy='88' r='64' fill='#ffffff1f'/>"
            # 코트·셔츠
            "<path d='M14 160 Q16 120 50 108 L66 116 L82 108 Q116 120 118 160Z' fill='url(#coat)'/>"
            "<path d='M50 108 L66 128 L58 160 L40 160 L44 124Z' fill='#b8996f'/><path d='M82 108 L66 128 L74 160 L92 160 L88 124Z' fill='#b8996f'/>"
            "<path d='M54 106 L66 118 L78 106 L76 160 L56 160Z' fill='#f4f1ea'/>" + tie + press +
            "<path d='M30 128 L34 160' stroke='#8f7452' stroke-width='2'/><path d='M102 128 L98 160' stroke='#8f7452' stroke-width='2'/>"
            # 목·얼굴·귀
            "<path d='M57 94 L57 108 Q66 114 75 108 L75 94Z' fill='#e8b993'/>"
            "<ellipse cx='40' cy='72' rx='5' ry='8' fill='#eec29c'/><ellipse cx='92' cy='72' rx='5' ry='8' fill='#eec29c'/>"
            "<path d='M40 64 Q40 100 66 102 Q92 100 92 64 Q92 44 66 42 Q40 44 40 64Z' fill='url(#skin)'/>"
            # 머리숱(볼륨 있는 옆가르마)
            "<path d='M36 70 Q30 40 50 26 Q66 16 84 24 Q102 32 98 60 Q96 70 92 72 Q92 54 84 46 Q74 54 58 50 Q48 48 44 56 Q41 64 40 72 Q37 72 36 70Z' fill='url(#hair)'/>"
            "<path d='M50 28 Q64 22 78 26 Q66 30 56 40 Q54 34 50 28Z' fill='#4a3a33' opacity='.7'/>"
            "<path d='M84 46 Q90 40 92 32' stroke='#3a2c26' stroke-width='2' fill='none'/>"
            # 눈썹·안경·눈
            "<path d='M48 61 Q55 56 62 60' stroke='#1d1614' stroke-width='3' fill='none' stroke-linecap='round'/>"
            "<path d='M70 60 Q77 56 84 61' stroke='#1d1614' stroke-width='3' fill='none' stroke-linecap='round'/>"
            "<circle cx='55' cy='70' r='9' fill='#ffffff30' stroke='#2a2a30' stroke-width='2.4'/>"
            "<circle cx='77' cy='70' r='9' fill='#ffffff30' stroke='#2a2a30' stroke-width='2.4'/>"
            "<path d='M64 69 Q66 67 68 69' stroke='#2a2a30' stroke-width='2.2' fill='none'/>"
            "<circle cx='55' cy='71' r='2.6' fill='#1d1614'/><circle cx='77' cy='71' r='2.6' fill='#1d1614'/>"
            "<circle cx='56' cy='70' r='.9' fill='#fff'/><circle cx='78' cy='70' r='.9' fill='#fff'/>"
            # 코·입·볼
            "<path d='M66 74 Q64 82 67 84' stroke='#c98f6c' stroke-width='1.8' fill='none' stroke-linecap='round'/>"
            "<path d='M58 90 Q66 95 74 90' stroke='#8a4b3a' stroke-width='2.4' fill='none' stroke-linecap='round'/>"
            "<ellipse cx='48' cy='84' rx='5' ry='3' fill='#f2a38a' opacity='.35'/><ellipse cx='84' cy='84' rx='5' ry='3' fill='#f2a38a' opacity='.35'/>"
            # 수첩과 펜
            "<g transform='rotate(-8 104 138)'><rect x='92' y='122' width='26' height='34' rx='3' fill='#fff7e6' stroke='#7a2f20' stroke-width='2'/>"
            "<rect x='92' y='122' width='26' height='6' rx='2' fill='#a0412d'/>"
            "<line x1='96' y1='134' x2='114' y2='134' stroke='#c7ad8a' stroke-width='1.4'/><line x1='96' y1='140' x2='114' y2='140' stroke='#c7ad8a' stroke-width='1.4'/>"
            "<line x1='96' y1='146' x2='108' y2='146' stroke='#c7ad8a' stroke-width='1.4'/></g>"
            f"<line x1='84' y1='158' x2='104' y2='128' stroke='{pen}' stroke-width='4.5' stroke-linecap='round'/>"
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


def _cat(c):
    v = (c.get("분야") or "").strip()
    return v if v in [n for n, _ in CATS] else "Etc"


def _article(c):
    st = c.get("상태", "")
    res = c.get("결과", "")
    cls = "no" if st == "복기대기" else ("ok" if res and re.match(r"[1-9]", res) else "wait")
    out = [f"<details class='quest {cls}'><summary>{_e(c.get('제목'))} <span class='meta'>· {_e(c.get('날짜'))} · {_e(st)}"
           f"{(' · ' + _e(res)) if res else ''}</span></summary>",
           f"<div class='lbl'>손기자님 판단</div><pre>관련: {_e(_names(c.get('관련')))} / 방향: {_e(c.get('방향'))}\n"
           f"이유: {_e(c.get('이유'))}" + (f"\n가격 목표: {_e(c.get('가격목표'))}" if c.get("가격목표") else "")
           + (f"\n확률: {_e(c.get('확률'))} ({_e(c.get('확률근거'))})" if c.get("확률") else "")
           + (f"\n닮음: {_e(c.get('닮음'))}" if c.get("닮음") else "") + "</pre>"]
    ev = [e for e in S.cards("근거") if e.id.startswith(f"근거-{c.id}-")]
    if ev:
        out.append("<div class='lbl'>근거 자료 (Halawi 2024, 관련도 4 이상)</div><pre>" + _e("\n".join(
            f"{e.get('제목')} · {e.get('출처')} {e.get('날짜')} · 관련도 {e.get('관련도')}/6 · {e.get('근거종류')}\n  {e.section('요약')[:160]}"
            for e in ev)) + "</pre>")
    for sec in ("올린 이유", "검증 기준", "결과", "복기", "사실", "레드브릭스 차트", "그날 자료"):
        if c.section(sec):
            out.append(f"<div class='lbl'>{_e(sec)}</div><pre>{_e(c.section(sec))}</pre>")
    rel = S.neighbors(c.id)
    if rel:
        out.append("<div class='lbl'>연결된 카드</div><pre>" + _e("\n".join(f"{r} → {o}  {w}" for o, r, w in rel)) + "</pre>")
    out.append("</details>")
    return "".join(out)


def _insight(c):
    return (f"<div class='ins'><div class='pt'>{_e(c.get('점수'))}</div><div>{_e(c.section('인사이트'))}"
            f"<div class='note'>{_e(c.id)} · {_e(c.section('점수 기록').splitlines()[-1] if c.section('점수 기록') else '')}</div></div></div>")


def _growth(n=7):
    """성장 일지(growth.py가 날마다 세어 둔 것): 맨 위에 오늘, 아래로 지난 날(대표님 12/3 16:05)."""
    import growth as G
    es = list(reversed(G.entries()))[:n]
    if not es:
        return "<h4>Growth</h4><p class='note'>아직 성장 일지가 없습니다(매일 채점 때 코드가 씀).</p>"
    out = ["<h4>Growth <span class='meta'>날마다 배운 것 · 달라진 것</span></h4>"]
    for i, e in enumerate(es):
        d = e["날짜"]
        tot = " · ".join(f"{k} {v}" for k, v in e.get("누적", {}).items())
        out.append(f"<details class='dir' {'open' if i == 0 else ''}><summary><span class='dn'>{d[:4]}-{d[4:6]}-{d[6:]}</span>"
                   f"<span class='meta'> 배운 것 {len(e['배운 것'])} · 달라진 것 {len(e['달라진 것'])}</span></summary>")
        out.append("<div class='sub2'>배운 것</div><ol>" + ("".join(f"<li>{_e(x)}</li>" for x in e["배운 것"]) or "<li>없음</li>") + "</ol>")
        out.append("<div class='sub2'>달라진 것</div><ol>" + ("".join(f"<li>{_e(x)}</li>" for x in e["달라진 것"]) or "<li>없음</li>") + "</ol>")
        out.append(f"<p class='note'>누적: {_e(tot)}</p></details>")
    return "".join(out)


def page():
    s = stats()
    h, t = s["hits"]
    fp = S.path("점수판.json")
    sb = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}
    brier = (f"<b>{sb['Brier']:.3f}</b> <span class='meta'>기본 확률만 {sb.get('기본Brier', 0):.3f} · {sb['확률있음']}건</span>"
             if sb.get("Brier") is not None else "<b>–</b> <span class='meta'>확률 적힌 채점 카드 없음</span>")
    sim = (f"<b>{sb['방향같음']} / {sb['닮음건수']}</b><span class='meta'> 방향 같음</span>" if sb.get("닮음건수")
           else "<b>–</b> <span class='meta'>아직 없음</span>")
    pct = f"{h / t:.0%}" if t else "–"
    prev = LEVELS[s["lv"]][0]
    xp = 100 if s["next"] is None else int(100 * (s["graded"] - prev) / max(1, s["next"] - prev))
    mem = s["mem"]
    stage = 2 if s["insights"] else 1
    if any(True for _ in S.cards("근거")):
        stage = 3
    arts = sorted(S.cards("뉴스") + S.cards("사례"), key=lambda c: (c.get("날짜", ""), c.id), reverse=True)
    src = {}
    for c in s["insights"]:
        for o, rel, _ in S.neighbors(c.id):
            if rel == "근거":
                src.setdefault(c.id, o)
    by_id = {c.id: c for c in arts}
    out = [CSS, "<div class='nr'>", _growth(), "<div class='dirbar'>"]
    for n, (name, ko) in enumerate(CATS, 1):
        a = [c for c in arts if _cat(c) == name]
        i_ = [c for c in s["insights"] if src.get(c.id) in by_id and _cat(by_id[src[c.id]]) == name]
        out.append(f"<a class='dchip' href='#dir-{n}'><b>{n}. {name}</b><span>자료 {len(a)} · 인사이트 {len(i_)}</span></a>")
    out.append("</div>")
    for n, (name, ko) in enumerate(CATS, 1):
        a = [c for c in arts if _cat(c) == name]
        i_ = sorted([c for c in s["insights"] if src.get(c.id) in by_id and _cat(by_id[src[c.id]]) == name],
                    key=lambda c: -int(c.get("점수", 0)))
        out.append(f"<details class='dir' id='dir-{n}' {'open' if a or i_ else ''}><summary><span class='dn'>{n}. {name}</span>"
                   f"<span class='meta'> {ko} · 자료 {len(a)} · 인사이트 {len(i_)}</span></summary>")
        out.append("<div class='sub2'>Insights</div>")
        out.append("".join(_insight(c) for c in i_) or "<p class='note'>아직 없음</p>")
        out.append("<div class='sub2'>Articles</div>")
        out.append("".join(_article(c) for c in a) or "<p class='note'>아직 없음</p>")
        out.append("</details>")
    # 아래: 손기자님 프로필
    out += ["<h4 class='prof'>Profile</h4>",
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
            f"<div class='stat'><small>확률 채점 (Brier, 낮을수록 좋음)</small>{brier}</div>"
            f"<div class='stat'><small>닮음 (1차 예상 → 결론)</small>{sim}</div>"
            "</div>",
            "<h4>진화 단계</h4><div class='stages'>"
            + "".join(f"<div class='stg{' on' if i < stage else ''}'>{_e(x)}</div>" for i, x in enumerate(STAGES)) + "</div>",
            "<h4>공부한 것</h4><div class='badges'>"
            + "".join(f"<div class='badge{'' if ok else ' lock'}'><div class='t'>{'🏅' if ok else '🔒'} {_e(n)}</div>"
                      f"<div class='s'>{_e(src_)}{(' · ' + _e(d)) if d else ''}</div><div>{_e(what)}</div></div>"
                      for n, src_, d, what, _, ok in STUDY) + "</div>",
            "<p class='note'>레벨 = 채점이 끝난 사례 수(문턱 1·3·10·30·100·300, 대표님 승인). "
            "숫자는 모두 상자에서 센 것이고 AI가 매기지 않습니다.</p></div>"]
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
