"""수집 자료 전면 점검(12/2 의장 "모든 자료 수집 재검토"): 드라이브 1_data 가격10년_* 파일마다 칸별 마지막 날짜.
- 넓은 파일(날짜 × 칸): 칸마다 마지막 값 날짜. 파일 전체 마지막 날보다 늦은 칸을 따로 적음.
- 긴 파일(날짜 칸이 있는 표): 가장 늦은 날짜와 종목별로 뒤처진 수.
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402

pd.set_option("display.width", 250)
WIDE = ["시장지표", "종가", "고가", "저가", "거래량", "PER", "EPS", "PEG"]
LONG = ["ETF좌수일별", "국내수급", "외국인보유율", "공매도", "SEC재무", "DART재무", "13F", "배당", "ETF자금월별"]
now = pd.Timestamp.now(tz="Asia/Seoul")
print(f"[점검 시각] {now:%Y-%m-%d %H:%M} 한국 시각")
for f in WIDE:
    try:
        w = DR.wide("가격10년_" + f)
        w.index = pd.to_datetime(w.index.astype(str).str[:10], errors="coerce")
        last = w.apply(lambda s: s.last_valid_index())
        top = last.max()
        print(f"\n===== {f}: 칸 {w.shape[1]}개, 가장 늦은 날 {top:%Y-%m-%d}")
        if f == "시장지표":
            for c, d in last.sort_values().items():
                print(f"  {c:16s} {d:%Y-%m-%d}" if pd.notna(d) else f"  {c:16s} 없음")
        else:
            behind = last[last < top].sort_values()
            print(f"  가장 늦은 날에 값 없는 칸 {len(behind)}개")
            for c, d in behind.head(40).items():
                print(f"  {c:12s} {d:%Y-%m-%d}" if pd.notna(d) else f"  {c:12s} 없음")
    except Exception as e:  # noqa: BLE001
        print(f"\n===== {f}: 읽기 실패 {e}")
for f in LONG:
    try:
        d = DR.long("가격10년_" + f, dtype=str)
        dc = next((c for c in d.columns if c in ("날짜", "수집일", "결제일", "공시일", "분기말", "보고일", "date", "기준일")), None)
        print(f"\n===== {f}: {d.shape}, 칸 {list(d.columns)[:10]}")
        if dc:
            dt = pd.to_datetime(d[dc].str[:10], errors="coerce")
            print(f"  가장 늦은 {dc} {dt.max():%Y-%m-%d}, 그날 줄 {int((dt == dt.max()).sum())}개")
            k = next((c for c in d.columns if c in ("코드", "ticker", "티커", "종목")), None)
            if k:
                g = dt.groupby(d[k]).max()
                print(f"  종목 {len(g)}개 중 가장 늦은 날보다 뒤처진 종목 {int((g < dt.max()).sum())}개")
                if f in ("ETF좌수일별", "공매도"):
                    print("  종목별 마지막: " + ", ".join(f"{a} {b:%m-%d}" for a, b in g.sort_values().items()))
    except Exception as e:  # noqa: BLE001
        print(f"\n===== {f}: 읽기 실패 {e}")
