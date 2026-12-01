"""외국인 보유 비율 과거치 받기 (12/2 대표: 삼성전자·SK하이닉스·에이피알·우리금융지주, 10년, 지금 바로).

- 한투 주식현재가 일자별 FHKST01010400 의 hts_frgn_ehrt(외국인 소진율 = 보유 비율):
  일(최근 30거래일)·주(30주)·월(30달)을 받는다.
- 10년 일별: 파이썬 라이브러리 pykrx(한국거래소 자료) get_exhaustion_rates_of_foreign_investment 의 '지분율'.
  못 받으면 한투 것만 쓴다.
- 10년 일별(12/2 대표 "그냥 받아와. 10년에 만들어"): 네이버 증권 종목별 외국인 표(finance.naver.com/item/frgn.naver)의 '보유율'.
  한 쪽에 20거래일, 10년이 될 때까지 쪽을 넘긴다.
- 같은 날짜는 일별(한투 일 > 거래소 > 네이버 > 한투 주 > 한투 월) 순으로 하나만 남긴다.
- 드라이브 가격10년_외국인보유율.csv.gz (날짜·코드·이름·외국인보유율·출처)에 합친다.
실행: python source/stock/foreign_hold.py [--dry]
"""
import argparse
import gzip
import io
import sys

import pandas as pd

import collect as C
import valuation as V

PATH = f"{C.DB_DIR}/가격10년_외국인보유율.csv.gz"
RANK = {"한투 일": 0, "한국거래소": 1, "네이버": 2, "한투 주": 3, "한투 월": 4, "한투 현재": 0}


def naver_rows(years=10):
    import re
    import time
    import requests
    stop = (pd.Timestamp.now(tz="Asia/Seoul") - pd.DateOffset(years=years)).strftime("%Y%m%d")
    h = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.naver.com/"}
    rows = []
    for code, nm in C.HOLD.items():
        got, last = [], None
        for page in range(1, 200):
            try:
                t = requests.get("https://finance.naver.com/item/frgn.naver", params={"code": code, "page": page},
                                 headers=h, timeout=30).content.decode("euc-kr", "replace")
            except Exception as e:  # noqa: BLE001
                print(f"[네이버] {nm} {page}쪽 못 받음 ({e})")
                break
            # 줄: 날짜 · 종가 · 전일비 · 등락률 · 거래량 · 기관 · 외국인 순매매 · 보유주식수 · 보유율
            ds = re.findall(r"(\d{4}\.\d{2}\.\d{2})</span>(.*?)</tr>", t, re.S)
            if not ds:
                break
            for d, rest in ds:
                cells = re.findall(r"<span[^>]*>\s*([^<]*?)\s*</span>", rest)
                pct = [c for c in cells if c.endswith("%")]
                if pct:
                    got.append({"날짜": d.replace(".", ""), "코드": code, "이름": nm,
                                "외국인보유율": V.num(pct[-1].rstrip("%")), "출처": "네이버"})
            if got and (got[-1]["날짜"] <= stop or got[-1]["날짜"] == last):
                break
            last = got[-1]["날짜"] if got else None
            time.sleep(0.2)
        got = [r for r in got if r["날짜"] >= stop]
        rows += got
        print(f"[네이버] {nm} {len(got)}줄" + (f" ({got[-1]['날짜']}~{got[0]['날짜']})" if got else ""))
    return rows


def kis_rows(kis):
    rows = []
    for code, nm in C.HOLD.items():
        for p, src in (("D", "한투 일"), ("W", "한투 주"), ("M", "한투 월")):
            j = kis.get("/uapi/domestic-stock/v1/quotations/inquire-daily-price", "FHKST01010400",
                        {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code,
                         "FID_PERIOD_DIV_CODE": p, "FID_ORG_ADJ_PRC": "0"})
            out = j.get("output") or []
            n = 0
            for x in out:
                d, v = x.get("stck_bsop_date"), x.get("hts_frgn_ehrt")
                if d and v not in (None, "") and (V.num(v) or 0) > 0:   # 장 전 오늘 줄은 0 → 뺌
                    rows.append({"날짜": d, "코드": code, "이름": nm, "외국인보유율": V.num(v), "출처": src})
                    n += 1
            print(f"[한투 {p}] {nm} {n}줄" + (f" ({out[-1].get('stck_bsop_date')}~{out[0].get('stck_bsop_date')})" if out else
                                              f" 못 받음 {j.get('msg1', '')}"))
    return rows


def krx_rows():
    try:
        from pykrx import stock
    except Exception as e:  # noqa: BLE001
        print(f"[한국거래소] pykrx 없음 ({e})")
        return []
    end = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y%m%d")
    start = (pd.Timestamp.now(tz="Asia/Seoul") - pd.DateOffset(years=10)).strftime("%Y%m%d")
    rows = []
    for code, nm in C.HOLD.items():
        try:
            f = getattr(stock, "get_exhaustion_rates_of_foreign_investment_by_date", None) or \
                stock.get_exhaustion_rates_of_foreign_investment
            df = f(start, end, code)
            col = "지분율" if "지분율" in df.columns else df.columns[2]
            for d, v in df[col].items():
                rows.append({"날짜": pd.Timestamp(d).strftime("%Y%m%d"), "코드": code, "이름": nm,
                             "외국인보유율": float(v), "출처": "한국거래소"})
            print(f"[한국거래소] {nm} {len(df)}줄" + (f" ({df.index[0]:%Y-%m-%d}~{df.index[-1]:%Y-%m-%d})" if len(df) else ""))
        except Exception as e:  # noqa: BLE001
            print(f"[한국거래소] {nm} 못 받음 ({type(e).__name__}: {e})")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    kis = C.Kis()
    new = pd.DataFrame(kis_rows(kis) + naver_rows() + krx_rows())
    try:
        old = pd.read_csv(io.BytesIO(C.drive_get(PATH)), compression="gzip", dtype={"코드": str, "날짜": str})
        if "출처" not in old:
            old["출처"] = "한투 현재"
    except Exception:  # noqa: BLE001  (첫 실행)
        old = pd.DataFrame(columns=["날짜", "코드", "이름", "외국인보유율", "출처"])
    A = pd.concat([old, new], ignore_index=True)
    A = A[A["외국인보유율"].notna() & (A["외국인보유율"] > 0)]
    A["r"] = A["출처"].map(RANK).fillna(9)
    A = A.sort_values(["코드", "날짜", "r"]).drop_duplicates(["코드", "날짜"]).drop(columns="r")
    for code, g in A.groupby("코드"):
        print(f"[합계] {g['이름'].iloc[-1]} {len(g)}줄 {g['날짜'].min()}~{g['날짜'].max()} "
              f"마지막 {g['외국인보유율'].iloc[-1]}% / " + " ".join(f"{k} {v}" for k, v in g['출처'].value_counts().items()))
    if a.dry:
        print("[끝] 시험: 드라이브에 쓰지 않음")
        return 0
    C.drive_put(PATH, gzip.compress(A.to_csv(index=False).encode("utf-8"), mtime=0), "application/x-gzip")
    print("[끝] 드라이브에 씀:", PATH)


if __name__ == "__main__":
    sys.exit(main())
