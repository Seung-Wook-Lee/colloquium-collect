"""일회용(12/3 의장): 10년치 가격 파일을 2026-11-30까지만 남기고, 12/1부터 줄은 하루치 파일로 옮김. 끝나면 이 파일·워크플로 삭제.
--list : 1_data 의 .csv.gz 파일 전부 이름·줄 수·마지막 날짜·12/1부터 줄 수 표
--trash: 안 쓰는 가격10년_ 파일 7개 지움(휴지통)
--run-gen: 그 밖의 매일 갱신 5개(시장지표·국내수급·공매도·ETF좌수일별·외국인보유율), 같은 방식(원래 칸 그대로)
--run  : 가격 8개(시가·고가·저가·종가·거래량·PER·EPS·PEG)만
         ① 사본(1_data/사본_20261203/) ② 12/1부터 줄 → 하루치/2026-12/daily_YYYYMMDD_all_옮김.parquet, 다시 읽어 검증
         ③ 검증이 모두 맞을 때만 10년치 파일을 11/30까지로 잘라 씀, 다시 읽어 검증
"""
import base64
import gzip
import io
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis"))
import daily as DAILY  # noqa: E402
import drive as DR  # noqa: E402

ROOT, CUT = "콜로키움 수집데이터/1_data", "2026-11-30"
ITEMS = ["시가", "고가", "저가", "종가", "거래량", "PER", "EPS", "PEG"]


def get(name):
    return base64.b64decode(DR.call("get", path=f"{ROOT}/{name}")["data"])


def dates(df):
    for c in ("날짜", "Date", "date"):
        if c in df.columns:
            return pd.to_datetime(df[c].astype(str), errors="coerce", format="mixed")
    return pd.to_datetime(pd.Series(df.index.astype(str)), errors="coerce", format="mixed")


def listing():
    files = sorted(f["name"] for f in DR.call("list", path=ROOT)["files"] if f["name"].endswith(".csv.gz"))
    print("| 파일 | 줄 수 | 마지막 날짜 | 12/1부터 줄 |\n|---|---|---|---|")
    for n in files:
        try:
            df = pd.read_csv(io.BytesIO(get(n)), compression="gzip", index_col=0, low_memory=False)
            if "날짜" in df.columns or "Date" in df.columns:
                df = df.reset_index()
            d = dates(df)
            print(f"| {n} | {len(df)} | {d.max():%Y-%m-%d} | {(d > CUT).sum()} |")
        except Exception as e:  # noqa: BLE001
            print(f"| {n} | 읽기 실패 ({type(e).__name__}) | | |")


def run():
    base, moved = {}, []
    for it in ITEMS:
        n = f"가격10년_{it}.csv.gz"
        raw = get(n)
        DR.call("put", path=f"{ROOT}/사본_20261203/{n}", data=base64.b64encode(raw).decode(), mime="application/x-gzip")
        df = pd.read_csv(io.BytesIO(raw), compression="gzip", index_col=0)
        df.index = df.index.astype(str).str[:10]
        new = df[df.index > CUT]
        for day, row in new.iterrows():
            moved += DAILY.rows(day, it, row.to_dict())
        base[it] = (n, df, df[df.index <= CUT])
        print(f"[{it}] 사본 씀, 전체 {len(df)}줄, 남길 줄 {len(base[it][2])}, 옮길 날 {list(new.index)}")
    m = pd.DataFrame(moved, columns=DAILY.COLS)
    ok = True
    for day, g in m.groupby("날짜"):
        path = f"{DAILY.DAY}/{day[:7]}/daily_{day.replace('-', '')}_all_옮김.parquet"
        DR.call("put", path=path, data=DAILY._pack(g), mime="application/octet-stream")
        back = DAILY._read(DR.call, path)
        same = back is not None and len(back) == len(g) and abs(back["값"].sum() - g["값"].sum()) < 1e-6 * max(1, abs(g["값"].sum()))
        ok &= same
        print(f"[하루치] {path.split('/')[-1]} {len(g)}줄, 다시 읽기 {'맞음' if same else '틀림'}")
    if not ok:
        raise SystemExit("하루치 검증이 틀림 → 10년치 파일은 자르지 않음")
    for it, (n, full, keep) in base.items():
        DR.call("put", path=f"{ROOT}/{n}", data=base64.b64encode(gzip.compress(keep.to_csv().encode("utf-8"), mtime=0)).decode(),
                mime="application/x-gzip")
        back = pd.read_csv(io.BytesIO(get(n)), compression="gzip", index_col=0)
        print(f"[{it}] 자름: {len(full)}→{len(back)}줄, 마지막 {str(back.index[-1])[:10]}")
    DAILY._ALL = None
    w = DR.wide("가격10년_종가")
    print(f"[확인] 합쳐 읽은 종가 마지막 날 {w.index[-1]:%Y-%m-%d}, 12/1~ 줄 {(w.index > CUT).sum()}")


