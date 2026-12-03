"""매일 가격 수집 (source/stock)

아침 8시(화~토): 밤새 미국 유니버스 종목 하루치
밤 8시(월~금):  그날 한국 유니버스 종목 하루치

- 자료는 한국투자증권(한투) 한 곳에서만 받는다. 한 번 실행 = 한투 접속 1번.
- 유니버스 = 10년치 종가 파일에 있는 종목 칸 그대로(유니버스 파일 따로 없음).
- 드라이브 '콜로키움 수집데이터/1_data/가격10년_{시가,고가,저가,종가,거래량}.csv.gz'
  뒤에 그날 하루치만 붙인다. 이미 값이 있는 칸은 건드리지 않는다. 새 파일은 만들지 않는다.

- 한국 실행 때 외국인·기관·개인 순매수(MI13, 의장 11/27 20:06)도 가격10년_국내수급에 붙인다.
- PER·EPS·PEG(의장 11/27): 같은 실행에서 같은 날짜로 가격10년_{PER,EPS,PEG}.csv.gz 에 붙인다(source/stock/valuation.py).

실행: python source/stock/collect.py --market us|kr [--dry] [--value-only]
  --dry : 한투에서 받기만 하고 드라이브에는 쓰지 않는다(시험용).
  --value-only : 가격은 건너뛰고 PER·EPS·PEG만 (종가 파일의 그 시장 마지막 날짜로).
필요한 시크릿: KIS_APP_KEY, KIS_APP_SECRET, DRIVE_URL, DRIVE_TOKEN
"""
import argparse
import base64
import gzip
import io
import json
import os
import sys
import time

import pandas as pd
import requests

import valuation as V

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "analysis"))
import daily as DAILY  # noqa: E402  (하루치 파일 쓰기·읽기, 12/3 의장: 10년치 고정 파일은 건드리지 않음)

KIS = "https://openapi.koreainvestment.com:9443"
DB_DIR = "콜로키움 수집데이터/1_data"
FIELDS = ["시가", "고가", "저가", "종가", "거래량"]
VALUES = ["PER", "EPS", "PEG"]
# 지수(의장 11/27 "코스피·코스닥·S&P500·나스닥은 매일 모아야"): 종가 파일의 '^' 칸에 같이 붙인다.
INDEX = {"kr": {"^KS11": "0001", "^KQ11": "1001"},            # 한투 국내 업종 지수 코드
         "us": {"^GSPC": ("SPX", ".SPX"), "^NDX": ("NDX", ".NDX")}}  # 한투 해외 지수 코드 (앞에서부터 시도)
is_kr = lambda t: t.endswith(".KS") or t.endswith(".KQ")

# 한투 해외 거래소 코드: NAS(나스닥) → NYS(뉴욕) → AMS(아멕스·Arca) 차례로 찾는다.


# ---------------- 드라이브 창구 ----------------
def drive(action, **kw):
    body = {"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}
    for i in range(6):
        try:
            r = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=300)
            try:
                out = r.json()
            except ValueError:  # 드라이브가 JSON 대신 오류 화면을 줌 → 앞부분만 기록
                raise RuntimeError(f"JSON 아님 (상태 {r.status_code}) {r.text[:150]!r}")
            if out.get("ok"):
                return out
            raise RuntimeError(out.get("error"))
        except Exception as e:  # 네트워크 오류는 5번 더 시도
            if i == 5:
                raise
            print(f"[드라이브] {action} 다시 시도 ({e})")
            time.sleep(5 * (i + 1))


def drive_get(path):
    out = drive("get", path=path)
    if not out.get("found"):
        raise FileNotFoundError(path)
    return base64.b64decode(out["data"])


def drive_put(path, raw, mime):
    drive("put", path=path, data=base64.b64encode(raw).decode(), mime=mime)


def load_universe():
    """유니버스 = 10년치 종가 파일에 있는 종목 칸 그대로(의장 11/27, 유니버스 파일 따로 없음).
    '^'로 시작하는 칸(지수)은 종목이 아니라서 뺀다."""
    df = pd.read_csv(io.BytesIO(drive_get(f"{DB_DIR}/가격10년_종가.csv.gz")), compression="gzip",
                     index_col=0, nrows=1)
    cols = [c for c in df.columns if not c.startswith("^")]
    print(f"[유니버스] 10년치 종가 파일 종목 {len(cols)}개")
    return cols


