"""홈페이지 묶음 만들기 — 예전 잠금 홈페이지(site/index.html, 대표님 12/14 01:29 "예전 잠금 그대로")가 읽는 모양 그대로.

묶음(JSON): {made, meeting: {home, sections{"1".."4"}, figs[], bong[], script{}}, reports: {when, made, centers[{no,name,url,pages[png]}]}, ui: {css, js}}
- 첫 화면(home): 센터 칸 다섯 개. 칸 제목은 잠금 화면이 "n. Market Center"처럼 붙이고, 모두 한 줄(대표님 01:33 "가운데만 2줄 거슬림").
- 센터 화면(sections): 그래프는 그림(PNG)으로 넣음 — 인터넷 글꼴·그래프 프로그램이 안 열려도 늘 보이게.
- Meeting Room: 페르소나 다섯 명이 참여하는 대화방(room). 대화는 홈페이지/회의.json.
"""
import base64
import html
import io
import json
import os
import re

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

# 센터 색은 번호가 아니라 센터 이름에 붙인다 (대표님 12/16 06:00 — 순서를 바꾸자 번호에 붙은 색이 섞였음).
# 센터끼리 또렷이 대비되게: 마켓 초록·밸류 빨강·차트 노랑·퀀트 보라 (대표님 12/22 01:00).
CENTER = {"Market Center": ("#16a34a", "#4ade80"),
          "Value Center": ("#dc2626", "#f87171"), "Chart Center": ("#eab308", "#facc15"), "Quant Center": ("#a855f7", "#c084fc")}

