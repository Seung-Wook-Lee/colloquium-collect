"""회의 자료 수집 (source/market)

자료: 공포와 탐욕 지수, CTA 포지션 근사(S&P500·나스닥100·러셀2000 가격으로 계산), VIX, 하이일드 스프레드,
미국채 10년 금리, MOVE 지수, WTI, 주식 풋콜 비율.

- 저장은 드라이브 '콜로키움 수집데이터/1_data/가격10년_시장지표.csv.gz' 한 파일(새 파일 없음).
- 이미 있는 자료는 다시 받지 않는다. 각 칸의 마지막 값 다음 날짜부터만 덧붙인다.
- WTI 칸이 없으면 처음 한 번만 10년치를 받는다.
- 하이일드 스프레드는 FRED가 3년치만 공개 → 3년치로 간다(의장 11/27).
- 한투에 없는 자료라 다른 곳에서 받는다(의장 11/27):
    FRED: 10년 금리(DGS10), 하이일드 스프레드(BAMLH0A0HYM2), WTI(DCOILWTICO)
    Cboe: VIX, 원유 변동성 지수(OVX), 주식 풋콜 비율(CPCE, 날짜별 시장 통계 'EQUITY PUT/CALL RATIO', 의장 11/27 "풋콜 받으세요. 매일")
    야후: MOVE, S&P500(고가·저가 포함)·나스닥100·러셀2000 (CTA 계산용 가격)
    공포와 탐욕 지수: CNN 값을 매일 모아 공개하는 GitHub 자료(whit3rabbit/fear-greed-data)

11/30 의장 "새 출처 허락함, 코딩해서 넣어"(바닥 기준 MI17·MI20·MI21·MI22):
    FRED: 2년 금리(DGS2) — 칸이 없으면 처음 한 번 10년치
    미국 상품선물거래위원회(CFTC) 금융 선물 거래자 보고서: E-mini S&P 500(코드 13874A) 자산운용사 매수·매도 계약 수
        (주 1번, 화요일 기준), 칸이 없으면 처음 한 번 10년치 → CFTC_AM_LONG, CFTC_AM_SHORT
    미국개인투자자협회(AAII) 투자심리 조사: 강세·약세 % (주 1번, 목요일) → AAII_BULL, AAII_BEAR
    S&P 다우존스 지수 S&P 500 이익 전망 엑셀: 앞으로 4분기 영업이익 전망 합(주당) → SP_FWD_EPS (과거 전망 이력은 없어 오늘부터 쌓음)

11/30 19:52 의장 결정: S&P 다우존스가 자동 접속을 막아(403) S&P500 PER은 팩트셋 주간 보고서(Earnings Insight, 무료 PDF, 금요일)에서 받음.
    본문 "The forward 12-month P/E ratio for the S&P 500 is 17.1" → SP_FWD_PE (보고서 날짜에 기록)
    칸이 없으면 처음 한 번 10년치 보고서로 이력을 채움.

실행: python source/market/collect.py [--dry]
필요한 시크릿: FRED_KEY, DRIVE_URL, DRIVE_TOKEN
"""
import argparse
import base64
import gzip
import io
import json
import os
import re
import time

import pandas as pd
import requests

DB = "콜로키움 수집데이터/1_data/가격10년_시장지표.csv.gz"
UA = {"User-Agent": "Mozilla/5.0"}


# ---------------- 드라이브 창구 ----------------
def drive(action, **kw):
    body = {"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}
    for i in range(4):
        try:
            out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=300).json()
            if out.get("ok"):
                return out
            raise RuntimeError(out.get("error"))
        except Exception as e:
            if i == 3:
                raise
            print(f"[드라이브] {action} 다시 시도 ({e})")
            time.sleep(5 * (i + 1))


# ---------------- 받는 곳 ----------------
def fred(sid, start):
    r = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=60, params={
        "series_id": sid, "api_key": os.environ["FRED_KEY"], "file_type": "json",
        "observation_start": start})
    r.raise_for_status()
    s = pd.Series({o["date"]: o["value"] for o in r.json()["observations"]})
    return pd.to_numeric(s, errors="coerce").dropna()


