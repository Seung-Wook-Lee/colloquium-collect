"""주 1번 자료 (source/weekly) — 매일 gate가 T(새 자료가 출처에 올라옴)일 때만 실행.

- CFTC 금융 선물 거래자 보고서: E-mini S&P 500 자산운용사 매수·매도(화요일 기준, 보통 금요일 미국 동부 15:30 공개) → 시장지표 CFTC_AM_LONG·CFTC_AM_SHORT (MI10), 레버리지 펀드(헤지펀드 등) CFTC_LEV_LONG·CFTC_LEV_SHORT (수급분석센터)
- 팩트셋 Earnings Insight 주간 보고서: S&P500 향후 12개월 PER(보통 금요일) → 시장지표 SP_FWD_PE (MI20)
- 배당: 야후 배당 기록 → 가격10년_배당 (밸류센터 V06)

실행: python source/weekly/weekly.py --job cftc|factset|dividend [--dry] [--fill-pe]
"""
import argparse
import io
import os
import re
import sys
import time

import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import db  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0"}


def cftc_am(last, who="asset_mgr"):
    """CFTC 금융 선물 거래자 보고서(선물만) — E-mini S&P 500 매수·매도 계약 수(주별, 보고 기준일).
    who = asset_mgr(자산운용사) 또는 lev_money(레버리지 펀드 = 헤지펀드 등)"""
    since = last or (pd.Timestamp.today() - pd.DateOffset(years=10)).strftime("%Y-%m-%d")
    r = requests.get("https://publicreporting.cftc.gov/resource/gpe5-46if.json", headers=UA, timeout=120, params={
        "$where": f"cftc_contract_market_code='13874A' AND report_date_as_yyyy_mm_dd > '{since}'",
        "$select": f"report_date_as_yyyy_mm_dd,{who}_positions_long,{who}_positions_short",
        "$order": "report_date_as_yyyy_mm_dd", "$limit": 5000})
    r.raise_for_status()
    d = pd.DataFrame(r.json())
    if d.empty:
        e = pd.Series(dtype=float, index=pd.Index([], dtype=object))
        return e, e
    d.index = pd.to_datetime(d["report_date_as_yyyy_mm_dd"]).dt.strftime("%Y-%m-%d")
    return (pd.to_numeric(d[f"{who}_positions_long"], errors="coerce").dropna(),
            pd.to_numeric(d[f"{who}_positions_short"], errors="coerce").dropna())


FS_URL = "https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_{}.pdf"
FS_PE = re.compile(r"forward\s+12-month\s+P/E\s+ratio\s+(?:for\s+the\s+S&P\s+500\s+)?is\s+(\d{1,2}\.\d)", re.I)


FS_ODD = []   # 200·404가 아닌 응답(막힘 확인용)


def _fs_get(u):
    """404면 None, 막히거나 끊기면 쉬었다가 4번까지 다시"""
    for i in range(4):
        try:
            g = requests.get(u, headers={"User-Agent": "colloquium-collect"}, timeout=60)
            if g.status_code == 200:
                return g.content
            if g.status_code == 404:
                return None
            FS_ODD.append(g.status_code)
        except Exception as e:
            FS_ODD.append(type(e).__name__)
        time.sleep(10 * (i + 1))
    return None


def _fs_week(fri):
    """그 주 보고서(금요일, 없으면 목요일·수요일·월요일 날짜, 뒤에 A 붙은 판) → (날짜, PER) 또는 None"""
    from pypdf import PdfReader
    for d in (fri, fri - pd.Timedelta(days=1), fri - pd.Timedelta(days=2), fri + pd.Timedelta(days=3)):   # 추수감사절 주는 수요일 판
        for suf in ("", "A"):
            c = _fs_get(FS_URL.format(f"{d:%m%d%y}{suf}"))
            if c and c[:4] == b"%PDF":
                txt = " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(c)).pages[:3])
                m = FS_PE.search(txt)
                if m:
                    return d, float(m.group(1))
    return None