# 첫 화면 (대표님 12/28 12:25~12:33): 센터 = 어두운 박스 네 개 한 줄, 페르소나 = 명함 한 줄에 두 장, 맨 아래 미팅 룸. 바탕은 한지(ui.css).
HOME_CSS = """
#home .root{max-width:1180px;margin:0 auto;padding:40px 48px 72px;font-family:Inter,'Noto Sans KR','Apple SD Gothic Neo','Malgun Gothic',sans-serif}
#home .root>h1{font:400 2.15rem 'Libre Baskerville',Georgia,serif!important;color:#1c1917;margin:0 0 4px!important}
#home .hlab{display:flex;align-items:baseline;gap:10px;margin:52px 0 20px}
#home .hlab b{font:400 1.45rem 'Libre Baskerville',Georgia,serif;color:#1c1917}#home .hlab span{font-size:.82rem;color:#78716c}
#home .hcols{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px}#home .hpeople{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}
#home .base{margin-top:18px;font-size:.72rem;color:#78716c}
#home .hc{position:relative;display:flex;flex-direction:column;border-radius:12px;padding:22px 22px 18px;color:#fff;cursor:pointer;white-space:nowrap;
  background:radial-gradient(90% 55% at 50% 0%,color-mix(in srgb,var(--a) 45%,#111a2c) 0%,#111a2c 70%);border:1px solid rgba(255,255,255,.06);
  box-shadow:0 16px 34px -12px rgba(28,25,23,.55);transition:transform .15s,box-shadow .15s}
#home .hc:hover{transform:translateY(-3px);box-shadow:0 22px 40px -12px rgba(28,25,23,.6)}
#home .hc .w{display:flex;align-items:center;gap:9px;font:400 .95rem/1.35 'Libre Baskerville',Georgia,serif}#home .hc .w i{width:7px;height:7px;border-radius:50%;background:var(--a2)}
#home .hc .k,#home .hc .s{font-size:.72rem;line-height:18px;color:#94a3b8}#home .hc .k{margin-top:24px}#home .hc .s{margin-top:4px;min-height:18px}
#home .hc .big{margin-top:4px;font-size:1.5rem;line-height:36px;color:#f8fafc;font-variant-numeric:tabular-nums;overflow:hidden;text-overflow:ellipsis}#home .hc .big.sm{font-size:.95rem}
#home .hc .rs{margin-top:20px;border-top:1px solid rgba(255,255,255,.1)}
#home .hc .rw{display:flex;justify-content:space-between;gap:12px;height:38px;line-height:37px;font-size:.76rem;color:#94a3b8;border-bottom:1px solid rgba(255,255,255,.06)}
#home .hc .rw b{font-weight:400;font-size:.82rem;color:#f1f5f9;font-variant-numeric:tabular-nums;overflow:hidden;text-overflow:ellipsis}
#home .hc .go{margin-top:auto;padding-top:14px;text-align:right;font-size:.74rem;color:var(--a2)}
#home .pp{position:relative;display:flex;align-items:center;gap:24px;height:150px;padding:0 28px;border-radius:4px;color:#1c1917;white-space:nowrap;background:linear-gradient(135deg,#fffefb,#f6f1e6);border:1px solid #e6dfd0;box-shadow:0 1px 2px rgba(60,50,30,.12),0 12px 24px -14px rgba(60,50,30,.4);transition:transform .15s}
#home .pp.go{cursor:pointer}#home .pp.go:hover{transform:translateY(-3px)}
#home .pp img{width:84px;height:104px;object-fit:cover;border-radius:3px}
#home .pp .nm{font:600 1.05rem/1.3 'Libre Baskerville','Noto Serif CJK JP','Noto Serif KR','Noto Serif JP',serif}#home .pp .en{font-size:.74rem;color:#78716c;margin-top:2px}
#home .pp .tag{display:inline-block;min-width:130px;margin-top:12px;padding-top:9px;border-top:1.5px solid var(--pc);font-size:.76rem}#home .pp .co{position:absolute;right:20px;top:16px;font:400 .62rem 'Libre Baskerville',Georgia,serif;color:#a59b87}
.fc{flex:none;border-radius:50%;overflow:hidden;background:#2a2f3a;box-shadow:0 0 0 2px #fff,0 0 0 3.5px var(--pc)}.fc img{width:100%;height:100%;object-fit:cover;display:block}
#home .mr{position:relative;overflow:hidden;display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:28px;border-radius:12px;padding:22px 28px;color:#fff;cursor:pointer;background:#111a2c;box-shadow:0 16px 34px -12px rgba(28,25,23,.55);transition:transform .15s}
#home .mr::before{content:"";position:absolute;inset:0;background:radial-gradient(60% 120% at 0% 0%,rgba(77,124,15,.25),transparent 60%),radial-gradient(50% 120% at 100% 100%,rgba(14,116,144,.22),transparent 60%);pointer-events:none}
#home .mr:hover{transform:translateY(-3px)}#home .mr .st{display:flex}#home .mr .st .fc{margin-left:-12px}#home .mr .st .fc:first-child{margin-left:0}
#home .mr .la{position:relative;min-width:0}#home .mr .who{font-size:.74rem;color:#94a3b8}#home .mr .who b{color:#e2e8f0;font-weight:500;margin-right:8px}
#home .mr .tx{margin-top:5px;font-size:.88rem;color:#f8fafc;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#home .mr .gn{position:relative;display:flex;align-items:center;gap:16px;font-size:.74rem;color:#94a3b8;white-space:nowrap}#home .mr .gn i{width:7px;height:7px;border-radius:50%;background:#4ade80;box-shadow:0 0 10px #4ade80;display:inline-block;margin-right:6px}
#home .mr .gn b{border:1px solid rgba(255,255,255,.25);border-radius:999px;padding:9px 20px;color:#fff;font-weight:500}
@media(max-width:1140px){#home .hcols{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:760px){#home .root{padding:26px 18px 48px}#home .root>h1{font-size:1.7rem!important}#home .hlab{margin:40px 0 16px}#home .hlab b{font-size:1.25rem}
  #home .hcols,#home .hpeople{grid-template-columns:minmax(0,1fr);gap:16px}#home .pp{height:134px;padding:0 20px;gap:18px}#home .pp img{width:72px;height:90px}#home .pp .co{display:none}#home .mr{grid-template-columns:1fr;gap:14px;padding:18px 20px}}
"""


def card(n, title, name, big, sub, rows, day):
    """센터 박스 하나 (대표님 12/28 12:25). n = 센터 화면 번호(누르면 그 화면), name = 큰 값의 이름, rows = 아래 두 줄 (이름, 값), day = 큰 값의 날짜."""
    a, b = CENTER.get(title, ("#64748b", "#94a3b8"))
    rr = "".join(f"<div class='rw'><span>{esc(k)}</span><b>{esc(v)}</b></div>" for k, v in rows)
    dd = f"{day.year}년 {day.month}월 {day.day}일" if day is not None and day == day else ""
    return (f"<div class='hc' data-open='{n}' role='button' tabindex='0' data-day='{dd}' data-name='{esc(title)}' style='--a:{a};--a2:{b}'>"
            f"<div class='w'><i></i>{esc(title)}</div><div class='k'>{esc(name)}</div>"
            f"<div class='big{' sm' if len(str(big)) > 13 else ''}'>{esc(big)}</div><div class='s'>{esc(sub)}</div><div class='rs'>{rr}</div>"
            f"<div class='go'>Open ↗</div></div>")


