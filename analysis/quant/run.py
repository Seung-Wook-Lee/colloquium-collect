"""퀀트 22개 모델 실행 → 드라이브 '콜로키움 수집데이터/2_quant/'.

python analysis/quant/run.py            : 오늘 판정만 → 퀀트판정.csv (홈페이지 만들기 전, report.yml)
python analysis/quant/run.py --validate : 판정 + 2019년 이후 검증 → 퀀트검증.csv (quant.yml, 손으로 실행)
드라이브 파일은 한 실행에서 한 번만 받음(analysis/drive.py 기억). 쓰기는 기억을 지우지 않는 창구로(뒤 단계가 다시 받지 않게).
"""
import argparse
import base64
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import drive as DR  # noqa: E402
import quant as Q  # noqa: E402

DIR = "콜로키움 수집데이터/2_quant"


def put(name, df):
    raw = df.to_csv(index=False).encode("utf-8-sig")
    DR._call("put", path=f"{DIR}/{name}", data=base64.b64encode(raw).decode(), mime="text/csv")
    print(f"[드라이브] {DIR}/{name} {len(df)}줄")


def opt(name):
    try:
        return DR.wide(name)
    except Exception as e:  # noqa: BLE001
        print(f"[퀀트] {name} 못 읽음: {e}")
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    C, O, E = DR.wide("가격10년_종가"), opt("가격10년_시가"), opt("가격10년_EPS")
    if E is not None:
        E = E.apply(pd.to_numeric, errors="coerce")
    ext = {}
    for q in Q.ML:   # 학습 모델 결과(analysis/quant/ml.py, quant_ml.yml)
        try:
            ext[q] = Q.read(DR.call, f"모델_{q}.csv")
        except Exception as e:  # noqa: BLE001
            print(f"[퀀트] 모델_{q}.csv 못 읽음: {e}")
        print(f"[퀀트] {q} 학습 결과 " + (f"{len(ext[q])}줄" if ext.get(q) is not None else "없음"))
    out, mk, B = Q.run(C, O, E, ext=ext)
    T = Q.today(out, C)
    os.makedirs(a.out, exist_ok=True)
    T.to_csv(os.path.join(a.out, "퀀트판정.csv"), index=False, encoding="utf-8-sig")
    put("퀀트판정.csv", T)
    for t in ("009150.KS", "CIBR"):
        print(f"===== {t} =====\n" + T[T["종목"] == t].to_string(index=False))
    if a.validate:
        from watchlist import KR, US   # 관심 종목만 따로 채점(대표 12/7)
        V = pd.concat([Q.validate(out, mk, B, C), Q.validate(out, mk, B, C, only=[t for t, _ in US + KR])], ignore_index=True)
        V.to_csv(os.path.join(a.out, "퀀트검증.csv"), index=False, encoding="utf-8-sig")
        put("퀀트검증.csv", V)
        pd.set_option("display.width", 200)
        print(V.to_string(index=False))


if __name__ == "__main__":
    main()
