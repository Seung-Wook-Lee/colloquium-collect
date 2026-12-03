"""하루치·월·연 파일 (가격 쓰기·읽기 공용). 12/3 의장 확정.

드라이브 1_data 안
- 고정 파일: 가격10년_{항목}.csv.gz — 2026-11-30까지의 10년치. 앞으로 고치지 않는다.
- 하루치: 하루치/YYYY-MM/daily_YYYYMMDD_{시장}_{묶음}.parquet — 수집 때마다 새로 올리기만 함(내려받기 0)
- 월: 월/month_YYYYMM.parquet — 그 달이 끝나면 그 달 하루치를 합쳐 만들고, 검증되면 하루치는 지움
- 연: 연/year_YYYY.parquet — 그 해가 끝나면 월 파일을 합쳐 만들고, 검증되면 월 파일은 지움
줄 형식(모든 파일 같음): 날짜(YYYY-MM-DD), 항목(시가·고가·저가·종가·거래량·PER·EPS·PEG), 코드, 값
읽을 때: 고정 + 연 + 월 + 하루치를 한 번에 합침. 같은 칸은 나중 것(하루치 > 월 > 연 > 고정)이 이김.

call(action, **kw) → 드라이브 응답 dict (list·get·put·trash)

그 밖의 매일 갱신 파일(GEN: 시장지표·국내수급·공매도·ETF좌수일별·외국인보유율, 12/3 의장) — 줄 모양(칸)이 파일마다 달라
원래 칸 그대로 둔다: 하루치/YYYY-MM/daily_YYYYMMDD_g_{항목}.parquet(그날 줄 전부), 월/month_YYYYMM_g_{항목}.parquet,
연/year_YYYY_g_{항목}.parquet. 고정 파일(11/30까지)은 쓰지 않는다. 읽기 = read_gen(고정 + 연 + 월 + 하루치, 같은 열쇠는 나중 것).
쓰기 = save_gen(바뀐 날의 하루치 파일만 올림). 합치기 = roll(가격 8개와 같은 날짜 판정).
"""
import base64
import io

import pandas as pd

ROOT = "콜로키움 수집데이터/1_data"
DAY, MON, YEAR = f"{ROOT}/하루치", f"{ROOT}/월", f"{ROOT}/연"
ITEMS = {"시가", "고가", "저가", "종가", "거래량", "PER", "EPS", "PEG"}
COLS = ["날짜", "항목", "코드", "값"]
_ALL = None   # 한 번 실행 안에서는 한 번만 받음


def _names(call, path, head, gen=False):
    """가격 8개 파일(gen=False)과 그 밖의 묶음 파일(gen=True, 이름에 '_g_')을 나눠 고름"""
    try:
        out = call("list", path=path)
    except Exception as e:  # noqa: BLE001  (아직 없는 달 폴더)
        print(f"[하루치] {path.split('/')[-1]} 목록 못 읽음 ({type(e).__name__})")
        return []
    return sorted(f["name"] for f in out.get("files", []) if f["name"].startswith(head) and f["name"].endswith(".parquet")
                  and (("_g_" in f["name"]) == gen))


def _folders(call, path):
    """하루치 아래 달 폴더(YYYY-MM). 드라이브 창구 list가 폴더 목록을 주지 않아(12/4 자르기 확인: 하루치 0개로 읽힘)
    2026-12부터 이번 달까지 달 이름을 날짜로 만들어 씀. 폴더 목록을 주면 그것과 합침."""
    out = call("list", path=path)
    have = {f["name"] for f in out.get("folders", [])}
    end = (pd.Timestamp.now(tz="Asia/Seoul") + pd.Timedelta(days=1)).tz_localize(None)
    have |= {f"{p.year}-{p.month:02d}" for p in pd.period_range("2026-12", end, freq="M")}
    return sorted(have)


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
    if item in GEN:
        return add_gen(name, df, call)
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


