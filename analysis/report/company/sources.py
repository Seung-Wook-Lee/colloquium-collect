"""기업·ETF 보고서 글 자료를 코드로 받음.

받는 것과 출처(모두 원문 그대로, AI가 고르거나 고쳐 쓰지 않음):
- profile: yfinance 회사 정보(소개·업종·홈페이지·직원 수·본사)            → 야후
- targets: yfinance 증권사 의견·목표 주가 변경 기록, 최근 days일             → 야후
- news: yfinance 기사 + 구글 뉴스(언론사 기사), 최근 days일                 → 야후·언론사
- history: ① 회사 홈페이지의 About·History·연혁 쪽 ② 미국 = SEC 10-K '사업' 칸(edgartools)
           ③ 위키백과(한국어 문서 먼저). 앞에서 찾으면 뒤도 함께 붙임(출처 표시).
- customers: SEC 10-K에서 고객 숫자가 든 문장(고객 수·대형 고객·매출 비중)                → SEC
- earnings: 가장 최근 실적 발표(8-K item 2.02 첨부 EX-99.1)의 요점 줄·경영진 말              → SEC
"""
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests

UA = {"User-Agent": "colloquium-research research-bot"}   # 브라우저인 척하지 않음
WIKI_UA = {"User-Agent": "colloquium-research research-bot"}
YEAR = re.compile(r"\b(18[5-9]\d|19\d\d|20[0-2]\d)\b")


def get(url, params=None, headers=UA, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=30)
            if r.ok:
                return r
            print(f"[받기 {r.status_code}] {url}")
        except requests.RequestException as e:
            print(f"[받기 실패] {url}: {e}")
        time.sleep(2 * (i + 1))
    return None


# ---------- 야후 (yfinance) ----------
def _yf(t):
    import yfinance as yf
    return yf.Ticker(t)


def profile(t):
    try:
        i = _yf(t).info or {}
    except Exception as e:  # noqa: BLE001
        print(f"[야후 정보 실패] {e}")
        i = {}
    keys = ["longName", "shortName", "quoteType", "longBusinessSummary", "website", "sector", "industry",
            "fullTimeEmployees", "city", "state", "country", "category", "fundFamily", "totalAssets",
            "annualReportExpenseRatio", "netExpenseRatio", "yield", "fundInceptionDate",
            "targetMeanPrice", "targetHighPrice", "targetLowPrice", "numberOfAnalystOpinions", "recommendationKey"]
    return {k: i.get(k) for k in keys}


def targets(t, days):
    """→ 날짜·회사·의견(이전→지금)·행동·목표(이전→지금), 최근 days일"""
    try:
        u = _yf(t).upgrades_downgrades
    except Exception as e:  # noqa: BLE001
        print(f"[야후 목표 주가 실패] {e}")
        return pd.DataFrame()
    if u is None or u.empty:
        return pd.DataFrame()
    u = u.reset_index()
    d = pd.to_datetime(u.iloc[:, 0]).dt.tz_localize(None)
    u.insert(0, "날짜", d)
    u = u[u["날짜"] >= pd.Timestamp.now() - pd.Timedelta(days=days)]
    return u.sort_values("날짜", ascending=False).reset_index(drop=True)


def news(t, name, days):
    """→ 날짜·언론사·제목·링크·출처, 최근 days일, 같은 제목은 하나"""
    rows = []
    try:
        for n in _yf(t).get_news(count=50) or []:
            c = n.get("content", n)
            when = c.get("pubDate") or c.get("providerPublishTime")
            rows.append({"날짜": pd.Timestamp(when, unit="s") if isinstance(when, (int, float)) else pd.Timestamp(when).tz_localize(None)
                         if pd.Timestamp(when).tzinfo is None else pd.Timestamp(when).tz_convert(None),
                         "언론사": (c.get("provider") or {}).get("displayName", c.get("publisher", "")),
                         "제목": c.get("title", ""),
                         "링크": (c.get("canonicalUrl") or {}).get("url", c.get("link", "")), "출처": "야후"})
    except Exception as e:  # noqa: BLE001
        print(f"[야후 기사 실패] {e}")
    base = re.sub(r"[,.]? ?(Inc|Corp|Corporation|Co|Ltd|plc|N\.V|S\.A|Holdings)\.?$", "", name or t, flags=re.I).strip()
    for qq in (f'"{base}" price target', f'"{base}"'):
        r = get("https://news.google.com/rss/search", {"q": f"{qq} when:{days}d", "hl": "en-US", "gl": "US", "ceid": "US:en"})
        if not r:
            continue
        for it in ET.fromstring(r.content).findall(".//item"):
            title = it.findtext("title") or ""
            rows.append({"날짜": pd.Timestamp(parsedate_to_datetime(it.findtext("pubDate"))).tz_convert(None),
                         "언론사": it.findtext("source") or "", "제목": title.rsplit(" - ", 1)[0] if " - " in title else title,
                         "링크": it.findtext("link") or "", "출처": "구글 뉴스"})
    d = pd.DataFrame(rows, columns=["날짜", "언론사", "제목", "링크", "출처"])
    if d.empty:
        return d
    d = d[d["날짜"] >= pd.Timestamp.now() - pd.Timedelta(days=days)]
    key = re.escape(base.split()[0]) if base else re.escape(t)
    d = d[d["제목"].str.contains(rf"\b(?:{key}|{re.escape(t.split('.')[0])})\b", case=False, regex=True)]   # 이 회사 이름이 제목에 있는 기사만
    d["k"] = d["제목"].str.lower().str.replace(r"[^a-z0-9가-힣]", "", regex=True)
    return d.sort_values("날짜", ascending=False).drop_duplicates("k").drop(columns="k").reset_index(drop=True)


