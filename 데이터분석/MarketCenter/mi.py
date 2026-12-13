"""MarketCenter: MI01~MI10 계산 → 드라이브 '콜로키움 수집데이터/everydaydata'

안전장치 (대표님 12/14 00:03·00:10)
  1. 자료는 반드시 구글 드라이브 '콜로키움 수집데이터/1_data'에서만 읽는다. 다른 곳에서 받아 오지 않는다.
  2. 드라이브 창구는 요청마다 1번만 묻는다. 한 번이라도 연결이 안 되면 그 자리에서 멈추고 실행을 실패로 끝낸다(다시 시도 없음).
  3. 어떤 지표의 자료가 그날 비어 있으면 그 전날 값을 그대로 쓴다(최대 3거래일, 예전 MarketCenter와 같음).
     드라이브에 아예 없는 지표(지금은 MI01 공포와 탐욕)는 빈칸으로 두고, 다 올린 뒤 실행을 실패로 끝내 알린다.
  실행은 수동만(예약 없음).

기준 (깃랩 MarketCenter/vote.py 162bd23 그대로)
  MI01 공포와 탐욕 지수 15 이하 · MI02 주식 풋콜 비율(CPCE) 0.7 이상 · MI03 CTA 근사값 −3.0σ 이하(cta.py)
  MI04 VIX 30 이상이면 켜지고 25 아래로 내려올 때까지 유지 · MI05 VIX ÷ VIX3M 1 이상
  MI06 MOVE 99.75 이상이면 그날부터 5거래일 유지 · MI07 원유 변동성 지수 47.5 이상 · MI08 하이일드 스프레드 3.7% 이상
  MI09 미국채 10년 금리 4.8% 이상 · MI10 CFTC 자산운용사 S&P500 선물 (매수−매도)÷(매수+매도)×100의 최근 52주 백분위 10 이하
  켜진 수 = 켜진 MI 수, 자료 수 = 값이 있는 MI 수, 켜진 비율 = 켜진 수 ÷ 자료 수 × 100. 날짜 = S&P500 거래일.

저장 (6칸: 번호·기업이름·티커·날짜·항목·값, 항목 = 값/켜짐, 맨 끝 줄 묶음 번호 MI = 켜진 수·자료 수·켜진 비율)
  everydaydata가 비어 있으면 10년치 전체: 끝난 해 MI_YYYY.parquet / 올해 끝난 달 MI_YYYY-MM.parquet / 이번 달 MI_daily_YYYYMMDD.parquet
  이미 있으면 거기 있는 마지막 날짜 뒤의 날만 MI_daily_YYYYMMDD.parquet로 올린다.
필요한 시크릿: DRIVE_URL, DRIVE_TOKEN
"""
import base64
import io
import json
import os
import re
import sys

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cta as C  # noqa: E402

ROOT = "콜로키움 수집데이터"
SRC = f"{ROOT}/1_data"
OUT = f"{ROOT}/everydaydata"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
NAMES = {"MI01": "공포와 탐욕 지수", "MI02": "주식 풋콜 비율", "MI03": "CTA 근사값", "MI04": "VIX",
         "MI05": "VIX ÷ VIX3M", "MI06": "MOVE", "MI07": "원유 변동성 지수", "MI08": "하이일드 스프레드",
         "MI09": "미국채 10년 금리", "MI10": "자산운용사 S&P500 선물 순매수 52주 백분위"}
N = [0]


class Stop(Exception):
    pass


def drive(action, **kw):
    """드라이브 창구에 1번만 묻는다. 안 되면 멈춘다."""
    N[0] += 1
    try:
        r = requests.post(os.environ["DRIVE_URL"], timeout=300,
                          data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
        out = r.json()
    except (requests.RequestException, ValueError) as e:
        raise Stop(f"드라이브 {action} {kw.get('path', '')}: 연결 안 됨 {type(e).__name__}: {str(e)[:200]}")
    if not out.get("ok"):
        raise Stop(f"드라이브 {action} {kw.get('path', '')}: {out.get('error')}")
    return out


def get_parquet(path):
    out = drive("get", path=path)
    if not out.get("found"):
        raise Stop(f"드라이브 get {path}: 파일 없음")
    return pd.read_parquet(io.BytesIO(base64.b64decode(out["data"])))


def put_parquet(path, df):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False, compression="zstd")
    drive("put", path=path, data=base64.b64encode(buf.getvalue()).decode())


