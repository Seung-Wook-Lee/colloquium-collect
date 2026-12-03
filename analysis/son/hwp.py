"""한글 파일에서 글만 뽑기 (대표님 12/3 "일단 hwp?").
 - .hwpx: 압축 파일 안 Contents/section*.xml 의 <hp:t> 글
 - .hwp(5.0): OLE 상자 안 BodyText/Section* (zlib 압축) 의 문단 글 기록(태그 67)
 한글과컴퓨터 공개 문서 '한글 문서 파일 형식 5.0'의 기록 구조를 따름. 표·그림 속 글도 문단이면 나옴.
"""
import re
import struct
import zipfile
import zlib


def hwpx_text(fp):
    out = []
    with zipfile.ZipFile(fp) as z:
        for n in sorted(x for x in z.namelist() if re.match(r"Contents/section\d+\.xml", x)):
            xml = z.read(n).decode("utf-8", "ignore")
            for p in re.findall(r"<hp:p[ >].*?</hp:p>", xml, re.S):
                t = "".join(re.findall(r"<hp:t[^>]*>(.*?)</hp:t>", p, re.S))
                out.append(re.sub(r"<[^>]+>", "", t))
    return "\n".join(out)


def _para_text(data):
    out, i = [], 0
    while i + 4 <= len(data):
        hdr = struct.unpack("<I", data[i:i + 4])[0]
        tag, size = hdr & 0x3FF, (hdr >> 20) & 0xFFF
        i += 4
        if size == 0xFFF:
            size = struct.unpack("<I", data[i:i + 4])[0]
            i += 4
        if tag == 67:   # 문단 글
            raw, s, j = data[i:i + size], [], 0
            while j + 2 <= len(raw):
                ch = struct.unpack("<H", raw[j:j + 2])[0]
                if ch in (1, 2, 3, 11, 12, 14, 15, 16, 17, 18, 21, 22, 23):   # 확장 조종 글자: 16바이트
                    j += 16
                    continue
                if ch in (4, 5, 6, 7, 8, 9, 19, 20):                           # 인라인 조종 글자: 16바이트
                    j += 16
                    continue
                if ch in (10, 13):
                    s.append("\n")
                elif ch >= 32:
                    s.append(chr(ch))
                j += 2
            out.append("".join(s).rstrip("\n"))
        i += size
    return "\n".join(out)


def hwp_text(fp):
    import olefile
    ole = olefile.OleFileIO(fp)
    head = ole.openstream("FileHeader").read()
    compressed = bool(head[36] & 1)
    secs = sorted([e for e in ole.listdir() if e[0] == "BodyText"], key=lambda e: int(re.sub(r"\D", "", e[1]) or 0))
    out = []
    for e in secs:
        data = ole.openstream(e).read()
        if compressed:
            data = zlib.decompress(data, -15)
        out.append(_para_text(data))
    return "\n".join(out)


def read_any(fp):
    low = fp.lower()
    if low.endswith(".hwpx"):
        return hwpx_text(fp)
    if low.endswith(".hwp"):
        return hwp_text(fp)
    with open(fp, "rb") as f:
        head = f.read(8)
    if head.startswith(b"\xd0\xcf\x11\xe0"):   # 이름에 확장자가 없는 올린 파일
        return hwp_text(fp)
    if head.startswith(b"PK"):
        return hwpx_text(fp)
    return open(fp, encoding="utf-8").read()
