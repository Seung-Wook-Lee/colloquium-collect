"""공통 규칙 — 모든 바깥 요청은 이 파일 하나를 지난다 (대표님 12/16 21:27 "기억은 모두 코딩으로", 21:36 고치는 원칙)

규칙 (코드가 지킨다, 클로드의 기억에 맡기지 않는다)
  1. 다시 요청하지 않는다. 바깥(한투·드라이브 창구·FRED·Cboe·CFTC·공포와 탐욕·야후)에 요청은 1번이다.
  2. 접속이 안 되거나 거절당하면 그 사이트에는 이번 실행(수집·홈페이지 단계 모두)에서 더 묻지 않는다. 드라이브 창구가 막히면 다른 곳에도 더 묻지 않는다
     (대표님 12/28 23:32 "접속 안되면, 거부당하면 바로 그만두는 점"). 자료가 없다는 답(NONE)은 그것만 비우고(결측) 계속한다. 실패는 출처·종목·까닭과 함께 모두 알린다(경고.txt → 알림 PR #684).
     공개 라이브러리(yfinance·trendspy)가 속으로 하는 요청도 guard로 같은 길(send)을 지난다.
  3. 받은 것은 올린다. 전체를 멈추는 것은 맨 처음 드라이브 목록이 안 될 때뿐이다(무엇이 있는지 모르면 덮어쓸 위험).
  4. 횟수 한도: 한 실행에서 출처마다 요청 수 한도(LIMIT)를 넘으면 그 출처는 더 묻지 않는다(알림).
  5. 받는 양 한도: 드라이브에서 한 실행에 1MB 넘게 받지 않는다(대표님 12/14 05:09). 대표님 허락(단추 입력 '예') 때만 늘린다.
  6. 요청 간격: 요청은 한 번에 하나, 답을 받을 때마다 1초 쉰다(드라이브 창구도 같음). 한투만 한투 공식대로 0.1초.
     한투: 한투 공식 open-trading-api examples_llm/kis_auth.py와 같다 — 요청은 한 번에 하나(답을 받은 뒤 다음),
     답을 받을 때마다 무조건 0.1초 쉰다 (once의 finally, 대표님 12/25 07:10).
  7. 날짜표(공통/날짜표.csv)에 오늘까지 적힌 자료만 묻는다. 날짜표가 열어 주지 않은 곳(OPEN에 없는 출처)에는 요청이 나가지 않는다 (대표님 12/29 00:33).
  8. 실행이 끝나면 단계마다 걸린 시간·요청 수·받은 양·실패 수를 깃허브 실행 요약 표(Job Summary)에 남긴다.

실행 전 검사: python 공통/규칙.py 검사
  - 워크플로가 단추(workflow_dispatch)로만 도는지 (schedule·push 등 자동 실행이 있으면 멈춤)
  - 실행 순서에 든 코드(자료수집_·홈페이지)가 이 파일을 거치지 않고 바깥에 요청하거나(requests·urllib), 기다리는 코드(sleep)가 있는지
"""
import csv
import fcntl
import os
import re
import sys
import time


LIMIT = {"한투": 120, "창구": 60, "FRED": 12, "Cboe": 40, "CFTC": 2, "공포와 탐욕": 2, "야후": 4, "SSGA": 6,
         "야후 재무": 80, "SEC": 11, "네이버": 20, "미국 통계국": 1, "대만 증권거래소": 1,
         "유럽 통계청": 1, "구글 트렌드": 2, "메디케이드": 6}   # 한 실행 출처별 요청 수 한도
GET_LIMIT = [1_000_000]   # 드라이브에서 받는 양 한도 (바이트)
KIS_SMART_SLEEP = 0.1   # 한투 공식 kis_auth.py _smartSleep = 0.1 (실전 0.05 줄은 changeTREnv 함수 안 변수라 실제로 쓰이는 값은 0.1)
N, T, GOT = {}, {}, [0]   # 출처별 요청 수, 출처별 걸린 시간, 드라이브에서 받은 바이트
ALERTS = []               # 실패 (출처, 무엇, 까닭)
OPEN = {"창구"}           # 지금 물어도 되는 출처: 드라이브 창구와, 날짜표에서 받을 날이 된 것
STOP = "막힘.txt"         # 막힌 사이트와 까닭 (이번 실행에서 더 묻지 않음). 수집·홈페이지 단계와 함께 도는 작업이 같이 보도록 파일로 둠
NONE = (204, 400, 404, 410, 422)   # 거절이 아니라 "그 자료가 없음"이라는 답
LEFT = "앞에서 막혀 이번 실행에서는 더 묻지 않음"
S = []                    # 요청 세션: 첫 요청 때 만듦 (검사 단계는 설치 전에 돌아 requests를 맨 위에서 불러오지 않음)


