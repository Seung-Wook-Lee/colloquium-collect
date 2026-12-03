"""손기자님 상자 ↔ 구글 드라이브 '콜로키움 수집데이터/손기자님/'.

쓰는 사람이 파일마다 하나뿐이도록 나눔(드라이브 연결 도구는 자기가 만든 파일만 고칠 수 있어서):
 - 이 방(클로드): 새 카드·답을 받으면 상자 전체를 묶어 '입력/입력_0001.zip', '입력_0002.zip' … 새 파일로 올림(덮어쓰지 않음).
 - 깃허브 자동화(매일): 상자.zip(번호 n)을 받고, 입력_(n+1)… 중 가장 새것이 있으면 그것을 바탕으로 채점 →
   상자.zip 과 채점.json(카드별 채점 결과만) 을 올림.
 - 이 방은 채점.json 만 받아 자기 상자에 반영(son.py 채점반영).
 - 홈페이지(News Room)는 상자.zip 을 읽어 만듦.
"""
import base64
import io
import json
import os
import time
import zipfile

import requests

import store as S

DIR = "콜로키움 수집데이터/손기자님"
BOX = f"{DIR}/상자.zip"
SCORE = f"{DIR}/채점.json"
INPUT = DIR + "/입력/입력_{n:04d}.zip"
SKIP = {"벡터.json"}   # 뜻 벡터는 다시 만들 수 있어 묶지 않음


OWN_AUTO = os.environ.get("GITHUB_ACTIONS") != "true"   # 성장 일지는 자동화가 주인: 이 방의 입력 묶음에는 넣지 않음

# ---------------- 묶기 ----------------
def seq():
    fp = S.path("순번.txt")
    return int(open(fp).read().strip()) if os.path.exists(fp) else 0


def set_seq(n):
    S.ensure()
    open(S.path("순번.txt"), "w").write(str(n))


def pack():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(S.HOME):
            for f in files:
                rel = root.replace(S.HOME, "")
                if f in SKIP or "받는곳" in rel or "올릴것" in rel or (OWN_AUTO and rel.strip(os.sep).startswith("성장")):
                    continue
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, S.HOME))
    return buf.getvalue()


def unpack(raw):
    S.ensure()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        z.extractall(S.HOME)


def snapshot(out_dir):
    """이 방에서: 순번을 하나 올리고 상자를 묶어 out_dir/입력_NNNN.zip 으로 저장(올리기는 드라이브 도구로)."""
    n = seq() + 1
    set_seq(n)
    os.makedirs(out_dir, exist_ok=True)
    fp = os.path.join(out_dir, f"입력_{n:04d}.zip")
    open(fp, "wb").write(pack())
    return fp


def scores():
    """카드별 채점 결과만(작게)."""
    out = {}
    for c in S.cards():
        out[c.id] = {k: c.get(k, "") for k in ("층", "상태", "결과", "되먹임")}
        out[c.id]["결과글"] = c.section("결과")
        out[c.id]["레드브릭스"] = c.section("레드브릭스 차트")
        out[c.id]["그날자료"] = c.section("그날 자료")
        out[c.id]["복기질문"] = c.get("상태") == "복기대기"
    import memory as M
    out["_기억"] = M.load()          # FinMem 층 기억 상태(감쇠·층 옮김·되먹임)는 자동화가 계산
    fp4 = S.path("인사이트_제안.json")   # 채점에서 나온 찬성·빼기 제안(승인은 이 방에서)
    if os.path.exists(fp4):
        out["_인사이트제안"] = json.load(open(fp4, encoding="utf-8"))
    fp3 = S.path("검증기준.csv")
    if os.path.exists(fp3):
        out["_검증기준"] = open(fp3, encoding="utf-8-sig").read()
    fp2 = S.path("그날자료.csv")
    if os.path.exists(fp2):
        out["_그날자료"] = open(fp2, encoding="utf-8-sig").read()
    gd = S.path("성장")                # 성장 일지(growth.py, 자동화가 씀) → 이 방에도 그대로
    if os.path.isdir(gd):
        out["_성장"] = {f: open(os.path.join(gd, f), encoding="utf-8").read() for f in os.listdir(gd) if f.endswith((".json", ".txt"))}
    fp = S.path("점수판.json")        # Brier·닮음(forecast.scoreboard)
    if os.path.exists(fp):
        out["_점수판"] = json.load(open(fp, encoding="utf-8"))
    return out


