"""드라이브 창구(주기별 수집 공용): 콜로키움 수집데이터/1_data 파일 읽기·쓰기."""
import base64
import gzip
import io
import json
import os
import time

import sys

import pandas as pd
import requests

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis"))
import daily as DAILY  # noqa: E402  (12/3: 시장지표 등은 11/30까지 고정 파일 + 하루치)

DB_DIR = "콜로키움 수집데이터/1_data"
_BEFORE = {}   # 읽은 표(하루치 포함) — 쓸 때 바뀐 날만 고르려고 기억


def drive(action, **kw):
    body = {"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}
    for i in range(4):
        try:
            out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=300).json()
            if out.get("ok"):
                return out
            raise RuntimeError(out.get("error"))
        except Exception as e:  # noqa: BLE001
            if i == 3:
                raise
            print(f"[드라이브] {action} 다시 시도 ({e})")
            time.sleep(5 * (i + 1))


def get(name):
    """파일 이름(확장자 포함, 1_data 안) → bytes. 없으면 FileNotFoundError."""
    out = drive("get", path=f"{DB_DIR}/{name}")
    if not out.get("found"):
        raise FileNotFoundError(name)
    return base64.b64decode(out["data"])


def put(name, raw, mime="application/x-gzip"):
    drive("put", path=f"{DB_DIR}/{name}", data=base64.b64encode(raw).decode(), mime=mime)


def read_long(name, **kw):
    df = pd.read_csv(io.BytesIO(get(f"{name}.csv.gz")), compression="gzip", **kw)
    if DAILY.gen_item(name):
        df = DAILY.add_gen(name, df, drive)
        _BEFORE[name] = df.copy()
    return df


def write_long(name, df):
    if DAILY.gen_item(name):   # 고정 파일(11/30까지)은 쓰지 않고 바뀐 날만 하루치 파일로 (12/3)
        if name not in _BEFORE:
            read_long(name, dtype=str)
        DAILY.save_gen(drive, name, _BEFORE[name], df)
        return
    put(f"{name}.csv.gz", gzip.compress(df.to_csv(index=False).encode("utf-8"), mtime=0))


def read_market():
    df = pd.read_csv(io.BytesIO(get("가격10년_시장지표.csv.gz")), compression="gzip", index_col=0)
    df.index = df.index.astype(str)
    df = DAILY.add_gen("가격10년_시장지표", df, drive)
    _BEFORE["가격10년_시장지표"] = df.copy()
    return df


def write_market(df):
    """12/3: 고정 파일(11/30까지)은 쓰지 않고 바뀐 날만 하루치 파일로"""
    if "가격10년_시장지표" not in _BEFORE:
        read_market()
    DAILY.save_gen(drive, "가격10년_시장지표", _BEFORE["가격10년_시장지표"], df.sort_index())
    _BEFORE["가격10년_시장지표"] = df.copy()


def mark_get(key):
    """수집기록_{key}.txt 내용(없으면 '')"""
    try:
        return get(f"수집기록_{key}.txt").decode().strip()
    except FileNotFoundError:
        return ""


def mark_put(key, text):
    put(f"수집기록_{key}.txt", text.encode(), "text/plain")
