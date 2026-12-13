"""자료 수집 → 구글 드라이브 '콜로키움 수집데이터/1_data'

실행 (모두 수동, 깃허브 Actions의 '자료수집_' 단추로 고름)
  아침      : 그날 것만 받아 하루 파일로 붙인다 (미국 장 끝난 뒤 아침 8시). 조회는 주말·휴일을 넘기려 최근 며칠 구간으로 묻고, 자료마다 마지막 날 하루만 붙임
  새가격10년 : 1_data에 없는 한투 가격 14개(코스피 지수 + ETF 13개)를 1주일치 먼저, 문제없으면 10년치

모든 코드의 기본 (대표님 12/13·12/14)
  1. 매일 수집('아침')은 그날 것만 받는다. 1주일치를 먼저 돌리는 것은 DB를 만들 때('새가격10년')만 (12/14 01:22).
  2. 모든 요청은 ask() 하나로: 접속이 안 되면(접속 실패·HTTP 오류) 딱 1번만 더 해 보고, 그래도 안 되면 멈춘다.
  3. 접속은 됐는데 거절·빈 답·자료 없음이면 다시 묻지 않고 "없다"는 에러를 내고 멈춘다. 다른 곳에서 찾지 않는다.
     실행은 실패로 끝나 깃허브가 알린다.
  4. 10년치를 다시 받지 않는다. 최근 며칠만 묻고, 드라이브에 이미 있는 (티커·항목·날짜)는 버린다.
  5. 받은 묶음(가격, 시장, MOVE)은 받자마자 드라이브에 올린다.

저장 모양 (지금 1_data 그대로, 대표님 12/9 결정)
  Parquet 6칸: 번호·기업이름·티커·날짜·항목·값
  가격(앞이름 없음) / 시장지표_ / move_배당_  ×  연 파일 YYYY / 월 파일 YYYY-MM / 하루 파일 daily_YYYYMMDD
필요한 시크릿: KIS_APP_KEY, KIS_APP_SECRET, DRIVE_URL, DRIVE_TOKEN
"""
import base64
import io
import json
import os
import sys
import time

import pandas as pd
import requests

FOLDER = "콜로키움 수집데이터/1_data"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
PRICE = ["시가", "고가", "저가", "종가", "거래량"]
NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
DAYS = 6                        # 조회 구간(주말·휴일 넘기기), 붙이는 것은 마지막 날 하루
SINCE = (NOW - pd.Timedelta(days=DAYS)).strftime("%Y-%m-%d")
START = "2016-01-04"            # 10년치 시작 (지금 1_data 가격과 같음)
KIS = "https://openapi.koreainvestment.com:9443"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}

# 1_data에 없던 한투 가격 (12/14 센터 목록: 밸류 상대 강도·차트 캡처 그래프·수급 SPDR 업종 ETF)
NEW = [("시장", "코스피", "^KS11", "지수"),
       ("시장", "Invesco QQQ Trust", "QQQ", "NAS"),
       ("시장", "Invesco S&P 500 Equal Weight ETF", "RSP", "AMS"),
       ("시장", "SPDR Portfolio S&P 500 Growth ETF", "SPYG", "AMS"),
       ("시장", "SPDR Bloomberg 1-3 Month T-Bill ETF", "BIL", "AMS"),
       ("시장", "iShares Russell 1000 Growth ETF", "IWF", "AMS"),
       ("시장", "iShares Russell 1000 Value ETF", "IWD", "AMS"),
       ("시장", "Vanguard Mega Cap Growth ETF", "MGK", "AMS"),
       ("시장", "Consumer Staples Select Sector SPDR", "XLP", "AMS"),
       ("시장", "Utilities Select Sector SPDR", "XLU", "AMS"),
       ("시장", "Health Care Select Sector SPDR", "XLV", "AMS"),
       ("시장", "Technology Select Sector SPDR", "XLK", "AMS"),
       ("시장", "Consumer Discretionary Select Sector SPDR", "XLY", "AMS"),
       ("시장", "Communication Services Select Sector SPDR", "XLC", "AMS")]

S = requests.Session()
N = {}
CUR = ["창구"]


class Stop(Exception):
    """1번 시도해서 안 됨 또는 자료 없음: 다시 시도하지 않고 멈춘다."""