# ---------------- 한투 ----------------
class Kis:
    """한투 창구. 받은 응답은 바로 파일(KIS_CACHE)에 남김.
    같은 날 다시 돌면(드라이브가 느려 중간에 끊긴 경우 등) 남긴 응답을 쓰고, 없는 것만 한투에 접속함.
    → 토큰은 정말 필요할 때만 받음(접속 문자 1번)."""
    def __init__(self, use_saved=True):
        self.key = os.environ["KIS_APP_KEY"]
        self.secret = os.environ["KIS_APP_SECRET"]
        self.token = None
        self.excd = {}  # 미국 종목별로 찾은 거래소
        self.file = os.environ.get("KIS_CACHE", "")
        self.today = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d")
        self.saved = {}
        if self.file and os.path.exists(self.file):
            try:
                d = json.load(open(self.file, encoding="utf-8"))
                if d.get("날짜") == self.today:
                    self.saved = d["응답"]
            except Exception as e:  # noqa: BLE001
                print(f"[한투] 남긴 응답 파일 못 읽음 ({e})")
        if self.saved and use_saved:
            print(f"[한투] 오늘 이미 받아 둔 응답 {len(self.saved)}개 → 그대로 씀(한투 다시 접속 안 함)")
        elif not use_saved:
            self.saved = {}   # --overwrite: 새로 받음

    def login(self):
        r = requests.post(f"{KIS}/oauth2/tokenP", timeout=30, json={
            "grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret})
        r.raise_for_status()
        self.token = r.json()["access_token"]
        print("[한투] 접속 1번 (토큰 받음)")

    def keep(self, k, j):
        self.saved[k] = j
        if self.file:
            os.makedirs(os.path.dirname(self.file) or ".", exist_ok=True)
            tmp = self.file + ".tmp"
            json.dump({"날짜": self.today, "응답": self.saved}, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
            os.replace(tmp, self.file)

    def get(self, path, tr_id, params):
        k = json.dumps([path, tr_id, params], ensure_ascii=False, sort_keys=True)
        if k in self.saved:
            return self.saved[k]
        if self.token is None:
            self.login()
        h = {"authorization": f"Bearer {self.token}", "appkey": self.key,
             "appsecret": self.secret, "tr_id": tr_id, "custtype": "P"}
        for i in range(4):
            try:
                r = requests.get(f"{KIS}{path}", headers=h, params=params, timeout=30)
            except requests.exceptions.RequestException as e:   # 12/1 한투가 연결을 끊어 수집 전체가 멈춤 → 쉬었다 다시
                print(f"[한투] 연결 끊김, 다시 시도 {i + 1}/4 ({type(e).__name__})")
                time.sleep(3 * (i + 1))
                continue
            time.sleep(0.07)  # 초당 20건 제한
            if r.status_code == 200:
                j = r.json()
                if j.get("rt_cd") == "0" or "초당" not in str(j.get("msg1", "")):
                    self.keep(k, j)
                    return j
            time.sleep(1)
        return {}

    def kr_daily(self, code):
        """국내 일봉 최근 것들 → {날짜: (시가,고가,저가,종가,거래량)}"""
        today = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y%m%d")
        start = (pd.Timestamp.now(tz="Asia/Seoul") - pd.Timedelta(days=14)).strftime("%Y%m%d")
        j = self.get("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code,
            "FID_INPUT_DATE_1": start, "FID_INPUT_DATE_2": today,
            "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"})
        rows = {}
        for x in j.get("output2") or []:
            d = x.get("stck_bsop_date")
            if d and x.get("stck_clpr") not in (None, "", "0"):
                rows[d] = tuple(float(x[k]) for k in
                                ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol"))
        return rows

    def kr_index(self, code):
        """국내 지수 일봉 → {날짜: (시가,고가,저가,종가,거래량)} (FHKUP03500100)"""
        today = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y%m%d")
        start = (pd.Timestamp.now(tz="Asia/Seoul") - pd.Timedelta(days=14)).strftime("%Y%m%d")
        j = self.get("/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice", "FHKUP03500100", {
            "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": start,
            "FID_INPUT_DATE_2": today, "FID_PERIOD_DIV_CODE": "D"})
        rows = {}
        for x in j.get("output2") or []:
            d = x.get("stck_bsop_date")
            if d and x.get("bstp_nmix_prpr") not in (None, "", "0"):
                rows[d] = tuple(float(x.get(k) or "nan") for k in
                                ("bstp_nmix_oprc", "bstp_nmix_hgpr", "bstp_nmix_lwpr", "bstp_nmix_prpr", "acml_vol"))
        return rows

    def us_index(self, codes):
        """해외 지수 일봉 → {날짜: (시가,고가,저가,종가,거래량)} (FHKST03030100)"""
        today = pd.Timestamp.now(tz="America/New_York").strftime("%Y%m%d")
        start = (pd.Timestamp.now(tz="America/New_York") - pd.Timedelta(days=14)).strftime("%Y%m%d")
        for code in codes:
            j = self.get("/uapi/overseas-price/v1/quotations/inquire-daily-chartprice", "FHKST03030100", {
                "FID_COND_MRKT_DIV_CODE": "N", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": start,
                "FID_INPUT_DATE_2": today, "FID_PERIOD_DIV_CODE": "D"})
            rows = {}
            for x in j.get("output2") or []:
                d = x.get("stck_bsop_date")
                if d and x.get("ovrs_nmix_prpr") not in (None, "", "0"):
                    rows[d] = tuple(float(x.get(k) or "nan") for k in
                                    ("ovrs_nmix_oprc", "ovrs_nmix_hgpr", "ovrs_nmix_lwpr", "ovrs_nmix_prpr", "acml_vol"))
            if rows:
                return rows
            print(f"[지수] {code} 없음 ({str(j.get('msg1', ''))[:60]})")
        return {}

    def us_daily(self, symb, excd):
        """해외 일봉 최근 것들 → {날짜: (시가,고가,저가,종가,거래량)}"""
        for ex in [excd] + [e for e in ("NAS", "NYS", "AMS") if e != excd]:
            j = self.get("/uapi/overseas-price/v1/quotations/dailyprice", "HHDFS76240000", {
                "AUTH": "", "EXCD": ex, "SYMB": symb, "GUBN": "0", "BYMD": "", "MODP": "1"})
            rows = {}
            for x in j.get("output2") or []:
                d = x.get("xymd")
                if d and x.get("clos") not in (None, "", "0", "0.0000"):
                    rows[d] = tuple(float(x[k]) for k in ("open", "high", "low", "clos", "tvol"))
            if rows:
                self.excd[symb] = ex
                return rows
        return {}


# ---------------- 수집 ----------------
def collect(market, kis, sub):
    got, miss = {}, []
    for t in sub:
        if market == "kr":
            rows = kis.kr_daily(t.split(".")[0])
        else:
            rows = kis.us_daily(t.replace("-", "/"), "NAS")
        if rows:
            got[t] = rows
        else:
            miss.append(t)
    print(f"[받기] {market} {len(sub)}개 중 {len(got)}개 받음, 못 받음 {len(miss)}개 {miss}")
    for col, code in INDEX[market].items():
        rows = kis.kr_index(code) if market == "kr" else kis.us_index(code)
        if rows:
            got[col] = rows
            print(f"[지수] {col} {len(rows)}일, 마지막 {max(rows)} 종가 {rows[max(rows)][3]:,.2f}")
        else:
            print(f"[지수] {col} 못 받음")
    if not got:
        raise SystemExit("한 종목도 못 받음 — 드라이브에 쓰지 않음")
    # 하루치 = 받은 자료 중 가장 최근 거래일 하나
    day = max(max(v) for v in got.values())
    late = [t for t, v in got.items() if day not in v]
    print(f"[하루치] {day[:4]}-{day[4:6]}-{day[6:]} (그날 값 없는 종목 {len(late)}개 {late})")
    return pd.Timestamp(day).strftime("%Y-%m-%d"), {t: v[day] for t, v in got.items() if day in v}


OVERWRITE = False   # --overwrite: 그날 줄을 새 값으로 덮어씀(의장 12/1 16:46 "오늘 종가로", 장 열기 전에 잘못 들어간 줄 고치기)


def write_day(field, day, vals, dry):
    """가격10년_{field} 의 day 줄에 vals{종목: 값} 중 빈 칸만 채운다(OVERWRITE면 덮어씀). 파일이 없으면 새로 만든다(PER·EPS·PEG)."""
    path = f"{DB_DIR}/가격10년_{field}.csv.gz"
    try:
        df = pd.read_csv(io.BytesIO(drive_get(path)), compression="gzip", index_col=0)
    except FileNotFoundError:
        df = pd.DataFrame(index=pd.Index([], name="Date"), dtype=float)
        print(f"[{field}] 파일 없음 → 새로 만듦")
    name = df.index.name or "Date"
    df.index = df.index.astype(str)
    before = len(df)
    if day not in df.index:
        df.loc[day] = float("nan")
    filled, kept = 0, 0
    for t, v in vals.items():
        if pd.isna(v):
            continue
        if t not in df.columns:
            df[t] = float("nan")
        if pd.isna(df.at[day, t]) or (OVERWRITE and df.at[day, t] != v):
            df.at[day, t] = v
            filled += 1
        else:
            kept += 1
    df = df.sort_index()
    df.index.name = name
    print(f"[{field}] {day} 채움 {filled}칸, 이미 있어 그대로 {kept}칸, 줄 {before}→{len(df)}")
    if dry:
        return
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as g:
        g.write(df.to_csv().encode("utf-8"))
    drive_put(path, buf.getvalue(), "application/x-gzip")
    print(f"[{field}] 드라이브에 씀")


def call(action, **kw):
    return drive(action, **kw)


def put_daily(day, market, part, fields, vals, dry):
    """그날 값만 하루치 새 파일로 올림(10년치 고정 파일은 내려받지도 고치지도 않음). vals{종목: [항목 순서 값]}"""
    rows = []
    for i, field in enumerate(fields):
        r = DAILY.rows(day, field, {t: v[i] for t, v in vals.items()})
        rows += r
        print(f"[{field}] {day} {len(r)}칸")
    if dry:
        print(f"[하루치] 시험 실행: 올리지 않음 ({len(rows)}줄)")
        return
    DAILY.put_day(call, day, market, part, rows)


def append(day, vals, dry, market):
    put_daily(day, market, "가격", FIELDS, vals, dry)


def values(market, kis, sub):
    """종목별 (PER, EPS, PEG). ETF처럼 없는 값은 빈칸."""
    out = {}
    sec = None
    if market == "us":
        try:
            sec = V.Sec()
        except Exception as e:
            print(f"[SEC] 못 받음 ({e}) → PEG 빈칸")
    for t in sub:
        try:
            if market == "kr":
                per, eps, g = V.kr_value(kis, t.split(".")[0])
            else:
                symb = t.replace("-", "/")
                per, eps = V.us_value(kis, symb, kis.excd.get(symb, "NAS"))
                g = sec.eps_growth(t) if sec else float("nan")
        except Exception as e:
            print(f"[값] {t} 못 받음 ({e})")
            continue
        per = per if per > 0 else float("nan")
        out[t] = (per, eps if eps == eps and eps != 0 else float("nan"), V.peg(per, g))
    n = [sum(1 for v in out.values() if v[i] == v[i]) for i in range(3)]
    print(f"[값] {market} {len(sub)}개 중 PER {n[0]}개, EPS {n[1]}개, PEG {n[2]}개")
    show = [t for t in sub if t in out][:5]
    for t in show:
        print(f"   {t}: PER {out[t][0]:.2f}, EPS {out[t][1]:.2f}, PEG {out[t][2]:.2f}")
    return out


SPDR = {"XLK", "XLC", "XLY", "XLP", "XLE", "XLF", "XLV", "XLI", "XLB", "XLRE", "XLU", "SPY", "SPYM"}


def spdr_hist(t):
    """State Street 공식 NAV·좌수 일별 이력 엑셀(최근 1년) → 날짜·NAV·상장좌수 (11/27 전 b09_flow와 같은 출처)"""
    r = requests.get(f"https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-{t.lower()}.xlsx",
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
    r.raise_for_status()
    raw = pd.read_excel(io.BytesIO(r.content), header=None)
    hdr = raw.index[raw.iloc[:, 0].astype(str).str.strip().str.lower() == "date"][0]
    df = raw.iloc[hdr + 1:].copy()
    df.columns = [str(c).strip().lower() for c in raw.iloc[hdr]]
    sh = next(c for c in df.columns if "shares" in c)
    out = pd.DataFrame({"날짜": pd.to_datetime(df["date"], errors="coerce", format="mixed"),
                        "NAV": pd.to_numeric(df["nav"], errors="coerce"),
                        "상장좌수": pd.to_numeric(df[sh].astype(str).str.replace(",", ""), errors="coerce")}).dropna()
    return out.sort_values("날짜")


def etf_units(market, day, dry):
    """ETF 상장좌수 일별(가격10년_ETF좌수일별, 수급분석센터 FLOW04·FLOW06). 12/2 점검: 11/27 초기화 뒤 받는 코드가 없어 11/26에 멈춰 있었음.
    - 파일에 있는 ETF만(시장이 같은 것). SPDR(XL*·SPY·SPYM)은 State Street 공식 이력, 나머지는 같은 실행의 한투 현재가 응답의 상장주식수.
    - 수집일 = 이번에 받은 가격의 거래일(YYYYMMDD). 같은 날·같은 코드 줄은 새 값으로."""
    path = f"{DB_DIR}/가격10년_ETF좌수일별.csv.gz"
    old = pd.read_csv(io.BytesIO(drive_get(path)), compression="gzip", dtype={"수집일": str, "코드": str})
    old = DAILY.add_gen(path, old, call)   # 11/30까지 고정 + 하루치 (12/3)
    meta = old.sort_values("수집일").drop_duplicates("코드", keep="last").set_index("코드")
    meta = meta[(meta["시장"] == "한국") == (market == "kr")]
    d8 = pd.Timestamp(day).strftime("%Y%m%d")
    rows, miss = [], []
    for code, m in meta.iterrows():
        base = {k: m[k] for k in ("번호", "이름", "시장", "섹터/테마") if k in meta.columns}
        if code in SPDR:
            try:
                h = spdr_hist(code)
                h = h[h["날짜"].dt.strftime("%Y%m%d") > old.loc[old["코드"] == code, "수집일"].max()]
                for _, x in h.iterrows():
                    rows.append({"수집일": x["날짜"].strftime("%Y%m%d"), **base, "코드": code, "상장좌수": x["상장좌수"],
                                 "NAV": x["NAV"], "순자산": x["상장좌수"] * x["NAV"], "좌수출처": "SPDR 이력", "순자산출처": "SPDR 이력"})
                continue
            except Exception as e:  # noqa: BLE001  (못 받으면 한투 값)
                print(f"[ETF좌수] {code} State Street 못 받음 ({e}) → 한투")
        sh, px = V.SHARES.get(code.replace("-", "/"), (float("nan"), float("nan")))
        if sh == sh and sh > 0:
            rows.append({"수집일": d8, **base, "코드": code, "상장좌수": sh, "종가": px, "좌수출처": "한투", "순자산출처": ""})
        else:
            miss.append(code)
    new = pd.DataFrame(rows)
    print(f"[ETF좌수] {market} {len(meta)}개 중 {new['코드'].nunique() if len(new) else 0}개, 새 {len(new)}줄"
          + (f", 못 받음 {miss}" if miss else ""))
    if dry or new.empty:
        return
    A = pd.concat([old, new]).drop_duplicates(["수집일", "코드"], keep="last").sort_values(["코드", "수집일"])
    DAILY.save_gen(call, path, old, A)   # 바뀐 날만 하루치 파일로 (12/3, 고정 파일은 쓰지 않음)


def market_funds(kis, dry):
    """MI14 신용잔고·고객예탁금(억원, 금융투자협회 자료를 한투가 제공, 증시자금 종합 FHKST649100C0)
    → 가격10년_시장지표 '신용잔고'·'고객예탁금' 칸. 마지막 값 다음 날짜부터만 덧붙인다. 값만 보여 주는 자료(의장 11/27)."""
    j = kis.get("/uapi/domestic-stock/v1/quotations/mktfunds", "FHKST649100C0", {"FID_INPUT_DATE_1": ""})
    rows = j.get("output") or []
    if isinstance(rows, dict):
        rows = [rows]
    new = {}
    for x in rows:
        d = x.get("bsop_date")
        if d:
            new[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = (V.num(x.get("crdt_loan_rmnd")), V.num(x.get("cust_dpmn_amt")))
    print(f"[증시자금] {len(new)}일 받음" + (f" {min(new)}~{max(new)}" if new else f" (응답 {str(j)[:200]})"))
    if not new:
        return
    path = f"{DB_DIR}/가격10년_시장지표.csv.gz"
    df = pd.read_csv(io.BytesIO(drive_get(path)), compression="gzip", index_col=0)
    name = df.index.name
    df.index = df.index.astype(str)
    df = DAILY.add_gen(path, df, call)   # 11/30까지 고정 + 하루치 (12/3)
    before = df.copy()
    for i, col in enumerate(("신용잔고", "고객예탁금")):
        if col not in df.columns:
            df[col] = float("nan")
        last = df[col].last_valid_index()
        add = {d: v[i] for d, v in new.items() if (last is None or d > last) and v[i] == v[i]}
        for d, v in add.items():
            if d not in df.index:
                df.loc[d] = float("nan")
            df.at[d, col] = v
        print(f"[증시자금] {col}: 마지막 {last} → 새 {len(add)}일")
    df = df.sort_index()
    df.index.name = name
    if dry:
        return
    DAILY.save_gen(call, path, before, df)   # 바뀐 날만 하루치 파일로 (12/3)


def foreign_flow(kis, sub, dry, day=None):
    """MI13 외국인 순매도(의장 11/27 20:06): 한국 종목 투자자별 순매수 거래대금(백만원)
    한투 종목별 투자자매매동향(일별) FHPTJ04160001 → 드라이브 가격10년_국내수급.csv.gz(날짜·코드·외국인·기관·개인·종가)
    한국 유니버스 전부, 종목마다 마지막 날짜 다음 날부터 덧붙인다. 장 마감(15:40) 뒤라 밤 8시에 받는다."""
    path = f"{DB_DIR}/가격10년_국내수급.csv.gz"
    old = pd.read_csv(io.BytesIO(drive_get(path)), compression="gzip", dtype={"코드": str, "날짜": str})
    old = DAILY.add_gen(path, old, call)   # 11/30까지 고정 + 하루치 (12/3)
    old["코드"] = old["코드"].str.zfill(6)
    old = old.drop_duplicates(["날짜", "코드"], keep="last")
    last = old.groupby("코드")["날짜"].max()
    # 12/2 점검: 예전엔 '파일에 이미 있는 종목'만 받아 11/27 뒤 새로 넣은 한국 종목은 한 번도 안 받혔음 → 한국 유니버스 전부
    codes = [t.split(".")[0] for t in sub]
    # 기준일 = 이번에 받은 가격의 거래일(11/30: 11/27 밤 수집이 토요일 새벽에 늦게 돌아 새 0줄 — 거래일로 묻도록)
    today = pd.Timestamp(day).strftime("%Y%m%d") if day else pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y%m%d")
    cols = {"frgn_ntby_tr_pbmn": "외국인", "orgn_ntby_tr_pbmn": "기관", "prsn_ntby_tr_pbmn": "개인", "stck_clpr": "종가",
            "fund_ntby_tr_pbmn": "연기금"}   # 연기금 = 한투 '기금' 순매수 거래대금(12/3 의장: 개인·기관·외국인·연기금 4주체)
    no_fund = set(zip(old["날짜"], old["코드"])) if "연기금" not in old else set(zip(*old.loc[old["연기금"].isna(), ["날짜", "코드"]].T.values))
    rows = []
    for code in codes:
        j = kis.get("/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily", "FHPTJ04160001", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": today,
            "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": ""})
        for x in j.get("output2") or []:
            d = x.get("stck_bsop_date")
            if d and (code not in last.index or d > last[code] or (OVERWRITE and d >= today) or (d, code) in no_fund):
                rows.append({"날짜": d, "코드": code, **{v: V.num(x.get(k)) for k, v in cols.items()}})   # 연기금 빈 날도 다시 채움
    new = pd.DataFrame(rows)
    print(f"[국내수급] {len(codes)}종목, 새 {len(new)}줄" + (f" ({new['날짜'].min()}~{new['날짜'].max()})" if len(new) else ""))
    if dry or new.empty:
        return
    A = pd.concat([old, new]).drop_duplicates(["날짜", "코드"], keep="last").sort_values(["코드", "날짜"])
    DAILY.save_gen(call, path, old, A, old_ok=True)   # 바뀐 날만 하루치 파일로 (12/3, 11월 연기금 채운 날도)


HOLD = {"005930": "삼성전자", "000660": "SK하이닉스", "278470": "에이피알", "316140": "우리금융지주"}


MKT = {"KOSPI": ("0001", "KSP"), "KOSDAQ": ("1001", "KSQ")}


def market_flow(kis, dry, day=None):
    """시장 전체 투자자별 순매수 거래대금(백만원) — 한투 시장별 투자자매매동향(일별) FHPTJ04040000 (12/3 의장: 개인·기관·외국인·연기금).
    코스피·코스닥 → 드라이브 하루치 가격10년_시장수급(날짜·코드·외국인·기관·개인·연기금). 11/30까지 고정 파일 없이 하루치부터 쌓음."""
    path = f"{DB_DIR}/가격10년_시장수급.csv.gz"
    old = DAILY.add_gen(path, pd.DataFrame({c: pd.Series(dtype=str if c in ("날짜", "코드") else float)
                                            for c in ["날짜", "코드", "외국인", "기관", "개인", "연기금"]}), call)
    today = pd.Timestamp(day).strftime("%Y%m%d") if day else pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y%m%d")
    cols = {"frgn_ntby_tr_pbmn": "외국인", "orgn_ntby_tr_pbmn": "기관", "prsn_ntby_tr_pbmn": "개인", "fund_ntby_tr_pbmn": "연기금"}
    rows = []
    for code, (iscd, m) in MKT.items():
        j = kis.get("/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market", "FHPTJ04040000", {
            "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": today,
            "FID_INPUT_ISCD_1": m, "FID_INPUT_DATE_2": today, "FID_INPUT_ISCD_2": iscd})
        out = j.get("output") or j.get("output1") or []
        out = [out] if isinstance(out, dict) else out
        for x in out:
            d = x.get("stck_bsop_date")
            if d:
                rows.append({"날짜": d, "코드": code, **{v: V.num(x.get(k)) for k, v in cols.items()}})
        print(f"[시장수급] {code} {len(out)}일" + ("" if out else f" 응답 {str(j)[:200]}"))
    new = pd.DataFrame(rows)
    if dry or new.empty:
        return
    A = pd.concat([old, new]).drop_duplicates(["날짜", "코드"], keep="last").sort_values(["코드", "날짜"])
    DAILY.save_gen(call, path, old, A, old_ok=True)


def foreign_hold(kis, dry, day=None):
    """외국인 보유 비율(%) 매일 적기(12/2 대표): 한투 주식현재가 시세 FHKST01010100의 hts_frgn_ehrt(외국인 소진율 = 보유 비율).
    과거치는 한투에서 받지 못해 오늘부터 쌓는다 → 드라이브 가격10년_외국인보유율.csv.gz(날짜·코드·이름·외국인보유율)."""
    path = f"{DB_DIR}/가격10년_외국인보유율.csv.gz"
    try:
        old = pd.read_csv(io.BytesIO(drive_get(path)), compression="gzip", dtype={"코드": str, "날짜": str})
    except Exception:  # noqa: BLE001  (첫 실행: 파일 없음)
        old = pd.DataFrame(columns=["날짜", "코드", "이름", "외국인보유율"])
    old = DAILY.add_gen(path, old, call)   # 11/30까지 고정 + 하루치 (12/3)
    today = pd.Timestamp(day).strftime("%Y%m%d") if day else pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y%m%d")
    rows = []
    for code, nm in HOLD.items():
        j = kis.get("/uapi/domestic-stock/v1/quotations/inquire-price", "FHKST01010100",
                    {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code})
        x = (j.get("output") or {}).get("hts_frgn_ehrt")
        if x not in (None, ""):
            rows.append({"날짜": today, "코드": code, "이름": nm, "외국인보유율": V.num(x)})
    new = pd.DataFrame(rows)
    print(f"[외국인보유율] {today} {len(new)}종목 " + " ".join(f"{r['이름']} {r['외국인보유율']}%" for _, r in new.iterrows()))
    if dry or new.empty:
        return
    A = pd.concat([old, new]).drop_duplicates(["날짜", "코드"], keep="last").sort_values(["코드", "날짜"])
    DAILY.save_gen(call, path, old, A)   # 바뀐 날만 하루치 파일로 (12/3)


def last_day(market):
    df = pd.read_csv(io.BytesIO(drive_get(f"{DB_DIR}/가격10년_종가.csv.gz")), compression="gzip", index_col=0)
    df.index = df.index.astype(str)
    df = DAILY.add("가격10년_종가", df, call)
    df = df[[c for c in df.columns if not c.startswith("^") and is_kr(c) == (market == "kr")]]
    return str(df.dropna(how="all").index[-1])[:10]


MARK = DB_DIR + "/수집기록_{}.txt"   # 그날 한 번 끝까지 돈 시장 → 한국 날짜 (다시 돌 때 한투 접속 전에 확인)


def done_today(market):
    try:
        return drive_get(MARK.format(market)).decode().strip() == pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001  (기록 파일이 없으면 아직 안 돈 것)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--market", choices=["us", "kr"], required=True)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--value-only", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--once", action="store_true", help="예약 실행: 오늘 이미 끝났으면 한투에 접속하지 않고 끝냄")
    a = ap.parse_args()
    if a.once and done_today(a.market):
        print(f"[건너뜀] {a.market} 오늘 이미 받음(수집기록) → 한투 접속 안 함")
        return 0
    global OVERWRITE
    OVERWRITE = a.overwrite
    sub = [t for t in load_universe() if is_kr(t) == (a.market == "kr")]
    kis = Kis(use_saved=not a.overwrite)
    if a.value_only:
        day = last_day(a.market)
        print(f"[값만] {day}")
    else:
        day, vals = collect(a.market, kis, sub)
        append(day, vals, a.dry, a.market)
    if a.market == "kr":
        try:
            market_funds(kis, a.dry)
        except Exception as e:
            print(f"[증시자금] 못 받음 ({e})")
        try:
            foreign_flow(kis, sub, a.dry, day)
            foreign_hold(kis, a.dry, day)
        except Exception as e:
            print(f"[국내수급] 못 받음 ({e})")
        try:
            market_flow(kis, a.dry, day)
        except Exception as e:
            print(f"[시장수급] 못 받음 ({e})")
    val = values(a.market, kis, sub)
    put_daily(day, a.market, "값", VALUES, val, a.dry)
    if not a.value_only:
        try:
            etf_units(a.market, day, a.dry)
        except Exception as e:  # noqa: BLE001
            print(f"[ETF좌수] 못 받음 ({e})")
    if not a.dry and not a.value_only:
        drive_put(MARK.format(a.market), pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d").encode(), "text/plain")
    print("[끝] 시험 실행: 드라이브에 쓰지 않음" if a.dry else "[끝]")


if __name__ == "__main__":
    sys.exit(main())
