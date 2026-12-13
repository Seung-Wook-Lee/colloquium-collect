"""유니버스 50종목 + 비교 지수 10년치 가격 받기 (한투만) → 드라이브 연도·월·하루 parquet.

- 한 번 실행 = 한투 접속(토큰) 1번. 다시 시도(재실행) 없음: 실패하면 그 자리에서 멈추고 원인을 남김.
- 항목: 시가·고가·저가·종가·거래량 (수정주가). 기간: 2016-01-01 ~ 받은 마지막 거래일.
- 칸 6개: 번호·기업이름·티커·날짜·항목·값
- 상장이 늦은 종목·ETF는 상장일부터만 받음: 그 전 날짜는 줄이 없음(결측). 다른 값으로 채우지 않고, 종목을 빼지 않음.
- 저장(드라이브 '콜로키움 수집데이터/{FOLDER}/'):
    끝난 해  YYYY.parquet (2016~2025)
    올해 끝난 달  YYYY-MM.parquet
    이번 달  daily_YYYYMMDD.parquet
    대장  유니버스50.parquet
  같은 이름 파일이 이미 있으면 내려받아 합친다(가격 5개 항목은 이번에 받은 값이 이김, 그 밖의 항목은 그대로 둠).
- 파일마다 크기를 재서 10MB를 넘으면 올리지 않고 멈춘다.
- --only ^GSPC,^NDX 처럼 티커를 적으면 그 티커만 한투에서 받는다(대장 유니버스50.parquet은 늘 50개 모두).
  드라이브에 같은 이름 파일이 있으면 위처럼 합치므로, 고른 티커의 줄만 이번 값으로 바뀌고 다른 티커 줄은 그대로 남는다.
필요한 시크릿: KIS_APP_KEY, KIS_APP_SECRET, DRIVE_URL, DRIVE_TOKEN
"""
import argparse
import base64
import io
import json
import os
import sys
import time
import zipfile

import pandas as pd
import requests

KIS = "https://openapi.koreainvestment.com:9443"
ROOT = "콜로키움 수집데이터"
START = "20160101"
PRICE = ["시가", "고가", "저가", "종가", "거래량"]
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
LIMIT = 10 * 1024 * 1024

