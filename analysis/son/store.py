"""카드 상자(제텔카스텐) — 손기자님의 기억 전부.

루만의 네 규칙을 그대로 옮김
 ① 카드 한 장 = 생각 하나 (txt 한 장, 사람이 그대로 읽을 수 있음)
 ② 고유 번호: 뉴스·사례 카드는 날짜-순번(20261203-01), 이어지는 기사는 가지 번호(20261203-01a), 교훈은 교훈-001
 ③ 연결: 연결.csv (보낸 카드, 받는 카드, 관계 = 비슷함·반대·이어짐·근거, 이유, 날짜)
 ④ 입구 카드: 사건 종류별 목차(카드/입구/관세.txt)

층(FinMem 방식)
 얕은 층 = 뉴스(검증 전) → 가운데 층 = 사례(검증 끝, 복기 포함) → 깊은 층 = 교훈(대표님 승인한 것만)

상자 위치: 기본 /mnt/project-files/손기자님 (환경 변수 SON_HOME 으로 바꿈).
"""
import csv
import datetime as dt
import os
import re

HOME = os.environ.get("SON_HOME", "/mnt/project-files/손기자님")
LAYERS = {"뉴스": "뉴스", "사례": "사례", "교훈": "교훈", "인사이트": "인사이트", "근거": "근거", "입구": "입구"}
# 카드 머리 칸 순서(사람이 읽기 좋게 고정)
FIELDS = ["번호", "층", "상태", "날짜", "분야", "제목", "출처", "사건종류", "관련", "방향", "기간",
          "기준일", "이유", "지켜볼점", "가격목표", "확률", "확률근거", "쓴인사이트", "닮음", "점수", "결과", "가지", "회상카드", "되먹임", "견본", "만든때"]
LINK_COLS = ["보낸카드", "받는카드", "관계", "이유", "날짜"]
# 사람이 읽는 앞부분(대표님 12/3 12:39 "원문과 토의 원문을 앞에 두고, 바로 그 뒤에 채점 결과"). 나머지 칸은 뒤에.
FRONT_HEAD = ["번호", "날짜", "제목"]
FRONT_SECTIONS = ["기사 원문", "올린 이유", "토의 원문", "검증 기준", "결과", "복기"]
TAIL = "\n===== 손기자님 칸(AI·코드가 적음) =====\n"


def path(*p):
    return os.path.join(HOME, *p)


