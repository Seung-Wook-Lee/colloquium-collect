"""하루치·월·연 파일 (가격 쓰기·읽기 공용). 12/3 의장 확정.

드라이브 1_data 안
- 고정 파일: 가격10년_{항목}.csv.gz — 2026-11-30까지의 10년치. 앞으로 고치지 않는다.
- 하루치: 하루치/YYYY-MM/daily_YYYYMMDD_{시장}_{묶음}.parquet — 수집 때마다 새로 올리기만 함(내려받기 0)
- 월: 월/month_YYYYMM.parquet — 그 달이 끝나면 그 달 하루치를 합쳐 만들고, 검증되면 하루치는 지움
- 연: 연/year_YYYY.parquet — 그 해가 끝나면 월 파일을 합쳐 만들고, 검증되면 월 파일은 지움
줄 형식(모든 파일 같음): 날짜(YYYY-MM-DD), 항목(시가·고가·저가·종가·거래량·PER·EPS·PEG), 코드, 값
읽을 때: 고정 + 연 + 월 + 하루치를 한 번에 합침. 같은 칸은 나중 것(하루치 > 월 > 연 > 고정)이 이김.

call(action, **kw) → 드라이브 응답 dict (list·get·put·trash)
"""
import base64
import io

import pandas as pd

ROOT = "콜로키움 수집데이터/1_data"
DAY, MON, YEAR = f"{ROOT}/하루치", f"{ROOT}/월", f"{ROOT}/연"
ITEMS = {"시가", "고가", "저가", "종가", "거래량", "PER", "EPS", "PEG"}
COLS = ["날짜", "항목", "코드", "값"]
_ALL = None   # 한 번 실행 안에서는 한 번만 받음


def _names(call, path, head):
    out = call("list", path=path)
    return sorted(f["name"] for f in out.get("files", []) if f["name"].startswith(head) and f["name"].endswith(".parquet"))


def _folders(call, path):
    return sorted(f["name"] for f in call("list", path=path).get("folders", []))


def _read(call, path):
    out = call("get", path=path)
    return pd.read_parquet(io.BytesIO(base64.b64decode(out["data"]))) if out.get("found") else None


def _pack(df):
    buf = io.BytesIO()
    df[COLS].to_parquet(buf, index=False)
    return base64.b64encode(buf.getvalue()).decode()


def rows(day, item, vals):
    """하루치 줄 만들기: vals{코드: 값} (빈 값은 뺌)"""
    out = []
    for k, v in vals.items():
        v = pd.to_numeric(v, errors="coerce")
        if not pd.isna(v):
            out.append((day, item, str(k), float(v)))
    return out


def put_day(call, day, market, part, rows_):
    """하루치 새 파일 올리기. day='2026-12-04' → 하루치/2026-12/daily_20261204_{market}_{part}.parquet"""
    df = pd.DataFrame(rows_, columns=COLS)
    name = f"{DAY}/{day[:7]}/daily_{day.replace('-', '')}_{market}_{part}.parquet"
    call("put", path=name, data=_pack(df), mime="application/octet-stream")
    print(f"[하루치] {name.split('/')[-1]} {len(df)}줄 올림")


def frame(call):
    """연 + 월 + 하루치 → 줄 형식 표 하나 (오래된 것부터, 같은 칸은 나중 것)."""
    global _ALL
    if _ALL is not None:
        return _ALL
    years, months = _names(call, YEAR, "year_"), _names(call, MON, "month_")
    parts = [_read(call, f"{YEAR}/{n}") for n in years] + [_read(call, f"{MON}/{n}") for n in months]
    nday = 0
    for ym in _folders(call, DAY):
        for n in _names(call, f"{DAY}/{ym}", "daily_"):
            parts.append(_read(call, f"{DAY}/{ym}/{n}"))
            nday += 1
    parts = [p for p in parts if p is not None and len(p)]
    _ALL = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLS)
    print(f"[하루치] 연 {len(years)}개 · 월 {len(months)}개 · 하루치 {nday}개 → {len(_ALL)}줄")
    return _ALL