# 유니버스 (번호, 기업이름, 티커, 시장, 구분)
UNIVERSE = [
    ("U0-1", "SPDR Portfolio S&P 500 ETF", "SPYM", "미국", "ETF"),
    ("U0-2", "Invesco NASDAQ 100 ETF", "QQQM", "미국", "ETF"),
    ("U1-1", "Invesco PHLX Semiconductor ETF", "SOXQ", "미국", "ETF"),
    ("U1-3", "Roundhill Memory ETF", "DRAM", "미국", "ETF"),
    ("U1-4", "NVIDIA", "NVDA", "미국", "개별주"),
    ("U1-6", "Broadcom", "AVGO", "미국", "개별주"),
    ("U1-7", "Marvell Technology", "MRVL", "미국", "개별주"),
    ("U1-10", "Micron Technology", "MU", "미국", "개별주"),
    ("U1-13", "Taiwan Semiconductor (ADR)", "TSM", "미국", "개별주"),
    ("U2-4", "Alphabet", "GOOGL", "미국", "개별주"),
    ("U2-5", "Microsoft", "MSFT", "미국", "개별주"),
    ("U2-6", "Meta Platforms", "META", "미국", "개별주"),
    ("U2-7", "Apple", "AAPL", "미국", "개별주"),
    ("U2-8", "Amazon", "AMZN", "미국", "개별주"),
    ("U2-9", "Tesla", "TSLA", "미국", "개별주"),
    ("U2-12", "Palantir Technologies", "PLTR", "미국", "개별주"),
    ("U2-19", "Space Exploration Technologies", "SPCX", "미국", "개별주"),
    ("U2-20", "Anthropic, PBC", "ANT", "미국", "개별주"),
    ("U2-21", "Snowflake Inc.", "SNOW", "미국", "개별주"),
    ("U4-3", "JPMorgan Chase", "JPM", "미국", "개별주"),
    ("U4-9", "BlackRock", "BLK", "미국", "개별주"),
    ("U4-13", "Mastercard", "MA", "미국", "개별주"),
    ("U4-17", "Chubb Limited", "CB", "미국", "개별주"),
    ("U5-3", "Johnson & Johnson", "JNJ", "미국", "개별주"),
    ("U5-4", "Eli Lilly", "LLY", "미국", "개별주"),
    ("U6-5", "Coca-Cola", "KO", "미국", "개별주"),
    ("U6-10", "Walmart", "WMT", "미국", "개별주"),
    ("U7-8", "Hilton Worldwide Holdings", "HLT", "미국", "개별주"),
    ("U7-9", "Carnival", "CCL", "미국", "개별주"),
    ("K0-1", "TIGER 200", "102110", "한국", "ETF"),
    ("K0-5", "TIGER KRX금현물", "0072R0", "한국", "ETF"),
    ("K1-1", "TIGER 반도체", "091230", "한국", "ETF"),
    ("K1-4", "SOL AI반도체소부장", "455850", "한국", "ETF"),
    ("K1-9", "삼성전자", "005930", "한국", "개별주"),
    ("K1-10", "SK하이닉스", "000660", "한국", "개별주"),
    ("K1-11", "삼성전기", "009150", "한국", "개별주"),
    ("K2-2", "TIGER K방산&우주", "463250", "한국", "ETF"),
    ("K2-4", "HANARO 원자력iSelect", "434730", "한국", "ETF"),
    ("K2-8", "효성중공업", "298040", "한국", "개별주"),
    ("K3-8", "삼성SDI", "006400", "한국", "개별주"),
    ("K4-2", "TIGER 증권", "157500", "한국", "ETF"),
    ("K4-4", "KB금융", "105560", "한국", "개별주"),
    ("K4-6", "우리금융지주", "316140", "한국", "개별주"),
    ("K5-1", "TIGER 화장품", "228790", "한국", "ETF"),
    ("K5-5", "에이피알", "278470", "한국", "개별주"),
    ("K5-7", "삼양식품", "003230", "한국", "개별주"),
    ("K5-8", "KT&G", "033780", "한국", "개별주"),
]
# 대장에 없던 한국 ETF 3개: 코드는 한투 종목 마스터 파일에서 이름으로 찾음 (번호는 임시)
NEW_ETF = [("K2-1", "SOL 조선TOP3플러스"), ("K3-11", "KODEX 2차전지산업"), ("K4-12", "TIGER 지주회사")]
# 비교 지수: (기업이름=티커, 한투 코드, 시장)
INDEX = [("^GSPC", "SPX", "us"), ("^NDX", "NDX", "us"), ("^KS200", "2001", "kr")]


