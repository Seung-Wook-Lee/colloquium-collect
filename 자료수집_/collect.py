"""자료 수집 → 구글 드라이브 '콜로키움 수집데이터/1_data' (단추 하나 실행의 1단계, 대표님 12/16 21:13)

언제: 대표님이 단추를 누를 때만 (자동 실행 없음). 누를 때마다 한국·미국을 한꺼번에.
무엇: 공통/날짜표.csv에 오늘까지 적힌 자료 가운데 드라이브(= 작업 사본)에 없는 것만 묻는다. 적힌 것이 없는 날(예: 일요일)은 바깥 요청 0번 (대표님 12/29 00:33).
      한투 가격·순매수는 장이 끝난 날만 받아 저장하므로 저장된 날은 다시 묻지 않는다 (대표님 12/28 01:36). 이틀 만에 누르면 이틀치가 채워진다.
      한투 밖 자료는 마지막 날부터 물어 그날을 새 값으로 덮어쓴다.
  한투: 한국 종목·ETF 일봉, 코스피200·코스피·코스닥, 미국 종목·ETF 일봉, S&P500·나스닥100·SOX·나스닥 종합·다우존스, 투자자 순매수(한투가 준 날짜 그대로)
  밖: FRED(10년물·2년물·하이일드·SOFR·IORB), Cboe(VIX·VIX3M·OVX·풋콜), CFTC, 공포와 탐욕, 야후(MOVE·러셀2000·USD/JPY),
      State Street(업종 ETF 6개 일별 상장 좌수·NAV),
      야후·미국 증권거래위원회·네이버(밸류 센터: 예상은 모든 종목 1번에, 재무제표는 발표한 기업만 → 밸류_재무.parquet)
  (처음 넣은 종목만 지난 가격을 야후에서 1번 받음, 대표님 12/28 00:48)

어디서 읽고 어디에 올리나 (물리적 길 하나)
  0. 사본 맞추기: 드라이브 1_data 목록 1번 → 깃허브 작업 사본(사본/, Actions 캐시)에 없거나 바뀐 파일만 받음
     (사본이 아예 없으면 받지 않고 멈춤 → 대표님 허락 뒤 단추 입력 '예'로 1번만 전부 받음)
  읽기: 그 사본만 읽음
  쓰기: 새 줄을 사본 파일(연·월·하루)에 붙여 → 그 파일만 드라이브 1_data에 올림 → 사본 목록(목록.json)에 드라이브 서명 적음
  합치기: 끝난 달 하루 파일 → 월 파일, 끝난 해 월 파일 → 연 파일 (올림 → 드라이브에서 다시 받아 줄 수·날짜 확인 → 그 뒤에 휴지통)

한투 요청 (한투 공식 코드 open-trading-api kis_auth.py와 같은 논리)
  - 모든 한투 요청은 한 곳(Kis.get)을 지나고, 한 번에 하나씩, 답을 받을 때마다 0.1초 쉰다 (공통/규칙.py once).
  - 다시 묻지 않는다. 한 번 묻고 안 되면 그 종목만 비우고(결측) 알린다. 종목별 순매수는 첫 거절에서 멈춘다.
  - 토큰은 공식 kis_auth.py처럼 저장해 만료 전까지 다시 쓴다 (대표님 12/22 00:31 "한투 API 기준 코드가 있는데 다 고쳐야지").
  - 미국은 종목마다 거래소를 적어 그 거래소에 1번만 묻는다.

모든 코드의 기본 (공통/규칙.py, 대표님 12/16 21:36): 어느 것도 다시 묻지 않음, 막힌 사이트는 그 실행에서 더 묻지 않고 나머지 계속,
  안 된 것은 출처·종목·까닭과 함께 모두 알림(경고.txt → 알림 PR #684), 받은 것은 올림.
  전체를 멈추는 것은 맨 처음 드라이브 목록이 안 될 때와 사본이 없을 때(대표님 허락 필요)뿐.
저장 모양 (1_data 그대로): Parquet 6칸 번호·기업이름·티커·날짜·항목·값
필요한 시크릿: KIS_APP_KEY, KIS_APP_SECRET, DRIVE_URL, DRIVE_TOKEN
"""
import base64
import io
import json
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "공통"))
import 규칙 as R  # noqa: E402

ROOT = "콜로키움 수집데이터"
FOLDER = f"{ROOT}/1_data"
COPY = sys.argv[1] if len(sys.argv) > 1 else "사본"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
PRICE = ["시가", "고가", "저가", "종가", "거래량"]
NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
TODAY = (NOW - pd.Timedelta(hours=6, minutes=30)).strftime("%Y-%m-%d")   # 날짜표의 하루는 한국 06:30에 시작 (그 전에는 전날 밤 미국 장과 발표가 아직 안 끝남)
CAL = R.calendar()   # 날짜표 {자료 이름: [(받을 날, 그날 나올 값의 날짜)]} (대표님 12/28 23:44)
KIS = "https://openapi.koreainvestment.com:9443"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
END = max(d for x in CAL.values() for d, _ in x)   # 날짜표의 마지막 날
DAILY = ("", "시장지표_", "move_배당_", "수급_")   # 매일 쌓는 자료 (합치기 대상)

# 종목 목록: 공통/유니버스.csv 한 줄이 종목 하나 (넣기 = 한 줄 더함, 빼기 = 그 줄 지움)
# 미국 종목 거래소 (한투 해외 시세 EXCD: NAS 나스닥 · NYS 뉴욕 · AMS 아멕스/NYSE Arca) — 적힌 거래소에 1번만 묻는다 (찔러보기 없음)
#   WMT: 2025-12-09 뉴욕 → 나스닥 이전. PLTR: 2024-11-26 나스닥 이전(SEC 8-K). HLT: 2026-11-05 나스닥 이전(SEC 8-A). SPYM: NYSE Arca(State Street) → AMS.
#   DRAM: Cboe BZX 상장(Roundhill), 한투에서는 AMS(아멕스) (대표님 12/16 21:58 "dram은 아맥스").
UNI = R.universe()
NAME = {x["티커"]: x["한글이름"] for x in UNI}
EXCH = {x["티커"]: x["거래소"] for x in UNI if x["거래소"]}
CIK = {x["티커"]: int(x["회사번호"]) for x in UNI if x["회사번호"]}
FIRST, PAST = set(), {}   # 처음 받는 종목, 야후가 준 {티커: 날마다 가격}
LASTQ, LASTDIV = {}, {}   # 드라이브에 있는 {티커: 마지막 분기 날짜}, {티커: 마지막 배당일 (없으면 마지막으로 받은 날)} → 그 뒤만 받음 (대표님 1/2 11:23)

# 비교용 ETF와 코스피 (12/14 센터 목록 때문에 더함, 10년치는 12/14 01:20에 채움). 섹터 ETF는 12/25에 유니버스로 옮김
NEW = [("시장", "코스피", "^KS11", "지수"),
       ("시장", "Invesco QQQ Trust", "QQQ", "NAS"),
       ("시장", "Invesco S&P 500 Equal Weight ETF", "RSP", "AMS"),
       ("시장", "SPDR Portfolio S&P 500 Growth ETF", "SPYG", "AMS"),
       ("시장", "SPDR Bloomberg 1-3 Month T-Bill ETF", "BIL", "AMS"),
       ("시장", "iShares Russell 1000 Growth ETF", "IWF", "AMS"),
       ("시장", "iShares Russell 1000 Value ETF", "IWD", "AMS"),
       ("시장", "Vanguard Mega Cap Growth ETF", "MGK", "AMS")]

CUR = ["창구"]
CHANGED = set()   # 이번에 드라이브에 올린 1_data 파일 (사본 목록 서명 고침)
SKIP = set()      # 사본 맞추기에서 못 받은 파일: 이번에는 쓰지 않음 (드라이브의 그 파일을 덮어쓰지 않게)


class Stop(Exception):
    """전체를 멈춤: 맨 처음 드라이브 목록이 안 될 때, 사본이 없을 때(대표님 허락 필요)뿐"""


def due(src, name, last, asked=None):
    """날짜표에 적힌 날이 됐고 그날 나올 값이 아직 없으면 받음 → 그 출처에 물어도 됨(R.OPEN). 월·분기 자료는 적힌 날마다 1번만 묻고(asked), 없으면 다음 적힌 날로 넘어감.
    단추를 며칠 안 눌렀으면 그사이 적힌 날을 한 번에 챙김"""
    hit = any((asked or "") < d <= TODAY and v > last for d, v in CAL.get(name, []))
    if hit:
        R.OPEN.add(src)
    return hit


def part(name, fn, *a):
    """덩어리 하나: 안 되면 그 덩어리만 비우고 알림, 나머지는 계속."""
    t = time.time()
    try:
        out = fn(*a)
    except R.Fail as e:
        R.alert(CUR[0], name, str(e))
        out = None
    except Exception as e:   # noqa: BLE001   코드·자료 모양 오류도 그 덩어리만 비우고 알림 (전체를 멈추지 않음)
        R.alert(CUR[0], name, f"코드 오류 {type(e).__name__}: {str(e)[:200]}")
        out = None
    print(f"[시간] {name} {time.time() - t:.1f}초", flush=True)
    return out


def need(cond, msg):
    """비어 있으면 알림(결측). 멈추지 않고, 다시 묻지 않는다."""
    if not cond:
        R.alert(CUR[0], msg, "빈 답")
    return bool(cond)


