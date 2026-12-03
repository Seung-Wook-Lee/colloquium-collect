"""asker의 제미나이 쪽 — 제미나이가 혼자 검색해서 질문 3개(대표님 12/3 15:55 "클로드는 클로드대로, 제미나이는 제미나이대로 따로").

깃허브 자동화(asker.yml)에서 돕니다. 클로드는 이 과정에 끼지 않습니다.
 1. 제미나이 구글 검색(그라운딩)을 먼저 시도 → 되면 제미나이가 직접 검색·읽기·질문.
 2. 한도 초과(무료 키)면: 제미나이가 검색어를 정함 → 코드가 구글 뉴스·덕덕고에서 결과(제목·매체·날짜·주소·요약·본문 일부)를 가져옴
    → 제미나이가 읽고 더 찾을 검색어를 한 번 더 정함(2회차) → 제미나이가 질문 3개.
    검색어와 읽기, 판단은 모두 제미나이(검색 도구를 쥔 AI, ReAct: Yao 외 2023).
출력: JSON {"방법", "검색어": [...], "자료": [{"번호": "G1", 검색어, 매체, 날짜, 주소, 발췌}], "질문": [...]}

  python analysis/son/asker_gemini.py --article 기사.txt --why "올린 이유" --out asker_제미나이.json
"""
import argparse
import html
import json
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

import requests

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import llm  # noqa: E402
from asker import SCHEMA  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
SYS = "당신은 asker의 제미나이 쪽입니다. 한국어, 다나까체. 추측을 사실처럼 쓰지 않습니다."


def _strip(t):
    t = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def google_news(q, n=5):
    hl = "ko&gl=KR&ceid=KR:ko" if re.search(r"[가-힣]", q) else "en-US&gl=US&ceid=US:en"
    u = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl={hl}"
    out = []
    try:
        root = ET.fromstring(requests.get(u, headers=UA, timeout=20).content)
        for it in root.iter("item"):
            src = it.find("source")
            out.append({"매체": src.text if src is not None else "", "날짜": (it.findtext("pubDate") or "")[:16],
                        "주소": it.findtext("link") or "", "발췌": _strip(it.findtext("title") or "") + " — " + _strip(it.findtext("description") or "")})
            if len(out) >= n:
                break
    except Exception as e:  # noqa: BLE001
        print("구글 뉴스 실패:", q, e, file=sys.stderr)
    return out


def ddg(q, n=5):
    out = []
    try:
        r = requests.post("https://html.duckduckgo.com/html/", data={"q": q}, headers=UA, timeout=20)
        for m in re.finditer(r'(?s)class="result__a" href="([^"]+)">(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>', r.text):
            href = m.group(1)
            if "uddg=" in href:
                href = urllib.parse.unquote(re.search(r"uddg=([^&]+)", href).group(1))
            out.append({"매체": urllib.parse.urlparse(href).netloc, "날짜": "", "주소": href,
                        "발췌": _strip(m.group(2)) + " — " + _strip(m.group(3))})
            if len(out) >= n:
                break
    except Exception as e:  # noqa: BLE001
        print("덕덕고 실패:", q, e, file=sys.stderr)
    return out


def page(u, n=3000):
    try:
        r = requests.get(u, headers=UA, timeout=15)
        if r.ok and "html" in r.headers.get("content-type", ""):
            return _strip(r.text)[:n]
    except Exception:  # noqa: BLE001
        pass
    return ""


def search(qs, start=1):
    got, seen = [], set()
    for q in qs:
        hits = ddg(q) + google_news(q)
        for h in hits:
            if h["주소"] in seen:
                continue
            seen.add(h["주소"])
            if not h["주소"].startswith("https://news.google.com") and len([g for g in got if g["검색어"] == q]) < 2:
                body = page(h["주소"])
                if body:
                    h["발췌"] = h["발췌"] + "\n[본문 일부] " + body
            h["검색어"] = q
            got.append(h)
        time.sleep(1)
    for i, g in enumerate(got):
        g["번호"] = f"G{start + i}"
    return got


def src_text(srcs):
    return "\n\n".join(f"[{s['번호']}] {s['매체']} {s['날짜']} {s['주소']}\n{s['발췌'][:2500]}" for s in srcs)


