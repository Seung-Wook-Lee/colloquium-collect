"""10년치 DB 남은 자료 받기 (2016-01-01 ~ 오늘) → 드라이브 '콜로키움 수집데이터/1_data'   [이름은 모두 임시]

맨 위 안전장치 (대표님 12/13 20:22·20:27·20:33, 모든 출처 같음)
  1. 출처마다 최근 1주일치를 먼저 1번 받는다(FINRA 공매도는 결제일이 한 달에 2번이라 최근 한 달).
     거절이 없고, 빈 답이 아니고, 날짜가 맞을 때만 10년치를 계속 받는다.
  2. 1주일치가 문제거나 10년치를 받다가 실패하면 다시 시도하지 않는다. 그 자리에서 실행 전체를 멈춘다.
     - 그 출처에서 받던 자료는 올리지 않는다(다음 실행 때 같은 이름 파일과 겹치지 않게).
     - 멈춘 출처·이유·요청 수를 실행 기록과 자료목록.txt에 남기고 실행을 실패로 끝낸다.
       → PR에 실패가 뜨는 순간 클로드가 알림을 받아 바로 보고한다(깃허브도 대표님께 메일을 보냄).
  3. 시작하자마자 창구(드라이브)를 1번 확인한다. 창구가 안 되면 한투·외부에 접속하기 전에 멈춘다.
  4. 드라이브 1_data에 그 출처 앞이름 파일이 이미 있으면 그 출처는 받지 않고 건너뛴다(덮어쓰기·겹침 없음).
  5. 한투 접속(토큰)은 실행 1번에 1번. 한투 출처가 모두 건너뛰어지면 접속하지 않는다.
  실행은 PR에 '수집 실행' 표시(라벨)를 붙일 때만 1번 돈다(예약·push·자기 재실행 없음).

받는 것 (하루에 값 하나씩, 6칸: 번호·기업이름·티커·날짜·항목·값)
  국내수급_     한투 종목별 투자자매매동향(일별) FHPTJ04160001: 한국 21개, 외국인·기관·개인·연기금 순매수(백만원)
  시장수급_     한투 시장별 투자자매매동향(일별) FHPTJ04040000: 코스피·코스닥, 같은 4주체
  증시자금_     한투 국내 증시자금 종합 FHKST649100C0: 신용잔고·고객예탁금(억원)
  외국인보유율_ 한투 주식현재가 일자별 FHKST01010400: 한국 개별주 10개(한투는 최근 30거래일만 준다)
  공매도_       FINRA 공매도 잔고: 미국 29개, 결제일(한 달 2번) 값
  공포탐욕_     CNN 공포와 탐욕 지수: CNN 공식 주소 → 안 되면 whit3rabbit 공개 자료 1번(대표님 12/13 23:22 허락)
  한투 주소·요청 칸·응답 칸 이름은 예전 깃허브 수집 코드(source/stock/collect.py·foreign_hold.py,
  source/stock/fill_one.py, 12/2~12/8)가 쓰던 그대로다. 주소를 짐작하거나 후보를 돌려 보지 않는다.
  한투는 같은 주소를 앞 날짜로 거슬러 묻는다. 더 앞 날짜를 주지 않으면 거기서 끝 = 한투가 주는 만큼만 저장.
파일: 끝난 해 {앞이름}YYYY.parquet / 올해 끝난 달 {앞이름}YYYY-MM.parquet / 이번 달 {앞이름}daily_YYYYMMDD.parquet
끝나면 1_data를 세어 '콜로키움 수집데이터/자료목록.txt'를 새로 쓴다.
필요한 시크릿: KIS_APP_KEY, KIS_APP_SECRET, DRIVE_URL, DRIVE_TOKEN
"""
import base64
import io
import json
import os
import re
import sys

import pandas as pd
import requests

