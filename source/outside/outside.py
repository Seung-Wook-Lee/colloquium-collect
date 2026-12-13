"""한투 밖 자료 10년치를 한 번에 받기 → 6칸 parquet (번호·기업이름·티커·날짜·항목·값).

- 기간: 2016-01-01 ~ 오늘. 한 번 받아 드라이브 '콜로키움 수집데이터/1_data'에 쌓는 용도(매일·매주·분기 수집은 나중에 따로 짬).
- 종목별 자료는 유니버스 50개 중 해당 종목만: DART(한국 개별주 10개), SEC(미국 개별주 25개). 야후 자료는 이 코드에서 받지 않음.
- 출처마다 따로 받음. 한 출처가 실패해도 멈추지 않고, 무엇이 실패했는지 실행 기록과 요약에 남김. 다시 시도 없음.
- 파일(이름은 임시, 대표님 허락 대상):
    시장지표_YYYY.parquet / 시장지표_YYYY-MM.parquet / 시장지표_daily_YYYYMMDD.parquet  (번호 '시장')
    기업자료_YYYY.parquet / 기업자료_YYYY-MM.parquet / 기업자료_daily_YYYYMMDD.parquet  (유니버스 번호, DART·SEC 재무)
  끝난 해는 연도 파일, 올해 끝난 달은 월 파일, 이번 달은 하루 파일. 파일마다 10MB를 넘으면 멈춤.
- 재무(DART·SEC): 날짜 = 분기말, 항목 = 매출·영업이익 등. 같은 분기의 처음 공시일은 항목 '공시일'(값 = YYYYMMDD 숫자)로 함께 남김.
필요한 시크릿: FRED_KEY(없으면 FRED 공개 CSV), DART_KEY(없으면 DART 건너뜀)
"""
import argparse
import io
import json
import os
import re
import time
import zipfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

START = "2016-01-01"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
LIMIT = 10 * 1024 * 1024
UA = {"User-Agent": "Mozilla/5.0"}
TODAY = pd.Timestamp.now(tz="Asia/Seoul").normalize().tz_localize(None)

# 유니버스 50개 중 이 코드가 쓰는 종목 (번호, 기업이름, 티커, 구분) — 유니버스50.parquet과 같은 번호·이름
US = [
    ("U0-1", "SPDR Portfolio S&P 500 ETF", "SPYM", "ETF"), ("U0-2", "Invesco NASDAQ 100 ETF", "QQQM", "ETF"),
    ("U1-1", "Invesco PHLX Semiconductor ETF", "SOXQ", "ETF"), ("U1-3", "Roundhill Memory ETF", "DRAM", "ETF"),
    ("U1-4", "NVIDIA", "NVDA", "개별주"), ("U1-6", "Broadcom", "AVGO", "개별주"),
    ("U1-7", "Marvell Technology", "MRVL", "개별주"), ("U1-10", "Micron Technology", "MU", "개별주"),
    ("U1-13", "Taiwan Semiconductor (ADR)", "TSM", "개별주"), ("U2-4", "Alphabet", "GOOGL", "개별주"),
    ("U2-5", "Microsoft", "MSFT", "개별주"), ("U2-6", "Meta Platforms", "META", "개별주"),
    ("U2-7", "Apple", "AAPL", "개별주"), ("U2-8", "Amazon", "AMZN", "개별주"),
    ("U2-9", "Tesla", "TSLA", "개별주"), ("U2-12", "Palantir Technologies", "PLTR", "개별주"),
    ("U2-19", "Space Exploration Technologies", "SPCX", "개별주"), ("U2-20", "Anthropic, PBC", "ANT", "개별주"),
    ("U2-21", "Snowflake Inc.", "SNOW", "개별주"), ("U4-3", "JPMorgan Chase", "JPM", "개별주"),
    ("U4-9", "BlackRock", "BLK", "개별주"), ("U4-13", "Mastercard", "MA", "개별주"),
    ("U4-17", "Chubb Limited", "CB", "개별주"), ("U5-3", "Johnson & Johnson", "JNJ", "개별주"),
    ("U5-4", "Eli Lilly", "LLY", "개별주"), ("U6-5", "Coca-Cola", "KO", "개별주"),
    ("U6-10", "Walmart", "WMT", "개별주"), ("U7-8", "Hilton Worldwide Holdings", "HLT", "개별주"),
    ("U7-9", "Carnival", "CCL", "개별주"),
]
KR = [  # 한국 개별주 10개 (ETF는 재무 공시가 없어 뺌)
    ("K1-9", "삼성전자", "005930"), ("K1-10", "SK하이닉스", "000660"), ("K1-11", "삼성전기", "009150"),
    ("K2-8", "효성중공업", "298040"), ("K3-8", "삼성SDI", "006400"), ("K4-4", "KB금융", "105560"),
    ("K4-6", "우리금융지주", "316140"), ("K5-5", "에이피알", "278470"), ("K5-7", "삼양식품", "003230"),
    ("K5-8", "KT&G", "033780"),
]

