"""회의 준비 점검(의장 12/4): 회의 10:00(화~토)·22:00(월~금).
- 08:30·20:30(1차): 오늘 수집 뒤 홈페이지(보고서·회의 화면·회의 원고)가 다 올라갔는가. 빠졌으면 다시 만들어 09:00·21:00 전에 올림.
- 09:00·21:00(1시간 전, 의장이 홈페이지를 보는 시각): 다시 확인.
- 09:30·21:30(30분 전): 다시 확인(대기).
안 됐으면 홈페이지(report.yml)를 다시 실행하고, 이 실행을 실패(빨간 X)로 남긴다. 결과 표는 실행 요약에 씀.

실행: GITHUB_TOKEN=… GITHUB_REPOSITORY=owner/repo python source/clock/ready.py --when 아침|저녁
"""
import argparse
import os
import sys

import pandas as pd
import requests

API = "https://api.github.com/repos/" + os.environ.get("GITHUB_REPOSITORY", "Seung-Wook-Lee/colloquium-collect")
H = {"Authorization": f"Bearer {os.environ.get('GITHUB_TOKEN', '')}", "Accept": "application/vnd.github+json"}
START = {"아침": (6, 50), "저녁": (18, 50)}        # 그날 수집 시작(clock.py와 같음)
INPUTS = {"아침": ["stock.yml", "market.yml"], "저녁": ["stock.yml"]}
KST = "Asia/Seoul"


def runs(wf, since):
    r = requests.get(f"{API}/actions/workflows/{wf}/runs", headers=H,
                     params={"created": f">={since.tz_convert('UTC'):%Y-%m-%dT%H:%M:%SZ}", "per_page": 30}, timeout=30)
    r.raise_for_status()
    return [x for x in r.json()["workflow_runs"] if x["conclusion"] != "cancelled"]


def pages_ok(run):
    """홈페이지 올리기(pages 일)까지 성공했는가"""
    r = requests.get(run["jobs_url"], headers=H, timeout=30)
    r.raise_for_status()
    return any(j["name"] == "pages" and j["conclusion"] == "success" for j in r.json()["jobs"])


def k(ts):
    return pd.Timestamp(ts).tz_convert(KST).strftime("%H:%M")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--when", required=True, choices=["아침", "저녁"])
    ap.add_argument("--dry", action="store_true", help="점검만(다시 실행하지 않음)")
    a = ap.parse_args()
    now = pd.Timestamp.now(tz=KST)
    h, m = START[a.when]
    start = now.normalize() + pd.Timedelta(hours=h, minutes=m)
    rows, ok = [], True

    ends = []
    for wf in INPUTS[a.when]:
        rr = runs(wf, start)
        if not rr:
            rows.append((wf, "실행 없음", "")); ok = False
            continue
        x = rr[0]
        st = x["conclusion"] or x["status"]
        rows.append((wf, st, k(x["updated_at"]) if x["status"] == "completed" else ""))
        if x["status"] == "completed":
            ends.append(pd.Timestamp(x["updated_at"]))
        else:
            ok = False
    last = max(ends) if ends else start
    rep = [x for x in runs("report.yml", start)]
    good = [x for x in rep if x["conclusion"] == "success" and pd.Timestamp(x["created_at"]) >= last and pages_ok(x)]
    busy = [x for x in rep if x["status"] != "completed"]
    if good:
        rows.append(("홈페이지·회의 원고", "올라감", k(good[0]["updated_at"])))
    else:
        ok = False
        rows.append(("홈페이지·회의 원고", "만드는 중" if busy else "없음/실패", ""))
        if not busy and not a.dry:   # 다시 만들기
            r = requests.post(f"{API}/actions/workflows/report.yml/dispatches", headers=H,
                              json={"ref": "main", "inputs": {"when": a.when}}, timeout=30)
            rows.append(("홈페이지 다시 실행", str(r.status_code), now.strftime("%H:%M")))

    meet = "10:00" if a.when == "아침" else "22:00"
    head = f"## {now:%m-%d %H:%M} {a.when} 회의({meet}) 준비 점검: {'준비 완료' if ok else '준비 안 됨'}"
    table = "\n".join([head, "", "| 항목 | 상태 | 끝난 시각 |", "|---|---|---|"] + [f"| {a_} | {b_} | {c_} |" for a_, b_, c_ in rows])
    print(table)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(table + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
