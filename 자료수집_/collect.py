"""자료 수집 → 구글 드라이브 '콜로키움 수집데이터/1_data' (단추 하나 실행의 1단계, 대표님 12/16 21:13)

언제: 대표님이 단추를 누를 때만 (자동 실행 없음). 누를 때마다 한국·미국을 한꺼번에.
무엇: 드라이브(= 작업 사본) 자료마다 마지막 날부터 오늘까지만 묻는다. 마지막 날은 새 값으로 덮어쓴다
      (그날 장 중에 눌렀으면 다음 누를 때 마감 값으로 바뀜). 이틀 만에 누르면 이틀치가 채워진다.
  한투: 한국 종목·ETF 일봉, 코스피200·코스피, 미국 종목·ETF 일봉, S&P500·나스닥100, 투자자 순매수(서울 15:40~24:00만)
  밖: FRED(10년물·하이일드), Cboe(VIX·VIX3M·OVX·풋콜), CFTC, 공포와 탐욕, 야후(MOVE·러셀2000)

어디서 읽고 어디에 올리나 (물리적 길 하나)
  읽기: 깃허브 작업 사본(사본/, 바로 앞 단계 build.py sync가 드라이브와 맞춤) — 드라이브에 다시 묻지 않음
  쓰기: 새 줄을 사본 파일(연·월·하루)에 붙여 → 그 파일만 드라이브 1_data에 올림 → 사본 목록(목록.json)에 드라이브 서명 적음
  합치기: 끝난 달 하루 파일 → 월 파일, 끝난 해 월 파일 → 연 파일 (올림 → 드라이브에서 다시 받아 줄 수·날짜 확인 → 그 뒤에 휴지통)

한투 요청 (한투 공식 코드 open-trading-api kis_auth.py와 같은 논리)
  - 모든 한투 요청은 한 곳(Kis.get)을 지나고, 직전 요청 시각부터 0.05초가 안 지났으면 모자란 만큼만 기다린다 (실전 초당 20건).
  - 다시 묻지 않는다. 한 번 묻고 안 되면 그 자료는 멈춤·결측으로 알린다.
  - 토큰은 드라이브에 저장해 24시간 다시 쓴다 (하루 1번 발급).
  - 미국은 종목마다 거래소를 적어 그 거래소에 1번만 묻는다.

모든 코드의 기본: 실패하면 에러 내고 멈춤(다시 시도 없음, 드라이브·밖 접속만 1번 더), 없는 자료는 비워 둠(결측).
저장 모양 (1_data 그대로): Parquet 6칸 번호·기업이름·티커·날짜·항목·값
필요한 시크릿: KIS_APP_KEY, KIS_APP_SECRET, DRIVE_URL, DRIVE_TOKEN
"""
import base64
import io
import json
import os
import sys
import threading
import time

import pandas as pd
import requests

ROOT = "콜로키움 수집데이터"
FOLDER = f"{ROOT}/1_data"
TOKEN_FILE = f"{ROOT}/한투토큰.json"   # ★ 이름은 대표님 허락 대기 (후보로 둔 이름)
COPY = sys.argv[1] if len(sys.argv) > 1 else "사본"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
PRICE = ["시가", "고가", "저가", "종가", "거래량"]
NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
TODAY = NOW.strftime("%Y-%m-%d")
KIS = "https://openapi.koreainvestment.com:9443"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
DAILY = ("", "시장지표_", "move_배당_", "수급_")   # 매일 쌓는 자료 (합치기 대상)

# 미국 종목 거래소 (한투 해외 시세 EXCD: NAS 나스닥 · NYS 뉴욕 · AMS 아멕스/NYSE Arca) — 거래소에 1번만 묻는다
EXCH = {"NVDA": "NAS", "AVGO": "NAS", "MRVL": "NAS", "MU": "NAS", "GOOGL": "NAS", "MSFT": "NAS", "META": "NAS",
        "AAPL": "NAS", "AMZN": "NAS", "TSLA": "NAS", "PLTR": "NAS", "QQQM": "NAS", "SOXQ": "NAS", "DRAM": "NAS",
        "SPCX": "NAS", "ANT": "NAS", "ORCL": "NYS", "TSM": "NYS", "JPM": "NYS", "BLK": "NYS", "MA": "NYS", "CB": "NYS",
        "JNJ": "NYS", "LLY": "NYS", "KO": "NYS", "WMT": "NYS", "HLT": "NYS", "CCL": "NYS", "SNOW": "NYS", "NEE": "NYS",
        "SPYM": "AMS"}

