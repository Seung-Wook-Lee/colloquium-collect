"""수집 시계: 깃허브 예약(cron)이 돌지 않아도 정해진 시각에 수집을 실행한다.

- 깃허브 예약은 12/1 아침 뒤로 한 번도 시작되지 않음(실행 기록 0건) → 예약에만 기대지 않는다.
- 이 시계는 깃허브 실행 하나로 약 5시간 40분 동안 깨어 있으면서 시각을 보고, 끝나기 전에 자기 자신을 다시 실행한다
  (GITHUB_TOKEN으로 workflow_dispatch 실행은 깃허브가 허용함). 사람·AI 손이 필요 없다.
- 정해진 시각(한국 시각): 아래 JOBS. 수집이 끝나면 CHAIN이 곧바로 홈페이지(회의 원고 포함)를 만든다.
- 의장 12/4: 회의 10:00·22:00, 자료·홈페이지·발언과 질문은 09:00·21:00까지, 09:30·21:30부터 대기(바꾸지 않음).
- 그 시각부터 채우는 시간 안에 이미 그 워크플로가 손 실행으로 시작됐으면 다시 실행하지 않는다.
  stock.yml은 once=true로 실행: 그날 이미 받았으면 한투에 접속하지 않는다(접속 문자 한 번만).

실행: GITHUB_TOKEN=… GITHUB_REPOSITORY=owner/repo python source/clock/clock.py [--minutes 340]
"""
import argparse
import os
import sys
import time

import pandas as pd
import requests

API = "https://api.github.com/repos/" + os.environ.get("GITHUB_REPOSITORY", "Seung-Wook-Lee/colloquium-collect")
H = {"Authorization": f"Bearer {os.environ.get('GITHUB_TOKEN', '')}", "Accept": "application/vnd.github+json"}

# (이름, 요일(월=0), 시, 분, 채우는 시간(분), [(워크플로, 입력)])
# 시장지표(market.yml, 한투 접속 없음)는 하루 세 번: Cboe 풋콜은 뉴욕 장 마감 뒤 늦게 올라오고(07:49엔 없음),
# FRED 하이일드·10년 금리는 다음 날 뉴욕 오전에 올라옴(12/2 점검) → 09:07과 22:47에 다시 받아 채움.
JOBS = [
    ("판정 아침", (0, 1, 2, 3, 4, 5, 6), 6, 50, 60, [("gate.yml", {"dry": "false"})]),   # 주 1번·한 달 2번·분기 T/F (수집 전에)
    ("미국", (1, 2, 3, 4, 5), 6, 50, 180, [("stock.yml", {"market": "us", "dry": "false", "once": "true"}),
                                           ("market.yml", {"dry": "false"})]),
    ("시장지표 다시", (1, 2, 3, 4, 5), 8, 0, 30, [("market.yml", {"dry": "false"})]),
    ("판정 밤", (0, 1, 2, 3, 4, 5, 6), 18, 50, 30, [("gate.yml", {"dry": "false"})]),
    ("한국", (0, 1, 2, 3, 4), 18, 50, 130, [("stock.yml", {"market": "kr", "dry": "false", "once": "true"})]),
    ("시장지표 밤", (0, 1, 2, 3, 4), 23, 0, 30, [("market.yml", {"dry": "false"})]),   # 회의 뒤(다음 아침용)
    # 손기자님 채점(의장 12/3): 가격 수집 뒤, 홈페이지 만들기 전 → News Room에 그날 채점이 보임
    ("뉴스룸 확인 아침", (1, 2, 3, 4, 5), 8, 0, 30, [("son.yml", {})]),
    ("뉴스룸 확인 저녁", (0, 1, 2, 3, 4), 20, 0, 30, [("son.yml", {})]),
    # 홈페이지(보고서·회의 화면·회의 원고): 수집이 끝나면 chain()이 곧바로 만듦.
    ("홈페이지 밤", (0, 1, 2, 3, 4), 23, 30, 30, [("report.yml", {"when": "저녁"})]),   # 회의 뒤(시장지표 밤 반영)
    # 회의 준비 점검(의장 12/4 "9시에 일어나서 홈페이지 볼 거니까 9시까지"): 08:30·20:30 1차 점검(빠졌으면 다시 만듦),
    # 09:00·21:00 준비 점검, 09:30·21:30 대기 점검. 안 됐으면 ready.py가 홈페이지를 다시 만들고 빨간 실패로 남김.
    ("1차 점검 아침", (1, 2, 3, 4, 5), 8, 30, 20, [("ready.yml", {"when": "아침"})]),
    ("1차 점검 저녁", (0, 1, 2, 3, 4), 20, 30, 20, [("ready.yml", {"when": "저녁"})]),
    ("준비 점검 아침", (1, 2, 3, 4, 5), 9, 0, 20, [("ready.yml", {"when": "아침"})]),
    ("대기 점검 아침", (1, 2, 3, 4, 5), 9, 30, 20, [("ready.yml", {"when": "아침"})]),
    ("준비 점검 저녁", (0, 1, 2, 3, 4), 21, 0, 20, [("ready.yml", {"when": "저녁"})]),
    ("대기 점검 저녁", (0, 1, 2, 3, 4), 21, 30, 20, [("ready.yml", {"when": "저녁"})]),
]