# ---------------- 그 밖의 매일 갱신 파일 (원래 칸 그대로) ----------------
CUT = "2026-11-30"   # 고정 파일 마지막 날 (12/3 의장)
GEN = {   # 항목: (모양, 날짜 칸, 열쇠 칸). wide = 날짜 × 칸 표(첫 칸이 날짜), long = 줄 형식
    "시장지표": ("wide", None, None),
    "국내수급": ("long", "날짜", ["날짜", "코드"]),
    "공매도": ("long", "결제일", ["결제일", "ticker"]),
    "ETF좌수일별": ("long", "수집일", ["수집일", "코드"]),
    "외국인보유율": ("long", "날짜", ["날짜", "코드"]),
    "시장수급": ("long", "날짜", ["날짜", "코드"]),   # 12/3 새로: 코스피·코스닥 투자자별(고정 파일 없음, 하루치부터)
}
_GEN = {}   # 한 번 실행 안에서 항목별로 한 번만 받음


def gen_item(name):
    it = name.split("/")[-1].replace(".csv.gz", "").replace("가격10년_", "")
    return it if it in GEN else None


def _day(v):
    """'20261203', '2026-12-03', Timestamp → '2026-12-03'"""
    s = str(v)[:10]
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) >= 8 and s[:8].isdigit() else s


def _gen_parts(call, it):
    if it in _GEN:
        return _GEN[it]
    tag = f"_g_{it}.parquet"
    paths = [f"{YEAR}/{n}" for n in _names(call, YEAR, "year_", True) if n.endswith(tag)]
    paths += [f"{MON}/{n}" for n in _names(call, MON, "month_", True) if n.endswith(tag)]
    for ym in _folders(call, DAY):
        paths += [f"{DAY}/{ym}/{n}" for n in _names(call, f"{DAY}/{ym}", "daily_", True) if n.endswith(tag)]
    parts = [p for p in (_read(call, x) for x in paths) if p is not None and len(p)]
    _GEN[it] = pd.concat(parts, ignore_index=True) if parts else None
    print(f"[하루치] {it}: 파일 {len(paths)}개 → {0 if _GEN[it] is None else len(_GEN[it])}줄")
    return _GEN[it]


def _like(x, df):
    """x의 칸 자료형을 df(고정 파일을 읽은 표)에 맞춤"""
    for c in x.columns:
        if c in df.columns:
            if pd.api.types.is_numeric_dtype(df[c]) and len(df[c].dropna()):
                x[c] = pd.to_numeric(x[c], errors="coerce")
            elif not pd.api.types.is_numeric_dtype(df[c]):
                x[c] = x[c].where(x[c].isna(), x[c].astype(str))
    return x


def add_gen(name, df, call):
    """고정 파일 표 df + 연·월·하루치 (같은 날·같은 열쇠는 나중 것). wide는 df.index가 날짜."""
    it = gen_item(name)
    if it is None:
        return df
    try:
        x = _gen_parts(call, it)
    except Exception as e:  # noqa: BLE001
        print(f"[하루치] {it} 못 읽음 → 고정 파일만 씀 ({e})")
        return df
    if x is None:
        return df
    kind, dcol, key = GEN[it]
    x = x.copy()
    if kind == "wide":
        x = x.set_index(x.columns[0])
        x.index = pd.to_datetime(x.index) if isinstance(df.index, pd.DatetimeIndex) else x.index.astype(str)
        x.index.name = df.index.name
        x = _like(x, df)
        out = pd.concat([df, x])
        out = out.groupby(level=0, sort=True).last()   # 같은 날은 나중 값(빈칸은 앞 값 유지)
        return out[list(df.columns) + [c for c in out.columns if c not in df.columns]]
    x = _like(x, df)
    out = pd.concat([df, x], ignore_index=True)
    return out.drop_duplicates(key, keep="last").reset_index(drop=True)