PARTS = {"시장지표": [], "기업자료": []}
REPORT = []   # (출처, 무엇, 줄 수, 처음 날짜, 끝 날짜, 메모)


def add(kind, no, name, tick, s, item, src, what=None):
    """s: 날짜(YYYY-MM-DD 글자) → 값. 2016-01-01 이후만, 숫자 아닌 값은 버림."""
    s = pd.to_numeric(pd.Series(s, dtype="object"), errors="coerce").dropna()
    s.index = [str(i)[:10] for i in s.index]
    s = s[(s.index >= START) & (s.index <= TODAY.strftime("%Y-%m-%d"))]
    s = s[~s.index.duplicated(keep="last")]
    if len(s):
        PARTS[kind].append(pd.DataFrame({"번호": no, "기업이름": name, "티커": tick, "날짜": list(s.index),
                                         "항목": item, "값": s.values.astype("float64")}))
    REPORT.append((src, what or f"{tick} {item}", len(s), min(s.index) if len(s) else "-", max(s.index) if len(s) else "-", ""))
    return len(s)


def fail(src, what, e):
    msg = f"{type(e).__name__}: {str(e)[:200]}"
    REPORT.append((src, what, 0, "-", "-", "못 받음 " + msg))
    print(f"[못 받음] {src} {what}: {msg}")


def run(src, what, f):
    t = time.time()
    try:
        f()
    except Exception as e:  # noqa: BLE001  출처 하나가 실패해도 다음 출처로
        fail(src, what, e)
    print(f"[{src}] {what} {time.time() - t:.0f}초")


# ---------------- FRED ----------------
FRED = [("DGS2", "미국채 2년 금리"), ("DGS10", "미국채 10년 금리"), ("IORB", "지급준비금 이자율"),
        ("BAMLH0A0HYM2", "하이일드 스프레드"), ("DCOILWTICO", "WTI 유가")]


def fred():
    key = os.environ.get("FRED_KEY", "").strip()
    for sid, name in FRED:
        try:
            if key:
                r = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=60, params={
                    "series_id": sid, "api_key": key, "file_type": "json", "observation_start": START})
                r.raise_for_status()
                s = pd.Series({o["date"]: o["value"] for o in r.json()["observations"]})
            else:   # 키가 없으면 FRED 공개 CSV
                r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", headers=UA, timeout=60,
                                 params={"id": sid, "cosd": START})
                r.raise_for_status()
                d = pd.read_csv(io.StringIO(r.text))
                s = pd.Series(d.iloc[:, 1].values, index=d.iloc[:, 0].astype(str))
            add("시장지표", "시장", name, sid, s, "값", "FRED")
        except Exception as e:  # noqa: BLE001
            fail("FRED", sid, e)


# ---------------- Cboe ----------------
def cboe():
    for sym, name in (("VIX", "VIX 변동성 지수"), ("VIX3M", "VIX 3개월 변동성 지수"), ("OVX", "원유 변동성 지수")):
        try:
            r = requests.get(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv",
                             headers=UA, timeout=60)
            r.raise_for_status()
            d = pd.read_csv(io.StringIO(r.text))
            d.columns = [str(c).strip().upper() for c in d.columns]
            d.index = pd.to_datetime(d["DATE"]).dt.strftime("%Y-%m-%d")
            cols = [(c, it) for c, it in (("OPEN", "시가"), ("HIGH", "고가"), ("LOW", "저가"), ("CLOSE", "종가")) if c in d]
            for c, it in cols or [(d.columns[-1], "종가")]:   # OVX 파일은 DATE·OVX 두 칸
                add("시장지표", "시장", name, sym, d[c], it, "Cboe")
        except Exception as e:  # noqa: BLE001
            fail("Cboe", sym, e)


