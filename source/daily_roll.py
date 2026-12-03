"""월·연 파일 만들기 (gate.yml이 매일 부름, 날짜(datetime) 판정).
- 지난달 월 파일(월/month_YYYYMM.parquet)이 없으면 그 달 하루치를 합쳐 만듦
- 1월에 지난해 연 파일(연/year_YYYY.parquet)이 없으면 월 파일을 합쳐 만듦
합친 하루치·월 파일은 지우지 않음(읽을 때 건너뜀). 10년치 고정 파일은 건드리지 않음.
실행: python source/daily_roll.py [--dry]
"""
import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis"))
import daily as DAILY  # noqa: E402
import drive as DR  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    today = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None).normalize()
    print(f"[월·연 합치기] 오늘 {today:%Y-%m-%d}")
    DAILY.roll(DR.call, today, a.dry)
    DAILY.roll_gen(DR.call, today, a.dry)   # 시장지표·국내수급·공매도·ETF좌수일별·외국인보유율 (12/3)