# ---------------- 드라이브 창구 ----------------
def drive(action, **kw):
    r = requests.post(os.environ["DRIVE_URL"], timeout=300,
                      data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
    try:
        out = r.json()
    except ValueError:   # 창구가 JSON이 아닌 응답(오류 화면 등)을 돌려줌 → 무엇을 돌려줬는지 기록
        raise RuntimeError(f"드라이브 {action} 응답이 JSON 아님: HTTP {r.status_code}, 앞부분 {r.text[:500]!r}")
    if not out.get("ok"):
        raise RuntimeError(f"드라이브 {action} 실패: {out.get('error')}")
    return out


# ---------------- 한투 ----------------
class Kis:
    def __init__(self):
        self.key, self.secret = os.environ["KIS_APP_KEY"], os.environ["KIS_APP_SECRET"]
        r = requests.post(f"{KIS}/oauth2/tokenP", timeout=30, json={
            "grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret})
        r.raise_for_status()
        self.token = r.json()["access_token"]
        self.n = 0
        print("[한투] 접속 1번 (토큰 받음)")

    def get(self, path, tr_id, params):
        h = {"authorization": f"Bearer {self.token}", "appkey": self.key, "appsecret": self.secret,
             "tr_id": tr_id, "custtype": "P"}
        for _ in range(2):   # 초당 건수 제한에 걸렸을 때만 1초 쉬고 한 번 더
            r = requests.get(f"{KIS}{path}", headers=h, params=params, timeout=30)
            self.n += 1
            time.sleep(0.07)
            j = r.json() if r.status_code == 200 else {}
            if "초당" not in str(j.get("msg1", "")):
                return j
            time.sleep(1)
        return j

    def kr(self, code, index=False):
        rows, end = {}, pd.Timestamp.now(tz="Asia/Seoul").normalize().tz_localize(None)
        span = 60 if index else 140   # 업종지수는 한 번에 약 50줄만 줌(12/13 140일 창으로 1,432일만 받음) → 60일 창
        while end >= pd.Timestamp(START):
            beg = max(end - pd.Timedelta(days=span), pd.Timestamp(START))
            if index:
                j = self.get("/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice", "FHKUP03500100", {
                    "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": beg.strftime("%Y%m%d"),
                    "FID_INPUT_DATE_2": end.strftime("%Y%m%d"), "FID_PERIOD_DIV_CODE": "D"})
                ks = ("bstp_nmix_oprc", "bstp_nmix_hgpr", "bstp_nmix_lwpr", "bstp_nmix_prpr", "acml_vol")
            else:
                j = self.get("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100", {
                    "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": beg.strftime("%Y%m%d"),
                    "FID_INPUT_DATE_2": end.strftime("%Y%m%d"), "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"})
                ks = ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol")
            got = 0
            for x in j.get("output2") or []:
                d = x.get("stck_bsop_date")
                if d and x.get(ks[3]) not in (None, "", "0"):
                    rows[d] = [float(x.get(k) or "nan") for k in ks]
                    got += 1
            if got == 0 and rows:   # 상장 전까지 내려감
                break
            end = beg - pd.Timedelta(days=1)
        return rows

    def us(self, symb):
        for ex in ("NAS", "NYS", "AMS"):
            rows, bymd = {}, ""
            while True:
                j = self.get("/uapi/overseas-price/v1/quotations/dailyprice", "HHDFS76240000", {
                    "AUTH": "", "EXCD": ex, "SYMB": symb, "GUBN": "0", "BYMD": bymd, "MODP": "1"})
                new = {x["xymd"]: [float(x[k]) for k in ("open", "high", "low", "clos", "tvol")]
                       for x in j.get("output2") or []
                       if x.get("xymd") and x.get("clos") not in (None, "", "0", "0.0000") and x["xymd"] not in rows}
                if not new:
                    break
                rows.update(new)
                first = min(new)
                if first <= START:
                    break
                bymd = (pd.Timestamp(first) - pd.Timedelta(days=1)).strftime("%Y%m%d")
            if rows:
                return rows, ex
        return {}, None

    def us_index(self, code):
        rows, end = {}, pd.Timestamp.now(tz="America/New_York").normalize().tz_localize(None)
        # 140일 창은 창마다 앞쪽 1~5일이 잘림(12/13 run 49093057587: 창 29개 중 24개, ^GSPC·^NDX 각 69일 빠짐,
        # 한 창에서 받은 날 92~98일) → 60일 창(거래일 많아야 약 43일)
        while end >= pd.Timestamp(START):
            beg = max(end - pd.Timedelta(days=60), pd.Timestamp(START))
            j = self.get("/uapi/overseas-price/v1/quotations/inquire-daily-chartprice", "FHKST03030100", {
                "FID_COND_MRKT_DIV_CODE": "N", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": beg.strftime("%Y%m%d"),
                "FID_INPUT_DATE_2": end.strftime("%Y%m%d"), "FID_PERIOD_DIV_CODE": "D"})
            got = 0
            for x in j.get("output2") or []:
                d = x.get("stck_bsop_date")
                if d and x.get("ovrs_nmix_prpr") not in (None, "", "0"):
                    rows[d] = [float(x.get(k) or "nan") for k in
                               ("ovrs_nmix_oprc", "ovrs_nmix_hgpr", "ovrs_nmix_lwpr", "ovrs_nmix_prpr", "acml_vol")]
                    got += 1
            if got == 0 and rows:
                break
            end = beg - pd.Timedelta(days=1)
        return rows


def find_etf_codes():
    """한투 종목 마스터(코스피) 파일에서 이름으로 코드 찾기. 이름은 띄어쓰기를 빼고 비교."""
    r = requests.get("https://new.real.download.dws.co.kr/common/master/kospi_code.mst.zip", timeout=60)
    r.raise_for_status()
    raw = zipfile.ZipFile(io.BytesIO(r.content)).read("kospi_code.mst").decode("cp949")
    names = {}
    for line in raw.splitlines():
        head = line[:len(line) - 228]
        names[head[21:].strip().replace(" ", "")] = head[:9].strip()
    out = []
    for no, nm in NEW_ETF:
        code = names.get(nm.replace(" ", ""))
        print(f"[ETF 코드] {nm} → {code or '못 찾음'}")
        if code:
            out.append((no, nm, code, "한국", "ETF"))
    return out


def to_rows(no, name, tick, data):
    recs = [(no, name, tick, f"{d[:4]}-{d[4:6]}-{d[6:]}", PRICE[i], v[i])
            for d, v in data.items() if d >= START for i in range(5)]
    return pd.DataFrame(recs, columns=COLS)


def pack(df):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False, compression="zstd")
    return buf.getvalue()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--folder", required=True)
    a.add_argument("--dry", action="store_true", help="받기만 하고 드라이브에 쓰지 않음")
    a.add_argument("--check", action="store_true", help="드라이브 창구만 시험(목록 1번), 한투 접속 없음")
    a.add_argument("--reuse", default="", help="앞 실행이 남긴 받은자료.parquet 경로: 있으면 한투에 접속하지 않음")
    a.add_argument("--only", default="", help="받을 티커만 쉼표로 (예: ^GSPC,^NDX). 빈칸이면 53개 모두")
    a = a.parse_args()
    base = f"{ROOT}/{a.folder}"
    t0 = time.time()
    if a.check:   # 창구가 무엇을 돌려주는지만 확인
        r = requests.post(os.environ["DRIVE_URL"], timeout=120,
                          data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": "list", "path": ROOT}))
        print(f"[창구 시험] HTTP {r.status_code}, 형식 {r.headers.get('content-type')}, 앞부분 {r.text[:800]!r}")
        return

    if a.reuse:   # 앞 실행이 남긴 자료로 드라이브 올리기만 다시 함 (한투 접속 없음)
        new = pd.read_parquet(a.reuse)
        uni = pd.read_parquet(a.reuse.replace("받은자료", "받은대장")).itertuples(index=False, name=None)
        uni, report = list(uni), []
        print(f"[다시 씀] {a.reuse} {len(new):,}줄, 한투 접속 없음")
    else:
        if not a.dry:   # 한투에 접속하기 전에 창구부터 확인: 창구가 안 되면 한투 접속 없이 멈춤
            drive("list", path=ROOT)
            print("[창구] 정상, 한투 받기 시작")
        new, uni, report = fetch([t.strip() for t in a.only.split(",") if t.strip()])
    save(new, uni)
    upload(a, base, new, uni, report, t0)


def save(new, uni):
    """받은 자료를 드라이브에 올리기 전에 실행 결과물로 먼저 남김 (드라이브가 실패해도 한투에 다시 접속하지 않게)."""
    os.makedirs("out", exist_ok=True)
    new.to_parquet("out/받은자료.parquet", index=False, compression="zstd")
    pd.DataFrame(uni, columns=["번호", "기업이름", "티커", "시장", "구분"]).to_parquet("out/받은대장.parquet", index=False)


def fetch(only=()):
    t0 = time.time()
    uni = list(UNIVERSE) + find_etf_codes()   # 대장은 고른 티커와 상관없이 50개 모두
    unknown = set(only) - {u[2] for u in uni} - {i[0] for i in INDEX}
    if unknown:   # 잘못 적은 티커: 한투에 접속하기 전에 멈춤
        raise SystemExit(f"[멈춤] 유니버스·지수에 없는 티커 {sorted(unknown)} — 한투 접속 안 함")
    if only:
        print(f"[고른 티커만] {', '.join(only)}")
    kis = Kis()
    parts, report = [], []
    for no, name, tick, mkt, kind in uni:
        if only and tick not in only:
            continue
        if mkt == "한국":
            data, ex = kis.kr(tick), "KRX"
        else:
            data, ex = kis.us(tick)
        df = to_rows(no, name, tick, data)
        parts.append(df)
        d = sorted(data)
        report.append((no, name, tick, ex, len(d), d[0] if d else "-", d[-1] if d else "-"))
        print(f"[{no}] {name} {tick} {ex}: {len(d)}일 {d[0] if d else '-'} ~ {d[-1] if d else '-'}")
    for tick, code, mkt in INDEX:
        if only and tick not in only:
            continue
        data = kis.kr(code, index=True) if mkt == "kr" else kis.us_index(code)
        parts.append(to_rows("시장", tick, tick, data))
        d = sorted(data)
        report.append(("시장", tick, tick, code, len(d), d[0] if d else "-", d[-1] if d else "-"))
        print(f"[지수] {tick}: {len(d)}일 {d[0] if d else '-'} ~ {d[-1] if d else '-'}")
    new = pd.concat(parts, ignore_index=True)
    print(f"[한투] 요청 {kis.n}건, 받은 줄 {len(new):,}, {time.time() - t0:.0f}초")
    return new, uni, report


def upload(a, base, new, uni, report, t0):
    t1 = time.time()

    # 파일 나누기: 끝난 해 / 올해 끝난 달 / 이번 달 하루
    last = new["날짜"].max()
    y, ym = last[:4], last[:7]
    def fname(d):
        if d[:4] < y:
            return f"{d[:4]}.parquet"
        if d[:7] < ym:
            return f"{d[:7]}.parquet"
        return f"daily_{d.replace('-', '')}.parquet"
    new["_f"] = new["날짜"].map(fname)

    have = set()
    if not a.dry:
        try:
            have = {f["name"] for f in drive("list", path=base)["files"]}
        except RuntimeError as e:
            print(f"[드라이브] 폴더 목록 못 읽음(폴더가 아직 없으면 올릴 때 만듦): {e}")
            have = set()
    key = ["번호", "티커", "날짜", "항목"]
    out = []
    for name, g in new.groupby("_f"):
        g = g.drop(columns="_f")
        if name in have:   # 이미 있는 파일(수급·지표 등)과 합침: 가격 5개는 이번 값이 이김
            old = pd.read_parquet(io.BytesIO(base64.b64decode(drive("get", path=f"{base}/{name}")["data"])))
            g = pd.concat([old, g], ignore_index=True).drop_duplicates(key, keep="last")
        g = g[COLS].sort_values(["날짜", "번호", "항목"]).reset_index(drop=True)
        g["값"] = g["값"].astype("float64")
        raw = pack(g)
        if len(raw) >= LIMIT:
            raise SystemExit(f"[멈춤] {name} {len(raw):,}B — 10MB 넘음, 올리지 않음")
        out.append((name, g, raw))
    led = pd.DataFrame(uni, columns=["번호", "기업이름", "티커", "시장", "구분"])
    out.append(("유니버스50.parquet", led, pack(led)))

    lines = ["| 파일 | 줄 | 날짜 수 | 크기(B) |", "|---|---|---|---|"]
    os.makedirs(os.path.join("out", a.folder), exist_ok=True)
    for name, g, raw in out:
        with open(os.path.join("out", a.folder, name), "wb") as f:   # 드라이브에 올릴 파일을 그대로 실행 결과물 '받은자료'에도 남김
            f.write(raw)
        if not a.dry:
            drive("put", path=f"{base}/{name}", data=base64.b64encode(raw).decode(), mime="application/octet-stream")
        nd = g["날짜"].nunique() if "날짜" in g else "-"
        lines.append(f"| {name} | {len(g):,} | {nd} | {len(raw):,} |")
        print(f"[{'시험' if a.dry else '올림'}] {name} {len(g):,}줄 {len(raw):,}B")

    if not a.dry:   # 올린 뒤 드라이브 목록으로 크기 다시 확인
        got = {f["name"]: f["size"] for f in drive("list", path=base)["files"]}
        bad = [n for n, _, raw in out if got.get(n) != len(raw)]
        print(f"[확인] 드라이브 파일 {len(got)}개, 크기 다른 파일 {bad or '없음'}")
    summ = os.environ.get("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as f:
            f.write("## 종목별 받은 기간\n\n| 번호 | 이름 | 티커 | 거래소 | 일수 | 처음 | 끝 |\n|---|---|---|---|---|---|---|\n")
            f.writelines(f"| {' | '.join(map(str, r))} |\n" for r in report)
            f.write("\n## 파일\n\n" + "\n".join(lines) + "\n")
    print(f"[드라이브] 올리기 {time.time() - t1:.0f}초")
    print(f"[끝] {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main()