def cpce():
    """주식 풋콜 비율: Cboe 날짜별 시장 통계(평일마다 1번 조회, 8개씩 동시에)."""
    def one(d):
        try:
            r = requests.get(f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{d:%Y-%m-%d}_daily_options",
                             headers=UA, timeout=30)
            if r.status_code != 200:
                return d, None, r.status_code
            for x in r.json().get("ratios", []):
                if "EQUITY" in str(x.get("name", "")).upper():
                    return d, float(x["value"]), 200
            return d, None, "칸 없음"
        except Exception as e:  # noqa: BLE001
            return d, None, type(e).__name__
    days = pd.bdate_range(START, TODAY)
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, days))
    got = {f"{d:%Y-%m-%d}": v for d, v, _ in res if v is not None}
    miss = pd.Series([str(c) for _, v, c in res if v is None]).value_counts().to_dict()
    n = add("시장지표", "시장", "주식 풋콜 비율", "CPCE", pd.Series(got, dtype="float64"), "값", "Cboe")
    REPORT[-1] = REPORT[-1][:5] + (f"평일 {len(days)}일 조회, 못 받은 날 {miss}",)
    print(f"[Cboe] CPCE 평일 {len(days)}일 중 {n}일, 못 받은 날 {miss}")



# ---------------- CNN 공포와 탐욕 ----------------
def cnn():
    """CNN 공식 자료 주소(브라우저처럼 접속). 막히면(418 등) 못 받음으로 남김 — 다른 사이트 사본은 쓰지 않음."""
    h = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
         "Referer": "https://edition.cnn.com/", "Accept": "application/json"}
    r = requests.get(f"https://production.dataviz.cnn.io/index/fearandgreed/graphdata/{START}", headers=h, timeout=60)
    r.raise_for_status()
    pts = r.json()["fear_and_greed_historical"]["data"]
    s = {pd.Timestamp(int(x["x"]), unit="ms").strftime("%Y-%m-%d"): x["y"] for x in pts}
    add("시장지표", "시장", "CNN 공포와 탐욕 지수", "CNN_FG", s, "값", "CNN")


# ---------------- CFTC ----------------
def cftc():
    """CFTC 금융 선물 거래자 보고서(선물만): E-mini S&P 500(13874A) 자산운용사 매수·매도 계약 수, 날짜 = 보고 기준일(화)."""
    r = requests.get("https://publicreporting.cftc.gov/resource/gpe5-46if.json", headers=UA, timeout=120, params={
        "$where": f"cftc_contract_market_code='13874A' AND report_date_as_yyyy_mm_dd >= '{START}'",
        "$select": "report_date_as_yyyy_mm_dd,asset_mgr_positions_long,asset_mgr_positions_short",
        "$order": "report_date_as_yyyy_mm_dd", "$limit": 5000})
    r.raise_for_status()
    d = pd.DataFrame(r.json())
    d.index = pd.to_datetime(d["report_date_as_yyyy_mm_dd"]).dt.strftime("%Y-%m-%d")
    add("시장지표", "시장", "CFTC E-mini S&P500 자산운용사", "13874A", d["asset_mgr_positions_long"], "매수 계약", "CFTC")
    add("시장지표", "시장", "CFTC E-mini S&P500 자산운용사", "13874A", d["asset_mgr_positions_short"], "매도 계약", "CFTC")


# ---------------- AAII ----------------
def aaii():
    """AAII 투자심리 조사 전체 이력(엑셀): 강세 %, 약세 % (주 1번, 날짜 = 조사 발표일)."""
    r = requests.get("https://www.aaii.com/files/surveys/sentiment.xls", headers=UA, timeout=60)
    r.raise_for_status()
    x = pd.read_excel(io.BytesIO(r.content), header=None)
    h = next(i for i in range(min(len(x), 20)) if any(str(c).strip().lower() == "bullish" for c in x.iloc[i]))
    d = x.iloc[h + 1:].copy()
    d.columns = [str(c).strip().lower() for c in x.iloc[h]]
    dt = pd.to_datetime(d.iloc[:, 0], errors="coerce")
    d = d[dt.notna()]
    d.index = dt[dt.notna()].dt.strftime("%Y-%m-%d")
    bull, bear = pd.to_numeric(d["bullish"], errors="coerce"), pd.to_numeric(d["bearish"], errors="coerce")
    if bull.max() <= 1.5:   # 0.35 같은 비율이면 %로
        bull, bear = bull * 100, bear * 100
    add("시장지표", "시장", "AAII 투자심리 조사", "AAII", bull, "강세 %", "AAII")
    add("시장지표", "시장", "AAII 투자심리 조사", "AAII", bear, "약세 %", "AAII")


