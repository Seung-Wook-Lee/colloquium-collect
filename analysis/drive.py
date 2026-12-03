"""분석 쪽 드라이브 읽기 (analysis 공용). 수집은 source/, 여기는 읽기만 한다.
DRIVE_URL·DRIVE_TOKEN 은 환경 변수 또는 스트림릿 시크릿."""
import base64
import io
import json
import os
import sys
import time

import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import daily as DAILY  # noqa: E402

DB = "콜로키움 수집데이터/1_data"


def _secret(k):
    if k in os.environ:
        return os.environ[k]
    import streamlit as st
    return st.secrets[k]


_CACHE = {}   # 한 실행 안에서 같은 파일·목록은 한 번만 받음 (12/4: 같은 10년치 파일을 한 실행에서 수십 번 새로 받던 버그)


def call(action, **kw):
    """드라이브 창구 한 번. 읽기(get·list)는 한 실행 안에서 한 번만 받고(_CACHE, DRIVE_CACHE 폴더가 있으면 실행 사이에도),
    쓰기(put·trash)가 오면 기억을 비움. 드라이브가 느리거나 오류 화면을 주는 날(12/3) 6번까지 다시 시도."""
    if action not in ("get", "list"):
        _CACHE.clear()
        _disk_clear()
        return _call(action, **kw)
    key = json.dumps([action, kw], ensure_ascii=False, sort_keys=True)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < 1800:   # 30분 지나면 다시 받음(오래 켜 둔 화면이 묵은 자료를 쓰지 않게)
        return hit[1]
    out = _disk_get(key)
    if out is None:
        out = _call(action, **kw)
        _disk_put(key, out)
    _CACHE[key] = (time.time(), out)
    return out


def _disk_path(key):
    d = os.environ.get("DRIVE_CACHE")
    if not d:
        return None
    import hashlib
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, hashlib.sha1(key.encode()).hexdigest() + ".json")


def _disk_get(key):
    p = _disk_path(key)
    if p and os.path.exists(p):
        try:
            return json.load(open(p))
        except Exception:  # noqa: BLE001
            return None
    return None


def _disk_put(key, out):
    p = _disk_path(key)
    if p:
        json.dump(out, open(p, "w"))


def _disk_clear():
    d = os.environ.get("DRIVE_CACHE")
    if d and os.path.isdir(d):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))


def _call(action, **kw):
    body = {"token": _secret("DRIVE_TOKEN"), "action": action, **kw}
    for i in range(6):
        try:
            out = requests.post(_secret("DRIVE_URL"), data=json.dumps(body), timeout=300).json()
            if not out.get("ok"):
                raise RuntimeError(out.get("error"))
            return out
        except Exception as e:  # noqa: BLE001
            if i == 5:
                raise
            print(f"[드라이브] {action} {kw.get('path', '')[-40:]} 다시 시도 ({type(e).__name__})")
            time.sleep(5 * (i + 1))


def raw(name):
    out = call("get", path=f"{DB}/{name}.csv.gz")
    if not out.get("ok") or not out.get("found"):
        raise RuntimeError(out.get("error") or f"없음: {name}")
    return io.BytesIO(base64.b64decode(out["data"]))


def wide(name):
    """날짜 × 종목 표 (가격10년_종가 등)"""
    d = pd.read_csv(raw(name), compression="gzip", index_col=0)
    d.index = pd.to_datetime(d.index, errors="coerce")
    d = d[d.index.notna()].sort_index()
    return DAILY.add(name, d, call)   # 10년치 고정 파일 + 연·월·하루치 파일


def long(name, **kw):
    """줄 형식 표 (가격10년_SEC재무·국내수급 등)"""
    d = pd.read_csv(raw(name), compression="gzip", low_memory=False, **kw)
    return DAILY.add_gen(name, d, call)   # 시장지표·국내수급 등: 11/30까지 고정 파일 + 연·월·하루치 (12/3)


def layers():
    """유니버스 층(업종 묶음): 코드 → (층, 층 이름). 드라이브 가격10년_유니버스(읽기만)."""
    u = long("가격10년_유니버스", dtype=str)
    key = u["yfinance 티커"].fillna(u["코드"])
    return pd.DataFrame({"층": u["층"].values, "층 이름": u["층 이름"].values, "구분": u["구분"].values}, index=key.values)
