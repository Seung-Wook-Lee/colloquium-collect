"""예즈추 부장 산업분석 보고 화면 (대표님 12/26 13:44 이름, 14:01 보고 틀)

읽는 것 (사본): 산업_보고.parquet = 보고 글과 목록 (클로드가 씀) · 산업_가격.parquet = 비교 주식 종가 · 산업_지표.parquet = 월·분기 지표. 분석 기업과 유니버스 종목 주가는 ctx["Cl"]
글은 이 코드에 없다 (저장소가 공개라 드라이브에만 둠). 글 속 표시를 만나면 그 자리에 표나 그래프를 넣는다:
  {{지표표}}  {{표 묶음|칸,칸}}  {{주식 묶음}}  {{작게 묶음}}  {{주가}}  {{증가율 번호|시작 해|높이}}  {{값 번호|시작 해|높이|나누는 수}}  {{막대 번호|개수|월}}
  {{분기 번호|증가율|높이|시작}} (분기 값, 증가율이면 1년 전 같은 분기 대비)  {{강도 묶음|기준 티커|시작 날}} (기준 대비 상대 강도 막대와 작은 그래프)  {{선 번호,번호|시작|높이|이름,이름}}  {{검색 번호|시작|높이}} (검색량과 분석 기업 주가, 주가는 그 기간 최고 = 100)  {{나라 번호앞|해}} (나라별 그 해 합)
빨라짐 = 석 달 평균의 1년 전 대비 증가율이 앞 달보다 높음. 주가 고점·저점 = 닷새 평균의 최근 1년 최고와 그 뒤 최저.
나오는 것: {"key": "7", "section", "top"} (첫 화면 기업분석 센터를 누르면 열림)
"""
import base64
import html
import json
import os
import re

import numpy as np
import pandas as pd

START = "2024-12-31"   # 주가 비교 그래프의 100
NATION = {"US": "미국", "GB": "영국", "DE": "독일", "IT": "이탈리아", "FR": "프랑스", "BE": "벨기에", "ES": "스페인", "AU": "호주",
          "GR": "그리스", "PT": "포르투갈", "CZ": "체코", "KR": "한국", "JP": "일본"}
esc = html.escape
day = lambda d: f"{d:%Y-%m-%d}"   # noqa: E731
md = lambda d: f"{d.month}/{d.day}"   # noqa: E731
col = lambda v, t: f"<td class='n {'g' if v > 0 else 'r' if v < 0 else ''}'>{t}</td>"   # noqa: E731