# ---------------- 팩트셋 ----------------
FS_URL = ("https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/"
          "EarningsInsight_{}.pdf")
FS_PE = re.compile(r"forward\s+12-month\s+P/E\s+ratio\s+(?:for\s+the\s+S&P\s+500\s+)?is\s+(\d{1,2}\.\d)", re.I)


def factset():
    """팩트셋 Earnings Insight 주간 보고서(보통 금요일)의 S&P500 앞으로 12개월 PER. 금요일마다, 없으면 목·수·월요일 판, 뒤에 A 붙은 판."""
    from pypdf import PdfReader
    odd = []

    def week(fri):
        for d in (fri, fri - pd.Timedelta(days=1), fri - pd.Timedelta(days=2), fri + pd.Timedelta(days=3)):
            for suf in ("", "A"):
                try:
                    g = requests.get(FS_URL.format(f"{d:%m%d%y}{suf}"), headers={"User-Agent": "colloquium-collect"}, timeout=60)
                except Exception as e:  # noqa: BLE001
                    odd.append(type(e).__name__)
                    continue
                if g.status_code != 200:
                    if g.status_code != 404:
                        odd.append(g.status_code)
                    continue
                if g.content[:4] == b"%PDF":
                    txt = " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(g.content)).pages[:3])
                    m = FS_PE.search(txt)
                    if m:
                        return d.strftime("%Y-%m-%d"), float(m.group(1))
        return None
    fris = list(pd.date_range(START, TODAY, freq="W-FRI"))
    with ThreadPoolExecutor(4) as ex:
        got = [x for x in ex.map(week, fris) if x]
    add("시장지표", "시장", "S&P500 앞으로 12개월 PER(팩트셋)", "SP_FWD_PE", dict(got), "값", "팩트셋")
    REPORT[-1] = REPORT[-1][:5] + (f"금요일 {len(fris)}주 중 {len(got)}주, 404 아닌 실패 {pd.Series(odd).astype(str).value_counts().to_dict()}",)


# ---------------- S&P DJI ----------------
def spdji():
    """S&P 다우존스 지수 S&P 500 이익 전망 엑셀: 오늘 기준 분기별 영업이익 전망(주당). 날짜 = 분기말. (과거 전망 이력은 없음)"""
    r = requests.get("https://www.spglobal.com/spdji/en/documents/additional-material/sp-500-eps-est.xlsx",
                     headers=UA, timeout=60)
    r.raise_for_status()
    x = pd.read_excel(io.BytesIO(r.content), sheet_name=None, header=None)
    sh = next((v for k, v in x.items() if "ESTIMATE" in k.upper()), next(iter(x.values())))
    # 옛 코드(12/8까지)와 같은 읽기: 'ESTIMATES' 줄 아래 첫 칸 = 분기말, 숫자 칸 = 가격, 영업 PE, 영업 EPS …
    start = next(i for i in range(len(sh)) if str(sh.iat[i, 0]).strip().upper().startswith("ESTIMATES"))
    out = {}
    for i in range(start + 1, min(start + 20, len(sh))):
        d = pd.to_datetime(str(sh.iat[i, 0]).split(" ")[0], errors="coerce")
        if pd.isna(d):
            if out:
                break
            continue
        nums = [pd.to_numeric(sh.iat[i, j], errors="coerce") for j in range(1, sh.shape[1])]
        nums = [n for n in nums if pd.notna(n)]
        if nums:
            out[d.strftime("%Y-%m-%d")] = float(nums[-1] if len(nums) == 1 else nums[2])
    add("시장지표", "시장", "S&P500 분기 영업이익 전망(주당, S&P DJI)", "SP_OP_EPS_EST", out, "값", "S&P DJI")