def grounded(art, why):
    """제미나이 구글 검색(그라운딩). 되면 (질문, 자료), 안 되면 None."""
    body = {"contents": [{"role": "user", "parts": [{"text":
            f"[기사]\n{art}\n\n[대표님이 올린 이유]\n{why}\n\n구글 검색으로 직접 확인한 뒤, 대표님께 드릴 질문·반박·의견을 정확히 3개 만드세요. "
            "대표님 이유의 가장 약한 곳부터. 숫자는 무엇을 기준으로 잰 값인지 확인하세요. 마지막에 JSON만 코드 블록으로: " + SCHEMA.replace('"G1"', '"검색 출처 번호(1부터)"')}]}],
            "tools": [{"google_search": {}}], "systemInstruction": {"parts": [{"text": SYS}]}}
    for m in llm.MODELS:
        try:
            r = requests.post(llm.URL.format(m=m, a="generateContent"), headers=llm._headers(), json=body, timeout=120)
            if r.status_code != 200:
                print("그라운딩", m, r.status_code, file=sys.stderr)
                continue
            cand = r.json()["candidates"][0]
            text = "".join(p.get("text", "") for p in cand["content"]["parts"])
            js = json.loads(re.search(r"(?s)\{.*\}", text.split("```json")[-1]).group(0))
            chunks = cand.get("groundingMetadata", {}).get("groundingChunks", [])
            srcs = [{"번호": f"G{i + 1}", "검색어": ", ".join(cand.get("groundingMetadata", {}).get("webSearchQueries", [])),
                     "매체": c.get("web", {}).get("title", ""), "날짜": "", "주소": c.get("web", {}).get("uri", ""), "발췌": ""} for i, c in enumerate(chunks)]
            for q in js.get("질문", []):
                for f in q.get("근거", []):
                    f["자료"] = "G" + re.sub(r"\D", "", str(f.get("자료", ""))) if f.get("자료") else ""
            return js.get("질문", [])[:3], srcs, cand.get("groundingMetadata", {}).get("webSearchQueries", [])
        except Exception as e:  # noqa: BLE001
            print("그라운딩 실패", m, e, file=sys.stderr)
    return None


def run(art, why):
    g = grounded(art, why)
    if g and g[0]:
        return {"방법": "제미나이 구글 검색(그라운딩)", "검색어": g[2], "자료": g[1], "질문": g[0]}
    js = llm.ask_json(f"[기사]\n{art}\n\n[대표님이 올린 이유]\n{why}\n\n"
                      "이 기사와 이유를 검증하고 반박할 거리를 찾기 위한 웹 검색어를 6개 만드세요. 회사의 실제 고객·제품·경쟁사·숫자의 정의처럼 "
                      "사실을 잘못 알기 쉬운 곳을 우선하세요. 한국어 3개, 영어 3개. JSON: {\"검색어\": [\"...\"]}", system=SYS) or {}
    qs = js.get("검색어", [])[:6]
    srcs = search(qs)
    more = llm.ask_json(f"[기사]\n{art[:4000]}\n\n[지금까지 찾은 자료]\n{src_text(srcs)[:20000]}\n\n"
                        "자료를 읽고, 사실을 잘못 알 위험이 남은 곳을 확인할 검색어를 최대 3개 더 만드세요. 필요 없으면 빈 목록. JSON: {\"검색어\": []}", system=SYS) or {}
    q2 = [q for q in more.get("검색어", [])[:3] if q not in qs]
    srcs += search(q2, start=len(srcs) + 1)
    ans = llm.ask_json(f"[기사]\n{art}\n\n[대표님이 올린 이유]\n{why}\n\n[자료]\n{src_text(srcs)[:40000]}\n\n"
                       "대표님께 드릴 질문·반박·의견을 정확히 3개 만드세요. 대표님 이유의 가장 약한 곳부터. 근거 사실은 [자료]에 있는 것만, 자료 번호를 붙이세요(기사에서 온 사실은 자료를 '기사'로). 단위 주의: $B·billion은 십억 달러($69.9B = 699억 달러). "
                       "숫자는 그 숫자가 무엇을 기준으로 잰 것인지 자료에서 확인해 '숫자 기준'에 적고, 확인이 안 되면 '확인 안 됨'. " + SCHEMA, system=SYS) or {}
    return {"방법": "제미나이가 검색어를 정하고 코드가 구글 뉴스·덕덕고에서 가져옴(그라운딩 한도 초과)", "검색어": qs + q2, "자료": srcs, "질문": ans.get("질문", [])[:3]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--article", required=True)
    ap.add_argument("--why", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    art = open(a.article, encoding="utf-8").read()[:12000]
    res = run(art, a.why)
    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"방법: {res['방법']}\n검색어 {len(res['검색어'])}개, 자료 {len(res['자료'])}건, 질문 {len(res['질문'])}개")
    if len(res["질문"]) < 3:
        sys.exit(1)


if __name__ == "__main__":
    main()