def apply_scores(js):
    """이 방에서: 자동화가 올린 채점.json 을 내 상자 카드에 반영(대표님 답·연결은 그대로 둠)."""
    n = 0
    if "_기억" in js:
        import memory as M
        mine = M.load()
        for i, r in js["_기억"].get("기억", {}).items():   # 자동화가 계산한 점수로 바꾸되, 이 방에서 새로 넣은 기억은 그대로
            mine["기억"][i] = r
        mine["마지막걸음"] = js["_기억"].get("마지막걸음", mine.get("마지막걸음", ""))
        M.save(mine)
    if js.get("_인사이트제안"):
        fp4 = S.path("인사이트_제안.json")
        mine = json.load(open(fp4, encoding="utf-8")) if os.path.exists(fp4) else {}
        have = {(o["연산"], o.get("번호", ""), o.get("글", "")) for o in mine.values()}
        for o in js["_인사이트제안"].values():
            if o.get("상태") == "대기" and (o["연산"], o.get("번호", ""), o.get("글", "")) not in have:
                mine[str(1 + max([int(k) for k in mine] or [0]))] = o
        json.dump(mine, open(fp4, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if js.get("_검증기준"):
        import criteria as C
        C.merge(js["_검증기준"])
    if js.get("_그날자료"):
        open(S.path("그날자료.csv"), "w", encoding="utf-8-sig").write(js["_그날자료"])
    if js.get("_성장"):
        gd = S.path("성장")
        os.makedirs(gd, exist_ok=True)
        for f, t in js["_성장"].items():
            open(os.path.join(gd, os.path.basename(f)), "w", encoding="utf-8").write(t)
    if "_점수판" in js:
        json.dump(js["_점수판"], open(S.path("점수판.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for cid, v in js.items():
        if cid.startswith("_"):
            continue
        try:
            c = S.get(cid)
        except KeyError:
            continue
        for k in ("상태", "결과", "되먹임"):
            if v.get(k):
                c[k] = v[k]
        if v.get("결과글"):
            c.set_section("결과", v["결과글"])
        if v.get("레드브릭스") and not v["레드브릭스"].lstrip().startswith("("):
            c.set_section("레드브릭스 차트", v["레드브릭스"])
        if v.get("그날자료"):
            c.set_section("그날 자료", v["그날자료"])
        if v.get("층") and v["층"] != c["층"]:
            c["층"] = v["층"]
        c.save()
        n += 1
    S.rebuild_entries()
    return n


# ---------------- 드라이브(자동화에서만, DRIVE_URL·DRIVE_TOKEN) ----------------
def _call(action, **kw):
    body = {"token": os.environ["DRIVE_TOKEN"], "action": action, **kw}
    for i in range(4):
        try:
            out = requests.post(os.environ["DRIVE_URL"], data=json.dumps(body), timeout=300).json()
            if out.get("ok"):
                return out
            raise RuntimeError(out.get("error"))
        except Exception as e:  # noqa: BLE001
            if i == 3:
                raise
            print(f"[드라이브] {action} 다시 시도 ({e})")
            time.sleep(5 * (i + 1))


def get(path):
    out = _call("get", path=path)
    return base64.b64decode(out["data"]) if out.get("found") else None


def put(path, raw, mime="application/zip"):
    _call("put", path=path, data=base64.b64encode(raw).decode(), mime=mime)


def pull():
    """자동화: 상자.zip + 그 뒤 입력 중 가장 새것 → 로컬 상자."""
    box = get(BOX)
    base_n = 0
    if box:
        unpack(box)
        base_n = seq()
    n, newest = base_n + 1, None
    while n < base_n + 200:
        raw = get(INPUT.format(n=n))
        if raw is None:
            break
        newest = (n, raw)
        n += 1
    if newest:
        unpack(newest[1])
        set_seq(newest[0])
        print(f"[손기자님] 상자 {base_n}번 → 입력 {newest[0]}번 반영")
    else:
        print(f"[손기자님] 새 입력 없음(상자 {base_n}번)")


def push():
    put(BOX, pack())
    put(SCORE, json.dumps(scores(), ensure_ascii=False).encode(), mime="application/json")
    print(f"[손기자님] 상자.zip·채점.json 올림(순번 {seq()})")