# 비교·업종 ETF와 코스피 (12/14 센터 목록 때문에 더함, 10년치는 12/14 01:20에 채움)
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
MISS = []      # 결측 목록 (대표님 12/14 01:37: 비면 비워 두고 나중에 검토)
WARN = []      # 출처 하나가 안 됨: 나머지는 계속, 경고.txt로 클로드에게 바로 알림 (대표님 12/15 04:55)
CHANGED = set()   # 이번에 드라이브에 올린 1_data 파일 (사본 목록 서명 고침)


class Stop(Exception):
    """접속이 안 됨: 멈춘다. (자료가 비어 있는 것은 멈추지 않는다 — need())"""


def ask(method, url, **kw):
    """드라이브 창구·한투 밖 출처: 접속 1번, 안 되면 딱 1번만 더, 그래도 안 되면 멈춤 (대표님 12/14 01:13). 한투는 Kis.get."""
    kw.setdefault("timeout", (20, 120))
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
    raise Stop(f"{CUR[0]} 2번 접속 모두 안 됨: {err}")


def part(name, fn, *a):
    """출처 하나: 안 되면 그 출처만 결측으로 비우고 넘어감, 나머지는 계속 (대표님 12/14 08:14~08:15).
    창구(드라이브)가 안 될 때만 전체를 멈춤."""
    t = time.time()
    try:
        out = fn(*a)
        print(f"[시간] {name} {time.time() - t:.1f}초", flush=True)
        return out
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


def to_bytes(df):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False, compression="zstd")
    return buf.getvalue()


def put_file(name, df):
    """사본 파일을 쓰고 같은 것을 드라이브 1_data에 올린다."""
    b = to_bytes(df)
    open(os.path.join(COPY, name), "wb").write(b)
    drive("put", path=f"{FOLDER}/{name}", data=base64.b64encode(b).decode())
    CHANGED.add(name)


def get_drive(name):
    out = drive("get", path=f"{FOLDER}/{name}")
    if not out.get("found"):
        raise Stop(f"드라이브 자료 없음: {name}")
    return pd.read_parquet(io.BytesIO(base64.b64decode(out["data"])))


def copy_names():
    return {n for n in os.listdir(COPY) if n.endswith(".parquet")}


def read_copy(name):
    d = pd.read_parquet(os.path.join(COPY, name))
    d["날짜"] = d["날짜"].astype(str).str[:10]
    return d


def kind_files(prefix, names):
    """그 자료의 파일들 (가격은 앞이름 없음 = 숫자나 daily_로 시작)"""
    if prefix:
        return sorted(n for n in names if n.startswith(prefix))
    return sorted(n for n in names if n[:1].isdigit() or n.startswith("daily_"))


def last_dates(prefix, names):
    """사본에서 자료(티커)마다 마지막 날짜 {티커: YYYY-MM-DD}"""
    fs = kind_files(prefix, names)
    if not fs:
        return {}
    d = pd.concat([read_copy(n)[["티커", "날짜"]] for n in fs])
    return d.groupby(d["티커"].astype(str))["날짜"].max().to_dict()


def since_of(last, ticks):
    """이 묶음의 시작일: 묶음 안 종목의 마지막 날 중 가장 이른 날 (그날은 덮어씀). 처음 보는 종목만 있으면 오늘."""
    ds = [last[t] for t in ticks if t in last]
    return min(ds) if ds else TODAY


def file_for(prefix, d, names):
    """날짜 d(YYYY-MM-DD)를 담는 1_data 파일 이름: 연 파일 → 월 파일 → 하루 파일 순서로 있는 것, 없으면 하루 파일."""
    for nm in (f"{prefix}{d[:4]}.parquet", f"{prefix}{d[:7]}.parquet"):
        if nm in names:
            return nm
    return f"{prefix}daily_{d.replace('-', '')}.parquet"


