"""드라이브 창구(주기별 수집 공용): 콜로키움 수집데이터/1_data 파일 읽기·쓰기."""
import base64
import gzip
import io
import json
import os
import time

import pandas as pd
import requests

DB_DIR = "콜로키움 수집데이터/1_data"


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
    return pd.read_csv(io.BytesIO(get(f"{name}.csv.gz")), compression="gzip", **kw)


def write_long(name, df):
    put(f"{name}.csv.gz", gzip.compress(df.to_csv(index=False).encode("utf-8"), mtime=0))


def read_market():
    df = pd.read_csv(io.BytesIO(get("가격10년_시장지표.csv.gz")), compression="gzip", index_col=0)
    df.index = df.index.astype(str)
    return df


def write_market(df):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(df.sort_index().to_csv().encode("utf-8"))
    put("가격10년_시장지표.csv.gz", buf.getvalue())


def mark_get(key):
    """수집기록_{key}.txt 내용(없으면 '')"""
    try:
        return get(f"수집기록_{key}.txt").decode().strip()
    except FileNotFoundError:
        return ""


def mark_put(key, text):
    put(f"수집기록_{key}.txt", text.encode(), "text/plain")