def ensure():
    for d in ("카드/뉴스", "카드/사례", "카드/교훈", "카드/인사이트", "카드/근거", "카드/입구", "받는곳", "대화", "되돌아보기"):
        os.makedirs(path(d), exist_ok=True)
    if not os.path.exists(path("연결.csv")):
        with open(path("연결.csv"), "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerow(LINK_COLS)


def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")


# ---------------- 카드 읽기·쓰기 ----------------
class Card(dict):
    """머리 칸(dict) + 본문(.body). 본문은 '[사실]', '[의견]', '[복기]', '[결과]' 같은 단락."""

    def __init__(self, *a, body="", **kw):
        super().__init__(*a, **kw)
        self.body = body

    @property
    def id(self):
        return self["번호"]

    def sections(self):
        return re.findall(r"(?ms)^\[([^\]\n]+)\]\n(.*?)(?=^\[[^\]\n]+\]\n|\Z)", self.body)

    def text(self):
        """앞: 번호·날짜·제목 → 기사 원문 → 토의 원문 → 채점 결과 → 복기. 뒤: 나머지 단락과 머리 칸."""
        front = [f"{k}: {self[k]}" for k in FRONT_HEAD if self.get(k) not in (None, "")]
        secs = self.sections()
        order = [s for n in FRONT_SECTIONS for s in secs if s[0] == n] + [s for s in secs if s[0] not in FRONT_SECTIONS]
        body = "\n".join(f"[{n}]\n{t.strip()}\n" for n, t in order)
        rest = [f"{k}: {self[k]}" for k in FIELDS if k not in FRONT_HEAD and self.get(k) not in (None, "")]
        rest += [f"{k}: {v}" for k, v in self.items() if k not in FIELDS and v not in (None, "")]
        return "\n".join(front) + "\n---\n" + body.strip() + "\n" + TAIL + "\n".join(rest) + "\n"

    def file(self):
        return path("카드", self["층"], f"{self.id}.txt")

    def save(self):
        ensure()
        for layer in ("뉴스", "사례"):   # 층이 바뀌면 옛 자리 파일을 옮김(지우지 않고 새 층으로)
            old = path("카드", layer, f"{self.id}.txt")
            if layer != self["층"] and os.path.exists(old):
                os.replace(old, self.file())
        with open(self.file(), "w", encoding="utf-8") as f:
            f.write(self.text())
        return self

    def section(self, name):
        m = re.search(rf"\[{re.escape(name)}\]\n(.*?)(?=\n\[[^\]]+\]\n|\Z)", self.body, re.S)
        return m.group(1).strip() if m else ""

    def set_section(self, name, text):
        text = text.strip()
        if f"[{name}]" in self.body:
            self.body = re.sub(rf"\[{re.escape(name)}\]\n.*?(?=\n\[[^\]]+\]\n|\Z)", lambda _: f"[{name}]\n{text}\n", self.body, flags=re.S)
        else:
            self.body = self.body.rstrip() + f"\n\n[{name}]\n{text}\n"


def read(fp):
    raw = open(fp, encoding="utf-8").read()
    head, _, body = raw.partition("\n---\n")
    if TAIL in "\n" + body:                     # 새 모양: 머리 칸 대부분이 맨 뒤
        body, _, tail = ("\n" + body).rpartition(TAIL)
        head += "\n" + tail
    c = Card(body=body.lstrip("\n"))
    for line in head.splitlines():
        if ": " in line:
            k, v = line.split(": ", 1)
            c[k.strip()] = v.strip()
    return c


def get(cid):
    for layer in LAYERS:
        fp = path("카드", layer, f"{cid}.txt")
        if os.path.exists(fp):
            return read(fp)
    raise KeyError(f"카드 없음: {cid}")


def cards(layer=None):
    out = []
    for lay in ([layer] if layer else ["뉴스", "사례", "교훈"]):
        d = path("카드", lay)
        if os.path.isdir(d):
            out += [read(os.path.join(d, f)) for f in sorted(os.listdir(d)) if f.endswith(".txt")]
    return out


def new_id(date8):
    """날짜-순번. 같은 날 카드 수 + 1."""
    ensure()
    used = [c.id for c in cards() if c.id.startswith(date8)]
    n = 1 + max([int(re.match(rf"{date8}-(\d+)", u).group(1)) for u in used] or [0])
    return f"{date8}-{n:02d}"


def branch_id(parent):
    """이어지는 기사 = 루만식 가지 번호: 20261203-01 → 20261203-01a → 20261203-01b …"""
    kids = [c.id for c in cards() if re.fullmatch(re.escape(parent) + r"[a-z]", c.id)]
    return parent + "abcdefghijklmnopqrstuvwxyz"[len(kids)]


def next_lesson_id():
    ids = [int(c.id.split("-")[1]) for c in cards("교훈")]
    return f"교훈-{1 + max(ids or [0]):03d}"


# ---------------- 연결 ----------------
def links():
    ensure()
    with open(path("연결.csv"), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def link(a, b, rel, why=""):
    if a == b:
        return
    for r in links():
        if {r["보낸카드"], r["받는카드"]} == {a, b} and r["관계"] == rel:
            return
    with open(path("연결.csv"), "a", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerow([a, b, rel, why, now()])


def neighbors(cid):
    out = []
    for r in links():
        if r["보낸카드"] == cid:
            out.append((r["받는카드"], r["관계"], r["이유"]))
        elif r["받는카드"] == cid:
            out.append((r["보낸카드"], r["관계"], r["이유"]))
    return out


# ---------------- 입구 카드 ----------------
def kinds(card):
    return [k.strip() for k in re.split(r"[,·/]", card.get("사건종류", "")) if k.strip()]


def rebuild_entries():
    """입구 카드(사건 종류별 목차)를 카드 전체에서 다시 만든다."""
    ensure()
    by = {}
    for c in cards():
        for k in kinds(c):
            by.setdefault(k, []).append(c)
    for k, cs in by.items():
        lines = [f"번호: 입구-{k}", "층: 입구", f"제목: {k} — 입구 카드(목차)", f"만든때: {now()}", "---"]
        for c in sorted(cs, key=lambda c: c.get("날짜", "")):
            mark = {"뉴스": "○ 검증 전", "사례": "● 검증 끝", "교훈": "★ 교훈"}.get(c["층"], "")
            res = c.get("결과", "")
            lines.append(f"{c.id}  {c.get('날짜', '')}  {mark}  {c.get('제목', '')}" + (f"  ({res})" if res else ""))
        with open(path("카드", "입구", f"{k}.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return by
