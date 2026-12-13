"""아침 자료 수집 → 드라이브 '콜로키움 수집데이터/1_data' 하루 파일

안전장치 (대표님 12/14 00:10)
  모든 요청(드라이브 창구·한투·FRED·Cboe·CFTC·MOVE·러셀2000)은 ask() 하나로 1번만 묻는다.
  한 번이라도 안 되면(거절·HTTP 오류·빈 답·접속 실패) 그 자리에서 수집을 모두 멈추고,
  다시 시도하지 않고, 이유를 기록에 찍고 실행을 실패로 끝낸다(깃허브가 실패를 알림).
  1. 시작하자마자 드라이브 창구를 1번 확인한다(1_data 목록). 안 되면 아무 데도 묻지 않고 멈춘다.
  2. 최근 며칠치만 묻는다(10년치를 다시 받지 않는다). 드라이브에 이미 있는 (티커·항목·날짜)는 버리고 새 줄만 올린다.
  3. 묶음(가격, 시장)마다 다 받으면 바로 올린다. 멈추면 아직 안 올린 묶음은 올리지 않는다.
  실행은 수동만(예약 없음).

받는 것 (6칸: 번호·기업이름·티커·날짜·항목·값, 이름은 지금 1_data 파일들과 같게)
  가격: 한투 유니버스 50개 + ^GSPC·^NDX·^KS200, 시가·고가·저가·종가·거래량  → daily_YYYYMMDD.parquet
  시장: FRED DGS2·DGS10·IORB·BAMLH0A0HYM2·DCOILWTICO, Cboe VIX·VIX3M(시고저종)·OVX(종가)·CPCE,
        CFTC 13874A 자산운용사 매수·매도 계약, ^MOVE·^RUT 종가                     → 시장지표_daily_YYYYMMDD.parquet
  하루 파일 이름의 날짜 = 자료의 날짜. 같은 날짜 파일이 이미 있으면 옛 줄 + 새 줄로 다시 쓴다(창구가 옛 파일은 휴지통으로).
필요한 시크릿: KIS_APP_KEY, KIS_APP_SECRET, DRIVE_URL, DRIVE_TOKEN
"""
import base64
import io
import json
import os
import re
import sys
import time

import pandas as pd
import requests

FOLDER = "콜로키움 수집데이터/1_data"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
DAYS = 10                      # 최근 며칠치를 묻나
SINCE = (NOW - pd.Timedelta(days=DAYS)).strftime("%Y-%m-%d")
KIS = "https://openapi.koreainvestment.com:9443"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
PRICE = ["시가", "고가", "저가", "종가", "거래량"]
S = requests.Session()
N = {}
CUR = ["창구"]


class Stop(Exception):
    """1번 시도해서 안 됨: 다시 시도하지 않고 수집을 멈춘다."""


def ask(method, url, **kw):
    """모든 요청은 여기로 1번만. 200이 아니거나 접속이 안 되면 멈춘다. 다시 시도는 없다."""
    N[CUR[0]] = N.get(CUR[0], 0) + 1
    kw.setdefault("timeout", 120)
    try:
        r = S.request(method, url, **kw)
    except requests.RequestException as e:
        raise Stop(f"{CUR[0]} 접속 실패 {type(e).__name__}: {e}")
    if r.status_code != 200:
        raise Stop(f"{CUR[0]} HTTP {r.status_code} {r.text[:300]!r}")
    return r


def need(cond, msg):
    if not cond:
        raise Stop(f"{CUR[0]} {msg}")


# ---------------- 드라이브 창구 ----------------
def drive(action, **kw):
    CUR[0] = "창구"
    r = ask("POST", os.environ["DRIVE_URL"], data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
    try:
        out = r.json()
    except ValueError:
        raise Stop(f"창구 {action}: JSON이 아닌 답 {r.text[:300]!r}")
    need(out.get("ok"), f"{action} 실패: {out.get('error')}")
    return out


def get_parquet(name):
    out = drive("get", path=f"{FOLDER}/{name}")
    need(out.get("found"), f"get {name}: 파일 없음")
    return pd.read_parquet(io.BytesIO(base64.b64decode(out["data"])))


def put_parquet(name, df):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False, compression="zstd")
    drive("put", path=f"{FOLDER}/{name}", data=base64.b64encode(buf.getvalue()).decode())


