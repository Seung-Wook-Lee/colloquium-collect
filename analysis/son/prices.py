"""가격 창구. 운영: 드라이브 '1_data/가격10년_종가.csv.gz'(analysis/drive.py, 지수는 ^GSPC·^NDX·^KS11·^KQ11 칸).
견본 시험: --prices 로 같은 모양(날짜 × 종목)의 csv를 넘김. 새로 수집하지 않는다(수집은 source/ 몫)."""
import os
import sys

import pandas as pd

_CACHE = {}
# 종목 → 비교 지수(사건 연구의 '시장'). 미국 = S&P500, 한국 = 코스피(코스닥 종목은 코스닥).
def bench(t):
    if t.endswith(".KQ"):
        return "^KQ11"
    if t.endswith(".KS") or t in ("^KS11",):
        return "^KS11"
    return "^GSPC"


def load(csv_path=None):
    key = csv_path or "drive"
    if key in _CACHE:
        return _CACHE[key]
    if csv_path:
        d = pd.read_csv(csv_path, index_col=0)
        d.index = pd.to_datetime(d.index)
    else:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        import drive as DR  # noqa: E402
        d = DR.wide("가격10년_종가")
    d = d.sort_index()
    _CACHE[key] = d
    return d


def names():
    """화면 이름 ↔ 티커 (회의 종목 목록 + 지수)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    from watchlist import KR, US  # noqa: E402
    m = {t: n for t, n in US + KR}
    m.update({"^GSPC": "S&P500", "^NDX": "나스닥100", "^KS11": "코스피", "^KQ11": "코스닥"})
    return m


def resolve(word, cols):
    """'삼성전자', 'nvda', '005930' → 종가 파일 칸 이름. 못 찾으면 None."""
    w = word.strip()
    if w in cols:
        return w
    if w.upper() in cols:
        return w.upper()
    for t, n in names().items():
        if n == w and t in cols:
            return t
    for suf in (".KS", ".KQ"):
        if w + suf in cols:
            return w + suf
    return None
