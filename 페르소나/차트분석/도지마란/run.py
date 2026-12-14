"""도지마 란 (堂島 蘭) 실행 — 페르소나는 홈페이지와 따로 선다 (대표님 12/15 04:55~04:56 "따로 만들어, 계속 페르소나를 늘려갈 거니까")

★ 안전장치가 이 코드의 1번이다 (대표님 12/13 20:33 · 12/14 01:13 · 12/15 04:50~04:55)
  1. 실패하면 에러 사인을 내고 멈춘다. 다시 시도하지 않는다. 끝없이 시도하지 않는다.
  2. 멈춘 까닭은 멈춤_도지마란.txt에 적고, 실행을 실패로 끝낸다 → 깃허브가 알림 PR에 글을 달아 클로드에게 바로 알린다.
  3. 드라이브 접속은 1번, 안 되면 딱 1번만 더. 그래도 안 되면 멈춘다.
  4. 많이 올리고 많이 받지 않는다: 드라이브에서 받는 것은 없음(깃허브 사본만 읽음), 올리는 것은 그날 요약 파일 하나(한도 300KB).
  5. 상장한 지 얼마 안 돼 자료가 짧은 종목만 비워 두고 넘어간다 (대표님 12/14 01:15). 그 밖의 자료 없음·계산 오류는 멈춤.

하는 일
  사본/ (1_data 사본, 홈페이지 실행이 맞춰 둔 것) → 50종목 차트 분석 →
    결과/도지마란.json            홈페이지가 그리는 전체 자료 (그래프 자료 포함)
    결과/도지마란_요약.json       첫 화면 칸에 쓸 요약
    드라이브 everydaydata/DojimaRan_daily_YYYYMMDD.json.gz   그날 종목마다 강조 한 줄·해석 글·지켜볼 것 (다른 페르소나·회의가 꺼내 씀)

실행: python 페르소나/차트분석/도지마란/run.py 사본 결과
필요한 시크릿(드라이브 올리기): DRIVE_URL, DRIVE_TOKEN — 없으면 올리기만 건너뛰지 않고 멈춘다.
"""
import base64
import gzip
import json
import os
import sys
import time

import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ran as RAN  # noqa: E402

NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
OUT = "콜로키움 수집데이터/everydaydata"
PUT_LIMIT = 300_000          # 그날 요약 파일 한도 (바이트)
STOPFILE = "멈춤_도지마란.txt"


class Stop(Exception):
    pass


def stop(msg):
    raise Stop(msg)


def drive(action, **kw):
    """드라이브 창구 접속 1번, 안 되면 딱 1번만 더, 그래도 안 되면 멈춤."""
    url, tok = os.environ.get("DRIVE_URL"), os.environ.get("DRIVE_TOKEN")
    if not url or not tok:
        stop("드라이브 시크릿(DRIVE_URL·DRIVE_TOKEN) 없음")
    err = ""
    for t in (1, 2):
        try:
            r = requests.post(url, timeout=(20, 120), data=json.dumps({"token": tok, "action": action, **kw}))
            if r.status_code == 200:
                out = r.json()
                if not out.get("ok"):
                    stop(f"드라이브 {action}: {out.get('error')}")
                return out
            err = f"HTTP {r.status_code}"
        except (requests.RequestException, ValueError) as e:
            err = f"{type(e).__name__}: {str(e)[:200]}"
        print(f"[창구] {t}번째 접속 안 됨: {err}", flush=True)
        if t == 1:
            time.sleep(3)
    stop(f"드라이브 {action}: 2번 접속 모두 안 됨 ({err})")


def load(copy):
    """사본 폴더의 가격 파일(앞이름 없는 연·월·하루 파일) + 유니버스 → 긴 표 L, 유니버스 U. 없으면 멈춤."""
    if not os.path.isdir(copy):
        stop(f"사본 폴더 없음: {copy}")
    up = os.path.join(copy, "유니버스50.parquet")
    if not os.path.exists(up):
        stop("사본에 유니버스50.parquet 없음")
    U = pd.read_parquet(up)
    U["티커"] = U["티커"].astype(str)
    names = [n for n in sorted(os.listdir(copy)) if n.endswith(".parquet") and (n[:1].isdigit() or n.startswith("daily_"))]
    if not names:
        stop("사본에 가격 파일 없음")
    L = pd.concat([pd.read_parquet(os.path.join(copy, n)) for n in names])
    L["티커"] = L["티커"].astype(str)
    L["날짜"] = pd.to_datetime(L["날짜"].astype(str).str[:10])
    L = L.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    if L.empty:
        stop("가격 줄 0개")
    print(f"[읽음] 가격 파일 {len(names)}개 · {len(L):,}줄 · 티커 {L['티커'].nunique()} · 유니버스 {len(U)}", flush=True)
    return L, U


def daily_summary(js, day):
    """그날 요약: 종목마다 강조 한 줄·해석 글·지켜볼 것 (그래프 자료는 빼서 작게)"""
    J = json.loads(js)
    rows = []
    for r in J["reps"]:
        S = r.get("S") or {}
        rows.append({"티커": r["t"], "이름": r["n"], "시장": r["m"], "자료기준": r.get("date"), "종가": r.get("close"),
                     "강조": S.get("head"), "해석": [[p[0], p[2]] for p in S.get("p", [])], "지켜볼것": S.get("watch"),
                     "비움": bool(r.get("none"))})
    return {"페르소나": "堂島 蘭 Dojima Ran", "날짜": day, "만든시각": f"{NOW:%Y-%m-%d %H:%M}", "종목": rows}


def main():
    copy = sys.argv[1] if len(sys.argv) > 1 else "사본"
    res = sys.argv[2] if len(sys.argv) > 2 else "결과"
    t0 = time.time()
    try:
        L, U = load(copy)
        try:
            js, summ, miss = RAN.report(U, L)
        except RAN.RanStop as e:
            stop(str(e))
        except Exception as e:   # noqa: BLE001
            stop(f"계산 오류 {type(e).__name__}: {str(e)[:300]}")
        os.makedirs(res, exist_ok=True)
        open(os.path.join(res, "도지마란.json"), "w").write(js)
        json.dump({**summ, "miss": miss}, open(os.path.join(res, "도지마란_요약.json"), "w"), ensure_ascii=False)
        day = summ.get("date") or f"{NOW:%Y-%m-%d}"
        blob = gzip.compress(json.dumps(daily_summary(js, day), ensure_ascii=False).encode())
        if len(blob) > PUT_LIMIT:
            stop(f"그날 요약 파일 {len(blob):,}바이트가 한도 {PUT_LIMIT:,}바이트를 넘음 → 올리지 않음")
        name = f"DojimaRan_daily_{day.replace('-', '')}.json.gz"
        have = {f["name"] for f in drive("list", path=OUT).get("files", [])}
        if name in have:
            print(f"[드라이브] {name} 이미 있음 → 올리지 않음", flush=True)
        else:
            drive("put", path=f"{OUT}/{name}", data=base64.b64encode(blob).decode())
            print(f"[드라이브] everydaydata/{name} 올림 ({len(blob):,}바이트)", flush=True)
        for m in miss:
            print(f"  - {m}", flush=True)
        print(f"[끝] 도지마 란 {summ['n']}종목 · 자료 기준 {day} · 걸린 시간 {time.time() - t0:.0f}초", flush=True)
    except Stop as e:
        print(f"[멈춤] 도지마 란: {e}\n[실패로 끝냄] 다시 시도하지 않음", flush=True)
        open(STOPFILE, "w").write(f"도지마 란 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: {e}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
