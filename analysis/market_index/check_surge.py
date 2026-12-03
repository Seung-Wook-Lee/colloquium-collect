"""검증 칸에서 급등 신호 검증 돌리기 (analysis/verify/surge_signals.py). 사례는 환경 변수 CASES(없으면 BE·PLTR·MU·MRVL).
PDF는 드라이브 '콜로키움 수집데이터/2_report'에 저장."""
import glob
import os
import subprocess
import sys

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cases = os.environ.get("CASES") or "BE:2026-11-25,PLTR:auto,MU:auto,MRVL:auto"
subprocess.run([sys.executable, os.path.join(R, "analysis/verify/surge_signals.py"), "--cases", cases, "--out", "out"], check=True)
subprocess.run([sys.executable, os.path.join(R, "analysis/report/save.py")] + glob.glob("out/*.pdf"), check=False)
