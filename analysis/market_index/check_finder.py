"""퀀트센터 '기업 찾기' 그래프 자료 확인: 주가 5년 + EPS 최근 4분기 합 + 신뢰·예측구간이 실제 드라이브 자료로 만들어지는지."""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "quant")]
import drive as DR  # noqa: E402
import quant as Q  # noqa: E402

C = DR.wide("가격10년_종가")
print("종가", C.shape, C.index[-1])
F = {}
for f in ("가격10년_SEC재무", "가격10년_DART재무"):
    try:
        F[f] = DR.long(f)
        x = F[f]
        print(f, x.shape, "희석EPS 줄", (x["항목"] == "희석EPS").sum(), "종목", x.loc[x["항목"] == "희석EPS", "ticker"].nunique())
    except Exception:
        traceback.print_exc()
        F[f] = None
T = Q.read(DR.call, "퀀트판정.csv")
tick = sorted(T["종목"].unique())
G = Q.chart_data(C, F["가격10년_SEC재무"], F["가격10년_DART재무"], tick)
print("그래프 종목", len(G), "/", len(tick), "| EPS 있음", sum(bool(g["e"]) for g in G.values()),
      "| 띠", sum("b" in g for g in G.values()), "| 적자", sum("loss" in g for g in G.values()))
for t in ("NVDA", "SNOW", "AAPL", "005930.KS", "000660.KS", "278470.KS"):
    g = G.get(t)
    if not g:
        print(t, "없음")
        continue
    b = g.get("b") or {}
    print(t, "주가", len(g["p"]), g["p"][-1], "| EPS", len(g["e"]), g["e"][-1] if g["e"] else None,
          "| R²", b.get("r2"), "기울기", b.get("slope"), "| 적자" if "loss" in g else "")
miss = [t for t in tick if t in G and not G[t]["e"] and not t.startswith("^")]
print("EPS 없는 종목", len(miss), miss[:60])