# ---------------- DART (한국 재무) ----------------
DART = "https://opendart.fss.or.kr/api"
# 옛 코드(source/quarterly/dart.py, 12/8까지)와 같은 계정. IS = 손익(분기 보고서 당기 금액이 3개월치), CF = 현금흐름(누적), BS = 재무상태(분기말 잔액)
ACC = {"매출": ("IS", ["ifrs-full_Revenue"], ["매출액", "영업수익", "수익(매출액)", "매출"]),
       "매출총이익": ("IS", ["ifrs-full_GrossProfit"], ["매출총이익", "매출총이익(손실)"]),
       "영업이익": ("IS", ["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)"]),
       "세전이익": ("IS", ["ifrs-full_ProfitLossBeforeTax"], ["법인세비용차감전순이익", "법인세비용차감전순이익(손실)"]),
       "순이익": ("IS", ["ifrs-full_ProfitLossAttributableToOwnersOfParent", "ifrs-full_ProfitLoss"],
                ["지배기업의소유주에게귀속되는당기순이익", "지배기업소유주지분", "당기순이익", "당기순이익(손실)", "분기순이익", "반기순이익"]),
       "희석EPS": ("IS", ["ifrs-full_DilutedEarningsLossPerShare", "ifrs-full_BasicAndDilutedEarningsLossPerShare",
                        "ifrs-full_DilutedEarningsLossPerShareFromContinuingOperations",
                        "ifrs-full_BasicEarningsLossPerShare", "ifrs-full_BasicEarningsLossPerShareFromContinuingOperations"],
                 ["희석주당이익", "희석주당이익(손실)", "희석주당순이익", "희석주당순이익(손실)",
                  "기본및희석주당이익", "기본및희석주당이익(손실)", "기본및희석주당순이익", "기본및희석주당순이익(손실)"]),
       "영업현금흐름": ("CF", ["ifrs-full_CashFlowsFromUsedInOperatingActivities"], ["영업활동현금흐름", "영업활동으로인한현금흐름"]),
       "설비투자": ("CF", ["ifrs-full_PurchaseOfPropertyPlantAndEquipment"], ["유형자산의취득"]),
       "감가상각": ("CF", ["ifrs-full_AdjustmentsForDepreciationExpense", "ifrs-full_AdjustmentsForDepreciationAndAmortisationExpense",
                       "ifrs-full_DepreciationExpense"], ["감가상각비", "감가상각비용", "유형자산감가상각비"]),
       "자본": ("BS", ["ifrs-full_EquityAttributableToOwnersOfParent", "ifrs-full_Equity"],
               ["지배기업의소유주에게귀속되는자본", "지배기업소유주지분", "자본총계"]),
       "자산": ("BS", ["ifrs-full_Assets"], ["자산총계"]),
       "부채": ("BS", ["ifrs-full_Liabilities"], ["부채총계"]),
       "현금": ("BS", ["ifrs-full_CashAndCashEquivalents"], ["현금및현금성자산"]),
       "유동자산": ("BS", ["ifrs-full_CurrentAssets"], ["유동자산"]),
       "유동부채": ("BS", ["ifrs-full_CurrentLiabilities"], ["유동부채"]),
       "단기부채": ("BS", ["ifrs-full_ShortTermBorrowings"], ["단기차입금"]),
       "장기부채": ("BS", ["ifrs-full_LongTermBorrowings"], ["장기차입금"])}
PREV = {"반기": "11013", "3분기": "11012", "사업": "11014"}   # 누적에서 뺄 앞 보고서
RC = {"1분기": ("11013", "03-31"), "반기": ("11012", "06-30"), "3분기": ("11014", "09-30"), "사업": ("11011", "12-31")}
DART_ERR = []


def dart_get(api, p):
    time.sleep(0.25)
    try:
        j = requests.get(f"{DART}/{api}", params={"crtfc_key": os.environ["DART_KEY"], **p}, timeout=30).json()
    except Exception as e:  # noqa: BLE001
        DART_ERR.append(f"{api} {type(e).__name__}")
        return []
    if j.get("status") == "000":
        return j.get("list") or []
    if j.get("status") != "013":   # 013 = 자료 없음
        DART_ERR.append(f"{api} {j.get('status')} {j.get('message')}")
    return []


