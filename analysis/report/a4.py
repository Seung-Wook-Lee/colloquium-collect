"""센터 보고서 A4 한 장 그리기 (의장 12/1 10:55 "각 센터별로 A4 용지 한 장으로 말끔하게, 코딩으로").

- 무엇을 쓸지는 각 센터 파일의 코드 규칙이 정한다. 여기는 종이에 그리기만 한다.
- 줄 간격을 넉넉히(의장 "줄간격 좁아서 보이지도 않음").
"""
import os
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

W, H = 8.27, 11.69          # A4 (인치)
M = 0.55                    # 여백
INK, GREY, LINE = "#111827", "#6b7280", "#d1d5db"
CENTER_COLOR = {1: "#059669", 2: "#ca8a04", 3: "#dc2626", 4: "#2563eb", 5: "#7c3aed"}   # 스트림릿과 같은 색(12/1)


def _font():
    for p in ("/usr/share/fonts/truetype/nanum/NanumGothic.ttf", os.path.expanduser("~/.fonts/NanumGothic.ttf")):
        if os.path.exists(p):
            font_manager.fontManager.addfont(p)
            b = p.replace("NanumGothic.ttf", "NanumGothicBold.ttf")
            if os.path.exists(b):
                font_manager.fontManager.addfont(b)
            return font_manager.FontProperties(fname=p).get_name()
    for f in font_manager.fontManager.ttflist:
        if "Nanum" in f.name or "CJK" in f.name:
            return f.name
    raise RuntimeError("한글 글꼴 없음 (fonts-nanum 설치 필요)")


plt.rcParams["font.family"] = [_font(), "DejaVu Sans"]   # 나눔에 없는 − σ ① 은 DejaVu로
plt.rcParams["axes.unicode_minus"] = False


class Page:
    """위에서 아래로 내려가며 쓰는 A4 한 장. y는 위에서부터 인치."""

    def __init__(self, center_no, title, sub):
        self.fig = plt.figure(figsize=(W, H))
        self.y = M
        c = CENTER_COLOR[center_no]
        self.fig.patches.append(plt.Rectangle((0, 1 - 0.85 / H), 1, 0.85 / H, transform=self.fig.transFigure,
                                              color=c, zorder=0))
        self.text(M, 0.36, title, size=17, color="white", weight="bold")
        self.text(M, 0.64, sub, size=9, color="white")
        self.y = 1.05

    def text(self, x, y, s, size=10, color=INK, weight="normal", ha="left"):
        self.fig.text(x / W, 1 - y / H, s, fontsize=size, color=color, weight=weight, ha=ha, va="center")

    def section(self, s, color=INK):
        self.y += 0.1
        self.text(M, self.y, s, size=12, weight="bold", color=color)
        self.y += 0.13
        self.fig.add_artist(plt.Line2D([M / W, 1 - M / W], [1 - self.y / H] * 2, color=LINE, lw=0.8))
        self.y += 0.19

    def para(self, s, size=10, color=INK, width=62, gap=0.27, indent=0.0):
        for i, line in enumerate(textwrap.wrap(s, width) or [""]):
            self.text(M + indent + (0.18 if i else 0), self.y, line, size=size, color=color)
            self.y += gap

    def table(self, head, rows, widths, size=7.4, gap=0.205, styles=None):
        """rows: 글자 목록. styles[i][j] = dict(color=…, weight=…) (없으면 기본)."""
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
                fs = size
                while len(v) * fs * 0.0128 > w - 0.05 and fs > 5.2:   # 칸보다 길면 글자를 줄임(자르지 않음)
                    fs -= 0.2
                self.text(x + 0.03, self.y, v, size=fs, **st)
            self.y += gap
        self.y += 0.05

    def empty(self, lines):
        """새 자료가 없는 날: 이유만 쓰고 나머지는 비움(의장 12/1 "모든 게 다 비어 있어야 함")"""
        for s in lines:
            self.para(s, size=11, width=60, gap=0.32)

    def axes(self, height):
        ax = self.fig.add_axes([(M + 0.35) / W, 1 - (self.y + height) / H, (W - 2 * M - 0.45) / W, height / H])
        self.y += height + 0.3
        return ax

    def foot(self, s, width=118):
        for i, line in enumerate(textwrap.wrap(s, width)):
            self.text(M, H - 0.42 + i * 0.15, line, size=6.8, color=GREY)

    def save(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.fig.savefig(path)
        if path.endswith(".pdf"):
            self.fig.savefig(path[:-4] + ".png", dpi=110)
        plt.close(self.fig)
        return path