class Report:
    """기업 하나의 보고: 자료를 읽어 글 속 표시를 표·그래프로 바꿈"""

    def __init__(self, tk, w, price, ind):
        self.tk, self.w, self.ind, self.charts, self.price = tk, w, ind, [], price
        self.name = w["기업이름"].iloc[0]
        text = lambda k: list(w[w["항목"] == k].sort_values("값")["글"])   # noqa: E731
        self.body, self.items, self.base = text("본문"), [x.split("|") for x in text("지표")], pd.Timestamp(text("기준일")[0])
        self.groups = {k[3:]: [(x.split("|") + ["", ""])[:4] for x in text(k)] for k in w["항목"].unique() if k.startswith("주식 ")}
        cols = [tk] + [s[0] for g in self.groups.values() for s in g]
        P = pd.DataFrame({c: price(c) for c in dict.fromkeys(cols)}).sort_index()
        self.P = P[P.index.dayofweek < 5].ffill().loc[START:]
        self.ix = self.P / self.P.iloc[0] * 100
        self.days = price(tk).loc[START:].index   # 그래프 점은 분석 기업의 거래일

    # ---- 계산
    def mean(self, g):
        """묶음 평균: 날마다 오르내린 폭의 평균을 이어 붙임"""
        return np.exp(np.log(self.P[[s[0] for s in self.groups[g]]]).diff().mean(axis=1).fillna(0).cumsum()) * 100

    def turn(self, s):
        """(고점 날, 저점 날, 고점에서 저점 %, 기준일 이후 %)"""
        x = s.rolling(5, min_periods=1).mean()
        h = x[x.index[-1] - pd.DateOffset(years=1):].idxmax()
        lo = x[h:].idxmin()
        return h, lo, round((x[lo] / x[h] - 1) * 100), round((s.iloc[-1] / s.asof(self.base) - 1) * 100)

    def growth(self, ids, months=3):
        """1년 전 대비 증가율 %. 번호가 여럿이면(+) 회사마다 셈해 평균"""
        out = []
        for i in ids.split("+"):
            m = self.ind[i].rolling(1 if i == "빅테크" else months).mean()   # 빅테크 투자는 분기 값 그대로
            out.append((m / m.reindex(m.index - pd.DateOffset(years=1)).values - 1) * 100)
        return pd.concat(out, axis=1).mean(axis=1, skipna=False).dropna()

    # ---- 그래프: 숫자만 넘기고 그리기는 ui/industry.js
    def chart(self, kind, S, **o):
        self.charts.append({"k": kind, "s": [{"n": n, "c": c, "d": [[day(i), round(float(v), 2)] for i, v in s.items()]} for n, c, s in S], **o})
        return f"<div class='ch' data-c='{len(self.charts) - 1}'></div>"

    def pair(self, name, s, h, marks=True, own=True):
        """어느 주가와 분석 기업 주가 (닷새 평균, 2024년 말 100)"""
        sm = lambda x: x.rolling(5, min_periods=1).mean().reindex(self.days).dropna()   # noqa: E731
        me = self.ix[self.tk]
        mk = [[0, day(self.turn(s)[0])], [1, day(self.turn(me)[0])]] if marks else []
        return self.chart("line", [(name, 0, sm(s)), (self.name, 1, sm(me))], log=1, h=h, marks=mk)

    def put(self, m):
        kind, _, a = m.group(1).partition(" ")
        a = (a.split("|") + ["", "", ""])[:4]
        if kind == "지표표":
            return self.table_ind()
        if kind == "표":
            return self.table(a[0], a[1].split(","))
        if kind == "주식":
            n = f"{len(self.groups[a[0]])}개 평균"
            return (f"<div class='key'><span><i></i>{n}</span><span><i class='b'></i>{esc(self.name)}</span></div>"
                    + self.pair(n, self.mean(a[0]), int(a[1] or 270)))
        if kind == "작게":
            return "<div class='sm'>" + "".join(f"<div><h4>{esc(n)}<span>{esc(j)}</span></h4>{self.pair(n, self.ix[t], 150)}</div>" for t, n, j, _ in self.groups[a[0]]) + "</div>"
        if kind == "주가":
            s = self.P[self.tk].reindex(self.days).dropna()
            return self.chart("line", [(self.name, 0, s)], h=210, marks=[[0, day(s.idxmax()), f"{s.max():,.0f}"], [0, day(s.index[-1]), f"{s.iloc[-1]:,.0f}", "end"]])
        if kind == "증가율":
            return self.chart("line", [("증가율", 0, self.growth(a[0])[a[1] or "2024-07":])], u="%", mon=1, end=1, h=int(a[2] or 170))
        if kind == "값":
            return self.chart("line", [("값", 0, self.ind[a[0]][a[1] or "2024-07":] / float(a[3] or 1))], mon=1, h=int(a[2] or 170))
        if kind == "막대":
            return self.chart("bar", [("", 0, self.ind[a[0]].iloc[-int(a[1] or 15):])], h=180, mon=int(a[2] == "월"))
        if kind == "선":
            S = [(n, i, self.ind[k][a[1] or "2023-01":]) for i, (k, n) in enumerate(zip(a[0].split(","), a[3].split(",")))]
            key = "".join(f"<span><i{' class=b' if i else ''}></i>{esc(n)}</span>" for n, i, _ in S)
            return (f"<div class='key'>{key}</div>"
                    + self.chart("line", S, mon=1, h=int(a[2] or 170)))
        if kind == "분기":
            q = self.ind[a[0]]
            q = (q / q.shift(4) - 1) * 100 if a[1] == "증가율" else q
            return self.chart("line", [(a[1] or "값", 0, q.dropna()[a[3] or "2022":])], u="%", mon=1, h=int(a[2] or 140))
        if kind == "강도":
            S = [(n, j, self.P[t] / self.P[a[1]]) for t, n, j, _ in [[self.tk, self.name, "분석 기업", ""]] + self.groups[a[0]]]
            S = sorted([(n, j, r[a[2]:] / r[a[2]:].iloc[0] * 100) for n, j, r in S], key=lambda z: -z[2].iloc[-1])
            top = max(abs(r.iloc[-1] - 100) for _, _, r in S)
            bars = "".join(f"<tr><td>{esc(n)}</td><td><i class='{'up' if r.iloc[-1] > 100 else 'dn'}' style='width:{abs(r.iloc[-1] - 100) / top * 50:.0f}%'></i></td>{col(r.iloc[-1] - 100, f'{r.iloc[-1] - 100:+.1f}')}</tr>"
                           for n, _, r in S)
            sm = "".join(f"<div><h4>{esc(n)}<span>{esc(j)}</span></h4>{self.chart('line', [(n, 0, r.reindex(self.days).dropna())], h=110, log=1)}</div>" for n, j, r in S)
            return f"<table class='hb rs'>{bars}</table><div class='sm'>{sm}</div>"
        if kind == "검색":
            g = self.ind[a[0]][a[1] or "2024-01":]
            p = self.price(self.tk).asof(g.index)
            return (f"<div class='key'><span><i></i>검색량</span><span><i class='b'></i>{esc(self.name)} 주가 (최고 = 100)</span></div>"
                    + self.chart("line", [("검색량", 0, g), ("주가", 1, p / p.max() * 100)], h=int(a[2] or 150)))
        if kind == "나라":
            v = {t[len(a[0]) + 1:]: s for t, s in self.ind.items() if t.startswith(a[0] + "_") and t.count("_") == 1}
            last = v["WORLD"].index[-1]
            y = {k: s[str(a[1] or last.year)].sum() for k, s in v.items() if k != "WORLD"}
            top = max(y.values())
            return (f"<p class='m'>{a[1] or last.year}년 1~{last.month}월 합, 백만 유로</p><table class='hb'>"
                    + "".join(f"<tr><td>{NATION.get(k, k)}</td><td><i style='width:{x / top * 100:.0f}%'></i></td><td class='n'>{x:,.0f}</td></tr>"
                              for k, x in sorted(y.items(), key=lambda z: -z[1])) + "</table>")
        raise ValueError(f"모르는 표시 {m.group(0)}")

    # ---- 표
    def table_ind(self):
        """눈여겨볼 산업 지표 한눈에: 좋아지는 것 % 먼저"""
        rows, good = "", 0
        for i, (kind, ids, name, nxt) in enumerate(self.items, 1):
            if kind == "주식":
                v = self.turn(self.mean(ids))[3]
                a, b, up, word = md(self.base), f"{v:+d}%", v > 0, ("오름" if v > 0 else "내림")
            else:
                g = self.growth(ids)
                f = lambda v: f"{v:+.0f}%" if abs(v) >= 30 else f"{v:+.1f}%"   # noqa: E731
                a, b, up = f"{f(g.iloc[-2])} ({g.index[-2].month}월)", f"{f(g.iloc[-1])} ({g.index[-1].month}월)", g.iloc[-1] > g.iloc[-2]
                word = "빨라짐" if up else "느려짐"
            good += up
            rows += (f"<tr><td><i class='no'>{i}</i>{esc(name)}</td><td class='n'>{a}</td><td class='n'>{b}</td>"
                     f"<td class='{'g' if up else 'r'}'>{word}</td><td class='m'>{esc(nxt)}</td></tr>")
        n = len(self.items)
        return (f"<p class='cap'>좋아지는 지표 <b>{good / n * 100:.0f}% ({n}개 중 {good}개)</b></p><div class='scroll ix'><table><thead><tr><th>지표</th><th class='n'>앞 달(분기)</th>"
                f"<th class='n'>지금</th><th>방향</th><th>다음 발표</th></tr></thead><tbody>{rows}</tbody></table></div>")

    def table(self, g, cols):
        """비교 주식 표. 칸: 고점·저점·하락·이후·비중·매출"""
        rev = None
        rows = ""
        for t, n, j, x in self.groups[g] + ([[self.tk, self.name, "분석 기업", ""]] if "비중" not in cols else []):
            h, lo, f, b = self.turn(self.ix[t])
            cell = {"고점": lambda: f"<td class='n'>{md(h)}</td>", "저점": lambda: f"<td class='n'>{md(lo)}</td>", "하락": lambda: col(f, f"{f}%"),
                    "이후": lambda: col(b, f"{b:+d}%"), "비중": lambda: f"<td class='n'>{esc(x)}</td>"}
            if "매출" in cols:
                s = self.growth("TW" + t.split(".")[0], 1)
                rev = s.index[-1].month
                cell["매출"] = lambda: f"<td class='n'>{s.iloc[-1]:+.0f}%</td>"
            rows += f"<tr><td>{esc(n)}</td><td>{esc(j)}</td>{''.join(cell[c]() for c in cols)}</tr>"
        head = {"고점": "고점", "저점": "저점", "하락": "고점에서 저점", "이후": f"{md(self.base)} 이후", "비중": "서버 비중", "매출": f"{rev}월 매출"}
        return (f"<div class='scroll st'><table><thead><tr><th>회사</th><th>하는 일</th>{''.join(f'<th class=n>{head[c]}</th>' for c in cols)}</tr></thead>"
                f"<tbody>{rows}</tbody></table></div>")

    def html(self):
        d = pd.Timestamp(self.w["날짜"].iloc[0])
        en = list(self.w[self.w["항목"] == "영문이름"]["글"])
        top = (f"<h1>{esc(self.name)}{f' <span>{esc(en[0])} · {esc(self.tk)}</span>' if en else ''}</h1><p class='by'>산업분석 예즈추(葉知秋) 부장 · 글은 {d.year}년 {d.month}월 {d.day}일, "
               f"표와 그래프는 {self.days[-1].month}월 {self.days[-1].day}일 주가까지</p>")
        return top + "".join(f"<section>{re.sub(r'{{(.+?)}}', self.put, x)}</section>" for x in self.body)


