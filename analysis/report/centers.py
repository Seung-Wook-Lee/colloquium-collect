"""센터 구분도와 기준표 PDF. 기준 글은 각 센터 코드의 RULES를 그대로 읽는다(여기서 새로 쓰지 않음).
실행: python analysis/report/centers.py [출력.pdf]
"""
import os
import sys
import textwrap

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.dirname(HERE)
sys.path[:0] = [HERE, A, os.path.join(A, "market_index"), os.path.join(A, "value"), os.path.join(A, "chart"),
                os.path.join(A, "flow"), os.path.join(A, "quant")]
import a4  # noqa: E402  (한글 글꼴, 색)
import chart as CH  # noqa: E402
import quant as QU  # noqa: E402
import value as VA  # noqa: E402
import vote as VO  # noqa: E402
from kr import flow_kr as FK  # noqa: E402
from us import flow_us as FU  # noqa: E402

W, H = 8.27, 11.69
M = 0.95                      # 좌우 여백(인치)
TOP, BOT = 1.0, 0.9           # 위·아래 여백
INK, GREY, LINE, SOFT = "#111827", "#6b7280", "#d1d5db", "#f3f4f6"
COL = a4.CENTER_COLOR


def clean(s):
    """글에 사람 이름·지시 표현이 남지 않게"""
    return (s.replace("의장 기준", "자체 기준").replace("의장 제공 그래프", "제공 그래프")
             .replace("의장", "").replace("  ", " ").strip())


def mi_rows():
    rows = [(no, nm, txt, "") for no, nm, txt in VO.RULES if no.startswith("MI")]
    rows += [(no, nm, txt, "켜진 수에 안 들어감, 그래프만") for no, nm, txt in VO.RULES if not no.startswith("MI")]
    return rows


CENTERS = [
    (1, "마켓센터", "", "시장이 바닥 근처인가", "MI01~MI20 + 참고1",
     "켜진 기준 수 / 자료 있는 기준 수", mi_rows()),
    (2, "밸류센터", "", "기업이 싼가, 돈을 잘 버는가", "V01~V13",
     "종목별 값과 유니버스 안 순위", [(n, a, b, c) for n, a, b, c in VA.RULES]),
    (3, "차트센터", "", "가격 흐름이 강한가, 과매도인가", f"C01~{CH.RULES[-1][0]}",
     "종목별 상태(과매도·강함 등)", [(n, a, b, c) for n, a, b, c in CH.RULES]),
    (4, "수급센터", "", "누가 사고 누가 파는가 (한국·미국 따로)", "한국 FLOW01~07 · 미국 FLOW01~05",
     "종목별 값", [("한국 " + n, a, b, c) for n, a, b, c in FK.RULES] + [("미국 " + n, a, b, c) for n, a, b, c in FU.RULES]),
    (5, "퀀트센터", "", "투자 전략 (22개 모델이 따로 판정)", "Q01~Q22",
     "종목별 매수·중립·매도", [(n, a, b, c) for n, a, b, c in QU.RULES]),
]


def page():
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)          # 위에서 아래로 인치
    ax.axis("off")
    return fig, ax


def header(ax, title, sub, n):
    ax.text(M, TOP - 0.35, "스튜디오 톰앤수 회의", fontsize=8, color=GREY, va="baseline")
    ax.text(W - M, TOP - 0.35, "2026-12-02", fontsize=8, color=GREY, va="baseline", ha="right")
    ax.plot([M, W - M], [TOP - 0.25, TOP - 0.25], color=INK, lw=1.2)
    ax.text(M, TOP + 0.25, title, fontsize=17, fontweight="bold", color=INK, va="baseline")
    if sub:
        ax.text(M, TOP + 0.55, sub, fontsize=9, color=GREY, va="baseline")
    ax.plot([M, W - M], [H - BOT + 0.25, H - BOT + 0.25], color=LINE, lw=0.6)
    ax.text(W - M, H - BOT + 0.5, f"{n}", fontsize=8, color=GREY, ha="right")


def box(ax, x, y, w, h, fc, ec=None, r=0.08, lw=0.8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                fc=fc, ec=ec or fc, lw=lw))