# ---------------- 이미 있는 줄 ----------------
def stored(names, prefixes, dates):
    """날짜들(YYYY-MM-DD)을 담고 있을 1_data 파일(하루 파일, 그 달 파일, 그 해 파일)을 읽어 (티커,항목,날짜) 모음과 하루 파일 표를 돌려준다."""
    want, daily = [], {}
    for p in prefixes:
        for d in sorted(set(dates)):
            for nm in (f"{p}daily_{d.replace('-', '')}.parquet", f"{p}{d[:7]}.parquet", f"{p}{d[:4]}.parquet"):
                if nm in names and nm not in want:
                    want.append(nm)
    keys = set()
    for nm in want:
        df = get_parquet(nm)
        keys |= set(zip(df["티커"], df["항목"], df["날짜"].astype(str)))
        if "daily_" in nm:
            daily[nm] = df
    return keys, daily


def save(kind, prefixes, new, names):
    """new 중 드라이브에 없는 줄만 날짜별 하루 파일로 올린다."""
    if new.empty:
        print(f"[{kind}] 받은 줄 0")
        return 0
    new = new[COLS].copy()
    new["날짜"] = new["날짜"].astype(str)
    new = new[new["날짜"] >= SINCE].drop_duplicates(["티커", "항목", "날짜"], keep="last")
    keys, daily = stored(names, prefixes, new["날짜"].tolist())
    new = new[[k not in keys for k in zip(new["티커"], new["항목"], new["날짜"])]]
    for d, part in new.groupby("날짜"):
        nm = f"{prefixes[0]}daily_{d.replace('-', '')}.parquet"
        old = daily.get(nm)
        out = pd.concat([old, part]) if old is not None else part
        out = out.sort_values(["번호", "티커", "항목"]).reset_index(drop=True)
        put_parquet(nm, out)
        print(f"[{kind}] {nm} 올림: 새 줄 {len(part)} (파일 전체 {len(out)}줄)", flush=True)
    if new.empty:
        print(f"[{kind}] 새 줄 없음 (모두 이미 드라이브에 있음)")
    return len(new)