def cboe_vix(sym="VIX"):
    """Cboe 지수 일별 종가 전체(VIX, OVX = 원유 변동성 지수)"""
    r = requests.get(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv",
                     headers=UA, timeout=60)
    r.raise_for_status()
    d = pd.read_csv(io.StringIO(r.text))
    d["DATE"] = pd.to_datetime(d["DATE"]).dt.strftime("%Y-%m-%d")
    col = "CLOSE" if "CLOSE" in d.columns else d.columns[-1]   # OVX 파일은 DATE·OVX 두 칸
    return pd.to_numeric(d.set_index("DATE")[col], errors="coerce").dropna()


def cboe_cpce(last):
    """마지막 값 다음 평일부터 오늘까지 Cboe 날짜별 시장 통계에서 주식 풋콜 비율."""
    start = pd.Timestamp(last) + pd.Timedelta(days=1) if last else pd.Timestamp.today() - pd.Timedelta(days=30)
    out = {}
    for d in pd.bdate_range(start.normalize(), pd.Timestamp.today().normalize()):
        r = requests.get(f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{d:%Y-%m-%d}_daily_options",
                         headers=UA, timeout=30)
        if r.status_code != 200:
            continue  # 휴장일·아직 안 나온 날
        for x in r.json().get("ratios", []):
            if "EQUITY" in str(x.get("name", "")).upper():
                out[f"{d:%Y-%m-%d}"] = float(x["value"])
                break
    return pd.Series(out, dtype=float, index=pd.Index(list(out), dtype=object))   # 새 날이 없어도 글자 날짜 칸


def cftc_am(last):
    """CFTC 금융 선물 거래자 보고서(선물만) — E-mini S&P 500 자산운용사 매수·매도 계약 수(주별, 보고 기준일)"""
    since = last or (pd.Timestamp.today() - pd.DateOffset(years=10)).strftime("%Y-%m-%d")
    r = requests.get("https://publicreporting.cftc.gov/resource/gpe5-46if.json", headers=UA, timeout=120, params={
        "$where": f"cftc_contract_market_code='13874A' AND report_date_as_yyyy_mm_dd > '{since}'",
        "$select": "report_date_as_yyyy_mm_dd,asset_mgr_positions_long,asset_mgr_positions_short",
        "$order": "report_date_as_yyyy_mm_dd", "$limit": 5000})
    r.raise_for_status()
    d = pd.DataFrame(r.json())
    if d.empty:
        e = pd.Series(dtype=float, index=pd.Index([], dtype=object))
        return e, e
    d.index = pd.to_datetime(d["report_date_as_yyyy_mm_dd"]).dt.strftime("%Y-%m-%d")
    return (pd.to_numeric(d["asset_mgr_positions_long"], errors="coerce").dropna(),
            pd.to_numeric(d["asset_mgr_positions_short"], errors="coerce").dropna())


def aaii():
    """AAII 투자심리 조사 전체 이력(엑셀): 날짜, 강세 %, 약세 %"""
    r = requests.get("https://www.aaii.com/files/surveys/sentiment.xls", headers=UA, timeout=60)
    r.raise_for_status()
    x = pd.read_excel(io.BytesIO(r.content), header=None)
    h = next(i for i in range(min(len(x), 20)) if any(str(c).strip().lower() == "bullish" for c in x.iloc[i]))
    cols = [str(c).strip().lower() for c in x.iloc[h]]
    d = x.iloc[h + 1:].copy()
    d.columns = cols
    dt = pd.to_datetime(d.iloc[:, 0], errors="coerce")
    d = d[dt.notna()]
    d.index = dt[dt.notna()].dt.strftime("%Y-%m-%d")
    d = d[~d.index.duplicated(keep="last")].sort_index()
    k = lambda c: pd.to_numeric(d[c], errors="coerce").dropna()
    bull, bear = k("bullish"), k("bearish")
    if bull.max() <= 1.5:          # 0.35 같은 비율이면 %로
        bull, bear = bull * 100, bear * 100
    return bull, bear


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


def sp_fwd_eps():
    """S&P 다우존스 지수 공식 S&P 500 이익 전망 엑셀 → 아직 발표 전 4분기 영업이익 전망(주당) 합"""
    r = requests.get("https://www.spglobal.com/spdji/en/documents/additional-material/sp-500-eps-est.xlsx",
                     headers=UA, timeout=60)
    r.raise_for_status()
    x = pd.read_excel(io.BytesIO(r.content), sheet_name=None, header=None)
    sh = next((v for k, v in x.items() if "ESTIMATE" in k.upper()), next(iter(x.values())))
    try:
        return _fwd(sh)
    except Exception:
        print(f"[S&P 이익 전망] 시트 {list(x)} 모양:\n" + sh.iloc[:90, :8].to_string())
        raise