def ask(method, url, **kw):
    """접속 1번, 안 되면(접속 실패·HTTP 오류) 딱 1번만 더, 그래도 안 되면 멈춤 (대표님 12/14 01:13)."""
    kw.setdefault("timeout", 120)
    err = ""
    for t in (1, 2):
        N[CUR[0]] = N.get(CUR[0], 0) + 1
        try:
            r = S.request(method, url, **kw)
            if r.status_code == 200:
                return r
            err = f"HTTP {r.status_code} {r.text[:300]!r}"
        except requests.RequestException as e:
            err = f"접속 실패 {type(e).__name__}: {e}"
        print(f"[{CUR[0]}] {t}번째 접속 안 됨: {err}", flush=True)
        if t == 1:
            time.sleep(3)
    raise Stop(f"{CUR[0]} 2번 접속 모두 안 됨: {err}")


def need(cond, msg):
    if not cond:
        raise Stop(f"{CUR[0]} 자료 없음: {msg}")


# ---------------- 드라이브 창구 ----------------
def drive(action, **kw):
    CUR[0] = "창구"
    r = ask("POST", os.environ["DRIVE_URL"], data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
    try:
        out = r.json()
    except ValueError:
        raise Stop(f"창구 {action}: JSON이 아닌 답 {r.text[:300]!r}")
    if not out.get("ok"):
        raise Stop(f"창구 {action} 실패: {out.get('error')}")
    return out


def get_parquet(name):
    out = drive("get", path=f"{FOLDER}/{name}")
    if not out.get("found"):
        raise Stop(f"창구 자료 없음: {name}")
    return pd.read_parquet(io.BytesIO(base64.b64decode(out["data"])))


def put_parquet(name, df):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False, compression="zstd")
    drive("put", path=f"{FOLDER}/{name}", data=base64.b64encode(buf.getvalue()).decode())


def file_for(prefix, d, names):
    """날짜 d(YYYY-MM-DD)를 담는 1_data 파일 이름: 연 파일 → 월 파일 → 하루 파일 순서로 있는 것, 없으면 하루 파일."""
    for nm in (f"{prefix}{d[:4]}.parquet", f"{prefix}{d[:7]}.parquet"):
        if nm in names:
            return nm
    return f"{prefix}daily_{d.replace('-', '')}.parquet"


def save(kind, prefix, new, names):
    """new 줄을 날짜에 맞는 파일(연·월·하루)에 붙여 다시 올린다. 이미 있는 (티커·항목·날짜)는 버린다."""
    need(not new.empty, f"{kind} 받은 줄 0")
    new = new[COLS].copy()
    new["날짜"] = new["날짜"].astype(str)
    new = new.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    total = 0
    for nm, part in new.groupby(new["날짜"].map(lambda d: file_for(prefix, d, names))):
        old = get_parquet(nm) if nm in names else None
        if old is not None:
            have = set(zip(old["티커"], old["항목"], old["날짜"].astype(str).str[:10]))
            part = part[[k not in have for k in zip(part["티커"], part["항목"], part["날짜"])]]
        if part.empty:
            continue
        out = pd.concat([old, part]) if old is not None else part
        out = out.sort_values(["번호", "티커", "날짜", "항목"]).reset_index(drop=True)
        put_parquet(nm, out)
        names.add(nm)
        total += len(part)
        print(f"[{kind}] {nm} 올림: 새 줄 {len(part)} (파일 전체 {len(out)}줄)", flush=True)
    print(f"[{kind}] 새 줄 합계 {total}" + (" (모두 이미 드라이브에 있음)" if total == 0 else ""), flush=True)
    return total