def run_gen():
    """시장지표·국내수급·공매도·ETF좌수일별·외국인보유율(12/3 의장 14개 중 가격 8개 밖, 유니버스는 날짜 자료가 아니라 뺌):
    ① 사본 ② 12/1부터 줄 → 하루치/YYYY-MM/daily_YYYYMMDD_g_{항목}.parquet(이미 있는 날은 그 파일 값이 이김), 다시 읽어 줄 수 검증
    ③ 맞을 때만 고정 파일을 11/30까지로 잘라 씀, 다시 읽어 검증"""
    for it, (kind, dcol, key) in DAILY.GEN.items():
        if it == "시장수급":   # 12/3 새로 생긴 것, 고정 파일 없음
            continue
        n = f"가격10년_{it}.csv.gz"
        raw = get(n)
        DR.call("put", path=f"{ROOT}/사본_20261203/{n}", data=base64.b64encode(raw).decode(), mime="application/x-gzip")
        if kind == "wide":
            df = pd.read_csv(io.BytesIO(raw), compression="gzip", index_col=0)
            df.index = df.index.astype(str)
            d = pd.Series(df.index.map(DAILY._day), index=df.index)
        else:
            df = pd.read_csv(io.BytesIO(raw), compression="gzip", dtype=str, low_memory=False)
            d = df[dcol].map(DAILY._day)
        late, keep = df[(d > CUT).values], df[(d <= CUT).values]
        print(f"[{it}] 사본 씀, 전체 {len(df)}줄, 남길 줄 {len(keep)}, 옮길 줄 {len(late)} ({sorted(set(d[d > CUT]))})")
        if len(late):
            empty = df.iloc[0:0]
            have = DAILY.add_gen(n, empty, DR.call)          # 이미 올라간 하루치(수집기가 새 구조로 쓴 것)
            after = DAILY.add_gen(n, late, DR.call)           # 고정 파일 12/1~ 줄 + 하루치(하루치가 이김)
            DAILY.save_gen(DR.call, n, have, after)
            back = DAILY.add_gen(n, empty, DR.call)
            bd = (pd.Series(back.index.map(DAILY._day)) if kind == "wide" else back[dcol].map(DAILY._day))
            ad = (pd.Series(after.index.map(DAILY._day)) if kind == "wide" else after[dcol].map(DAILY._day))
            if len(back) < len(after) or set(ad[ad > CUT]) - set(bd):
                raise SystemExit(f"[{it}] 하루치 검증이 틀림({len(back)} < {len(after)}) → 고정 파일은 자르지 않음")
            print(f"[{it}] 하루치 다시 읽기 맞음: {len(back)}줄")
        if len(late) == 0 and d.max() <= CUT:
            print(f"[{it}] 12/1부터 줄 없음 → 고정 파일 그대로")
            continue
        body = keep.to_csv() if kind == "wide" else keep.to_csv(index=False)
        DR.call("put", path=f"{ROOT}/{n}", data=base64.b64encode(gzip.compress(body.encode("utf-8"), mtime=0)).decode(),
                mime="application/x-gzip")
        chk = pd.read_csv(io.BytesIO(get(n)), compression="gzip", index_col=0 if kind == "wide" else None, dtype=None if kind == "wide" else str)
        print(f"[{it}] 자름: {len(df)}→{len(chk)}줄 (예상 {len(keep)})")
        if len(chk) != len(keep):
            raise SystemExit(f"[{it}] 자른 파일 줄 수가 다름 → 사본_20261203에서 되돌릴 것")


GONE = ["조합시험", "정제", "공부후보", "공부승인", "주가뉴스후보", "블록점수", "블록성적"]   # 12/3 의장 삭제 허락(코드에서 읽는 곳 없음)


def trash():
    files = DR.call("list", path=ROOT)["files"]
    print("| 파일 | 크기 | 결과 |\n|---|---|---|")
    for g in GONE:
        hit = [f for f in files if f["name"].split(".")[0] == f"가격10년_{g}"]
        if not hit:
            print(f"| 가격10년_{g} | | 드라이브에 없음 |")
        for f in hit:
            out = DR.call("trash", path=f"{ROOT}/{f['name']}")
            print(f"| {f['name']} | {f.get('size', 0) / 1e6:.1f}MB | 지움 {out.get('trashed', '?')}개 |")


if __name__ == "__main__":
    {"--list": listing, "--run": run, "--run-gen": run_gen, "--trash": trash}[sys.argv[1]]()