# ---------------- 한투 가격 ----------------
class Kis:
    def __init__(self):
        CUR[0] = "한투"
        self.key, self.secret = os.environ["KIS_APP_KEY"], os.environ["KIS_APP_SECRET"]
        r = ask("POST", f"{KIS}/oauth2/tokenP", json={"grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret})
        self.token = r.json().get("access_token")
        need(self.token, f"토큰 못 받음 {r.text[:200]!r}")
        print("[한투] 접속 1번 (토큰 받음)", flush=True)

    def get(self, path, tr_id, params, what):
        CUR[0] = "한투"
        h = {"authorization": f"Bearer {self.token}", "appkey": self.key, "appsecret": self.secret, "tr_id": tr_id, "custtype": "P"}
        time.sleep(0.1)   # 한투 초당 요청 한도 때문에 요청 사이 0.1초 (대표님 12/13 23:59 "요청 사이를 띄워")
        j = ask("GET", f"{KIS}{path}", headers=h, params=params).json()
        need(j.get("rt_cd") == "0", f"{what} {tr_id} 거절: {j.get('msg_cd')} {j.get('msg1')}")
        return j


def rows_of(no, name, tick, data):
    return [(no, name, tick, f"{d[:4]}-{d[4:6]}-{d[6:]}", PRICE[i], v[i]) for d, v in data.items() for i in range(5)]


def prices(k, uni):
    beg, end = (NOW - pd.Timedelta(days=DAYS)).strftime("%Y%m%d"), NOW.strftime("%Y%m%d")
    out = []
    for no, name, tick, mkt in uni:
        if tick == "^KS200":
            j = k.get("/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice", "FHKUP03500100", {
                "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": "2001", "FID_INPUT_DATE_1": beg,
                "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D"}, tick)
            ks, dk = ("bstp_nmix_oprc", "bstp_nmix_hgpr", "bstp_nmix_lwpr", "bstp_nmix_prpr", "acml_vol"), "stck_bsop_date"
        elif tick in ("^GSPC", "^NDX"):
            j = k.get("/uapi/overseas-price/v1/quotations/inquire-daily-chartprice", "FHKST03030100", {
                "FID_COND_MRKT_DIV_CODE": "N", "FID_INPUT_ISCD": {"^GSPC": "SPX", "^NDX": "NDX"}[tick],
                "FID_INPUT_DATE_1": beg, "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D"}, tick)
            ks, dk = ("ovrs_nmix_oprc", "ovrs_nmix_hgpr", "ovrs_nmix_lwpr", "ovrs_nmix_prpr", "acml_vol"), "stck_bsop_date"
        elif mkt == "한국":
            j = k.get("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100", {
                "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": tick, "FID_INPUT_DATE_1": beg,
                "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"}, f"{name}({tick})")
            ks, dk = ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol"), "stck_bsop_date"
        else:   # 미국 종목: 10년치 받을 때와 같이 나스닥 → 뉴욕 → 아멕스 순서로, 답이 비면 다음 거래소
            for ex in ("NAS", "NYS", "AMS"):
                j = k.get("/uapi/overseas-price/v1/quotations/dailyprice", "HHDFS76240000", {
                    "AUTH": "", "EXCD": ex, "SYMB": tick, "GUBN": "0", "BYMD": "", "MODP": "1"}, f"{tick}({ex})")
                if [x for x in j.get("output2") or [] if x.get("xymd")]:
                    break
            ks, dk = ("open", "high", "low", "clos", "tvol"), "xymd"
        data = {}
        for x in j.get("output2") or []:
            d = x.get(dk)
            if d and d >= beg and str(x.get(ks[3])).strip() not in ("", "0", "0.0000", "None"):
                data[d] = [float(str(x.get(c) or "nan").replace(",", "")) for c in ks]
        need(data, f"{name}({tick}) 최근 {DAYS}일 가격이 빈 답")
        out += rows_of(no, name, tick, data)
    return pd.DataFrame(out, columns=COLS)


# ---------------- 시장 ----------------
def series_rows(name, tick, s, item):
    s = pd.to_numeric(pd.Series(s, dtype="object"), errors="coerce").dropna()
    return [("시장", name, tick, str(d)[:10], item, float(v)) for d, v in s.items() if str(d)[:10] >= SINCE]


def market():
    out = []
    CUR[0] = "FRED"
    for sid, name in (("DGS2", "미국채 2년 금리"), ("DGS10", "미국채 10년 금리"), ("IORB", "지급준비금 이자율"),
                      ("BAMLH0A0HYM2", "하이일드 스프레드"), ("DCOILWTICO", "WTI 유가")):
        r = ask("GET", "https://fred.stlouisfed.org/graph/fredgraph.csv", headers=UA, params={"id": sid, "cosd": SINCE})
        d = pd.read_csv(io.StringIO(r.text))
        rows = series_rows(name, sid, pd.Series(d.iloc[:, 1].values, index=d.iloc[:, 0].astype(str)), "값")
        need(rows, f"{sid} 최근 {DAYS}일 빈 답")
        out += rows
    CUR[0] = "Cboe"
    vix_days = []
    for sym, name in (("VIX", "VIX 변동성 지수"), ("VIX3M", "VIX 3개월 변동성 지수"), ("OVX", "원유 변동성 지수")):
        r = ask("GET", f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv", headers=UA)
        d = pd.read_csv(io.StringIO(r.text))
        d.columns = [str(c).strip().upper() for c in d.columns]
        d.index = pd.to_datetime(d["DATE"]).dt.strftime("%Y-%m-%d")
        cols = [(c, it) for c, it in (("OPEN", "시가"), ("HIGH", "고가"), ("LOW", "저가"), ("CLOSE", "종가")) if c in d] or [(d.columns[-1], "종가")]
        n0 = len(out)
        for c, it in cols:
            out += series_rows(name, sym, d[c], it)
        need(len(out) > n0, f"{sym} 최근 {DAYS}일 빈 답")
        if sym == "VIX":
            vix_days = sorted(i for i in d.index if i >= SINCE)
    for day in vix_days:   # 주식 풋콜 비율: VIX가 있는 날(=미국 거래일)만 그날 파일을 1번씩
        r = ask("GET", f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{day}_daily_options", headers=UA)
        v = [x.get("value") for x in r.json().get("ratios", []) if "EQUITY" in str(x.get("name", "")).upper()]
        need(v, f"CPCE {day} 주식 풋콜 칸 없음")
        out += series_rows("주식 풋콜 비율", "CPCE", pd.Series({day: v[0]}), "값")
    CUR[0] = "CFTC"
    r = ask("GET", "https://publicreporting.cftc.gov/resource/gpe5-46if.json", headers=UA, params={
        "$where": f"cftc_contract_market_code='13874A' AND report_date_as_yyyy_mm_dd >= '{(NOW - pd.Timedelta(days=21)).strftime('%Y-%m-%d')}'",
        "$select": "report_date_as_yyyy_mm_dd,asset_mgr_positions_long,asset_mgr_positions_short",
        "$order": "report_date_as_yyyy_mm_dd"})
    d = pd.DataFrame(r.json())
    need(len(d), "최근 3주 보고 빈 답")
    d.index = pd.to_datetime(d["report_date_as_yyyy_mm_dd"]).dt.strftime("%Y-%m-%d")
    nm = "CFTC E-mini S&P500 자산운용사"
    out += [("시장", nm, "13874A", i, "매수 계약", float(v)) for i, v in d["asset_mgr_positions_long"].items()]
    out += [("시장", nm, "13874A", i, "매도 계약", float(v)) for i, v in d["asset_mgr_positions_short"].items()]
    CUR[0] = "MOVE·러셀2000"
    for tick, no, name in (("^MOVE", "X-MOVE", "ICE BofA MOVE Index"), ("^RUT", "X-RUT", "Russell 2000")):
        r = ask("GET", f"https://query1.finance.yahoo.com/v8/finance/chart/{tick}", headers=UA, params={"range": "1mo", "interval": "1d"})
        res = (r.json().get("chart", {}).get("result") or [{}])[0]
        ts, cl = res.get("timestamp") or [], ((res.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
        s = pd.Series({pd.Timestamp(t, unit="s", tz="America/New_York").strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None})
        rows = [(no, name, tick, d, "종가", float(v)) for d, v in s.items() if d >= SINCE]
        need(rows, f"{tick} 최근 {DAYS}일 빈 답")
        out += rows
    return pd.DataFrame(out, columns=COLS)


def main():
    t0 = time.time()
    try:
        names = {f["name"] for f in drive("list", path=FOLDER)["files"]}
        print(f"[창구] 정상, 1_data 파일 {len(names)}개", flush=True)
        u = get_parquet("유니버스50.parquet")
        uni = [(r["번호"], r["기업이름"], str(r["티커"]), r.get("시장", "")) for _, r in u.iterrows()]
        uni += [("^GSPC", "^GSPC", "^GSPC", "미국"), ("^NDX", "^NDX", "^NDX", "미국"), ("^KS200", "^KS200", "^KS200", "한국")]
        print(f"[유니버스] {len(uni) - 3}개 + 지수 3개", flush=True)
        save("가격", ["", "가격_"], prices(Kis(), uni), names)
        save("시장", ["시장지표_", "야후_"], market(), names)
    except Stop as e:
        print(f"[멈춤] {e}", flush=True)
        print(f"[요청 수] {N}  [걸린 시간] {time.time() - t0:.0f}초")
        print("[실패로 끝냄] 다시 시도하지 않음. 실행이 실패로 표시되어 알림이 갑니다.")
        sys.exit(1)
    print(f"[끝] 요청 수 {N}, 걸린 시간 {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main()
