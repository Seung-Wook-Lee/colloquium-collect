"""홈페이지 작성: 사본 읽기 → 센터 블록 4개를 차례로 부름 → 묶기·잠금 → _site (깃허브 Pages)

블록 구조 (레고 블록: 블록 하나 = 파일 하나, 하나를 빼거나 고쳐도 나머지는 그대로 — 대표님 12/16 22:03)
  공용.py          바닥: 사본 읽기(load)·드라이브 올리기(put_bytes)·결측/경고 목록·safe·wide·cta
  MarketCenter.py  블록 1: 읽기 → 미국·한국 시장 신호등·그래프 (옛 수급 센터 합침) → 화면 조각 + everydaydata/MarketCenter_daily_날짜.parquet
  ValueCenter.py   블록 2: 읽기 → 밸류 표 → 화면 조각
  ChartCenter.py   블록 3: 읽기 → 차트 기준 표·바닥 찾기 그래프 7장·종목 보고서 → 화면 조각
  QuantCenter.py   블록 4: 읽기 → 공식 11개 → 화면 조각 + everydaydata/QuantCenter_daily_날짜.parquet
  build.py         블록을 차례로 부르고(하나가 안 되면 그 칸만 비우고 알림) 묶고 잠금
  page.py·ui/      화면 틀(공용), ui/chartcenter.js = 차트 센터 종목 보고서 화면
바깥 요청은 공통/규칙.py 하나를 지남: 다시 묻지 않음, 안 되면 그것만 비우고 알림.
필요한 시크릿: DRIVE_URL, DRIVE_TOKEN
"""
import base64
import gzip
import json
import os
import sys
import time

import pandas as pd
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "공통"))
import page as P  # noqa: E402
import 규칙 as R  # noqa: E402
import ChartCenter  # noqa: E402
import MarketCenter  # noqa: E402
import QuantCenter  # noqa: E402
import ValueCenter  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "페르소나", "차트분석", "도지마란"))
import bi as DojimaBI  # noqa: E402   도지마 란 BI (대표님 12/24 22:17)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "페르소나", "산업분석", "예즈추"))
import 보고 as YeIndustry  # noqa: E402   예즈추 부장 산업분석 보고 (대표님 12/26)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "페르소나", "뉴스", "숀기자님"))
import 방 as SeanRoom  # noqa: E402   숀 기자님 방 (대표님 12/28 01:10)
from 공용 import COPY, MISS, NOW, PUT, WARN, load, safe, wide  # noqa: E402

# 블록 순서 = 화면 순서: 시장 → 기업 가치 → 차트 → 퀀트 (수급 센터는 마켓 센터로 합치고 지움, 대표님 12/20 23:37). 하나를 빼거나 고쳐도 나머지는 그대로.
BLOCKS = (("마켓", MarketCenter), ("밸류", ValueCenter), ("차트", ChartCenter), ("퀀트", QuantCenter))


class Stop(Exception):
    pass