def _amt(v):
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _pick(rows, k):
    sj, ids, names = ACC[k]
    rows = [x for x in rows if x.get("sj_div") in {"IS": ("IS", "CIS"), "CF": ("CF",), "BS": ("BS",)}[sj]]
    for i in ids:
        for x in rows:
            if x.get("account_id") == i:
                return x
    for nm in names:
        for x in rows:
            if x.get("account_nm", "").replace(" ", "") == nm.replace(" ", ""):
                return x
    return None


def dart_one(cc, no, name, code):
    """한 회사: 2016년 뒤 정기보고서(정정 빼고) → 분기별 항목 + 공시일."""
    cache = {}

    def rows(year, rc):
        if (year, rc) not in cache:
            cache[(year, rc)] = []
            for fs in ("CFS", "OFS"):   # 연결 우선, 없으면 별도
                r = dart_get("fnlttSinglAcntAll.json", {"corp_code": cc, "bsns_year": str(year), "reprt_code": rc, "fs_div": fs})
                if r:
                    cache[(year, rc)] = r
                    break
        return cache[(year, rc)]
    reps = []
    for page in (1, 2):
        L = dart_get("list.json", {"corp_code": cc, "bgn_de": "20160101", "pblntf_ty": "A", "page_no": page, "page_count": 100})
        reps += L
        if len(L) < 100:
            break
    recs = []
    for x in reps:
        nm = x.get("report_nm", "")
        m = re.search(r"\((\d{4})\.(\d{2})\)", nm)
        if not m or not re.search(r"(사업|반기|분기)보고서", nm) or "기재정정" in nm or "첨부" in nm:
            continue
        year, mo = int(m.group(1)), int(m.group(2))
        kind = "사업" if "사업보고서" in nm else "반기" if "반기" in nm else ("1분기" if mo == 3 else "3분기")
        rc, qe = RC[kind]
        cur = rows(year, rc)
        if not cur:
            continue
        prev = rows(year, PREV[kind]) if kind in PREV else []
        qend = f"{year}-{qe}"
        d = x.get("rcept_dt", "")
        recs.append((qend, "공시일", float(d)))
        for k, (sj, _, _) in ACC.items():
            a = _pick(cur, k)
            v = _amt(a.get("thstrm_amount")) if a else None
            if v is not None and sj == "IS" and kind == "사업":    # 4분기 = 연간 − 3분기 누적
                b = _pick(prev, k)
                c = _amt(b.get("thstrm_add_amount")) if b else None
                v = v - c if c is not None else None
            elif v is not None and sj == "CF" and kind in PREV:    # 누적 − 앞 보고서 누적
                b = _pick(prev, k)
                c = _amt(b.get("thstrm_amount")) if b else None
                v = v - c if c is not None else None
            if v is not None:
                recs.append((qend, k, abs(v) if k in ("설비투자", "감가상각") else v))
    df = pd.DataFrame(recs, columns=["날짜", "항목", "값"]).drop_duplicates(["날짜", "항목"], keep="first")
    for item, g in df.groupby("항목"):
        add("기업자료", no, name, code, pd.Series(g["값"].values, index=g["날짜"].values), item, "DART", f"{code} {item}")
    return len(df)


def dart():
    if not os.environ.get("DART_KEY", "").strip():
        raise RuntimeError("DART_KEY 없음")
    r = requests.get(f"{DART}/corpCode.xml", params={"crtfc_key": os.environ["DART_KEY"]}, timeout=120)
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(r.content)).read("CORPCODE.xml"))
    cc = {(e.findtext("stock_code") or "").strip(): e.findtext("corp_code") for e in root.iter("list")}
    for no, name, code in KR:
        try:
            if code not in cc:
                raise RuntimeError("DART 회사 코드 없음")
            n = dart_one(cc[code], no, name, code)
            print(f"[DART] {name} {code}: {n}줄")
        except Exception as e:  # noqa: BLE001
            fail("DART", code, e)
    if DART_ERR:
        print(f"[DART] 조회 오류 {len(DART_ERR)}번: {pd.Series(DART_ERR).value_counts().head(5).to_dict()}")


