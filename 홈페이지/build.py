"""홈페이지: 다섯 센터(마켓·밸류·차트·수급·퀀트)와 도지마 란(차트 분석 페르소나) 계산 → 예전 잠금 홈페이지(깃허브 페이지)로 올림 + 마켓센터 결과 드라이브 everydaydata 저장

모든 코드의 기본 (대표님 12/13·12/14)
  1. 드라이브 창구 접속이 안 되면(접속 실패·HTTP 오류) 딱 1번만 더 해 보고, 그래도 안 되면 멈춘다.
  2. ★대원칙 (12/14 01:37): 자료가 비어 있거나 없으면 결측치로 비워 두고 넘어간다. 그 칸·그 그림만 비고 나머지는 다 만든다.
     다른 곳에서 받아 오지 않는다 (드라이브 자료만 씀). 결측 목록은 실행 기록 끝에 찍는다.
  3. 당일 값이 비면 전날 값을 쓴다(최대 3거래일). 상장 전처럼 처음부터 없는 날은 비워 둔다.
  4. 멈추면 까닭을 멈춤.txt에 적고, 깃허브가 PR에 올려 클로드에게 알린다.

빠르게 (대표님 12/14 01:09 "DB는 그대로, 계산이 오래 걸리지 않게")
  드라이브 1_data 사본을 깃허브 캐시(폴더 사본/)에 둔다. 드라이브에는 목록을 1번 묻고,
  사본에 없거나 바뀐 파일(창구가 주는 id·크기가 다른 파일)만 받는다. 10년치를 매번 받지 않는다.

내보내기
  everydaydata/MarketCenter.parquet  6칸(번호·기업이름·티커·날짜·항목·값), 항목 = 값/켜짐, 묶음 줄 = 켜진 수·자료 수
  _site/index.html + _site/content.enc.json  예전 잠금 홈페이지(StaticCrypt 비밀번호 화면 + 공개키로 잠근 묶음) → 깃허브 페이지
기준: 깃랩 MarketCenter/vote.py(162bd23), 대표님 12/14 00:50~00:52 번호 M01~M10, M05 그대로, M10 = 자산운용사 순매수 비율
필요한 시크릿: DRIVE_URL, DRIVE_TOKEN
"""
import base64
import gzip
import io
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import centers as X  # noqa: E402
import chartbox as CB  # noqa: E402
import cta as C  # noqa: E402
import page as P  # noqa: E402
import quant as QT  # noqa: E402
import turning as TB  # noqa: E402


ROOT = "콜로키움 수집데이터"
SRC = f"{ROOT}/1_data"
OUT = f"{ROOT}/everydaydata"
COPY = "사본"
COLS = ["번호", "기업이름", "티커", "날짜", "항목", "값"]
NOW = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None)
NAMES = {"M01": "Fear & Greed", "M02": "CPCE", "M03": "CTA", "M04": "VIX", "M05": "VIX ÷ VIX3M",
         "M06": "MOVE", "M07": "OVX", "M08": "High Yield Spread", "M09": "US 10Y Treasury", "M10": "자산운용사 순매수 비율"}
RULE = {"M01": "15 이하", "M02": "0.7 이상", "M03": "−3σ 이하", "M04": "30 이상 켜짐, 25 아래 꺼짐", "M05": "1 이상",
        "M06": "99.75 이상, 5거래일 유지", "M07": "47.5 이상", "M08": "3.7% 이상", "M09": "4.8% 이상", "M10": "최근 52주 하위 10%"}
WANT = {"^GSPC", "^NDX", "^RUT", "^MOVE", "VIX", "VIX3M", "OVX", "CPCE", "DGS10", "BAMLH0A0HYM2", "13874A", "CNN_FG"}
N = [0]
GOT, PUT = [0], [0]   # 드라이브에서 받은 바이트, 올린 바이트
LIMIT = 1_000_000      # 한 실행에서 드라이브에서 받는 양 한도: 넘으면 멈추고 대표님 허락 (대표님 12/14 05:09)
MISS = []   # 결측 목록 (대표님 12/14 01:37)
WARN = []   # 코드 오류로 비운 칸: 홈페이지는 만들되 경고.txt로 클로드에게 바로 알림 (대표님 12/15 04:55 "바로 알리고")
PRICE = ["시가", "고가", "저가", "종가", "거래량"]


class Stop(Exception):
    pass