# ---------------- 한투 ----------------
class Kis:
    def __init__(self):
        CUR[0] = "한투"
        self.key, self.secret = os.environ["KIS_APP_KEY"], os.environ["KIS_APP_SECRET"]
        r = ask("POST", f"{KIS}/oauth2/tokenP", json={"grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret})
        self.token = r.json().get("access_token")
        need(self.token, f"토큰 {r.text[:200]!r}")
        print("[한투] 접속 1번 (토큰 받음)", flush=True)

    def get(self, path, tr_id, params, what):
        CUR[0] = "한투"
        h = {"authorization": f"Bearer {self.token}", "appkey": self.key, "appsecret": self.secret, "tr_id": tr_id, "custtype": "P"}
        time.sleep(0.1)   # 한투 초당 요청 한도 (대표님 12/13 23:59 "요청 사이를 띄워")
        j = ask("GET", f"{KIS}{path}", headers=h, params=params).json()
        if j.get("rt_cd") != "0":
            raise Stop(f"한투 거절: {what} {tr_id} {j.get('msg_cd')} {j.get('msg1')}")
        return j


def num(x):
    return float(str(x).replace(",", ""))


def kr_index(k, iscd, beg, end, what):
    """한국 지수 일봉 (FHKUP03500100). {YYYYMMDD: [시,고,저,종,거래량]}"""
    j = k.get("/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice", "FHKUP03500100", {
        "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": beg,
        "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D"}, what)
    ks = ("bstp_nmix_oprc", "bstp_nmix_hgpr", "bstp_nmix_lwpr", "bstp_nmix_prpr", "acml_vol")
    return {x["stck_bsop_date"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
            if x.get("stck_bsop_date") and beg <= x["stck_bsop_date"] <= end and str(x.get(ks[3])).strip() not in ("", "0")}


def us_daily(k, ex, tick, bymd):
    """미국 종목 일봉 (HHDFS76240000), bymd 날짜부터 거슬러 최대 100일."""
    j = k.get("/uapi/overseas-price/v1/quotations/dailyprice", "HHDFS76240000", {
        "AUTH": "", "EXCD": ex, "SYMB": tick, "GUBN": "0", "BYMD": bymd, "MODP": "0"}, f"{tick}({ex})")
    ks = ("open", "high", "low", "clos", "tvol")
    return {x["xymd"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
            if x.get("xymd") and str(x.get("clos")).strip() not in ("", "0", "0.0000")}


def rows_of(no, name, tick, data):
    return [(no, name, tick, f"{d[:4]}-{d[4:6]}-{d[6:]}", PRICE[i], v[i]) for d, v in data.items() for i in range(5)]


def recent_prices(k, uni):
    """최근 DAYS일 가격 (유니버스 50 + 지수 3 + NEW 14)."""
    beg, end = (NOW - pd.Timedelta(days=DAYS)).strftime("%Y%m%d"), NOW.strftime("%Y%m%d")
    out = []
    for no, name, tick, mkt in uni:
        if tick in ("^KS200", "^KS11"):
            data = kr_index(k, {"^KS200": "2001", "^KS11": "0001"}[tick], beg, end, tick)
        elif tick in ("^GSPC", "^NDX"):
            j = k.get("/uapi/overseas-price/v1/quotations/inquire-daily-chartprice", "FHKST03030100", {
                "FID_COND_MRKT_DIV_CODE": "N", "FID_INPUT_ISCD": {"^GSPC": "SPX", "^NDX": "NDX"}[tick],
                "FID_INPUT_DATE_1": beg, "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D"}, tick)
            ks = ("ovrs_nmix_oprc", "ovrs_nmix_hgpr", "ovrs_nmix_lwpr", "ovrs_nmix_prpr", "acml_vol")
            data = {x["stck_bsop_date"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
                    if x.get("stck_bsop_date", "") >= beg and str(x.get(ks[3])).strip() not in ("", "0")}
        elif mkt == "한국":
            j = k.get("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100", {
                "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": tick, "FID_INPUT_DATE_1": beg,
                "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"}, f"{name}({tick})")
            ks = ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol")
            data = {x["stck_bsop_date"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
                    if x.get("stck_bsop_date", "") >= beg and str(x.get(ks[3])).strip() not in ("", "0")}
        else:   # 미국: 거래소를 알면 그 거래소 1번, 모르면 나스닥 → 뉴욕 → 아멕스 (빈 답이면 다음 거래소)
            for ex in ([mkt] if mkt in ("NAS", "NYS", "AMS") else ["NAS", "NYS", "AMS"]):
                data = {d: v for d, v in us_daily(k, ex, tick, "").items() if d >= beg}
                if data:
                    break
        need(data, f"{name}({tick}) 최근 {DAYS}일 가격")
        out += rows_of(no, name, tick, data)
    return pd.DataFrame(out, columns=COLS)


def history(k, no, name, tick, ex, since):
    """since(YYYYMMDD)부터 오늘까지. 다음 조회 끝 = 받은 가장 이른 날의 전날 (12/13 교훈)."""
    data, end = {}, NOW.strftime("%Y%m%d")
    while end >= since:
        if tick == "^KS11":
            beg = max(since, (pd.Timestamp(end) - pd.Timedelta(days=60)).strftime("%Y%m%d"))
            got = kr_index(k, "0001", beg, end, f"{tick} {beg}~{end}")
        else:
            got = us_daily(k, ex, tick, end)
        if not got and data:
            # 이미 받은 날이 있는데 더 앞이 빈 답 = 상장 전 (대표님 12/13 17:34 "10년치 없는 종목은 있는 만큼만")
            print(f"[10년치] {tick}: {min(data)} 앞은 상장 전 (빈 답)", flush=True)
            break
        need(got, f"{name}({tick}) {end} 이전 가격")
        data.update({d: v for d, v in got.items() if d >= since})
        end = (pd.Timestamp(min(got)) - pd.Timedelta(days=1)).strftime("%Y%m%d")
        if min(got) <= since:
            break
    return rows_of(no, name, tick, data)


def day_only(df):
    """아침 수집은 그날 것만 (대표님 12/14 01:22): 자료마다(티커·항목) 가장 마지막 날 하루 줄만 남긴다."""
    last = df.groupby(["티커", "항목"])["날짜"].transform("max")
    out = df[df["날짜"] == last]
    print(f"[그날 것만] {len(df)}줄 중 {len(out)}줄 (날짜: {', '.join(sorted(out['날짜'].unique()))})", flush=True)
    return out


# ---------------- 시장 (센터 목록이 쓰는 것만) ----------------
def series_rows(name, tick, s, item):
    s = pd.to_numeric(pd.Series(s, dtype="object"), errors="coerce").dropna()
    return [("시장", name, tick, str(d)[:10], item, float(v)) for d, v in s.items() if str(d)[:10] >= SINCE]


def market():
    out = []
    CUR[0] = "FRED"
    for sid, name in (("DGS10", "미국채 10년 금리"), ("BAMLH0A0HYM2", "하이일드 스프레드")):
        r = ask("GET", "https://fred.stlouisfed.org/graph/fredgraph.csv", headers=UA, params={"id": sid, "cosd": SINCE})
        d = pd.read_csv(io.StringIO(r.text))
        rows = series_rows(name, sid, pd.Series(d.iloc[:, 1].values, index=d.iloc[:, 0].astype(str)), "값")
        need(rows, f"{sid} 최근 {DAYS}일")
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
        need(len(out) > n0, f"{sym} 최근 {DAYS}일")
        if sym == "VIX":
            vix_days = sorted(i for i in d.index if i >= SINCE)
    for day in vix_days[-1:]:   # 주식 풋콜 비율: 그날(마지막 미국 거래일) 파일 1번
        r = ask("GET", f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{day}_daily_options", headers=UA)
        v = [x.get("value") for x in r.json().get("ratios", []) if "EQUITY" in str(x.get("name", "")).upper()]
        need(v, f"CPCE {day} 주식 풋콜 칸")
        out += series_rows("주식 풋콜 비율", "CPCE", pd.Series({day: v[0]}), "값")
    CUR[0] = "CFTC"
    r = ask("GET", "https://publicreporting.cftc.gov/resource/gpe5-46if.json", headers=UA, params={
        "$where": f"cftc_contract_market_code='13874A' AND report_date_as_yyyy_mm_dd >= '{(NOW - pd.Timedelta(days=21)).strftime('%Y-%m-%d')}'",
        "$select": "report_date_as_yyyy_mm_dd,asset_mgr_positions_long,asset_mgr_positions_short",
        "$order": "report_date_as_yyyy_mm_dd"})
    d = pd.DataFrame(r.json())
    need(len(d), "CFTC 최근 3주 보고")
    d.index = pd.to_datetime(d["report_date_as_yyyy_mm_dd"]).dt.strftime("%Y-%m-%d")
    nm = "CFTC E-mini S&P500 자산운용사"
    out += [("시장", nm, "13874A", i, "매수 계약", float(v)) for i, v in d["asset_mgr_positions_long"].items()]
    out += [("시장", nm, "13874A", i, "매도 계약", float(v)) for i, v in d["asset_mgr_positions_short"].items()]
    CUR[0] = "whit3rabbit"   # 공포와 탐욕 (대표님 12/14 00:23 "그 사이트에서 가져와")
    r = ask("GET", "https://raw.githubusercontent.com/whit3rabbit/fear-greed-data/main/fear-greed.csv", headers=UA)
    d = pd.read_csv(io.StringIO(r.text))
    rows = series_rows("공포와 탐욕 지수", "CNN_FG", pd.Series(d["Fear Greed"].values, index=pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d")), "값")
    need(rows, f"공포와 탐욕 최근 {DAYS}일")
    out += rows
    return pd.DataFrame(out, columns=COLS)


def move_rut():
    """MOVE(마켓 M06)·러셀2000(CTA 계산에 씀) 종가 → move_배당_ 파일 (지금 1_data와 같은 번호·이름)"""
    CUR[0] = "야후"
    out = []
    for tick, no, name in (("^MOVE", "X-MOVE", "ICE BofA MOVE Index"), ("^RUT", "X-RUT", "Russell 2000")):
        r = ask("GET", f"https://query1.finance.yahoo.com/v8/finance/chart/{tick}", headers=UA, params={"range": "1mo", "interval": "1d"})
        res = (r.json().get("chart", {}).get("result") or [{}])[0]
        ts, cl = res.get("timestamp") or [], ((res.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
        s = {pd.Timestamp(t, unit="s", tz="America/New_York").strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None}
        rows = [(no, name, tick, d, "종가", float(v)) for d, v in s.items() if d >= SINCE]
        need(rows, f"{tick} 최근 {DAYS}일")
        out += rows
    return pd.DataFrame(out, columns=COLS)


def fear_greed_10y(names):
    """공포와 탐욕 10년치를 시장지표_ 파일에 붙인다(처음 한 번). whit3rabbit 1번만 묻는다."""
    CUR[0] = "whit3rabbit"
    r = ask("GET", "https://raw.githubusercontent.com/whit3rabbit/fear-greed-data/main/fear-greed.csv", headers=UA)
    d = pd.read_csv(io.StringIO(r.text))
    s = pd.Series(d["Fear Greed"].values, index=pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d"))
    s = pd.to_numeric(s, errors="coerce").dropna()
    s = s[s.index >= START]
    need(len(s), "공포와 탐욕 2016년부터")
    rows = pd.DataFrame([("시장", "공포와 탐욕 지수", "CNN_FG", i, "값", float(v)) for i, v in s.items()], columns=COLS)
    print(f"[공포와 탐욕] {s.index.min()} ~ {s.index.max()}, {len(s)}일", flush=True)
    return save("공포와 탐욕 10년", "시장지표_", rows, names)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "아침"
    t0 = time.time()
    try:
        names = {f["name"] for f in drive("list", path=FOLDER)["files"]}
        print(f"[창구] 정상, 1_data 파일 {len(names)}개, 실행 = {mode}", flush=True)
        if mode == "아침":
            u = get_parquet("유니버스50.parquet")
            uni = [(r["번호"], r["기업이름"], str(r["티커"]), r.get("시장", "")) for _, r in u.iterrows()]
            uni += [("시장", "^GSPC", "^GSPC", ""), ("시장", "^NDX", "^NDX", ""), ("시장", "^KS200", "^KS200", "")]
            uni += [(no, nm, t, ex) for no, nm, t, ex in NEW]
            print(f"[대상] 유니버스 {len(u)}개 + 지수 3개 + 새 가격 {len(uni) - len(u) - 3}개", flush=True)
            save("가격", "", day_only(recent_prices(Kis(), uni)), names)
            save("시장", "시장지표_", day_only(market()), names)
            save("MOVE·러셀2000", "move_배당_", day_only(move_rut()), names)
        elif mode == "새가격10년":
            k = Kis()
            # 1단계: 1주일치 (대표님 12/13 20:22 규칙) — 14개 모두 최근 1주일 가격이 있어야 다음 단계
            wk = (NOW - pd.Timedelta(days=7)).strftime("%Y%m%d")
            test = pd.DataFrame([r for no, nm, t, ex in NEW for r in history(k, no, nm, t, ex, wk)], columns=COLS)
            print(f"[1주일치] {test['티커'].nunique()}개 {len(test)}줄, {test['날짜'].min()} ~ {test['날짜'].max()}", flush=True)
            need(test["티커"].nunique() == len(NEW), "1주일치에서 빠진 종목 " + str(sorted(set(t for _, _, t, _ in NEW) - set(test["티커"]))))
            # 2단계: 10년치 — 14개를 다 받은 뒤 연·월·하루 파일마다 한 번씩만 다시 올림
            # (종목마다 올리면 파일 30개를 14번 다시 올려 40분 넘게 걸림 — 01:10 첫 실행에서 확인)
            allrows = []
            for no, nm, t, ex in NEW:
                rows = history(k, no, nm, t, ex, START.replace("-", ""))
                ds = sorted({r[3] for r in rows})
                print(f"[10년치] {t}: {ds[0]} ~ {ds[-1]}, {len(ds)}일", flush=True)
                allrows += rows
            save("10년치 새 가격 14개", "", pd.DataFrame(allrows, columns=COLS), names)
        elif mode == "공포탐욕10년":
            fear_greed_10y(names)
        else:
            raise Stop(f"모르는 실행 이름: {mode}")
    except Stop as e:
        print(f"[멈춤] {e}", flush=True)
        with open("멈춤.txt", "w") as f:   # 깃허브가 이 글을 PR에 올려 클로드에게 알림 (대표님 12/14 01:13)
            f.write(f"자료수집_ '{mode}' 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: {e}\n요청 수: {N}\n")
        print(f"[요청 수] {N}  [걸린 시간] {time.time() - t0:.0f}초")
        print("[실패로 끝냄] 다시 시도하지 않음. 깃허브가 실패를 알립니다.")
        sys.exit(1)
    print(f"[끝] 요청 수 {N}, 걸린 시간 {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main()
