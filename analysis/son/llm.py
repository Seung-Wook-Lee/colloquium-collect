"""손기자님의 말 상대: 제미나이(무료). 실패하면 None을 돌려주고, 부르는 쪽은 규칙만으로 계속 돈다.

- 키: 환경 변수 GEMINI_API_KEY (깃허브 시크릿). 작업 창에서는 프록시가 키를 넣어 주므로 아무 값이나 됨.
- 제미나이는 '질문 문장 다듬기·자유 답 읽기·교훈 문장 초안'에만 쓴다. 숫자(수익률·횟수)는 모두 코드가 계산한다.
"""
import json
import os
import time

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:{a}"
MODELS = ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest"]   # 12/3 확인: 2.5는 새 사용자 막힘, 3.5-flash는 응답 없음
EMBED = "gemini-embedding-001"


def _headers():
    return {"x-goog-api-key": os.environ.get("GEMINI_API_KEY", "dummy"), "Content-Type": "application/json"}


def ask_json(prompt, system="", tries=2):
    """제미나이에게 JSON으로 답을 받는다. 실패하면 None."""
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    for m in MODELS:
        for i in range(tries):
            try:
                r = requests.post(URL.format(m=m, a="generateContent"), headers=_headers(), json=body, timeout=45)
                if r.status_code == 404:
                    break
                if r.status_code in (429, 500, 503):
                    time.sleep(3 * (i + 1))
                    continue
                r.raise_for_status()
                parts = r.json()["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                js = json.loads(text)
                if isinstance(js, list) and js and isinstance(js[0], dict):   # 가끔 목록 하나에 싸서 줌
                    js = js[0]
                return js
            except Exception:  # noqa: BLE001 — 다음 모델로
                time.sleep(1)
    return None


def embed(texts):
    """문장 → 뜻 벡터(768차원) 목록. 실패하면 None."""
    if not texts:
        return []
    body = {"requests": [{"model": f"models/{EMBED}", "content": {"parts": [{"text": t[:6000]}]},
                          "outputDimensionality": 768} for t in texts]}
    for i in range(3):
        try:
            r = requests.post(URL.format(m=EMBED, a="batchEmbedContents"), headers=_headers(), json=body, timeout=90)
            if r.status_code in (429, 500, 503):
                time.sleep(5 * (i + 1))
                continue
            r.raise_for_status()
            return [e["values"] for e in r.json()["embeddings"]]
        except Exception:  # noqa: BLE001
            time.sleep(2)
    return None