def universe():
    """종목 목록 공통/유니버스.csv → [{칸: 값}]. 종목을 넣으려면 한 줄을 더하고, 빼려면 그 줄을 지우면 끝 (대표님 12/28 00:48 "공식처럼 아주 쉽게").
    칸: 번호, 티커, 기업이름, 한글이름, 별명(;로 나눔), 시장(미국·한국), 구분(개별주·ETF), 거래소(미국만: NAS 나스닥, NYS 뉴욕, AMS 아멕스),
        섹터(미국 기업만: 견줄 섹터 ETF), 회사번호(미국 기업만: 미국 증권거래위원회 CIK), 중요지표(;로 나눔, 붉은 글씨)"""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "유니버스.csv"), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def calendar():
    """365일 날짜표 공통/날짜표.csv → {자료 이름: [(받을 날, 그날 나올 값의 날짜)]}. 하루가 한 줄, 자료는 ;로 나눔 (대표님 12/28 23:44)"""
    out = {}
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "날짜표.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            for x in filter(None, f"{r['기본 자료']};{r['받을 자료']}".split(";")):
                name, val = x.rsplit(" ", 1)
                out.setdefault(name, []).append((r["날짜"], val))
    return out


def check_universe(rows):
    """명단에 잘못 적은 줄이 있으면 까닭을 돌려줌 → 실행 전 검사에서 멈춤 (자료를 받기 전)"""
    bad, seen = [], {x["티커"] for x in rows}
    for k in ("번호", "티커"):
        v = [x[k] for x in rows]
        bad += [f"유니버스.csv: {k} {x}가 두 번 적힘" for x in sorted(set(v)) if v.count(x) > 1]
    for x in rows:
        us, co = x["시장"] == "미국", x["구분"] == "개별주"
        must = ["번호", "티커", "기업이름", "한글이름"] + ["거래소"] * us + ["섹터", "중요지표"] * (us and co)
        why = ("칸 수가 맞지 않음" if None in x or None in x.values() else
               f"빈칸: {', '.join(k for k in must if not x[k])}" if not all(x[k] for k in must) else
               "시장은 미국·한국만" if x["시장"] not in ("미국", "한국") else
               "구분은 개별주·ETF만" if x["구분"] not in ("개별주", "ETF") else
               "거래소는 NAS·NYS·AMS만" if us and x["거래소"] not in ("NAS", "NYS", "AMS") else
               "섹터 ETF가 명단에 없음" if x["섹터"] and x["섹터"] not in seen else
               "회사번호는 숫자만" if x["회사번호"] and not x["회사번호"].isdigit() else "")
        if why:
            bad.append(f"유니버스.csv: {x['티커']} 줄 — {why}")
    return bad


class Fail(Exception):
    """요청 1번이 안 됨 → 그 항목만 비우고 계속 (다시 묻지 않음)"""


def alert(source, what, reason):
    if LEFT in reason and any(site(a[0]) == site(source) and LEFT in a[2] for a in ALERTS):
        return   # 막힌 뒤 묻지 않은 것은 사이트마다 한 줄만 알림
    ALERTS.append((source, what, reason))
    print(f"[알림] {source} · {what} · {reason} → 비워 두고 계속", flush=True)


def rest(source):
    """답을 받을 때마다 쉼: 한투는 공식 kis_auth.smart_sleep 그대로 0.1초, 나머지는 모두 1초"""
    time.sleep(KIS_SMART_SLEEP if source == "한투" else 1)


def site(source):
    return source.split()[0]   # '야후'와 '야후 재무'는 같은 사이트