ROOT = "콜로키움 수집데이터"
FOLDER = f"{ROOT}/1_data"
LIST_FILE = f"{ROOT}/자료목록.txt"
START = "2016-01-01"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
NOW = pd.Timestamp.now(tz="Asia/Seoul")
TODAY = NOW.strftime("%Y-%m-%d")
KIS = "https://openapi.koreainvestment.com:9443"

S = requests.Session()  # 접속을 이어 써서 빠르게 (다시 시도는 없음)
N = {}          # 출처별 요청 수 (드라이브 창구 포함)
CUR = ["창구"]  # 지금 요청하는 출처


class Stop(Exception):
    """거절·빈 답·날짜 틀림·실패: 다시 시도하지 않고 실행을 멈춘다."""


# ================= 맨 위 안전장치 =================
def ask(method, url, **kw):
    """모든 요청은 이 함수 하나로 1번만 묻는다. 200(204)이 아니면 그 자리에서 멈춘다. 다시 시도는 없다."""
    N[CUR[0]] = N.get(CUR[0], 0) + 1
    try:
        r = S.request(method, url, **kw)
    except requests.RequestException as e:
        raise Stop(f"접속 실패 {type(e).__name__}: {e}")
    if r.status_code not in (200, 204):
        raise Stop(f"HTTP {r.status_code} {r.text[:300]!r}")
    return r