PERIOD = r"(\d{4}|\d{4}-\d{2}|daily_\d{8})\.parquet"


def load(names):
    """1_data에서 가격(앞이름 없음)·시장지표_·야후_·공포탐욕_ 파일만 읽어 (티커,항목) 칸의 넓은 표로."""
    pick = [n for n in sorted(names) if re.fullmatch(rf"(|시장지표_|야후_|공포탐욕_){PERIOD}", n)]
    want = {"^GSPC", "^NDX", "^RUT", "^MOVE", "VIX", "VIX3M", "OVX", "CPCE", "DGS10", "BAMLH0A0HYM2", "13874A", "CNN_FG"}
    parts = []
    for n in pick:
        d = get_parquet(f"{SRC}/{n}")
        parts.append(d[d["티커"].astype(str).isin(want)])
        print(f"[읽음] {n}", flush=True)
    d = pd.concat(parts)
    d["날짜"] = pd.to_datetime(d["날짜"].astype(str))
    d = d.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    return d.pivot(index="날짜", columns=["티커", "항목"], values="값").sort_index()


def col(W, tick, item):
    return W[(tick, item)].dropna() if (tick, item) in W else pd.Series(dtype=float)


def latch(x, on, off):
    out, lit = [], False
    for a in x.values:
        if a >= on:
            lit = True
        elif lit and a < off:
            lit = False
        out.append(lit)
    return pd.Series(out, index=x.index, dtype=float)


def compute(W):
    spx = col(W, "^GSPC", "종가")
    days = spx.index
    fill = lambda s: s.reindex(s.index.union(days)).ffill(limit=3).reindex(days)   # 빈 날은 전날 값(최대 3거래일)
    m = pd.DataFrame({"SPX": spx, "NDX": col(W, "^NDX", "종가"), "RUT": col(W, "^RUT", "종가")})
    m = m.reindex(m.index.union(days)).ffill(limit=3).reindex(days)
    vix, vix3m = col(W, "VIX", "종가"), col(W, "VIX3M", "종가")
    L, S_ = col(W, "13874A", "매수 계약"), col(W, "13874A", "매도 계약")
    net = ((L - S_) / (L + S_) * 100).dropna()
    pct = net.rolling(52, min_periods=47).rank(pct=True) * 100
    val = {"MI01": col(W, "CNN_FG", "값"), "MI02": col(W, "CPCE", "값"),
           "MI03": C.cta(m.dropna())["CTA σ"] if len(m.dropna()) else pd.Series(dtype=float),
           "MI04": vix, "MI05": (vix / vix3m).dropna(), "MI06": col(W, "^MOVE", "종가"), "MI07": col(W, "OVX", "종가"),
           "MI08": col(W, "BAMLH0A0HYM2", "값"), "MI09": col(W, "DGS10", "값"),
           "MI10": pct.reindex(pct.index.union(days)).ffill(limit=8).reindex(days)}   # 주 1번 자료 → 다음 발표까지
    v = {k: (fill(s) if k != "MI10" else s.reindex(days)) for k, s in val.items()}
    on = {"MI01": v["MI01"] <= 15, "MI02": v["MI02"] >= 0.7, "MI03": v["MI03"] <= -3.0,
          "MI04": latch(val["MI04"], 30, 25).pipe(fill) > 0, "MI05": v["MI05"] >= 1,
          "MI06": (val["MI06"] >= 99.75).astype(int).rolling(5, min_periods=1).max().pipe(fill) > 0,
          "MI07": v["MI07"] >= 47.5, "MI08": v["MI08"] >= 3.7, "MI09": v["MI09"] >= 4.8, "MI10": v["MI10"] <= 10}
    rows = []
    lit = pd.DataFrame({k: on[k].astype(float).where(v[k].notna()) for k in NAMES})
    for k in NAMES:
        for d, x in v[k].dropna().items():
            rows.append((k, NAMES[k], k, d, "값", float(x)))
        for d, x in lit[k].dropna().items():
            rows.append((k, NAMES[k], k, d, "켜짐", float(x)))
    cnt, have = lit.sum(axis=1, min_count=1), lit.notna().sum(axis=1)
    for d in days:
        if have[d]:
            rows += [("MI", "MarketCenter", "MI", d, "켜진 수", float(cnt[d])), ("MI", "MarketCenter", "MI", d, "자료 수", float(have[d])),
                     ("MI", "MarketCenter", "MI", d, "켜진 비율", float(cnt[d] / have[d] * 100))]
    out = pd.DataFrame(rows, columns=COLS)
    missing = [k for k in NAMES if v[k].dropna().empty]
    return out, missing