# ---------------- 드라이브 창구 ----------------
def drive(action, **kw):
    """드라이브 창구 요청 1번 (공통/규칙.once). 안 되면 R.Fail."""
    CUR[0] = "창구"
    r = R.once("창구", "POST", os.environ["DRIVE_URL"], data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
    try:
        out = r.json()
    except ValueError:
        R.refuse("창구", "JSON 아님")
        raise R.Fail(f"창구 {action}: JSON이 아닌 답 {r.text[:200]!r}")
    if not out.get("ok"):
        R.refuse("창구", out.get("error"))
        raise R.Fail(f"창구 {action} {kw.get('path', '')}: {out.get('error')}")
    if action == "get" and out.get("data"):
        R.count_get(len(out["data"]) * 3 // 4, kw.get("path", ""))
    return out


def to_bytes(df):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False, compression="zstd")
    return buf.getvalue()


def put_file(name, df):
    """드라이브 1_data에 올리고, 올라간 뒤에만 사본 파일을 씀 (사본과 드라이브가 어긋나지 않게). 안 되면 R.Fail."""
    b = to_bytes(df)
    drive("put", path=f"{FOLDER}/{name}", data=base64.b64encode(b).decode())
    open(os.path.join(COPY, name), "wb").write(b)
    CHANGED.add(name)


def get_drive(name):
    out = drive("get", path=f"{FOLDER}/{name}")
    if not out.get("found"):
        raise R.Fail(f"드라이브 자료 없음: {name}")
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


def closed_day(tz, end, name):
    """마감 시각(end)이 지난 가장 최근 거래일(날짜표). 이날까지만 받고 저장하므로, 저장된 날은 모두 확정된 값 → 다시 묻지 않음 (대표님 12/28 01:36)"""
    t = pd.Timestamp.now(tz=tz)
    d = t if t.strftime("%H:%M") >= end else t - pd.Timedelta(days=1)
    days = [v for _, v in CAL.get(name, [])]
    if days and days[0] <= f"{d:%Y-%m-%d}" and TODAY <= END:
        return max(v for v in days if v <= f"{d:%Y-%m-%d}")
    while d.weekday() > 4:   # 날짜표 앞뒤(2026년 12월 28일까지, 2028년부터)는 평일로
        d -= pd.Timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def next_day(d):
    return (pd.Timestamp(d) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")


def file_for(prefix, d, names):
    """날짜 d(YYYY-MM-DD)를 담는 1_data 파일 이름: 연 파일 → 월 파일 → 하루 파일 순서로 있는 것.
    없으면 합치기(merge_all)가 만들 모양 그대로: 끝난 해는 연 파일, 올해 끝난 달은 월 파일, 이번 달은 하루 파일
    (처음 받는 자료를 1번 채울 때 하루 파일이 수백 개 생기지 않게)."""
    for nm in (f"{prefix}{d[:4]}.parquet", f"{prefix}{d[:7]}.parquet"):
        if nm in names:
            return nm
    if d[:4] < TODAY[:4]:
        return f"{prefix}{d[:4]}.parquet"
    if d[:7] < TODAY[:7]:
        return f"{prefix}{d[:7]}.parquet"
    return f"{prefix}daily_{d.replace('-', '')}.parquet"


def save(kind, prefix, new, names):
    """new 줄을 날짜에 맞는 사본 파일(연·월·하루)에 넣고(같은 티커·항목·날짜는 새 값으로 덮어씀) 그 파일만 드라이브에 올린다."""
    if new is None or new.empty:   # 물었는데 빈 것은 물은 곳에서 이미 알림
        return 0
    new = new[COLS].copy()
    new["날짜"] = new["날짜"].astype(str).str[:10]
    new = new.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    jobs = []   # (파일 이름, 파일 전체, 넣은 줄)
    for nm, part_ in new.groupby(new["날짜"].map(lambda d: file_for(prefix, d, names))):
        if nm in SKIP:
            R.alert("창구", f"{kind} {nm}", f"사본 맞추기에서 못 받은 파일이라 덮어쓰지 않음 → 받은 {len(part_)}줄 이번엔 못 올림")
            continue
        old = read_copy(nm) if nm in names else None
        if old is not None:
            key = set(zip(part_["티커"].astype(str), part_["항목"], part_["날짜"]))
            old = old[[k not in key for k in zip(old["티커"].astype(str), old["항목"], old["날짜"])]]
        out = pd.concat([old, part_]) if old is not None else part_
        jobs.append((nm, out.sort_values(["번호", "티커", "날짜", "항목"]).reset_index(drop=True), part_))

    def up(job):
        """파일 하나 올리기"""
        nm, out, part_ = job
        try:
            put_file(nm, out)
            return True
        except R.Fail as e:
            R.alert("창구", f"{kind} {nm} 올리기", f"{e} → 받은 {len(part_)}줄 이번엔 못 올림")
            return False
    oks = [up(j) for j in jobs]   # 한 번에 하나씩
    total = 0
    for (nm, out, part_), ok in zip(jobs, oks):
        if ok:
            names.add(nm)
            total += len(part_)
            print(f"[{kind}] {nm} 올림: 넣은 줄 {len(part_)} (파일 전체 {len(out)}줄, 날짜 {part_['날짜'].min()}~{part_['날짜'].max()})", flush=True)
    print(f"[{kind}] 넣은 줄 합계 {total}", flush=True)
    return total


# ---------------- 한투 (공식 open-trading-api examples_llm/kis_auth.py와 같은 논리) ----------------
TOKEN_FILE = "한투토큰.bin"   # 작업 사본(Actions 캐시) 안. 공식 kis_auth.save_token처럼 토큰과 만료 시각을 저장 (KIS_APP_SECRET으로 암호화)


class Kis:
    """한투: 공식 kis_auth.py 그대로 — 저장한 토큰이 만료 전이면 다시 쓰고(read_token), 없거나 만료면 1번 받아 저장(auth·save_token).
    요청은 한 번에 하나(_url_fetch), 다음 쪽(tr_cont M·F)은 smart_sleep 0.1초 뒤 tr_cont "N"으로 (각 예시 파일, 최대 10쪽)."""

    def __init__(self):
        self.key, self.secret = os.environ["KIS_APP_KEY"], os.environ["KIS_APP_SECRET"]
        CUR[0] = "한투"
        # 공식 _base_headers
        self.base = {"Content-Type": "application/json", "Accept": "text/plain", "charset": "UTF-8", "User-Agent": UA["User-Agent"]}
        self.token = self.read_token()
        if self.token:
            print("[한투] 저장한 토큰 다시 씀 (공식 read_token: 만료 전)", flush=True)
            return
        p = {"grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret}
        r = R.token_once("POST", f"{KIS}/oauth2/tokenP", data=json.dumps(p), headers=dict(self.base))   # 공식 auth(). 접속이 안 되면 2분 쉬고 1번만 더 (토큰 발급에만)
        j = r.json()
        if not j.get("access_token"):
            R.refuse("한투", "토큰")
            raise R.Fail(f"한투 토큰 못 받음 {r.text[:200]!r}")
        self.token = j["access_token"]
        self.save_token(self.token, j.get("access_token_token_expired", ""))
        print(f"[한투] 토큰 새로 받아 저장 (만료 {j.get('access_token_token_expired', '?')})", flush=True)

    def _fernet(self):
        from cryptography.fernet import Fernet
        import hashlib
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(self.secret.encode()).digest()))

    def read_token(self):
        """공식 _read_token_file: 저장한 만료 시각 > 지금이면 그 토큰, 아니면 None"""
        try:
            d = json.loads(self._fernet().decrypt(open(os.path.join(COPY, TOKEN_FILE), "rb").read()))
            return d["token"] if d["valid-date"] > NOW.strftime("%Y-%m-%d %H:%M:%S") else None
        except Exception:
            return None

    def save_token(self, token, expired):
        """공식 save_token: 토큰과 만료 시각(valid-date) 저장"""
        try:
            open(os.path.join(COPY, TOKEN_FILE), "wb").write(
                self._fernet().encrypt(json.dumps({"token": token, "valid-date": expired}).encode()))
        except Exception as e:
            R.alert("한투", "토큰 저장", f"{type(e).__name__} → 다음 단추 때 새로 받음")

    def get(self, path, tr_id, params, what, pages=False, enough=None):
        """한투 요청 (공식 _url_fetch). 안 되면(접속·HTTP 오류·한투 거절) 그 종목만 비우고 알림, {}를 돌려줌.
        pages=True: 공식 예시처럼 답 머리 tr_cont가 M·F면 smart_sleep 뒤 tr_cont "N"으로 다음 쪽 (최대 10쪽), output2를 이어 붙임.
        enough(output2 목록)가 참이면 필요한 날짜까지 받았으므로 다음 쪽을 묻지 않음."""
        CUR[0] = "한투"
        out, tr_cont = None, ""
        for depth in range(10):   # 공식 max_depth = 10
            # 머리말: 공식 _getBaseHeader + _url_fetch(tr_id·custtype·tr_cont)
            h = {**self.base, "authorization": f"Bearer {self.token}", "appkey": self.key, "appsecret": self.secret,
                 "tr_id": tr_id, "custtype": "P", "tr_cont": tr_cont}
            try:
                r = R.once("한투", "GET", f"{KIS}{path}", headers=h, params=params)
                j = r.json()
            except (R.Fail, ValueError) as e:
                if "EGW0012" in str(e):   # 토큰이 무효·만료라는 답: 저장한 토큰을 지워 다음 실행에서 새로 받음
                    self.save_token("", "")
                R.alert("한투", what, str(e))
                return out or {}
            if j.get("rt_cd") != "0":
                R.refuse("한투", j.get("msg_cd"))   # 첫 거절에서 멈춤
                R.alert("한투", what, f"한투 거절 {tr_id} {j.get('msg_cd')} {j.get('msg1')}")
                return out or {}
            if out is None:
                out = j
            else:
                out["output2"] = (out.get("output2") or []) + (j.get("output2") or [])
            if not pages or r.headers.get("tr_cont") not in ("M", "F") or (enough and enough(out.get("output2") or [])):
                return out
            tr_cont = "N"
        return out


def older(key, beg):
    """다음 쪽이 필요 없는지: 받은 줄 가운데 가장 이른 날이 beg 이하이면 참"""
    return lambda rows: any(str(x.get(key) or "99999999") <= beg for x in rows)


def num(x):
    return float(str(x).replace(",", ""))


def ymd(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def kr_index(k, iscd, beg, end, what):
    """한국 지수 일봉 (FHKUP03500100). {YYYYMMDD: [시,고,저,종,거래량]}"""
    j = k.get("/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice", "FHKUP03500100", {
        "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": beg,
        "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D"}, what, pages=True, enough=older("stck_bsop_date", beg))
    ks = ("bstp_nmix_oprc", "bstp_nmix_hgpr", "bstp_nmix_lwpr", "bstp_nmix_prpr", "acml_vol")
    return {x["stck_bsop_date"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
            if x.get("stck_bsop_date") and beg <= x["stck_bsop_date"] <= end and str(x.get(ks[3])).strip() not in ("", "0")}


def us_daily(k, ex, tick, beg):
    """미국 종목 일봉 (HHDFS76240000): 가장 최근 날부터 거슬러 한 쪽 100일, beg까지 다음 쪽 (공식 예시)."""
    j = k.get("/uapi/overseas-price/v1/quotations/dailyprice", "HHDFS76240000", {
        "AUTH": "", "EXCD": ex, "SYMB": tick, "GUBN": "0", "BYMD": "", "MODP": "0"}, f"{tick}({ex})", pages=True, enough=older("xymd", beg))
    ks = ("open", "high", "low", "clos", "tvol")
    return {x["xymd"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
            if x.get("xymd") and str(x.get("clos")).strip() not in ("", "0", "0.0000")}


def rows_of(no, name, tick, data):
    return [(no, name, tick, ymd(d), PRICE[i], v[i]) for d, v in data.items() for i in range(5)]


KR_IDX = {"^KS200": "2001", "^KS11": "0001", "^KQ11": "1001"}   # 한투 지수 번호
US_IDX = {"^GSPC": "SPX", "^NDX": "NDX", "^SOX": "SOX", "^IXIC": "COMP", "^DJI": ".DJI"}   # 한투 해외지수 코드표 frgn_code.mst


def price_one(k, no, name, tick, mkt, since, fin):
    """한 종목 가격 1번: since부터 fin까지 (한국 일봉·지수는 구간으로, 미국 종목은 최근 100일 중 그 구간만)"""
    beg, end = since.replace("-", ""), fin.replace("-", "")
    if tick in KR_IDX:
        data = kr_index(k, KR_IDX[tick], beg, end, tick)
    elif tick in US_IDX:
        j = k.get("/uapi/overseas-price/v1/quotations/inquire-daily-chartprice", "FHKST03030100", {
            "FID_COND_MRKT_DIV_CODE": "N", "FID_INPUT_ISCD": US_IDX[tick],
            "FID_INPUT_DATE_1": beg, "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D"}, tick, pages=True, enough=older("stck_bsop_date", beg))
        ks = ("ovrs_nmix_oprc", "ovrs_nmix_hgpr", "ovrs_nmix_lwpr", "ovrs_nmix_prpr", "acml_vol")
        data = {x["stck_bsop_date"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
                if x.get("stck_bsop_date") and str(x.get(ks[3])).strip() not in ("", "0")}
    elif mkt == "한국":
        j = k.get("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": tick, "FID_INPUT_DATE_1": beg,
            "FID_INPUT_DATE_2": end, "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"}, f"{name}({tick})")
        ks = ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol")
        data = {x["stck_bsop_date"]: [num(x[c]) for c in ks] for x in j.get("output2") or []
                if x.get("stck_bsop_date") and str(x.get(ks[3])).strip() not in ("", "0")}
    else:
        ex = mkt if mkt in ("NAS", "NYS", "AMS") else EXCH.get(tick)
        if not need(ex, f"{name}({tick}) 거래소를 모름 (유니버스.csv)"):
            return []
        data = us_daily(k, ex, tick, beg)
    return rows_of(no, name, tick, {d: v for d, v in data.items() if beg <= d <= end})


def prices(k, uni, last, fin):
    """가격: 드라이브에 없는 날만 1번. uni의 맨 앞은 지수.
    ① 지수에 fin까지 있으면 새로 끝난 날이 없음 ② 없으면 지수만 1번 물어, 새 거래일이 없으면(휴장) 거기서 멈춤 ③ 새 거래일이 있으면 그날이 없는 종목만 1번씩"""
    idx, day, out = uni[0], last.get(uni[0][2], ""), []
    if day < fin:
        out = price_one(k, *idx, next_day(day) if day else fin, fin)
        day = max([x[3] for x in out], default=day)
    todo = [x for x in uni[1:] if last.get(x[2], "") < day]
    print(f"[한투] {idx[2]} 마지막 거래일 {day} · 그날이 없는 종목 {len(todo)}개만 물음", flush=True)
    since = lambda t: next_day(last[t]) if t in last else day   # noqa: E731   처음 보는 종목은 day 하루 (지난 가격은 야후가 채움)
    for x in todo:   # 한투 공식 kis_auth._url_fetch처럼 한 번에 하나: 답을 받은 뒤 다음 요청 (함께 보내면 "초당 거래건수 초과")
        if not R.room("한투", 1):
            break   # 막혔거나 한도 → 남은 종목은 다음 실행 때
        rows = price_one(k, *x, since(x[2]), day)
        out += rows if need(rows, f"{x[1]}({x[2]}) {since(x[2])}~{day} 가격") else []
    return pd.DataFrame(out, columns=COLS)


FLOW = {"frgn_ntby_tr_pbmn": "외국인 순매수(백만원)", "orgn_ntby_tr_pbmn": "기관 순매수(백만원)", "prsn_ntby_tr_pbmn": "개인 순매수(백만원)",
        "fund_ntby_tr_pbmn": "연기금 순매수(백만원)"}   # fund = 기금(연기금), 한투 공식 예시 chk_inquire_investor_daily_by_market.py 칸 이름
MKT_FLOW = (("코스피", "KOSPI", "0001", "KSP"), ("코스닥", "KOSDAQ", "1001", "KSQ"))


def flow_rows(no, name, tick, rows, since, day):
    """한투 투자자 순매수 줄 → 6칸 (since부터 day까지, 값이 비거나 모두 0인 줄은 결측으로 둠)"""
    out = []
    for x in ([rows] if isinstance(rows, dict) else (rows or [])):
        d = str(x.get("stck_bsop_date") or "")
        if len(d) != 8 or not since <= ymd(d) <= day:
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


def flows(k, kr, last, day):
    """투자자별 순매수(외국인·기관·개인·연기금): 드라이브에 day(마지막 거래일)가 없는 것만 1번씩, 없는 날부터 day까지.
    종목별은 한 번이라도 거절되면 거기서 멈춤 (대표님 12/28 01:36)"""
    end, out = day.replace("-", ""), []
    since = lambda t: next_day(last[t]) if t in last else day   # noqa: E731
    for name, tick, iscd, m in MKT_FLOW:   # 시장 전체 (FHPTJ04040000): 날짜1·날짜2 = 같은 날 (한투 공식 예시), 그날부터 거슬러 여러 날을 줌
        if last.get(tick, "") >= day or not R.room("한투", 1):
            continue
        j = k.get("/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market", "FHPTJ04040000", {
            "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": end,
            "FID_INPUT_ISCD_1": m, "FID_INPUT_DATE_2": end, "FID_INPUT_ISCD_2": iscd}, f"{name} 시장 순매수")
        rows = flow_rows("시장", name, tick, j.get("output") or j.get("output1"), since(tick), day)
        out += rows if need(rows, f"{name} 시장 순매수 {since(tick)}~{day}") else []
    todo = [x for x in kr if last.get(x[2], "") < day]
    for no, name, tick, _ in todo if R.room("한투", 1) else []:   # 종목마다 (FHPTJ04160001, day부터 거슬러 여러 날)
        j = k.get("/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily", "FHPTJ04160001", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": tick, "FID_INPUT_DATE_1": end,
            "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": ""}, f"{name}({tick}) 순매수", pages=True, enough=older("stck_bsop_date", since(tick).replace("-", "")))
        if not j:
            break   # 첫 거절에서 멈춤
        rows = flow_rows(no, name, tick, j.get("output2"), since(tick), day)
        out += rows if need(rows, f"{name}({tick}) 순매수 {since(tick)}~{day}") else []
    return pd.DataFrame(out, columns=COLS)


# ---------------- 시장 (센터 목록이 쓰는 것만) ----------------
def series_rows(name, tick, s, item, since):
    s = pd.to_numeric(pd.Series(s, dtype="object"), errors="coerce").dropna()
    return [("시장", name, tick, str(d)[:10], item, float(v)) for d, v in s.items() if str(d)[:10] >= since]


def m_fred(out, last):
    CUR[0] = "FRED"
    for sid, name in (("DGS10", "미국채 10년 금리"), ("DGS2", "미국채 2년 금리"), ("BAMLH0A0HYM2", "하이일드 스프레드"),
                      ("SOFR", "SOFR 담보 익일물 금리"), ("IORB", "지급준비금 이자율")):
        since = last.get(sid, TODAY)

        if not due("FRED", "금리", last.get(sid, "")):
            continue

        def one():
            # 공식 API (api.stlouisfed.org, 깃허브 비밀 FRED_KEY). 그래프 CSV 주소는 깃허브 컴퓨터에서 120초 동안 답이 없었음 (실행 49808550590)
            r = R.once("FRED", "GET", "https://api.stlouisfed.org/fred/series/observations", timeout=(10, 20),
                       params={"series_id": sid, "api_key": os.environ["FRED_KEY"], "file_type": "json", "observation_start": since})
            obs = r.json().get("observations") or []
            rows = series_rows(name, sid, pd.Series([o.get("value") for o in obs], index=[o.get("date") for o in obs], dtype="object"), "값", since)
            if need(rows, f"{sid} {since}~"):
                out.extend(rows)
        part(f"FRED {sid}", one)


def m_cboe(out, last):
    CUR[0] = "Cboe"
    for sym, name in (("VIX", "VIX 변동성 지수"), ("VIX3M", "VIX 3개월 변동성 지수"), ("OVX", "원유 변동성 지수")):
        since = last.get(sym, TODAY)
        if not due("Cboe", "시장 지표", last.get(sym, "")):
            continue

        def one():
            r = R.once("Cboe", "GET", f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv", headers=UA)
            d = pd.read_csv(io.StringIO(r.text))
            d.columns = [str(c).strip().upper() for c in d.columns]
            d.index = pd.to_datetime(d["DATE"]).dt.strftime("%Y-%m-%d")
            cols = [(c, it) for c, it in (("OPEN", "시가"), ("HIGH", "고가"), ("LOW", "저가"), ("CLOSE", "종가")) if c in d] or [(d.columns[-1], "종가")]
            n0 = len(out)
            for c, it in cols:
                out.extend(series_rows(name, sym, d[c], it, since))
            need(len(out) > n0, f"{sym} {since}~")
        part(f"Cboe {sym}", one)

    def cpce():   # 주식 풋콜 비율: 아직 없는 미국 거래일(날짜표)마다 파일 1번
        for day in [v for d, v in CAL["시장 지표"] if d <= TODAY and v > last.get("CPCE", "")]:
            try:
                r = R.once("Cboe", "GET", f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{day}_daily_options", headers=UA)
            except R.Fail as e:
                R.alert("Cboe", f"CPCE {day}", str(e))
                continue
            v = [x.get("value") for x in r.json().get("ratios", []) if "EQUITY" in str(x.get("name", "")).upper()]
            if need(v, f"CPCE {day} 주식 풋콜 칸"):
                out.extend(series_rows("주식 풋콜 비율", "CPCE", pd.Series({day: v[0]}), "값", day))
    if due("Cboe", "시장 지표", last.get("CPCE", "")):
        part("Cboe CPCE", cpce)


def m_cftc(out, last):
    CUR[0] = "CFTC"
    since = last.get("13874A", TODAY)
    r = R.once("CFTC", "GET", "https://publicreporting.cftc.gov/resource/gpe5-46if.json", headers=UA, params={
        "$where": f"cftc_contract_market_code='13874A' AND report_date_as_yyyy_mm_dd >= '{since}'",
        "$select": "report_date_as_yyyy_mm_dd,asset_mgr_positions_long,asset_mgr_positions_short",
        "$order": "report_date_as_yyyy_mm_dd"})
    d = pd.DataFrame(r.json())
    if need(len(d), f"CFTC {since}~ 보고"):
        d.index = pd.to_datetime(d["report_date_as_yyyy_mm_dd"]).dt.strftime("%Y-%m-%d")
        nm = "CFTC E-mini S&P500 자산운용사"
        out.extend(("시장", nm, "13874A", i, "매수 계약", float(v)) for i, v in d["asset_mgr_positions_long"].items())
        out.extend(("시장", nm, "13874A", i, "매도 계약", float(v)) for i, v in d["asset_mgr_positions_short"].items())


def us_closed():
    return closed_day("America/New_York", "16:30", "미국 주가")   # 미국 정규장이 끝나고 30분 뒤


def m_fg(out, last):
    CUR[0] = "공포와 탐욕"   # 매일 값은 CNN 공식 주소에서 (대표님 12/22 10:05, whit3rabbit 파일은 12/18에서 멈춤)
    since = last.get("CNN_FG", TODAY)
    r = R.once("공포와 탐욕", "GET", f"https://production.dataviz.cnn.io/index/fearandgreed/graphdata/{since}", headers=UA)
    h = r.json()["fear_and_greed_historical"]["data"]
    s = pd.Series([p["y"] for p in h], index=pd.to_datetime([p["x"] for p in h], unit="ms").strftime("%Y-%m-%d"))
    s = s[~s.index.duplicated(keep="last")]
    rows = series_rows("공포와 탐욕 지수", "CNN_FG", s[s.index <= us_closed()], "값", since)
    if need(rows, f"공포와 탐욕 {since}~"):
        out.extend(rows)


SSGA = (("XLP", "Consumer Staples Select Sector SPDR"), ("XLU", "Utilities Select Sector SPDR"), ("XLV", "Health Care Select Sector SPDR"),
        ("XLK", "Technology Select Sector SPDR"), ("XLY", "Consumer Discretionary Select Sector SPDR"),
        ("XLC", "Communication Services Select Sector SPDR"))


def m_ssga(out, last):
    """업종 ETF 일별 상장 좌수·NAV: State Street 공개 엑셀(navhist) 1번씩 → 6칸 (마켓 센터 '업종 ETF 자금 유입 정도')
    엑셀 4번째 줄부터 Date(dd-Mon-YYYY)·NAV·Shares Outstanding·Total Net Assets. 값이 '-'인 날은 비움."""
    CUR[0] = "SSGA"
    for tick, name in SSGA:
        since = last.get(tick, TODAY)
        if not due("SSGA", "업종 ETF 자금", last.get(tick, "")):
            continue

        def one():
            r = R.once("SSGA", "GET", f"https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-{tick.lower()}.xlsx",
                       headers=UA, allow_redirects=True)
            d = pd.read_excel(io.BytesIO(r.content), skiprows=3)
            d.columns = [str(c).strip() for c in d.columns]
            d.index = pd.to_datetime(d["Date"], format="%d-%b-%Y", errors="coerce").dt.strftime("%Y-%m-%d")
            d = d[d.index.notna()]
            n0 = len(out)
            out.extend(series_rows(name, tick, d["Shares Outstanding"], "상장 좌수", since))
            out.extend(series_rows(name, tick, d["NAV"], "NAV", since))
            need(len(out) > n0, f"SSGA {tick} {since}~")
        part(f"SSGA {tick}", one)


def m_jpy(out, last):
    """USD/JPY (야후 JPY=X) 종가 — 마켓 센터 위험 경고 '160 넘으면'. 최근 1달에서 마지막 날부터"""
    CUR[0] = "야후"
    since = last.get("JPY=X", TODAY)
    r = R.once("야후", "GET", "https://query1.finance.yahoo.com/v8/finance/chart/JPY=X", headers=UA,
               params={"range": "1mo", "interval": "1d"})
    res = (r.json().get("chart", {}).get("result") or [{}])[0]
    ts, cl = res.get("timestamp") or [], ((res.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
    s = pd.Series({pd.Timestamp(t, unit="s", tz="Asia/Tokyo").strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None}, dtype="object")
    s = s[s.index < pd.Timestamp.now(tz="Europe/London").strftime("%Y-%m-%d")]   # 야후 환율의 하루는 런던 자정에 끝남 → 끝난 날만
    rows = series_rows("USD/JPY", "JPY=X", s, "종가", since)
    if need(rows, f"JPY=X {since}~"):
        out.extend(rows)


def m_dxy(out, last):
    """미국 달러지수 (야후 DX-Y.NYB, ICE U.S. Dollar Index) 종가 — 마켓 센터 카드 (대표님 1/1 18:41). 달러엔과 같은 모양"""
    CUR[0] = "야후"
    since = last.get("DX-Y.NYB", TODAY)
    r = R.once("야후", "GET", "https://query1.finance.yahoo.com/v8/finance/chart/DX-Y.NYB", headers=UA,
               params={"range": "1mo", "interval": "1d"})
    res = (r.json().get("chart", {}).get("result") or [{}])[0]
    ts, cl = res.get("timestamp") or [], ((res.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
    s = pd.Series({pd.Timestamp(t, unit="s", tz="America/New_York").strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None}, dtype="object")
    s = s[s.index < pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d")]   # 끝난 날만
    rows = series_rows("미국 달러지수", "DX-Y.NYB", s, "종가", since)
    if need(rows, f"DX-Y.NYB {since}~"):
        out.extend(rows)


def market(last):
    """출처마다 따로: 하나가 안 되면 그 출처만 결측, 나머지는 계속. 날짜표에서 새 값이 나올 날이 된 지표만, 드라이브 마지막 날부터."""
    out = []
    m_fred(out, last)
    m_cboe(out, last)
    if due("CFTC", "CFTC 선물 포지션", last.get("13874A", "")):
        part("CFTC", m_cftc, out, last)
    if due("공포와 탐욕", "시장 지표", last.get("CNN_FG", "")):
        part("공포와 탐욕", m_fg, out, last)
    m_ssga(out, last)
    if due("야후", "엔·달러 환율", last.get("JPY=X", "")):
        part("야후 JPY=X", m_jpy, out, last)
    if due("야후", "엔·달러 환율", last.get("DX-Y.NYB", "")):
        part("야후 DX-Y.NYB", m_dxy, out, last)
    return pd.DataFrame(out, columns=COLS)


def move_rut(last):
    """MOVE(마켓 M06)·러셀2000(CTA 계산에 씀) 종가 → move_배당_ 파일, 마지막 날부터 (야후는 최근 1달을 줌)"""
    CUR[0] = "야후"
    out = []
    for tick, no, name in (("^MOVE", "X-MOVE", "ICE BofA MOVE Index"), ("^RUT", "X-RUT", "Russell 2000")):
        since = last.get(tick, TODAY)
        if not due("야후", "시장 지표", last.get(tick, "")):
            continue
        try:
            r = R.once("야후", "GET", f"https://query1.finance.yahoo.com/v8/finance/chart/{tick}", headers=UA, params={"range": "1mo", "interval": "1d"})
        except R.Fail as e:
            R.alert("야후", tick, str(e))
            continue
        res = (r.json().get("chart", {}).get("result") or [{}])[0]
        ts, cl = res.get("timestamp") or [], ((res.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
        s = {pd.Timestamp(t, unit="s", tz="America/New_York").strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None}
        rows = [(no, name, tick, d, "종가", float(v)) for d, v in s.items() if since <= d <= us_closed()]
        if need(rows, f"{tick} {since}~"):
            out += rows
    return pd.DataFrame(out, columns=COLS)


# ---------------- 밸류 센터 자료 (대표님 12/26): 기업 재무·분석가 예상·배당, ETF 구성·보수 → 1_data/밸류_재무.parquet 파일 하나
# 언제: 재무제표는 실적 발표 때만 바뀌므로 발표일이 지난 기업만 받음 (공개 코드 yfinance-cache와 같은 생각, 대표님 12/26 10:30 "자주 나오는 게 아닌데")
#   장이 열린 날마다 1번: 모든 종목의 올해·내년 이익 예상, 다음 발표일, 주식 수, ETF 보수·순자산을 야후에 한꺼번에
#   발표한 기업만 4번: 재무제표 여섯 장(한 번에) · 분기 예상 · 발표 결과 · 배당. 야후에 새 분기가 아직 없으면 미국 증권거래위원회 1번, 그래도 비면 발표 8일 뒤와 22일 뒤에 1번씩만 더
#   ETF는 날짜표에 적힌 분기 변경일에 1번: 구성·업종·배당 (미국 야후 2번, 한국 네이버 1번)
VAL = "밸류_재무.parquet"
VCOLS = COLS + ["글"]
YH = "https://query2.finance.yahoo.com"
# 항목 이름: (s 재무상태 = 그날 값 / f 손익·현금흐름 = 석 달 값, 야후 이름, 미국 증권거래위원회 이름)
FIN = {"매출": ("f", ["TotalRevenue"], ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"]),
       "영업이익": ("f", ["OperatingIncome", "TotalOperatingIncomeAsReported"], ["OperatingIncomeLoss"]),
       "순이익": ("f", ["NetIncomeCommonStockholders", "NetIncome"], ["NetIncomeLoss", "ProfitLoss"]),
       "주당이익": ("f", ["DilutedEPS"], ["EarningsPerShareDiluted"]),
       "이자": ("f", ["InterestExpense", "InterestExpenseNonOperating"], ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"]),
       "감가상각": ("f", ["DepreciationAndAmortization", "DepreciationAmortizationDepletion"],
                ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet"]),
       "영업현금": ("f", ["OperatingCashFlow"], ["NetCashProvidedByUsedInOperatingActivities"]),
       "설비투자": ("f", ["CapitalExpenditure"], ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"]),
       "자본": ("s", ["StockholdersEquity", "CommonStockEquity"],
              ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"]),
       "자산": ("s", ["TotalAssets"], ["Assets"]),
       "빚": ("s", ["TotalDebt"], []),
       "현금": ("s", ["CashCashEquivalentsAndShortTermInvestments", "CashAndCashEquivalents"], ["CashAndCashEquivalentsAtCarryingValue"]),
       "유동자산": ("s", ["CurrentAssets"], ["AssetsCurrent"]),
       "유동부채": ("s", ["CurrentLiabilities"], ["LiabilitiesCurrent"]),
       "소수주주": ("s", ["MinorityInterest"], ["MinorityInterest"]),
       "우선주 자본": ("s", ["PreferredStockEquity", "PreferredStock"], []),
       "주식수": ("s", ["OrdinarySharesNumber"], []),
       "우선주": ("s", ["PreferredSharesNumber"], [])}
# 야후가 매출·주당이익을 옛 이름으로 비워 줄 때가 있어 새 번호로도 함께 물음 (yfinance const.fundamentals_v2_fallback_keys)
CODE = {"TotalRevenue": "EQ2CG", "DilutedEPS": "EQ4P8"}
# 미국 증권거래위원회 회사 번호: 야후에 최근 분기 재무제표가 아직 없을 때만 씀


def ysym(t):
    return t + ".KS" if t[0].isdigit() else t


def yahoo(url, **params):
    """야후에 1번 물음. 접속 방식(쿠키·열쇠 말)은 공개 라이브러리 yfinance 그대로, 라이브러리가 속으로 하는 요청도 규칙을 지남(R.guard)"""
    from yfinance.data import YfData
    y = YfData()
    R.guard("야후 재무", y._session, cookie="fc.yahoo.com")
    if y._crumb and y._cookie is None:
        y._cookie = True   # 열쇠 말을 받았으면 쿠키도 이미 있음 → 물을 때마다 쿠키를 다시 받지 않음
    return y.get(url, params=params).json()


def sday(sec):
    return pd.Timestamp(sec, unit="s").strftime("%Y-%m-%d")


def val_quotes(ticks):
    """모든 종목을 1번에: 이익 예상, 다음 발표일, 주식 수, ETF 보수·순자산, 대만달러 환율 → {티커: [(날짜, 항목, 값, 글)]}"""
    back, out = {ysym(t): t for t in ticks}, {}
    for x in yahoo("https://query1.finance.yahoo.com/v7/finance/quote", symbols=",".join([*back, "TWD=X"]), formatted="false")["quoteResponse"]["result"]:
        if x["symbol"] == "TWD=X":
            out["TWD=X"] = [(TODAY, "환율", float(x["regularMarketPrice"]), "")]
            continue
        rows = [(TODAY, n, float(x[k]), "") for n, k in (("예상 올해", "epsCurrentYear"), ("예상 내년", "epsForward"), ("발행 주식수", "impliedSharesOutstanding"),
                                                         ("운용보수", "netExpenseRatio"), ("순자산", "netAssets")) if x.get(k) is not None]
        nxt = x.get("earningsTimestampStart")
        if nxt and sday(nxt) >= TODAY:
            rows.append((sday(nxt), "다음 발표일", float(bool(x.get("isEarningsDateEstimate"))), ""))
        out[back[x["symbol"]]] = rows
    return out


def val_fin(t):
    """재무제표 여섯 장(손익·현금흐름·재무상태 × 분기·연도)을 1번에. 최근 분기가 비면 미국 증권거래위원회 숫자로 채움"""
    want = {}
    for k, (_, tags, _) in FIN.items():
        for i, n in enumerate(tags):
            for pre, end, per in (("annual", "12M", "연도"), ("quarterly", "3M", "분기")):
                want[pre + n] = (per, k, 2 * i)
                if n in CODE:
                    want[f"{CODE[n]}_{end}"] = (per, k, 2 * i + 1)
    s, got = ysym(t), {}
    d = yahoo(f"{YH}/ws/fundamentals-timeseries/v1/finance/timeseries/{s}", symbol=s, type=",".join(want), period1=1483228800 if t in FIRST or t not in LASTQ else int((pd.Timestamp(LASTQ[t]) - pd.Timedelta(days=100)).timestamp()), period2=int(time.time()))   # 이미 있는 기업은 앞 분기 + 새 분기만
    for x in d["timeseries"]["result"]:
        for name in x.keys() & want.keys():
            per, k, order = want[name]
            for z in x[name] or []:
                v = z and (z.get("reportedValue") or z.get("restatedValue"))
                if v:
                    got.setdefault((per, k, z["asOfDate"]), []).append((order, float(v["raw"])))
    f = {k: min(v)[1] for k, v in got.items()}   # 이름이 여럿이면 앞 이름 먼저
    qs = [d_ for per, _, d_ in f if per == "분기"]
    if qs and t in CIK:
        last = max(qs)
        if ("분기", "순이익", last) not in f or ("분기", "자본", last) not in f:
            miss = [k for k in FIN if ("분기", k, last) not in f]
            f.update({("분기", k, last): v for k, v in (part(f"SEC {t}", val_sec, t, pd.Timestamp(last), miss) or {}).items()})
    return [(d_, f"{per} {k}", v, "") for (per, k, d_), v in f.items()]


def val_sec(t, end, miss):
    """야후에 빈 분기 값(miss)을 미국 증권거래위원회 공시 숫자로 채움. 분기 값이 없는 항목은 누적 값에서 앞 누적 값을 뺌."""
    if t not in CIK:
        return {}
    r = R.once("SEC", "GET", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK[t]:010d}.json", headers=UA)
    G, out = r.json()["facts"].get("us-gaap", {}), {}
    day = pd.Timestamp
    span = lambda z: (day(z["end"]) - day(z["start"])).days   # noqa: E731
    for k in miss:
        for tag in FIN[k][2]:
            z = [v for u in G.get(tag, {}).get("units", {}).values() for v in u]
            now = [v for v in z if abs((day(v["end"]) - end).days) <= 8]
            if not now:
                continue
            if FIN[k][0] == "s":
                out[k] = now[-1]["val"]
                break
            q = [v for v in now if 80 <= span(v) <= 100]
            if q:
                out[k] = q[-1]["val"]
                break
            long = max(now, key=span)
            before = [v for v in z if abs((day(v["start"]) - day(long["start"])).days) <= 3 and 80 <= span(long) - span(v) <= 100]
            if before:
                out[k] = long["val"] - before[-1]["val"]
                break
    if "설비투자" in out:
        out["설비투자"] = -out["설비투자"]
    return out


def val_div(t):
    """배당: 다섯 해 치 1번. 처음 받는 종목은 같은 1번에 2016년부터의 날마다 가격도 함께 받음"""
    past = ({"period1": 1451606400, "period2": int(time.time()), "interval": "1d"} if t in FIRST or t not in LASTDIV
            else {"period1": int(pd.Timestamp(LASTDIV[t]).timestamp()), "period2": int(time.time()), "interval": "3mo"})   # 이미 있는 종목은 마지막 배당일부터만
    d = yahoo(f"{YH}/v8/finance/chart/{ysym(t)}", events="div", **past)
    if t in FIRST:
        PAST[t] = d["chart"]["result"][0]
    return [(sday(x["date"]), "주당배당", float(x["amount"]), "") for x in ((d["chart"]["result"][0].get("events") or {}).get("dividends") or {}).values()]


def fill(U, names):
    """처음 받은 종목의 지난 가격(야후, 주식 나눔이 맞춰진 값)에서 드라이브에 없는 날만 채움. 한투가 막혀도 그대로 넣음 (대표님 12/28 00:48).
    한투와 겹치는 날의 종가가 2% 넘게 다르면 알리기만 함. 모두 올렸으면 True"""
    d = pd.concat([read_copy(n) for n in kind_files("", names)])
    d = d[(d["항목"] == "종가") & d["티커"].isin(list(PAST))]
    out = []
    for t, x in PAST.items():
        q = x["indicators"]["quote"][0]
        now = x["meta"]["currentTradingPeriod"]["regular"]   # 아직 끝나지 않은 장의 값은 뺌
        y = {sday(a): v for a, *v in zip(x["timestamp"], *(q[c] for c in ("open", "high", "low", "close", "volume")))
             if None not in v and (a < now["start"] or time.time() > now["end"])}
        have = d[d["티커"] == t].set_index("날짜")["값"]
        far = [a for a in have.index if a in y and a < TODAY and abs(y[a][3] / have[a] - 1) > .02]
        if far:
            R.alert("야후 재무", f"{t} 지난 가격", f"한투와 종가가 2% 넘게 다른 날 {len(far)}일 ({far[0]}) → 넣고 알림")
        data = {a.replace("-", ""): v for a, v in y.items() if a < TODAY and a not in have.index}
        c = [data[a][3] for a in sorted(data)]
        print(f"[지난 가격] {t} {len(data)}일 {min(data, default='-')}~{max(data, default='-')} · 하루 가장 큰 움직임 {max((abs(b / a - 1) for a, b in zip(c, c[1:])), default=0):.0%}", flush=True)
        out += rows_of(*U[t], t, data)
    bad = len(R.ALERTS)
    if out:
        R.LIMIT["창구"] += 45   # 새 종목을 넣은 이번만: 연·월·하루 파일 약 40개 올리기
        save("지난 가격", "", pd.DataFrame(out, columns=COLS), names)
    return len(R.ALERTS) == bad


def val_report(t):
    """분기 예상과 발표 결과 (2번)"""
    raw = lambda x: x.get("raw") if isinstance(x, dict) else x   # noqa: E731
    d = yahoo(f"{YH}/v10/finance/quoteSummary/{ysym(t)}", modules="earningsTrend,earningsHistory,defaultKeyStatistics", formatted="false")["quoteSummary"]["result"][0]
    out = []
    for x in (d.get("earningsTrend") or {}).get("trend", []):
        e = x.get("earningsEstimate") or {}
        n = {"0q": "이번 분기", "+1q": "다음 분기", "0y": "올해", "+1y": "내년"}.get(x["period"])
        if n and raw(e.get("avg")) is not None:
            out.append((TODAY, f"예상 {n}", float(raw(e["avg"])), ""))
        if x["period"] == "0y" and raw(e.get("yearAgoEps")) is not None:
            out.append((TODAY, "예상 지난해", float(raw(e["yearAgoEps"])), ""))
    end = raw((d.get("defaultKeyStatistics") or {}).get("lastFiscalYearEnd"))
    if end:
        out.append((sday(end), "회계연도 끝", 1.0, ""))
    import yfinance as yf
    D = yf.Ticker(ysym(t)).get_earnings_dates(limit=6)   # 다가올 발표일 최대 4개 + 지난 2분기 (지난 것은 드라이브에 쌓여 있음)
    hist = [(sday(raw(h["quarter"])), raw(h.get("epsEstimate")), raw(h.get("epsActual"))) for h in (d.get("earningsHistory") or {}).get("history", []) if h.get("quarter")]
    for i, r in (D[~D.index.duplicated()].iterrows() if D is not None else []):
        day, est, act = str(i)[:10], r["EPS Estimate"], r["Reported EPS"]
        if act != act and est == est and day < TODAY:   # 발표 결과가 비면 분기 결과 표에서, 같은 기준(예상이 거의 같음)일 때만 채움
            act = next((float(a) for q, e, a in hist if 5 <= (pd.Timestamp(day) - pd.Timestamp(q)).days <= 75 and e and a is not None and abs(e - est) <= .05 * abs(est)), act)
        out += [(day, n, float(v), "") for n, v in (("발표 예상", est), ("발표 이익", act)) if v == v]
    return out


def val_etf(t):
    """미국 ETF 구성·업종·섹터 P/E (1번)"""
    raw = lambda x: x.get("raw") if isinstance(x, dict) else x   # noqa: E731
    h = yahoo(f"{YH}/v10/finance/quoteSummary/{t}", modules="topHoldings", formatted="false")["quoteSummary"]["result"][0]["topHoldings"]
    out = [(TODAY, "구성", float(raw(x["holdingPercent"])) * 100, f"{x['holdingName']}|{x.get('symbol', '')}") for x in h.get("holdings") or []]
    out += [(TODAY, "업종", float(raw(v)) * 100, k) for x in h.get("sectorWeightings") or [] for k, v in x.items() if raw(v) and raw(v) > .005]
    eq = h.get("equityHoldings") or {}   # 야후는 거꾸로(이익 ÷ 주가) 줌
    out += [(TODAY, n, 1 / float(raw(eq[k])), "") for n, k in (("섹터 P/E", "priceToEarnings"), ("섹터 P/B", "priceToBook")) if raw(eq.get(k))]
    return out


def val_naver(t):
    """한국 ETF 구성·보수·배당: 네이버 증권 (야후에는 없음)"""
    d = R.once("네이버", "GET", f"https://m.stock.naver.com/api/stock/{t}/etfAnalysis", headers=UA).json()
    f = lambda v: float(str(v).strip("%").replace(",", ""))   # noqa: E731
    out = [(TODAY, "구성", f(x["etfWeight"]), f"{x['itemName']}|{x['itemCode'] or ''}")
           for x in d.get("etfTop10MajorConstituentAssets") or [] if x["etfWeight"] not in ("-", "", None)]
    out += [(TODAY, n, f(v), "") for n, v in (("운용보수", d.get("totalFee")), ("배당수익률", (d.get("dividend") or {}).get("dividendYieldTtm")),
                                              ("1년 배당", (d.get("dividend") or {}).get("dividendPerShareTtm"))) if v not in (None, "", "-")]
    out.append((TODAY, "순자산", float("nan"), f"{d['marketValue']}원"))
    return out


def val_merge(old, new):
    """새 줄을 옛 줄에 넣음. 재무·예상·발표·배당은 쌓고(같은 날짜는 새 값), 나머지(구성·보수·발표일 등)는 새 값으로 바꿈."""
    if old is None or not len(old):
        return new
    grow = ("분기 ", "연도 ", "예상 ", "발표 ", "주당배당")
    stack = new["항목"].str.startswith(grow)
    a = set(zip(new["티커"][stack], new["항목"][stack], new["날짜"][stack]))
    b = set(zip(new["티커"][~stack], new["항목"][~stack]))
    keep = [(t, k, d) not in a and (t, k) not in b for t, k, d in zip(old["티커"], old["항목"], old["날짜"])]
    return pd.concat([old[keep], new], ignore_index=True)


def val_due(old, u):
    """이번에 새로 받을 종목 → [(종목 줄, 실적 발표일)]. 처음 보는 종목은 바로.
    기업: 받은 뒤에 발표일이 지났으면 1번. 그때 새 분기 재무제표나 발표 결과가 비어 있었으면 발표 8일 뒤와 22일 뒤에 1번씩만 더.
    발표일을 야후가 안 주는 기업과 ETF: 날짜표에 적힌 날."""
    x = old if old is not None else pd.DataFrame(columns=VCOLS)
    last = lambda k: x[x["항목"] == k].groupby("티커")["날짜"].max().to_dict()   # noqa: E731
    got, nxt, said, have, day = last("받은 날"), last("다음 발표일"), last("발표 이익"), last("분기 자본"), last("실적일")
    plus = lambda d, n: (pd.Timestamp(d) + pd.Timedelta(days=n)).strftime("%Y-%m-%d")   # noqa: E731
    out = []
    for _, r in u.iterrows():
        t, e = str(r["티커"]), ""
        if t not in got:
            pass
        elif r["구분"] == "ETF":
            if not due("야후 재무", "ETF 구성", "", got[t]):
                continue
        elif got[t] <= nxt.get(t, "") < TODAY:
            e = nxt[t]
        elif got[t] > nxt.get(t, "") and due("야후 재무", f"실적 {NAME[t]}", "", plus(got[t], 30)):   # 지난 발표 뒤 야후가 다음 날짜를 안 준 기업
            e = max(d for d, _ in CAL[f"실적 {NAME[t]}"] if d <= TODAY)
        else:
            e = max(day.get(t, ""), said.get(t, ""))
            if not e or not any(got[t] < plus(e, n) <= TODAY for n in (8, 22)) or (have.get(t, "") >= plus(e, -100) and said.get(t, "") >= plus(e, -3)):
                continue
        out.append((r, e))
    return out


def values(u, names):
    """밸류 센터 자료를 새로 받아 밸류_재무.parquet에 넣고 올림"""
    CUR[0] = "야후 재무"
    if VAL in SKIP:
        raise R.Fail(f"{VAL}: 사본 맞추기에서 못 받아 이번엔 쓰지 않음")
    old = pd.read_parquet(os.path.join(COPY, VAL)) if VAL in names else None
    todo, U = val_due(old, u), {str(r["티커"]): (r["번호"], r["기업이름"]) for _, r in u.iterrows()}   # 다음 발표일을 새로 적기 전에 고름
    new, done = [], []
    add = lambda t, rows: new.extend((*U.get(t, ("시장", "대만달러")), t, *x) for x in rows)   # noqa: E731
    marks = set() if old is None else set(zip(old["티커"].astype(str), old["항목"]))
    if old is not None:
        g = lambda m: old[m].groupby(old["티커"].astype(str))["날짜"].max().to_dict()   # noqa: E731
        LASTQ.update(g(old["항목"].str.startswith("분기 ")))
        LASTDIV.update({**g(old["항목"] == "받은 날"), **g(old["항목"] == "주당배당")})
    FIRST.update(t for t in (str(r["티커"]) for r, _ in todo) if (t, "받은 날") not in marks)
    if todo:
        R.OPEN.update(("야후 재무", "SEC", "네이버"))
    if due("야후 재무", "이익 예상", max([] if old is None else old.loc[old["항목"] == "예상 올해", "날짜"], default="")) or FIRST:
        for t, rows in (part("밸류 한꺼번에", val_quotes, list(U)) or {}).items():
            add(t, rows)
    left = [str(r["티커"]) for r, _ in todo]   # 아직 묻지 않은 종목
    for r, e in todo:
        t, etf, kr = str(r["티커"]), r["구분"] == "ETF", r["시장"] == "한국"
        asks = [val_naver] if etf and kr else [val_etf, val_div] if etf else [val_fin, val_report, val_div]
        if t in FIRST:   # 처음 넣은 종목: 지난 가격도 받음. 앞 실행에서 이미 받은 것은 다시 받지 않음 (대표님 12/28 00:48)
            asks = [f for f in dict.fromkeys(asks + [val_div]) if (t, f"받음 {f.__name__}") not in marks]
        if not R.room("네이버" if val_naver in asks else "야후 재무", len(asks) + 4):
            break   # 막혔거나 한도 → 남은 종목은 묻지 않고 다음 실행 때
        left.remove(t)
        got = [part(f"밸류 {t}", f, t) for f in asks]
        for f, rows in zip(asks, got):
            add(t, (rows or []) + ([(TODAY, f"받음 {f.__name__}", 1.0, "")] if t in FIRST and rows is not None else []))
        if t not in FIRST or all(g is not None for g in got):   # 물은 종목은 안 된 것이 있어도 받은 날을 적음 → 발표 8일 뒤·22일 뒤에만 다시 (처음 넣은 종목은 덜 받은 것만 다음 실행 때)
            add(t, [(TODAY, "받은 날", 1.0, "")] + [(e, "실적일", 1.0, "")] * bool(e))
            done.append(t)
    new = [x for x in new if not (x[2] in left and x[4] == "다음 발표일")]   # 묻지 못한 종목은 지난 발표일을 그대로 두어 다음 실행 때 받음
    if PAST and not fill(U, names):   # 드라이브에 못 올린 날이 있으면 가격만 다음 실행 때 다시 1번 받음
        new = [x for x in new if not (x[2] in PAST and x[4] in ("받은 날", "받음 val_div"))]
    if not new:
        print("[밸류] 받을 날이 된 것이 없어 받지 않음", flush=True)
        return
    fresh = pd.DataFrame(new, columns=VCOLS).drop_duplicates(["티커", "항목", "날짜", "글"], keep="last")
    df = val_merge(old, fresh).sort_values(["번호", "티커", "항목", "날짜"], kind="stable").reset_index(drop=True)
    put_file(VAL, df)
    names.add(VAL)
    print(f"[밸류] 새로 받은 종목 {len(done)}개: {', '.join(done) or '없음 (발표한 기업 없음)'} (파일 전체 {len(df)}줄)", flush=True)


# ---------------- 예즈추 부장 산업분석 자료 (대표님 12/26 14:17): 공통/날짜표.csv에 적힌 날이 되면 받음. 적힌 날이 아니면 바깥 요청 0번
#   산업_보고.parquet  보고 글과 비교 주식 목록 (클로드가 씀, 코드는 읽기만)
#   산업_가격.parquet  비교 주식 종가 (유니버스에 없는 것만). 날짜표의 토요일마다 야후에 한꺼번에 1번
#   산업_지표.parquet  아래 IND·대만 월 매출·빅테크 투자·SEC 공시 값·삼성전자 외국인 소진율
IND_P, IND_V, IND_R = "산업_가격.parquet", "산업_지표.parquet", "산업_보고.parquet"
# 번호: (이름, 출처, 날짜표에 적힌 이름)
IND = {"A35CNO": ("전기장비 새 주문", "FRED", "공장 주문"), "A33CNO": ("건설기계 새 주문", "FRED", "공장 주문"), "A33CUO": ("건설기계 수주 잔고", "FRED", "공장 주문"),
       "CES2023800201": ("건설 인력", "FRED", "건설 인력"), "C30DC": ("데이터센터 건설비", "미국 통계국", "데이터센터 건설비"),
       "PCU334413334413": ("반도체 생산자물가", "FRED", "반도체 생산자물가"),
       "BAMLC0A4CBBB": ("회사채 BBB 가산 금리", "FRED", "회사채 가산 금리"), "BAMLC0A2CAA": ("회사채 AA 가산 금리", "FRED", "회사채 가산 금리")}
SINCE = "2024-07-01"   # 처음 받는 지표는 이날 여섯 달 앞(2024년)부터
TWM = {"2330": "TSMC", "3443": "글로벌유니칩", "6669": "위윈", "3231": "위스트론", "2382": "콴타", "2376": "기가바이트", "8210": "첸브로", "2059": "킹슬라이드"}   # 대만 월 매출
BIG = ("MSFT", "GOOGL", "AMZN", "META")
# 미국 증권거래위원회 공시에서 받는 값: 기업마다 1번에 모두. {값: (이름, 공시 항목, 나눌 수, 종류: 그날 값·석 달 값·쌓인 값)}
FACT = {"RPO": ("받아 둔 주문", "RevenueRemainingPerformanceObligation", 1e9, "그날"), "SH": ("희석 주식 수", "WeightedAverageNumberOfDilutedSharesOutstanding", 1e6, "석 달"),
        "BB": ("자사주 매입", "PaymentsForRepurchaseOfCommonStock", 1e9, "쌓임"), "DV": ("배당 지급", "PaymentsOfDividends", 1e9, "쌓임")}
SECF = {"CAT": ("RPO",), "AMZN": ("RPO",), "MSFT": ("RPO",), "GOOGL": ("RPO",), "MU": ("SH",), "AAPL": ("SH", "BB", "DV")}
# 일라이릴리 (대표님 12/26 15:00 아일랜드 수출·구글 검색, 15:19 미국 통계)
EU = {"300439": "아일랜드 살빼는 약 완제품 수출", "293719": "아일랜드 호르몬 원료 수출"}   # 유럽 통계청 Comext: 1번에 모두
EU_TO = {"WORLD": "전체", "US": "미국", "GB": "영국", "DE": "독일", "IT": "이탈리아", "FR": "프랑스", "BE": "벨기에", "ES": "스페인",
         "AU": "호주", "GR": "그리스", "PT": "포르투갈", "CZ": "체코", "KR": "한국", "JP": "일본"}
GT = (("KR", "마운자로"), ("JP", "マンジャロ"), ("US", "Zepbound"), ("US", "Foundayo"))   # 구글 트렌드 검색량: 네 검색어를 한 번에, 날짜표의 월요일마다 1번 (대표님 12/26 16:41)
FINQ = {"LLY": "일라이릴리"}   # 분기 매출·영업이익률 (SEC 공시 1번)
MD = {"MD_LLY": ("일라이릴리 처방", ("MOUNJ%", "ZEPBO%", "FOUNDA%")), "MD_NVO": ("노보 노디스크 처방", ("WEGOV%", "OZEMP%"))}   # 미국 메디케이드 분기 처방


def ind_fred(sid, last):
    since = f"{pd.Timestamp(last) - pd.DateOffset(months=6):%Y-%m-%d}"   # 지난 여섯 달은 고쳐 발표하므로 함께 덮어씀
    r = R.once("FRED", "GET", "https://api.stlouisfed.org/fred/series/observations", timeout=(10, 20),
               params={"series_id": sid, "api_key": os.environ["FRED_KEY"], "file_type": "json", "observation_start": since})
    return [(sid, o["date"], float(o["value"])) for o in r.json()["observations"] if o["value"] != "."]


def ind_c30(sid, last):
    """미국 통계국 건설 지출 표(엑셀)의 'Data center' 칸"""
    d = pd.read_excel(io.BytesIO(R.once("미국 통계국", "GET", "https://www.census.gov/construction/c30/xlsx/privsatime.xlsx", headers=UA).content), header=None)
    top = next(i for i in d.index if d.iat[i, 0] == "Date")
    col = next(c for c in d if str(d.at[top, c]).strip() == "Data center")
    out = []
    for m, v in zip(d.loc[top + 1:, 0], pd.to_numeric(d.loc[top + 1:, col], errors="coerce")):
        day = pd.to_datetime(str(m)[:6], format="%b-%y", errors="coerce")
        if day == day and v == v and day >= pd.Timestamp(last) - pd.DateOffset(months=6):
            out.append((sid, f"{day:%Y-%m-%d}", float(v)))
    return out


def ind_tw():
    """대만 증권거래소 공식 자료 1번에 전 회사: 그 달과 1년 전 같은 달 매출 (억 대만달러)"""
    out = []
    for x in R.once("대만 증권거래소", "GET", "https://openapi.twse.com.tw/v1/opendata/t187ap05_L", headers=UA).json():
        if x["公司代號"] in TWM:
            y, m = int(x["資料年月"][:-2]) + 1911, x["資料年月"][-2:]
            out += [("TW" + x["公司代號"], f"{y - k}-{m}-01", float(x[c]) / 1e5) for k, c in ((0, "營業收入-當月營收"), (1, "營業收入-去年當月營收"))]
    return out


def ind_sec(t):
    """미국 증권거래위원회 공시(그 기업의 모든 값 1번)에서 SECF에 적은 것만: 그날 값, 석 달 값, 회계연도 처음부터 쌓인 값은 앞 값을 빼 석 달 값으로"""
    g, out = R.once("SEC", "GET", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK[t]:010d}.json", headers=UA).json()["facts"]["us-gaap"], []
    for k in SECF[t]:
        _, tag, unit, kind = FACT[k]
        z = {(x.get("start", ""), x["end"]): x["val"] for u in g.get(tag, {}).get("units", {}).values() for x in u}   # 같은 기간은 나중 공시 값
        if kind != "그날":
            z = {(a, b): v - z.get((a, p), 0) for (a, b), v in z.items()
                 for p in [max((q for w, q in z if w == a and q < b), default="") if kind == "쌓임" else ""]
                 if 80 <= (pd.Timestamp(b) - pd.Timestamp(p or a)).days <= 100}
        if need(z, f"{NAME[t]} {FACT[k][0]}"):
            out += [(f"{k}_{t}", b, v / unit) for (_, b), v in sorted(z.items())]
    return out


def ind_frgn(k, day):
    """삼성전자 외국인 소진율(%): 한투 공식 inquire_price 1번"""
    j = k.get("/uapi/domestic-stock/v1/quotations/inquire-price", "FHKST01010100", {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": "005930"}, "삼성전자 외국인 소진율")
    v = (j.get("output") or {}).get("hts_frgn_ehrt")
    return [("FR_005930", day, num(v))] if v not in (None, "") else []


def ind_eu(last):
    """유럽 통계청 Comext: 아일랜드가 나라마다 보낸 수출 (금액 백만 유로, 원료는 무게 kg도). 지난 여섯 달은 고쳐 발표하므로 함께 덮어씀"""
    q = [("format", "JSON"), ("lang", "en"), ("freq", "M"), ("reporter", "IE"), ("flow", 2), ("sinceTimePeriod", f"{pd.Timestamp(last) - pd.DateOffset(months=6):%Y-%m}")]
    q += [("partner", c) for c in EU_TO] + [("product", p) for p in EU] + [("indicators", i) for i in ("VALUE_IN_EUROS", "QUANTITY_IN_100KG")]   # 여러 값은 같은 이름을 되풀이
    d = R.once("유럽 통계청", "GET", "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409", headers=UA, params=q).json()
    code = {k: {i: c for c, i in d["dimension"][k]["category"]["index"].items()} for k in d["id"]}
    out = []
    for k, v in d["value"].items():
        i, at = int(k), {}
        for dim, n in zip(reversed(d["id"]), reversed(d["size"])):   # 칸 번호 → 나라·품목·지표·달
            i, j = divmod(i, n)
            at[dim] = code[dim][j]
        kg = at["indicators"] == "QUANTITY_IN_100KG"
        if not kg or at["product"] == "293719":
            out.append((f"IE{at['product']}_{at['partner']}" + ("_KG" if kg else ""), f"{at['time']}-01", v * 100 if kg else v / 1e6))
    return out


def ind_gt():
    """구글 트렌드 검색량 (주마다, 네 검색어를 함께 물어 그중 5년 동안 가장 많았던 주 = 100). trendspy 1번 = 구글 요청 2번(받는 열쇠·자료, 규칙을 지남), 다시 묻지 않음.
    받을 때마다 100 기준이 바뀌어 5년치를 통째로 덮어씀"""
    from trendspy import Trends
    T = Trends(language="ko", tzs=-540, request_delay=0, max_retries=1)
    R.guard("구글 트렌드", T.session)
    d = T.interest_over_time([k for _, k in GT], timeframe="today 5-y", geo=[c for c, _ in GT])
    return [(f"GT_{c}_{k}", f"{i:%Y-%m-%d}", float(v)) for c, k in GT for i, v in d[k].items()]


def ind_md(last):
    """미국 메디케이드 약 처방(SDUD) 전국 합: 그 해 자료를 찾아 약 이름마다 1번 (분기 첫날에 적음). 그 해 자료가 아직 없으면 빈 답"""
    y = (pd.Timestamp(last) + pd.DateOffset(months=3)).year
    title, base = f"State Drug Utilization Data {y}", "https://data.medicaid.gov/api/1"
    hit = [x["identifier"] for x in R.once("메디케이드", "GET", f"{base}/search", params={"fulltext": title}).json()["results"].values() if x["title"] == title]
    if not hit:
        return []
    out = {}
    for key, (_, drugs) in MD.items():
        for nm in drugs:
            rs = R.once("메디케이드", "GET", f"{base}/datastore/query/{hit[0]}/0", params={
                "limit": 500, "properties[]": ["year", "quarter", "number_of_prescriptions"],
                "conditions[0][property]": "product_name", "conditions[0][value]": nm, "conditions[0][operator]": "like",
                "conditions[1][property]": "state", "conditions[1][value]": "XX", "conditions[1][operator]": "="}).json()["results"]
            if len(rs) >= 500:
                raise R.Fail(f"{nm} 답이 500줄을 넘음 → 잘린 값이라 쓰지 않음")
            for x in rs:
                d = f"{x['year']}-{int(x['quarter']) * 3 - 2:02d}-01"
                out[key, d] = out.get((key, d), 0.0) + float(x["number_of_prescriptions"] or 0)
    return [(k, d, v) for (k, d), v in out.items()]


def finq(g):
    """SEC companyfacts → 분기 매출·영업이익률. 4분기 = 한 해 − 1~3분기. 영업이익 = 매출 − 매출원가 − 연구개발비 − 판매관리비 (인수한 연구 비용은 뺌)"""
    def q(*tags):
        for tag in tags:
            if tag in g:
                x = pd.DataFrame(g[tag]["units"]["USD"]).dropna(subset=["frame"])
                x = x[x["frame"].str.fullmatch(r"CY\d{4}(Q\d)?")].drop_duplicates("frame", keep="last").set_index("frame")["val"]
                if len(x):
                    return x
        return pd.Series(dtype=float)
    parts = [q("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"), q("CostOfGoodsAndServicesSold", "CostOfRevenue"),
             q("ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost", "ResearchAndDevelopmentExpense"), q("SellingGeneralAndAdministrativeExpense")]
    out = []
    for s in parts:
        z = {}
        for y in sorted({int(k[2:6]) for k in s.index}):
            v = [s.get(f"CY{y}Q{i}") for i in (1, 2, 3)]
            if f"CY{y}Q4" in s:
                v.append(s[f"CY{y}Q4"])
            elif f"CY{y}" in s and all(a is not None for a in v):
                v.append(s[f"CY{y}"] - sum(v))
            z.update({f"{y}-{i * 3:02d}": a for i, a in enumerate(v, 1) if a is not None})
        out.append(pd.Series(z))
    d = pd.concat(out, axis=1, keys=["매출", "원가", "연구", "판관"]).dropna().sort_index()
    return d["매출"], (d["매출"] - d["원가"] - d["연구"] - d["판관"]) / d["매출"] * 100


def ind_finq(t):
    g = R.once("SEC", "GET", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK[t]:010d}.json", headers=UA).json()["facts"]["us-gaap"]
    rev, om = finq(g)
    end = lambda m: f"{pd.Period(m, 'M').end_time:%Y-%m-%d}"   # noqa: E731   분기 끝 날
    return [(f"Q_{t}_매출", end(m), v / 1e8) for m, v in rev.items()] + [(f"Q_{t}_이익률", end(m), round(v, 2)) for m, v in om.items()]


def ind_values(u, names, k=None, day=""):
    """월·분기 지표: 날짜표에서 때가 된 것만 받아 산업_지표에 이어 붙임. k·day = 한투와 한국 마지막 거래일 (삼성전자 외국인 소진율)"""
    if IND_V in SKIP:
        return   # 이번에 드라이브에서 못 받은 파일 (이미 알림): 묻지도 덮어쓰지도 않음
    old = read_copy(IND_V)
    v = old[old["항목"] == "값"]
    last, asked = v.groupby("티커")["날짜"].max().to_dict(), old[old["항목"] == "물어본 날"].set_index("티커")["날짜"].to_dict()
    name = {**{i: x[0] for i, x in IND.items()}, **{"TW" + i: n for i, n in TWM.items()}, "빅테크": "빅테크 4곳 투자", "FR_005930": "삼성전자 외국인 소진율",
            **{f"{x}_{t}": f"{NAME[t]} {FACT[x][0]}" for t in SECF for x in SECF[t]},
            **{f"IE{p}_{c}": f"{n} {i}" for p, n in EU.items() for c, i in EU_TO.items()}, **{f"IE293719_{c}_KG": f"아일랜드 호르몬 원료 무게 {i}" for c, i in EU_TO.items()},
            **{f"GT_{c}_{i}": f"구글 검색량 {i}" for c, i in GT}, **{i: x[0] for i, x in MD.items()},
            **{f"Q_{t}_{i}": f"분기 {i}" for t in FINQ for i in ("매출", "이익률")}}
    name["RPO_CAT"] = "캐터필러"   # 이미 쌓인 이름 그대로
    new, ask = [], []

    def get(key, src, fn, *a):
        CUR[0] = src
        if not R.room(src, 1):
            return   # 막혔거나 한도 → 묻지 않았으므로 물어본 날도 적지 않음
        rows = part(f"산업 {name.get(key, key)}", fn, *a)
        ask.append(key)   # 안 됐어도 물어본 날을 적어 날짜표의 다음 날까지 다시 묻지 않음
        new.extend(rows or [])
    if TODAY > END:
        R.alert("날짜표", "공통/날짜표.csv", "적힌 날이 모두 지남 → 새해 날짜를 넣어야 함")
    for sid, (_, src, cal) in IND.items():
        if due(src, cal, last.get(sid, ""), asked.get(sid)):
            get(sid, src, ind_fred if src == "FRED" else ind_c30, sid, last.get(sid, SINCE))
    if due("대만 증권거래소", "대만 월 매출", min(last.get("TW" + i, "") for i in TWM), asked.get("대만")):
        get("대만", "대만 증권거래소", ind_tw)
    if not {IND_P, IND_R} & SKIP and due("야후 재무", "비교 주식", "", asked.get("비교 주식")):
        get("비교 주식", "야후 재무", ind_prices, u, names)
    if VAL in names and VAL not in SKIP:   # 빅테크 투자: 밸류 센터가 이미 받은 값이라 요청 0번
        f = read_copy(VAL)
        cap = f[(f["항목"] == "분기 설비투자") & f["티커"].isin(BIG)].pivot_table(index="날짜", columns="티커", values="값").reindex(columns=BIG).dropna()
        new += [("빅테크", d, -x / 1e9) for d, x in cap.sum(axis=1).items() if d > last.get("빅테크", "")]
    if k is not None and last.get("FR_005930", "") < day:
        new += part("산업 삼성전자 외국인 소진율", ind_frgn, k, day) or []
    for t in SECF:
        if due("SEC", f"{NAME[t]} SEC 공시", min(last.get(f"{x}_{t}", "") for x in SECF[t]), asked.get(f"SEC_{t}")):
            get(f"SEC_{t}", "SEC", ind_sec, t)
    if due("유럽 통계청", "아일랜드 수출", last.get("IE300439_WORLD", ""), asked.get("유럽 통계청")):
        get("유럽 통계청", "유럽 통계청", ind_eu, last["IE300439_WORLD"])
    if due("구글 트렌드", "구글 검색량", "", asked.get("구글 트렌드")):
        get("구글 트렌드", "구글 트렌드", ind_gt)
    for t in FINQ:
        if due("SEC", f"{FINQ[t]} SEC 공시", last.get(f"Q_{t}_매출", ""), asked.get(f"Q_{t}")):
            get(f"Q_{t}", "SEC", ind_finq, t)
    if due("메디케이드", "메디케이드 처방", last.get("MD_LLY", ""), asked.get("메디케이드")):
        get("메디케이드", "메디케이드", ind_md, last["MD_LLY"])
    if not new and not ask:
        print("[산업] 지표: 받을 날이 된 것이 없어 받지 않음", flush=True)
        return
    rows = [("산업", name[t], t, d, "값", x) for t, d, x in new] + [("산업", name.get(i, i), i, TODAY, "물어본 날", 1.0) for i in ask]
    gt = {t for t, _, _ in new if t.startswith("GT_")}   # 검색량은 새 5년치로 통째로 바꿈
    ind_put(IND_V, old[~((old["항목"] == "물어본 날") & old["티커"].isin(ask)) & ~old["티커"].isin(gt)], rows, names)


def ind_prices(u, names):
    """비교 주식 종가: 야후에 한꺼번에 (20종목마다 1번)"""
    old, w = read_copy(IND_P), read_copy(IND_R)
    want = {}
    for g in w[w["항목"].str.startswith("주식 ")]["글"]:
        t, n = g.split("|")[:2]
        if t.split(".")[0] not in set(u["티커"].astype(str)):
            want[t] = n
    last = old.groupby("티커")["날짜"].max()
    new_t, old_t = sorted(t for t in want if t not in last), sorted(t for t in want if t in last)
    rows, ts = [], sorted(want)
    for grp, since in ((old_t, min((last[t] for t in old_t), default=TODAY)), (new_t, "2024-12-31")):   # 처음 보는 주식만 2024-12-31부터, 나머지는 마지막 날 뒤만 (대표님 1/2 11:21)
      gap = (pd.Timestamp(TODAY) - pd.Timestamp(since)).days
      rng = next(r for n, r in ((25, "1mo"), (80, "3mo"), (170, "6mo"), (350, "1y"), (720, "2y"), (9999, "5y")) if gap <= n)
      for i in range(0, len(grp), 20):
        for t, x in yahoo("https://query1.finance.yahoo.com/v8/finance/spark", symbols=",".join(grp[i:i + 20]), range=rng, interval="1d").items():
            s = {sday(a): float(c) for a, c in zip(x["timestamp"], x["close"]) if c and sday(a) >= "2024-12-31"}
            o = old[old["티커"] == t].set_index("날짜")["값"]
            both = sorted(set(s) & set(o.index))[:-1]
            k = pd.Series([s[d] / o[d] for d in both]).median() if both else 1.0
            if abs(k - 1) > .2:   # 주식을 나누거나 합친 회사: 옛 가격을 새 기준으로 맞춤
                old.loc[old["티커"] == t, "값"] *= k
            rows += [("산업", want[t], t, d, "종가", c) for d, c in s.items()]
    for t in set(ts) - {r[2] for r in rows}:
        R.alert("야후 재무", f"산업 {want[t]}({t})", "빈 답")
    ind_put(IND_P, old, rows, names)
    return []


def ind_put(name, old, rows, names):
    """옛 줄에 새 줄을 이어 붙임 (같은 티커·항목·날짜는 새 값)"""
    if name in SKIP:
        raise R.Fail(f"{name}: 사본 맞추기에서 못 받아 이번엔 쓰지 않음")
    df = pd.concat([old, pd.DataFrame(rows, columns=COLS)]).drop_duplicates(["티커", "항목", "날짜"], keep="last")
    put_file(name, df.sort_values(["티커", "항목", "날짜"]).reset_index(drop=True))
    names.add(name)
    seen = set(zip(old["티커"], old["항목"], old["날짜"]))
    print(f"[산업] {name}: 답 {len(rows)}줄, 그중 새 줄 {sum((r[2], r[4], r[3]) not in seen for r in rows)}줄 (전체 {len(df)}줄)", flush=True)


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
        raise R.Fail(f"합치기 확인 어긋남 {target}: 올린 {len(out)}줄 / 다시 받은 {len(back)}줄 → 휴지통 안 함 (자료 그대로)")
    for n in sources:
        drive("trash", path=f"{FOLDER}/{n}")   # 안 되면 R.Fail: 합친 파일과 남은 하루 파일이 겹쳐도 읽을 때 같은 날은 하나로 합쳐짐
        os.remove(os.path.join(COPY, n))
        names.discard(n)
    names.add(target)
    print(f"[합치기] {', '.join(sources)} → {target} ({len(out)}줄, {out['날짜'].min()}~{out['날짜'].max()}, 확인 맞음) · 합친 파일 휴지통", flush=True)


def merge_all(names):
    """끝난 달의 하루 파일 → 월 파일 (그 해 연 파일이 있으면 연 파일로), 끝난 해의 월 파일 → 연 파일."""
    month, year = NOW.strftime("%Y-%m"), NOW.strftime("%Y")

    def fit(src):
        """이번 실행에서 합칠 만큼만: 창구 한도에서 올리기·확인 2번과 끝 정리 몫 5번을 남김. 나머지는 다음 실행 때 (1월에 160번이 한꺼번에 몰리지 않게)"""
        return sorted(src)[:max(0, R.LIMIT["창구"] - R.N.get("창구", 0) - 7)]
    for prefix in DAILY:
        fs = kind_files(prefix, names)
        days = {}
        for n in fs:
            tail = n[len(prefix):-8]
            if tail.startswith("daily_") and f"{tail[6:10]}-{tail[10:12]}" < month:
                days.setdefault(f"{tail[6:10]}-{tail[10:12]}", []).append(n)
        for m, src in sorted(days.items()):
            target = f"{prefix}{m[:4]}.parquet" if f"{prefix}{m[:4]}.parquet" in names else f"{prefix}{m}.parquet"
            src = fit(src)
            if src and not set(src) & SKIP and target not in SKIP:
                part(f"합치기 {target}", merge_one, target, src, names)
        months = {}
        for n in kind_files(prefix, names):
            tail = n[len(prefix):-8]
            if len(tail) == 7 and tail[4] == "-" and tail[:4] < year:
                months.setdefault(tail[:4], []).append(n)
        for y, src in sorted(months.items()):
            src = fit(src)
            if src and not set(src) & SKIP and f"{prefix}{y}.parquet" not in SKIP:
                part(f"합치기 {prefix}{y}.parquet", merge_one, f"{prefix}{y}.parquet", src, names)


def sig(f):
    """드라이브 파일 서명 id|크기|고친 시각 — 사본과 같은지 가림"""
    return str(f.get("id") or "") + "|" + str(f.get("size") or "") + "|" + str(f.get("updated") or f.get("modified") or "")


def sync():
    """0. 사본 맞추기: 드라이브 1_data 목록 1번 → 사본에 없거나 바뀐 파일만 받음.
    목록이 안 되면 전체를 멈춤(무엇이 있는지 모르면 덮어쓸 위험). 파일 하나를 못 받으면 그 파일만 이번에 안 씀(SKIP) + 알림."""
    try:
        files = drive("list", path=FOLDER)["files"]
    except R.Fail as e:
        raise Stop(f"드라이브 1_data 목록을 못 받음 ({e}) → 아무것도 받거나 올리지 않고 멈춤")
    os.makedirs(COPY, exist_ok=True)
    man_p = os.path.join(COPY, "목록.json")
    man = json.load(open(man_p)) if os.path.exists(man_p) else {}
    keep = {f["name"]: sig(f) for f in files if f["name"].endswith(".parquet")}
    if not man:   # 사본이 없음(처음, 또는 깃허브 캐시가 7일 안 쓰여 지워짐) — 대표님 12/16 21:21 "알리고 허락 받은 뒤에 1번을 받습니다"
        size = sum(int(f.get("size") or 0) for f in files if f["name"].endswith(".parquet"))
        if os.environ.get("FULL") != "예":
            raise Stop(f"작업 사본이 없어 1_data 전부({len(keep)}개, {size / 1e6:.1f}MB) 받기가 필요합니다 → 받지 않고 멈춤. "
                       "대표님 허락 뒤 단추 입력 '사본 전부 받기 = 예'로 1번만 받습니다")
        R.GET_LIMIT[0] = max(R.GET_LIMIT[0], int(size * 1.2) + 1_000_000)
        R.LIMIT["창구"] = max(R.LIMIT["창구"], len(keep) + 60)
        R.alert("창구", "사본 전부 받기", f"대표님 허락(입력 '예')으로 1_data 전부 받음 ({len(keep)}개, {size / 1e6:.1f}MB)")
    got = 0
    for name, s_ in sorted(keep.items()):
        p = os.path.join(COPY, name)
        if os.path.exists(p) and man.get(name) == s_ and (s_ != "||" or "daily_" not in name):
            continue   # 사본과 같음
        try:
            out = get_drive_raw(name)
        except R.Fail as e:
            R.alert("창구", f"사본 맞추기 1_data/{name}", f"{e} → 이번엔 이 파일을 읽지도 덮어쓰지도 않음")
            SKIP.add(name)
            if os.path.exists(p):
                os.remove(p)
            man.pop(name, None)
            continue
        open(p, "wb").write(out)
        man[name] = s_
        got += 1
    man = {n: v for n, v in man.items() if n in keep}
    for n in copy_names() - set(keep):   # 드라이브에 없는 사본 파일은 지움 (목록에 안 적힌 것까지)
        os.remove(os.path.join(COPY, n))
    json.dump(man, open(man_p, "w"), ensure_ascii=False)
    print(f"[사본] 1_data {len(keep)}개 중 드라이브에서 받은 것 {got}개, 못 받은 것 {len(SKIP)}개 (나머지는 깃허브 사본)", flush=True)


def get_drive_raw(name):
    out = drive("get", path=f"{FOLDER}/{name}")
    if not out.get("found"):
        raise R.Fail(f"드라이브 자료 없음: {name}")
    return base64.b64decode(out["data"])


def fix_manifest():
    """올린 파일의 드라이브 서명을 사본 목록에 적어, 다음 사본 맞추기가 다시 받지 않게 한다.
    목록을 못 받으면 알림만 (다음 단추 때 그 파일들을 다시 받을 뿐, 자료는 맞음)."""
    if not CHANGED:
        return
    try:
        files = {f["name"]: f for f in drive("list", path=FOLDER)["files"]}
    except R.Fail as e:
        R.alert("창구", "사본 목록 서명 고치기", f"{e} → 다음 단추 때 올린 파일 {len(CHANGED)}개를 다시 받음")
        return
    man_p = os.path.join(COPY, "목록.json")
    man = json.load(open(man_p)) if os.path.exists(man_p) else {}
    for n in list(man):
        if n not in files:
            man.pop(n)
    for n in CHANGED:
        if n in files:
            man[n] = sig(files[n])
    json.dump(man, open(man_p, "w"), ensure_ascii=False)
    print(f"[사본] 목록 서명 고침 {len(CHANGED)}개", flush=True)


def main():
    t0 = time.time()
    try:
        t = time.time()
        sync()
        R.summary("0. 사본 맞추기", time.time() - t)
    except Stop as e:
        print(f"[멈춤] {e}", flush=True)
        with open("멈춤.txt", "w") as f:   # 깃허브가 이 글을 알림 PR #684에 올려 클로드에게 알림
            f.write(f"자료수집_ 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: {e}\n요청 수: {R.N}\n")
        R.summary("0. 사본 맞추기 (멈춤)", time.time() - t0)
        sys.exit(1)
    names = copy_names()
    uni_p = os.path.join(COPY, "유니버스50.parquet")
    if not os.path.exists(uni_p):
        open("멈춤.txt", "w").write(f"자료수집_ 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: 사본에 유니버스50.parquet 없음\n")
        sys.exit(1)
    u = pd.read_parquet(uni_p)
    # 공통/유니버스.csv와 다르면 드라이브 목록을 맞춤 (바뀐 때만 1번 올림). 뺀 종목의 지난 자료는 지우지 않음
    old, u = u, pd.DataFrame(UNI)[["번호", "기업이름", "티커", "시장", "구분"]]
    a, b = set(old["티커"].astype(str)), set(u["티커"])
    if not u.astype(str).equals(old[u.columns].astype(str).reset_index(drop=True)):
        try:
            put_file("유니버스50.parquet", u)
            print(f"[유니버스] 더함 {', '.join(sorted(b - a)) or '없음'} · 뺌 {', '.join(sorted(a - b)) or '없음'} → {len(u)}개", flush=True)
        except R.Fail as e:
            R.alert("창구", "유니버스50.parquet 올리기", str(e))
    allu = [(r["번호"], r["기업이름"], str(r["티커"]), r.get("시장", "")) for _, r in u.iterrows()]
    kr = [x for x in allu if x[3] == "한국"]
    kr_all = [("시장", "코스피", "^KS11", "지수"), ("시장", "^KS200", "^KS200", ""), ("시장", "코스닥", "^KQ11", "지수")] + kr   # 맨 앞 지수로 새 거래일이 있는지 봄
    us = [("시장", "^GSPC", "^GSPC", ""), ("시장", "^NDX", "^NDX", ""), ("시장", "필라델피아 반도체", "^SOX", ""), ("시장", "나스닥 종합", "^IXIC", ""), ("시장", "다우존스", "^DJI", "")] + [x for x in allu if x[3] != "한국"]
    us += [x for x in NEW if x[2] != "^KS11"]
    lp = last_dates("", names)
    kr_fin, us_fin = closed_day("Asia/Seoul", "20:00", "한국 주가·순매수"), us_closed()   # 한국거래소 애프터마켓(20:00)까지 끝난 뒤
    print(f"[시작] 서울 {NOW:%Y-%m-%d %H:%M} · 사본 1_data {len(names)}개 · 끝난 날: 한국 {kr_fin} · 미국 {us_fin}", flush=True)

    lf, new = last_dates("수급_", names), lp.get("^KS11", "") < kr_fin or lp.get("^GSPC", "") < us_fin
    miss = [x[2] for g in (kr_all, us) for x in g if lp.get(x[2], "") < lp.get(g[0][2], "")] + [t for t in [m[1] for m in MKT_FLOW] + [x[2] for x in kr] if lf.get(t, "") < lp.get("^KS11", "")]
    R.LIMIT["창구"] += 4 * max(0, (pd.Timestamp(kr_fin) - pd.Timestamp(lp.get("^KS11", kr_fin))).days)   # 며칠 만에 누르면 하루 파일 네 가지를 날수만큼 더 올림
    # 새로 끝난 거래일이 있거나, 장이 열린 날(날짜표)인데 앞 실행에서 빠진 것이 있을 때만 한투에 물음 (그 밖의 날은 토큰도 안 받음)
    k = None
    if new or miss and any(d == TODAY for n in ("한국 주가·순매수", "미국 주가") for d, _ in CAL.get(n, [])):
        R.OPEN.add("한투")
        k = part("한투 토큰", Kis)
    if k is not None:
        # 한국·미국 가격을 다 받은 뒤 한 번에 올림 (같은 날 파일을 두 번 올리지 않음)
        part("한투 가격(한국·미국)", lambda: save("가격", "", pd.concat([prices(k, kr_all, lp, kr_fin), prices(k, us, lp, us_fin)]), names))
        day = last_dates("", names)["^KS11"]   # 순매수도 이날까지만
        part("한투 순매수", lambda: save("순매수", "수급_", flows(k, kr, lf, day), names))
    lm = last_dates("시장지표_", names)
    part("시장 지표", lambda: save("시장", "시장지표_", market(lm), names))
    lv = last_dates("move_배당_", names)
    part("MOVE·러셀2000", lambda: save("MOVE·러셀2000", "move_배당_", move_rut(lv), names))
    part("밸류 센터 자료", values, u, names)
    part("산업 지표", ind_values, u, names, k, last_dates("", names).get("^KS11", ""))
    part("합치기", merge_all, names)
    fix_manifest()
    R.write_alerts("자료수집_", NOW)
    print(f"[끝] 실패 {len(R.ALERTS)}개(알림), 요청 수 {R.N}, 걸린 시간 {time.time() - t0:.0f}초", flush=True)
    R.summary("1. 자료 수집·합치기", time.time() - t0, f"실패 {len(R.ALERTS)}개는 알림 PR #684에")


if __name__ == "__main__":
    main()
