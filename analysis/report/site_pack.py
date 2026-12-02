"""홈페이지(깃허브 페이지)에 올릴 보고서 묶음을 잠가서 만든다.
- 보고서 각 장의 그림(out/*_p1.png ...)과 드라이브 링크(out/links.json)를 한 묶음(JSON)으로 만든다.
- 묶음은 AES-256-GCM으로 잠그고, 그 열쇠는 공개키(site/pubkey.pem, RSA-OAEP SHA-256)로 잠근다.
- 푸는 개인키는 비밀번호로 잠근 첫 화면(site/index.html) 안에만 있다. 그래서 비밀번호 없이는 그림을 볼 수 없다.
실행: python analysis/report/site_pack.py out _site/content.enc.json
"""
import base64
import glob
import json
import os
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

b64 = lambda b: base64.b64encode(b).decode()


def pack(out_dir):
    meta = json.load(open(os.path.join(out_dir, "links.json"), encoding="utf-8")) \
        if os.path.exists(os.path.join(out_dir, "links.json")) else {"when": "", "made": "", "reports": []}
    url = {r["no"]: r["url"] for r in meta.get("reports", [])}
    centers = []
    for pdf in sorted(glob.glob(os.path.join(out_dir, "*.pdf"))):
        parts = os.path.basename(pdf)[:-4].split("_")      # 날짜_때_번호_센터.pdf
        if len(parts) < 4:
            continue
        no = int(parts[2])
        pages = sorted(glob.glob(pdf[:-4] + "_p*.png"), key=lambda f: int(f.rsplit("_p", 1)[1][:-4]))
        centers.append({"no": no, "name": parts[3], "url": url.get(no, ""),
                        "pages": [b64(open(f, "rb").read()) for f in pages]})
        meta.setdefault("when", f"{parts[0]} {parts[1]}")
        if not meta["when"]:
            meta["when"] = f"{parts[0]} {parts[1]}"
    return {"when": meta.get("when", ""), "made": meta.get("made", ""), "centers": sorted(centers, key=lambda c: c["no"])}


def lock(payload, pubkey_path):
    return lock_bytes(json.dumps(payload, ensure_ascii=False).encode(), pubkey_path)


def lock_bytes(raw, pubkey_path):
    pub = serialization.load_pem_public_key(open(pubkey_path, "rb").read())
    key, iv = AESGCM.generate_key(bit_length=256), os.urandom(12)
    data = AESGCM(key).encrypt(iv, raw, None)   # 끝 16바이트 = 확인값
    ek = pub.encrypt(key, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    return {"key": b64(ek), "iv": b64(iv), "data": b64(data)}


if __name__ == "__main__":
    out_dir, dst = sys.argv[1], sys.argv[2]
    p = pack(out_dir)
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    json.dump(lock(p, "site/pubkey.pem"), open(dst, "w"))
    print(f"[홈페이지] {len(p['centers'])}개 센터, {sum(len(c['pages']) for c in p['centers'])}장 잠금 → {dst}")