def _fwd(sh):
    # 'ESTIMATES' 줄 아래: 첫 칸 = 분기 말 날짜, 그다음 숫자 칸 중 첫 번째 = 영업이익 전망(주당)
    start = next(i for i in range(len(sh)) if str(sh.iat[i, 0]).strip().upper().startswith("ESTIMATES"))
    rows = []
    for i in range(start + 1, min(start + 20, len(sh))):
        d = pd.to_datetime(str(sh.iat[i, 0]).split(" ")[0], errors="coerce")
        if pd.isna(d):
            if rows:
                break
            continue
        nums = [pd.to_numeric(sh.iat[i, j], errors="coerce") for j in range(1, sh.shape[1])]
        nums = [n for n in nums if pd.notna(n)]
        if nums:
            rows.append((d, float(nums[-1] if len(nums) == 1 else nums[2])))   # 칸: 가격, 영업 PE, 영업 EPS …
    print("[S&P 이익 전망] 분기별 " + ", ".join(f"{d:%Y-%m} {v:.2f}" for d, v in rows))
    q = [v for d, v in sorted(rows) if d > pd.Timestamp.today()][:4]
    if len(q) < 4:
        raise RuntimeError(f"앞으로 4분기 전망이 {len(q)}개뿐")
    return pd.Series({pd.Timestamp.today().strftime("%Y-%m-%d"): sum(q)})


def yahoo(sym):
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}", headers=UA,
                     timeout=60, params={"range": "3mo", "interval": "1d"})
    r.raise_for_status()
    x = r.json()["chart"]["result"][0]
    q = x["indicators"]["quote"][0]
    idx = pd.to_datetime(x["timestamp"], unit="s", utc=True).tz_convert(
        x["meta"]["exchangeTimezoneName"]).strftime("%Y-%m-%d")
    d = pd.DataFrame({"close": q["close"], "high": q["high"], "low": q["low"]}, index=idx)
    return d[~d.index.duplicated(keep="last")].dropna(subset=["close"])


def cnn_fear_greed():
    """CNN 공포와 탐욕 지수 일별 값을 모아 공개하는 GitHub 자료(2011~).
    CNN 서버는 자동 접속을 막아서(418) 이 공개 자료를 쓴다(의장 11/27)."""
    r = requests.get("https://raw.githubusercontent.com/whit3rabbit/fear-greed-data/main/fear-greed.csv",
                     timeout=60)
    r.raise_for_status()
    d = pd.read_csv(io.StringIO(r.text))
    return d.set_index("Date")["Fear Greed"].astype(float)


# ---------------- 덧붙이기 ----------------
def mcclellan():
    """뉴욕증권거래소 맥클렐런 오실레이터(NYMO): 만든 회사 McClellan Financial이 무료로 공개하는 매일 값 파일.
    쪽(market_breadth_data)에서 엑셀·CSV 링크를 찾아 받고, 날짜 칸과 '오실레이터' 칸을 읽는다. 받을 수 있는 만큼만."""
    base = "https://www.mcoscillator.com/market_breadth_data/"
    r = requests.get(base, headers=UA, timeout=60)
    r.raise_for_status()
    links = sorted(set(re.findall(r'href="([^"]+\.(?:xls|xlsx|csv))"', r.text, re.I)))
    print("[맥클렐런] 파일 링크:", links)
    out = None
    for u in links:
        u = requests.compat.urljoin(base, u)
        b = requests.get(u, headers=UA, timeout=60)
        if not b.ok:
            print(f"[맥클렐런] {b.status_code} {u}")
            continue
        x = pd.read_csv(io.BytesIO(b.content), header=None) if u.lower().endswith(".csv") else pd.read_excel(io.BytesIO(b.content), header=None)
        print(f"[맥클렐런] {u} {x.shape}\n{x.head(8).to_string()}")
        h = next((i for i in range(min(len(x), 30)) if any("osc" in str(c).lower() for c in x.iloc[i])), None)
        if h is None:
            continue
        cols = [str(c).strip() for c in x.iloc[h]]
        j = next(k for k, c in enumerate(cols) if "osc" in c.lower() and "nasdaq" not in c.lower())
        d = x.iloc[h + 1:]
        dt = pd.to_datetime(d.iloc[:, 0], errors="coerce")
        v = pd.to_numeric(d.iloc[:, j], errors="coerce")
        sr = pd.Series(v.values, index=dt.values).dropna()
        sr = sr[sr.index.notna()]
        sr.index = pd.DatetimeIndex(sr.index).strftime("%Y-%m-%d")
        sr = sr[~sr.index.duplicated(keep="last")].sort_index()
        print(f"[맥클렐런] 칸 '{cols[j]}' {len(sr)}일 {sr.index[0] if len(sr) else ''}~{sr.index[-1] if len(sr) else ''}")
        if out is None or len(sr) > len(out):
            out = sr
    if out is None or not len(out):
        raise RuntimeError(f"오실레이터 파일을 찾지 못함 (링크 {len(links)}개)")
    return out