def save_gen(call, name, before, after, dry=False, old_ok=False):
    """수집기가 만든 전체 표(after)와 읽어 온 표(before)를 비교해, 11/30 뒤 바뀐 날만 하루치 파일로 올림(그날 줄 전부).
    고정 파일은 쓰지 않는다. 11/30까지 날짜가 바뀌었으면 알리기만 함."""
    it = gen_item(name)
    kind, dcol, key = GEN[it]

    def by_day(t):
        if t is None or len(t) == 0:
            return {}
        t = t.reset_index() if kind == "wide" else t
        c = t.columns[0] if kind == "wide" else dcol
        d = t[c].map(_day)
        return {k: g for k, g in t.groupby(d)}

    b, a = by_day(before), by_day(after)
    def same(x, y):   # 그날 줄이 같은가(모두 빈 칸은 빼고 비교: 새 칸이 생겨도 빈 날은 바뀐 것이 아님)
        if x is None:
            return False
        x, y = x.dropna(axis=1, how="all"), y.dropna(axis=1, how="all")
        if len(x) != len(y) or set(x.columns) != set(y.columns):
            return False
        c = sorted(x.columns)
        return x[c].astype(str).sort_values(c).reset_index(drop=True).equals(y[c].astype(str).sort_values(c).reset_index(drop=True))
    changed = [d for d in sorted(a) if not same(b.get(d), a[d])]
    old = [] if old_ok else [d for d in changed if d <= CUT]
    new = changed if old_ok else [d for d in changed if d > CUT]
    if old:
        print(f"[하루치] {it}: 11/30까지 날짜 {len(old)}일이 달라졌지만 고정 파일은 쓰지 않음 ({old[:3]}…)")
    for d in new:
        g = a[d]
        if kind == "wide":
            g = g.rename(columns={g.columns[0]: "날짜"})
        path = f"{DAY}/{d[:7]}/daily_{d.replace('-', '')}_g_{it}.parquet"
        if dry:
            print(f"[하루치] (시험) {path.split('/')[-1]} {len(g)}줄")
            continue
        buf = io.BytesIO()
        g = g.copy()
        for c in g.columns:
            if not pd.api.types.is_numeric_dtype(g[c]):   # 글자 칸은 글자로(빈칸은 빈칸 그대로)
                g[c] = g[c].where(g[c].isna(), g[c].astype(str))
        g.to_parquet(buf, index=False)
        call("put", path=path, data=base64.b64encode(buf.getvalue()).decode(), mime="application/octet-stream")
        print(f"[하루치] {path.split('/')[-1]} {len(g)}줄 올림")
    _GEN.pop(it, None)
    return new


def roll_gen(call, today, dry=False):
    """GEN 파일 합치기: 끝난 달 하루치 → 월, 끝난 해 월 → 연. 다시 읽어 줄 수·날짜가 맞을 때만 원본 지움."""
    today = pd.Timestamp(today)
    cur = today.strftime("%Y-%m")

    def merge(target, sources, it):
        kind, dcol, key = GEN[it]
        parts = [p for p in (_read(call, x) for x in sources) if p is not None]
        df = pd.concat(parts, ignore_index=True)
        k = ([df.columns[0]] if kind == "wide" else key)
        df = df.drop_duplicates(k, keep="last").reset_index(drop=True)
        days = set(df[df.columns[0] if kind == "wide" else dcol].map(_day))
        print(f"[합치기] {target.split('/')[-1]}: 파일 {len(sources)}개 → {len(df)}줄, {len(days)}일")
        if dry:
            return
        buf = io.BytesIO()
        df.to_parquet(buf, index=False)
        call("put", path=target, data=base64.b64encode(buf.getvalue()).decode(), mime="application/octet-stream")
        back = _read(call, target)
        ok = back is not None and len(back) == len(df) and set(back[back.columns[0] if kind == "wide" else dcol].map(_day)) == days
        if not ok:
            print(f"[합치기] {target.split('/')[-1]} 다시 읽은 값이 맞지 않음 → 원본은 지우지 않음")
            return
        for x in sources:
            if x != target:
                call("trash", path=x)

    for it in GEN:
        tag = f"_g_{it}.parquet"
        for ym in _folders(call, DAY):
            if ym >= cur:
                continue
            days = [f"{DAY}/{ym}/{n}" for n in _names(call, f"{DAY}/{ym}", "daily_", True) if n.endswith(tag)]
            if days:
                tgt = f"{MON}/month_{ym.replace('-', '')}{tag}"
                have = tgt.split("/")[-1] in _names(call, MON, "month_", True)
                merge(tgt, ([tgt] if have else []) + days, it)
        months = [n for n in _names(call, MON, "month_", True) if n.endswith(tag)]
        for y in sorted({n[6:10] for n in months}):
            if int(y) >= today.year:
                continue
            tgt = f"{YEAR}/year_{y}{tag}"
            have = tgt.split("/")[-1] in _names(call, YEAR, "year_", True)
            merge(tgt, ([tgt] if have else []) + [f"{MON}/{n}" for n in months if n[6:10] == y], it)