def last_date(names):
    ds = []
    for n in names:
        if m := re.fullmatch(r"MI_daily_(\d{8})\.parquet", n):
            ds.append(pd.Timestamp(m[1]))
        elif m := re.fullmatch(r"MI_(\d{4}-\d{2})\.parquet", n):
            ds.append(pd.Timestamp(m[1]) + pd.offsets.MonthEnd(0))
        elif m := re.fullmatch(r"MI_(\d{4})\.parquet", n):
            ds.append(pd.Timestamp(f"{m[1]}-12-31"))
    return max(ds) if ds else None


def write(out, done):
    out = out.copy()
    if done is not None:
        out = out[out["날짜"] > done]
    if out.empty:
        print("[저장] 새 날짜 없음 (everydaydata에 이미 있음)")
        return
    y, mth = NOW.year, NOW.strftime("%Y-%m")
    groups = []
    for d, part in out.groupby(out["날짜"].dt.strftime("%Y-%m-%d")):
        ts = pd.Timestamp(d)
        if done is None and ts.year < y:
            key = f"MI_{ts.year}.parquet"
        elif done is None and d[:7] < mth:
            key = f"MI_{d[:7]}.parquet"
        else:
            key = f"MI_daily_{d.replace('-', '')}.parquet"
        groups.append((key, part))
    files = {}
    for key, part in groups:
        files.setdefault(key, []).append(part)
    for key, ps in files.items():
        df = pd.concat(ps)
        df["날짜"] = df["날짜"].dt.strftime("%Y-%m-%d")
        put_parquet(f"{OUT}/{key}", df.reset_index(drop=True))
        print(f"[저장] everydaydata/{key} {len(df)}줄", flush=True)


def main():
    try:
        root = drive("list", path=ROOT)
        names = {f["name"] for f in drive("list", path=SRC)["files"]}
        print(f"[드라이브] 정상, 1_data 파일 {len(names)}개", flush=True)
        done_names = set()
        if any(f["name"] == "everydaydata" for f in root["folders"]):
            done_names = {f["name"] for f in drive("list", path=OUT)["files"]}
        done = last_date(done_names)
        print(f"[everydaydata] {'비어 있음 → 10년치 전체 저장' if done is None else f'마지막 날짜 {done:%Y-%m-%d} → 그 뒤만 저장'}", flush=True)
        out, missing = compute(load(names))
        last = out["날짜"].max()
        t = out[(out["날짜"] == last) & (out["항목"].isin(["값", "켜짐"]))].pivot(index="티커", columns="항목", values="값")
        print(f"[마지막 날 {last:%Y-%m-%d}]\n{t.to_string()}")
        write(out, done)
    except Stop as e:
        print(f"[멈춤] {e}\n[드라이브 요청 수] {N[0]}\n[실패로 끝냄] 다시 시도하지 않음.", flush=True)
        sys.exit(1)
    print(f"[드라이브 요청 수] {N[0]}")
    if missing:
        print(f"[자료 없음] {', '.join(f'{k} {NAMES[k]}' for k in missing)}: 드라이브 1_data에 자료가 없어 빈칸. 실패로 끝내 알립니다.")
        sys.exit(1)


if __name__ == "__main__":
    main()