# 회의(10:00 화~토, 22:00 월~금) 1시간 전까지 홈페이지 완성(의장 12/4).
# 창 안에서 수집(입력 워크플로)이 끝날 때마다 곧바로 손기자님 채점·홈페이지(report.yml, 회의 원고 포함)를 실행.
# (이름, 요일, 창 시작 시·분, 창 끝 시·분(09:00·21:00 = 의장이 홈페이지를 보는 시각, 이후 바꾸지 않음), 입력 워크플로)
CHAIN = [
    ("아침", (1, 2, 3, 4, 5), (6, 50), (9, 0), ["stock.yml", "market.yml"]),
    ("저녁", (0, 1, 2, 3, 4), (18, 50), (21, 0), ["stock.yml"]),
]


def now():
    return pd.Timestamp.now(tz="Asia/Seoul")


def due(t):
    """지금 채워야 할 (이름, 정해진 시각, 워크플로들). 정해진 시각 ≤ 지금 < 정해진 시각 + 채우는 시간."""
    out = []
    for nm, days, h, m, win, wfs in JOBS:
        at = t.normalize() + pd.Timedelta(hours=h, minutes=m)
        if t.weekday() in days and at <= t < at + pd.Timedelta(minutes=win):
            out.append((nm, at, wfs))
    return out


def started_since(wf, since):
    """since 뒤에 시작된 그 워크플로 실행이 있는가(예약·손 실행 모두, 실패 포함: 실패를 되풀이해 한투에 거듭 접속하지 않게).
    stock.yml 아침(06:50~09:50)과 저녁(18:50~21:00) 창이 겹치지 않으므로 시각만으로 시장이 갈림."""
    r = requests.get(f"{API}/actions/workflows/{wf}/runs", headers=H,
                     params={"created": f">={since.tz_convert('UTC'):%Y-%m-%dT%H:%M:%SZ}", "per_page": 20}, timeout=30)
    r.raise_for_status()
    runs = [x for x in r.json()["workflow_runs"] if x["conclusion"] != "cancelled"]
    return len(runs) > 0


def runs_since(wf, since):
    r = requests.get(f"{API}/actions/workflows/{wf}/runs", headers=H,
                     params={"created": f">={since.tz_convert('UTC'):%Y-%m-%dT%H:%M:%SZ}", "per_page": 30}, timeout=30)
    r.raise_for_status()
    return [x for x in r.json()["workflow_runs"] if x["conclusion"] != "cancelled"]


def chain(t, done):
    """수집이 끝나면 이어서 손기자님 채점 → 홈페이지(회의 원고 포함). 시각이 아니라 끝난 순서로 잇는다."""
    for when, days, (h0, m0), (h1, m1), inputs in CHAIN:
        a, b = t.normalize() + pd.Timedelta(hours=h0, minutes=m0), t.normalize() + pd.Timedelta(hours=h1, minutes=m1)
        if t.weekday() not in days or not (a <= t < b):
            continue
        try:
            ends = [pd.Timestamp(x["updated_at"]) for wf in inputs for x in runs_since(wf, a) if x["status"] == "completed"]
            if not ends:
                continue
            last = max(ends)
            key = ("chain", when, str(last))
            if key in done or runs_since("report.yml", last):
                done.add(key)
                continue
            print(f"[이어서] {when}: 수집 끝 {last.tz_convert('Asia/Seoul'):%H:%M} → 뉴스룸 확인·홈페이지", flush=True)
            if not runs_since("son.yml", a):
                dispatch("son.yml", {})
            dispatch("report.yml", {"when": when})
            done.add(key)
        except Exception as e:  # noqa: BLE001  (다음 바퀴에 다시)
            print(f"[오류] 이어서 {when}: {e}", flush=True)


def dispatch(wf, inputs):
    r = requests.post(f"{API}/actions/workflows/{wf}/dispatches", headers=H,
                      json={"ref": "main", "inputs": inputs}, timeout=30)
    print(f"[실행] {wf} {inputs} → {r.status_code}", flush=True)
    return r.status_code == 204


def tick(done):
    t = now()
    for nm, at, wfs in due(t):
        for wf, inputs in wfs:
            key = (nm, str(at.date()), wf)
            if key in done:
                continue
            try:
                if started_since(wf, at):
                    print(f"[있음] {nm} {at:%m-%d %H:%M} {wf} 이미 시작됨", flush=True)
                else:
                    dispatch(wf, inputs)
                done.add(key)
            except Exception as e:  # noqa: BLE001  (다음 바퀴에 다시)
                print(f"[오류] {nm} {wf}: {e}", flush=True)


def other_clock_waiting(me):
    """다른 시계 실행이 이미 기다리거나 돌고 있으면 자기 자신을 다시 실행하지 않음(시계가 여러 개로 불어나지 않게)."""
    for st in ("queued", "in_progress", "waiting", "pending"):
        r = requests.get(f"{API}/actions/workflows/clock.yml/runs", headers=H, params={"status": st, "per_page": 20}, timeout=30)
        if r.ok and any(str(x["id"]) != str(me) for x in r.json()["workflow_runs"]):
            return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=340)   # 깃허브 한 실행 한도 6시간보다 짧게
    ap.add_argument("--once", action="store_true", help="한 번만 보고 끝냄(시험용, 자기 자신 다시 실행 안 함)")
    a = ap.parse_args()
    end = time.time() + a.minutes * 60
    done = set()
    print(f"[시작] {now():%m-%d %H:%M} 한국 시각", flush=True)
    while True:
        tick(done)
        chain(now(), done)
        if a.once or time.time() >= end:
            break
        time.sleep(60)
    if not a.once:
        me = os.environ.get("GITHUB_RUN_ID", "")
        if other_clock_waiting(me):
            print("[다음 시계] 이미 있음", flush=True)
        else:
            dispatch("clock.yml", {})
    print(f"[끝] {now():%m-%d %H:%M} 한국 시각", flush=True)


if __name__ == "__main__":
    sys.exit(main())