def run(ctx, copy="사본"):
    rd = lambda n: pd.read_parquet(os.path.join(copy, n)).assign(날짜=lambda d: pd.to_datetime(d["날짜"]))   # noqa: E731
    W, V, X = rd("산업_보고.parquet"), rd("산업_지표.parquet"), rd("산업_가격.parquet")
    ind = {t: g.set_index("날짜")["값"].sort_index() for t, g in V[V["항목"] == "값"].groupby("티커")}
    px = {t: g.set_index("날짜")["값"].sort_index() for t, g in X.groupby("티커")}
    price = lambda t: ctx["Cl"][t.split(".")[0]].dropna() if t.split(".")[0] in ctx["Cl"] else px[t]   # noqa: E731  유니버스에 있으면 매일 받는 가격을 먼저
    done = []
    for tk in W[W["항목"] == "본문"].sort_values("번호")["티커"].unique():   # 비교 주식 목록만 있는 기업은 보고를 만들지 않음
        w = W[W["티커"] == tk]
        r = Report(tk, w[w["날짜"] == w["날짜"].max()], price, ind)   # 가장 최근에 쓴 보고
        done.append((r.name, tk, r.html(), r.charts))
    here = os.path.dirname(os.path.abspath(__file__))
    sp = os.path.join(copy, "산업_시안.parquet")   # 시안 보고서 (대표님 12/28 01:22 "지금까지 만든 시안 전부"): 글은 드라이브에만, 숫자·그래프는 쓴 날 그대로
    S = pd.read_parquet(sp).sort_values("번호") if os.path.exists(sp) else pd.DataFrame(columns=["번호", "기업", "티커", "찾기", "html"])
    items = [{"n": n, "t": t, "a": [], "p": i} for i, (n, t, _, _) in enumerate(done) if t not in set(S["티커"])]   # 시안이 있는 기업은 시안만
    items += [{"n": r.기업, "t": r.티커, "a": [a for a in r.찾기.split(",") if a], "h": r.html} for r in S.itertuples()]
    face = os.path.join(os.path.dirname(os.path.dirname(here)), "..", "홈페이지", "그림", "인물", "ye.jpg")
    face = "data:image/jpeg;base64," + base64.b64encode(open(face, "rb").read()).decode() if os.path.exists(face) else ""
    js = json.dumps([c for _, _, _, c in done], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    lst = json.dumps({"face": face, "items": items}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    pages = "".join(f"<div class='pg' hidden>{h}</div>" for _, _, h, _ in done)
    print(f"[예즈추] 보고 {len(items)}개: {', '.join(x['n'] for x in items)}", flush=True)
    top = []   # 첫 화면 수치 (단위: 빅테크 십억 달러, 콴타 대만 달러, 건설기계 백만 달러). 값이 없으면 그 칸만 —
    for name, k, f, when in (("빅테크 4곳 투자", "빅테크", lambda s: f"{s.iloc[-1] * 10:,.0f}억 달러", "{}월 말 분기"),
                             ("콴타 매출, 1년 전보다", "TW2382", lambda s: f"{(s.iloc[-1] / s[s.index[-1] - pd.DateOffset(years=1)] - 1) * 100:+.0f}%", "{}월"),
                             ("건설기계 {}월 새 주문", "A33CNO", lambda s: f"{s.iloc[-1] / 100:,.0f}억 달러", None)):
        try:
            m = ind[k].index[-1].month
            top.append((name.format(m), f(ind[k]).replace("-", "−"), when and when.format(m)))
        except (KeyError, IndexError):
            top.append((name.replace("{}월 ", ""), "—", None))
    return {"key": "7", "top": {"b": top}, "section": f"<div class='yz'><div class='log'></div>{pages}<script type='application/json' class='yzd'>{js}</script>"
                                   f"<script type='application/json' class='yzl'>{lst}</script></div>"}
