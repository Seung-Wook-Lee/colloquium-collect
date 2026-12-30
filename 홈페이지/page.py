"""홈페이지 묶음 만들기 — 예전 잠금 홈페이지(site/index.html, 대표님 12/14 01:29 "예전 잠금 그대로")가 읽는 모양 그대로.

묶음(JSON): {made, meeting: {home, sections{"1".."4"}, figs[], bong[], script{}}, reports: {when, made, centers[{no,name,url,pages[png]}]}, ui: {css, js}}
- 첫 화면(home): 여덟 센터를 세로로, 센터마다 인물과 수치 하나 (대표님 12/30).
- 센터 화면(sections): 그래프는 그림(PNG)으로 넣음 — 인터넷 글꼴·그래프 프로그램이 안 열려도 늘 보이게.
- Meeting Room: 페르소나 다섯 명이 참여하는 대화방(room). 대화는 홈페이지/회의.json.
"""
import base64
import html
import io
import json
import os
from urllib.parse import quote

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams.update({"font.family": ["NanumGothic", "NanumBarunGothic", "DejaVu Sans"], "axes.unicode_minus": False, "font.size": 10})
HERE = os.path.dirname(os.path.abspath(__file__))
RED, GREY, INK, BLUE = "#d62728", "#c4c4c4", "#333333", "#1f5fbf"
def png(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=130, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()


def img(b64, alt=""):
    return f"<img class='g' alt='{html.escape(alt)}' src='data:image/png;base64,{b64}'>" if b64 else ""


def esc(x):
    return html.escape(str(x))


def num(x, f="{:.1f}"):
    return "" if x is None or (isinstance(x, float) and np.isnan(x)) else f.format(x)


# ---------------------------------------------------------------- 표
def table(df, cols, fmt=None, hi=None, bars=(), detail=None):
    """df 줄 = 종목. hi(칸, 값) → 'up'(빨강)/'dn'(파랑)/''. bars = 값 뒤에 가는 막대(0 기준, 플러스 짙은 녹색·마이너스 짙은 분홍)를 그릴 칸"""
    fmt = fmt or {}
    span = {c: float(np.nanmax(np.abs(pd.to_numeric(df[c], errors="coerce")))) if c in df and pd.to_numeric(df[c], errors="coerce").notna().any() else 0 for c in bars}
    # 번호 칸은 작고 옅게, 이름·결과는 굵게 (대표님 12/16 04:17 "번호는 작게 결과와 제목은 두껍게")
    th = "".join(f"<th class='no'>{esc(c)}</th>" if c == "번호" else f"<th>{esc(c)}</th>" for c in cols)
    trs = []
    for _, r in df.iterrows():
        tds = []
        for c in cols:
            x = r.get(c, np.nan)
            isnum = not isinstance(x, str) and pd.notna(x)
            cls = hi(c, x) if (hi and isnum) else ""
            cls = (cls + " no").strip() if c == "번호" else cls
            s = x if isinstance(x, str) else (num(x, fmt.get(c, "{:.1f}")) if isnum else "")
            dv = f" data-v='{float(x)}'" if isnum else ""   # 정렬용 값 (대표님 12/15 15:45 "솔팅이 되어야지")
            bar = ""
            if isnum and span.get(c):
                w = min(abs(float(x)) / span[c], 1) * 26   # 막대는 칸 왼쪽(가운데선 30%), 숫자는 오른쪽 — 겹치지 않게
                bar = (f"<i class='bar {'p' if x >= 0 else 'n'}' style='{'left:30%' if x >= 0 else 'right:70%'};width:{w:.1f}%'></i><i class='zero'></i>")
            tds.append(f"<td class='{cls}{' b' if bar else ''}'{dv}>{bar}<span>{esc(s)}</span></td>" if s != '' else f"<td class='{cls}'><span class=na>—</span></td>")
        if detail:   # 줄을 누르면 그 기업의 모든 값이 아래 표로 펼쳐짐 (대표님 12/15 21:44)
            sub = table(pd.DataFrame([r]), detail, fmt, hi).replace("<div class='tw'><table class='t'>", "<div class='tw'><table class='t sub'>")
            trs.append("<tr class='rw'>" + "".join(tds) + f"</tr><tr class='dt' hidden><td colspan='{len(cols)}'>{sub}</td></tr>")
            continue
        trs.append("<tr>" + "".join(tds) + "</tr>")
    return f"<div class='tw'><table class='t'><thead><tr>{th}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>"


def rules(items):
    out = []
    for i, it in enumerate(items, 1):
        a, b = it[0], it[1]
        c = f" <i>({esc(it[2])})</i>" if len(it) > 2 and it[2] else ""
        out.append(f"<div><b>{i}. {esc(a)}</b> — {esc(b)}{c}</div>")
    return "<div class='rl'>" + "".join(out) + "</div>"


CSS = """
.t tr.rw{cursor:pointer}.t tr.rw.op td{background:#f6f8fa}.t tr.dt>td{padding:4px 12px 14px;background:#f6f8fa;text-align:left}
.t tr.dt .tw{margin:0;border-color:#e5e7eb}.t.sub{font-size:.75rem}.t.sub th{position:static}
.ts-sec h3{font-size:1.15rem;margin:0 0 4px}.ts-sec .sub{color:#64748b;font-size:.85rem;margin:0 0 16px}
.ts-sec h4{font-size:1.05rem;margin:26px 0 10px;padding-left:10px;border-left:4px solid var(--c,#334155)}
.ts-big{display:flex;gap:14px;flex-wrap:wrap;margin:0 0 8px}.ts-big .k{background:#fff;border-radius:12px;padding:12px 18px;box-shadow:0 2px 10px rgba(15,23,42,.06)}
.ts-big .k b{display:block;font-size:1.05rem;font-weight:800}.ts-big .k span{font-size:.8rem;color:#64748b}
.ts-sec img.g{width:100%;max-width:860px;display:block;background:#fff;border-radius:12px;box-shadow:0 2px 10px rgba(15,23,42,.06);margin:0 0 14px;padding:6px}
.ts-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(440px,1fr));gap:14px}.ts-grid img.g{margin:0}
.tw{overflow-x:auto;margin:0 0 18px;background:#fff;border:1px solid #e5e7eb;display:inline-block;max-width:100%}.t{border-collapse:collapse;background:#fff;font-size:.8rem;font-variant-numeric:tabular-nums}
.t th,.t td{border-bottom:1px solid #f1f3f6;padding:7px 16px;text-align:right;white-space:nowrap}
.t th{background:#fff;color:#64748b;font-size:.7rem;font-weight:600;letter-spacing:.02em;border-bottom:1px solid #d1d5db;cursor:pointer;user-select:none;position:sticky;top:0}
.t th:hover{color:#0f172a}.t th.s{color:#0f172a}.t th.s::after{content:' ▼';font-size:.6rem}.t th.s.a::after{content:' ▲'}
.t td:first-child{font-weight:700;color:#0f172a}.t td.b{position:relative;min-width:150px}.t td.b .zero{position:absolute;left:30%;top:22%;height:56%;width:1px;background:#cbd5e1}.t td.b span{position:relative}
.t td.b .bar{position:absolute;top:32%;height:36%;opacity:.55;border-radius:0}.t td.b .bar.p{background:#0b5a35}.t td.b .bar.n{background:#be185d}.t tbody tr:hover td{background:#f8fafc}.t tbody tr:last-child td{border-bottom:0}
.t td:first-child,.t th:first-child,.t td:nth-child(2),.t th:nth-child(2){text-align:left}
.t td.up{color:#c0392b;font-weight:700}.t td.g{color:#0b5a35;font-weight:700}.t td.qb{background:#dcfce7;color:#0b5a35;font-weight:700}.t td.qs{background:#fce7f3;color:#be185d;font-weight:700}.t td.dn{color:#1f5fbf;font-weight:700}.na{color:#cbd5e1}
.tw.mkw{display:block;max-width:760px}.t.mk{width:100%}.t.mk td,.t.mk th{white-space:normal;vertical-align:middle;padding:9px 12px}.t.mk td:first-child,.t.mk th:first-child{text-align:center;width:44px}.t.mk td:nth-child(2),.t.mk th:nth-child(2){text-align:left}.t.mk td:nth-child(3),.t.mk th:nth-child(3){text-align:right;width:34%}.t.mk td:nth-child(3) b{color:#0f172a}.t small.full{display:block;font-size:.68rem;color:#94a3b8;font-weight:400;margin-top:2px}.lamp{display:inline-block;width:16px;height:16px;border-radius:50%;vertical-align:middle}.lamp.on{background:radial-gradient(circle at 35% 35%,#2f8f5a,#0b5a35 60%,#14532d);box-shadow:0 0 6px #0b5a35}.lamp.off{background:radial-gradient(circle at 35% 35%,#fca5a5,#dc2626 60%,#7f1d1d);box-shadow:0 0 6px #ef4444}
.rl{font-size:.8rem;color:#475569;line-height:1.7;background:#fff;border-radius:12px;padding:12px 16px;margin:6px 0 0}
.rl i{color:#94a3b8}.ts-note{font-size:.85rem;color:#475569;background:#fffbeb;border-left:4px solid #f59e0b;padding:8px 12px;border-radius:6px;margin:8px 0 14px}
"""

# 첫 화면의 여덟 센터, 위에서부터 (대표님 12/30 10:07·14:30): 키, 이름, 색, 누르면 열리는 화면 번호(None = 안 열림), 인물과 직책
CENTERS = (("m", "마켓 센터", "#1f6b48", 1, (("claire", "부사장"),)),
           ("f", "수급 센터", "#23538f", 1, (("dove", "부장"),)),   # 수급 화면이 생길 때까지 마켓 화면
           ("c", "차트 센터", "#946208", 3, (("ran", "부사장"),)),
           ("v", "밸류 센터", "#a33236", 2, (("jin", "상무"),)),
           ("b", "기업분석 센터", "#0f6a7c", 7, (("ye", "부장 · 빅테크"), ("semai", "팀장 · 반도체"), ("eli", "팀장 · 그 밖의 산업"))),
           ("n", "뉴스 센터", "#55701f", 8, (("son", "국제관계 · 뉴스"),)),
           ("q", "퀀트 센터", "#64409c", 4, (("q", "퀀트연구소장"),)),
           ("a", "어드바이스 센터", "#7c4a22", None, (("clement", ""),)))
COLOR = {n: c for k, _, c, n, _ in CENTERS if k != "f"}   # 화면 번호 → 센터 화면 제목 옆 선의 색
NAMES = {"claire": ("클레어 버튼우드", ""), "dove": ("블랙 도브", ""), "ran": ("도지마 란", "堂島 蘭"), "jin": ("진가희", "陳價希"), "ye": ("예즈추", "葉知秋"),
         "semai": ("닥터 세마이", ""), "eli": ("일라이 존슨", ""), "son": ("숀 기자님", ""), "q": ("미스터 Q", ""), "clement": ("A. 클레멘트", "")}

# 첫 화면 모양 (대표님 12/30 10:10~14:30 시안): 왼쪽 회사 간판, 가운데 여덟 센터 세로로, 오른쪽 Meeting Room과 Quant Tom. 판은 모두 같은 미색 나무, 바탕은 한지(ui.css)
WOOD = ("<svg xmlns='http://www.w3.org/2000/svg' width='1200' height='700'><filter id='a' x='0' y='0' width='100%' height='100%'><feTurbulence type='fractalNoise' baseFrequency='.17 .0028' numOctaves='3' seed='8' result='t'/><feTurbulence type='fractalNoise' baseFrequency='.004 .005' numOctaves='2' seed='5' result='d'/><feDisplacementMap in='t' in2='d' scale='190' xChannelSelector='R' yChannelSelector='G'/><feColorMatrix values='0 0 0 0 .52  0 0 0 0 .38  0 0 0 0 .22  0 0 0 .62 -.27'/></filter>"
        "<filter id='b' x='0' y='0' width='100%' height='100%'><feTurbulence type='fractalNoise' baseFrequency='.012 .003' numOctaves='2' seed='3'/><feColorMatrix values='0 0 0 0 .66  0 0 0 0 .50  0 0 0 0 .30  0 0 0 .34 -.13'/></filter>"
        "<g transform='rotate(-7 600 350)'><rect x='-200' y='-200' width='1600' height='1100' filter='url(#b)'/><rect x='-200' y='-200' width='1600' height='1100' filter='url(#a)'/></g></svg>")
HOME_CSS = """
#home{--ln:#a8966f}
#home .root{max-width:1500px;margin:0 auto;padding:0 48px;color:#3b2f22;font-family:Inter,'Noto Sans KR','Apple SD Gothic Neo','Malgun Gothic',sans-serif;display:grid;grid-template-columns:minmax(350px,1fr) 614px minmax(300px,1fr)}
#home .bd{position:relative;box-sizing:border-box;border-radius:7px;color:#3b2f22;background:WOOD,linear-gradient(170deg,#fbf6ea,#f3ead8 60%,#ebdfc8);background-size:1200px 700px,auto;
 border:1px solid #dccdb0;box-shadow:inset 0 1px 0 #fffdf6,inset 0 -1px 0 rgba(120,90,50,.16),0 1px 0 #dfcfb0,0 2px 0 #d6c4a2,0 3px 0 #cbb793,0 4px 0 #bfaa85,0 0 16px 3px #ffeabf,0 2px 38px 9px rgba(255,214,146,.42),0 18px 26px -6px rgba(80,58,28,.4)}
#home .cell:nth-child(3n+1) .bd{background-position:-140px -60px,0 0}#home .cell:nth-child(3n+2) .bd{background-position:-430px -320px,0 0}#home .cell:nth-child(3n) .bd{background-position:-560px -150px,0 0}#home .boss{background-position:-700px -400px,0 0!important}
#home .side{position:relative}#home .sign{position:sticky;top:50vh;transform:translateY(-50%);display:flex;align-items:center}#home .sign::after{content:"";flex:1;height:1px;background:var(--ln);margin-left:6px}
#home .sign h1{--a:#6b4a2a;--g:#ffe0a6;width:326px;height:176px;margin:0!important;display:flex;align-items:center;justify-content:center;white-space:nowrap;font:400 1.55rem 'Libre Baskerville',Georgia,serif!important;color:#3a2a19;text-shadow:0 1px 0 #fffdf4,0 -1px 0 rgba(60,40,15,.25)}
#home .sign .made{position:absolute;left:0;top:calc(100% + 18px);width:326px;margin:0;text-align:center;font-size:.7rem;color:#78716c} /* 잠금 화면이 간판 뒤에 붙이는 만든 시각 */
#home .org{padding:52px 0 64px 44px;position:relative}
#home .cell{position:relative;padding-bottom:44px}#home .cell:last-child{padding-bottom:0}
#home .cell::before{content:"";position:absolute;left:-44px;top:0;bottom:0;width:1px;background:var(--ln)}#home .cell:first-child::before{top:calc(50% - 22px)}#home .cell:last-child::before{bottom:50%}
#home .cell::after{content:"";position:absolute;left:-44px;top:calc(50% - 22px);width:36px;height:1px;background:var(--ln)}#home .cell:last-child::after{top:50%}
#home .bx{cursor:pointer;display:grid;grid-template-columns:148px minmax(0,1fr);align-items:center;padding:16px 16px 18px 0;transition:transform .15s}#home .bx:hover{transform:translateY(-2px)}
#home .hd{align-self:stretch;display:flex;align-items:center;justify-content:center;font-size:.95rem;white-space:nowrap;color:var(--a);text-shadow:0 1px 0 #fff,0 -1px 1px rgba(60,40,15,.28);margin:-16px 0 -18px;border-radius:6px 0 0 6px;background:linear-gradient(90deg,color-mix(in srgb,var(--a) 24%,transparent),color-mix(in srgb,var(--a) 13%,transparent));border-right:0;box-shadow:inset 5px 0 0 var(--a),1px 0 0 rgba(255,255,255,.7),inset -1px 0 0 color-mix(in srgb,var(--a) 30%,transparent)}
#home .ln{display:grid;grid-template-columns:minmax(0,1fr) 162px;align-items:center;gap:10px;padding-left:16px}#home .ln+.ln{margin-top:16px}
#home .man{display:flex;align-items:center;gap:14px}#home .pf{flex:none;width:66px;height:66px;border-radius:50%;overflow:hidden;box-shadow:0 0 0 2px #fffaf0,0 0 0 3px #cdb58c,0 4px 8px rgba(80,55,25,.35)}#home .pf img,#home .pf svg{width:100%;height:100%;object-fit:cover;display:block}
#home .n{font-size:.93rem;line-height:23px;white-space:nowrap}#home .n i{font-style:normal;font-size:.68rem;opacity:.7;margin-left:7px}#home .man .r{font-size:.73rem;line-height:19px;color:#7a6a55;white-space:nowrap}
#home .nu{box-sizing:border-box;border-radius:5px;padding:9px 12px 10px;background:rgba(112,84,46,.10);box-shadow:inset 0 1px 3px rgba(90,64,30,.34),0 1px 0 #fffdf6}
#home .k{font-size:.67rem;line-height:17px;color:#7a6a55;white-space:nowrap}#home .v{font:400 1.06rem/27px 'Libre Baskerville',Georgia,'Noto Sans KR','Malgun Gothic',serif;white-space:nowrap;color:#2c2218}
#home .no{font-size:.73rem;color:#8d7d68;padding-left:12px}
#home .two{width:290px;margin-left:auto;position:sticky;top:50vh;transform:translateY(-50%);display:grid;gap:54px;--a:#6b4a2a;--g:#ffe0a6}
#home .mt,#home .boss{padding:26px 24px 28px;min-height:132px;display:flex;align-items:center;justify-content:space-between;gap:16px;cursor:pointer}#home .mt .t,#home .boss .n{font:400 1.02rem/1.4 'Libre Baskerville',Georgia,serif;white-space:nowrap;color:#3a2a19;text-shadow:0 1px 0 #fffdf4}
#home .mt .u,#home .boss .x,#home .boss .r{font-size:.71rem;line-height:19px;color:#7a6a55;white-space:nowrap}#home .mt .u{margin-top:6px}#home .mt .g{font-size:.73rem;border-radius:4px;padding:8px 13px;white-space:nowrap;color:#fffaf0;background:linear-gradient(180deg,#7d6243,#614a30);box-shadow:inset 0 1px 0 rgba(255,255,255,.3),0 2px 4px rgba(80,55,25,.4)}
#home .boss{justify-content:flex-start;gap:18px;cursor:default}#home .boss img{width:66px;height:78px;object-fit:cover;border-radius:3px;box-shadow:0 0 0 2px #fffaf0,0 0 0 3px #cdb58c,0 4px 8px rgba(80,55,25,.35)}
#home .dt{grid-column:2/-1;padding:0 0 48px 44px;font-size:.7rem;color:#78716c}
@media(max-width:1300px){#home .root{grid-template-columns:minmax(0,1fr);max-width:720px;padding:0 28px}#home .sign{position:relative;top:auto;transform:none;padding-top:52px}#home .sign .made{width:100%}#home .sign::after{display:none}#home .sign h1{width:100%;height:124px}#home .two{width:auto;position:static;transform:none;grid-template-columns:1fr 1fr;gap:34px;padding:0 0 52px 44px}#home .dt{grid-column:1}}
@media(max-width:700px){#home .root{padding:0 20px}#home .org{padding:46px 0 46px 18px}#home .cell::before,#home .cell::after{left:-18px}#home .cell::after{width:12px}#home .sign h1{height:96px;font-size:1.4rem!important}
 #home .bx{grid-template-columns:1fr;padding:0 14px 18px}#home .hd{padding:13px 0;margin:0 -14px 16px;border-radius:6px 6px 0 0;box-shadow:inset 0 4px 0 var(--a),0 1px 0 rgba(255,255,255,.7)}#home .ln{grid-template-columns:1fr;padding-left:0;gap:12px}#home .ln+.ln{margin-top:24px}#home .nu{display:flex;justify-content:space-between;align-items:center}#home .no{padding-left:0}#home .two{grid-template-columns:1fr;gap:38px;padding:0 0 44px}#home .dt{padding:0 0 36px}}
""".replace("WOOD", f'url("data:image/svg+xml,{quote(WOOD)}")')


def base(top):
    """첫 화면 맨 아래 한 줄: 자료 기준일. 날짜가 다른 수치만 괄호에 따로 적음."""
    day = lambda d: f"{d.month}월 {d.day}일" if hasattr(d, "month") else d   # noqa: E731
    xs = [(n.split(",")[0], d) for v in top.values() for n, _, d in v if d is not None and d == d]
    ds = [d for _, d in xs if hasattr(d, "month")]
    if not ds:
        return ""
    com = max(ds, key=ds.count)
    etc = ", ".join(f"{n} {day(d)}" for n, d in xs if d != com)
    return f"<div class='dt'>자료 기준 : {com.year}년 {day(com)}{f' ({etc})' if etc else ''}</div>"


# 미팅 룸 참여자 (대표님 12/26 23:00~23:03): 직책, 담당, 테 색, 이름
PEOPLE = {"ran": ("부사장", "차트", "#eab308", "도지마 란(堂島 蘭) 부사장"),
          "jin": ("상무", "밸류", "#ef4444", "진가희(陳價希) 상무"),
          "ye": ("부장", "산업분석", "#84cc16", "예즈추(葉知秋) 부장"),
          "son": ("", "국제관계·뉴스", "#22d3ee", "숀 기자님"),
          "ceo": ("", "투자 책임자", "#e8e2d3", "대표님")}
ORDER = ["ran", "jin", "ye", "son", "ceo"]


def photo(k):
    """대표님이 주신 사진(홈페이지/그림/인물/k.jpg)"""
    p = os.path.join(HERE, "그림", "인물", f"{k}.jpg")
    return f"<img alt='' src='data:image/jpeg;base64,{base64.b64encode(open(p, 'rb').read()).decode()}'>" if os.path.exists(p) else ""


def face(k, size):
    """미팅 룸의 동그란 사진. 테 색 = 그 사람 색."""
    return f"<div class='fc' style='width:{size}px;height:{size}px;--pc:{PEOPLE[k][2]}'>{photo(k)}</div>"


def meeting():
    """미팅 룸 대화(홈페이지/회의.json)를 읽음. 없으면 빈 대화."""
    p = os.path.join(HERE, "회의.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"day": "", "msgs": []}


ROOM_CSS = """
#room{position:fixed;inset:0;z-index:50;background:#f5f1e8;padding:28px 40px;font:13px/1.7 Inter,'Noto Sans KR',system-ui,sans-serif;color:#1c1917}
#room .rm{display:grid;grid-template-columns:250px minmax(0,1fr);height:100%;max-width:1320px;margin:0 auto;border-radius:20px;overflow:hidden;background:#fbf9f4;border:1px solid #e7e1d4;box-shadow:0 30px 60px -20px rgba(28,25,23,.45)}
#room .fc{flex:none;border-radius:50%;overflow:hidden;background:#2a2f3a;box-shadow:0 0 0 2px #fff,0 0 0 3.5px var(--pc)}#room .fc img{width:100%;height:100%;object-fit:cover;display:block}
#room .rail{background:#f3eee3;border-right:1px solid #e7e1d4;padding:22px 0}
#room .rail h3{font:400 .95rem 'Libre Baskerville',Georgia,serif!important;margin:0 22px 2px!important;white-space:nowrap}#room .rail .c{font-size:.72rem;color:#64748b;margin:0 22px 18px}
#room .mem{display:flex;align-items:center;gap:12px;padding:10px 22px}#room .mem b{display:block;font-weight:500;font-size:.84rem}#room .mem span{font-size:.7rem;color:#64748b}
#room .main{display:flex;flex-direction:column;min-height:0}
#room .top{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:16px 28px;border-bottom:1px solid #ece6da}#room .top b{font-weight:500}#room .top span{font-size:.74rem;color:#64748b;margin-left:auto}
#room .top button{border:1px solid #d6cfbf;background:#fff;border-radius:999px;padding:5px 14px;font:inherit;font-size:.74rem;color:#1c1917;cursor:pointer}
#room .msgs{flex:1;overflow:auto;padding:22px 28px}
#room .day{display:flex;align-items:center;gap:12px;color:#64748b;font-size:.72rem;margin:4px 0 18px}#room .day::before,#room .day::after{content:"";flex:1;height:1px;background:#e7e1d4}
#room .m{display:grid;grid-template-columns:64px minmax(0,1fr);gap:14px;margin:0 0 20px}
#room .m .hd{font-size:.78rem;color:#78716c;margin-bottom:6px}#room .m .hd b{color:#1c1917;font-weight:500;margin-right:8px}
#room .m .hd s{text-decoration:none;color:var(--pc);border:1px solid color-mix(in srgb,var(--pc) 50%,transparent);border-radius:99px;padding:1px 8px;font-size:.66rem;margin-right:8px}
#room .bd{background:#fff;border:1px solid #ece6da;box-shadow:0 2px 8px -4px rgba(28,25,23,.15);border-left:2px solid var(--pc);border-radius:4px 12px 12px 12px;padding:12px 16px;max-width:680px;line-height:1.85}
#room .bd ol{margin:0;padding-left:18px}#room .bd .g{color:#1a8a4a}#room .bd .r{color:#d1291f}#room .bd .src{display:block;margin-top:6px;font-size:.7rem;color:#64748b}
#room .bd img.pic{display:block;max-width:100%;border-radius:8px;margin-top:8px}
#room .me{grid-template-columns:minmax(0,1fr)}#room .me .bd{margin-left:auto;background:#111a2c;color:#f8fafc;border:0;border-radius:12px 4px 12px 12px}#room .me .hd{text-align:right}
#room .in{display:flex;gap:10px;align-items:center;margin:0 28px 22px;padding:10px 12px 10px 18px;border-radius:14px;background:#fff;border:1px solid #e7e1d4}
#room .in input{flex:1;border:0;outline:0;background:transparent;font:inherit}#room .in button{border:0;border-radius:10px;background:#111a2c;color:#fff;padding:7px 16px;font:500 .8rem inherit;opacity:.5}
@media(max-width:760px){#room{padding:0}#room .rm{grid-template-columns:1fr;border-radius:0}#room .rail{display:none}#room .msgs{padding:16px}#room .m{grid-template-columns:44px minmax(0,1fr)}#room .m.me{grid-template-columns:minmax(0,1fr)}#room .m .fc{width:44px!important;height:44px!important}#room .top{padding:12px 16px}#room .top b{display:none}#room .in{margin:0 12px 12px}}
"""


def room(m):
    """미팅 룸 안 (Enter를 누르면 새 창으로): 왼쪽 참여자, 오른쪽 대화. 말풍선 안에 그래프·그림도 보임."""
    mem = "".join(f"<div class='mem'>{face(k, 52)}<div><b>{esc(PEOPLE[k][3].split('(')[0] + (' ' + PEOPLE[k][0] if PEOPLE[k][0] else ''))}</b>"
                  f"<span>{esc(PEOPLE[k][1])}</span></div></div>" for k in ["ceo"] + ORDER[:-1])
    out = []
    for x in m["msgs"]:
        k, tm = x["who"], esc(x.get("time", ""))
        pic = ""
        if x.get("img") and os.path.exists(os.path.join(HERE, "그림", x["img"])):
            ext = x["img"].rsplit(".", 1)[-1].lower().replace("jpg", "jpeg")
            pic = f"<img class='pic' alt='' src='data:image/{ext};base64,{base64.b64encode(open(os.path.join(HERE, '그림', x['img']), 'rb').read()).decode()}'>"
        if k == "ceo":
            out.append(f"<div class='m me'><div><div class='hd'>대표님 · {tm}</div><div class='bd'>{x['html']}{pic}</div></div></div>")
        else:
            out.append(f"<div class='m' style='--pc:{PEOPLE[k][2]}'>{face(k, 64)}<div><div class='hd'><b>{esc(PEOPLE[k][3])}</b>"
                       f"<s>{esc(PEOPLE[k][1])}</s>{tm}</div><div class='bd'>{x['html']}{pic}</div></div></div>")
    day = m.get("day", "")
    dd = pd.Timestamp(day) if day else None
    dtxt = f"{dd.year}년 {dd.month}월 {dd.day}일" if dd is not None else ""
    wk = "월화수목금토일"[dd.weekday()] + "요일" if dd is not None else ""
    return (f"<style>{ROOM_CSS}</style><div id='room'><div class='rm'><aside class='rail'><h3>콜로키움_Colloquium</h3>"
            f"<div class='c'>참여자 {len(ORDER)}명</div>{mem}</aside><section class='main'>"
            f"<div class='top'><button class='close' onclick='home()'>Back</button><b>오늘의 미팅</b><span>{dtxt} {wk}</span></div>"
            f"<div class='msgs'>{f'<div class=day>{dtxt}</div>' if dtxt else ''}{''.join(out)}</div>"
            f"<div class='in'><input placeholder='준비 중입니다' disabled aria-label='보낼 말'><button disabled>보내기</button></div></section></div></div>")


def home(top, sec):
    """첫 화면. top = 센터 키마다 [(수치 이름, 값, 날짜)] 인물 순서대로, sec = 만들어진 센터 화면(없으면 눌러도 안 열림)."""
    go = lambda n: f" data-open='{n}' role='button' tabindex='0'" if str(n) in sec else ""   # noqa: E731
    out = []
    for key, name, color, n, who in CENTERS:
        lines = ""
        for i, (k, job) in enumerate(who):
            nm, cn = NAMES[k]
            x = (top.get(key) or [])[i:i + 1]
            num_ = (f"<div class='nu'{go(6) if key == 'c' else ''}><div class='k'>{esc(x[0][0])}</div><div class='v'>{esc(x[0][1])}</div></div>"   # 차트의 수치는 Bottom Index 화면(6)
                    if x else "<div class='no'>준비 중</div>")
            lines += (f"<div class='ln'><div class='man'><div class='pf'>{photo(k)}</div><div><div class='n'>{esc(nm)}{f'<i>{esc(cn)}</i>' if cn else ''}</div>"
                      f"<div class='r'>{esc(job)}</div></div></div>{num_}</div>")
        out.append(f"<div class='cell' style='--a:{color}'><div class='bd bx'{go(n)}><div class='hd'>{esc(name)}</div><div>{lines}</div></div></div>")
    return (f"<style>{HOME_CSS}</style><div class='root'><div class='side'><div class='sign'><h1 class='bd'>Studio Tom &amp; Soo</h1></div></div>"
            f"<div class='org'>{''.join(out)}</div><div class='side'><div class='two'>"
            f"<div class='bd mt' onclick='openMeet()' role='button' tabindex='0'><div><div class='t'>Meeting Room</div><div class='u'>아침 회의 · 저녁 회의</div></div><div class='g'>Enter</div></div>"
            f"<div class='bd boss'>{photo('ceo')}<div><div class='n'>Quant Tom</div><div class='x'>Colloquium</div><div class='r'>대표 · 투자 책임자</div></div></div>"
            f"</div></div>{base(top)}</div>")


BASE = None   # 자료 기준일 (build.main이 넣음)


def section(n, title, body, sub=None):
    """센터 화면 머리. sub를 주면 제목 아래 글을 그것으로 (마켓 센터 '최종 업데이트 : …', 대표님 12/20 21:30)"""
    if sub is None:
        sub = f"자료 기준 : {BASE:%Y.%m.%d}" if BASE is not None and BASE == BASE else ""
    c = COLOR.get(n, "#334155")
    return (f"<style>{CSS}</style><div class='ts-sec' style='--c:{c}'><h3>{esc(title)}</h3>"
            f"<div class='sub'>{esc(sub)}</div>{body}</div>")


def ui():
    d = os.path.join(HERE, "ui")
    r = lambda f: open(os.path.join(d, f), encoding="utf-8").read()   # noqa: E731
    return {"css": r("ui.css"), "js": r("ui.js"), "chart": r("chart.js"), "chartcenter": r("chartcenter.js"), "industry": r("industry.js"), "lwc": r("lightweight-charts.js")}


UI_HOOK = ("<style id='ui-css'>{css}</style>"
           "<img alt='' hidden src='data:image/png;base64,AA' onerror=\"if(typeof D!=='undefined'&&D.ui)new Function(D.ui.js)()\">")