def drive(action, **kw):
    """창구 접속 1번, 안 되면 딱 1번만 더 (대표님 12/14 01:13)."""
    err = ""
    for t in (1, 2):
        N[0] += 1
        try:
            r = requests.post(os.environ["DRIVE_URL"], timeout=(20, 300),
                              data=json.dumps({"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}))
            if r.status_code == 200:
                try:
                    out = r.json()
                except ValueError:
                    raise Stop(f"드라이브 {action} {kw.get('path', '')}: JSON이 아닌 답 {r.text[:200]!r}")
                if not out.get("ok"):
                    raise Stop(f"드라이브 {action} {kw.get('path', '')}: {out.get('error')}")
                if action == "get" and out.get("data"):
                    GOT[0] += len(out["data"]) * 3 // 4
                    if GOT[0] > LIMIT:
                        raise Stop(f"드라이브에서 받은 양 {GOT[0] / 1e6:.2f}MB가 한도 {LIMIT / 1e6:.0f}MB를 넘음 ({kw.get('path', '')}) → 대표님 허락 필요")
                if action == "put":
                    PUT[0] += len(kw.get("data", "")) * 3 // 4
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
    if not man:   # 사본이 없음(처음, 또는 깃허브 캐시가 7일 안 쓰여 지워짐) — 대표님 12/16 21:21 "알리고 허락 받은 뒤에 1번을 받습니다"
        size = sum(int(f.get("size") or 0) for f in files if f["name"].endswith(".parquet"))
        if os.environ.get("FULL") != "예":
            raise Stop(f"작업 사본이 없어 1_data 전부({len(files)}개, {size / 1e6:.1f}MB) 받기가 필요합니다 → 받지 않고 멈춤. "
                       "대표님 허락 뒤 단추 입력 '사본 전부 받기 = 예'로 1번만 받습니다")
        global LIMIT
        LIMIT = max(LIMIT, int(size * 1.2) + 1_000_000)
        WARN.append(f"대표님 허락으로 1_data 전부 받음 ({len(files)}개, {size / 1e6:.1f}MB)")
        print(f"[사본] 사본 없음 · 대표님 허락(입력 '예') → 1_data 전부 받기 {size / 1e6:.1f}MB", flush=True)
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
    """사본 전체 → L(긴 표: 가격·시장·MOVE·배당·수급), F(기업자료_ 분기 재무), U(유니버스50)"""
    parts, fin = [], []
    for name in sorted(os.listdir(COPY)):
        if not name.endswith(".parquet") or name.startswith("유니버스"):
            continue
        d = pd.read_parquet(os.path.join(COPY, name))
        (fin if name.startswith("기업자료_") else parts).append(d)
    L = pd.concat(parts)
    L["티커"] = L["티커"].astype(str)
    L["날짜"] = pd.to_datetime(L["날짜"].astype(str).str[:10])
    L = L.drop_duplicates(["티커", "항목", "날짜"], keep="last")
    F = pd.concat(fin) if fin else pd.DataFrame(columns=COLS)
    F["티커"] = F["티커"].astype(str)
    U = pd.read_parquet(os.path.join(COPY, "유니버스50.parquet"))
    U["티커"] = U["티커"].astype(str)
    print(f"[읽음] {len(L):,}줄 (티커 {L['티커'].nunique()}), 분기 재무 {len(F):,}줄, 유니버스 {len(U)}", flush=True)
    return L, F, U


def market_wide(L):
    x = L[L["티커"].isin(WANT)]
    return x.pivot(index="날짜", columns=["티커", "항목"], values="값").sort_index()


def col(W, tick, item):
    """자료가 없으면 결측(빈 줄)으로 두고 넘어감 (대원칙)"""
    if (tick, item) not in W:
        MISS.append(f"마켓: 드라이브 1_data에 {tick} {item} 없음")
        return pd.Series(dtype=float)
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


def lock_bytes(raw, pubkey_path):
    """예전 잠금 그대로 (analysis/report/site_pack.py): 묶음은 AES-256-GCM, 그 열쇠는 공개키(RSA-OAEP SHA-256)로 잠금.
    푸는 개인키는 비밀번호로 잠근 첫 화면(site/index.html) 안에만 있다."""
    pub = serialization.load_pem_public_key(open(pubkey_path, "rb").read())
    key, iv = AESGCM.generate_key(bit_length=256), os.urandom(12)
    data = AESGCM(key).encrypt(iv, raw, None)
    ek = pub.encrypt(key, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    b = lambda x: base64.b64encode(x).decode()   # noqa: E731
    return {"key": b(ek), "iv": b(iv), "data": b(data)}


def turning_input(L):
    """바닥 찾기 그래프 입력 (turning.py가 쓰는 칸 이름)"""
    W = L[L["항목"].isin(PRICE)].pivot_table(index="날짜", columns=["티커", "항목"], values="값", aggfunc="last").sort_index()
    D = pd.DataFrame(index=W.index)
    for t, k in (("^GSPC", "SPX"), ("QQQ", "QQQ"), ("RSP", "RSP"), ("NVDA", "NVDA"), ("SPYG", "SPYG"), ("BIL", "BIL"),
                 ("IWF", "IWF"), ("IWD", "IWD"), ("MGK", "MGK")):
        for it, suf in (("종가", ""), ("고가", "_HIGH"), ("저가", "_LOW"), ("거래량", "_VOL")):
            if (t, it) in W:
                D[k + suf] = W[(t, it)]
    return D


FULL = {"M02": "Cboe Equity Put/Call Ratio · 주식 옵션 풋 ÷ 콜 거래량",
        "M03": "Commodity Trading Advisor · 추세 추종 펀드 포지션 추정",
        "M04": "Cboe Volatility Index · S&P500 30일 예상 변동성",
        "M05": "VIX3M = 3개월 예상 변동성",
        "M06": "ICE BofA MOVE Index · 미국 국채 예상 변동성",
        "M07": "Cboe Crude Oil Volatility Index · 원유 예상 변동성"}   # 약자 풀이 (대표님 12/15 15:48)


def mk_table(T):
    """번호 → 신호등 → 지표(약자 풀이 작게) 순 (대표님 12/15 15:48 "신호등을 번호 다음에")"""
    h = P.table(T, ["번호", "신호", "지표", "켜짐 기준", "값", "날짜"], hi=None).replace("<table class='t'>", "<table class='t mk'>")
    h = h.replace("<span>@ON@</span>", "<span class='lamp on' title='켜짐'></span>").replace("<span>@OFF@</span>", "<span class='lamp off' title='꺼짐'></span>")
    for k, f in FULL.items():
        nm = P.esc(NAMES[k])
        h = h.replace(f"<span>{nm}</span>", f"<span>{nm}<small class='full'>{P.esc(f)}</small></span>", 1)
    return h


def section_market(val, lit, p10, now):
    last = val.dropna(how="all").index.max()
    lt = lit.loc[last] if last is not None and last == last else pd.Series(dtype=float)
    rows = []
    for k in NAMES:
        v = val[k].dropna()
        o = lt.get(k, np.nan)
        rows.append({"번호": k, "지표": NAMES[k], "켜짐 기준": RULE[k],
                     "값": (f"{v.iloc[-1]:.2f}" if len(v) else "") + (f" (52주 백분위 {p10.dropna().iloc[-1]:.0f})" if k == "M10" and p10.notna().any() else ""),
                     "날짜": f"{v.index[-1]:%Y-%m-%d}" if len(v) else "", "신호": "@ON@" if o == 1 else ("@OFF@" if o == 0 else "")})
    T = pd.DataFrame(rows)
    imgs = [P.bars(k, NAMES[k], RULE[k], val[k], lit[k], now) for k in NAMES]
    n_on, n_have = int(lt.sum()) if len(lt) else 0, int(lt.notna().sum()) if len(lt) else 0
    body = (f"<div class='ts-big'><div class='k'><b>{n_on} / {n_have}</b><span>켜진 기준 수 / 자료 있는 기준 수 · 기준일 {last:%Y-%m-%d}</span></div>"
            f"<div class='k'><b>Sandass</b><span>바닥 신호 (지금 10개 기준) · Pandass(고점 경고)는 구성 대기</span></div></div>"
            + mk_table(T)
            + "<h4>그래프 (켜진 날 빨간 막대, 점선 = 켜짐 기준)</h4><div class='ts-grid'>" + "".join(P.img(b, NAMES[k]) for b, k in zip(imgs, NAMES)) + "</div>")
    card = P.card(1, "Market Center", f"{n_on}", f"/{n_have}", f"켜진 바닥 기준 수 (기준일 {last:%Y-%m-%d})",
                  [("켜진 것", ", ".join(NAMES[k] for k in NAMES if lt.get(k) == 1) or "없음")])
    return P.section(1, "Market Center", body), card, [b for b in imgs if b]


RSB = ("상대 강도 (나스닥100)", "상대 강도 (SPYM)")   # 막대를 그릴 칸 (대표님 12/15 15:46 "보고 싶은 마음이 생겨야지")


def _vnum(c, x):
    if x is None or x != x:
        return None
    if c == "PBR":
        return f"{x:.2f}"
    if c == "피오트로스키 F점수":
        return f"{x:.0f}"
    if c.startswith("상대 강도"):
        return f"{x:+.1f}"
    return f"{x:.1f}"


VUNIT = {"ROE": "%", "매출 증가율": "%", "영업이익률": "%", "배당수익률": "%", "총이익 ÷ 총자산": "%", "상대 강도 (나스닥100)": "%p", "상대 강도 (SPYM)": "%p"}


WEEK = "월화수목금토일"


def meet_at(now):
    """첫 화면 Meeting Room에 적을 다음 회의 시각 — 회의는 매일 오전 10시·밤 10시 (프로젝트 지침 12번)."""
    t = now.normalize() + pd.Timedelta(hours=10)
    if now >= t:
        t += pd.Timedelta(hours=12)
    if now >= t:
        t = now.normalize() + pd.Timedelta(days=1, hours=10)
    return f"{t:%Y-%m-%d} ({WEEK[t.weekday()]}) {t:%H:%M}"


def _vcard(r, show, vals):
    """기업 하나 = 카드 하나. 번호는 작게, 티커(한국은 이름)와 값은 굵게. 누르면 같은 카드가 넓어지며 모든 값 (대표님 12/16 05:42)"""
    us = r.get("시장") == "미국"
    nm = str(r.get("티커") if us else r.get("이름") or r.get("티커"))
    sub = str(r.get("이름") or "") if us else str(r.get("티커") or "")

    def cell(c, cls):
        v = _vnum(c, r.get(c))
        tone = (" p" if r.get(c) > 0 else " n") if (v is not None and c.startswith("상대 강도")) else ""
        dv = f" data-{c.replace(' ', '').replace('(', '').replace(')', '')}='{float(r.get(c))}'" if v is not None and cls == "m" else ""
        mk = {"PER": "per", "PBR": "pbr", "영업이익률": "opm", "ROE": "roe", "배당수익률": "dy"}.get(c, "")
        return (f"<div class='{cls} {mk}'{dv}><span>{P.esc(c.replace(' (나스닥100)', '').replace('상대 강도', '상대 강도 나스닥100') if cls == 'm' else c)}</span>"
                f"<b class='{tone.strip()}'>{v if v is not None else '—'}<small>{VUNIT.get(c, '') if v is not None else ''}</small></b></div>")
    keys = " ".join(f"data-k{i}='{float(r.get(c))}'" for i, c in enumerate(show) if r.get(c) is not None and r.get(c) == r.get(c))
    return (f"<div class='vco' data-no='{P.esc(str(r.get('번호', '')))}' {keys}><div class='vtop'><b class='vt'>{P.esc(nm)}</b><span class='vs'>{P.esc(sub)}</span>"
            f"<i class='vno'>{P.esc(str(r.get('번호', '')))}</i></div><div class='vm'>{''.join(cell(c, 'm') for c in show)}</div>"
            f"<div class='vall'>{''.join(cell(c, 'a') for c in vals if c not in show)}</div></div>")


def perf_ndx(V, Cl):
    """나스닥100 대비 성과 표 (대표님 12/16 05:42 "나스닥 대비 퍼포먼스는 표로"): 종목 수익률 − 나스닥100 수익률, %p.
    기간 1·3·6개월(21·63·126거래일), 올해(지난해 마지막 거래일부터), 1년(252거래일). 미국 기업·미국 ETF"""
    b = Cl.get("^NDX", pd.Series(dtype=float)).dropna()
    rows = []
    for _, r in V[V["시장"] == "미국"].iterrows():
        c = Cl.get(str(r["티커"]), pd.Series(dtype=float)).dropna()
        out = {"번호": r.get("번호", ""), "티커": r["티커"], "구분": "ETF" if r["구분"] == "ETF" else "기업"}
        for k, n in (("1개월", 21), ("3개월", 63), ("6개월", 126), ("1년", 252)):
            out[k] = ((c.iloc[-1] / c.iloc[-1 - n]) - (b.asof(c.index[-1]) / b.asof(c.index[-1 - n]))) * 100 if len(c) > n and len(b) and b.index[0] <= c.index[-1 - n] else np.nan
        if len(c) and len(b):
            y0 = c.index[-1].year
            p0 = c[c.index.year < y0]
            q0 = b[b.index.year < y0]
            out["올해"] = ((c.iloc[-1] / p0.iloc[-1]) - (b.asof(c.index[-1]) / q0.iloc[-1])) * 100 if len(p0) and len(q0) else np.nan
        rows.append(out)
    # 표 대신 그래프 (대표님 12/16 05:51 "아래 것은 대책이 없다, 그래프로"): 기간 단추로 고르는 가로 막대, 잘한 순
    per = ["1개월", "3개월", "6개월", "올해", "1년"]
    js = json.dumps([{"t": str(r["티커"]), "e": r["구분"] == "ETF", "v": [None if (r.get(k) is None or r.get(k) != r.get(k)) else round(float(r[k]), 1) for k in per]} for r in rows],
                    ensure_ascii=False)
    day = f"{b.index[-1]:%Y-%m-%d}" if len(b) else ""
    btn = "".join(f"<button data-p='{i}' class='{'on' if i == 0 else ''}'>{k}</button>" for i, k in enumerate(per))
    return (f"<div class='vgrp vperf'><div class='vgh'>Performance vs Nasdaq 100<span class='vnote'>종목 수익률 − 나스닥100 수익률 (%p) · {day} 종가</span>"
            f"<span class='vsort'>{btn}</span></div><div class='vpcard'><div class='vpb'></div></div>"
            f"<script type='application/json' class='vpd'>{js}</script></div>")


def section_value(V, Cl=None):
    """밸류 센터 = 기업 카드 (대표님 12/16 05:41~05:42 "카드로 이어지게 하라고 했는데, 디자인도 카드처럼").
    맨 위 '강한 3개'(CCL·LLY 등)는 뺌 (05:42 "한 시대 지나간 것")"""
    vals = [n for n, *_ in X.VALUE]
    co = V[V["구분"] != "ETF"]
    et = V[V["구분"] == "ETF"]
    grp_ = []
    for name, df, show in (("미국 기업", co[co["시장"] == "미국"], ["PER", "PBR", "영업이익률", "ROE"]),
                           ("한국 기업", co[co["시장"] == "한국"], ["PER", "PBR", "영업이익률", "ROE"]),
                           ("미국 ETF", et[et["시장"] == "미국"], ["배당수익률"]),
                           ("한국 ETF", et[et["시장"] == "한국"], ["배당수익률"])):
        if not len(df):
            continue
        btn = "".join(f"<button data-i='{i}'>{P.esc(c.replace(' (나스닥100)', ''))}</button>" for i, c in enumerate(show))
        cards = "".join(_vcard(r, show, vals) for _, r in df.iterrows())
        grp_.append(f"<div class='vgrp'><div class='vgh'>{name}<i>{len(df)}</i><span class='vsort'><button class='on' data-i='no'>번호</button>{btn}</span></div>"
                    f"<div class='vgrid'>{cards}</div></div>")
    pf = perf_ndx(V, Cl) if Cl is not None else ""
    grp_.insert(1, pf)   # 미국 기업 카드 다음에 나스닥100 대비 성과 표
    body = f"<div class='vc'>{''.join(grp_)}<h4>기준</h4>{P.rules(X.VALUE)}</div>"
    card = P.card(3, "Value Center", f"{len(co)}", f" + ETF {len(et)}", "기업 카드 (누르면 모든 값)",
                  [("미국 · 한국 기업", f"{int((co['시장'] == '미국').sum())} · {int((co['시장'] == '한국').sum())}")])
    return P.section(3, "Value Center", body), card


def section_chart(T, figs, lines, cc=None, rr=None):
    cols = ["이름", "티커"] + [n for n, *_ in X.CHART]
    up5 = int((T.get("5개월선 대비", pd.Series(dtype=float)) > 0).sum())
    have5 = int(T.get("5개월선 대비", pd.Series(dtype=float)).notna().sum())

    def hi(c, x):
        if c == "RSI(14일)":
            return "up" if x <= 30 else ("dn" if x >= 70 else "")
        if c == "스토캐스틱(14·3일)":
            return "up" if x <= 20 else ("dn" if x >= 80 else "")
        if c == "볼린저 밴드 위치":
            return "up" if x < 0 else ("dn" if x > 1 else "")
        if c in ("MACD(12·26·9일)", "50일선 − 200일선", "5개월선 대비", "OBV 20일 변화", "장기선 대비 (미국 150일·한국 120일)", "200일선 대비"):
            return "up" if x > 0 else "dn"
        return ""
    fmt = {"볼린저 밴드 위치": "{:.2f}", "업종 안 순위": "{:.0f}", "MACD(12·26·9일)": "{:.2f}"}
    TITLE = {1: "1. QQQ:RSP 앵커드 VWAP", 2: "2. S&P500 2023~2026 + CTM", 4: "3. NVDA 앵커드 VWAP·피보나치", 6: "4. S&P500 이동평균 묶음 (지금)",
             7: "5. SPYG:BIL 일목", 8: "6. IWF:IWD 월봉 + 2016 추세선", 9: "7. MGK 주봉 + CTM-MGK"}
    def near(z):
        """11/23 대표님 "너무 복잡하지 않게": 돌파·닿은 선 + 바로 위·아래 선만 (대상마다)"""
        out = []
        for _, g_ in z.groupby("대상", sort=False):
            gap = pd.to_numeric(g_["차이"].astype(str).str.replace("%", "").str.replace("점", ""), errors="coerce")
            keep = g_["상태"].astype(str).str.contains("돌파|닿음")
            up, dn = gap[gap > 0], gap[gap < 0]
            if len(up):
                keep |= g_.index == up.idxmin()
            if len(dn):
                keep |= g_.index == dn.idxmax()
            out.append(g_[keep])
        return pd.concat(out) if out else z.iloc[:0]
    g = ""
    for i in (1, 2, 4, 6, 7, 8, 9):
        g += f"<h4>{TITLE[i]}</h4>" + (P.img(figs[i], TITLE[i]) if figs.get(i) else "<div class='ts-note'>결측: 이 그래프에 쓸 자료가 비어 그리지 못했습니다.</div>")
        if lines is not None and len(lines):
            z = near(lines[lines["그림"] == i])
            if len(z):
                g += P.table(z, ["대상", "대상 값", "기준선", "선 값", "차이", "상태", "기준일"], hi=None)
        if i == 2:
            g += "<h4>2-1. 비교: S&P500 1994~2002 + CTM (닷컴 붕괴)</h4>" + P.img(figs.get("2-1"), "2-1")
        if i == 6:
            g += "<h4>4-1. 비교: S&P500 1999~2000 이동평균 묶음</h4>" + P.img(figs.get("4-1"), "4-1")
    # 차트 센터 = 도지마 란 명함 → 도지마 란 화면 전부 → 맨 아래 회의용 바닥 찾기 그래프 (대표님 12/15 22:03)
    if rr:
        js, summ = rr
        top = ("<div class='ranhead'><div class='mono'>蘭</div><div><div class='nm'>堂島 蘭</div><div class='en'>Dojima Ran</div>"
               "<div class='role'>Chart Center 센터장</div>"
               f"<div class='st'>이번 주 주봉 MACD 상승 전환 {len(summ['turn'])}종목 · 주봉 2단계 {len(summ['s2'])}/{summ['n']}종목</div></div></div>"
               "<div id='ran'><div class='rlist'></div><div class='rbody'></div></div>"
               f"<script type='application/json' id='randata'>{js}</script>")
    else:
        top = "<div class='ts-note'>결측: 오늘 도지마 란 분석이 멈춰 종목 보고서를 싣지 못했습니다. 클로드에게 알림이 갔습니다.</div>"
    body = (top + "<h4 style='font-size:1.25rem;margin-top:40px'>회의용 · 바닥 찾기 그래프 7장</h4>"
            + "<div class='ts-note'>2-1·4-1은 혼자 보는 기준이 아니라 바로 위 그래프와 비교하는 그림입니다. "
              "우리 DB가 2016년부터라 1994~2002년은 다시 그릴 수 없어 그때 받은 그림을 그대로 둡니다.</div>" + g)
    card = P.card(4, "Chart Center", f"{up5}", f"/{have5}", "5개월선 위 종목 수 (미국·한국)",
                  [("바닥 찾기 그래프", f"{sum(1 for i in (1, 2, 4, 6, 7, 8, 9) if figs.get(i))} / 7장 그림")])
    return P.section(4, "Chart Center", body), card


def section_flow(Fd):
    cta = Fd["cta"]
    dg = Fd["dg"]
    dg20 = (dg / dg.shift(20) - 1) * 100 if len(dg) else dg
    c_last = cta.dropna().iloc[-1] if len(cta.dropna()) else np.nan
    RG, IX = Fd.get("regime", {}), Fd.get("ix", {})
    rg_g = ""
    for nm, s in RG.items():
        px = IX.get(nm, pd.Series(dtype=float))
        if len(s):
            run = int((s[::-1] == s.iloc[-1]).cumprod().sum())
            # 대표님 12/15 15:43: '강세·약세' 큰 굵은 글자는 촌스럽고 단정적 → 큰 글자 없이 모델이 나눈 기준(수익이 높았던/낮았던 국면) 그대로 작게
            big = ("", f"점프 모델 · {'수익이 높았던' if s.iloc[-1] == 1 else '수익이 낮았던'} 국면 {run}거래일째 ({s.index[-1]:%m-%d})")
            px = px[px.index >= s.index[0]]
        else:
            big, px = ("", f"{nm} 국면 (자료 없음, 결측)"), pd.Series(dtype=float)
        rg_g += P.lw(px, nm, "", 0 if nm == "코스피" else 2, "regime", reg=s if len(s) else None, big=big)
    r_ = Fd["ratio"].dropna()
    dg_last, dg20_last = (dg.dropna().iloc[-1] if len(dg.dropna()) else np.nan), (dg20.dropna().iloc[-1] if len(dg20.dropna()) else np.nan)
    us = ("<div class='lwrow'>"
          + P.lw(cta, "CTA (σ)", "σ", 2, ref=[-3.0, 3.0], band=[[3.0, "rgba(11,90,53,.55)", 1], [-3.0, "rgba(219,39,119,.50)", 0]],
                 big=(P.num(c_last, "{:.2f}σ") or "—", "CTA (−3σ 아래 = 많이 판 상태, +3σ 위 = 많이 산 상태)"))
          + P.lw(r_, "자산운용사 순매수 비율", "%", 1, big=(P.num(r_.iloc[-1] if len(r_) else np.nan, "{:.1f}%") or "—", "자산운용사 순매수 비율"))
          + P.lw(dg, "SPDR 방어 ÷ 성장", "", 3,
                 big=(P.num(dg_last, "{:.3f}") or "—", "방어(XLP·XLU·XLV) ÷ 성장(XLK·XLY·XLC), 오르면 방어 쏠림", f"20일 변화 {P.num(dg20_last, '{:+.1f}%') or '—'}"))
          + "</div>"
          + "<h4 class='en sm'>Market Regime — Jump Model <span style='font-size:.8rem;font-weight:500;color:#64748b'>배경: 초록 = 수익이 높았던 국면 · 분홍 = 낮았던 국면</span></h4>"
          + "<div class='lwrow'>" + rg_g + "</div>"
          + "<div class='ts-note'>미국 공매도 잔고 일수·증감(FINRA)과 미국 ETF 좌수는 드라이브에 자료가 없어 결측입니다. "
            "SPDR 업종 ETF는 자금 유입 자료가 없어 가격 비율로 봅니다. XLK·XLY·XLU는 2025-12-05 2대1 분할 전 가격을 2로 나눠 맞췄습니다.</div>")
    day = Fd["kr_day"]
    if day is None:
        kr = "<div class='ts-note'>한국장 수급(외국인·기관·개인 일별 순매수)은 월요일 저녁 8시 수집 뒤 채워집니다. 한투가 오후 3시 40분 전에는 이 자료를 주지 않습니다.</div>"
        kr_n, kr_sub = "—", "저녁 8시 수집 뒤 채움"
    else:
        st = Fd["kr_stock"]
        both = st[(st.get("외국인", 0) > 0) & (st.get("기관", 0) > 0)]["이름"].tolist() if len(st) else []
        per, bx = Fd.get("kr_per", {}), ""
        for m_ in ("KOSPI", "KOSDAQ"):
            row = ""
            for nm in ("1일", "1주일", "1개월", "1년"):
                if (m_, nm) not in per:
                    continue
                v, n, full = per[(m_, nm)]
                row += P.vbars(f"{m_} {nm}", [(w, v.get(w, np.nan)) for w in ("외국인", "기관", "개인")], "백만원",
                              "" if full else f"자료가 {n}거래일뿐이라 그만큼만 더함")
            if row:
                bx += f"<div class='bxrow'>{row}</div>"
        kr = (f"<div class='ts-sub'>기준일 {day:%Y-%m-%d}</div>" + bx
              + "<div class='ts-grid'>" + "".join(P.img(P.hbar(st.set_index("이름")[who], f"{who} 순매수 {day:%m-%d}"), who)
                                                  for who in ("외국인", "기관", "개인") if who in st) + "</div>"
              + f"<div class='ts-note'>외국인·기관 동시 순매수: {', '.join(both) or '없음'}. 한국 ETF 좌수·공매도는 드라이브에 자료가 없어 결측입니다.</div>")
        n_buy = int((st.get("외국인", pd.Series(dtype=float)) > 0).sum()) if len(st) else 0
        kr_n, kr_sub = f"{n_buy}", f"한국 외국인 순매수 종목 수 ({day:%m-%d})"
    body = ("<h4 class='en'>1. US Market Flow</h4>" + us
            + "<h4 class='en'>2. Korea Market Flow</h4>" + kr
            + "<h4>기준</h4>" + P.rules(X.FLOW_US + [(a, b) for a, b in X.FLOW_KR]))
    card = P.card(2, "Flow Analysis Center", f"{P.num(c_last, '{:.1f}')}σ", "", "CTA (미국장 먼저)",
                  [("한국장", f"{kr_n} · {kr_sub}")])
    return P.section(2, "Flow Analysis Center", body), card, []


def section_quant(tabs, w, U):
    cols = ["이름"] + [str(i) for i in QT.NAMES] + ["매수 수", "매도 수"]
    word = {1.0: "매수", -1.0: "매도", 0.0: "—"}
    hi = lambda c, x: ""  # noqa: E731
    body = ""
    top = []
    for mkt in ("미국", "한국"):
        day, p = tabs.get(mkt, (None, pd.DataFrame()))
        if day is None or not len(p):
            body += f"<h4>{mkt}</h4><div class='ts-note'>자료 없음 (결측)</div>"
            continue
        t = p.copy()
        t.columns = [str(c) for c in t.columns]
        for i in QT.NAMES:
            t[str(i)] = t[str(i)].map(lambda x: word.get(x, ""))
        html = P.table(t, cols, {"매수 수": "{:.0f}", "매도 수": "{:.0f}"}, hi)
        html = html.replace("<td class=''>매수</td>", "<td class='qb'>매수</td>").replace("<td class=''>매도</td>", "<td class='qs'>매도</td>")
        body += f"<h4>{mkt} — 기준일 {day:%Y-%m-%d}</h4>" + html
        top += [f"{r['이름']} {int(r['매수 수'])}" for _, r in p.head(3).iterrows()]
    if w is not None and len(w):
        nm = dict(zip(U["티커"].astype(str), U["기업이름"]))
        kr = set(U.loc[U["시장"] == "한국", "티커"].astype(str))
        label = [nm.get(str(t), str(t)) if str(t) in kr else str(t) for t in w.index]   # 한국은 기업 이름, 미국은 티커 (대표님 12/15 00:07)
        wt = pd.DataFrame({"이름": label, "비중(%)": (w.values * 100)})
        body += ("<h4>참고 — Hierarchical Risk Parity (계층적 위험 균형)</h4>"
                 f"<div class='ts-note'>공식 {len(QT.NAMES)}개 중 매수 의견 5개 이상인 종목들 사이의 비중입니다 (1년 일별 수익률 상관, López de Prado 2016).</div>"
                 + P.table(wt, ["이름", "비중(%)"], {"비중(%)": "{:.1f}"}))
    body += "<h4>공식</h4>" + P.rules(QT.RULES)
    n_buy = sum(int((p["매수 수"] >= 5).sum()) for d, p in tabs.values() if d is not None and len(p))
    card = P.card(5, "Quant Center", f"{n_buy}", "종목", f"공식 {len(QT.NAMES)}개 중 매수 의견 5개 이상",
                  [("가장 많은 매수", " · ".join(top[:3]) or "—")])
    return P.section(5, "Quant Center", body), card


def quant_store(U, Cl, Vo, F):
    """당일 의견만 계산해 하루 파일 everydaydata/QuantCenter_daily_YYYYMMDD.parquet(약 600줄)로 올림.
    큰 저장본은 읽지도 올리지도 않음. 이미 당일 파일이 있으면 계산·올리기 모두 안 함 (대표님 12/14 05:00~05:06)"""
    day = Cl.dropna(how="all").index.max()
    name = f"QuantCenter_daily_{day:%Y%m%d}.parquet"
    have = {f["name"] for f in drive("list", path=OUT).get("files", [])}
    C = Cl.iloc[-QT.KEEP:]   # 당일 계산에 필요한 기간만 (1000일선 + 12개월)
    V = Vo.reindex(C.index)
    H, miss = QT.compute(U, C, V, F, since=C.index[-2])
    H = H[H["날짜"] == H.groupby("티커")["날짜"].transform("max")] if len(H) else H   # 종목마다 마지막 거래일
    MISS.extend(miss)
    cap = len(U) * len(QT.NAMES)   # 올릴 줄 수 한도: 종목 수 × 공식 수 (대표님 12/14 05:46 "또 70만줄 돌아가지 않게")
    if len(H) > cap:
        raise Stop(f"퀀트 하루 파일이 {len(H):,}줄로 한도 {cap:,}줄(종목 {len(U)} × 공식 {len(QT.NAMES)})을 넘음 → 올리지 않고 멈춤")
    if name in have:
        print(f"[퀀트] {name} 이미 있음 → 올리지 않음", flush=True)
    else:
        buf = io.BytesIO()
        H.to_parquet(buf, index=False, compression="zstd")
        put_bytes(f"{OUT}/{name}", buf.getvalue())
        print(f"[저장] everydaydata/{name} {len(H)}줄", flush=True)
    tabs = QT.latest(H, U)
    picks = [t for d, p in tabs.values() if d is not None for t in p.index[p["매수 수"] >= 5]]
    w = QT.hrp(Cl.iloc[-300:], picks, day) if len(picks) >= 2 else None
    return tabs, w


RAN_DIR = "결과"


def ran_result():
    """도지마 란 결과 파일(결과/도지마란.json·_요약.json)을 읽음. 페르소나 실행이 멈춰 파일이 없으면 None
    (페르소나 멈춤은 그 실행이 따로 클로드에게 알림 — 홈페이지는 6번 칸만 비우고 나머지를 만든다)"""
    a, b = os.path.join(RAN_DIR, "도지마란.json"), os.path.join(RAN_DIR, "도지마란_요약.json")
    if not (os.path.exists(a) and os.path.exists(b)):
        MISS.append("도지마 란: 결과 파일 없음 (페르소나 실행 멈춤)")
        return None
    summ = json.load(open(b))
    return open(a).read(), summ, summ.pop("miss", [])


def safe(name, f, *a):
    """센터 하나가 자료 결측으로 실패해도 나머지 센터는 만든다 (대원칙)"""
    try:
        return f(*a)
    except Exception as e:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        MISS.append(f"{name}: 계산 못 함 ({type(e).__name__}: {str(e)[:150]})")
        WARN.append(f"{name}: 코드 오류 {type(e).__name__}: {str(e)[:150]}")
        return None


def main():
    """python build.py sync → 사본만 맞추고 끝 (페르소나들이 그 사본을 읽음)
    python build.py page → 사본 맞추기 없이 계산·화면 (sync 뒤에 부름)
    python build.py      → 둘 다"""
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode not in ("sync", "page", "all"):
        print(f"[멈춤] 모르는 실행 방식 {mode}")
        sys.exit(1)
    t0 = time.time()
    try:
        if mode in ("sync", "all"):
            sync()
        if mode == "sync":
            if WARN:
                open("경고.txt", "a").write("\n".join(f"- {w}" for w in WARN) + "\n")
            print(f"[끝] 사본 맞춤 · 드라이브 요청 수 {N[0]} · 받은 양 {GOT[0] / 1e6:.2f}MB · 걸린 시간 {time.time() - t0:.0f}초", flush=True)
            return
        if not os.path.isdir(COPY):
            raise Stop("사본 폴더 없음 (build.py sync가 먼저 돌아야 함)")
        L, F, U = load()
        P.BASE = L.loc[L["티커"] == "^GSPC", "날짜"].max()
        # ---- 1 마켓 (everydaydata 저장)
        out, val, lit, p10 = compute(market_wide(L))
        buf = io.BytesIO()
        out.to_parquet(buf, index=False, compression="zstd")
        put_bytes(f"{OUT}/MarketCenter.parquet", buf.getvalue())
        print(f"[저장] everydaydata/MarketCenter.parquet {len(out)}줄, {out['날짜'].min()} ~ {out['날짜'].max()}", flush=True)
        # ---- 공용 표
        Cl, Hi, Lo, Vo = (X.wide(L, it) for it in ("종가", "고가", "저가", "거래량"))
        dv = L[L["항목"] == "배당"]
        DIV = {t: g.set_index("날짜")["값"].sort_index() for t, g in dv.groupby("티커")}
        sec, cards, pages = {}, [], []
        cards_v, cards_c = [], []
        s1 = safe("마켓 화면", section_market, val, lit, p10, NOW)
        if s1:
            sec["1"], c1, pg = s1
            cards.append(c1)
            pages.append({"no": 1, "name": "Market Center", "url": "", "pages": pg})
        V = safe("밸류", X.value, U, F, Cl, DIV)
        s2 = safe("밸류 화면", section_value, V, Cl) if V is not None else None
        if s2:
            sec["3"], c2 = s2   # 순서: 시장 → 수급 → 기업 가치 → 차트 → 퀀트 (대표님 12/15 21:51)
            cards_v = [c2]
        T = safe("차트", X.chart, U, Cl, Hi, Lo, Vo)
        tb = safe("바닥 찾기 그래프", TB.draw, turning_input(L), "그림_오늘")
        figs, lines = {}, None
        if tb:
            res, lines = tb
            for i, r in res.items():
                if r == "그림":
                    figs[i] = base64.b64encode(open(f"그림_오늘/turn_{i}.png", "rb").read()).decode()
                else:
                    MISS.append(f"바닥 찾기 그래프 {i}: {r}")
        for k, f in (("2-1", "비교_2-1_닷컴붕괴_1994-2002.png"), ("4-1", "비교_4-1_2000년_이평묶음.png")):
            figs[k] = base64.b64encode(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "그림", f), "rb").read()).decode()
        cc = None   # 종목 그래프 칸은 도지마 란 보고서 끝 큰 그래프로 옮김 (12/15 22:03)
        # 도지마 란: 페르소나는 따로 돌고(페르소나/차트분석/도지마란/run.py), 홈페이지는 결과 파일만 읽음 (대표님 12/15 04:56)
        rr = ran_result()
        ranv = None
        if rr:
            js, summ, miss = rr
            MISS.extend(miss)
            ranv = (js, summ)
        s3 = safe("차트 화면", section_chart, T, figs, lines, cc, ranv) if T is not None else None
        if s3:
            sec["4"], c3 = s3
            cards_c = [c3]
            pages.append({"no": 4, "name": "Chart Center", "url": "", "pages": [figs[i] for i in (1, 2, "2-1", 4, 6, "4-1", 7, 8, 9) if figs.get(i)]})
        try:
            m = pd.DataFrame({"SPX": Cl.get("^GSPC"), "NDX": Cl.get("^NDX"), "RUT": Cl.get("^RUT")}).ffill(limit=3).dropna()
            cta_df = C.cta(m)
        except Exception as e:   # noqa: BLE001
            MISS.append(f"CTA: 계산 못 함 ({e})")
            WARN.append(f"CTA: 코드 오류 {type(e).__name__}: {str(e)[:150]}")
            cta_df = None
        Lg = val.get("M10")
        Fd = safe("수급", X.flow, U, L, Cl, cta_df, Lg if Lg is not None else pd.Series(dtype=float))
        s4 = safe("수급 화면", section_flow, Fd) if Fd else None
        if s4:
            sec["2"], c4, pg4 = s4
            cards.append(c4)
            pages.append({"no": 2, "name": "Flow Analysis Center", "url": "", "pages": pg4})
        cards += cards_v + cards_c   # 수급 다음에 기업 가치·차트
        try:
            tabs, w = quant_store(U, Cl, Vo, F)
        except Stop:
            raise
        except Exception as e:   # noqa: BLE001
            raise Stop(f"퀀트 계산 실패: {type(e).__name__}: {str(e)[:200]}")
        # 계산이 실패하면 safe로 넘기지 않고 바로 멈추고 보고 (대표님 12/14 04:45)
        s5 = safe("퀀트 화면", section_quant, tabs, w, U) if tabs else None
        if s5:
            sec["5"], c5 = s5
            cards.append(c5)
        staff = []   # 첫 화면 페르소나 칸 (대표님 12/15 00:05~00:09, A안 인물 카드) — 누르면 차트 센터 (12/15 22:03)
        if rr:
            staff.append(P.person("蘭", "堂島 蘭", "Dojima Ran", "Chart Center 센터장",
                                  f"이번 주 주봉 MACD 상승 전환 {len(summ['turn'])}종목", "#111111,#4b5563", 4))
        else:
            staff.append(P.person("蘭", "堂島 蘭", "Dojima Ran", "Chart Center 센터장", "오늘 분석 멈춤 — 클로드에게 알림", "#111111,#4b5563"))
        staff.append(P.person("孫", "손기자님", "Reporter Son", "News · 준비 중", "—", "#7c2d12,#c2410c"))
        # ---- 묶음 → 잠금 → _site
        ui = P.ui()
        made = f"{NOW:%Y-%m-%d %H:%M}"
        payload = {"made": made,
                   "meeting": {"home": P.UI_HOOK.replace("{css}", ui["css"]) + P.home(sorted(cards, key=lambda c: (c.split("data-open='") + ["9"])[1][:1]), staff, meet_at(NOW)), "sections": sec, "figs": [],
                               "bong": [], "script": {}, "error": ""},
                   "reports": {"when": f"{NOW:%Y-%m-%d} {'아침' if NOW.hour < 15 else '저녁'}", "made": made, "centers": pages},
                   "ui": ui}
        raw = gzip.compress(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        os.makedirs("_site", exist_ok=True)
        json.dump(lock_bytes(raw, os.path.join(root, "site", "pubkey.pem")), open("_site/content.enc.json", "w"))
        open("_site/index.html", "wb").write(open(os.path.join(root, "site", "index.html"), "rb").read())
        print(f"[홈페이지] 센터 {sorted(sec)} · 묶음 {len(raw) / 1e6:.1f}MB(줄인 뒤) → _site/", flush=True)
        last = val.dropna(how="all").index.max()
        print(f"[마켓 마지막 날 {last:%Y-%m-%d}] 켜진 수 {int(lit.loc[last].sum())} / 자료 수 {int(lit.loc[last].notna().sum())}")
    except Stop as e:
        print(f"[멈춤] {e}\n[드라이브 요청 수] {N[0]} · 받은 양 {GOT[0] / 1e6:.2f}MB · 올린 양 {PUT[0] / 1e6:.2f}MB\n[실패로 끝냄]", flush=True)
        open("멈춤.txt", "w").write(f"홈페이지 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: {e}\n드라이브 요청 수: {N[0]}\n")
        sys.exit(1)
    print(f"[결측 {len(MISS)}개] 비워 두고 넘어간 것 (나중에 검토):")
    for m_ in MISS:
        print(f"  - {m_}")
    if WARN:
        open("경고.txt", "a").write(f"홈페이지는 만들었으나 코드 오류로 비운 칸 {len(WARN)}개 ({NOW:%Y-%m-%d %H:%M} 서울)\n" + "\n".join(f"- {w}" for w in WARN) + "\n")
        print(f"[경고] 코드 오류로 비운 칸 {len(WARN)}개 → 경고.txt (클로드에게 알림)", flush=True)
    print(f"[끝] 드라이브 요청 수 {N[0]} · 받은 양 {GOT[0] / 1e6:.2f}MB · 올린 양 {PUT[0] / 1e6:.2f}MB · 걸린 시간 {time.time() - t0:.0f}초")


if __name__ == "__main__":
    main()
