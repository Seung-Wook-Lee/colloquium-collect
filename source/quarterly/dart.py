"""한국 재무 (DART OpenAPI, 키 = 깃허브 시크릿 DART_KEY) → 가격10년_DART재무(ticker·항목·분기말·공시일·값)

- 정기보고서(분기·반기·사업보고서)가 새로 접수된 종목만 받는다. 공시일 = DART 접수일(rcept_dt, 정확한 날짜).
- 분기·반기·3분기 보고서: 손익계산서 당기 3개월 금액(thstrm_amount). 사업보고서(4분기) = 연간 − 3분기 누적(thstrm_add_amount).
- 연결재무제표 우선, 없으면 별도. 항목: 매출·영업이익·순이익(11/27 전 b1_3_dart·dart_q와 같은 계정),
  12/3부터 재무상태표(자본·자산·부채·현금·유동자산·유동부채·단기·장기차입금, 분기말 잔액)와 감가상각도 받음.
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
# 11/27 전 드라이브 자료와 같은 항목. IS = 손익계산서(분기 보고서의 당기 금액이 3개월치), CF = 현금흐름표(누적이라 앞 보고서 누적을 뺌)
ACC = {"매출": ("IS", ["ifrs-full_Revenue"], ["매출액", "영업수익", "수익(매출액)", "매출"]),
       "매출총이익": ("IS", ["ifrs-full_GrossProfit"], ["매출총이익", "매출총이익(손실)"]),
       "영업이익": ("IS", ["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)"]),
       "세전이익": ("IS", ["ifrs-full_ProfitLossBeforeTax"], ["법인세비용차감전순이익", "법인세비용차감전순이익(손실)"]),
       "순이익": ("IS", ["ifrs-full_ProfitLossAttributableToOwnersOfParent", "ifrs-full_ProfitLoss"],   # 지배기업 소유주 몫 우선(드라이브 기존 값과 같음)
                ["지배기업의소유주에게귀속되는당기순이익", "지배기업소유주지분", "당기순이익", "당기순이익(손실)", "분기순이익", "반기순이익"]),
       # 희석 증권이 없는 회사는 기본주당이익 한 줄만 냄(IAS 33: 그때 희석 = 기본) → 희석 줄이 없으면 보통주 기본 줄 (12/4 기아·효성중공업 등)
       "희석EPS": ("IS", ["ifrs-full_DilutedEarningsLossPerShare", "ifrs-full_BasicAndDilutedEarningsLossPerShare",
                        "ifrs-full_DilutedEarningsLossPerShareFromContinuingOperations",
                        "ifrs-full_BasicEarningsLossPerShare", "ifrs-full_BasicEarningsLossPerShareFromContinuingOperations"],
                 ["희석주당이익", "희석주당이익(손실)", "희석주당순이익", "희석주당순이익(손실)",   # 12/4: 금융지주 등 '기본 및 희석' 한 줄도
                  "기본및희석주당이익", "기본및희석주당이익(손실)", "기본및희석주당순이익", "기본및희석주당순이익(손실)"]),
       "영업현금흐름": ("CF", ["ifrs-full_CashFlowsFromUsedInOperatingActivities"], ["영업활동현금흐름", "영업활동으로인한현금흐름"]),
       "설비투자": ("CF", ["ifrs-full_PurchaseOfPropertyPlantAndEquipment"], ["유형자산의취득"]),
       "감가상각": ("CF", ["ifrs-full_AdjustmentsForDepreciationExpense", "ifrs-full_AdjustmentsForDepreciationAndAmortisationExpense",
                       "ifrs-full_DepreciationExpense"], ["감가상각비", "감가상각비용", "유형자산감가상각비"]),
       # 재무상태표(BS) = 분기말 잔액 그대로 (12/3 의장: 한국 PBR 등 빈칸 → 자본·자산·부채·현금 추가)
       "자본": ("BS", ["ifrs-full_EquityAttributableToOwnersOfParent", "ifrs-full_Equity"],
               ["지배기업의소유주에게귀속되는자본", "지배기업소유주지분", "자본총계"]),
       "자산": ("BS", ["ifrs-full_Assets"], ["자산총계"]),
       "부채": ("BS", ["ifrs-full_Liabilities"], ["부채총계"]),
       "현금": ("BS", ["ifrs-full_CashAndCashEquivalents"], ["현금및현금성자산"]),
       "유동자산": ("BS", ["ifrs-full_CurrentAssets"], ["유동자산"]),
       "유동부채": ("BS", ["ifrs-full_CurrentLiabilities"], ["유동부채"]),
       "단기부채": ("BS", ["ifrs-full_ShortTermBorrowings"], ["단기차입금"]),
       "장기부채": ("BS", ["ifrs-full_LongTermBorrowings"], ["장기차입금"])}
BS = [k for k, v in ACC.items() if v[0] == "BS"]
PREV = {"반기": "11013", "3분기": "11012", "사업": "11014"}   # 현금흐름표 누적에서 뺄 앞 보고서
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
    sj, ids, names = ACC[k]
    rows = [x for x in rows if x.get("sj_div") in {"IS": ("IS", "CIS"), "CF": ("CF",), "BS": ("BS",)}[sj]]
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


def one_report(code, ticker, rcept_dt, report_nm, only=None):
    """보고서 하나 → [{ticker, 항목, 분기말, 공시일, 값}] (손익·현금흐름은 그 분기 3개월치, 재무상태표는 분기말 잔액).
    only = 받을 항목만(빈칸 채우기용)"""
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
    keys = [k for k in ACC if only is None or k in only]
    need_prev = any(ACC[k][0] == "CF" or (ACC[k][0] == "IS" and kind == "사업") for k in keys)
    prev = _rows(cc, year, PREV[kind]) if kind in PREV and need_prev else []
    out = []
    for k in keys:
        sj = ACC[k][0]
        x = _pick(rows, k)
        v = _amt(x.get("thstrm_amount")) if x else None
        if v is not None:
            if sj == "IS" and kind == "사업":          # 연간 − 3분기 누적
                y = _pick(prev, k)
                cum = _amt(y.get("thstrm_add_amount")) if y else None
                v = v - cum if cum is not None else None
            elif sj == "CF" and kind in PREV:          # 누적 − 앞 보고서 누적
                y = _pick(prev, k)
                cum = _amt(y.get("thstrm_amount")) if y else None
                v = v - cum if cum is not None else None
        if v is not None:
            if k in ("설비투자", "감가상각"):
                v = abs(v)
            out.append({"ticker": ticker, "항목": k, "분기말": f"{year}-{qe}", "공시일": rcept_dt, "값": v})
    return out


def check(code, ticker, year, kind, D):
    """시험: 그 분기를 다시 계산해 드라이브 값과 나란히 출력(쓰지 않음)"""
    nm = f"{'사업보고서' if kind == '사업' else '반기보고서' if kind == '반기' else '분기보고서'} ({year}.{RC[kind][1][:2]})"
    r = one_report(code, ticker, "", nm)
    x = D[(D["ticker"] == ticker) & (D["분기말"] == f"{year}-{RC[kind][1]}")]
    old = x.groupby("항목")["값"].last()
    for y in r:
        o = old.get(y["항목"])
        o = float(o) if o is not None and str(o) != "nan" else None
        same = "같음" if o is not None and abs(o - y["값"]) <= max(1, abs(o) * 1e-6) else "다름"
        print(f"[대조] {ticker} {year}-{RC[kind][1]} {y['항목']}: 새 {y['값']:,.0f} / 드라이브 {o if o is None else f'{o:,.0f}'} {same}")
