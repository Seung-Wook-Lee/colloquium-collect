"""일회용(12/3 의장): 10년치 가격 파일을 2026-11-30까지만 남기고, 12/1부터 줄은 하루치 파일로 옮김. 끝나면 이 파일·워크플로 삭제.
--list : 1_data 의 .csv.gz 파일 전부 이름·줄 수·마지막 날짜·12/1부터 줄 수 표
--trash: 안 쓰는 가격10년_ 파일 7개 지움(휴지통)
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
    {"--list": listing, "--run": run, "--trash": trash}[sys.argv[1]]()
