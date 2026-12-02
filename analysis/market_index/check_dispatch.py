"""수집 시계 확인(12/2): 깃허브 실행 안에서 GITHUB_TOKEN으로 다른 워크플로를 실행할 수 있는가 → short.yml 시험 실행(dry)."""
import os

import requests

API = "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"]
H = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
r = requests.post(f"{API}/actions/workflows/short.yml/dispatches", headers=H, json={"ref": "main", "inputs": {"dry": "true"}}, timeout=30)
print("short.yml 실행 요청 →", r.status_code, r.text[:200])