def news_ko(name_ko, days, t=None):
    """한국어 기사 (구글 뉴스 한국판 검색) → 날짜·언론사·제목·링크, 최근 days일, 회사 이름이 제목에 있는 것만"""
    rows = []
    for q in [x for x in (name_ko, t) if x]:
        r = get("https://news.google.com/rss/search", {"q": f"{q} when:{days}d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
        if not r:
            continue
        for it in ET.fromstring(r.content).findall(".//item"):
            title = it.findtext("title") or ""
            rows.append({"날짜": pd.Timestamp(parsedate_to_datetime(it.findtext("pubDate"))).tz_convert(None),
                         "언론사": it.findtext("source") or "", "제목": title.rsplit(" - ", 1)[0] if " - " in title else title,
                         "링크": it.findtext("link") or ""})
    d = pd.DataFrame(rows, columns=["날짜", "언론사", "제목", "링크"])
    if d.empty:
        return d
    d = d[d["날짜"] >= pd.Timestamp.now() - pd.Timedelta(days=days)]
    d = d[d["제목"].str.contains("[가-힣]", regex=True)]                       # 한국어 제목만
    if name_ko:
        d = d[d["제목"].str.contains(re.escape(name_ko), regex=True)]
    d["k"] = d["제목"].str.replace(r"[^0-9가-힣a-zA-Z]", "", regex=True)
    return d.sort_values("날짜", ascending=False).drop_duplicates("k").drop(columns="k").reset_index(drop=True)


def earnings_dates(t, n=12):
    """실적 발표일(SEC 8-K item 2.02 제출일) 최근 n개 → 날짜 목록"""
    try:
        from edgar import Company, set_identity
        set_identity("colloquium-research research-bot")
        fs = Company(t).get_filings(form="8-K").head(80)
        return sorted({pd.Timestamp(str(f.filing_date)) for f in fs if "2.02" in str(getattr(f, "items", ""))})[-n:]
    except Exception as e:  # noqa: BLE001
        print(f"[실적 발표일 실패] {e}")
        return []


# ---------- 기사 제목의 목표 주가 ----------
NUM = r"\$?\s?([\d,]+(?:\.\d+)?)"
FIRM_AT = re.compile(r"(?:\bat|\bby(?: (?i:analysts) at)?)\s+([A-Z][\w&.\- ]{1,40}?)(?:\s*$|\s*[,;(]| -| –|:)")
FIRM_HEAD = re.compile(r"^(?:\w+ \(\w+:?\w*\) )?([A-Z][\w&.\- ]{1,30}?)\s+(?:lowers|raises|cuts|boosts|lifts|trims|reiterates|maintains|"
                       r"sets|upgrades|downgrades|initiates|hikes|slashes|reduces|increases|keeps)\b", re.I)
TO_FROM = re.compile(r"to " + NUM + r"\s*(?:from|vs\.?)\s*" + NUM, re.I)
FROM_TO = re.compile(r"from " + NUM + r"\s*to\s*" + NUM, re.I)
ONE = re.compile(r"(?:price target|target price|PT)[^$\d]{0,30}" + NUM + r"|" + NUM + r"(?:\.00)?\s*(?:price target|target)", re.I)


RATING = {"buy", "strong buy", "sell", "hold", "neutral", "equal-weight", "equal weight", "overweight", "underweight",
          "outperform", "underperform", "market perform", "sector perform", "peer perform", "positive", "negative",
          "in-line", "accumulate", "reduce", "market outperform", "sector outperform"}


def _f(x):
    try:
        v = float(str(x).replace(",", ""))
        return v if 1 <= v <= 100000 else None
    except (TypeError, ValueError):
        return None


def headline_targets(d):
    """기사 제목 → 날짜·회사·이전·새 목표·언론사·제목·링크. 제목에 쓰인 숫자만(짐작하지 않음)."""
    out = []
    for _, r in (d if d is not None else pd.DataFrame(columns=["제목"])).iterrows():
        s = r["제목"]
        if not re.search(r"target", s, re.I):
            continue
        old = new = None
        m = TO_FROM.search(s)
        if m:
            new, old = _f(m.group(1)), _f(m.group(2))
        elif FROM_TO.search(s):
            m = FROM_TO.search(s)
            old, new = _f(m.group(1)), _f(m.group(2))
        else:
            m = ONE.search(s)
            if m:
                new = _f(m.group(1) or m.group(2))
        if new is None:
            continue
        firm = ""
        for rx in (FIRM_HEAD, FIRM_AT):
            for f in rx.finditer(s):
                x = f.group(1).strip()
                if x.lower() not in RATING and not re.match(r"^(snowflake|stock|shares|analysts?|the|wall street)$", x, re.I) \
                        and not x.lower().startswith(("snow", "nyse", "nasdaq")):
                    firm = x
                    break
            if firm:
                break
        out.append({"날짜": r["날짜"], "회사": firm, "이전": old, "새 목표": new, "언론사": r["언론사"], "제목": s, "링크": r["링크"]})
    t = pd.DataFrame(out, columns=["날짜", "회사", "이전", "새 목표", "언론사", "제목", "링크"])
    if t.empty:
        return t
    t["k"] = t["회사"].str.lower().str.replace(r"[^a-z]", "", regex=True)
    t = t.assign(_o=t["이전"].isna()).sort_values(["_o", "날짜"], ascending=[True, False]).drop(columns="_o")   # 이전 값이 있는 줄을 남김
    t = pd.concat([t[t["k"] != ""].drop_duplicates(["k", "새 목표"]), t[t["k"] == ""].drop_duplicates("새 목표")])
    return t.drop(columns="k").sort_values("날짜", ascending=False).reset_index(drop=True)


# ---------- 회사 홈페이지 ----------
PAGE_WORDS = re.compile(r"history|our-story|our story|about|company|heritage|milestone|연혁|역사|회사소개|기업소개|회사 소개", re.I)


def _text(html):
    from bs4 import BeautifulSoup
    s = BeautifulSoup(html, "html.parser")
    for x in s(["script", "style", "nav", "footer", "header", "noscript"]):
        x.decompose()
    out = []
    for e in s.find_all(["p", "li", "h2", "h3", "dd", "dt"]):
        w = " ".join(e.get_text(" ", strip=True).split())
        if 25 <= len(w) <= 600:
            out.append(w)
    return out, s


def homepage(site):
    """홈페이지 → (역사 줄들, 쪽 주소). 해가 적힌 문장만."""
    if not site:
        return [], None
    r = get(site)
    if not r:
        return [], None
    _, s = _text(r.text)
    host = urlparse(r.url).netloc
    links = []
    for a in s.find_all("a", href=True):
        h = urljoin(r.url, a["href"])
        lab = " ".join(a.get_text(" ", strip=True).split()) + " " + h
        if urlparse(h).netloc.endswith(host.replace("www.", "")) and PAGE_WORDS.search(lab):
            score = 3 if re.search(r"history|연혁|역사|story|milestone|heritage", lab, re.I) else 1
            links.append((score, h))
    seen = set()
    for _, h in sorted(links, key=lambda x: -x[0])[:6]:
        if h in seen:
            continue
        seen.add(h)
        rr = get(h, tries=1)
        if not rr:
            continue
        lines, _ = _text(rr.text)
        hist = [x for x in lines if YEAR.search(x)]
        if len(hist) >= 3:
            return list(dict.fromkeys(hist))[:25], h
    return [], None


# ---------- SEC 10-K (미국) ----------
def tenk(t):
    """→ (소개 첫 문단들, 역사 문장들, 10-K 주소)"""
    try:
        from edgar import Company, set_identity
        set_identity("colloquium-research research-bot")   # 다른 SEC 수집 코드와 같은 이름
        f = Company(t).get_filings(form="10-K").latest()
        doc = f.obj()
        body = str(doc["Item 1"] or "")
    except Exception as e:  # noqa: BLE001
        print(f"[10-K 실패] {e}")
        return [], [], None
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", body) if len(p.split()) > 12]
    sents = re.split(r"(?<=[.])\s+", " ".join(paras))
    hist = [x for x in sents if re.search(r"\b(founded|incorporated|established|acquired|initial public offering|IPO)\b", x, re.I)
            and YEAR.search(x)]
    return paras[:4], list(dict.fromkeys(hist))[:10], getattr(f, "filing_url", None) or getattr(f, "url", None)


# ---------- 주요 고객·최근 실적 발표 (SEC, edgartools) ----------
def customers(t):
    """10-K '사업'·'경영진 분석'에서 고객 숫자가 든 문장(원문) → (문장들, 10-K 주소)"""
    try:
        from edgar import Company, set_identity
        set_identity("colloquium-research research-bot")
        f = Company(t).get_filings(form="10-K").latest()
        d = f.obj()
        txt = " ".join(" ".join(str(d[k] or "") for k in ("Item 1", "Item 7")).split())
    except Exception as e:  # noqa: BLE001
        print(f"[10-K 고객 실패] {e}")
        return [], None
    sents = re.split(r"(?<=[.])\s+(?=[A-Z])", txt)
    who = re.compile(r"\b(customers?|clients?)\b", re.I)
    num = re.compile(r"\d")
    key = re.compile(r"(customers|Forbes|Global 2000|Fortune|10% of|largest customer|accounted for|retention|greater than \$)", re.I)
    out = [x for x in sents if who.search(x) and num.search(x) and key.search(x) and len(x) < 500]
    return list(dict.fromkeys(out))[:10], getattr(f, "filing_url", None) or getattr(f, "url", None)


def earnings(t):
    """가장 최근 실적 발표(8-K item 2.02의 EX-99.1) → dict(날짜, 주소, 제목, 요점 줄들, 경영진 말)"""
    try:
        from edgar import Company, set_identity
        set_identity("colloquium-research research-bot")
        f = next(x for x in Company(t).get_filings(form="8-K").head(20) if "2.02" in str(getattr(x, "items", "")))
        ex = next(a for a in f.attachments if str(a.document_type).upper().startswith("EX-99"))
        txt = ex.text() or ""
    except Exception as e:  # noqa: BLE001
        print(f"[실적 발표 실패] {e}")
        return None
    lines = [" ".join(x.split()) for x in txt.splitlines() if x.strip()]
    bul = [x.lstrip("•·-* ").strip() for x in lines if x[:1] in "•·" and re.search(r"\d", x)]
    quotes = [x for x in lines if ("“" in x or '"' in x) and re.search(r"said|says", x) and len(x) < 900]
    return {"날짜": str(f.filing_date), "주소": getattr(ex, "url", None), "제목": lines[0] if lines else "",
            "부제": lines[1] if len(lines) > 1 else "", "요점": bul[:14], "말": quotes[:3]}


def _num(m, unit=None):
    v = float(m.replace(",", ""))
    return v * {"billion": 1e9, "million": 1e6}.get((unit or "").lower(), 1)


def kpi(t, n=10):
    """지난 n번 실적 발표(8-K 2.02 EX-99.1)에서 회사가 직접 내는 핵심 숫자 → 표(발표일마다 한 줄).
    제품 매출·증가율, 순매출 유지율, 100만 달러 넘는 고객 수, 남은 계약 금액·증가율, 제품 총이익률(비회계 기준),
    주식 보상 ÷ 매출(현금흐름표 3개월), 다음 분기 제품 매출 회사 전망(아래·위). 회사가 그 숫자를 안 내면 빈칸."""
    try:
        from edgar import Company, set_identity
        set_identity("colloquium-research research-bot")
        fs = [f for f in Company(t).get_filings(form="8-K").head(120) if "2.02" in str(getattr(f, "items", ""))][:n]
    except Exception as e:  # noqa: BLE001
        print(f"[핵심 숫자 실패] {e}")
        return pd.DataFrame()
    B = r"\$([\d.,]+)\s*(billion|million)"
    rows = []
    for f in fs:
        try:
            ex = next(a for a in f.attachments if str(a.document_type).upper().startswith("EX-99"))
            x = " ".join((ex.text() or "").split())
        except Exception as e:  # noqa: BLE001
            print(f"[핵심 숫자 {f.filing_date}] {e}")
            continue
        r = {"날짜": pd.Timestamp(str(f.filing_date))}
        m = re.search(r"Product revenue of " + B + r"[^.%]{0,60}?(\d+)% year-over-year", x)
        if m:
            r["제품 매출"], r["제품 매출 증가율"] = _num(m[1], m[2]), float(m[3])
        m = re.search(r"[Nn]et revenue retention rate of (\d+)%", x)
        r["순매출 유지율"] = float(m[1]) if m else None
        m = re.search(r"([\d,]+) (?:total )?customers with trailing 12-month product revenue greater than \$1 million", x)
        r["100만 달러 고객"] = _num(m[1]) if m else None
        m = re.search(r"[Rr]emaining performance obligations (?:of|were) " + B + r"(?:, representing (\d+)% year-over-year)?", x)
        if m:
            r["남은 계약 금액"] = _num(m[1], m[2])
            r["남은 계약 금액 증가율"] = float(m[3]) if m[3] else None
        m = re.search(r"Non-GAAP product gross margin (\d+)%", x)
        r["제품 총이익률"] = float(m[1]) if m else None
        rev = re.search(r"Revenue \$ ([\d,]{7,})", x)
        sbc = re.search(r"Stock-based compensation, net of (?:any )?amounts capitalized ([\d,]{5,})", x)
        if rev and sbc:
            r["주식 보상 비율"] = _num(sbc[1]) / _num(rev[1]) * 100
        m = (re.search(r"Product revenue of \$([\d,]+) million to \$([\d,]+) million", x)
             or re.search(r"Guidance.{0,200}?Product revenue \$([\d,]+) [-–] \$([\d,]+)", x))
        if m:
            r["다음 분기 전망 아래"], r["다음 분기 전망 위"] = _num(m[1], "million"), _num(m[2], "million")
        rows.append(r)
    return pd.DataFrame(rows).set_index("날짜").sort_index() if rows else pd.DataFrame()


# ---------- 위키백과 ----------
def _wiki_get(lang, params):
    r = get(f"https://{lang}.wikipedia.org/w/api.php", dict(params, format="json"), headers=WIKI_UA)
    return r.json() if r else {}


def _extract(lang, title):
    j = _wiki_get(lang, {"action": "query", "prop": "extracts|langlinks", "explaintext": 1, "titles": title,
                         "redirects": 1, "lllang": "ko"})
    p = list(j.get("query", {}).get("pages", {"-1": {"missing": ""}}).values())[0]
    if "missing" in p:
        return None, None, None
    return p.get("title"), p.get("extract", ""), (p.get("langlinks") or [{}])[0].get("*")


def _search(lang, q):
    hits = _wiki_get(lang, {"action": "query", "list": "search", "srsearch": q, "srlimit": 1}).get("query", {}).get("search", [])
    return hits[0]["title"] if hits else None


def wiki(name_en, name_ko=None):
    """→ dict(언어, 제목, 링크, 소개, 역사). 한국어 문서 먼저."""
    found = None
    if name_ko:
        t = _search("ko", name_ko)
        if t:
            found = ("ko",) + _extract("ko", t)
    if (not found or not found[2]) and name_en:
        t = _search("en", name_en)
        if t:
            lang, (title, text, ko) = "en", _extract("en", t)
            if ko:
                t2, x2, _ = _extract("ko", ko)
                if x2 and len(x2) > 800:
                    lang, title, text = "ko", t2, x2
            found = (lang, title, text, ko)
    if not found or not found[2]:
        return None
    lang, title, text, _ = found
    parts = re.split(r"\n(={2,3}[^=\n]+={2,3})\n", "\n" + text)
    hist = [parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)
            if re.search(r"history|역사|연혁|founding|설립|창립", parts[i], re.I)]
    return {"언어": lang, "제목": title, "링크": f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}",
            "소개": parts[0].strip(), "역사": "\n".join(hist).strip()}


if __name__ == "__main__":
    import sys
    t = sys.argv[1] if len(sys.argv) > 1 else "SNOW"
    p = profile(t)
    print({k: (str(v)[:80] if v else v) for k, v in p.items()})
    print(targets(t, 60).to_string())
    n = news(t, p.get("longName"), 60)
    print(len(n), "기사"), print(n[["날짜", "언론사", "제목"]].head(12).to_string())
    print(headline_targets(n)[["날짜", "회사", "이전", "새 목표", "언론사"]].to_string())
    h, url = homepage(p.get("website"))
    print("홈페이지", url, len(h)), print("\n".join(h[:6]))
    a, b, u = tenk(t)
    print("10-K", u, len(a), len(b)), print("\n".join(b[:5]))
    c, cu = customers(t)
    print("고객", cu), print("\n".join(c))
    e = earnings(t)
    print(e and (e["날짜"], e["주소"], e["제목"])), print("\n".join((e or {}).get("요점", [])[:8]))
    w = wiki(p.get("longName"))
    print(w and (w["언어"], w["링크"], len(w["소개"]), len(w["역사"])))
