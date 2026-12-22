"""자료 수집 → 구글 드라이브 '콜로키움 수집데이터/1_data' (단추 하나 실행의 1단계, 대표님 12/16 21:13)

언제: 대표님이 단추를 누를 때만 (자동 실행 없음). 누를 때마다 한국·미국을 한꺼번에.
무엇: 드라이브(= 작업 사본) 자료마다 마지막 날부터 오늘까지만 묻는다. 마지막 날은 새 값으로 덮어쓴다
      (그날 장 중에 눌렀으면 다음 누를 때 마감 값으로 바뀜). 이틀 만에 누르면 이틀치가 채워진다.
  한투: 한국 종목·ETF 일봉, 코스피200·코스피, 미국 종목·ETF 일봉, S&P500·나스닥100, 투자자 순매수(한투가 준 날짜 그대로)
  밖: FRED(10년물·2년물·하이일드·SOFR·IORB), Cboe(VIX·VIX3M·OVX·풋콜), CFTC, 공포와 탐욕, 야후(MOVE·러셀2000·USD/JPY),
      State Street(업종 ETF 6개 일별 상장 좌수·NAV)
  처음 받는 자료(드라이브에 그 티커가 없음)는 출처가 주는 만큼 2016-01-01부터 1번 받음 (그 뒤로는 마지막 날부터)

어디서 읽고 어디에 올리나 (물리적 길 하나)
  0. 사본 맞추기: 드라이브 1_data 목록 1번 → 깃허브 작업 사본(사본/, Actions 캐시)에 없거나 바뀐 파일만 받음
     (사본이 아예 없으면 받지 않고 멈춤 → 대표님 허락 뒤 단추 입력 '예'로 1번만 전부 받음)
  읽기: 그 사본만 읽음
  쓰기: 새 줄을 사본 파일(연·월·하루)에 붙여 → 그 파일만 드라이브 1_data에 올림 → 사본 목록(목록.json)에 드라이브 서명 적음
  합치기: 끝난 달 하루 파일 → 월 파일, 끝난 해 월 파일 → 연 파일 (올림 → 드라이브에서 다시 받아 줄 수·날짜 확인 → 그 뒤에 휴지통)

한투 요청 (한투 공식 코드 open-trading-api kis_auth.py와 같은 논리)
  - 모든 한투 요청은 한 곳(Kis.get)을 지나고, 한 번에 하나씩 보낸다. 다음 쪽(tr_cont M·F)을 받기 전에만 smart_sleep 0.1초 (공식 그대로).
  - 다시 묻지 않는다. 한 번 묻고 안 되면 그 종목만 비우고(결측) 알린다.
  - 토큰은 공식 kis_auth.py처럼 저장해 만료 전까지 다시 쓴다 (대표님 12/22 00:31 "한투 API 기준 코드가 있는데 다 고쳐야지").
  - 미국은 종목마다 거래소를 적어 그 거래소에 1번만 묻는다.

모든 코드의 기본 (공통/규칙.py, 대표님 12/16 21:36): 어느 것도 다시 묻지 않음, 하나가 안 되면 그것만 비우고 나머지 계속,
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
TODAY = NOW.strftime("%Y-%m-%d")
START = "2016-01-01"   # 처음 받는 자료는 여기부터 1번 (1_data 10년치 시작과 같음)
KIS = "https://openapi.koreainvestment.com:9443"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
DAILY = ("", "시장지표_", "move_배당_", "수급_")   # 매일 쌓는 자료 (합치기 대상)

# 미국 종목 거래소 (한투 해외 시세 EXCD: NAS 나스닥 · NYS 뉴욕 · AMS 아멕스/NYSE Arca) — 적힌 거래소에 1번만 묻는다 (찔러보기 없음)
#   WMT: 2025-12-09 뉴욕 → 나스닥 이전. PLTR: 2024-11-26 나스닥 이전(SEC 8-K). SPYM: NYSE Arca(State Street) → AMS.
#   DRAM: Cboe BZX 상장(Roundhill), 한투에서는 AMS(아멕스) (대표님 12/16 21:58 "dram은 아맥스").
EXCH = {"NVDA": "NAS", "AVGO": "NAS", "MRVL": "NAS", "MU": "NAS", "GOOGL": "NAS", "MSFT": "NAS", "META": "NAS",
        "AAPL": "NAS", "AMZN": "NAS", "TSLA": "NAS", "PLTR": "NAS", "QQQM": "NAS", "SOXQ": "NAS", "WMT": "NAS",
        "SPCX": "NAS", "ANT": "NAS", "ORCL": "NYS", "TSM": "NYS", "JPM": "NYS", "BLK": "NYS", "MA": "NYS", "CB": "NYS",
        "JNJ": "NYS", "LLY": "NYS", "KO": "NYS", "HLT": "NYS", "CCL": "NYS", "SNOW": "NYS", "NEE": "NYS", "CAT": "NYS", "DRAM": "AMS",
        "SPYM": "AMS"}

# 비교·업종 ETF와 코스피 (12/14 센터 목록 때문에 더함, 10년치는 12/14 01:20에 채움)
UNI_ADD = [("U8-3", "Caterpillar Inc.", "CAT", "미국", "개별주")]   # 유니버스 54개 (한도 55)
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

CUR = ["창구"]
CHANGED = set()   # 이번에 드라이브에 올린 1_data 파일 (사본 목록 서명 고침)
SKIP = set()      # 사본 맞추기에서 못 받은 파일: 이번에는 쓰지 않음 (드라이브의 그 파일을 덮어쓰지 않게)


class Stop(Exception):
    """전체를 멈춤: 맨 처음 드라이브 목록이 안 될 때, 사본이 없을 때(대표님 허락 필요)뿐"""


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
        raise R.Fail(f"창구 {action}: JSON이 아닌 답 {r.text[:200]!r}")
    if not out.get("ok"):
        raise R.Fail(f"창구 {action} {kw.get('path', '')}: {out.get('error')}")
    if action == "get" and out.get("data"):
        R.count_get(len(out["data"]) * 3 // 4, kw.get("path", ""))
    return out


MANY_N, MANY_BYTES = 15, 8_000_000   # 창구 묶음 1번에 파일 15개·8MB까지 (앱스 스크립트 1회 6분 안에 끝나게)
PENDING = []   # 올릴 파일 (이름, 파일 전체, 넣은 줄, 자료 종류) — 다 받은 뒤 flush()가 묶어서 한 번에 올림


def drive_many(items, sizes=None):
    """창구 묶음 요청 (action 'many'): 여러 get·put을 MANY_N개·MANY_BYTES씩 묶어 1번에 보냄 (대표님 12/22 "고쳐. 지금").
    답은 items와 같은 순서의 [(성공 여부, 답 또는 까닭)]. 묶음 하나가 안 되면 그 묶음의 파일만 실패 (다시 묻지 않음)."""
    sizes = sizes or [len(it.get("data", "")) * 3 // 4 for it in items]
    groups, cur, cb = [], [], 0
    for i, n in enumerate(sizes):
        if cur and (len(cur) >= MANY_N or cb + n > MANY_BYTES):
            groups.append(cur)
            cur, cb = [], 0
        cur.append(i)
        cb += n
    if cur:
        groups.append(cur)
    res = [None] * len(items)
    for g in groups:
        CUR[0] = "창구"
        try:
            r = R.once("창구", "POST", os.environ["DRIVE_URL"], timeout=(20, 360),
                       data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": "many", "items": [items[i] for i in g]}))
            out = r.json()
            if not out.get("ok"):
                raise R.Fail(f"창구 many: {out.get('error')}")
            rs = out.get("results") or []
            if len(rs) != len(g):
                raise R.Fail(f"창구 many: 보낸 {len(g)}개 / 답 {len(rs)}개")
        except (R.Fail, ValueError) as e:
            for i in g:
                res[i] = (False, f"{e}")
            continue
        for i, o in zip(g, rs):
            if not o.get("ok"):
                res[i] = (False, f"창구 {items[i]['action']} {items[i]['path']}: {o.get('error')}")
            elif items[i]["action"] == "get" and not o.get("found"):
                res[i] = (False, f"드라이브 자료 없음: {items[i]['path']}")
            else:
                if items[i]["action"] == "get":
                    try:
                        R.count_get(len(o.get("data", "")) * 3 // 4, items[i]["path"])
                    except R.Fail as e:
                        res[i] = (False, f"{e}")
                        continue
                res[i] = (True, o)
    return res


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


def has_item(prefix, item, names):
    """사본의 그 자료 파일들에 그 항목이 한 줄이라도 있나"""
    return any((read_copy(n)["항목"] == item).any() for n in kind_files(prefix, names))


def since_of(last, ticks):
    """이 묶음의 시작일: 묶음 안 종목의 마지막 날 중 가장 이른 날 (그날은 덮어씀). 처음 보는 종목만 있으면 오늘."""
    ds = [last[t] for t in ticks if t in last]
    return min(ds) if ds else TODAY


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
    if new is None or not need(not new.empty, f"{kind} 받은 줄 0"):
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

    PENDING.extend((nm, out, part_, kind) for nm, out, part_ in jobs)   # 올리기는 flush()가 모아서 한 번에
    print(f"[{kind}] 올릴 파일 {len(jobs)}개 · 넣을 줄 {sum(len(j[2]) for j in jobs)} (다 받은 뒤 묶어서 올림)", flush=True)
    return sum(len(j[2]) for j in jobs)


def flush(names):
    """save()가 모은 파일을 창구 묶음 요청으로 올림. 올라간 파일만 사본에 씀 (사본과 드라이브가 어긋나지 않게)."""
    if not PENDING:
        return
    bs = [to_bytes(out) for _, out, _, _ in PENDING]
    res = drive_many([{"action": "put", "path": f"{FOLDER}/{nm}", "data": base64.b64encode(b).decode()} for (nm, _, _, _), b in zip(PENDING, bs)],
                     [len(b) for b in bs])
    total = 0
    for (nm, out, part_, kind), b, (ok, o) in zip(PENDING, bs, res):
        if not ok:
            R.alert("창구", f"{kind} {nm} 올리기", f"{o} → 받은 {len(part_)}줄 이번엔 못 올림")
            continue
        open(os.path.join(COPY, nm), "wb").write(b)
        CHANGED.add(nm)
        names.add(nm)
        total += len(part_)
        print(f"[{kind}] {nm} 올림: 넣은 줄 {len(part_)} (파일 전체 {len(out)}줄, 날짜 {part_['날짜'].min()}~{part_['날짜'].max()})", flush=True)
    print(f"[올리기] 파일 {len(PENDING)}개 중 {sum(1 for ok, _ in res if ok)}개 올림 · 넣은 줄 {total}", flush=True)
    PENDING.clear()


def keep_since(df, last, default):
    """티커마다 그 티커의 마지막 날부터만 남긴다 (처음 보는 티커는 default부터)."""
    if df.empty:
        return df
    lo = df["티커"].astype(str).map(lambda t: last.get(t, default))
    return df[df["날짜"].astype(str).str[:10] >= lo]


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
        r = R.once("한투", "POST", f"{KIS}/oauth2/tokenP", data=json.dumps(p), headers=dict(self.base))   # 공식 auth()
        j = r.json()
        if not j.get("access_token"):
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
                R.alert("한투", what, str(e))
                return out or {}
            if j.get("rt_cd") != "0":
                R.alert("한투", what, f"한투 거절 {tr_id} {j.get('msg_cd')} {j.get('msg1')}")
                return out or {}
            if out is None:
                out = j
            else:
                out["output2"] = (out.get("output2") or []) + (j.get("output2") or [])
            if not pages or r.headers.get("tr_cont") not in ("M", "F") or (enough and enough(out.get("output2") or [])):
                return out
            R.smart_sleep()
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
    def one(no, name, tick, mkt):
        if tick in ("^KS200", "^KS11"):
            data = kr_index(k, {"^KS200": "2001", "^KS11": "0001"}[tick], beg, end, tick)
        elif tick in ("^GSPC", "^NDX"):
            j = k.get("/uapi/overseas-price/v1/quotations/inquire-daily-chartprice", "FHKST03030100", {
                "FID_COND_MRKT_DIV_CODE": "N", "FID_INPUT_ISCD": {"^GSPC": "SPX", "^NDX": "NDX"}[tick],
                "FID_INPUT_DATE_1": beg, "FID_INPUT_DATE_2": us_end, "FID_PERIOD_DIV_CODE": "D"}, tick, pages=True, enough=older("stck_bsop_date", beg))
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
                return []
            data = {d: v for d, v in us_daily(k, ex, tick, beg).items() if d >= beg}
        return rows_of(no, name, tick, data) if need(data, f"{name}({tick}) {since}~ 가격") else []
    for x in uni:   # 한투 공식 kis_auth._url_fetch처럼 한 번에 하나: 답을 받은 뒤 다음 요청 (함께 보내면 "초당 거래건수 초과")
        out += one(*x)
    return pd.DataFrame(out, columns=COLS)


FLOW = {"frgn_ntby_tr_pbmn": "외국인 순매수(백만원)", "orgn_ntby_tr_pbmn": "기관 순매수(백만원)", "prsn_ntby_tr_pbmn": "개인 순매수(백만원)",
        "fund_ntby_tr_pbmn": "연기금 순매수(백만원)"}   # fund = 기금(연기금), 한투 공식 예시 chk_inquire_investor_daily_by_market.py 칸 이름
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


def flows(k, kr, since, mkt_since):
    """투자자별 순매수(외국인·기관·개인·연기금): 시장 전체(코스피·코스닥) + 한국 종목마다 1번, since부터 한투가 준 날짜 그대로.
    시장 전체는 mkt_since부터 (연기금 칸을 처음 받을 때는 한투가 주는 만큼 1번). 한투가 거절하거나 빈 답이면 결측으로 두고 다음 단추 때 채움."""
    end = NOW.strftime("%Y%m%d")
    out = []
    for name, tick, iscd, m in MKT_FLOW:   # 시장 전체 (FHPTJ04040000): 날짜1·날짜2 = 같은 날 (한투 공식 예시), 그날부터 거슬러 여러 날을 줌
        j = k.get("/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market", "FHPTJ04040000", {
            "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": end,
            "FID_INPUT_ISCD_1": m, "FID_INPUT_DATE_2": end, "FID_INPUT_ISCD_2": iscd}, f"{name} 시장 순매수")
        rows = flow_rows("시장", name, tick, j.get("output") or j.get("output1"), mkt_since)
        if need(rows, f"{name} 시장 순매수 {mkt_since}~"):
            out += rows
    def one(no, name, tick, _):          # 종목마다 (FHPTJ04160001, 오늘부터 거슬러 여러 날)
        j = k.get("/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily", "FHPTJ04160001", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": tick, "FID_INPUT_DATE_1": end,
            "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": ""}, f"{name}({tick}) 순매수", pages=True, enough=older("stck_bsop_date", since.replace("-", "")))
        rows = flow_rows(no, name, tick, j.get("output2"), since)
        return rows if need(rows, f"{name}({tick}) 순매수 {since}~") else []
    for x in kr:    # 한 번에 하나 (위와 같음)
        out += one(*x)
    return pd.DataFrame(out, columns=COLS)


# ---------------- 시장 (센터 목록이 쓰는 것만) ----------------
def series_rows(name, tick, s, item, since):
    s = pd.to_numeric(pd.Series(s, dtype="object"), errors="coerce").dropna()
    return [("시장", name, tick, str(d)[:10], item, float(v)) for d, v in s.items() if str(d)[:10] >= since]


def m_fred(out, last):
    CUR[0] = "FRED"
    for sid, name in (("DGS10", "미국채 10년 금리"), ("DGS2", "미국채 2년 금리"), ("BAMLH0A0HYM2", "하이일드 스프레드"),
                      ("SOFR", "SOFR 담보 익일물 금리"), ("IORB", "지급준비금 이자율")):
        since = last.get(sid, START)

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
    vix_days = []
    for sym, name in (("VIX", "VIX 변동성 지수"), ("VIX3M", "VIX 3개월 변동성 지수"), ("OVX", "원유 변동성 지수")):
        since = last.get(sym, TODAY)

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
            if sym == "VIX":
                vix_days.extend(sorted(i for i in d.index if i >= last.get("CPCE", TODAY)))
        part(f"Cboe {sym}", one)

    def cpce():   # 주식 풋콜 비율: 마지막 날부터 미국 거래일마다 파일 1번
        for day in vix_days:
            try:
                r = R.once("Cboe", "GET", f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{day}_daily_options", headers=UA)
            except R.Fail as e:
                R.alert("Cboe", f"CPCE {day}", str(e))
                continue
            v = [x.get("value") for x in r.json().get("ratios", []) if "EQUITY" in str(x.get("name", "")).upper()]
            if need(v, f"CPCE {day} 주식 풋콜 칸"):
                out.extend(series_rows("주식 풋콜 비율", "CPCE", pd.Series({day: v[0]}), "값", day))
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


def m_fg(out, last):
    CUR[0] = "공포와 탐욕"   # 공포와 탐욕 (대표님 12/14 00:23 "그 사이트에서 가져와")
    since = last.get("CNN_FG", TODAY)
    r = R.once("공포와 탐욕", "GET", "https://raw.githubusercontent.com/whit3rabbit/fear-greed-data/main/fear-greed.csv", headers=UA)
    d = pd.read_csv(io.StringIO(r.text))
    rows = series_rows("공포와 탐욕 지수", "CNN_FG", pd.Series(d["Fear Greed"].values, index=pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d")), "값", since)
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
        since = last.get(tick, START)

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
    """USD/JPY (야후 JPY=X) 종가 — 마켓 센터 위험 경고 '160 넘으면'. 처음엔 10년치, 그 뒤로 최근 1달에서 마지막 날부터"""
    CUR[0] = "야후"
    since = last.get("JPY=X", START)
    r = R.once("야후", "GET", "https://query1.finance.yahoo.com/v8/finance/chart/JPY=X", headers=UA,
               params={"range": "1mo" if "JPY=X" in last else "10y", "interval": "1d"})
    res = (r.json().get("chart", {}).get("result") or [{}])[0]
    ts, cl = res.get("timestamp") or [], ((res.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
    s = pd.Series({pd.Timestamp(t, unit="s", tz="Asia/Tokyo").strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None}, dtype="object")
    rows = series_rows("USD/JPY", "JPY=X", s, "종가", since)
    if need(rows, f"JPY=X {since}~"):
        out.extend(rows)


def market(last):
    """출처마다 따로: 하나가 안 되면 그 출처만 결측, 나머지는 계속. 지표마다 드라이브 마지막 날부터."""
    out = []
    m_fred(out, last)
    m_cboe(out, last)
    part("CFTC", m_cftc, out, last)
    part("공포와 탐욕", m_fg, out, last)
    m_ssga(out, last)
    part("야후 JPY=X", m_jpy, out, last)
    return pd.DataFrame(out, columns=COLS)


def move_rut(last):
    """MOVE(마켓 M06)·러셀2000(CTA 계산에 씀) 종가 → move_배당_ 파일, 마지막 날부터 (야후는 최근 1달을 줌)"""
    CUR[0] = "야후"
    out = []
    for tick, no, name in (("^MOVE", "X-MOVE", "ICE BofA MOVE Index"), ("^RUT", "X-RUT", "Russell 2000")):
        since = last.get(tick, TODAY)
        try:
            r = R.once("야후", "GET", f"https://query1.finance.yahoo.com/v8/finance/chart/{tick}", headers=UA, params={"range": "1mo", "interval": "1d"})
        except R.Fail as e:
            R.alert("야후", tick, str(e))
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
    for prefix in DAILY:
        fs = kind_files(prefix, names)
        days = {}
        for n in fs:
            tail = n[len(prefix):-8]
            if tail.startswith("daily_") and f"{tail[6:10]}-{tail[10:12]}" < month:
                days.setdefault(f"{tail[6:10]}-{tail[10:12]}", []).append(n)
        for m, src in sorted(days.items()):
            target = f"{prefix}{m[:4]}.parquet" if f"{prefix}{m[:4]}.parquet" in names else f"{prefix}{m}.parquet"
            if not set(src) & SKIP and target not in SKIP:
                part(f"합치기 {target}", merge_one, target, sorted(src), names)
        months = {}
        for n in kind_files(prefix, names):
            tail = n[len(prefix):-8]
            if len(tail) == 7 and tail[4] == "-" and tail[:4] < year:
                months.setdefault(tail[:4], []).append(n)
        for y, src in sorted(months.items()):
            if not set(src) & SKIP and f"{prefix}{y}.parquet" not in SKIP:
                part(f"합치기 {prefix}{y}.parquet", merge_one, f"{prefix}{y}.parquet", sorted(src), names)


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
    size = {f["name"]: int(f.get("size") or 0) for f in files}
    want = [(name, s_) for name, s_ in sorted(keep.items())
            if not (os.path.exists(os.path.join(COPY, name)) and man.get(name) == s_ and (s_ != "||" or "daily_" not in name))]   # 사본과 다른 것만
    res = drive_many([{"action": "get", "path": f"{FOLDER}/{name}"} for name, _ in want], [size.get(name, 0) for name, _ in want])
    for (name, s_), (ok, o) in zip(want, res):
        p = os.path.join(COPY, name)
        if not ok:
            R.alert("창구", f"사본 맞추기 1_data/{name}", f"{o} → 이번엔 이 파일을 읽지도 덮어쓰지도 않음")
            SKIP.add(name)
            if os.path.exists(p):
                os.remove(p)
            man.pop(name, None)
            continue
        open(p, "wb").write(base64.b64decode(o["data"]))
        man[name] = s_
        got += 1
    for name in list(man):
        if name not in keep:
            man.pop(name)
            if os.path.exists(os.path.join(COPY, name)):
                os.remove(os.path.join(COPY, name))
    json.dump(man, open(man_p, "w"), ensure_ascii=False)
    print(f"[사본] 1_data {len(keep)}개 중 드라이브에서 받은 것 {got}개, 못 받은 것 {len(SKIP)}개 (나머지는 깃허브 사본)", flush=True)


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
    # 유니버스에 더할 종목 (대표님 12/18 20:31 "유니버스에 cat 넣고"): 사본·드라이브에 없을 때만 1줄 더해 올림. 지난 10년치는 받지 않음(빈칸)
    add = [r for r in UNI_ADD if r[2] not in set(u["티커"].astype(str))]
    if add:
        nu = pd.concat([u, pd.DataFrame(add, columns=["번호", "기업이름", "티커", "시장", "구분"])], ignore_index=True)
        try:
            put_file("유니버스50.parquet", nu)
            u = nu
            print(f"[유니버스] {', '.join(r[2] for r in add)} 더함 → {len(u)}개", flush=True)
        except R.Fail as e:
            R.alert("창구", "유니버스50.parquet 올리기", f"{e} → 이번엔 {', '.join(r[2] for r in add)} 빼고 진행")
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
        # 한국·미국 가격을 다 받은 뒤 한 번에 올림 (같은 날 파일을 두 번 올리지 않음)
        part("한투 가격(한국·미국)", lambda: save("가격", "", pd.concat([prices(k, kr_all, kr_since), prices(k, us, us_since)]), names))
        lf = last_dates("수급_", names)   # 순매수: 누를 때 늘 묻고, 한투가 준 날짜 그대로 채움 (대표님 12/16 21:22)
        f_since = since_of(lf, [x[2] for x in kr]) if lf else TODAY
        m_since = START if not has_item("수급_", "연기금 순매수(백만원)", names) else (since_of(lf, ["KOSPI", "KOSDAQ"]) if lf else TODAY)
        part("한투 순매수", lambda: save("순매수", "수급_", flows(k, kr, f_since, m_since), names))
    lm = last_dates("시장지표_", names)
    part("시장 지표", lambda: save("시장", "시장지표_", market(lm), names))
    lv = last_dates("move_배당_", names)
    part("MOVE·러셀2000", lambda: save("MOVE·러셀2000", "move_배당_", move_rut(lv), names))
    flush(names)   # 받은 자료를 묶어서 한 번에 올림 (합치기 전에: 합치기는 올라간 하루 파일을 읽음)
    part("합치기", merge_all, names)
    fix_manifest()
    R.write_alerts("자료수집_", NOW)
    print(f"[끝] 실패 {len(R.ALERTS)}개(알림), 요청 수 {R.N}, 걸린 시간 {time.time() - t0:.0f}초", flush=True)
    R.summary("1. 자료 수집·합치기", time.time() - t0, f"실패 {len(R.ALERTS)}개는 알림 PR #684에")


if __name__ == "__main__":
    main()
