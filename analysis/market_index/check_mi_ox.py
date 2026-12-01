"""바닥 앞뒤 5영업일 MI 켜짐 표 PDF (미국 2025-04-08·2026-03-30, 한국 2025-04-09·2026-02-02). 실행: python analysis/market_index/check_mi_ox.py 출력.pdf"""
import sys;sys.path[:0]=['analysis','analysis/market_index','analysis/report']
import pandas as pd, a4, vote as V
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import drive as DR
m,P,Vol=DR.wide('가격10년_시장지표'),DR.wide('가격10년_종가'),DR.wide('가격10년_거래량')
E=DR.long('가격10년_ETF좌수일별',dtype={'코드':str}); F=DR.long('가격10년_국내수급',dtype={'코드':str,'날짜':str})
U=V.table(m,P,Vol,E); K=V.table_kr(m,P,F,Vol)
NAME={no:nm for no,nm,_ in V.RULES}
RULE={no:t for no,_,t in V.RULES}
B=[]
RED,GREY,INK,SOFT="#e0313b","#9ca3af","#111827","#f3f4f6"
def page(pdf,T,title,sub,a,b,bot):
    global B; B=[pd.Timestamp(x) for x in bot]
    i=T.index.searchsorted(pd.Timestamp(bot[0])); T=T.iloc[max(0,i-5):i+6]
    cols=[c for c in T.columns if c.startswith('MI')]
    n=len(T); W,H=11.69,8.27
    fig=plt.figure(figsize=(W,H)); ax=fig.add_axes((0,0,1,1)); ax.set_xlim(0,W); ax.set_ylim(H,0); ax.axis('off')
    M=0.7; ax.text(M,0.75,title,fontsize=16,fontweight='bold',color=INK); ax.text(M,1.05,sub,fontsize=9,color='#6b7280')
    x0=M+3.9; cw=(W-M-x0)/n; y=1.45; rh=0.29
    for j,d in enumerate(T.index):
        xc=x0+cw*(j+.5)
        if d in B: ax.add_patch(plt.Rectangle((x0+cw*j,y-0.05),cw,rh*(len(cols)+3)+0.1,fc="#fde8e8",ec='none'))
        ax.text(xc,y+0.12,f"{d:%m/%d}",ha='center',va='center',fontsize=8.5,color=RED if d in B else INK,fontweight='bold')
    ax.text(M,y+0.12,"번호 · 지표 · 기준",fontsize=8.5,color='#6b7280',va='center')
    y+=rh
    for i,c in enumerate(cols):
        if i%2: ax.add_patch(plt.Rectangle((M,y),W-2*M+0.0,rh,fc=SOFT,ec='none',zorder=0))
        ax.text(M,y+rh/2,c.replace('MI',''),fontsize=9,fontweight='bold',va='center',color=INK)
        nm=NAME.get(c,'');nm=nm if len(nm)<=20 else nm[:19]+'…'
        r=RULE.get(c,'');r=r if len(r)<=26 else r[:25]+'…'
        ax.text(M+0.35,y+rh/2-0.05,nm,fontsize=8.3,va='center',color=INK)
        ax.text(M+0.35,y+rh/2+0.09,r,fontsize=6.3,va='center',color='#6b7280')
        for j,d in enumerate(T.index):
            v=T[c].iloc[j]; xc=x0+cw*(j+.5)
            if pd.isna(v): ax.text(xc,y+rh/2,'·',ha='center',va='center',color=GREY,fontsize=10)
            elif v==1: ax.add_patch(plt.Circle((xc,y+rh/2),0.1,color=RED)); ax.text(xc,y+rh/2,'O',ha='center',va='center',color='white',fontsize=7,fontweight='bold')
            else: ax.text(xc,y+rh/2,'X',ha='center',va='center',color=GREY,fontsize=8)
        y+=rh
    ax.plot([M,W-M],[y+0.02,y+0.02],color=INK,lw=0.8)
    ax.text(M,y+rh/2+0.03,"켜진 수 / 자료 수",fontsize=9,fontweight='bold',va='center')
    for j,d in enumerate(T.index):
        on,tot=T['켜진 수'].iloc[j],T['자료 수'].iloc[j]
        ax.text(x0+cw*(j+.5),y+rh/2+0.03,f"{int(on)}/{int(tot)}",ha='center',va='center',fontsize=8.5,fontweight='bold',color=RED if d in B else INK)
    y+=rh+0.25
    ax.text(M,y,"빨강 O = 켜짐 · X = 꺼짐 · 점 = 자료 없음 · 분홍 칸 = 최저점 · 종가 기준 · 바닥 앞뒤 5영업일",fontsize=8,color='#6b7280')
    pdf.savefig(fig); plt.close(fig)
with PdfPages(sys.argv[1]) as pdf:
    page(pdf,U,"MI 켜짐 표 · 미국 · 2025년 4월 8일 바닥","S&P 500 최저 4/8 (직전 고점 대비 −18.9%) · 종가 기준",0,0,['2025-04-08'])
    page(pdf,U,"MI 켜짐 표 · 미국 · 2026년 3월 30일 바닥","S&P 500 최저 3/30 (−9.1%) · 종가 기준",0,0,['2026-03-30'])
    page(pdf,K,"MI 켜짐 표 · 한국 · 2025년 4월 9일 바닥","코스피 최저 4/9 (−20.7%) · 종가 기준",0,0,['2025-04-09'])
    page(pdf,K,"MI 켜짐 표 · 한국 · 2026년 2월 2일 바닥","코스피 최저 2/2 (−5.3%) · 종가 기준",0,0,['2026-02-02'])
print('ok')