def save(kind, prefix, new, names):
    """new 줄을 날짜에 맞는 사본 파일(연·월·하루)에 넣고(같은 티커·항목·날짜는 새 값으로 덮어씀) 그 파일만 드라이브에 올린다."""
    if new is None or not need(not new.empty, f"{kind} 받은 줄 0"):
        return 0
    new = new[COLS].copy()
    new["날짜"] = new["날짜"].astype(str).str[:10]
    new = new.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    total = 0
    for nm, part_ in new.groupby(new["날짜"].map(lambda d: file_for(prefix, d, names))):
        old = read_copy(nm) if nm in names else None
        if old is not None:
            key = set(zip(part_["티커"].astype(str), part_["항목"], part_["날짜"]))
            old = old[[k not in key for k in zip(old["티커"].astype(str), old["항목"], old["날짜"])]]
        out = pd.concat([old, part_]) if old is not None else part_
        out = out.sort_values(["번호", "티커", "날짜", "항목"]).reset_index(drop=True)
        put_file(nm, out)
        names.add(nm)
        total += len(part_)
        print(f"[{kind}] {nm} 올림: 넣은 줄 {len(part_)} (파일 전체 {len(out)}줄, 날짜 {part_['날짜'].min()}~{part_['날짜'].max()})", flush=True)
    print(f"[{kind}] 넣은 줄 합계 {total}", flush=True)
    return total


def keep_since(df, last, default):
    """티커마다 그 티커의 마지막 날부터만 남긴다 (처음 보는 티커는 default부터)."""
    if df.empty:
        return df
    lo = df["티커"].astype(str).map(lambda t: last.get(t, default))
    return df[df["날짜"].astype(str).str[:10] >= lo]


