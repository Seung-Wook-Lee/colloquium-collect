"""센터 보고서 A4 한 장 그리기 (의장 12/1 10:55 "각 센터별로 A4 용지 한 장으로 말끔하게, 코딩으로").

- 무엇을 쓸지는 각 센터 파일의 코드 규칙이 정한다. 여기는 종이에 그리기만 한다.
- 줄 간격을 넉넉히(의장 "줄간격 좁아서 보이지도 않음").
- 글자체 프리텐다드, 글자 크기는 하나(SIZE). 제목만 조금 굵게(의장 12/1 16:46 "제목은 크고 자료는 작은데, 그럴 필요 없음").
"""
import os
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

W, H = 8.27, 11.69          # A4 (인치)
M = 0.85                    # 좌우 여백(인치, 약 2.2cm)
SIZE = 9                    # 모든 글자 크기(제목·본문·표 같음)
INK, GREY, LINE = "#111827", "#6b7280", "#d1d5db"
CENTER_COLOR = {1: "#059669", 2: "#ca8a04", 3: "#dc2626", 4: "#2563eb", 5: "#7c3aed"}   # 스트림릿과 같은 색(12/1)


FONTS = [  # 앞에 있는 것부터 (프리텐다드 = 워크플로가 받아 둠)
    ("fonts/Pretendard-Regular.otf", "fonts/Pretendard-SemiBold.otf"),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    ("/usr/share/fonts/truetype/nanum/NanumGothic.ttf", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"),
    (os.path.expanduser("~/.fonts/NanumGothic.ttf"), ""),
]


def _font():
    for reg, bold in FONTS:
        if os.path.exists(reg):
            for p in (reg, bold):
                if p and os.path.exists(p):
                    font_manager.fontManager.addfont(p)
            return font_manager.FontProperties(fname=reg).get_name()
    raise RuntimeError("한글 글꼴 없음")


plt.rcParams["font.family"] = [_font(), "DejaVu Sans"]   # 글꼴에 없는 기호는 DejaVu로
plt.rcParams["axes.unicode_minus"] = False


class Page:
    """위에서 아래로 내려가며 쓰는 A4 한 장. y는 위에서부터 인치."""

    def __init__(self, center_no, title, sub):
        self.fig = plt.figure(figsize=(W, H))
        self.y = M
        c = CENTER_COLOR[center_no]
        self.fig.patches.append(plt.Rectangle((0, 1 - 0.7 / H), 1, 0.7 / H, transform=self.fig.transFigure,
                                              color=c, zorder=0))
        self.text(M, 0.28, title, color="white", weight="bold")
        self.text(M, 0.5, sub, color="white")
        self.y = 0.85

    def text(self, x, y, s, size=SIZE, color=INK, weight="normal", ha="left"):
        self.fig.text(x / W, 1 - y / H, s, fontsize=size, color=color, weight=weight, ha=ha, va="center")

    def section(self, s, color=INK):
        self.y += 0.1
        self.text(M, self.y, s, weight="bold", color=color)
        self.y += 0.12
        self.fig.add_artist(plt.Line2D([M / W, 1 - M / W], [1 - self.y / H] * 2, color=LINE, lw=0.8))
        self.y += 0.19

    def para(self, s, color=INK, width=82, gap=0.21, indent=0.0, weight="normal"):
        for i, line in enumerate(textwrap.wrap(s, width) or [""]):
            self.text(M + indent, self.y, line, color=color, weight=weight)   # 둘째 줄도 같은 자리에서 시작
            self.y += gap

    def table(self, head, rows, widths, gap=0.19, styles=None, size=SIZE):
        """rows: 글자 목록. styles[i][j] = dict(color=…, weight=…) (없으면 기본). 폭 합이 본문 폭보다 크면 줄임."""
        tw = W - 2 * M
        if sum(widths) > tw:
            widths = [w * tw / sum(widths) for w in widths]
        xs = [M]
        for w in widths[:-1]:
            xs.append(xs[-1] + w)
        for x, h in zip(xs, head):
            self.text(x + 0.03, self.y, h, size=size, weight="bold", color=GREY)
        self.y += 0.1
        self.fig.add_artist(plt.Line2D([M / W, 1 - M / W], [1 - self.y / H] * 2, color=INK, lw=0.8))
        self.y += gap * 0.65
        for i, r in enumerate(rows):
            if i % 2:
                self.fig.patches.append(plt.Rectangle((M / W, 1 - (self.y + gap / 2) / H), 1 - 2 * M / W, gap / H,
                                                      transform=self.fig.transFigure, color="#f3f4f6", zorder=0))
            for j, (x, w, v) in enumerate(zip(xs, widths, r)):
                st = (styles[i][j] if styles and styles[i] and styles[i][j] else {})
                self.text(x + 0.03, self.y, v, size=size, **st)
            self.y += gap
        self.y += 0.05

    def kpis(self, items):
        """① 오늘의 판정: 큰 숫자 칸 여러 개. items = [(이름, 값, 아래 작은 글)]"""
        n, tw, h, g = len(items), W - 2 * M, 0.95, 0.15
        w = (tw - g * (n - 1)) / n
        for i, (lab, val, sub) in enumerate(items):
            x = M + i * (w + g)
            self.fig.patches.append(plt.Rectangle((x / W, 1 - (self.y + h) / H), w / W, h / H, transform=self.fig.transFigure,
                                                  facecolor="#f3f4f6", edgecolor=LINE, lw=0.8, zorder=0))
            self.text(x + 0.12, self.y + 0.2, lab, color=GREY)
            self.text(x + 0.12, self.y + 0.52, val, size=SIZE * 2, weight="bold")
            if sub:
                self.text(x + 0.12, self.y + 0.8, sub, color=GREY)
        self.y += h + 0.2

    def two_lists(self, lt, ll, rt, rl, gap=0.3):
        """④ 주목: 왼쪽·오른쪽 두 목록(양 끝)"""
        half = (W - 2 * M) / 2
        y0 = self.y
        for x, t, ls in ((M, lt, ll), (M + half + 0.1, rt, rl)):
            self.y = y0
            self.text(x, self.y, t, weight="bold")
            self.y += gap
            for line in (ls or ["없음"]):
                self.text(x, self.y, line)
                self.y += gap
        self.y = y0 + gap * (1 + max(len(ll or [1]), len(rl or [1]))) + 0.05

    def empty(self, lines):
        """새 자료가 없는 날: 이유만 쓰고 나머지는 비움(의장 12/1 "모든 게 다 비어 있어야 함")"""
        for s in lines:
            self.para(s, gap=0.26)

    def axes(self, height):
        ax = self.fig.add_axes([(M + 0.4) / W, 1 - (self.y + height) / H, (W - 2 * M - 0.5) / W, height / H])
        ax.tick_params(labelsize=SIZE)
        ax.grid(axis="y", color=LINE, lw=0.5)
        for k in ("top", "right"):
            ax.spines[k].set_visible(False)
        self.y += height + 0.3
        return ax

    def foot(self, s, width=80):
        ls = textwrap.wrap(s, width)
        for i, line in enumerate(ls):
            self.text(M, H - 0.5 - 0.18 * (len(ls) - i), line, color=GREY)

    def save(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.fig.savefig(path)
        if path.endswith(".pdf"):
            self.fig.savefig(path[:-4] + ".png", dpi=110)
            self.fig.savefig(path[:-4] + "_p1.png", dpi=160)    # 홈페이지용(크게 봐도 선명하게)(장마다 한 그림)
        plt.close(self.fig)
        return path


def save_pages(pages, path):
    """여러 장을 PDF 하나로"""
    from matplotlib.backends.backend_pdf import PdfPages
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with PdfPages(path) as pdf:
        for pg in pages:
            pdf.savefig(pg.fig)
    for i, pg in enumerate(pages):
        if i == 0:
            pg.fig.savefig(path[:-4] + ".png", dpi=110)
        pg.fig.savefig(path[:-4] + f"_p{i + 1}.png", dpi=160)    # 홈페이지용(크게 봐도 선명하게)(장마다 한 그림)
        plt.close(pg.fig)
    return path
