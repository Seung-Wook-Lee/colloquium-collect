"""홈페이지: 마켓센터 M01~M10 계산 → 드라이브 everydaydata 저장 → 홈페이지(HTML) 만들기

모든 코드의 기본 (대표님 12/13·12/14)
  1. 맨 앞에서 1주일치를 먼저 본다: 최근 1주일 안 날짜의 자료가 없으면 바로 멈추고 에러.
  2. 드라이브 창구 접속이 안 되면(접속 실패·HTTP 오류) 딱 1번만 더 해 보고, 그래도 안 되면 멈춘다.
  3. 자료가 없으면 "없다"는 에러를 내고 멈춘다. 다른 곳에서 받아 오지 않는다 (드라이브 자료만 씀).
  4. 그날 값이 비면 전날 값을 쓴다(최대 3거래일). 상장 전처럼 처음부터 없는 날은 비워 둔다.
  5. 멈추면 까닭을 멈춤.txt에 적고, 깃허브가 PR에 올려 클로드에게 알린다.

빠르게 (대표님 12/14 01:09 "DB는 그대로, 계산이 오래 걸리지 않게")
  드라이브 1_data 사본을 깃허브 캐시(폴더 사본/)에 둔다. 드라이브에는 목록을 1번 묻고,
  사본에 없거나 바뀐 파일(창구가 주는 id·크기가 다른 파일)만 받는다. 10년치를 매번 받지 않는다.

저장
  everydaydata/MarketCenter.parquet  6칸(번호·기업이름·티커·날짜·항목·값), 항목 = 값/켜짐, 묶음 줄 = 켜진 수·자료 수
  everydaydata/MarketCenter.html     홈페이지 (깃허브 실행 산출물 '홈페이지'로도 받음)
기준: 깃랩 MarketCenter/vote.py(162bd23), 대표님 12/14 00:50~00:52 번호 M01~M10, M05 그대로, M10 = 자산운용사 순매수 비율
필요한 시크릿: DRIVE_URL, DRIVE_TOKEN
"""
import base64
import io
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cta as C  # noqa: E402
import page as P  # noqa: E402

ROOT = "콜로키움 수집데이터"
SRC = f"{ROOT}/1_data"
OUT = f"{ROOT}/everydaydata"
COPY = "사본"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
NAMES = {"M01": "공포와 탐욕", "M02": "풋콜 비율 CPCE", "M03": "CTA", "M04": "VIX", "M05": "VIX ÷ VIX3M",
         "M06": "MOVE", "M07": "OVX", "M08": "하이일드 스프레드", "M09": "미국 10년물", "M10": "자산운용사 순매수 비율"}
RULE = {"M01": "15 이하", "M02": "0.7 이상", "M03": "−3σ 이하", "M04": "30 이상 켜짐, 25 아래 꺼짐", "M05": "1 이상",
        "M06": "99.75 이상, 5거래일 유지", "M07": "47.5 이상", "M08": "3.7% 이상", "M09": "4.8% 이상", "M10": "최근 52주 하위 10%"}
WANT = {"^GSPC", "^NDX", "^RUT", "^MOVE", "VIX", "VIX3M", "OVX", "CPCE", "DGS10", "BAMLH0A0HYM2", "13874A", "CNN_FG"}
N = [0]


class Stop(Exception):
    pass


