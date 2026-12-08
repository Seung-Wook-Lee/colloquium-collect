"""유니버스 편출 (지시가 있을 때만 손으로 실행). 12/8 "버크셔 지워."

드라이브 1_data 안 모든 파일에서 그 종목을 지움.
- 가격10년_*.csv.gz: 날짜 × 종목 표면 그 칸을, 줄 형식이면 그 종목 줄을 지움(유니버스·SEC재무·공매도 등).
- 하루치·월·연 parquet: 그 종목 줄을 지움.
- 바꾸기 전 원본은 '콜로키움 수집데이터/백업/편출_YYYYMMDD/'에 그대로 올려 둠.
- 검증: 지운 뒤 다른 칸·줄 수가 그대로인지 확인하고, 다르면 쓰지 않음.
그 뒤 매일 수집(collect.py)은 종가 파일 칸을 유니버스로 보므로 자동으로 그 종목을 받지 않음.

실행: python source/stock/remove_tickers.py --tickers BRK-B [--dry]
"""
import argparse
import base64
import io
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(HERE)), "analysis")]
import drive as DR  # noqa: E402

ROOT = "콜로키움 수집데이터/1_data"


def files(path):
    out = DR._call("list", path=path)
    fs = [f"{path}/{f['name']}" for f in out.get("files", [])]
    for d in out.get("folders", []):
        fs += files(f"{path}/{d['name']}")
    return fs


def month_folders():
    end = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
    return [f"{ROOT}/하루치/{p.year}-{p.month:02d}" for p in pd.period_range("2026-12", end, freq="M")]


def get(p):
    out = DR._call("get", path=p)
    return base64.b64decode(out["data"]) if out.get("found") else None


def put(p, raw, mime):
    DR._call("put", path=p, data=base64.b64encode(raw).decode(), mime=mime)


def hits(df, T):
    """종목 값이 들어 있는 줄(문자 칸 어디든 정확히 같은 값)"""
    m = pd.Series(False, index=df.index)
    for c in df.columns:
        if df[c].dtype == object:
            m |= df[c].astype(str).str.strip().isin(T)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    T = {t.strip() for t in a.tickers.split(",") if t.strip()}
    T |= {t.replace("-", ".") for t in T} | {t.replace("-", "/") for t in T}
    bak = f"콜로키움 수집데이터/백업/편출_{pd.Timestamp.now(tz='Asia/Seoul'):%Y%m%d}"
    fs = sorted(set(files(ROOT)) | {f for d in month_folders() for f in files(d)})
    print(f"[편출] {sorted(T)} | 파일 {len(fs)}개 살핌")
    changed = 0
    for p in fs:
        name = p.split("/")[-1]
        if not (name.endswith(".csv.gz") or name.endswith(".parquet")):
            continue
        raw = get(p)
        if raw is None:
            continue
        if name.endswith(".csv.gz"):
            d = pd.read_csv(io.BytesIO(raw), compression="gzip", dtype=str, keep_default_na=False)
        else:
            d = pd.read_parquet(io.BytesIO(raw))
        cols = [c for c in d.columns if c in T]
        rows = hits(d, T)
        if not cols and not rows.any():
            continue
        new = d.drop(columns=cols)
        new = new[~hits(new, T)]
        # 검증: 지운 칸·줄 말고는 그대로
        ok = (len(new.columns) == len(d.columns) - len(cols)) and (len(new) == len(d) - int(hits(d.drop(columns=cols), T).sum()))
        print(f"  {p[len(ROOT)+1:]}: 칸 {cols} 지움, 줄 {len(d)} → {len(new)} | 칸 {d.shape[1]} → {new.shape[1]} | 검증 {'OK' if ok else '실패'}")
        if not ok or a.dry:
            continue
        put(f"{bak}/{p[len(ROOT)+1:].replace('/', '__')}", raw, "application/octet-stream")
        if name.endswith(".csv.gz"):
            buf = io.BytesIO()
            new.to_csv(buf, index=False, compression={"method": "gzip"})
            put(p, buf.getvalue(), "application/gzip")
        else:
            buf = io.BytesIO()
            new.to_parquet(buf, index=False)
            put(p, buf.getvalue(), "application/octet-stream")
        # 다시 받아 확인
        back = get(p)
        b = (pd.read_csv(io.BytesIO(back), compression="gzip", dtype=str, keep_default_na=False) if name.endswith(".csv.gz")
             else pd.read_parquet(io.BytesIO(back)))
        assert b.shape == new.shape and not [c for c in b.columns if c in T] and not hits(b, T).any(), p
        changed += 1
    print(f"[편출] {'(시험) ' if a.dry else ''}바꾼 파일 {changed}개, 원본 백업 {bak}")


if __name__ == "__main__":
    main()