def blocked(source):
    """그 사이트나 드라이브 창구가 막혔는지"""
    if not os.path.exists(STOP):
        return False
    with open(STOP, encoding="utf-8") as f:
        return bool({"창구", site(source)} & {x.split(" ", 1)[0] for x in f})


def refuse(source, why):
    """막힌 것으로 적음 → 이번 실행에서 그 사이트에 더 묻지 않음"""
    with open(STOP, "a", encoding="utf-8") as f:
        f.write(f"{site(source)} {str(why).splitlines()[:1]}\n")


def room(source, n):
    """앞으로 n번 더 물을 수 있는지 (막히지 않았고 한도 안)"""
    return not blocked(source) and N.get(source, 0) + n <= LIMIT.get(source, 10)


def send(source, fn, cookie=False):
    """바깥 요청 1번은 모두 여기를 지남: 묻기 전 검사 → 1번 물음 → 쉼 → 거절이면 막힌 것으로 적음. 한 번에 하나씩(자물쇠).
    cookie: 야후 접속 쿠키를 주는 주소는 늘 오류 번호로 답하므로 429만 거절로 봄"""
    with open("요청.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if source not in OPEN:
            raise Fail("날짜표에 받을 날로 적혀 있지 않음 → 요청을 보내지 않음")
        if blocked(source):
            raise Fail(LEFT)
        if not room(source, 1):
            raise Fail(f"{source} 요청 수 한도 {LIMIT.get(source, 10)}번에 닿음 → 더 묻지 않음")
        N[source] = N.get(source, 0) + 1
        t = time.time()
        try:
            r = fn()
        except Exception as e:   # noqa: BLE001   라이브러리마다 접속 오류 종류가 달라 모두 받음
            refuse(source, type(e).__name__)
            raise Fail(f"접속 실패 {type(e).__name__}: {str(e)[:200]}")
        finally:
            T[source] = T.get(source, 0.0) + time.time() - t
            rest(source)
        if r.status_code != 200 and not (cookie and r.status_code != 429):
            if r.status_code not in NONE:
                refuse(source, r.status_code)
            raise Fail(f"HTTP {r.status_code} {r.text[:200]!r}")
        return r


def once(source, method, url, **kw):
    """바깥 요청 1번. HTTP 200이 아니거나 접속이 안 되면 Fail (다시 묻지 않음)."""
    kw.setdefault("timeout", (None if source == "한투" else 20, 120))   # 한투는 공식 kis_auth.py처럼 접속을 기다리는 시간에 제한을 두지 않음
    import requests
    if not S:
        S.append(requests.Session())
    r = send(source, lambda: S[0].request(method, url, **kw))
    if r.content[:200].lstrip()[:1] == b"<":   # 자료(JSON·CSV·엑셀) 자리에 웹페이지가 옴 = 로그인·차단 화면
        refuse(source, "웹페이지")
        raise Fail(f"자료 대신 웹페이지가 옴 {r.text[:200]!r}")
    return r


def token_once(method, url, **kw):
    """한투 토큰 발급 요청에만 쓰는 예외 (대표님 1/2 11:12 "2분 쉬고 한 번만 더 요청, 오직 한투 토큰 발행에 국한"):
    접속 자체가 안 되어 끊기면 2분 쉬고 딱 1번 더 물음. 한투가 답을 주고 거절한 것(HTTP 오류)은 once와 같이 바로 Fail, 다시 묻지 않음."""
    try:
        return once("한투", method, url, **kw)
    except Fail as e:
        if not str(e).startswith("접속 실패"):
            raise
        print(f"[한투] 토큰 요청 1번째 {str(e)[:120]} → 2분 쉬고 1번만 더 (토큰 발급에만)", flush=True)
    with open("요청.lock", "w") as lock:   # 1번째 실패로 막힘.txt에 적힌 한투 줄만 지움 (그래야 2번째를 보낼 수 있음)
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(STOP, encoding="utf-8") as f:
            keep = [x for x in f if x.split(" ", 1)[0] != "한투"]
        with open(STOP, "w", encoding="utf-8") as f:
            f.writelines(keep)
    time.sleep(120)
    return once("한투", method, url, **kw)   # 2번째도 안 되면 Fail → 한투는 이번 실행에서 더 묻지 않음


def guard(source, session, cookie=""):
    """공개 라이브러리의 접속 창(session)이 하는 요청도 모두 send를 지나게 함 → 1초 쉼·횟수·첫 거절에서 멈춤이 라이브러리 속까지 똑같음"""
    if "request" not in vars(session):
        real = session.request
        session.request = lambda method, url, **kw: send(source, lambda: real(method, url, **kw), bool(cookie) and cookie in url)


def count_get(nbytes, path):
    """드라이브에서 받은 양을 더하고 한도를 넘으면 Fail"""
    GOT[0] += nbytes
    if GOT[0] > GET_LIMIT[0]:
        raise Fail(f"드라이브에서 받은 양 {GOT[0] / 1e6:.2f}MB가 한도 {GET_LIMIT[0] / 1e6:.1f}MB를 넘음 ({path}) → 받지 않음")


def write_alerts(step, now):
    """실패가 있으면 경고.txt에 덧붙임 → 워크플로가 알림 PR #684에 올려 클로드에게 바로 알림"""
    if not ALERTS:
        return
    with open("경고.txt", "a") as f:
        f.write(f"{step}: 실패 {len(ALERTS)}개 비우고 계속함 ({now:%Y-%m-%d %H:%M} 서울)\n")
        f.write("\n".join(f"- {s} · {w} · {r}" for s, w, r in ALERTS) + f"\n요청 수: {N}\n")


def summary(step, seconds, extra=""):
    """깃허브 실행 요약 표(Job Summary)에 한 줄: 단계 · 걸린 시간 · 출처별 요청 수(걸린 초) · 드라이브에서 받은 양 · 실패 수"""
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    req = ", ".join(f"{k} {v}번({T.get(k, 0):.0f}초)" for k, v in N.items()) or "없음"
    line = f"| {step} | {seconds:.0f}초 | {req} | {GOT[0] / 1e6:.2f}MB | {len(ALERTS)} | {extra} |\n"
    print(f"[요약] {line.strip()}", flush=True)
    if p:
        new = not os.path.exists(p) or os.path.getsize(p) == 0
        with open(p, "a") as f:
            if new:
                f.write("| 단계 | 걸린 시간 | 요청 수 (걸린 초) | 드라이브에서 받은 양 | 실패 | 비고 |\n|---|---|---|---|---|---|\n")
            f.write(line)


# ---------------- 실행 전 검사 ----------------
RUN = ("자료수집_", "홈페이지")      # 단추 1번에 도는 코드 (페르소나는 지금 실행 순서에 없음)
BAD = re.compile(r"\b(requests\.(get|post|request|Session)|urllib\.request|time\.sleep)\b")


def check():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bad = []
    wf = os.path.join(root, ".github", "workflows")
    for n in sorted(os.listdir(wf)):
        txt = open(os.path.join(wf, n), encoding="utf-8").read()
        on = txt.split("\non:", 1)[1].split("\npermissions:", 1)[0] if "\non:" in txt else ""
        for k in ("schedule", "push", "pull_request", "workflow_run", "repository_dispatch"):
            if re.search(rf"^\s+{k}\s*:", on, re.M):
                bad.append(f"워크플로 {n}: 자동 실행 '{k}'가 있음 (단추로만 돌아야 함)")
    for d in RUN:
        for base, _, files in os.walk(os.path.join(root, d)):
            for n in files:
                if n.endswith(".py"):
                    for i, line in enumerate(open(os.path.join(base, n), encoding="utf-8"), 1):
                        if BAD.search(line.split("#", 1)[0]):
                            bad.append(f"{os.path.relpath(os.path.join(base, n), root)}:{i} 규칙 파일을 거치지 않는 요청·기다림: {line.strip()[:80]}")
    bad += check_universe(universe())
    for b in bad:
        print(f"[검사 안 맞음] {b}", flush=True)
    if bad:
        open("멈춤.txt", "w").write("실행 전 검사 안 맞음 → 아무것도 돌리지 않고 멈춤\n" + "\n".join(f"- {b}" for b in bad) + "\n")
        sys.exit(1)
    print("[검사] 워크플로는 단추로만 돌고, 바깥 요청·기다림은 모두 공통/규칙.py를 지남", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["검사"]:
        check()
    else:
        print("쓰는 법: python 공통/규칙.py 검사")
        sys.exit(1)