# ---------------- 한투 (공식 open-trading-api kis_auth.py와 같은 논리) ----------------
class Kis:
    GAP = 0.05   # 실전투자 요청 사이 최소 간격 (공식 examples_llm/kis_auth.py 174줄 _smartSleep = 0.05)

    def __init__(self):
        self.key, self.secret = os.environ["KIS_APP_KEY"], os.environ["KIS_APP_SECRET"]
        self.lock, self.last = threading.Lock(), 0.0
        self.token = self.saved_token()
        if not self.token:
            self.new_token()

    def wait(self):
        """공식 _url_fetch: 직전 요청 시각부터 GAP이 안 지났으면 모자란 만큼만 기다린다 (자물쇠로 하나씩)."""
        with self.lock:
            gap = self.GAP - (time.monotonic() - self.last)
            if gap > 0:
                time.sleep(gap)
            self.last = time.monotonic()

    def saved_token(self):
        """드라이브에 저장한 토큰이 아직 10분 넘게 남았으면 다시 쓴다 (공식 read_token, 하루 1번 발급)."""
        out = drive("get", path=TOKEN_FILE)
        if not out.get("found"):
            return None
        j = json.loads(base64.b64decode(out["data"]).decode())
        left = pd.Timestamp(j["expires"]) - NOW
        if left > pd.Timedelta(minutes=10):
            print(f"[한투] 저장한 토큰 다시 씀 (남은 시간 {left})", flush=True)
            return j["token"]
        return None

    def new_token(self):
        CUR[0] = "한투"
        self.wait()
        N["한투"] = N.get("한투", 0) + 1
        r = S.post(f"{KIS}/oauth2/tokenP", timeout=(20, 120),
                   json={"grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret})
        j = r.json() if r.status_code == 200 else {}
        if not j.get("access_token"):
            raise Stop(f"한투 토큰 못 받음 HTTP {r.status_code} {r.text[:200]!r}")
        self.token = j["access_token"]
        exp = j.get("access_token_token_expired") or f"{NOW + pd.Timedelta(hours=23):%Y-%m-%d %H:%M:%S}"
        blob = json.dumps({"token": self.token, "expires": exp}).encode()
        drive("put", path=TOKEN_FILE, data=base64.b64encode(blob).decode())   # 공식 save_token
        print(f"[한투] 새 토큰 받음 (만료 {exp}), 드라이브에 저장", flush=True)

    def get(self, path, tr_id, params, what):
        """한투 요청 1번. 다시 묻지 않는다: HTTP 오류면 멈춤(그 자료 결측·경고), 한투 거절이면 그 종목만 결측."""
        CUR[0] = "한투"
        self.wait()
        N["한투"] = N.get("한투", 0) + 1
        h = {"authorization": f"Bearer {self.token}", "appkey": self.key, "appsecret": self.secret, "tr_id": tr_id, "custtype": "P"}
        try:
            r = S.get(f"{KIS}{path}", headers=h, params=params, timeout=(20, 120))
        except requests.RequestException as e:
            raise Stop(f"한투 접속 실패 {what}: {type(e).__name__}: {e}")
        if r.status_code != 200:
            raise Stop(f"한투 HTTP {r.status_code} {what}: {r.text[:200]!r}")
        j = r.json()
        if j.get("rt_cd") != "0":
            need(False, f"한투 거절 {what} {tr_id} {j.get('msg_cd')} {j.get('msg1')}")
            return {}
        return j


def num(x):
    return float(str(x).replace(",", ""))


def ymd(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def kr_index(k, iscd, beg, end, what):
    """한국 지수 일봉 (FHKUP03500100). {YYYYMMDD: [시,고,저,종,거래량]}"""
    j = k.get("/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice", "FHKUP03500100", {
        "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": beg,
        "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D"}, what)
    ks = ("bstp_nmix_oprc", "bstp_nmix_hgpr", "bstp_nmix_lwpr", "bstp_nmix_prpr", "acml_vol")
    return {x["stck_bsop_date"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
            if x.get("stck_bsop_date") and beg <= x["stck_bsop_date"] <= end and str(x.get(ks[3])).strip() not in ("", "0")}


def us_daily(k, ex, tick):
    """미국 종목 일봉 (HHDFS76240000): 가장 최근 날부터 거슬러 최대 100일."""
    j = k.get("/uapi/overseas-price/v1/quotations/dailyprice", "HHDFS76240000", {
        "AUTH": "", "EXCD": ex, "SYMB": tick, "GUBN": "0", "BYMD": "", "MODP": "0"}, f"{tick}({ex})")
    ks = ("open", "high", "low", "clos", "tvol")
    return {x["xymd"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
            if x.get("xymd") and str(x.get("clos")).strip() not in ("", "0", "0.0000")}


def rows_of(no, name, tick, data):
    return [(no, name, tick, ymd(d), PRICE[i], v[i]) for d, v in data.items() for i in range(5)]


def kr_today_multi(k, kr):
    """한국 종목 오늘 하루치: 관심종목(멀티종목) 시세 FHKST11300006 — 한 번에 최대 30종목 (공식 examples_llm/domestic_stock/intstock_multprice)."""
    out = []
    for i in range(0, len(kr), 30):
        grp = kr[i:i + 30]
        params = {}
        for n, (_, _, tick, _) in enumerate(grp, 1):
            params[f"FID_COND_MRKT_DIV_CODE_{n}"] = "J"
            params[f"FID_INPUT_ISCD_{n}"] = tick
        j = k.get("/uapi/domestic-stock/v1/quotations/intstock-multprice", "FHKST11300006", params, f"한국 멀티 시세 {len(grp)}종목")
        got = {str(x.get("inter_shrn_iscd")): x for x in j.get("output") or []}
        ks = ("inter2_oprc", "inter2_hgpr", "inter2_lwpr", "inter2_prpr", "acml_vol")
        for no, name, tick, _ in grp:
            x = got.get(tick)
            ok = x is not None and str(x.get("inter2_prpr")).strip() not in ("", "0") and str(x.get("inter2_oprc")).strip() not in ("", "0")
            if need(ok, f"{name}({tick}) 멀티 시세 오늘 값 없음"):
                out += rows_of(no, name, tick, {NOW.strftime("%Y%m%d"): [num(x[c]) for c in ks]})
    return out


def prices(k, uni, since):
    """가격: 종목마다 1번, since(드라이브 마지막 날)부터 오늘까지 한 번에. 한국 일봉·지수는 구간으로, 미국은 최근 100일 중 since부터."""
    beg, end = since.replace("-", ""), NOW.strftime("%Y%m%d")
    us_end = pd.Timestamp.now(tz="America/New_York").strftime("%Y%m%d")
    out = []
    if since == TODAY and NOW.strftime("%H:%M") >= "09:00":   # 오늘 하루만 채우면 한국 종목은 멀티 시세 1번 (빈 날이 있으면 종목별 일봉)
        kr = [x for x in uni if x[3] == "한국"]
        if kr:
            out += kr_today_multi(k, kr)
            uni = [x for x in uni if x[3] != "한국"]
    for no, name, tick, mkt in uni:
        if tick in ("^KS200", "^KS11"):
            data = kr_index(k, {"^KS200": "2001", "^KS11": "0001"}[tick], beg, end, tick)
        elif tick in ("^GSPC", "^NDX"):
            j = k.get("/uapi/overseas-price/v1/quotations/inquire-daily-chartprice", "FHKST03030100", {
                "FID_COND_MRKT_DIV_CODE": "N", "FID_INPUT_ISCD": {"^GSPC": "SPX", "^NDX": "NDX"}[tick],
                "FID_INPUT_DATE_1": beg, "FID_INPUT_DATE_2": us_end, "FID_PERIOD_DIV_CODE": "D"}, tick)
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
        else:
            ex = mkt if mkt in ("NAS", "NYS", "AMS") else EXCH.get(tick)
            if not need(ex, f"{name}({tick}) 거래소를 모름 (EXCH에 없음)"):
                continue
            data = {d: v for d, v in us_daily(k, ex, tick).items() if d >= beg}
        if need(data, f"{name}({tick}) {since}~ 가격"):
            out += rows_of(no, name, tick, data)
    return pd.DataFrame(out, columns=COLS)


FLOW = {"frgn_ntby_tr_pbmn": "외국인 순매수(백만원)", "orgn_ntby_tr_pbmn": "기관 순매수(백만원)", "prsn_ntby_tr_pbmn": "개인 순매수(백만원)"}
MKT_FLOW = (("코스피", "KOSPI", "0001", "KSP"), ("코스닥", "KOSDAQ", "1001", "KSQ"))


def flow_rows(no, name, tick, rows, since):
    """한투 투자자 순매수 줄 → 6칸 (since부터, 값이 비거나 모두 0인 줄은 결측으로 둠)"""
    out = []
    for x in ([rows] if isinstance(rows, dict) else (rows or [])):
        d = str(x.get("stck_bsop_date") or "")
        if len(d) != 8 or ymd(d) < since:
            continue
        v = {}
        for c, it in FLOW.items():
            try:
                v[it] = num(x.get(c))
            except (TypeError, ValueError):
                pass
        if v and any(a != 0 for a in v.values()):
            out += [(no, name, tick, ymd(d), it, a) for it, a in v.items()]
    return out


def flows(k, kr, since):
    """투자자별 순매수(외국인·기관·개인): 시장 전체(코스피·코스닥) + 한국 종목마다 1번, since부터 (한투 15:40~24:00에만 줌)"""
    beg, end = since.replace("-", ""), NOW.strftime("%Y%m%d")
    out = []
    for name, tick, iscd, m in MKT_FLOW:   # 시장 전체 (FHPTJ04040000)
        j = k.get("/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market", "FHPTJ04040000", {
            "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": beg,
            "FID_INPUT_ISCD_1": m, "FID_INPUT_DATE_2": end, "FID_INPUT_ISCD_2": iscd}, f"{name} 시장 순매수")
        rows = flow_rows("시장", name, tick, j.get("output") or j.get("output1"), since)
        if need(rows, f"{name} 시장 순매수 {since}~"):
            out += rows
    for no, name, tick, _ in kr:          # 종목마다 (FHPTJ04160001, 오늘부터 거슬러 여러 날)
        j = k.get("/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily", "FHPTJ04160001", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": tick, "FID_INPUT_DATE_1": end,
            "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": ""}, f"{name}({tick}) 순매수")
        rows = flow_rows(no, name, tick, j.get("output2"), since)
        if need(rows, f"{name}({tick}) 순매수 {since}~"):
            out += rows
    return pd.DataFrame(out, columns=COLS)


# ---------------- 시장 (센터 목록이 쓰는 것만) ----------------
def series_rows(name, tick, s, item, since):
    s = pd.to_numeric(pd.Series(s, dtype="object"), errors="coerce").dropna()
    return [("시장", name, tick, str(d)[:10], item, float(v)) for d, v in s.items() if str(d)[:10] >= since]


def m_fred(out, last):
    CUR[0] = "FRED"
    for sid, name in (("DGS10", "미국채 10년 금리"), ("BAMLH0A0HYM2", "하이일드 스프레드")):
        since = last.get(sid, TODAY)

        def one():
            r = ask("GET", "https://fred.stlouisfed.org/graph/fredgraph.csv", headers=UA, params={"id": sid, "cosd": since})
            d = pd.read_csv(io.StringIO(r.text))
            rows = series_rows(name, sid, pd.Series(d.iloc[:, 1].values, index=d.iloc[:, 0].astype(str)), "값", since)
            if need(rows, f"{sid} {since}~"):
                out.extend(rows)
        part(f"FRED {sid}", one)


def m_cboe(out, last):
    CUR[0] = "Cboe"
    vix_days = []
    for sym, name in (("VIX", "VIX 변동성 지수"), ("VIX3M", "VIX 3개월 변동성 지수"), ("OVX", "원유 변동성 지수")):
        since = last.get(sym, TODAY)

        def one():
            r = ask("GET", f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv", headers=UA)
            d = pd.read_csv(io.StringIO(r.text))
            d.columns = [str(c).strip().upper() for c in d.columns]
            d.index = pd.to_datetime(d["DATE"]).dt.strftime("%Y-%m-%d")
            cols = [(c, it) for c, it in (("OPEN", "시가"), ("HIGH", "고가"), ("LOW", "저가"), ("CLOSE", "종가")) if c in d] or [(d.columns[-1], "종가")]
            n0 = len(out)
            for c, it in cols:
                out.extend(series_rows(name, sym, d[c], it, since))
            need(len(out) > n0, f"{sym} {since}~")
            if sym == "VIX":
                vix_days.extend(sorted(i for i in d.index if i >= last.get("CPCE", TODAY)))
        part(f"Cboe {sym}", one)

    def cpce():   # 주식 풋콜 비율: 마지막 날부터 미국 거래일마다 파일 1번
        for day in vix_days:
            r = ask("GET", f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{day}_daily_options", headers=UA)
            v = [x.get("value") for x in r.json().get("ratios", []) if "EQUITY" in str(x.get("name", "")).upper()]
            if need(v, f"CPCE {day} 주식 풋콜 칸"):
                out.extend(series_rows("주식 풋콜 비율", "CPCE", pd.Series({day: v[0]}), "값", day))
    part("Cboe CPCE", cpce)


def m_cftc(out, last):
    CUR[0] = "CFTC"
    since = last.get("13874A", TODAY)
    r = ask("GET", "https://publicreporting.cftc.gov/resource/gpe5-46if.json", headers=UA, params={
        "$where": f"cftc_contract_market_code='13874A' AND report_date_as_yyyy_mm_dd >= '{since}'",
        "$select": "report_date_as_yyyy_mm_dd,asset_mgr_positions_long,asset_mgr_positions_short",
        "$order": "report_date_as_yyyy_mm_dd"})
    d = pd.DataFrame(r.json())
    if need(len(d), f"CFTC {since}~ 보고"):
        d.index = pd.to_datetime(d["report_date_as_yyyy_mm_dd"]).dt.strftime("%Y-%m-%d")
        nm = "CFTC E-mini S&P500 자산운용사"
        out.extend(("시장", nm, "13874A", i, "매수 계약", float(v)) for i, v in d["asset_mgr_positions_long"].items())
        out.extend(("시장", nm, "13874A", i, "매도 계약", float(v)) for i, v in d["asset_mgr_positions_short"].items())


def m_fg(out, last):
    CUR[0] = "whit3rabbit"   # 공포와 탐욕 (대표님 12/14 00:23 "그 사이트에서 가져와")
    since = last.get("CNN_FG", TODAY)
    r = ask("GET", "https://raw.githubusercontent.com/whit3rabbit/fear-greed-data/main/fear-greed.csv", headers=UA)
    d = pd.read_csv(io.StringIO(r.text))
    rows = series_rows("공포와 탐욕 지수", "CNN_FG", pd.Series(d["Fear Greed"].values, index=pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d")), "값", since)
    if need(rows, f"공포와 탐욕 {since}~"):
        out.extend(rows)


def market(last):
    """출처마다 따로: 하나가 안 되면 그 출처만 결측, 나머지는 계속. 지표마다 드라이브 마지막 날부터."""
    out = []
    m_fred(out, last)
    m_cboe(out, last)
    part("CFTC", m_cftc, out, last)
    part("공포와 탐욕", m_fg, out, last)
    return pd.DataFrame(out, columns=COLS)


def move_rut(last):
    """MOVE(마켓 M06)·러셀2000(CTA 계산에 씀) 종가 → move_배당_ 파일, 마지막 날부터 (야후는 최근 1달을 줌)"""
    CUR[0] = "야후"
    out = []
    for tick, no, name in (("^MOVE", "X-MOVE", "ICE BofA MOVE Index"), ("^RUT", "X-RUT", "Russell 2000")):
        since = last.get(tick, TODAY)
        try:
            r = ask("GET", f"https://query1.finance.yahoo.com/v8/finance/chart/{tick}", headers=UA, params={"range": "1mo", "interval": "1d"})
        except Stop as e:
            need(False, f"{tick} {e}")
            continue
        res = (r.json().get("chart", {}).get("result") or [{}])[0]
        ts, cl = res.get("timestamp") or [], ((res.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
        s = {pd.Timestamp(t, unit="s", tz="America/New_York").strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None}
        rows = [(no, name, tick, d, "종가", float(v)) for d, v in s.items() if d >= since]
        if need(rows, f"{tick} {since}~"):
            out += rows
    return pd.DataFrame(out, columns=COLS)


# ---------------- DB 관리: 끝난 달·해 합치기 ----------------
def merge_one(target, sources, names):
    """sources 파일들(+ 이미 있는 target)을 target 하나로: 올림 → 드라이브에서 다시 받아 줄 수·날짜 확인 → 그 뒤에 sources 휴지통.
    어긋나면 멈춤(휴지통 안 함, 자료 그대로)."""
    parts = [read_copy(n) for n in ([target] if target in names else []) + sources]
    d = pd.concat(parts)
    keys = d.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    out = keys.sort_values(["번호", "티커", "날짜", "항목"]).reset_index(drop=True)
    put_file(target, out)
    back = get_drive(target)
    back["날짜"] = back["날짜"].astype(str).str[:10]
    ok = (len(back) == len(out) and back.duplicated(["티커", "항목", "날짜"]).sum() == 0
          and back["날짜"].min() == out["날짜"].min() and back["날짜"].max() == out["날짜"].max())
    if not ok:
        raise Stop(f"합치기 확인 어긋남 {target}: 올린 {len(out)}줄 / 다시 받은 {len(back)}줄 → 휴지통 안 하고 멈춤")
    for n in sources:
        drive("trash", path=f"{FOLDER}/{n}")
        os.remove(os.path.join(COPY, n))
        names.discard(n)
    names.add(target)
    print(f"[합치기] {', '.join(sources)} → {target} ({len(out)}줄, {out['날짜'].min()}~{out['날짜'].max()}, 확인 맞음) · 합친 파일 휴지통", flush=True)


def merge_all(names):
    """끝난 달의 하루 파일 → 월 파일 (그 해 연 파일이 있으면 연 파일로), 끝난 해의 월 파일 → 연 파일."""
    month, year = NOW.strftime("%Y-%m"), NOW.strftime("%Y")
    for prefix in DAILY:
        fs = kind_files(prefix, names)
        days = {}
        for n in fs:
            tail = n[len(prefix):-8]
            if tail.startswith("daily_") and f"{tail[6:10]}-{tail[10:12]}" < month:
                days.setdefault(f"{tail[6:10]}-{tail[10:12]}", []).append(n)
        for m, src in sorted(days.items()):
            target = f"{prefix}{m[:4]}.parquet" if f"{prefix}{m[:4]}.parquet" in names else f"{prefix}{m}.parquet"
            merge_one(target, sorted(src), names)
        months = {}
        for n in kind_files(prefix, names):
            tail = n[len(prefix):-8]
            if len(tail) == 7 and tail[4] == "-" and tail[:4] < year:
                months.setdefault(tail[:4], []).append(n)
        for y, src in sorted(months.items()):
            merge_one(f"{prefix}{y}.parquet", sorted(src), names)


def fix_manifest():
    """올린 파일의 드라이브 서명(id|크기|고친 시각)을 사본 목록에 적어, 다음 사본 맞추기가 다시 받지 않게 한다 (build.py sync와 같은 서명)."""
    if not CHANGED:
        return
    files = {f["name"]: f for f in drive("list", path=FOLDER)["files"]}
    man_p = os.path.join(COPY, "목록.json")
    man = json.load(open(man_p)) if os.path.exists(man_p) else {}
    for n in list(man):
        if n not in files:
            man.pop(n)
    for n in CHANGED:
        f = files.get(n)
        if f:
            man[n] = str(f.get("id") or "") + "|" + str(f.get("size") or "") + "|" + str(f.get("updated") or f.get("modified") or "")
    json.dump(man, open(man_p, "w"), ensure_ascii=False)
    print(f"[사본] 목록 서명 고침 {len(CHANGED)}개", flush=True)


def main():
    t0 = time.time()
    try:
        names = copy_names()
        uni_p = os.path.join(COPY, "유니버스50.parquet")
        if not os.path.exists(uni_p):
            raise Stop("사본에 유니버스50.parquet 없음 (사본 맞추기가 먼저 돌아야 함)")
        u = pd.read_parquet(uni_p)
        allu = [(r["번호"], r["기업이름"], str(r["티커"]), r.get("시장", "")) for _, r in u.iterrows()]
        kr = [x for x in allu if x[3] == "한국"]
        kr_all = kr + [("시장", "^KS200", "^KS200", ""), ("시장", "코스피", "^KS11", "지수")]
        us = [x for x in allu if x[3] != "한국"] + [("시장", "^GSPC", "^GSPC", ""), ("시장", "^NDX", "^NDX", "")]
        us += [x for x in NEW if x[2] != "^KS11"]
        lp = last_dates("", names)
        kr_since, us_since = since_of(lp, [x[2] for x in kr_all]), since_of(lp, [x[2] for x in us])
        print(f"[시작] 서울 {NOW:%Y-%m-%d %H:%M} · 사본 1_data {len(names)}개 · 한국 {kr_since}부터 · 미국 {us_since}부터 (그날은 덮어씀)", flush=True)

        k = part("한투 토큰", Kis)
        if k is not None:
            part("한투 한국 가격", lambda: save("가격", "", prices(k, kr_all, kr_since), names))
            part("한투 미국 가격", lambda: save("가격", "", prices(k, us, us_since), names))
            if NOW.strftime("%H:%M") >= "15:40":   # 한투 순매수는 서울 15:40~24:00에만 줌 (12/14 00:00 OPSQ2001)
                lf = last_dates("수급_", names)
                part("한투 순매수", lambda: save("순매수", "수급_", flows(k, kr, since_of(lf, [x[2] for x in kr]) if lf else TODAY), names))
            else:
                need(False, f"순매수: 서울 {NOW:%H:%M}은 한투가 주지 않는 시간(15:40~24:00만) → 다음에 누를 때 채움")
        lm = last_dates("시장지표_", names)
        part("시장 지표", lambda: save("시장", "시장지표_", market(lm), names))
        lv = last_dates("move_배당_", names)
        part("MOVE·러셀2000", lambda: save("MOVE·러셀2000", "move_배당_", move_rut(lv), names))
        t = time.time()
        merge_all(names)
        print(f"[시간] 합치기 {time.time() - t:.1f}초", flush=True)
        fix_manifest()
    except Stop as e:
        print(f"[멈춤] {e}", flush=True)
        with open("멈춤.txt", "w") as f:   # 깃허브가 이 글을 알림 PR에 올려 클로드에게 알림 (대표님 12/14 01:13)
            f.write(f"자료수집_ 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: {e}\n요청 수: {N}\n")
        print(f"[요청 수] {N}  [걸린 시간] {time.time() - t0:.0f}초")
        print("[실패로 끝냄] 다시 시도하지 않음. 홈페이지는 만들지 않습니다.")
        sys.exit(1)
    print(f"[결측 {len(MISS)}개] 비워 두고 넘어간 것 (나중에 검토):", flush=True)
    for m in MISS:
        print(f"  - {m}", flush=True)
    if WARN:
        with open("경고.txt", "a") as f:
            f.write(f"자료수집_ 출처 {len(WARN)}개 안 되어 비움 ({NOW:%Y-%m-%d %H:%M} 서울)\n" + "\n".join(f"- {w}" for w in WARN) + f"\n요청 수: {N}\n")
    print(f"[끝] 요청 수 {N}, 걸린 시간 {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main()