def add_new(df, col, s, log):
    """칸 col의 마지막 값 다음 날짜부터만 덧붙인다. 이미 있는 값은 건드리지 않는다."""
    if col not in df.columns:
        df[col] = float("nan")
    last = df[col].last_valid_index()
    new = s[s.index > last] if last is not None else s
    for d, v in new.items():
        if d not in df.index:
            df.loc[d] = float("nan")
        df.at[d, col] = v
    log.append(f"{col}: 마지막 {last} → 새 {len(new)}일" + (f" (끝 {new.index[-1]} = {new.iloc[-1]:.2f})" if len(new) else ""))


def fill_backup(df, col, main, backup, log):
    """원래 출처(main)가 아직 올리지 않은 최근 날을 그날 값이 있는 출처(backup)로 임시로 채운다(12/2 의장 "자료로서 의미가 없음").
    임시로 채운 날은 '{col}_임시' 칸에 1로 표시하고, 다음 수집 때 원래 출처에 그날 값이 생기면 원래 값으로 바꾼다."""
    flag = col + "_임시"
    if flag not in df.columns:
        df[flag] = float("nan")
    fixed = 0
    if main is not None:
        for d in df.index[df[flag] == 1]:
            if d in main.index:
                df.at[d, col], df.at[d, flag] = main[d], float("nan")
                fixed += 1
    last = df[col].last_valid_index()
    new = backup[backup.index > last] if last is not None else backup.iloc[0:0]
    for d, v in new.items():
        if d not in df.index:
            df.loc[d] = float("nan")
        df.at[d, col], df.at[d, flag] = v, 1.0
    log.append(f"{col}: 임시 → 원래 값 {fixed}일, 임시로 채움 {len(new)}일"
               + (f" (끝 {new.index[-1]} = {new.iloc[-1]:.2f})" if len(new) else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="받기만 하고 드라이브에 쓰지 않음")
    ap.add_argument("--fill-pe", action="store_true", help="SP_FWD_PE 빈 주만 다시 받아 채움(다른 자료는 받지 않음)")
    a = ap.parse_args()

    out = drive("get", path=DB)
    if not out.get("found"):
        raise SystemExit(f"없음: {DB}")
    df = pd.read_csv(io.BytesIO(base64.b64decode(out["data"])), compression="gzip", index_col=0)
    df.index = df.index.astype(str)
    name, before = df.index.name, len(df)
    print(f"[읽기] 시장지표 {df.shape}, 마지막 날짜 {df.index[-1]}")

    log, fail = [], []
    if a.fill_pe:
        f = factset_fill(df["SP_FWD_PE"].dropna().index)
        for d, val in f.items():
            if d not in df.index:
                df.loc[d] = float("nan")
            if pd.isna(df.at[d, "SP_FWD_PE"]):
                df.at[d, "SP_FWD_PE"] = val
        df = df.sort_index()
        df.index.name = name
        print(f"[채움] SP_FWD_PE {len(f)}주, 지금 값 있는 주 {df['SP_FWD_PE'].notna().sum()}")
        if not a.dry:
            buf = io.BytesIO()
            with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
                g.write(df.to_csv().encode("utf-8"))
            drive("put", path=DB, data=base64.b64encode(buf.getvalue()).decode(), mime="application/x-gzip")
            print("[끝] 드라이브에 씀")
        return
    start = (pd.Timestamp.today() - pd.Timedelta(days=60)).strftime("%Y-%m-%d")
    jobs = [
        ("DGS10", lambda: fred("DGS10", start)),
        ("BAMLH0A0HYM2", lambda: fred("BAMLH0A0HYM2", start)),
        ("WTI", lambda: fred("DCOILWTICO", start if "WTI" in df.columns and df["WTI"].notna().any()
                             else (pd.Timestamp.today() - pd.DateOffset(years=10)).strftime("%Y-%m-%d"))),
        ("VIX", cboe_vix),
        ("OVX", lambda: cboe_vix("OVX")),   # 원유 변동성 지수(의장 11/27 20:54, MI07)
        ("VIX3M", lambda: cboe_vix("VIX3M")),   # MI10 VIX÷VIX3M (11/30: 수집에서 빠져 11/23에 멈춰 있었음)
        ("IORB", lambda: fred("IORB", start)),   # MI05 10년 금리 − 기준금리(11/30: 수집에서 빠져 있었음)
        ("공포탐욕", cnn_fear_greed),
        ("DGS2", lambda: fred("DGS2", start if "DGS2" in df.columns and df["DGS2"].notna().any()
                              else (pd.Timestamp.today() - pd.DateOffset(years=10)).strftime("%Y-%m-%d"))),
        # SP_FWD_EPS(sp_fwd_eps): S&P 다우존스 사이트가 자동 접속을 막음(403, 11/30) → 의장 결정 전까지 받지 않음
        ("SP_FWD_PE", lambda: factset_pe(df["SP_FWD_PE"].last_valid_index() if "SP_FWD_PE" in df.columns else None)),
        ("CPCE", lambda: cboe_cpce(df["CPCE"].last_valid_index() if "CPCE" in df.columns else None)),
        ("NYMO", mcclellan),   # 뉴욕증권거래소 맥클렐런 오실레이터(McClellan Financial 무료 공개 파일)
    ]
    got = {}
    for col, f in jobs:
        try:
            got[col] = f()
            add_new(df, col, got[col], log)
        except Exception as e:
            fail.append(f"{col}: {e}")
    # 07:49(뉴욕 전날 17:49)에는 Cboe VIX 파일과 FRED 10년 금리에 전날 값이 아직 없음(12/2 점검: VIX·10년 금리가 11/30에 멈춤)
    # → 야후 ^VIX(Cboe와 같은 값), ^TNX(Cboe 10년 금리 지수)로 임시로 채우고, 원래 출처에 생기면 바꿈
    for col, sym in (("VIX", "^VIX"), ("DGS10", "^TNX")):
        try:
            fill_backup(df, col, got.get(col), yahoo(sym)["close"].dropna().round(2), log)
        except Exception as e:
            fail.append(f"{col} 임시({sym}): {e}")
    try:   # CFTC: 두 칸을 한 번에
        lo, sh = cftc_am(df["CFTC_AM_LONG"].last_valid_index() if "CFTC_AM_LONG" in df.columns else None)
        add_new(df, "CFTC_AM_LONG", lo, log)
        add_new(df, "CFTC_AM_SHORT", sh, log)
    except Exception as e:
        fail.append(f"CFTC: {e}")
    # AAII(aaii): 사이트가 자동 접속을 막음(403, 11/30) → 의장 결정 전까지 받지 않음
    # 하이일드 칸은 BAMLH0A0HYM2와 같은 값(예전부터 두 칸) → 같이 채운다
    if "하이일드" in df.columns and "BAMLH0A0HYM2" in df.columns:
        add_new(df, "하이일드", df["BAMLH0A0HYM2"].dropna(), log)
    for sym, cols in (("^MOVE", {"close": "MOVE"}),
                      ("^GSPC", {"close": "SPX", "high": "SPX_HIGH", "low": "SPX_LOW"}),
                      ("^NDX", {"close": "NDX"}),
                      ("^RUT", {"close": "RUT"})):
        try:
            d = yahoo(sym)
            for k, col in cols.items():
                add_new(df, col, d[k].dropna(), log)
        except Exception as e:
            fail.append(f"{sym}: {e}")

    df = df.sort_index()
    df.index.name = name
    print("[덧붙임]\n  " + "\n  ".join(log))
    if fail:
        print("[못 받음]\n  " + "\n  ".join(fail))
    print(f"[줄] {before} → {len(df)}")
    if a.dry:
        print("[끝] 시험 실행: 드라이브에 쓰지 않음")
        return
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(df.to_csv().encode("utf-8"))
    drive("put", path=DB, data=base64.b64encode(buf.getvalue()).decode(), mime="application/x-gzip")
    print("[끝] 드라이브에 씀")
    if fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
