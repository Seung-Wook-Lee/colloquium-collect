"""11월 바닥(11/20·11/25)에서 MI가 어떻게 켜졌는지 통계.
목표 구간 = 두 바닥과 앞뒤 3영업일(11/17~11/28). 이 구간에서 켜진 날 비율, 바닥 날 켜짐, 구간 밖(11/1~11/14, 12/1~) 켜진 날 수.
번호는 새 번호(옛 번호). 실행: python analysis/market_index/check_mi_nov.py
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import vote as V  # noqa: E402

NEW = {"MI01": "MI01", "MI11": "MI02", "MI03": "MI03", "MI10": "MI04", "MI06": "MI05", "MI07": "MI06", "MI04": "MI07",
       "MI05": "MI08", "MI17": "MI09", "MI02": "MI10", "MI20": "MI11", "MI08": "MI12", "MI12": "MI14", "MI15": "MI15",
       "MI25": "MI16", "MI23": "MI17", "MI26": "MI18", "MI14": "MI19", "MI24": "MI20", "MI27": "MI21", "MI28": "MI22",
       "MI18": "MI23", "MI19": "MI24", "MI13": "MI25", "MI22": "MI26"}
NAME = {r[0]: r[1] for r in V.RULES} if hasattr(V, "RULES") else {}
BOTTOMS = [pd.Timestamp("2026-11-20"), pd.Timestamp("2026-11-25")]


def stats(T, label, v=None):
    T = T.loc["2026-11-01":]
    days = T.index
    target = set()
    for b in BOTTOMS:
        i = days.searchsorted(b)
        target |= set(days[max(0, i - 3): i + 4])
    target = sorted(target)
    rows = []
    for old in [c for c in T.columns if c.startswith("MI") and " " not in c]:
        s = T[old]
        if s.notna().sum() == 0:
            continue
        inn = s.reindex(target)
        out = s.drop(target, errors="ignore")
        rows.append({"새 번호": NEW.get(old, "?"), "옛": old, "이름": NAME.get(old, "")[:22],
                     "11/20": "켜짐" if s.get(BOTTOMS[0]) == 1 else "꺼짐", "11/25": "켜짐" if s.get(BOTTOMS[1]) == 1 else "꺼짐",
                     "구간 켜진 날": f"{int((inn == 1).sum())}/{int(inn.notna().sum())}",
                     "구간 비율%": round((inn == 1).sum() / max(inn.notna().sum(), 1) * 100),
                     "구간 밖 켜진 날": f"{int((out == 1).sum())}/{int(out.notna().sum())}"})
    R = pd.DataFrame(rows).sort_values("새 번호")
    # 줄 = 지표, 칸 = 날짜, O = 켜짐, X = 꺼짐, · = 자료 없음
    G = T[[c for c in T.columns if c.startswith("MI") and " " not in c and T[c].notna().any()]].loc["2026-11-14":].T
    G = G.map(lambda x: "·" if pd.isna(x) else ("O" if x == 1 else "X"))
    G.columns = [f"{d:%m/%d}" + ("*" if d in BOTTOMS else "") for d in G.columns]
    G.index = [f"{NEW.get(o, '?')} {NAME.get(o, '')[:14]}" for o in G.index]
    print(f"\n[{label}] 날짜별 O/X (* = 바닥)")
    print(G.sort_index().to_string())
    # 한 번도 안 켜진 지표: 11/14~ 값의 범위와 기준
    rule = {r[0]: r[2] for r in V.RULES}
    never = [o for o in T.columns if o.startswith("MI") and " " not in o and T[o].loc["2026-11-14":].notna().any()
             and (T[o].loc["2026-11-14":] == 1).sum() == 0]
    print(f"\n[{label}] 한 번도 안 켜진 지표: 11/14 이후 값 (최저 ~ 최고, 마지막) vs 기준")
    for o in sorted(never, key=lambda x: NEW.get(x, x)):
        x = v.get(o, pd.Series(dtype=float)).loc["2026-11-14":].dropna() if v is not None else pd.Series(dtype=float)
        rng = f"{x.min():.2f} ~ {x.max():.2f}, 마지막 {x.index[-1]:%m/%d} {x.iloc[-1]:.2f}, 값 {len(x)}일" if len(x) else "값 없음(수집 안 됨)"
        print(f"{NEW.get(o, '?')} {NAME.get(o, '')[:20]}: {rng} | 기준 {rule.get(o, '')}")
    print(f"\n[{label}] 목표 구간 {target[0]:%m-%d}~{target[-1]:%m-%d} ({len(target)}영업일)")
    print(R.to_string(index=False))


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    m, P, Vol = DR.wide("가격10년_시장지표"), DR.wide("가격10년_종가"), DR.wide("가격10년_거래량")
    E = F = None
    try:
        E = DR.long("가격10년_ETF좌수일별", dtype={"코드": str})
    except Exception:
        pass
    stats(V.table(m, P, Vol, E), "미국", V.values(m, P, Vol, E))
    try:
        F = DR.long("가격10년_국내수급", dtype={"코드": str, "날짜": str})
        stats(V.table_kr(m, P, F, Vol), "한국")
    except Exception as e:  # noqa: BLE001
        print("한국 실패:", e)
