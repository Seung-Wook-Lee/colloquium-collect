"""홈페이지 공용 바닥: 센터 블록들이 함께 쓰는 것 (사본 읽기·드라이브 올리기·결측/경고 목록·safe)
드라이브 요청은 공통/규칙.py 하나를 지남 (다시 묻지 않음, 안 되면 그것만 비우고 알림)."""
import base64
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "공통"))
import 규칙 as R  # noqa: E402

ROOT = "콜로키움 수집데이터"
OUT = f"{ROOT}/everydaydata"
COPY = "사본"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
PRICE = ["시가", "고가", "저가", "종가", "거래량"]
NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
PUT = [0]   # 드라이브에 올린 바이트 (요청 수·받은 양은 공통/규칙.py가 셈)
MISS = []   # 결측 목록 (대표님 12/14 01:37)
WARN = []   # 비운 칸·못 올린 것: 홈페이지는 만들되 경고.txt로 클로드에게 바로 알림 (대표님 12/15 04:55)


def drive(action, **kw):
    """드라이브 창구 요청 1번 (공통/규칙.once). 안 되면 R.Fail — 부른 곳이 그것만 비우고 알림."""
    r = R.once("창구", "POST", os.environ["DRIVE_URL"], timeout=(20, 300),
               data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
    try:
        out = r.json()
    except ValueError:
        R.refuse("창구", "JSON 아님")
        raise R.Fail(f"드라이브 {action} {kw.get('path', '')}: JSON이 아닌 답 {r.text[:200]!r}")
    if not out.get("ok"):
        R.refuse("창구", out.get("error"))
        raise R.Fail(f"드라이브 {action} {kw.get('path', '')}: {out.get('error')}")
    if action == "put":
        PUT[0] += len(kw.get("data", "")) * 3 // 4
    return out


def put_bytes(path, b):
    """everydaydata에 올림. 안 되면 알림만 (홈페이지는 그대로 만듦).
    단추에서 '자료 수집 = 아니오'(화면만 새로)면 드라이브에 묻지 않음 — 새 자료가 없어 올릴 것도 같음."""
    if os.environ.get("COLLECT") == "아니오":
        print(f"[드라이브] 화면만 새로 만드는 단추라 올리지 않음: {path}", flush=True)
        return False
    try:
        drive("put", path=path, data=base64.b64encode(b).decode())
        return True
    except R.Fail as e:
        WARN.append(f"드라이브 올리기 안 됨 {path}: {e}")
        return False


def load():
    """사본 전체 → L(긴 표: 가격·시장·MOVE·배당·수급), F(기업자료_ 분기 재무), U(유니버스50)"""
    parts, fin = [], []
    for name in sorted(os.listdir(COPY)):
        if not name.endswith(".parquet") or name.startswith(("유니버스", "밸류_", "산업_")):
            continue
        d = pd.read_parquet(os.path.join(COPY, name))
        (fin if name.startswith("기업자료_") else parts).append(d)
    L = pd.concat(parts)
    L["티커"] = L["티커"].astype(str)
    L["날짜"] = pd.to_datetime(L["날짜"].astype(str).str[:10])
    L = L.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    F = pd.concat(fin) if fin else pd.DataFrame(columns=COLS)
    F["티커"] = F["티커"].astype(str)
    U = pd.read_parquet(os.path.join(COPY, "유니버스50.parquet"))
    U["티커"] = U["티커"].astype(str)
    print(f"[읽음] {len(L):,}줄 (티커 {L['티커'].nunique()}), 분기 재무 {len(F):,}줄, 유니버스 {len(U)}", flush=True)
    return L, F, U


def safe(name, f, *a):
    """센터 하나가 자료 결측으로 실패해도 나머지 센터는 만든다 (대원칙)"""
    try:
        return f(*a)
    except Exception as e:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        MISS.append(f"{name}: 계산 못 함 ({type(e).__name__}: {str(e)[:150]})")
        WARN.append(f"{name}: 코드 오류 {type(e).__name__}: {str(e)[:150]}")
        return None


# ---------------- 여러 센터가 함께 쓰는 표 만들기 (centers.py에서 옮김)
# ---------------------------------------------------------------- 공용
def wide(L, item):
    x = L[L["항목"] == item]
    return x.pivot_table(index="날짜", columns="티커", values="값", aggfunc="last").sort_index()


def last_ok(s):
    s = s.dropna()
    return (s.iloc[-1], s.index[-1]) if len(s) else (np.nan, None)


# ---------------- CTA 포지션 근사 (cta.py에서 옮김 — 마켓 센터 CTA가 씀)
# CTA(추세추종 펀드) 포지션 근사(σ) — 깃랩 MarketCenter/cta.py(162bd23) 그대로
# 
# CTA 포지션 근사값.
# - 지수 무게: S&P500 20% · 나스닥100 60% · 러셀2000 20%
# - 느린 추세(2·4·8개월, 선형, 20일 평활, 60일 변동성 조정) 80% + 빠른 추세(1·2·3개월, tanh, 40일 변동성) 20%
# - 2018년 이후 평균·표준편차로 σ 눈금, 시타델 그림(2025-11~2026-11, 27점)에 맞춘 배율 3.04
# - 추세 신호 매수 수: S&P500 이 21·63·100일 전보다 높은 개수(0~3)
WEIGHTS = {"SPX": 0.2, "NDX": 0.6, "RUT": 0.2}


TV = 0.10


CAL_K = 3.04


def _trend(px, looks, kind, smooth, volwin):
    e = 0
    for c, w in WEIGHTS.items():
        lp = np.log(px[c])
        r = lp.diff()
        sd = r.rolling(250).std()
        s = 0
        for L in looks:
            t = (lp - lp.shift(L)) / (sd * np.sqrt(L))
            s = s + (np.tanh(t) if kind == "tanh" else t.clip(-2, 2) / 2)
        s = s / len(looks)
        if smooth > 1:
            s = s.ewm(span=smooth).mean()
        s = s * (TV / (r.ewm(span=volwin).std() * np.sqrt(252))).clip(upper=3)
        e = e + w * s
    return (e - e["2018":].mean()) / e["2018":].std()


def cta(D):
    """D: 날짜 인덱스, SPX·NDX·RUT 종가 칸 → 일별 표"""
    px = D[list(WEIGHTS)].dropna()
    sig = CAL_K * (0.8 * _trend(px, (40, 80, 160), "lin", 20, 60) + 0.2 * _trend(px, (20, 40, 60), "tanh", 1, 40))
    s = px["SPX"]
    on = pd.DataFrame({n: s > s.shift(n) for n in (21, 63, 100)})
    return pd.DataFrame({"CTA σ": sig, "CTA σ 5일 변화": sig.diff(5),
                         "추세 신호 매수 수": on.sum(axis=1)}).dropna()