def base(cards):
    """박스 아래 한 줄: 자료 기준일. 날짜가 다른 센터만 괄호에 따로 적음."""
    ds = [x for x in re.findall(r"data-day='(.*?)' data-name='(.*?)'", "".join(cards)) if x[0]]
    if not ds:
        return ""
    days = [d for d, _ in ds]
    top = max(days, key=days.count)
    etc = ", ".join(f"{t}는 {d.split('년 ')[1]}" for d, t in ds if d != top)
    return f"<div class='base'>자료 기준 : {top}{f' ({etc})' if etc else ''}</div>"


# 페르소나 (대표님 12/26 23:00~23:03): 명함 다섯 장, 사진은 대표님이 주신 것(그림/인물), 직책 · 담당, 맨 끝은 이름 없이 Colloquium 대표.
# 키: 명함 큰 글씨, 명함 작은 글씨, 직책, 담당, 테 색, 미팅 룸 이름
PEOPLE = {"ran": ("堂島 蘭", "Dojima Ran", "부사장", "차트", "#eab308", "도지마 란(堂島 蘭) 부사장"),
          "jin": ("陳價希", "Jin Gahee", "상무", "밸류", "#ef4444", "진가희(陳價希) 상무"),
          "ye": ("葉知秋", "Ye Zhiqiu", "부장", "산업분석", "#84cc16", "예즈추(葉知秋) 부장"),
          "son": ("숀 기자님", "Reporter Sean", "", "국제관계·뉴스", "#22d3ee", "숀 기자님"),
          "ceo": ("Colloquium", "대표", "", "투자 책임자", "#e8e2d3", "대표님")}
ORDER = ["ran", "jin", "ye", "son", "ceo"]


def photo(k):
    """대표님이 주신 사진(홈페이지/그림/인물/k.jpg)"""
    p = os.path.join(HERE, "그림", "인물", f"{k}.jpg")
    return f"<img alt='' src='data:image/jpeg;base64,{base64.b64encode(open(p, 'rb').read()).decode()}'>" if os.path.exists(p) else ""


def face(k, size):
    """미팅 룸의 동그란 사진. 테 색 = 그 사람 색."""
    return f"<div class='fc' style='width:{size}px;height:{size}px;--pc:{PEOPLE[k][4]}'>{photo(k)}</div>"


def person(k, n=None):
    """페르소나 명함, 한 줄에 두 장 (대표님 12/27 12:44). n이 있으면 누르면 그 화면."""
    big, small, t, role, pc, _ = PEOPLE[k]
    go = f" go' data-open='{n}" if n else ""
    return (f"<div class='pp{go}' style='--pc:{pc}'>{photo(k)}<div><div class='nm'>{esc(big)}</div>"
            f"<div class='en'>{esc(small)}</div><div class='tag'>{esc(t + ' · ' if t else '')}{esc(role)}</div></div><div class='co'>Studio Tom &amp; Soo</div></div>")


