"""수급분석센터 — 한국 4주체(개인·기관·외국인·연기금) 순매수 한눈에 (12/3 의장).
읽는 자료: 가격10년_시장수급(코스피·코스닥 시장 전체), 가격10년_국내수급(유니버스 한국 종목). 단위 백만원 → 억원.
칸: 오늘 · 5일 합 · 20일 합(거래일). 색: 매수 빨강 · 매도 파랑(한국식).
표시 ◆ = '개인 순매도 + 기관 순매수 + 외국인 순매수' 세 부호가 그 기간에 동시에 맞음(판정 기준이 아니라 부호 일치만).
"""
import html

import pandas as pd

WHO = ["개인", "기관", "외국인", "연기금"]
SPAN = [("오늘", 1), ("5일", 5), ("20일", 20)]


def sums(F, code):
    """한 코드 → {기간: {주체: 억원}}, 마지막 날짜"""
    g = F[F["코드"] == code].sort_values("날짜").drop_duplicates("날짜", keep="last")
    if g.empty:
        return None, None
    out = {}
    for nm, n in SPAN:
        t = g.tail(n)
        out[nm] = {w: (pd.to_numeric(t[w], errors="coerce").sum(min_count=1) / 100 if w in t else float("nan")) for w in WHO}
        out[nm]["_n"] = len(t)
    return out, str(g["날짜"].iloc[-1])


def mark(v):
    """개인 매도 + 기관·외국인 매수 부호 일치"""
    p, o, f = v["개인"], v["기관"], v["외국인"]
    return all(x == x for x in (p, o, f)) and p < 0 and o > 0 and f > 0


def cell(x):
    if x != x:
        return "<td class='f4-na'>–</td>"
    cls = "f4-up" if x > 0 else ("f4-dn" if x < 0 else "")
    s = f"{x:+,.0f}".replace("-", "−")
    return f"<td class='{cls}'>{s}</td>"


def table(MF, F, names):
    """MF = 시장수급(코스피·코스닥), F = 국내수급, names = [(티커, 이름)] → HTML"""
    rows, days = [], set()

    def row(label, code, src, sub=""):
        if src is None or src.empty:
            return
        s, d = sums(src, code)
        if s is None:
            return
        days.add(d)
        tds = ""
        for nm, _ in SPAN:
            v = s[nm]
            tds += "".join(cell(v[w]) for w in WHO)
            tds += f"<td class='f4-mk'>{'◆' if mark(v) else ''}</td>"
        rows.append(f"<tr class='{sub}'><th>{html.escape(label)}</th>{tds}</tr>")

    for code, nm in (("KOSPI", "코스피 전체"), ("KOSDAQ", "코스닥 전체")):
        row(nm, code, MF, "f4-mkt")
    if F is not None and len(F):
        F = F.copy()
        F["코드"] = F["코드"].astype(str).str.zfill(6)
        F["날짜"] = F["날짜"].astype(str)
    for t, nm in names:
        row(nm, t.split(".")[0], F)
    if not rows:
        return "<div class='warn'>수급 자료가 없습니다</div>"
    head1 = "".join(f"<th colspan='5' class='f4-g'>{nm}</th>" for nm, _ in SPAN)
    head2 = "".join("".join(f"<th>{w}</th>" for w in WHO) + "<th title='개인 매도 + 기관·외국인 매수'>◆</th>" for _ in SPAN)
    last = max(days)
    last = f"{last[:4]}-{last[4:6]}-{last[6:8]}" if last[:8].isdigit() else last
    return (CSS + f"<div class='note'>기준 날짜 {last} · 단위 억 원(순매수 거래대금) · 5일·20일 = 최근 거래일 합 · "
            "<span class='f4-up'>빨강 = 순매수</span> · <span class='f4-dn'>파랑 = 순매도</span> · "
            "◆ = 개인 순매도와 기관·외국인 순매수가 같은 기간에 함께 나옴(부호만 봄) · 연기금 = 한투 '기금'</div>"
            f"<div class='f4-wrap'><table class='f4'><thead><tr><th rowspan='2'>구분</th>{head1}</tr><tr>{head2}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>")


CSS = """<style>
.f4-wrap{overflow-x:auto;margin:6px 0 4px;border-radius:12px;box-shadow:0 2px 12px rgba(15,23,42,.06)}
table.f4{border-collapse:separate;border-spacing:0;width:100%;font-size:.86rem;background:#fff;font-variant-numeric:tabular-nums}
table.f4 th,table.f4 td{padding:7px 9px;text-align:right;border-bottom:1px solid #eef0f4;white-space:nowrap}
table.f4 thead th{background:#0f172a;color:#e5e7eb;font-weight:600;font-size:.8rem;border-bottom:none}
table.f4 thead tr:first-child th{font-size:.9rem;color:#fff}
table.f4 thead th.f4-g{text-align:center;border-left:2px solid #334155}
table.f4 tbody th{text-align:left;font-weight:700;color:#111827;background:#f8fafc;position:sticky;left:0}
table.f4 tr.f4-mkt th,table.f4 tr.f4-mkt td{background:#f1f5f9;font-weight:700}
table.f4 tr.f4-mkt:last-of-type td,table.f4 tr.f4-mkt:last-of-type th{border-bottom:2px solid #cbd5e1}
table.f4 td.f4-mk{text-align:center;color:#a0412d;font-size:1rem;border-right:2px solid #e2e8f0;width:28px}
.f4-up{color:#e0313b;font-weight:600}.f4-dn{color:#1f5fd6;font-weight:600}.f4-na{color:#cbd5e1}
table.f4 tbody tr:hover td,table.f4 tbody tr:hover th{background:#fff7ed}
</style>"""
