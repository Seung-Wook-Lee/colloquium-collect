"""주 1번 자료: 오늘 받는가(T/F). 매일 source/gate.py가 부름.
- CFTC: 금요일(미국 동부 15:30 공개, 한국 토요일 새벽) → 한국 시각 토요일이면 T. 드라이브에 이번 화요일 값이 이미 있으면 F.
- 팩트셋: 금요일 보고서 → 한국 시각 토요일이면 T. 이번 주 값이 이미 있으면 F.
- 배당: 한국 시각 토요일이면 T(지난 한 주 배당락).
공개가 미뤄진 주(미국 공휴일)는 다음 날에도 T로 다시 판정(드라이브에 아직 없으면)."""
import datetime as dt


def checks(today, have):
    """today: 한국 날짜(date). have: {'CFTC': 마지막 화요일 날짜 str, 'SP_FWD_PE': 마지막 날짜 str}"""
    out = []
    wd = today.weekday()                       # 월=0 … 토=5, 일=6
    last_tue = today - dt.timedelta(days=(wd - 1) % 7)          # 오늘 포함 가장 최근 화요일
    want_tue = last_tue if wd in (5, 6) else last_tue - dt.timedelta(days=7)   # 토·일이면 이번 주, 아니면 지난주 보고서
    c = have.get("CFTC") or ""
    if c >= str(want_tue):
        out.append(("주 1번", "CFTC 자산운용사", "F", f"이미 있음 ({c})", None))
    elif wd in (5, 6, 0, 1):   # 토(정상 공개 다음 날)~화(공휴일로 미뤄진 주)
        out.append(("주 1번", "CFTC 자산운용사", "T", f"{want_tue} 보고서 공개일 지남, 드라이브 마지막 {c}", ("weekly.yml", {"job": "cftc"})))
    else:
        out.append(("주 1번", "CFTC 자산운용사", "F", f"공개일 아님 (드라이브 마지막 {c})", None))
    last_fri = today - dt.timedelta(days=(wd - 4) % 7)
    want_fri = last_fri if wd in (5, 6) else last_fri - dt.timedelta(days=7)
    p = have.get("SP_FWD_PE") or ""
    if p >= str(want_fri - dt.timedelta(days=3)):            # 공휴일 주는 수요일·목요일 판
        out.append(("주 1번", "팩트셋 PER", "F", f"이미 있음 ({p})", None))
    elif wd in (5, 6, 0, 1):
        out.append(("주 1번", "팩트셋 PER", "T", f"{want_fri} 보고서 공개일 지남, 드라이브 마지막 {p}", ("weekly.yml", {"job": "factset"})))
    else:
        out.append(("주 1번", "팩트셋 PER", "F", f"공개일 아님 (드라이브 마지막 {p})", None))
    if wd == 5:
        out.append(("주 1번", "배당", "T", "토요일", ("weekly.yml", {"job": "dividend"})))
    else:
        out.append(("주 1번", "배당", "F", "토요일 아님", None))
    return out