def lock_bytes(raw, pubkey_path):
    """예전 잠금 그대로 (analysis/report/site_pack.py): 묶음은 AES-256-GCM, 그 열쇠는 공개키(RSA-OAEP SHA-256)로 잠금.
    푸는 개인키는 비밀번호로 잠근 첫 화면(site/index.html) 안에만 있다."""
    pub = serialization.load_pem_public_key(open(pubkey_path, "rb").read())
    key, iv = AESGCM.generate_key(bit_length=256), os.urandom(12)
    data = AESGCM(key).encrypt(iv, raw, None)
    ek = pub.encrypt(key, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    b = lambda x: base64.b64encode(x).decode()   # noqa: E731
    return {"key": b(ek), "iv": b(iv), "data": b(data)}


def _child(name, run, ctx):
    """따로 떠 있는 작업(포크)에서 센터 1개를 계산하고, 결과와 함께 그 작업에서 생긴 결측·경고·요청 수·올린 양을 돌려줌"""
    m0, w0, a0, n0, p0 = len(MISS), len(WARN), len(R.ALERTS), dict(R.N), PUT[0]
    t = time.time()
    r = safe(name, run, ctx)
    dn = {k: v - n0.get(k, 0) for k, v in R.N.items() if v != n0.get(k, 0)}
    return r, MISS[m0:], WARN[w0:], R.ALERTS[a0:], dn, PUT[0] - p0, time.time() - t


def together(ctx):
    """네 센터를 함께 계산 (실행 49808550590: 차례로 37초 = 마켓 8·수급 3·밸류 0·차트 18·퀀트 6, 수급은 12/20 마켓에 합침).
    마켓은 이 작업에서, 밸류·차트·퀀트는 포크한 작업 3개에서 동시에.
    가장 긴 차트(약 18초)만큼 걸림. 포크한 작업의 결측·경고·요청 수는 받아서 합침."""
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    side = [(n, b) for n, b in BLOCKS if n != "마켓"]
    with ProcessPoolExecutor(max_workers=len(side), mp_context=mp.get_context("fork")) as ex:
        futs = {n: ex.submit(_child, n, b.run, ctx) for n, b in side}
        for name, block in BLOCKS:
            if name in futs:
                continue
            t = time.time()
            ctx[name] = safe(name, block.run, ctx)   # 안 되면 None: 그 센터 칸만 비우고 WARN으로 알림
            print(f"[시간] {name} 블록 {time.time() - t:.1f}초", flush=True)
        for name, f in futs.items():
            try:
                r, miss, warn, alerts, dn, put, secs = f.result()
            except Exception as e:   # noqa: BLE001   작업이 통째로 죽어도 그 센터만 비움
                r, miss, warn, alerts, dn, put, secs = None, [], [f"{name}: 작업 실패 {type(e).__name__}: {str(e)[:150]}"], [], {}, 0, 0.0
            ctx[name] = r
            MISS.extend(miss)
            WARN.extend(warn)
            R.ALERTS.extend(alerts)
            for k, v in dn.items():
                R.N[k] = R.N.get(k, 0) + v
            PUT[0] += put
            print(f"[시간] {name} 블록 {secs:.1f}초 (함께)", flush=True)


def main():
    """python build.py page → 사본만 읽음 → 센터 블록 4개를 차례로 부름(하나가 안 되면 그 칸만 비움) → 묶고 잠금 → _site"""
    if sys.argv[1:] != ["page"]:
        print("쓰는 법: python 홈페이지/build.py page")
        sys.exit(1)
    t0 = time.time()
    try:
        if not os.path.isdir(COPY):
            raise Stop("사본 폴더 없음 (1단계 자료수집_이 먼저 돌아야 함)")
        L, F, U = load()
        P.BASE = L.loc[L["티커"] == "^GSPC", "날짜"].max()
        Cl, Hi, Lo, Vo = (wide(L, it) for it in ("종가", "고가", "저가", "거래량"))
        dv = L[L["항목"] == "배당"]
        ctx = {"L": L, "F": F, "U": U, "Cl": Cl, "Hi": Hi, "Lo": Lo, "Vo": Vo,
               "DIV": {t: g.set_index("날짜")["값"].sort_index() for t, g in dv.groupby("티커")}}
        sec, cards, pages = {}, [], []
        together(ctx)   # 네 센터를 함께 계산 (아래 together 설명)
        for name, _ in BLOCKS:
            r = ctx.get(name)
            if r:
                sec[r["key"]] = r["section"]
                if r.get("card"):
                    cards.append(r["card"])
                if r.get("pages"):
                    pages.append(r["pages"])
        bi = safe("도지마 란 BI", DojimaBI.run, ctx)   # 도지마 란 명함을 누르면 열리는 BI 화면 (안 되면 그 화면만 비움)
        if bi:
            sec[bi["key"]] = bi["section"]
        if "3" in sec:   # 첫 화면 차트 센터 박스의 숫자 = Bottom Index
            g = lambda k: (bi or {}).get("score", {}).get(k, ("—", None))   # noqa: E731
            cards.append(P.card(3, "Chart Center", "S&P 500 Bottom Index", g("SPY")[0], "20 이하 과매도, 80 이상 과매수",
                                [("Nasdaq 100", g("QQQ")[0]), ("반도체", g("SOXQ")[0])], g("SPY")[1]))
        yz = safe("예즈추 산업분석", YeIndustry.run, ctx)   # 예즈추 명함을 누르면 열리는 보고 (안 되면 그 화면만 비움)
        if yz:
            sec[yz["key"]] = yz["section"]
        sn = safe("숀 기자님 방", SeanRoom.run, ctx)   # 숀 기자님 명함을 누르면 열리는 해야 할 일 (안 되면 그 화면만 비움)
        if sn:
            sec[sn["key"]] = sn["section"]
        # 첫 화면 페르소나 명함 다섯 장 (대표님 12/26 23:00): 도지마 란은 누르면 BI 화면, 진가희는 밸류 센터, 예즈추는 산업분석 보고. 맨 끝은 Colloquium 대표
        staff = [P.person("ran", n=6 if bi else None), P.person("jin", n=2 if "2" in sec else None),
                 P.person("ye", n=7 if yz else None), P.person("son", n=8 if sn else None), P.person("ceo")]
        mt = P.meeting()   # 미팅 룸 대화 (홈페이지/회의.json)
        # ---- 묶음 → 잠금 → _site
        ui = P.ui()
        made = f"{NOW:%Y-%m-%d %H:%M}"
        payload = {"made": made,
                   "meeting": {"home": P.UI_HOOK.replace("{css}", ui["css"]) + P.home(sorted(cards, key=lambda c: (c.split("data-open='") + ["9"])[1][:1]), staff, P.panel(mt)), "sections": sec, "figs": [],
                               "bong": [], "script": {}, "error": "", "room": P.room(mt)},
                   "reports": {"when": f"{NOW:%Y-%m-%d} {'아침' if NOW.hour < 15 else '저녁'}", "made": made, "centers": pages},
                   "ui": ui}
        raw = gzip.compress(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        os.makedirs("_site", exist_ok=True)
        json.dump(lock_bytes(raw, os.path.join(root, "site", "pubkey.pem")), open("_site/content.enc.json", "w"))
        open("_site/index.html", "wb").write(open(os.path.join(root, "site", "index.html"), "rb").read())
        print(f"[홈페이지] 센터 {sorted(sec)} · 묶음 {len(raw) / 1e6:.1f}MB(줄인 뒤) → _site/", flush=True)
    except Stop as e:
        print(f"[멈춤] {e}\n[요청 수] {R.N} · 올린 양 {PUT[0] / 1e6:.2f}MB\n[실패로 끝냄]", flush=True)
        open("멈춤.txt", "w").write(f"홈페이지 멈춤 ({NOW:%Y-%m-%d %H:%M} 서울)\n까닭: {e}\n요청 수: {R.N}\n")
        R.summary("2. 홈페이지 계산 (멈춤)", time.time() - t0)
        sys.exit(1)
    print(f"[결측 {len(MISS)}개] 비워 두고 넘어간 것 (나중에 검토):")
    for m_ in MISS:
        print(f"  - {m_}")
    if WARN:
        open("경고.txt", "a").write(f"홈페이지는 만들었으나 비운 칸·못 올린 것 {len(WARN)}개 ({NOW:%Y-%m-%d %H:%M} 서울)\n" + "\n".join(f"- {w}" for w in WARN) + "\n")
        print(f"[경고] 비운 칸·못 올린 것 {len(WARN)}개 → 경고.txt (클로드에게 알림)", flush=True)
    print(f"[끝] 요청 수 {R.N} · 올린 양 {PUT[0] / 1e6:.2f}MB · 걸린 시간 {time.time() - t0:.0f}초")
    R.summary("2. 네 센터 계산·홈페이지 묶음", time.time() - t0, f"결측 {len(MISS)}개 · 비운 칸 {len(WARN)}개")


if __name__ == "__main__":
    main()
