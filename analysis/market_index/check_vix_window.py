"""검증(의장 11/30 19:33): VIX 30을 터치한 날 전후 10영업일(모두 21일)이 인근 바닥보다 10% 높은 수준 안에 있을 확률.

터치 = VIX 종가가 30 이상이 된 날(전날 30 미만). 지난 10년(2016-11-21~). 25·20도 같이.
인근 바닥 = 그날과 날짜가 가장 가까운 S&P 500 종가 지그재그 5% 저점(vote.zigzag).
'10% 안' = 그날 S&P 500 종가 ≤ 인근 바닥 종가 × 1.10.
비교: 아무 날이나 골랐을 때 같은 조건을 만족하는 비율.
실행: python analysis/market_index/check_vix_window.py   (시크릿 DRIVE_URL, DRIVE_TOKEN)
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

START = "2016-11-21"


def near_ok(spx):
    """날마다: 가장 가까운 바닥 종가 × 1.10 안인가"""
    lows = [tr for _, tr in V.zigzag(spx)]
    lp = np.array([spx.index.get_loc(t) for t in lows])
    i = np.arange(len(spx))
    k = np.abs(i[:, None] - lp[None, :]).argmin(axis=1)
    lowpx = spx.values[lp[k]]
    return pd.Series(spx.values <= lowpx * 1.10, index=spx.index), pd.Series(np.array(lows)[k], index=spx.index)


if __name__ == "__main__":
    m = DR.wide("가격10년_시장지표")
    spx = m["SPX"].dropna()[START:]
    vix = m["VIX"].dropna().reindex(spx.index).ffill()
    ok, near = near_ok(spx)
    print(f"아무 날: 인근 바닥 10% 안 {ok.mean() * 100:.0f}% ({len(ok)}일)")
    for th in (30, 25, 20):
        touch = spx.index[(vix >= th) & (vix.shift(1) < th)]
        rows, alld = [], []
        for d in touch:
            i = spx.index.get_loc(d)
            w = spx.index[max(0, i - 10):i + 11]
            r = ok[w]
            alld += list(w)
            rows.append({"터치": d.date(), "VIX": round(vix[d], 1), "인근 바닥": near[d].date(),
                         "21일 중 10% 안": f"{int(r.sum())}/{len(r)}", "비율 %": round(r.mean() * 100)})
        t = pd.DataFrame(rows)
        u = pd.Index(sorted(set(alld)))
        print(f"\n===== VIX {th} 터치 {len(t)}번, 전후 10영업일 =====")
        print(t.to_string(index=False))
        print(f"모든 창의 날(겹친 날은 한 번) {len(u)}일 중 10% 안 {ok[u].mean() * 100:.0f}% · 창마다 비율 중앙값 {t['비율 %'].median():.0f}% · "
              f"21일 모두 10% 안인 창 {(t['비율 %'] == 100).sum()}/{len(t)}")
