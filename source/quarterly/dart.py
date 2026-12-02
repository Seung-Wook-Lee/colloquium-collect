"""한국 재무 (DART OpenAPI, 키 = 깃허브 시크릿 DART_KEY) → 가격10년_DART재무(ticker·항목·분기말·공시일·값)

- 정기보고서(분기·반기·사업보고서)가 새로 접수된 종목만 받는다. 공시일 = DART 접수일(rcept_dt, 정확한 날짜).
- 분기·반기·3분기 보고서: 손익계산서 당기 3개월 금액(thstrm_amount). 사업보고서(4분기) = 연간 − 3분기 누적(thstrm_add_amount).
- 연결재무제표 우선, 없으면 별도. 항목: 매출·영업이익·순이익(11/27 전 b1_3_dart·dart_q와 같은 계정).
- 공시 마감: 분기·반기 = 분기 끝 + 45일, 사업보고서 = 사업연도 끝 + 90일.
"""
import io
import os
import re
import time
import zipfile
import xml.etree.ElementTree as ET

import requests

DART = "https://opendart.fss.or.kr/api"
ACC = {"매출": (["ifrs-full_Revenue"], ["매출액", "영업수익", "수익(매출액)", "매출"]),
       "영업이익": (["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)"]),
       "순이익": (["ifrs-full_ProfitLoss", "ifrs-full_ProfitLossAttributableToOwnersOfParent"],
               ["당기순이익", "당기순이익(손실)", "분기순이익", "반기순이익"])}
RC = {"1분기": ("11013", "03-31"), "반기": ("11012", "06-30"), "3분기": ("11014", "09-30"), "사업": ("11011", "12-31")}
_CC = {}
ERR = []


def key():
    return os.environ.get("DART_KEY", "").strip()


def _get(api, p):
    for n in range(3):
        try:
            time.sleep(0.25)   # 하루 2만 회 제한
            j = requests.get(f"{DART}/{api}", params={"crtfc_key": key(), **p}, timeout=30).json()
            if j.get("status") == "000":
                return j.get("list") or []
            if j.get("status") == "013":   # 자료 없음
                return []
            raise ValueError(f"{j.get('status')} {j.get('message')}")
        except Exception as e:  # noqa: BLE001
            if n == 2:
                ERR.append(str(e)[:120])
                return []
            time.sleep(2 + 2 * n)


def corp(code):
    if not _CC:
        r = requests.get(f"{DART}/corpCode.xml", params={"crtfc_key": key()}, timeout=120)
        root = ET.fromstring(zipfile.ZipFile(io.BytesIO(r.content)).read("CORPCODE.xml"))
        for e in root.iter("list"):
            s = (e.findtext("stock_code") or "").strip()
            if s:
                _CC[s] = e.findtext("corp_code")
    return _CC.get(str(code).zfill(6))


def reports(code, since):
    """since(YYYY-MM-DD) 뒤 접수된 정기보고서 [(접수번호, 접수일, 보고서명)]. 정정 보고서는 뺌(처음 공시값만 씀)."""
    cc = corp(code)
    if not cc:
        return []
    L = _get("list.json", {"corp_code": cc, "bgn_de": since.replace("-", ""), "pblntf_ty": "A", "page_count": 100})
    out = []
    for x in L:
        nm = x.get("report_nm", "")
        if re.search(r"(사업|반기|분기)보고서", nm) and "기재정정" not in nm and "첨부" not in nm:
            d = x.get("rcept_dt", "")
            out.append((x.get("rcept_no"), f"{d[:4]}-{d[4:6]}-{d[6:]}", nm))
    return out


def _amt(v):
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _pick(rows, k):
    ids, names = ACC[k]
    rows = [x for x in rows if x.get("sj_div") in ("IS", "CIS")]
    for i in ids:
        for x in rows:
            if x.get("account_id") == i:
                return x
    for nm in names:
        for x in rows:
            if x.get("account_nm", "").replace(" ", "") == nm.replace(" ", ""):
                return x
    return None


def _rows(cc, year, rc):
    for fs in ("CFS", "OFS"):
        r = _get("fnlttSinglAcntAll.json", {"corp_code": cc, "bsns_year": str(year), "reprt_code": rc, "fs_div": fs})
        if r:
            return r
    return []


def one_report(code, ticker, rcept_dt, report_nm):
    """보고서 하나 → [{ticker, 항목, 분기말, 공시일, 값}]"""
    m = re.search(r"\((\d{4})\.(\d{2})\)", report_nm)
    if not m:
        return []
    year, mo = int(m.group(1)), int(m.group(2))
    kind = "사업" if "사업보고서" in report_nm else "반기" if "반기" in report_nm else ("1분기" if mo == 3 else "3분기")
    rc, qe = RC[kind]
    cc = corp(code)
    rows = _rows(cc, year, rc)
    if not rows:
        return []
    q3 = _rows(cc, year, "11014") if kind == "사업" else []
    out = []
    for k in ACC:
        x = _pick(rows, k)
        v = _amt(x.get("thstrm_amount")) if x else None
        if kind == "사업" and v is not None:
            y = _pick(q3, k)
            cum = _amt(y.get("thstrm_add_amount")) if y else None
            v = v - cum if cum is not None else None
        if v is not None:
            out.append({"ticker": ticker, "항목": k, "분기말": f"{year}-{qe}", "공시일": rcept_dt, "값": v})
    return out
