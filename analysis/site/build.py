"""홈페이지(깃허브 페이지)에 올릴 회의 화면과 보고서를 한 묶음으로 만들고 잠근다.

1. 회의 화면: 회의 화면 코드(app/streamlit_app.py)를 그대로 돌리되, streamlit 대신 fake_st로 받아 적는다.
   → 첫 화면(센터 칸 다섯 개), 센터별 화면 1~6, plotly 그래프 자료.
2. 보고서: analysis/report가 만든 각 장 그림(out/*_p1.png ...).
3. 묶음(JSON)을 gzip으로 줄이고 AES-256-GCM으로 잠근다. 그 열쇠는 공개키(site/pubkey.pem)로 잠근다.
   푸는 개인키는 비밀번호로 잠근 화면(site/index.html) 안에만 있다.
실행: python analysis/site/build.py out _site/content.enc.json   (DRIVE_URL·DRIVE_TOKEN 필요)
"""
import base64
import datetime as dt
import glob
import gzip
import json
import os
import runpy
import sys
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "analysis", "report"))
import fake_st  # noqa: E402
import site_pack  # noqa: E402  (보고서 그림 묶기·잠그기)

DT = {"f8": np.float64, "f4": np.float32, "i1": np.int8, "i2": np.int16, "i4": np.int32, "i8": np.int64,
      "u1": np.uint8, "u2": np.uint16, "u4": np.uint32, "u8": np.uint64}


def plain(o):
    """plotly의 압축 배열({dtype, bdata})을 보통 숫자 목록으로 (홈페이지에서 봉·기간을 바꿀 때 다루기 쉽게)"""
    if isinstance(o, dict):
        if set(o) >= {"dtype", "bdata"} and o["dtype"] in DT:
            a = np.frombuffer(base64.b64decode(o["bdata"]), dtype=DT[o["dtype"]])
            if "shape" in o:
                a = a.reshape([int(x) for x in str(o["shape"]).split(",")])
            return [None if (isinstance(v, float) and np.isnan(v)) else v for v in a.tolist()]
        return {k: plain(v) for k, v in o.items()}
    if isinstance(o, list):
        return [plain(v) for v in o]
    return o


def bigger(o, k=1.2, parent=""):
    """그래프 글자 크기 20% 키움 (12/3 의장 "글씨가 너무 작음"): 이름이 font로 끝나는 칸의 size만"""
    if isinstance(o, dict):
        for key, v in list(o.items()):
            if key == "size" and parent.endswith("font") and isinstance(v, (int, float)):
                o[key] = round(v * k, 1)
            else:
                bigger(v, k, key if isinstance(v, dict) else parent if isinstance(v, list) else "")
    elif isinstance(o, list):
        for v in o:
            bigger(v, k, parent)
    return o


def meeting():
    sys.modules["streamlit"] = fake_st
    sys.path.insert(0, os.path.join(ROOT, "app"))
    err = ""
    try:
        runpy.run_path(os.path.join(ROOT, "app", "streamlit_app.py"), run_name="__main__")
    except fake_st.StopApp:
        err = "자료를 읽지 못해 화면을 다 만들지 못했습니다."
    except Exception:  # noqa: BLE001
        err = "화면을 만들다 멈췄습니다: " + traceback.format_exc(limit=2).splitlines()[-1]
        traceback.print_exc()

    hidden = []

    def find(n):
        for k in n.kids:
            if isinstance(k, fake_st.Node):
                if "hidden_centers" in k.cls:
                    hidden.append(k)
                find(k)
    find(fake_st.ROOT)
    sections, cur = {}, None
    for k in (hidden[0].kids if hidden else []):
        if isinstance(k, str) and "id='sec-" in k:
            cur = int(k.split("id='sec-")[1][0])
            sections[cur] = []
        if cur is not None:
            sections[cur].append(k if isinstance(k, str) else k.html())
    home = fake_st.ROOT.html(skip=set(hidden))
    figs = [plain(json.loads(f)) for f in fake_st.FIGS]
    for f in figs:   # 그래프마다 들어 있는 모양 틀(template)은 같으니 하나만
        f.get("layout", {}).pop("template", None)
        bigger(f.get("layout", {}))
    print(f"[회의 화면] 센터 {sorted(sections)} · 그래프 {len(figs)}개" + (f" · {err}" if err else ""))
    return {"home": home, "sections": {str(k): "".join(v) for k, v in sections.items()}, "figs": figs,
            "bong": fake_st.RADIO.get("options", ["일봉", "주봉", "월봉"]), "error": err}


# 화면 모양(site_src/ui.css)·동작(site_src/ui.js)을 묶음에 함께 싣는다. 잠금 화면(site/index.html)은 비밀번호가 있어야
# 다시 만들 수 있으므로, 첫 화면 HTML 맨 앞에 style과 '그림 못 읽으면 ui.js 실행' 한 줄을 붙여 묶음만으로 고친다 (12/3).
UI_HOOK = ("<style id='ui-css'>{css}</style>"
           "<img alt='' hidden src='data:image/png;base64,AA' onerror=\"if(typeof D!=='undefined'&&D.ui)new Function(D.ui.js)()\">")


def ui():
    rd = lambda f: open(os.path.join(ROOT, "site_src", f), encoding="utf-8").read()
    return {"css": rd("ui.css"), "js": rd("ui.js")}


if __name__ == "__main__":
    out_dir, dst = sys.argv[1], sys.argv[2]
    rep = site_pack.pack(out_dir) if os.path.isdir(out_dir) else {"when": "", "made": "", "centers": []}
    kst = dt.datetime.utcnow() + dt.timedelta(hours=9)
    payload = {"made": f"{kst:%Y-%m-%d %H:%M}", "meeting": meeting(), "reports": rep, "ui": ui()}
    payload["meeting"]["home"] = UI_HOOK.replace("{css}", payload["ui"]["css"]) + payload["meeting"]["home"]
    raw = gzip.compress(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    json.dump(site_pack.lock_bytes(raw, os.path.join(ROOT, "site", "pubkey.pem")), open(dst, "w"))
    print(f"[홈페이지] 보고서 {len(rep['centers'])}개 센터, 묶음 {len(raw) / 1e6:.1f}MB(줄인 뒤) → {dst}")