# ---------------- SEC EDGAR (미국 재무) ----------------
SEC_UA = {"User-Agent": "colloquium-research research-bot"}
FLOW = {   # 옛 코드(source/stock/sec_fund.py)와 같은 항목·태그(앞쪽 우선)
    "매출": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenuesNetOfInterestExpense", "SalesRevenueGoodsNet"],
    "매출총이익": ["GrossProfit"],
    "영업이익": ["OperatingIncomeLoss"],
    "세전이익": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
             "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "순이익": ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
    "이자비용": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
    "감가상각": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet", "Depreciation"],
    "영업현금흐름": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "설비투자": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "희석EPS": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"],
}
STOCK = {
    "자산": ["Assets"], "유동자산": ["AssetsCurrent"], "유동부채": ["LiabilitiesCurrent"], "부채": ["Liabilities"],
    "자본": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "이익잉여금": ["RetainedEarningsAccumulatedDeficit"], "장기부채": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "단기부채": ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings", "CommercialPaper"],
    "현금": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "주식수": ["dei:EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"],
}
FORMS = ("10-K", "10-Q", "10-K/A", "10-Q/A", "20-F", "40-F", "6-K")


def sec_get(url):
    time.sleep(0.2)   # SEC 초당 10번 제한 안
    r = requests.get(url, headers=SEC_UA, timeout=60)
    r.raise_for_status()
    return r.json()


def _facts(F, tag):
    ns, t = tag.split(":") if ":" in tag else ("us-gaap", tag)
    node = F.get("facts", {}).get(ns, {}).get(t)
    if not node:
        return None
    pref = ["USD", "USD/shares", "shares"]
    for u in pref + [u for u in node["units"] if u.endswith("/shares") and u not in pref]:
        if u in node["units"]:
            x = pd.DataFrame(node["units"][u])
            x = x[x["form"].isin(FORMS)] if "form" in x else x
            if len(x):
                return x
    return None


def _quarters(x):
    """흐름 항목 → 분기 값(처음 공시값). 3달 값, 없으면 누적값(3·6·9·12달, 같은 시작일) 차이."""
    x = x.copy()
    x["start"] = pd.to_datetime(x["start"]); x["end"] = pd.to_datetime(x["end"]); x["filed"] = pd.to_datetime(x["filed"])
    x["days"] = (x["end"] - x["start"]).dt.days
    x = x.sort_values("filed").drop_duplicates(["start", "end"], keep="first")
    q = x[x["days"].between(80, 115)][["end", "filed", "val"]].drop_duplicates("end", keep="first")
    lad = x[x["days"].between(80, 115) | x["days"].between(165, 200) | x["days"].between(245, 290) | x["days"].between(350, 380)]
    more = []
    for _, g in lad.groupby("start"):
        g = g.sort_values("end")
        for i in range(1, len(g)):
            a, b = g.iloc[i - 1], g.iloc[i]
            if 80 <= (b["end"] - a["end"]).days <= 115:
                more.append(dict(end=b["end"], filed=max(a["filed"], b["filed"]), val=b["val"] - a["val"]))
    if more:
        A = pd.DataFrame(more)
        A = A[~A["end"].apply(lambda e: (abs((q["end"] - e).dt.days) <= 7).any())]
        q = pd.concat([q, A], ignore_index=True)
    return q.sort_values("end").drop_duplicates("end", keep="first")


def _stock(x):
    x = x.copy()
    x["end"] = pd.to_datetime(x["end"]); x["filed"] = pd.to_datetime(x["filed"])
    return x.sort_values("filed").drop_duplicates("end", keep="first")[["end", "filed", "val"]]


