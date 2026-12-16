"""자료 수집 → 구글 드라이브 '콜로키움 수집데이터/1_data'

실행 (하루 1번, 수동 — 대표님 12/16 20:44 "모든건 수동으로. 하루한번 한국미국주식을 한꺼번에")
  한 번에: 미국 지난 정규장 하루(미국 가격, VIX·VIX3M·OVX·풋콜, 하이일드·10년물, CFTC, 공포와 탐욕, MOVE·러셀2000)
         + 한국 끝난 장 하루(한국 종목·ETF 가격, 코스피200·코스피, 외국인·기관·개인 순매수)
  조회는 주말·휴일을 넘기려 최근 며칠 구간으로 묻고, '끝난 장' 날짜 이하 중 마지막 날 하루만 붙인다.
  (DB 10년치 채우기 코드는 12/14 01:24 다 채운 뒤 지움 — 대표님 01:23)

모든 코드의 기본 (대표님 12/13·12/14)
  1. 매일 수집은 그날 것만 받는다 (12/14 01:22).
  2. 모든 요청은 ask() 하나로: 접속이 안 되면(접속 실패·HTTP 오류) 딱 1번만 더 해 보고, 그래도 안 되면 멈춘다.
  3. ★대원칙 (대표님 12/14 01:37): 비어 있거나 없으면 그냥 넘어가고 결측치로 비워 둔다.
     다시 묻지 않고, 다른 곳에서 찾지 않고, 실행을 멈추지도 않는다. 빈 것은 '결측' 목록에 적어 나중에 검토한다.
     (상장 전 날짜, 휴장일, 한투 거절·빈 답 모두 같다.)
  4. 10년치를 다시 받지 않는다. 최근 며칠만 묻고, 드라이브에 이미 있는 (티커·항목·날짜)는 버린다.
  5. 받은 묶음(가격, 시장, MOVE)은 받자마자 드라이브에 올린다.

저장 모양 (지금 1_data 그대로, 대표님 12/9 결정)
  Parquet 6칸: 번호·기업이름·티커·날짜·항목·값
  가격(앞이름 없음) / 시장지표_ / move_배당_ / 수급_  ×  연 파일 YYYY / 월 파일 YYYY-MM / 하루 파일 daily_YYYYMMDD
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
KIS = "https://openapi.koreainvestment.com:9443"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}

# 12/14 센터 목록 때문에 더한 한투 가격 (밸류 상대 강도·차트 캡처 그래프·수급 SPDR 업종 ETF), 10년치는 01:20에 채움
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


MISS = []   # 결측 목록 (대표님 12/14 01:37: 비면 비워 두고 나중에 검토)
WARN = []   # 출처 하나가 2번 접속 모두 안 됨: 나머지는 계속 받되 경고.txt로 클로드에게 바로 알림 (대표님 12/15 04:55)


class Stop(Exception):
    """접속이 2번 모두 안 됨: 멈춘다. (자료가 비어 있는 것은 멈추지 않는다 — need())"""


def ask(method, url, **kw):
    """접속 1번, 안 되면(접속 실패·HTTP 오류) 딱 1번만 더, 그래도 안 되면 멈춤 (대표님 12/14 01:13).
    한투 '초당 거래건수 초과'(EGW00201)는 접속 실패가 아니라 '잠깐 천천히'라는 답 → 1초 쉬고 다시 묻는다(최대 3번).
    한 달 넘게 잘 돈 옛 한투 코드(1795d93 source/stock/collect.py)와 같은 처리 (12/16 저녁 수집이 이 답 1번에 걸림)."""
    kw.setdefault("timeout", (20, 120))   # 접속 20초, 답 120초
    err, t, slow = "", 1, 0
    while t <= 2:
        N[CUR[0]] = N.get(CUR[0], 0) + 1
        try:
            r = S.request(method, url, **kw)
            if r.status_code == 200:
                return r
            err = f"HTTP {r.status_code} {r.text[:300]!r}"
            if "EGW00201" in r.text and slow < 3:
                slow += 1
                print(f"[{CUR[0]}] 초당 거래건수 초과 → 1초 쉬고 다시 ({slow}/3)", flush=True)
                time.sleep(1)
                continue
        except requests.RequestException as e:
            err = f"접속 실패 {type(e).__name__}: {e}"
        print(f"[{CUR[0]}] {t}번째 접속 안 됨: {err}", flush=True)
        if t == 1:
            time.sleep(3)
        t += 1
    raise Stop(f"{CUR[0]} 2번 접속 모두 안 됨: {err}")


def part(name, fn, *a):
    """출처 하나: 2번 접속해도 안 되면 그 출처만 결측으로 비우고 넘어감, 나머지는 계속 (대표님 12/14 08:14~08:15).
    창구(드라이브)·한투 토큰·유니버스 파일이 없을 때만 전체를 멈춤."""
    try:
        return fn(*a)
    except Stop as e:
        if CUR[0] == "창구":
            raise
        MISS.append(f"{name}: {e}")
        WARN.append(f"{name}: {e}")
        print(f"[결측] {name}: {e} → 비워 두고 넘어감 (경고.txt로 클로드에게 알림)", flush=True)
        return None


def need(cond, msg):
    """비어 있으면 결측 목록에 적고 False. 멈추지 않고, 다시 묻지 않는다 (대표님 12/14 01:37 대원칙)."""
    if not cond:
        MISS.append(f"{CUR[0]}: {msg}")
        print(f"[결측] {CUR[0]}: {msg} → 비워 두고 넘어감", flush=True)
    return bool(cond)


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
        raise Stop(f"창구 자료 없음: {name}")   # 유니버스 파일이 없으면 무엇을 받을지 모르므로 멈춤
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
    if not need(not new.empty, f"{kind} 받은 줄 0"):
        return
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
        if not self.token:
            raise Stop(f"한투 토큰 못 받음 {r.text[:200]!r}")   # 토큰이 없으면 아무것도 못 받으므로 멈춤
        print("[한투] 접속 1번 (토큰 받음)", flush=True)

    def get(self, path, tr_id, params, what):
        CUR[0] = "한투"
        h = {"authorization": f"Bearer {self.token}", "appkey": self.key, "appsecret": self.secret, "tr_id": tr_id, "custtype": "P"}
        time.sleep(0.1)   # 한투 초당 요청 한도 (대표님 12/13 23:59 "요청 사이를 띄워")
        j = ask("GET", f"{KIS}{path}", headers=h, params=params).json()
        if j.get("rt_cd") != "0":
            need(False, f"한투 거절 {what} {tr_id} {j.get('msg_cd')} {j.get('msg1')}")
            return {}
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


FLOW = {"frgn_ntby_tr_pbmn": "외국인 순매수(백만원)", "orgn_ntby_tr_pbmn": "기관 순매수(백만원)", "prsn_ntby_tr_pbmn": "개인 순매수(백만원)"}
MKT_FLOW = (("코스피", "KOSPI", "0001", "KSP"), ("코스닥", "KOSDAQ", "1001", "KSQ"))


def flow_rows(no, name, tick, rows):
    """한투 투자자 순매수 줄 → 6칸 (최근 DAYS일, 값이 비거나 모두 0인 줄은 결측으로 둠)"""
    out = []
    for x in ([rows] if isinstance(rows, dict) else (rows or [])):
        d = str(x.get("stck_bsop_date") or "")
        if len(d) != 8 or f"{d[:4]}-{d[4:6]}-{d[6:]}" < SINCE:
            continue
        v = {}
        for c, it in FLOW.items():
            try:
                v[it] = num(x.get(c))
            except (TypeError, ValueError):
                pass
        if v and any(a != 0 for a in v.values()):
            out += [(no, name, tick, f"{d[:4]}-{d[4:6]}-{d[6:]}", it, a) for it, a in v.items()]
    return out


def flows(k, kr):
    """그날 한국 장 투자자별 순매수(외국인·기관·개인): 시장 전체(코스피·코스닥) + 한국 종목마다 1번 (한투 15:40~24:00에만 줌)"""
    today = NOW.strftime("%Y%m%d")
    out = []
    for name, tick, iscd, m in MKT_FLOW:   # 시장 전체 (FHPTJ04040000)
        j = k.get("/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market", "FHPTJ04040000", {
            "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": today,
            "FID_INPUT_ISCD_1": m, "FID_INPUT_DATE_2": today, "FID_INPUT_ISCD_2": iscd}, f"{name} 시장 순매수")
        rows = flow_rows("시장", name, tick, j.get("output") or j.get("output1"))
        if need(rows, f"{name} 시장 순매수 최근 {DAYS}일"):
            out += rows
    for no, name, tick, _ in kr:          # 종목마다 (FHPTJ04160001)
        j = k.get("/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily", "FHPTJ04160001", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": tick, "FID_INPUT_DATE_1": today,
            "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": ""}, f"{name}({tick}) 순매수")
        rows = flow_rows(no, name, tick, j.get("output2"))
        if need(rows, f"{name}({tick}) 순매수 최근 {DAYS}일"):
            out += rows
    return pd.DataFrame(out, columns=COLS)


def rows_of(no, name, tick, data):
    return [(no, name, tick, f"{d[:4]}-{d[4:6]}-{d[6:]}", PRICE[i], v[i]) for d, v in data.items() for i in range(5)]


def recent_prices(k, uni, day):
    """그날(day, YYYY-MM-DD) 하루 가격만 묻는다 (대표님 12/16 20:45 "1일치만 받어"). 유니버스 + 지수 + NEW."""
    beg = end = day.replace("-", "")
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
                data = {d: v for d, v in us_daily(k, ex, tick, beg).items() if d == beg}
                if data:
                    break
        if not need(data, f"{name}({tick}) {day} 가격"):
            continue
        out += rows_of(no, name, tick, data)
    return pd.DataFrame(out, columns=COLS)


def already(day, ticks, names):
    """그날 이미 받았는지: 그 날짜를 담은 1_data 파일에 이 종목들 줄이 있으면 True (옛 수집 코드의 once와 같은 뜻)."""
    nm = file_for("", day, names)
    if nm not in names:
        return False
    d = get_parquet(nm)
    have = d[(d["날짜"].astype(str).str[:10] == day) & d["티커"].astype(str).isin(set(ticks))]
    return len(have) > 0


def day_one(df, day):
    """1일치만 (대표님 12/16 20:45): day(YYYY-MM-DD) 하루 줄만 남긴다. 다른 날 줄은 버린다
    (예: 서울 낮에 한투가 주는 미국 오늘 주간거래 장중 줄 — 12/15 13:31·12/16 01:17 장중 값이 들어간 원인)."""
    if df.empty:
        return df
    out = df[df["날짜"] == day]
    print(f"[1일치만] {day} {len(out)}줄 (다른 날 {len(df) - len(out)}줄 버림)", flush=True)
    return out


def day_last(df, day):
    """시장 지표용 1일치: 항목마다 day 이하 마지막 하루 줄 하나 (CFTC는 주 1번, FRED는 하루 늦게 나오는 것이 있어 그날 이하 최신 하루)."""
    if df.empty:
        return df
    df = df[df["날짜"] <= day]
    if df.empty:
        return df
    out = df[df["날짜"] == df.groupby(["티커", "항목"])["날짜"].transform("max")]
    print(f"[1일치만] 시장 {len(out)}줄 (날짜: {', '.join(sorted(out['날짜'].unique()))})", flush=True)
    return out


def closed_days():
    """끝난 장의 날짜: 미국 = 뉴욕 시각 16:15 지났으면 뉴욕 오늘, 아니면 뉴욕 어제 / 한국 = 서울 15:40 지났으면 오늘, 아니면 어제.
    토·일이면 금요일로. 공휴일은 그날 자료가 없어 결측으로 비워 둠(대원칙)."""
    def wk(d):
        return d - pd.Timedelta(days=max(0, d.weekday() - 4))
    ny = pd.Timestamp.now(tz="America/New_York").tz_localize(None)
    us = ny.normalize() if (ny.hour, ny.minute) >= (16, 15) else ny.normalize() - pd.Timedelta(days=1)
    kr = NOW.normalize() if (NOW.hour, NOW.minute) >= (15, 40) else NOW.normalize() - pd.Timedelta(days=1)
    return f"{wk(us):%Y-%m-%d}", f"{wk(kr):%Y-%m-%d}"


# ---------------- 시장 (센터 목록이 쓰는 것만) ----------------
def series_rows(name, tick, s, item):
    s = pd.to_numeric(pd.Series(s, dtype="object"), errors="coerce").dropna()
    return [("시장", name, tick, str(d)[:10], item, float(v)) for d, v in s.items() if str(d)[:10] >= SINCE]


def m_fred(out):
    CUR[0] = "FRED"
    for sid, name in (("DGS10", "미국채 10년 금리"), ("BAMLH0A0HYM2", "하이일드 스프레드")):
        def one():
            r = ask("GET", "https://fred.stlouisfed.org/graph/fredgraph.csv", headers=UA, params={"id": sid, "cosd": SINCE})
            d = pd.read_csv(io.StringIO(r.text))
            rows = series_rows(name, sid, pd.Series(d.iloc[:, 1].values, index=d.iloc[:, 0].astype(str)), "값")
            if need(rows, f"{sid} 최근 {DAYS}일"):
                out.extend(rows)
        part(f"FRED {sid}", one)


def m_cboe(out):
    CUR[0] = "Cboe"
    vix_days = []
    for sym, name in (("VIX", "VIX 변동성 지수"), ("VIX3M", "VIX 3개월 변동성 지수"), ("OVX", "원유 변동성 지수")):
        def one():
            r = ask("GET", f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv", headers=UA)
            d = pd.read_csv(io.StringIO(r.text))
            print(f"[Cboe] {sym} 파일 {len(r.content) // 1024}KB, {len(d)}줄 (첫 줄 {d.iloc[0, 0]}, 끝 줄 {d.iloc[-1, 0]})", flush=True)
            d.columns = [str(c).strip().upper() for c in d.columns]
            d.index = pd.to_datetime(d["DATE"]).dt.strftime("%Y-%m-%d")
            cols = [(c, it) for c, it in (("OPEN", "시가"), ("HIGH", "고가"), ("LOW", "저가"), ("CLOSE", "종가")) if c in d] or [(d.columns[-1], "종가")]
            n0 = len(out)
            for c, it in cols:
                out.extend(series_rows(name, sym, d[c], it))
            need(len(out) > n0, f"{sym} 최근 {DAYS}일")
            if sym == "VIX":
                vix_days.extend(sorted(i for i in d.index if i >= SINCE))
        part(f"Cboe {sym}", one)

    def cpce():
        for day in vix_days[-1:]:   # 주식 풋콜 비율: 그날(마지막 미국 거래일) 파일 1번
            r = ask("GET", f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{day}_daily_options", headers=UA)
            v = [x.get("value") for x in r.json().get("ratios", []) if "EQUITY" in str(x.get("name", "")).upper()]
            if need(v, f"CPCE {day} 주식 풋콜 칸"):
                out.extend(series_rows("주식 풋콜 비율", "CPCE", pd.Series({day: v[0]}), "값"))
    part("Cboe CPCE", cpce)


def m_cftc(out):
    CUR[0] = "CFTC"
    r = ask("GET", "https://publicreporting.cftc.gov/resource/gpe5-46if.json", headers=UA, params={
        "$where": f"cftc_contract_market_code='13874A' AND report_date_as_yyyy_mm_dd >= '{(NOW - pd.Timedelta(days=21)).strftime('%Y-%m-%d')}'",
        "$select": "report_date_as_yyyy_mm_dd,asset_mgr_positions_long,asset_mgr_positions_short",
        "$order": "report_date_as_yyyy_mm_dd"})
    d = pd.DataFrame(r.json())
    if need(len(d), "CFTC 최근 3주 보고"):
        d.index = pd.to_datetime(d["report_date_as_yyyy_mm_dd"]).dt.strftime("%Y-%m-%d")
        nm = "CFTC E-mini S&P500 자산운용사"
        out.extend(("시장", nm, "13874A", i, "매수 계약", float(v)) for i, v in d["asset_mgr_positions_long"].items())
        out.extend(("시장", nm, "13874A", i, "매도 계약", float(v)) for i, v in d["asset_mgr_positions_short"].items())


def m_fg(out):
    CUR[0] = "whit3rabbit"   # 공포와 탐욕 (대표님 12/14 00:23 "그 사이트에서 가져와")
    r = ask("GET", "https://raw.githubusercontent.com/whit3rabbit/fear-greed-data/main/fear-greed.csv", headers=UA)
    d = pd.read_csv(io.StringIO(r.text))
    rows = series_rows("공포와 탐욕 지수", "CNN_FG", pd.Series(d["Fear Greed"].values, index=pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d")), "값")
    if need(rows, f"공포와 탐욕 최근 {DAYS}일"):
        out.extend(rows)


def market():
    """출처마다 따로: 하나가 안 되면 그 출처만 결측, 나머지는 계속"""
    out = []
    m_fred(out)
    m_cboe(out)
    part("CFTC", m_cftc, out)
    part("공포와 탐욕", m_fg, out)
    return pd.DataFrame(out, columns=COLS)


def move_rut():
    """MOVE(마켓 M06)·러셀2000(CTA 계산에 씀) 종가 → move_배당_ 파일 (지금 1_data와 같은 번호·이름)"""
    CUR[0] = "야후"
    out = []
    for tick, no, name in (("^MOVE", "X-MOVE", "ICE BofA MOVE Index"), ("^RUT", "X-RUT", "Russell 2000")):
        try:
            r = ask("GET", f"https://query1.finance.yahoo.com/v8/finance/chart/{tick}", headers=UA, params={"range": "1mo", "interval": "1d"})
        except Stop as e:
            need(False, f"{tick} {e}")
            continue
        res = (r.json().get("chart", {}).get("result") or [{}])[0]
        ts, cl = res.get("timestamp") or [], ((res.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
        s = {pd.Timestamp(t, unit="s", tz="America/New_York").strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None}
        rows = [(no, name, tick, d, "종가", float(v)) for d, v in s.items() if d >= SINCE]
        if need(rows, f"{tick} 최근 {DAYS}일"):
            out += rows
    return pd.DataFrame(out, columns=COLS)



def main():
    """하루 1번, 수동 (대표님 12/16 20:44 "모든건 수동으로. 하루한번 한국미국주식을 한꺼번에").
    누르는 시각과 상관없이 '끝난 장'만 받는다: 미국 지난 정규장 하루 + 한국 끝난 장 하루."""
    mode = "하루"
    t0 = time.time()
    try:
        names = {f["name"] for f in drive("list", path=FOLDER)["files"]}
        us_day, kr_day = closed_days()
        print(f"[창구] 정상, 1_data 파일 {len(names)}개 · 받을 날: 미국 {us_day} · 한국 {kr_day} (서울 {NOW:%m-%d %H:%M})", flush=True)
        u = get_parquet("유니버스50.parquet")
        allu = [(r["번호"], r["기업이름"], str(r["티커"]), r.get("시장", "")) for _, r in u.iterrows()]
        us = [x for x in allu if x[3] != "한국"] + [("시장", "^GSPC", "^GSPC", ""), ("시장", "^NDX", "^NDX", "")]
        us += [x for x in NEW if x[2] != "^KS11"]
        kr = [x for x in allu if x[3] == "한국"]
        kr_all = kr + [("시장", "^KS200", "^KS200", ""), ("시장", "코스피", "^KS11", "지수")]
        # ★ 맨 앞: 그날 이미 받았으면 그쪽은 접속하지 않음
        us_have = already(us_day, [x[2] for x in us], names)
        kr_have = already(kr_day, [x[2] for x in kr_all], names)
        print(f"[이미 받음] 미국 {us_day}: {'예' if us_have else '아니오'} · 한국 {kr_day}: {'예' if kr_have else '아니오'}", flush=True)
        if us_have and kr_have:
            print("[끝] 둘 다 드라이브에 있음 → 한투·다른 곳 접속 없이 끝", flush=True)
            return
        k = part("한투 토큰", Kis)
        if k is not None and not us_have:
            print(f"[대상] 미국 {len(us)}개", flush=True)
            part("한투 미국 가격", lambda: save("가격", "", day_one(recent_prices(k, us, us_day), us_day), names))
        if k is not None and not kr_have:
            print(f"[대상] 한국 {len(kr_all)}개, 순매수 {len(kr)}개", flush=True)
            part("한투 한국 가격", lambda: save("가격", "", day_one(recent_prices(k, kr_all, kr_day), kr_day), names))
            if NOW.strftime("%H:%M") >= "15:40":   # 한투 순매수는 서울 15:40~24:00에만 줌 (12/14 00:00 OPSQ2001)
                part("한투 순매수", lambda: save("순매수", "수급_", day_one(flows(k, kr), kr_day), names))
            else:
                need(False, f"순매수: 서울 {NOW:%H:%M}은 한투가 주지 않는 시간(15:40~24:00만) → 비워 둠")
        if not us_have:
            part("시장 지표", lambda: save("시장", "시장지표_", day_last(market(), us_day), names))
            part("MOVE·러셀2000", lambda: save("MOVE·러셀2000", "move_배당_", day_last(move_rut(), us_day), names))
    except Stop as e:
        print(f"[멈춤] {e}", flush=True)
        with open("멈춤.txt", "w") as f:   # 깃허브가 이 글을 PR에 올려 클로드에게 알림 (대표님 12/14 01:13)
            f.write(f"자료수집_ '{mode}' 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: {e}\n요청 수: {N}\n")
        print(f"[요청 수] {N}  [걸린 시간] {time.time() - t0:.0f}초")
        print("[실패로 끝냄] 다시 시도하지 않음. 깃허브가 실패를 알립니다.")
        sys.exit(1)
    print(f"[결측 {len(MISS)}개] 비워 두고 넘어간 것 (나중에 검토):", flush=True)
    for m in MISS:
        print(f"  - {m}", flush=True)
    if WARN:
        with open("경고.txt", "w") as f:
            f.write(f"자료수집_ '{mode}' 출처 {len(WARN)}개 접속 실패로 비움 ({NOW:%Y-%m-%d %H:%M} 서울)\n" + "\n".join(f"- {w}" for w in WARN) + f"\n요청 수: {N}\n")
    print(f"[끝] 요청 수 {N}, 걸린 시간 {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main()