def check_week(dates, days, what):
    """1주일치 확인: 빈 답이 아니고, 오늘 뒤 날짜가 없고, 최근 {days}일 안의 날짜가 있어야 통과."""
    if not dates:
        raise Stop(f"{what} 1주일치: 빈 답")
    late = [d for d in dates if d > TODAY]
    if late:
        raise Stop(f"{what} 1주일치: 오늘({TODAY}) 뒤 날짜 {sorted(late)[:3]}")
    since = (NOW - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    if max(dates) < since:
        raise Stop(f"{what} 1주일치: 최근 {days}일({since}~{TODAY}) 안 날짜 없음, 가장 늦은 날 {max(dates)}")


# ================= 드라이브 창구 =================
def drive(action, **kw):
    r = ask("POST", os.environ["DRIVE_URL"],
            data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
    try:
        out = r.json()
    except ValueError:
        raise Stop(f"창구 {action}: JSON이 아닌 답 HTTP {r.status_code} {r.text[:300]!r}")
    if not out.get("ok"):
        raise Stop(f"창구 {action}: {out.get('error')}")
    return out


# ================= 한투 =================
class Kis:
    def __init__(self):
        self.key, self.secret = os.environ["KIS_APP_KEY"], os.environ["KIS_APP_SECRET"]
        r = ask("POST", f"{KIS}/oauth2/tokenP",
                json={"grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret})
        self.token = (r.json() if r.text.strip() else {}).get("access_token")
        if not self.token:
            raise Stop(f"한투 토큰 못 받음: {r.text[:300]!r}")
        print("[한투] 접속 1번 (토큰 받음)")

    def get(self, path, tr_id, params):
        h = {"authorization": f"Bearer {self.token}", "appkey": self.key, "appsecret": self.secret,
             "tr_id": tr_id, "custtype": "P"}
        r = ask("GET", f"{KIS}{path}", headers=h, params=params)
        try:
            j = r.json()
        except ValueError:
            raise Stop(f"한투 {tr_id}: JSON이 아닌 답 {r.text[:300]!r}")
        if j.get("rt_cd") != "0":
            if "없" in str(j.get("msg1", "")):   # '조회할 자료가 없습니다' 같은 답 = 자료 끝(거절 아님)
                return {}
            raise Stop(f"한투 {tr_id} 거절: {j.get('msg_cd')} {j.get('msg1')}")
        return j


KIS_ONE = []


def kis():
    if not KIS_ONE:
        KIS_ONE.append(Kis())
    return KIS_ONE[0]


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return float("nan")


def pick(rows, dkey, fields, zero_ok=False):
    """한투 응답 줄들 → {YYYY-MM-DD: {항목: 값}}. 값이 하나도 없거나(빈칸) 모두 0인 줄은 뺀다(장 전 오늘 줄 등)."""
    rows = [rows] if isinstance(rows, dict) else (rows or [])
    out = {}
    for x in rows:
        d = str(x.get(dkey) or "")
        if not re.fullmatch(r"\d{8}", d):
            continue
        v = {name: num(x.get(k)) for k, name in fields.items()}
        v = {k: a for k, a in v.items() if a == a}
        if not v or (not zero_ok and all(a == 0 for a in v.values())):
            continue
        out[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = v
    return out


def kis_series(names, first, more, what):
    """여러 종목(또는 시장)을 같은 방식으로: ① 모두 최근 1주일치(첫 요청) 확인 → ② 통과하면 종목마다 앞 날짜로 거슬러 2016-01-01까지.
    first(이름) → 첫 요청 결과, more(이름, YYYYMMDD) → 그 날짜에서 끝나는 결과."""
    got = {}
    for nm in names:                       # ① 1주일치 먼저 (모두 통과해야 계속)
        got[nm] = first(nm)
        check_week(list(got[nm]), 7, f"{what} {nm}")
    print(f"[{what}] 1주일치 통과 {len(names)}개 → 10년치 계속 (첫 답 {len(got[names[0]])}일치)", flush=True)
    note = []
    for nm in names:                       # ② 10년치
        rows = dict(got[nm])
        while min(rows) > START:
            cur = (pd.Timestamp(min(rows)) - pd.Timedelta(days=1)).strftime("%Y%m%d")
            new = {d: v for d, v in more(nm, cur).items() if d < min(rows)}
            if not new:                    # 더 앞 날짜를 주지 않음 → 한투가 주는 만큼
                break
            rows.update(new)
        got[nm] = {d: v for d, v in rows.items() if d >= START}
        ds = sorted(got[nm])
        print(f"[{what}] {nm}: {len(ds)}일 {ds[0] if ds else '-'} ~ {ds[-1] if ds else '-'}, 요청 누계 {N.get(CUR[0], 0)}번", flush=True)
        DONE.append(f"{what} {nm}: {len(ds)}일 {ds[0] if ds else '-'} ~ {ds[-1] if ds else '-'}")
        progress()
        if ds and ds[0] > "2016-01-10":     # 2016년 첫 주까지 못 간 것 = 한투가 그 앞을 주지 않음(또는 늦게 상장)
            note.append(f"{nm} {ds[0]}부터")
    return got, note


DONE = []


def progress():
    """종목 하나 끝날 때마다 드라이브에 진행 파일을 새로 쓴다(대표님이 바로 보실 수 있게)."""
    t = pd.Timestamp.now(tz="Asia/Seoul").strftime("%H:%M:%S")
    txt = "\n".join([f"수집 진행 — {t} (서울)", f"요청 누계: " + ", ".join(f"{k} {v}번" for k, v in N.items()), ""] + DONE)
    cur = CUR[0]
    drive("put", path=f"{ROOT}/수집진행.txt", data=base64.b64encode(txt.encode("utf-8")).decode(), mime="text/plain")
    CUR[0] = cur


def to_df(rec):
    """[(번호, 기업이름, 티커, {날짜: {항목: 값}}), ...] → 6칸 표"""
    rows = [(no, nm, tk, d, k, v) for no, nm, tk, data in rec for d, vs in data.items() for k, v in vs.items()]
    df = pd.DataFrame(rows, columns=COLS)
    df["값"] = df["값"].astype("float64")
    return df


FLOW = {"frgn_ntby_tr_pbmn": "외국인 순매수(백만원)", "orgn_ntby_tr_pbmn": "기관 순매수(백만원)",
        "prsn_ntby_tr_pbmn": "개인 순매수(백만원)", "fund_ntby_tr_pbmn": "연기금 순매수(백만원)"}


def stock_flow(uni):
    """국내수급: 한국 21개(개별주 10·ETF 11)"""
    kr = uni[uni["시장"] == "한국"]
    code = dict(zip(kr["기업이름"], kr["티커"]))

    def at(nm, day):
        j = kis().get("/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily", "FHPTJ04160001", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code[nm], "FID_INPUT_DATE_1": day,
            "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": ""})
        return pick(j.get("output2"), "stck_bsop_date", FLOW)
    got, note = kis_series(list(code), lambda nm: at(nm, TODAY.replace("-", "")), at, "국내수급")
    return to_df([(no, nm, tk, got[nm]) for no, nm, tk in kr[["번호", "기업이름", "티커"]].itertuples(index=False)]), note


MKT = {"코스피": ("KOSPI", "0001", "KSP"), "코스닥": ("KOSDAQ", "1001", "KSQ")}


def market_flow(uni):
    """시장수급: 코스피·코스닥 전체"""
    def at(nm, day):
        _, iscd, m = MKT[nm]
        j = kis().get("/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market", "FHPTJ04040000", {
            "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd, "FID_INPUT_DATE_1": day,
            "FID_INPUT_ISCD_1": m, "FID_INPUT_DATE_2": day, "FID_INPUT_ISCD_2": iscd})
        return pick(j.get("output") or j.get("output1"), "stck_bsop_date", FLOW)
    got, note = kis_series(list(MKT), lambda nm: at(nm, TODAY.replace("-", "")), at, "시장수급")
    return to_df([("시장", nm, MKT[nm][0], got[nm]) for nm in MKT]), note


FUND = {"crdt_loan_rmnd": "신용잔고(억원)", "cust_dpmn_amt": "고객예탁금(억원)"}


def market_funds(uni):
    """증시자금: 신용잔고·고객예탁금 (첫 요청은 예전 코드처럼 날짜 빈칸)"""
    def at(nm, day):
        j = kis().get("/uapi/domestic-stock/v1/quotations/mktfunds", "FHKST649100C0", {"FID_INPUT_DATE_1": day})
        return pick(j.get("output"), "bsop_date", FUND)
    got, note = kis_series(["증시자금"], lambda nm: at(nm, ""), at, "증시자금")
    return to_df([("시장", "한국 증시자금", "MKTFUNDS", got["증시자금"])]), note


def foreign_hold(uni):
    """외국인보유율: 한국 개별주 10개. 한투는 최근 30거래일만 준다 → 1주일치 확인 = 받기 전부(거슬러 묻는 주소 없음)."""
    kr = uni[(uni["시장"] == "한국") & (uni["구분"] == "개별주")]
    rec = []
    for no, nm, tk in kr[["번호", "기업이름", "티커"]].itertuples(index=False):
        j = kis().get("/uapi/domestic-stock/v1/quotations/inquire-daily-price", "FHKST01010400", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": tk, "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"})
        data = pick(j.get("output"), "stck_bsop_date", {"hts_frgn_ehrt": "외국인보유율(%)"})
        check_week(list(data), 7, f"외국인보유율 {nm}")
        rec.append((no, nm, tk, data))
        ds = sorted(data)
        print(f"[외국인보유율] {nm}: {len(ds)}일 {ds[0]} ~ {ds[-1]}")
    return to_df(rec), ["최근 30거래일만(한투)"]


FINRA = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
SHORT = {"currentShortPositionQuantity": "공매도 잔고(주)", "averageDailyVolumeQuantity": "일평균 거래량(주)",
         "daysToCoverQuantity": "커버 일수"}


def short_interest(uni):
    """공매도: FINRA 공매도 잔고, 미국 29개. 결제일이 한 달에 2번이라 1주일치 대신 최근 한 달(31일)로 확인."""
    us = uni[uni["시장"] == "미국"]
    syms = list(us["티커"])

    def at(start, off):
        r = ask("POST", FINRA, headers={"Accept": "application/json"}, json={
            "fields": ["settlementDate", "symbolCode"] + list(SHORT), "limit": 5000, "offset": off,
            "dateRangeFilters": [{"fieldName": "settlementDate", "startDate": start, "endDate": TODAY}],
            "domainFilters": [{"fieldName": "symbolCode", "values": syms}]})
        return r.json() if r.text.strip() else []

    week = at((NOW - pd.Timedelta(days=31)).strftime("%Y-%m-%d"), 0)
    check_week([str(x.get("settlementDate", ""))[:10] for x in week], 31, "공매도")
    print(f"[공매도] 최근 한 달 통과 {len(week)}줄 → 10년치 계속")
    rows, off = [], 0
    while True:
        page = at(START, off)
        rows += page
        off += len(page)
        if len(page) < 5000:
            break
    data = {}
    for x in rows:
        d, s = str(x.get("settlementDate", ""))[:10], x.get("symbolCode")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and s in syms and d >= START:
            v = {name: num(x.get(k)) for k, name in SHORT.items()}
            data.setdefault(s, {})[d] = {k: a for k, a in v.items() if a == a}
    rec = [(no, nm, tk, data.get(tk, {})) for no, nm, tk in us[["번호", "기업이름", "티커"]].itertuples(index=False)]
    none = [tk for *_, tk, dd in rec if not dd]
    ds = sorted({d for *_, dd in rec for d in dd})
    print(f"[공매도] {len(syms) - len(none)}개 종목, 결제일 {len(ds)}개 {ds[0] if ds else '-'} ~ {ds[-1] if ds else '-'}"
          + (f", 줄 없는 티커 {none}" if none else ""))
    return to_df(rec), ([f"줄 없는 티커 {', '.join(none)}"] if none else [])


CNN = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata/{}"
CNN_H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/120.0 Safari/537.36", "Referer": "https://edition.cnn.com/", "Accept": "application/json"}


W3R = "https://raw.githubusercontent.com/whit3rabbit/fear-greed-data/main/fear-greed.csv"


def fear_greed(uni):
    """공포탐욕 (같은 주소를 다시 묻는 일은 없다)
    1단계: CNN 공식 주소 — 최근 1주일 1번 → 통과하면 2016-01-01부터 1번.
    2단계: 1단계가 거절·빈 답·날짜 틀림이면, 예전 코드(source/market/collect.py, 11/27)가 쓰던 whit3rabbit 공개 자료
           (CNN 값을 모아 둔 GitHub 파일, 대표님 12/13 23:22 허락)를 1번 받는다. 파일 하나에 모든 날짜가 들어 있어
           1주일만 따로 묻는 길이 없으므로, 받은 뒤 같은 확인(빈 답 아님·오늘 뒤 날짜 없음·최근 1주일 날짜 있음)을 한다.
    2단계도 문제면 멈춘다."""
    def at(start):
        r = ask("GET", CNN.format(start), headers=CNN_H)
        try:
            pts = r.json()["fear_and_greed_historical"]["data"]
        except (ValueError, KeyError, TypeError):
            raise Stop(f"CNN: 모양이 다른 답 {r.text[:300]!r}")
        return {pd.Timestamp(int(x["x"]), unit="ms").strftime("%Y-%m-%d"): {"값": float(x["y"])} for x in pts}

    row = lambda data: to_df([("시장", "CNN 공포와 탐욕 지수", "CNN_FG", data)])   # noqa: E731
    week = {}
    try:
        got = at((NOW - pd.Timedelta(days=7)).strftime("%Y-%m-%d"))
        check_week(list(got), 7, "공포탐욕 CNN 공식")
        week = got
        print(f"[공포탐욕] CNN 공식 1주일치 통과 {len(week)}일 → 10년치 계속")
        data = {d: v for d, v in at(START).items() if d >= START}
        ds = sorted(data)
        print(f"[공포탐욕] CNN 공식 {len(ds)}일 {ds[0] if ds else '-'} ~ {ds[-1] if ds else '-'}")
        return row(data), ["CNN 공식"]
    except Stop as e:
        why = str(e)
        print(f"[공포탐욕] CNN 공식 실패: {why} → 2단계 whit3rabbit 1번")
    r = ask("GET", W3R)
    try:
        d = pd.read_csv(io.StringIO(r.text))
        days = pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d")
        vals = pd.to_numeric(d["Fear Greed"], errors="coerce")
    except (KeyError, ValueError) as e:
        raise Stop(f"whit3rabbit: 모양이 다른 답 {type(e).__name__} {r.text[:200]!r}")
    data = {k: {"값": float(v)} for k, v in zip(days, vals) if k >= START and v == v}
    check_week(list(data), 7, "공포탐욕 whit3rabbit")
    data.update(week)   # 1단계에서 확인을 통과한 최근 1주일은 CNN 공식 값
    ds = sorted(data)
    print(f"[공포탐욕] whit3rabbit {len(ds)}일 {ds[0]} ~ {ds[-1]}" + (f", 최근 {len(week)}일은 CNN 공식" if week else ""))
    return row(data), [f"CNN 공식 실패({why[:80]}) → whit3rabbit" + (", 최근 1주일은 CNN 공식" if week else "")]


# 순서: 한투 → FINRA → CNN (CNN은 19:40 실행에서 10년치 요청이 HTTP 500이라 맨 끝)
def flow_all(uni):
    """순매수(종목 21개·코스피·코스닥)와 증시자금을 한 묶음(수급_)으로"""
    parts = [stock_flow(uni), market_flow(uni), market_funds(uni)]
    return pd.concat([p[0] for p in parts], ignore_index=True), [n for p in parts for n in p[1]]


SOURCES = [("수급_", flow_all), ("공포탐욕_", fear_greed)]


# ================= 저장 =================
def fname(d):
    if d[:4] < TODAY[:4]:
        return f"{d[:4]}.parquet"
    if d[:7] < TODAY[:7]:
        return f"{d[:7]}.parquet"
    return f"daily_{d.replace('-', '')}.parquet"


def save(prefix, df, files):
    """출처 하나를 다 받은 뒤에만 올린다. 연도·월·하루 파일로 나눠 창구로 put. 올라간 파일은 files에 하나씩 적는다."""
    df = df.sort_values(["날짜", "번호", "티커", "항목"]).reset_index(drop=True)
    for name, g in df.groupby(df["날짜"].map(fname)):
        buf = io.BytesIO()
        g[COLS].to_parquet(buf, index=False, compression="zstd")
        raw = buf.getvalue()
        drive("put", path=f"{FOLDER}/{prefix}{name}", data=base64.b64encode(raw).decode(), mime="application/octet-stream")
        files.append(f"{prefix}{name}")
    print(f"[올림] {prefix} 파일 {len(files)}개, {len(df):,}줄")


def write_list(report):
    """1_data를 세어 자료목록.txt를 새로 쓴다(앞이름별 파일 수·기간 + 이번 실행 결과 + 파일 이름·크기)."""
    CUR[0] = "창구"
    fs = sorted(drive("list", path=FOLDER)["files"], key=lambda f: f["name"])
    group = {}
    for f in fs:
        m = re.fullmatch(r"(.*?)(\d{4}|\d{4}-\d{2}|daily_\d{8})\.parquet", f["name"])
        key = (m.group(1) or "(앞이름 없음: 한투 가격)") if m else f["name"]
        group.setdefault(key, []).append(m.group(2) if m else "")
    t = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M")
    lines = [f"{FOLDER} 자료 목록 — {t} (서울), 수집 코드가 드라이브를 세어 씀",
             f"파일 {len(fs)}개, 합 {sum(int(f.get('size') or 0) for f in fs):,}바이트", "", "[앞이름별 파일 수와 기간]"]
    for key, parts in group.items():
        parts = sorted(p for p in parts if p)
        lines.append(f"{key} {len(group[key])}개" + (f": {parts[0]} ~ {parts[-1]}" if parts else ""))
    lines += ["", f"[이번 실행 {t}]"] + [f"{p} {state}: {msg}" for p, state, msg in report]
    lines += ["", "[파일 이름과 크기(바이트)]"] + [f"{f['name']}\t{f.get('size')}" for f in fs]
    drive("put", path=LIST_FILE, data=base64.b64encode("\n".join(lines).encode("utf-8")).decode(), mime="text/plain")
    print(f"[자료목록] {LIST_FILE} 새로 씀 (1_data 파일 {len(fs)}개)")


def finish(report, failed):
    for p, state, msg in report:
        print(f"[결과] {p} {state}: {msg}")
    print("[요청 수] " + ", ".join(f"{k} {v}번" for k, v in N.items()))
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as f:
            f.write("| 출처 | 결과 | 내용 |\n|---|---|---|\n" + "".join(f"| {p} | {s} | {m} |\n" for p, s, m in report))
            f.write("\n요청 수: " + ", ".join(f"{k} {v}번" for k, v in N.items()) + "\n")
    if failed:
        print("[실패로 끝냄] 다시 시도하지 않음. 이 실패는 PR에 떠서 클로드가 바로 알림을 받는다.")
        sys.exit(1)
    print("[끝]")


def stop(report, prefix, msg):
    """멈춤: 다시 시도하지 않는다. 자료목록.txt에 멈춤 줄을 남기고(창구가 되면) 실행을 실패로 끝낸다."""
    report.append((prefix, "멈춤", msg))
    print(f"[멈춤] {prefix} {msg}")
    try:
        write_list(report)
    except Stop as e:
        print(f"[자료목록] 못 씀: {e}")
    finish(report, True)


def main():
    report = []
    try:
        have = {f["name"] for f in drive("list", path=FOLDER)["files"]}   # 창구 확인 1번 (한투·외부 접속 전)
        uni = pd.read_parquet(io.BytesIO(base64.b64decode(drive("get", path=f"{FOLDER}/유니버스50.parquet")["data"])))
    except Stop as e:
        print(f"[멈춤] 창구 확인 실패 → 한투·외부 접속 없이 멈춤: {e}")
        finish([("창구", "멈춤", str(e))], True)
    print(f"[창구] 정상, 1_data 파일 {len(have)}개, 유니버스 {len(uni)}개")
    for prefix, fn in SOURCES:
        if any(n.startswith(prefix) for n in have):
            report.append((prefix, "건너뜀", "드라이브에 같은 앞이름 파일이 이미 있음"))
            print(f"[건너뜀] {prefix} 이미 있음")
            continue
        CUR[0] = prefix
        try:
            df, note = fn(uni)
            if df.empty:
                raise Stop("받은 줄 0")
        except Stop as e:
            stop(report, prefix, f"{e} (요청 {N.get(prefix, 0)}번, 받던 자료는 올리지 않음)")
        CUR[0] = "창구"
        files = []
        try:
            save(prefix, df, files)
        except Stop as e:
            stop(report, prefix, f"드라이브에 올리다 멈춤: {e} (먼저 올라간 파일 {len(files)}개: {', '.join(files) or '없음'})")
        ds = sorted(df["날짜"].unique())
        report.append((prefix, "받음", f"{len(df):,}줄, {ds[0]} ~ {ds[-1]}, 파일 {len(files)}개, 요청 {N.get(prefix, 0)}번"
                       + (f" ({'; '.join(note)})" if note else "")))
    try:
        write_list(report)
    except Stop as e:
        report.append(("자료목록", "멈춤", str(e)))
        finish(report, True)
    finish(report, False)


if __name__ == "__main__":
    main()
