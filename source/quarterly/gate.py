"""분기 자료: 오늘 받는가(T/F). 날짜 조건(datetime) + 아직 안 받았는지.

1. 13F 기관 보유 (SEC 13F 자료 묶음): 묶음은 석 달치 신고(3~5월, 6~8월, 9~11월, 12~2월)를 모아
   그 석 달이 끝난 뒤 공개(3월 1일·6월 1일·9월 1일·12월 1일 이후). 신고 마감은 분기 끝 + 45일(2/14·5/15·8/14·11/14).
   → 오늘이 그 달 1일 이후이고, SEC 목록의 새 묶음을 아직 안 받았으면 T.
2. ETF 월별 자금 (SEC N-PORT 자료 묶음): 분기 묶음, 분기 끝 + 60일 뒤 공개(N-PORT 셋째 달 보고 공개 시점).
   → 오늘이 분기 끝 + 60일 이후이고, 그 분기 묶음이 드라이브에 없으면 T.
3. 미국 재무 (SEC 10-Q·10-K): 10-Q 마감 분기 끝 + 40일, 10-K 마감 사업연도 끝 + 60일(대형 상장사).
   → 오늘이 분기 끝 + 1~50일(4분기는 1~75일) 안이면 매일 EDGAR에서 새 공시 확인, 새 공시가 있는 종목만 T.
4. 한국 재무 (DART 분기·반기·사업보고서, 키 DART_KEY): 마감 분기 끝 + 45일(사업보고서 + 90일).
   → 오늘이 분기 끝 + 1~50일(4분기 + 1~95일) 안이면 매일 DART에서 새 정기보고서 확인, 새 보고서가 있는 종목만 T.
"""
import datetime as dt

D = dt.date
QE = [(3, 31), (6, 30), (9, 30), (12, 31)]


def quarter_ends(today, back=6):
    out = []
    y = today.year
    for yy in (y - 1, y):
        for m, d in QE:
            q = D(yy, m, d)
            if q < today:
                out.append(q)
    return out[-back:]


def check_13f(today, newest_zip, done_zip):
    open_day = D(today.year, {1: 12, 2: 12, 3: 3, 4: 3, 5: 3, 6: 6, 7: 6, 8: 6, 9: 9, 10: 9, 11: 9, 12: 12}[today.month], 1)
    if today.month in (1, 2):
        open_day = D(today.year - 1, 12, 1)
    if today < open_day:
        return ("분기", "13F 기관 보유", "F", f"다음 묶음 공개는 {open_day} 이후", None)
    if newest_zip and newest_zip != done_zip:
        return ("분기", "13F 기관 보유", "T", f"새 묶음 {newest_zip} (받은 것 {done_zip or '없음'})", ("quarterly.yml", {"job": "13f"}))
    return ("분기", "13F 기관 보유", "F", f"{open_day} 이후 새 묶음 아직 없음 (받은 것 {done_zip})", None)


def check_nport(today, bundles, done):
    """bundles: SEC 목록의 분기 이름들(예 2026q3), done: 드라이브에 있는 묶음"""
    want = [q for q in quarter_ends(today) if today >= q + dt.timedelta(days=60)]
    name = lambda q: f"{q.year}q{(q.month - 1) // 3 + 1}"  # noqa: E731
    miss = [name(q) for q in want if name(q) not in done]
    ready = [b for b in miss if b in bundles]
    if ready:
        return ("분기", "ETF 월별 자금(N-PORT)", "T", f"새 묶음 {ready}", ("quarterly.yml", {"job": "nport"}))
    if miss:
        return ("분기", "ETF 월별 자금(N-PORT)", "F", f"{miss} 공개일(분기 끝+60일) 지났으나 SEC 목록에 아직 없음", None)
    return ("분기", "ETF 월별 자금(N-PORT)", "F", f"받을 묶음 없음 (마지막 {max(done) if done else '없음'})", None)


def in_filing_season(today):
    for q in quarter_ends(today, back=2):
        days = (today - q).days
        if 1 <= days <= (75 if q.month == 12 else 50):
            return q
    return None


def check_sec(today, newer):
    """newer: EDGAR에 드라이브보다 새 10-Q·10-K가 있는 종목 목록(공시 기간 밖이면 None으로 넘어옴)"""
    q = in_filing_season(today)
    if q is None:
        return ("분기", "미국 재무(SEC)", "F", "공시 기간(분기 끝+1~50일, 4분기 +75일) 아님", None)
    if newer:
        return ("분기", "미국 재무(SEC)", "T", f"{q} 분기 공시 기간, 새 공시 {len(newer)}종목", ("quarterly.yml", {"job": "sec", "tickers": ",".join(newer)}))
    return ("분기", "미국 재무(SEC)", "F", f"{q} 분기 공시 기간, 새 공시 없음", None)


def dart_season(today):
    for q in quarter_ends(today, back=2):
        days = (today - q).days
        if 1 <= days <= (95 if q.month == 12 else 50):
            return q
    return None


def check_dart(today, newer):
    q = dart_season(today)
    if q is None:
        return ("분기", "한국 재무(DART)", "F", "공시 기간(분기 끝+1~50일, 4분기 +95일) 아님", None)
    if newer:
        return ("분기", "한국 재무(DART)", "T", f"{q} 분기 공시 기간, 새 보고서 {len(newer)}종목", ("quarterly.yml", {"job": "dart", "tickers": ",".join(newer)}))
    return ("분기", "한국 재무(DART)", "F", f"{q} 분기 공시 기간, 새 보고서 없음", None)