def meeting():
    """미팅 룸 대화(홈페이지/회의.json)를 읽음. 없으면 빈 대화."""
    p = os.path.join(HERE, "회의.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"day": "", "msgs": []}


def panel(m):
    """첫 화면 미팅 룸 판: 참여자 얼굴 · 마지막 말 · 참여자 수 · Enter (누르면 새 창)."""
    last = next((x for x in reversed(m["msgs"]) if x["who"] != "ceo"), None)
    who = f"<b>{esc(PEOPLE[last['who']][5])}</b>{esc(last.get('time', ''))}" if last else ""
    li = re.search(r"<li>(.*?)</li>", last["html"], re.S) if last else None   # 첫째 줄(번호 글이면 1번)만
    tx = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", li.group(1) if li else re.split(r"<(?:svg|div|br)", last["html"])[0])).strip() if last else ""
    return (f"<div class='mr' onclick='openMeet()' role='button' tabindex='0'><div class='st'>{''.join(face(k, 46) for k in ORDER)}</div>"
            f"<div class='la'><div class='who'>{who}</div><div class='tx'>{esc(tx)}</div></div>"
            f"<div class='gn'><span><i></i>참여자 {len(ORDER)}명</span><b>Enter ↗</b></div></div>")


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
    mem = "".join(f"<div class='mem'>{face(k, 52)}<div><b>{esc(PEOPLE[k][5].split('(')[0] + (' ' + PEOPLE[k][2] if PEOPLE[k][2] else ''))}</b>"
                  f"<span>{esc(PEOPLE[k][3])}</span></div></div>" for k in ["ceo"] + ORDER[:-1])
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
            out.append(f"<div class='m' style='--pc:{PEOPLE[k][4]}'>{face(k, 64)}<div><div class='hd'><b>{esc(PEOPLE[k][5])}</b>"
                       f"<s>{esc(PEOPLE[k][3])}</s>{tm}</div><div class='bd'>{x['html']}{pic}</div></div></div>")
    day = m.get("day", "")
    dd = pd.Timestamp(day) if day else None
    dtxt = f"{dd.year}년 {dd.month}월 {dd.day}일" if dd is not None else ""
    wk = "월화수목금토일"[dd.weekday()] + "요일" if dd is not None else ""
    return (f"<style>{ROOM_CSS}</style><div id='room'><div class='rm'><aside class='rail'><h3>콜로키움_Colloquium</h3>"
            f"<div class='c'>참여자 {len(ORDER)}명</div>{mem}</aside><section class='main'>"
            f"<div class='top'><button class='close' onclick='home()'>Back</button><b>오늘의 미팅</b><span>{dtxt} {wk}</span></div>"
            f"<div class='msgs'>{f'<div class=day>{dtxt}</div>' if dtxt else ''}{''.join(out)}</div>"
            f"<div class='in'><input placeholder='준비 중입니다' disabled aria-label='보낼 말'><button disabled>보내기</button></div></section></div></div>")


def home(cards, staff=(), panel_html=""):
    """첫 화면 짜임을 여기 한 곳에서 다 만든다. 순서: 분석 센터 → 페르소나 → 미팅 룸 (대표님 12/26 22:28 "페르소나 밑에 미팅룸")."""
    lab = lambda en, ko: f"<div class='hlab'><b>{en}</b><span>{ko}</span></div>"   # noqa: E731
    return (f"<style>{HOME_CSS}</style><div class='root'><h1>Studio Tom &amp; Soo</h1>"
            f"{lab('Analysis Centers', '분석 센터')}<div class='hcols'>{''.join(cards)}</div>{base(cards)}"
            f"{lab('Personas', '페르소나')}<div class='hpeople'>{''.join(staff)}</div>"
            f"{lab('Meeting Room', '미팅 룸')}{panel_html}</div>")


BASE = None   # 자료 기준일 (build.main이 넣음)


def section(n, title, body, sub=None):
    """센터 화면 머리. sub를 주면 제목 아래 글을 그것으로 (마켓 센터 '최종 업데이트 : …', 대표님 12/20 21:30)"""
    if sub is None:
        sub = f"자료 기준 : {BASE:%Y.%m.%d}" if BASE is not None and BASE == BASE else ""
    c = CENTER.get(title, ("#334155",))[0]
    return (f"<style>{CSS}</style><div class='ts-sec' style='--c:{c}'><h3>{esc(title)}</h3>"
            f"<div class='sub'>{esc(sub)}</div>{body}</div>")


def ui():
    d = os.path.join(HERE, "ui")
    r = lambda f: open(os.path.join(d, f), encoding="utf-8").read()   # noqa: E731
    return {"css": r("ui.css"), "js": r("ui.js"), "chart": r("chart.js"), "chartcenter": r("chartcenter.js"), "industry": r("industry.js"), "lwc": r("lightweight-charts.js")}


UI_HOOK = ("<style id='ui-css'>{css}</style>"
           "<img alt='' hidden src='data:image/png;base64,AA' onerror=\"if(typeof D!=='undefined'&&D.ui)new Function(D.ui.js)()\">")