def sec():
    cik = {v["ticker"].upper(): int(v["cik_str"]) for v in sec_get("https://www.sec.gov/files/company_tickers.json").values()}
    for no, name, tick, kind in US:
        if kind != "개별주":
            continue
        try:
            if tick not in cik:
                raise RuntimeError("SEC 회사 번호(CIK) 없음")
            F = sec_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik[tick]:010d}.json")
            filed, n = {}, 0
            for item, tags, fn in [(k, v, _quarters) for k, v in FLOW.items()] + [(k, v, _stock) for k, v in STOCK.items()]:
                parts = []
                for tag in tags:   # 태그를 바꾼 회사는 이어 붙임(앞 태그 우선)
                    x = _facts(F, tag)
                    if x is None or not {"end", "val", "filed"} <= set(x.columns) or (fn is _quarters and "start" not in x):
                        continue
                    y = fn(x)
                    if len(y):
                        parts.append(y)
                if not parts:
                    continue
                y = pd.concat(parts).drop_duplicates("end", keep="first").sort_values("end")
                y["날짜"] = y["end"].dt.strftime("%Y-%m-%d")
                for d, f in zip(y["날짜"], y["filed"]):
                    filed[d] = min(filed.get(d, f), f)
                n += add("기업자료", no, name, tick, pd.Series(y["val"].values, index=y["날짜"].values), item, "SEC", f"{tick} {item}")
            add("기업자료", no, name, tick, pd.Series({d: float(f.strftime("%Y%m%d")) for d, f in filed.items()}), "공시일", "SEC", f"{tick} 공시일")
            print(f"[SEC] {tick}: {n}줄")
        except Exception as e:  # noqa: BLE001
            fail("SEC", tick, e)


# ---------------- 파일로 나누기 ----------------
def split_write(folder):
    """끝난 해 = YYYY, 올해 끝난 달 = YYYY-MM, 이번 달 = daily_YYYYMMDD. 파일마다 10MB를 넘으면 멈춤."""
    y, ym = TODAY.strftime("%Y"), TODAY.strftime("%Y-%m")
    fname = lambda d: d[:4] if d[:4] < y else (d[:7] if d[:7] < ym else "daily_" + d.replace("-", ""))  # noqa: E731
    os.makedirs(os.path.join("out", folder), exist_ok=True)
    lines = ["| 파일 | 줄 | 크기(B) |", "|---|---|---|"]
    for kind, parts in PARTS.items():
        if not parts:
            continue
        df = pd.concat(parts, ignore_index=True)[COLS].drop_duplicates(["번호", "티커", "날짜", "항목"], keep="last")
        for part, g in df.groupby(df["날짜"].map(fname)):
            g = g.sort_values(["날짜", "번호", "티커", "항목"]).reset_index(drop=True)
            buf = io.BytesIO()
            g.to_parquet(buf, index=False, compression="zstd")
            if buf.tell() >= LIMIT:
                raise SystemExit(f"[멈춤] {kind}_{part}.parquet {buf.tell():,}B — 10MB 넘음")
            name = f"{kind}_{part}.parquet"
            with open(os.path.join("out", folder, name), "wb") as f:
                f.write(buf.getvalue())
            lines.append(f"| {name} | {len(g):,} | {buf.tell():,} |")
        print(f"[파일] {kind}: {len(df):,}줄, 날짜 {df['날짜'].min()} ~ {df['날짜'].max()}")
    return lines


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--folder", default="1_data")
    a.add_argument("--only", default="", help="출처만 골라 받기(쉼표): fred,cboe,cpce,cnn,cftc,aaii,factset,spdji,dart,sec")
    a = a.parse_args()
    t0 = time.time()
    jobs = [("fred", "FRED", "금리·스프레드·유가 5개", fred), ("cboe", "Cboe", "VIX·VIX3M·OVX", cboe),
            ("cpce", "Cboe", "주식 풋콜 비율 CPCE", cpce), ("cnn", "CNN", "공포와 탐욕", cnn),
            ("cftc", "CFTC", "E-mini S&P500 자산운용사", cftc), ("aaii", "AAII", "강세·약세", aaii),
            ("factset", "팩트셋", "S&P500 앞으로 12개월 PER", factset), ("spdji", "S&P DJI", "이익 전망", spdji),
            ("dart", "DART", "한국 10종목 재무", dart), ("sec", "SEC", "미국 25종목 재무", sec)]
    pick = {x.strip() for x in a.only.split(",") if x.strip()}
    for key, src, what, f in jobs:
        if not pick or key in pick:
            run(src, what, f)
    lines = split_write(a.folder)
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as f:
            f.write("## 출처별 받은 것\n\n| 출처 | 무엇 | 줄 | 처음 | 끝 | 메모 |\n|---|---|---|---|---|---|\n")
            f.writelines(f"| {' | '.join(map(str, r))} |\n" for r in REPORT)
            f.write("\n## 파일\n\n" + "\n".join(lines) + "\n")
    print("[출처별]")
    for r in REPORT:
        print("  " + " | ".join(map(str, r)))
    print(f"[끝] {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main()