def drive(action, **kw):
    """창구 접속 1번, 안 되면 딱 1번만 더 (대표님 12/14 01:13)."""
    err = ""
    for t in (1, 2):
        N[0] += 1
        try:
            r = requests.post(os.environ["DRIVE_URL"], timeout=300,
                              data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
            if r.status_code == 200:
                try:
                    out = r.json()
                except ValueError:
                    raise Stop(f"드라이브 {action} {kw.get('path', '')}: JSON이 아닌 답 {r.text[:200]!r}")
                if not out.get("ok"):
                    raise Stop(f"드라이브 {action} {kw.get('path', '')}: {out.get('error')}")
                return out
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            err = f"접속 실패 {type(e).__name__}: {str(e)[:200]}"
        print(f"[창구] {t}번째 접속 안 됨: {err}", flush=True)
        if t == 1:
            time.sleep(3)
    raise Stop(f"드라이브 {action} {kw.get('path', '')}: 2번 접속 모두 안 됨 ({err})")


def put_bytes(path, b):
    drive("put", path=path, data=base64.b64encode(b).decode())


# ---------------- 1_data 사본 맞추기 ----------------
def sync():
    files = drive("list", path=SRC)["files"]
    os.makedirs(COPY, exist_ok=True)
    man_p = os.path.join(COPY, "목록.json")
    man = json.load(open(man_p)) if os.path.exists(man_p) else {}
    sig = lambda f: str(f.get("id") or "") + "|" + str(f.get("size") or "") + "|" + str(f.get("updated") or f.get("modified") or "")
    keep = {f["name"]: sig(f) for f in files if f["name"].endswith(".parquet")}
    got = 0
    for name, s in sorted(keep.items()):
        p = os.path.join(COPY, name)
        if os.path.exists(p) and man.get(name) == s and (s != "||" or "daily_" not in name):
            continue   # 사본과 같음 (창구가 id·크기를 안 주면 연·월 파일은 이름으로, 하루 파일은 늘 다시 받음 — 작음)
        out = drive("get", path=f"{SRC}/{name}")
        if not out.get("found"):
            raise Stop(f"드라이브 자료 없음: 1_data/{name}")
        open(p, "wb").write(base64.b64decode(out["data"]))
        man[name] = s
        got += 1
    for name in list(man):
        if name not in keep:
            man.pop(name)
            if os.path.exists(os.path.join(COPY, name)):
                os.remove(os.path.join(COPY, name))
    json.dump(man, open(man_p, "w"), ensure_ascii=False)
    print(f"[사본] 1_data {len(keep)}개 중 드라이브에서 받은 것 {got}개 (나머지는 깃허브 사본)", flush=True)


def load():
    parts = []
    for name in sorted(os.listdir(COPY)):
        if name.endswith(".parquet") and not name.startswith(("기업자료_", "유니버스")):
            d = pd.read_parquet(os.path.join(COPY, name))
            parts.append(d[d["티커"].astype(str).isin(WANT)])
    d = pd.concat(parts)
    d["날짜"] = pd.to_datetime(d["날짜"].astype(str).str[:10])
    d = d.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    return d.pivot(index="날짜", columns=["티커", "항목"], values="값").sort_index()


def col(W, tick, item):
    if (tick, item) not in W:
        raise Stop(f"드라이브 1_data에 자료 없음: {tick} {item}")
    return W[(tick, item)].dropna()


def latch(x, on, off):
    out, lit = [], False
    for a in x.values:
        if a >= on:
            lit = True
        elif lit and a < off:
            lit = False
        out.append(lit)
    return pd.Series(out, index=x.index, dtype=float)


def compute(W):
    spx = col(W, "^GSPC", "종가")
    days = spx.index
    fill = lambda s: s.reindex(s.index.union(days)).ffill(limit=3).reindex(days)   # 빈 날은 전날 값(최대 3거래일)
    m = pd.DataFrame({"SPX": spx, "NDX": col(W, "^NDX", "종가"), "RUT": col(W, "^RUT", "종가")})
    m = m.reindex(m.index.union(days)).ffill(limit=3).reindex(days).dropna()
    vix, vix3m = col(W, "VIX", "종가"), col(W, "VIX3M", "종가")
    L, S_ = col(W, "13874A", "매수 계약"), col(W, "13874A", "매도 계약")
    ratio = ((L - S_) / (L + S_) * 100).dropna()          # 자산운용사 순매수 비율
    pct = ratio.rolling(52, min_periods=47).rank(pct=True) * 100
    raw = {"M01": col(W, "CNN_FG", "값"), "M02": col(W, "CPCE", "값"), "M03": C.cta(m)["CTA σ"],
           "M04": vix, "M05": (vix / vix3m).dropna(), "M06": col(W, "^MOVE", "종가"), "M07": col(W, "OVX", "종가"),
           "M08": col(W, "BAMLH0A0HYM2", "값"), "M09": col(W, "DGS10", "값"),
           "M10": ratio.reindex(ratio.index.union(days)).ffill(limit=8).reindex(days)}   # 주 1번 자료 → 다음 발표까지
    v = {k: (fill(s) if k != "M10" else s) for k, s in raw.items()}
    p10 = pct.reindex(pct.index.union(days)).ffill(limit=8).reindex(days)
    on = {"M01": v["M01"] <= 15, "M02": v["M02"] >= 0.7, "M03": v["M03"] <= -3.0,
          "M04": fill(latch(raw["M04"], 30, 25)) > 0, "M05": v["M05"] >= 1,
          "M06": fill((raw["M06"] >= 99.75).astype(int).rolling(5, min_periods=1).max()) > 0,
          "M07": v["M07"] >= 47.5, "M08": v["M08"] >= 3.7, "M09": v["M09"] >= 4.8, "M10": p10 <= 10}
    lit = pd.DataFrame({k: on[k].astype(float).where(v[k].notna() if k != "M10" else p10.notna()) for k in NAMES})
    val = pd.DataFrame(v)
    # 맨 앞 확인: 최근 1주일 안에 값이 있어야 함 (없으면 멈춤)
    wk = NOW - pd.Timedelta(days=7)
    late = [f"{k} {NAMES[k]}" for k in NAMES if val[k].dropna().empty or val[k].dropna().index.max() < wk]
    if late:
        raise Stop("최근 1주일 자료 없음: " + ", ".join(late))
    rows = []
    for k in NAMES:
        rows += [(k, NAMES[k], k, d, "값", float(x)) for d, x in val[k].dropna().items()]
        rows += [(k, NAMES[k], k, d, "켜짐", float(x)) for d, x in lit[k].dropna().items()]
    cnt, have = lit.sum(axis=1, min_count=1), lit.notna().sum(axis=1)
    for d in days:
        if have[d]:
            rows += [("M", "MarketCenter", "M", d, "켜진 수", float(cnt[d])), ("M", "MarketCenter", "M", d, "자료 수", float(have[d]))]
    out = pd.DataFrame(rows, columns=COLS)
    out["날짜"] = out["날짜"].dt.strftime("%Y-%m-%d")
    return out, val, lit, p10


def main():
    t0 = time.time()
    try:
        sync()
        out, val, lit, p10 = compute(load())
        buf = io.BytesIO()
        out.to_parquet(buf, index=False, compression="zstd")
        put_bytes(f"{OUT}/MarketCenter.parquet", buf.getvalue())
        print(f"[저장] everydaydata/MarketCenter.parquet {len(out)}줄, {out['날짜'].min()} ~ {out['날짜'].max()}", flush=True)
        html = P.build(val, lit, p10, NAMES, RULE, NOW)
        os.makedirs("site", exist_ok=True)
        open("site/index.html", "w").write(html)
        put_bytes(f"{OUT}/MarketCenter.html", html.encode())
        print(f"[저장] everydaydata/MarketCenter.html ({len(html) // 1024}KB)", flush=True)
        last = val.dropna(how="all").index.max()
        print(f"[마지막 날 {last:%Y-%m-%d}] 켜진 수 {int(lit.loc[last].sum())} / 자료 수 {int(lit.loc[last].notna().sum())}")
    except Stop as e:
        print(f"[멈춤] {e}\n[드라이브 요청 수] {N[0]}\n[실패로 끝냄]", flush=True)
        open("멈춤.txt", "w").write(f"홈페이지 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: {e}\n드라이브 요청 수: {N[0]}\n")
        sys.exit(1)
    print(f"[끝] 드라이브 요청 수 {N[0]}, 걸린 시간 {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main()