def factset_fill(have):
    """한 번만: 10년 안에서 SP_FWD_PE가 비어 있는 주(막힘 429 등으로 못 받은 주)를 다시 받음"""
    from concurrent.futures import ThreadPoolExecutor
    have = pd.to_datetime(pd.Index(have))
    fris = [f for f in pd.date_range(pd.Timestamp.today() - pd.DateOffset(years=10), pd.Timestamp.today(), freq="W-FRI")
            if not ((have >= f - pd.Timedelta(days=1)) & (have <= f + pd.Timedelta(days=3))).any()]
    with ThreadPoolExecutor(2) as ex:
        got = [x for x in ex.map(_fs_week, fris) if x]
    if FS_ODD:
        print(f"[팩트셋 PER 채우기] 404 아닌 실패 {len(FS_ODD)}번: {pd.Series(FS_ODD).astype(str).value_counts().to_dict()}")
    print(f"[팩트셋 PER 채우기] 빈 주 {len(fris)}주 중 {len(got)}주 받음")
    return pd.Series([v for _, v in got], index=pd.Index([d.strftime("%Y-%m-%d") for d, _ in got], dtype=object), dtype=float).sort_index()


def factset_pe(last=None):
    """팩트셋 Earnings Insight 주간 보고서의 S&P500 향후 12개월 PER. last 다음 주부터, 없으면 10년치."""
    from concurrent.futures import ThreadPoolExecutor
    start = pd.Timestamp(last) + pd.Timedelta(days=1) if last is not None else pd.Timestamp.today() - pd.DateOffset(years=10)
    fris = list(pd.date_range(start, pd.Timestamp.today(), freq="W-FRI"))
    with ThreadPoolExecutor(3) as ex:
        got = [x for x in ex.map(_fs_week, fris) if x]
    if FS_ODD:
        print(f"[팩트셋 PER] 404 아닌 실패 {len(FS_ODD)}번: {pd.Series(FS_ODD).astype(str).value_counts().to_dict()}")
    print(f"[팩트셋 PER] 금요일 {len(fris)}주 중 {len(got)}주 받음" + (f", 마지막 {got[-1][0]:%Y-%m-%d} {got[-1][1]}" if got else ""))
    return pd.Series([v for _, v in got], index=pd.Index([d.strftime("%Y-%m-%d") for d, _ in got], dtype=object), dtype=float).sort_index()


def add_new(df, col, s):
    if col not in df.columns:
        df[col] = float("nan")
    last = df[col].last_valid_index()
    new = s[s.index > last] if last is not None else s
    for d, v in new.items():
        if d not in df.index:
            df.loc[d] = float("nan")
        df.at[d, col] = v
    print(f"[{col}] 마지막 {last} → 새 {len(new)}" + (f" (끝 {new.index[-1]} = {new.iloc[-1]})" if len(new) else ""))
    return len(new)


def job_cftc(dry):
    df = db.read_market()
    lo, sh = cftc_am(df["CFTC_AM_LONG"].last_valid_index() if "CFTC_AM_LONG" in df.columns else None)
    n = add_new(df, "CFTC_AM_LONG", lo) + add_new(df, "CFTC_AM_SHORT", sh)
    # 레버리지 펀드(헤지펀드 등) 같은 보고서, 처음엔 10년치
    lo, sh = cftc_am(df["CFTC_LEV_LONG"].last_valid_index() if "CFTC_LEV_LONG" in df.columns else None, "lev_money")
    n += add_new(df, "CFTC_LEV_LONG", lo) + add_new(df, "CFTC_LEV_SHORT", sh)
    if n and not dry:
        db.write_market(df)
        print("[드라이브] 시장지표 씀")


def job_factset(dry, fill=False):
    df = db.read_market()
    if fill:
        f = factset_fill(df["SP_FWD_PE"].dropna().index)
        n = 0
        for d, val in f.items():
            if d not in df.index:
                df.loc[d] = float("nan")
            if pd.isna(df.at[d, "SP_FWD_PE"]):
                df.at[d, "SP_FWD_PE"], n = val, n + 1
    else:
        n = add_new(df, "SP_FWD_PE", factset_pe(df["SP_FWD_PE"].last_valid_index() if "SP_FWD_PE" in df.columns else None))
    if n and not dry:
        db.write_market(df)
        print("[드라이브] 시장지표 씀")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, choices=["cftc", "factset", "dividend"])
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--fill-pe", action="store_true")
    a = ap.parse_args()
    if a.job == "cftc":
        job_cftc(a.dry)
    elif a.job == "factset":
        job_factset(a.dry, a.fill_pe)
    else:
        import dividend
        sys.argv = ["dividend.py"] + (["--dry"] if a.dry else [])
        dividend.main()


if __name__ == "__main__":
    main()