def diagram(pdf):
    fig, ax = page()
    header(ax, "센터 구분도", "회의 발표 순서대로 다섯 센터. 모든 센터는 구글 드라이브에 모인 자료만 읽습니다.", 1)
    x0, x1 = M, W - M
    # 자료 상자
    y = TOP + 0.95
    box(ax, x0, y, x1 - x0, 0.62, SOFT, LINE)
    ax.text(x0 + 0.2, y + 0.27, "자료 수집 (source/)", fontsize=10.5, fontweight="bold", color=INK, va="center")
    ax.text(x0 + 0.2, y + 0.47, "가격·거래량 10년치, 시장 지표, 재무(SEC·DART), 수급(한투), 13F·공매도", fontsize=8.5,
            color=GREY, va="center")
    ax.text(x1 - 0.2, y + 0.31, "구글 드라이브\n'콜로키움 수집데이터'", fontsize=8.5, color=INK, ha="right", va="center",
            linespacing=1.4)
    # 화살표
    ax.annotate("", xy=(W / 2, y + 1.05), xytext=(W / 2, y + 0.66),
                arrowprops=dict(arrowstyle="-|>", color=GREY, lw=1.2))
    ax.text(W / 2 + 0.12, y + 0.86, "분석은 읽기만 (analysis/)", fontsize=8, color=GREY, va="center")
    # 센터 띠
    y = TOP + 2.15
    hh, gap = 1.22, 0.2
    for k, name, who, ask, rng, out, rows in CENTERS:
        c = COL[k]
        box(ax, x0, y, x1 - x0, hh, "white", LINE)
        box(ax, x0, y, 0.12, hh, c, r=0.02)
        ax.text(x0 + 0.42, y + 0.36, f"{k}", fontsize=20, fontweight="bold", color=c, va="center", ha="center")
        ax.text(x0 + 0.75, y + 0.33, name, fontsize=13, fontweight="bold", color=INK, va="center")
        if who:
            ax.text(x0 + 0.75 + 0.19 * len(name) + 0.05, y + 0.34, who, fontsize=8.5, color=GREY, va="center")
        ax.text(x0 + 0.75, y + 0.68, ask, fontsize=9.5, color=INK, va="center")
        ax.text(x0 + 0.75, y + 0.95, f"결과: {out}", fontsize=8.5, color=GREY, va="center")
        # 오른쪽: 기준 범위와 개수
        ax.text(x1 - 0.2, y + 0.36, rng, fontsize=9.5, fontweight="bold", color=c, ha="right", va="center")
        ax.text(x1 - 0.2, y + 0.68, f"기준 {len(rows)}개", fontsize=9, color=INK, ha="right", va="center")
        y += hh + gap
    ax.text(x0, y + 0.1, "회의: 아침(화~토 9:52)·저녁(월~금 21:52), 센터 순서대로 발표. 한국 종목은 밸류·차트·수급만.",
            fontsize=8.5, color=GREY, va="top")
    pdf.savefig(fig)
    plt.close(fig)


def rows_pages(pdf, n0):
    """센터마다 기준표. 칸: 번호 · 이름 · 기준(계산) · 출처. 줄이 넘치면 다음 쪽."""
    cw = [0.95, 1.75, 2.65, 1.02]          # 합 = W − 2M = 6.37
    wrap = [9, 15, 26, 11]                 # 칸마다 한 줄 글자 수
    n = n0
    fig = ax = None
    y = None

    def new(title, sub):
        nonlocal fig, ax, y, n
        if fig is not None:
            pdf.savefig(fig)
            plt.close(fig)
        fig, ax = page()
        header(ax, title, sub, n)
        n += 1
        y = TOP + 0.95

    def head_row(c):
        nonlocal y
        box(ax, M, y, W - 2 * M, 0.34, c, r=0.03)
        x = M
        for t, w in zip(("번호", "이름", "기준 · 계산", "출처"), cw):
            ax.text(x + 0.1, y + 0.17, t, fontsize=8.5, fontweight="bold", color="white", va="center")
            x += w
        y += 0.34

    for k, name, who, ask, rng, out, rows in CENTERS:
        c = COL[k]
        if fig is None or y > H - BOT - 1.5:
            new("센터별 기준", "각 센터 코드에 적힌 기준을 그대로 옮겼습니다.")
        else:
            y += 0.35
        ax.text(M, y + 0.25, f"{k}  {name}", fontsize=12.5, fontweight="bold", color=c, va="baseline")
        ax.text(M + 0.2 + 0.2 * (len(name) + 2), y + 0.25, f"{ask} · {rng}", fontsize=8.5, color=GREY, va="baseline")
        y += 0.45
        head_row(c)
        for i, (no, nm, txt, src) in enumerate(rows):
            cells = [textwrap.wrap(clean(str(s)), w) or [""] for s, w in zip((no, nm, txt, src), wrap)]
            lines = max(len(x) for x in cells)
            rh = 0.17 * lines + 0.14
            if y + rh > H - BOT:
                new("센터별 기준 (이어서)", "")
                ax.text(M, y + 0.25, f"{k}  {name}", fontsize=12.5, fontweight="bold", color=c, va="baseline")
                y += 0.45
                head_row(c)
            if i % 2:
                ax.add_patch(plt.Rectangle((M, y), W - 2 * M, rh, fc=SOFT, ec="none"))
            x = M
            for j, (cl, w) in enumerate(zip(cells, cw)):
                ax.text(x + 0.1, y + 0.07, "\n".join(cl), fontsize=8.3, va="top", linespacing=1.35,
                        color=INK if j < 3 else GREY, fontweight="bold" if j == 0 else "normal")
                x += w
            ax.plot([M, W - M], [y + rh, y + rh], color=LINE, lw=0.4)
            y += rh
    pdf.savefig(fig)
    plt.close(fig)


def main(path="센터_구분도_기준.pdf"):
    with PdfPages(path) as pdf:
        diagram(pdf)
        rows_pages(pdf, 2)
    print("저장:", path)


if __name__ == "__main__":
    main(*sys.argv[1:2])