def add(name, df, call):
    """고정 파일 표(날짜 × 종목) + 그 항목의 연·월·하루치 값. name = '가격10년_종가' 등."""
    item = name.split("/")[-1].replace(".csv.gz", "").replace("가격10년_", "")
    if item not in ITEMS:
        return df
    try:
        d = frame(call)
    except Exception as e:  # noqa: BLE001
        print(f"[하루치] 못 읽음 → 고정 파일만 씀 ({e})")
        return df
    d = d[d["항목"] == item]
    if d.empty:
        return df
    w = d.drop_duplicates(["날짜", "코드"], keep="last").pivot(index="날짜", columns="코드", values="값")
    w.index = pd.to_datetime(w.index) if isinstance(df.index, pd.DatetimeIndex) else w.index.astype(str)
    w.index.name = df.index.name
    out = w.combine_first(df)
    return out[list(df.columns) + [c for c in out.columns if c not in df.columns]].sort_index()


def _merge(call, target, sources, dry):
    """sources(경로 목록, 오래된 것부터)를 합쳐 target에 쓰고, 다시 읽어 줄 수·날짜가 맞을 때만 sources를 지움."""
    parts = [_read(call, p) for p in sources]
    parts = [p for p in parts if p is not None]
    df = pd.concat(parts, ignore_index=True).drop_duplicates(["날짜", "항목", "코드"], keep="last")
    df = df.sort_values(["날짜", "항목", "코드"]).reset_index(drop=True)
    name = target.split("/")[-1]
    print(f"[합치기] {name}: 파일 {len(sources)}개 → {len(df)}줄, 날짜 {df['날짜'].min()}~{df['날짜'].max()} ({df['날짜'].nunique()}일)")
    if dry:
        print("[합치기] 시험 실행: 쓰지도 지우지도 않음")
        return
    call("put", path=target, data=_pack(df), mime="application/octet-stream")
    back = _read(call, target)
    ok = (back is not None and len(back) == len(df) and set(back["날짜"]) == set(df["날짜"])
          and abs(float(back["값"].sum()) - float(df["값"].sum())) <= 1e-6 * max(1.0, abs(float(df["값"].sum()))))
    if not ok:
        print(f"[합치기] {name} 다시 읽은 값이 맞지 않음 → 원본은 지우지 않음")
        return
    for p in sources:
        if p != target:
            call("trash", path=p)
    print(f"[합치기] {name} 검증 맞음 → 원본 {len([p for p in sources if p != target])}개 지움")


def roll(call, today, dry=False):
    """날짜(datetime) 판정. today = 한국 날짜.
    - 끝난 달(오늘이 속한 달보다 앞)의 하루치가 남아 있으면 → 월 파일로 합침(이미 월 파일이 있으면 함께 합침) → 하루치 지움
      (말일이 휴장이어도, 말일 미국 종가가 다음 날 아침에 들어와도 다음 달 첫 실행에서 합쳐짐)
    - 끝난 해(올해보다 앞)의 월 파일이 있으면 → 연 파일로 합침 → 월 파일 지움"""
    today = pd.Timestamp(today)
    cur = today.strftime("%Y-%m")
    for ym in _folders(call, DAY):
        if ym >= cur:
            continue
        days = [f"{DAY}/{ym}/{n}" for n in _names(call, f"{DAY}/{ym}", "daily_")]
        if not days:
            continue
        target = f"{MON}/month_{ym.replace('-', '')}.parquet"
        have = target.split("/")[-1] in _names(call, MON, "month_")
        _merge(call, target, ([target] if have else []) + days, dry)
    months = _names(call, MON, "month_")
    for y in sorted({n[6:10] for n in months}):
        if int(y) >= today.year:
            continue
        target = f"{YEAR}/year_{y}.parquet"
        have = target.split("/")[-1] in _names(call, YEAR, "year_")
        _merge(call, target, ([target] if have else []) + [f"{MON}/{n}" for n in months if n[6:10] == y], dry)
    print("[합치기] 끝")
