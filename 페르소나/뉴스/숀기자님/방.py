"""숀 기자님 방 — 첫 화면 숀 기자님 명함을 누르면 열리는 화면. 지금은 해야 할 일만 적어 둠 (대표님 12/28 01:09·01:10).
바깥 요청 없음. 일을 더하거나 뺄 때는 아래 줄만 고침. 기사를 모으기 시작하면 그 줄의 '지금'을 바꿈.
모은 값은 드라이브 1_data/숀_수집.parquet(날짜·기업·값·출처, 클로드가 기사를 읽어 적음) → 그 기업 줄의 '지금'에 가장 최근 값과 날짜 (대표님 12/28 13:52).
나오는 것: {"key": "8", "section"}"""
import base64
import os

import pandas as pd

import page as P

# (기업, 모을 기사, 얼마나 자주, 지금)
NEWS = (("오라클", "5년 CDS(부도 보험료) 기사", "매일", "시작 전"),
        ("일라이릴리", "주간 처방 수 기사", "매주", "시작 전"),
        ("브로드컴", "빅테크와의 협업(ASIC 계약) 보도", "-", "시작 전"),
        ("메타", "Muse 새 기능·제휴 보도", "매주", "시작 전"),
        ("테슬라", "FSD 승인 나라·다른 회사 채택 보도", "매주", "시작 전"),
        ("마이크론", "HBM 시장 몫·계약 보도", "매주", "시작 전"),
        ("TSMC", "대만 해협 긴장·수출 규제 보도", "매주", "시작 전"),
        ("팔란티어", "큰 계약·정부 예산 보도", "매주", "시작 전"))
# (할 일, 설명, 지금)
LATER = (("오늘의 기사", "시장에 영향을 줄 기사 2개를 골라 설명", "맨 마지막에 시작"),)

CSS = """
.sean{--c:#0e7490;max-width:860px;font-size:.84rem;line-height:1.8;color:#1c1917}
.sean .hd{display:flex;align-items:center;gap:16px;margin:0 0 22px}.sean .hd img{width:64px;height:64px;border-radius:50%;object-fit:cover;box-shadow:0 0 0 2px #fff,0 0 0 3.5px #22d3ee}
.sean .hd b{display:block;font-weight:500;font-size:1rem}.sean .hd span{color:#64748b;font-size:.76rem}
.sean h4{font-size:.9rem!important;font-weight:500;margin:26px 0 8px!important}
.sean .row{display:grid;grid-template-columns:24px 96px minmax(0,1fr) 72px 104px;gap:0 14px;padding:9px 16px;border-bottom:1px solid #f1ede4;align-items:baseline}
.sean .box{background:#fff;border:1px solid #e7e1d4;border-radius:12px;overflow:hidden}.sean .row:last-child{border-bottom:0}
.sean .th{color:#64748b;font-size:.72rem}.sean .no,.sean .f,.sean .st{color:#64748b;font-size:.76rem}.sean .row b{font-weight:500}
@media(max-width:760px){.sean .row{grid-template-columns:20px minmax(0,1fr) auto;padding:10px 12px}.sean .th{display:none}.sean .row b{grid-column:2}.sean .f{grid-column:3;grid-row:1}.sean .d{grid-column:2/4}.sean .st{grid-column:2/4}}
"""


def rows(items, head):
    """표 한 덩이: 번호 · 기업(할 일) · 내용 · 얼마나 자주 · 지금"""
    line = lambda n, a, d, f, s, c="": (f"<div class='row{c}'><span class='no'>{n}</span><b>{P.esc(a)}</b><span class='d'>{P.esc(d)}</span>"   # noqa: E731
                                        f"<span class='f'>{P.esc(f)}</span><span class='st'>{P.esc(s)}</span></div>")
    return "<div class='box'>" + line("", *head, c=" th") + "".join(line(i, *x) for i, x in enumerate(items, 1)) + "</div>"


def latest(copy="사본"):
    """숀_수집.parquet에서 기업마다 가장 최근 값 → {기업: "380 · 12월 18일"}. 파일이 없으면 빈 것"""
    p = os.path.join(copy, "숀_수집.parquet")
    if not os.path.exists(p):
        return {}
    d = pd.read_parquet(p)
    d = d[d["날짜"].astype(str).str.fullmatch(r"\d{4}-\d\d-\d\d")].sort_values("날짜")
    return {k: f"{g['값'].iloc[-1]:g} · {int(g['날짜'].iloc[-1][5:7])}월 {int(g['날짜'].iloc[-1][8:])}일" for k, g in d.groupby("기업")}


def run(ctx):
    got = latest()
    news = [(a, b, c, got.get(a, s)) for a, b, c, s in NEWS]
    f = os.path.join(P.HERE, "그림", "인물", "son.jpg")
    pic = f"<img alt='' src='data:image/jpeg;base64,{base64.b64encode(open(f, 'rb').read()).decode()}'>" if os.path.exists(f) else ""
    body = (f"<style>{CSS}</style><div class='sean'><div class='hd'>{pic}<div><b>숀 기자님</b><span>국제관계·뉴스</span></div></div>"
            f"<h4>1. 기업마다 모을 기사</h4>{rows(news, ('기업', '모을 기사', '얼마나 자주', '지금'))}"
            f"<h4>2. 그다음 할 일</h4>{rows([(a, d, '매일', s) for a, d, s in LATER], ('할 일', '내용', '얼마나 자주', '지금'))}</div>")
    return {"key": "8", "section": P.section(8, "Reporter Sean", body, sub="해야 할 일 · 2026년 12월 28일 적음")}
