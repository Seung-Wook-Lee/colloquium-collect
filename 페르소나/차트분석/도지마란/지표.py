"""도지마 란 BI 지표: 보조지표 85개의 구간 판정과 바닥 쪽 깊이 값.

- zones(d): 지표마다 교과서 구간 하나(예: RSI(14) 30 이하, MACD 0 아래, 선 아래)에 들어간 날 = True.
- vals(d)·deep(d): 지표마다 바닥 쪽으로 갈수록 커지는 연속 값 (교과서 뜻: 낮을수록 과매도, 0 아래 깊을수록 약세, 선 아래 멀수록 바닥).
- allv(d, 이름들): 위 둘에서 지표 이름마다 깊이 값 하나를 고름 (없으면 아래 보충).
d = DataFrame(o, h, l, c, v), 날짜 인덱스. TA-Lib과 pandas_ta_classic(공개 라이브러리)만 씀.
"""
import warnings

import numpy as np
import pandas as pd
import pandas_ta_classic as pt
import talib as ta

warnings.filterwarnings("ignore")


def zones(d):
    o,h,l,c,v=(d[k].values.astype(float) for k in 'ohlcv'); ix=d.index; C=d.c; H=d.h; L=d.l; V=d.v
    S=lambda a: a if isinstance(a,pd.Series) else pd.Series(np.asarray(a,float),index=ix)
    Z={}; ERR=[]
    def z(name,f):
        try: Z[name]=S(f()).fillna(False).astype(bool)
        except Exception as e: ERR.append((name,str(e)[:80]))
    bb=pt.bbands(C,20,2); macd,ms,mh=ta.MACD(c)
    ich=pt.ichimoku(H,L,C); ich=ich[0] if isinstance(ich,tuple) else ich
    z('RSI(14) 30 이하',lambda:S(ta.RSI(c,14))<=30)
    z('스토캐스틱 슬로 %K 20 이하',lambda:S(ta.STOCH(h,l,c,14,3,0,3,0)[0])<=20)
    z('스토캐스틱 패스트 %K 20 이하',lambda:S(ta.STOCHF(h,l,c,14,3,0)[0])<=20)
    z('StochRSI 20 이하',lambda:S(ta.STOCHRSI(c,14,14,3,0)[0])<=20)
    z('CCI(20) −100 이하',lambda:S(ta.CCI(h,l,c,20))<=-100)
    z('MFI(14) 20 이하',lambda:S(ta.MFI(h,l,c,v,14))<=20)
    z('Ultimate Oscillator 30 이하',lambda:S(ta.ULTOSC(h,l,c))<=30)
    z('CMO(14) −50 이하',lambda:S(ta.CMO(c,14))<=-50)
    z('ConnorsRSI 계열 RSI(3) 10 이하',lambda:pt.rsi(C,3)<=10)
    z('KDJ J 0 이하',lambda:pt.kdj(H,L,C).iloc[:,2]<=0)
    z('SMI −0.4 이하',lambda:pt.smi(C).iloc[:,0]<=-0.4)
    z('Fisher Transform −1.5 이하',lambda:pt.fisher(H,L).iloc[:,0]<=-1.5)
    z('Schaff Trend Cycle 25 이하',lambda:pt.stc(C).iloc[:,0]<=25)
    z('Laguerre RSI 0.2 이하',lambda:pt.lrsi(C)<=0.2)
    z('RSX 30 이하',lambda:pt.rsx(C)<=30)
    z('PSL 25 이하',lambda:pt.psl(C)<=25)
    z('CTI −0.5 이하',lambda:pt.cti(C)<=-0.5)
    z('TSI −25 이하',lambda:pt.tsi(C).iloc[:,0]<=-25)
    z('QQE 평활 RSI 30 이하',lambda:pt.qqe(C).iloc[:,1]<=30)
    z('MACD 0 아래',lambda:S(macd)<0)
    z('MACD 히스토그램 0 아래',lambda:S(mh)<0)
    z('ROC(12) 0 아래',lambda:S(ta.ROC(c,12))<0)
    z('Momentum(10) 0 아래',lambda:S(ta.MOM(c,10))<0)
    z('TRIX 0 아래',lambda:S(ta.TRIX(c,15))<0)
    z('KST 0 아래',lambda:pt.kst(C).iloc[:,0]<0)
    z('Coppock 0 아래',lambda:pt.coppock(C)<0)
    z('Awesome Oscillator 0 아래',lambda:pt.ao(H,L)<0)
    z('DPO 0 아래',lambda:pt.dpo(C,centered=False)<0)
    z('BOP(14일 평균) 0 아래',lambda:S(ta.BOP(o,h,l,c)).rolling(14).mean()<0)
    z('PMO 0 아래',lambda:((C.pct_change()*100).ewm(alpha=2/35,adjust=False).mean()*10).ewm(alpha=2/20,adjust=False).mean()<0)
    z('TTM Squeeze 모멘텀 0 아래',lambda:pt.squeeze(H,L,C).iloc[:,0]<0)
    z('RVGI 0 아래',lambda:pt.rvgi(S(o),H,L,C).iloc[:,0]<0)
    z('Inertia 50 아래',lambda:pt.inertia(C,H,L)<50)
    z('Elder-Ray Bear Power 0 아래',lambda:(L-pt.ema(C,13))<0)
    z('Bias(26) −10% 이하',lambda:pt.bias(C,26)<=-0.10)
    z('ADX DI− > DI+',lambda:S(ta.MINUS_DI(h,l,c,14))>S(ta.PLUS_DI(h,l,c,14)))
    z('Aroon Down > Up',lambda:S(ta.AROON(h,l,25)[0])>S(ta.AROON(h,l,25)[1]))
    z('Vortex VI− > VI+',lambda:pt.vortex(H,L,C).iloc[:,1]>pt.vortex(H,L,C).iloc[:,0])
    z('파라볼릭 SAR 가격 위(매도 쪽)',lambda:S(ta.SAR(h,l))>C)
    z('Supertrend 매도 쪽',lambda:pt.supertrend(H,L,C).iloc[:,1]<0)
    z('일목 전환선 < 기준선',lambda:ich.iloc[:,2]<ich.iloc[:,3])
    z('일목 구름 아래',lambda:C<np.minimum(ich.iloc[:,0],ich.iloc[:,1]))
    z('Qstick 0 아래',lambda:pt.qstick(S(o),C)<0)
    z('Gann HiLo 매도 쪽',lambda:C<pt.hilo(H,L,C).iloc[:,0])
    z('볼린저 하단 아래',lambda:C<bb.iloc[:,0])
    z('켈트너 하단 아래',lambda:C<pt.kc(H,L,C).iloc[:,0])
    z('돈치안 채널 하단 터치',lambda:L<=pt.donchian(H,L).iloc[:,0].shift())
    z('Acceleration Bands 하단 아래',lambda:C<pt.accbands(H,L,C).iloc[:,0])
    z('이동평균 엔벨로프(20, 5%) 하단 아래',lambda:C<C.rolling(20).mean()*0.95)
    z('ATR 밴드 하단 아래',lambda:C<pt.sma(C,20)-2*pt.atr(H,L,C,14))
    z('선형회귀 채널 하단 아래',lambda:C<pt.linreg(C,100)-2*C.rolling(100).std())
    for nm,f in [('SMA',pt.sma),('EMA',pt.ema),('WMA',pt.wma),('DEMA',pt.dema),('TEMA',pt.tema),('HMA',pt.hma),('KAMA',pt.kama),('T3',pt.t3),('ZLMA',pt.zlma),('ALMA',pt.alma),('TRIMA',pt.trima),('VIDYA',pt.vidya),('McGinley',pt.mcgd)]:
        z(f'{nm}(20) 아래',lambda f=f:C<f(C,20))
    z('SMA(50) 아래',lambda:C<pt.sma(C,50))
    z('SMA(200) 아래',lambda:C<pt.sma(C,200))
    z('SMA 50 < 200',lambda:pt.sma(C,50)<pt.sma(C,200))
    z('선형회귀 기울기 0 아래',lambda:S(ta.LINEARREG_SLOPE(c,20))<0)
    z('Time Series Forecast 아래',lambda:C<S(ta.TSF(c,14)))
    z('MESA MAMA < FAMA',lambda:S(ta.MAMA(c)[0])<S(ta.MAMA(c)[1]))
    z('Hilbert 추세선 아래',lambda:C<S(ta.HT_TRENDLINE(c)))
    z('CMF(20) 0 아래',lambda:pt.cmf(H,L,C,V,length=20)<0)
    z('Chaikin Oscillator 0 아래',lambda:S(ta.ADOSC(h,l,c,v))<0)
    z('OBV 20일 평균 아래',lambda:S(ta.OBV(c,v))<S(ta.OBV(c,v)).rolling(20).mean())
    z('A/D Line 20일 평균 아래',lambda:S(ta.AD(h,l,c,v))<S(ta.AD(h,l,c,v)).rolling(20).mean())
    z('Force Index(13) 0 아래',lambda:pt.efi(C,V,13)<0)
    z('Ease of Movement 0 아래',lambda:pt.eom(H,L,C,V)<0)
    z('NVI 255일 EMA 아래',lambda:pt.nvi(C,V)<pt.ema(pt.nvi(C,V),255))
    z('PVI 255일 EMA 아래',lambda:pt.pvi(C,V)<pt.ema(pt.pvi(C,V),255))
    z('Klinger 시그널 아래',lambda:pt.kvo(H,L,C,V).iloc[:,0]<pt.kvo(H,L,C,V).iloc[:,1])
    z('PVO 0 위(거래량 급증)',lambda:pt.pvo(V).iloc[:,0]>0)
    z('PVT 20일 평균 아래',lambda:pt.pvt(C,V)<pt.pvt(C,V).rolling(20).mean())
    def wad():
        pc=C.shift(); trh=np.maximum(H,pc); trl=np.minimum(L,pc)
        return S(np.where(C>pc,C-trl,np.where(C<pc,C-trh,0))).cumsum()
    z('Williams A/D 20일 평균 아래',lambda:wad()<wad().rolling(20).mean())
    z('VWMA(20) 아래',lambda:C<pt.vwma(C,V,20))
    def td():
        cnt=np.zeros(len(c))
        for i in range(4,len(c)): cnt[i]=cnt[i-1]+1 if c[i]<c[i-4] else 0
        return cnt>=9
    z('TD 셋업 매수 카운트 9 이상',td)
    return Z,ERR


def vals(d):
    o,h,l,c,v=(d[k].values.astype(float) for k in 'ohlcv'); ix=d.index; C=d.c; H=d.h; L=d.l; V=d.v
    S=lambda a: a if isinstance(a,pd.Series) else pd.Series(np.asarray(a,float),index=ix)
    Z=lambda a,n=60: (S(a)-S(a).rolling(n).mean())/S(a).rolling(n).std()
    G={}; ERR=[]
    def g(name,f):
        try: G[name]=S(f()).astype(float)
        except Exception as e: ERR.append((name,str(e)[:80]))
    bb=pt.bbands(C,20,2)
    g('RSI(14)',lambda:-S(ta.RSI(c,14)))
    g('스토캐스틱 슬로 %K',lambda:-S(ta.STOCH(h,l,c,14,3,0,3,0)[0]))
    g('스토캐스틱 패스트 %K',lambda:-S(ta.STOCHF(h,l,c,14,3,0)[0]))
    g('StochRSI',lambda:-S(ta.STOCHRSI(c,14,14,3,0)[0]))
    g('CCI(20)',lambda:-S(ta.CCI(h,l,c,20)))
    g('MFI(14)',lambda:-S(ta.MFI(h,l,c,v,14)))
    g('Ultimate Oscillator',lambda:-S(ta.ULTOSC(h,l,c)))
    g('CMO(14)',lambda:-S(ta.CMO(c,14)))
    g('볼린저 %B',lambda:-(C-bb.iloc[:,0])/(bb.iloc[:,2]-bb.iloc[:,0]))
    g('ConnorsRSI 계열 RSI(3)',lambda:-pt.rsi(C,3))
    g('KDJ J',lambda:-pt.kdj(H,L,C).iloc[:,2])
    g('SMI',lambda:-pt.smi(C).iloc[:,0])
    g('Fisher Transform',lambda:-pt.fisher(H,L).iloc[:,0])
    g('Schaff Trend Cycle',lambda:-pt.stc(C).iloc[:,0])
    g('Laguerre RSI',lambda:-pt.lrsi(C))
    g('RSX',lambda:-pt.rsx(C))
    g('PSL',lambda:-pt.psl(C))
    g('CTI',lambda:-pt.cti(C))
    g('MACD',lambda:-S(ta.MACD(c)[0])/C)
    g('MACD 히스토그램',lambda:-S(ta.MACD(c)[2])/C)
    g('PPO',lambda:-pt.ppo(C).iloc[:,0])
    g('ROC(12)',lambda:-S(ta.ROC(c,12)))
    g('Momentum(10)',lambda:-S(ta.MOM(c,10))/C)
    g('TRIX',lambda:-S(ta.TRIX(c,15)))
    g('TSI',lambda:-pt.tsi(C).iloc[:,0])
    g('KST',lambda:-pt.kst(C).iloc[:,0])
    g('Coppock',lambda:-pt.coppock(C))
    g('Awesome Oscillator',lambda:-pt.ao(H,L)/C)
    g('DPO',lambda:-pt.dpo(C,centered=False)/C)
    g('BOP(14일 평균)',lambda:-S(ta.BOP(o,h,l,c)).rolling(14).mean())
    g('PMO',lambda:-((C.pct_change()*100).ewm(alpha=2/35,adjust=False).mean()*10).ewm(alpha=2/20,adjust=False).mean())
    g('TTM Squeeze 모멘텀',lambda:-pt.squeeze(H,L,C).iloc[:,0]/C)
    g('RVGI',lambda:-pt.rvgi(O:=S(o),H,L,C).iloc[:,0] if False else -pt.rvgi(S(o),H,L,C).iloc[:,0])
    g('Inertia',lambda:-pt.inertia(C,H,L))
    g('QQE',lambda:-pt.qqe(C).iloc[:,1])
    g('Elder-Ray Bear Power',lambda:-(L-pt.ema(C,13))/C)
    g('Bias(26)',lambda:-pt.bias(C,26))
    g('ADX DI−−DI+',lambda:S(ta.MINUS_DI(h,l,c,14))-S(ta.PLUS_DI(h,l,c,14)))
    g('Aroon Down−Up',lambda:S(ta.AROON(h,l,25)[0])-S(ta.AROON(h,l,25)[1]))
    g('Vortex VI−−VI+',lambda:pt.vortex(H,L,C).iloc[:,1]-pt.vortex(H,L,C).iloc[:,0])
    g('파라볼릭 SAR 거리',lambda:(S(ta.SAR(h,l))-C)/C)
    g('Supertrend 거리',lambda:(pt.supertrend(H,L,C).iloc[:,0]-C)/C)
    g('일목 기준선 거리',lambda:(pt.ichimoku(H,L,C)[0].iloc[:,3] if isinstance(pt.ichimoku(H,L,C),tuple) else pt.ichimoku(H,L,C).iloc[:,3]).sub(C).div(C))
    g('Qstick',lambda:-pt.qstick(S(o),C)/C)
    g('Gann HiLo 거리',lambda:(pt.hilo(H,L,C).iloc[:,0]-C)/C)
    g('볼린저 하단 거리',lambda:(bb.iloc[:,0]-C)/C)
    g('켈트너 하단 거리',lambda:(pt.kc(H,L,C).iloc[:,0]-C)/C)
    g('돈치안 하단 거리',lambda:-(C/pt.donchian(H,L).iloc[:,0]-1))
    g('Acceleration Bands 하단 거리',lambda:(pt.accbands(H,L,C).iloc[:,0]-C)/C)
    g('엔벨로프(20,5%) 하단 거리',lambda:(C.rolling(20).mean()*0.95-C)/C)
    g('ATR 밴드 하단 거리',lambda:(pt.sma(C,20)-2*pt.atr(H,L,C,14)-C)/C)
    g('선형회귀 채널 하단 거리',lambda:(pt.linreg(C,100)-2*C.rolling(100).std()-C)/C)
    for nm,f in [('SMA',pt.sma),('EMA',pt.ema),('WMA',pt.wma),('DEMA',pt.dema),('TEMA',pt.tema),('HMA',pt.hma),('KAMA',pt.kama),('T3',pt.t3),('ZLMA',pt.zlma),('ALMA',pt.alma),('TRIMA',pt.trima),('VIDYA',pt.vidya),('McGinley',pt.mcgd)]:
        g(f'{nm}(20) 아래 거리',lambda f=f:-(C/f(C,20)-1))
    g('SMA(50) 아래 거리',lambda:-(C/pt.sma(C,50)-1))
    g('SMA(200) 아래 거리',lambda:-(C/pt.sma(C,200)-1))
    g('SMA 50/200 간격',lambda:-(pt.sma(C,50)/pt.sma(C,200)-1))
    g('EMA 12/26 간격',lambda:-(pt.ema(C,12)/pt.ema(C,26)-1))
    g('선형회귀 기울기',lambda:-S(ta.LINEARREG_SLOPE(c,20))/C)
    g('Time Series Forecast 아래 거리',lambda:-(C/S(ta.TSF(c,14))-1))
    g('MESA MAMA/FAMA 간격',lambda:-(S(ta.MAMA(c)[0])/S(ta.MAMA(c)[1])-1))
    g('Hilbert 추세선 아래 거리',lambda:-(C/S(ta.HT_TRENDLINE(c))-1))
    g('CMF(20)',lambda:-pt.cmf(H,L,C,V,length=20))
    g('Chaikin Oscillator',lambda:-Z(ta.ADOSC(h,l,c,v)))
    g('OBV(60일 표준화)',lambda:-Z(ta.OBV(c,v)))
    g('A/D Line(60일 표준화)',lambda:-Z(ta.AD(h,l,c,v)))
    g('Force Index(13)',lambda:-Z(pt.efi(C,V,13)))
    g('Ease of Movement',lambda:-Z(pt.eom(H,L,C,V)))
    g('NVI/255일 EMA',lambda:-(pt.nvi(C,V)/pt.ema(pt.nvi(C,V),255)-1))
    g('PVI/255일 EMA',lambda:-(pt.pvi(C,V)/pt.ema(pt.pvi(C,V),255)-1))
    g('Klinger',lambda:-Z(pt.kvo(H,L,C,V).iloc[:,0]))
    g('PVO',lambda:-pt.pvo(V).iloc[:,0])
    g('PVT(60일 표준화)',lambda:-Z(pt.pvt(C,V)))
    def wad():
        pc=C.shift(); trh=np.maximum(H,pc); trl=np.minimum(L,pc)
        return (np.where(C>pc,C-trl,np.where(C<pc,C-trh,0))).cumsum()
    g('Williams A/D(60일 표준화)',lambda:-Z(wad()))
    g('VWMA(20) 아래 거리',lambda:-(C/pt.vwma(C,V,20)-1))
    def td():
        cnt=np.zeros(len(c))
        for i in range(4,len(c)): cnt[i]=cnt[i-1]+1 if c[i]<c[i-4] else 0
        return cnt
    g('TD 셋업 매수 카운트',td)
    return G,ERR


def deep(d):
    o,h,l,c,v=(d[k].values.astype(float) for k in 'ohlcv'); ix=d.index; C=d.c; H=d.h; L=d.l; V=d.v
    S=lambda a: a if isinstance(a,pd.Series) else pd.Series(np.asarray(a,float),index=ix)
    sd=lambda x: S(x).diff().rolling(60).std()
    below=lambda line: (S(line)-C)/C
    bb=pt.bbands(C,20,2); macd,ms,mh=ta.MACD(c)
    ich=pt.ichimoku(H,L,C); ich=ich[0] if isinstance(ich,tuple) else ich
    kv=pt.kvo(H,L,C,V); obv=S(ta.OBV(c,v)); ad=S(ta.AD(h,l,c,v))
    pc=C.shift(); wad=S(np.where(C>pc,C-np.minimum(L,pc),np.where(C<pc,C-np.maximum(H,pc),0))).cumsum()
    st=pt.supertrend(H,L,C).iloc[:,0]
    D={'MACD 0 아래':(-S(macd)/C,0),'Momentum(10) 0 아래':(-S(ta.MOM(c,10))/C,0),'TRIX 0 아래':(-S(ta.TRIX(c,15)),0),
       'Coppock 0 아래':(-pt.coppock(C),0),'Elder-Ray Bear Power 0 아래':(-(L-pt.ema(C,13))/C,0),
       'ADX DI− > DI+':(S(ta.MINUS_DI(h,l,c,14))-S(ta.PLUS_DI(h,l,c,14)),0),'Aroon Down > Up':(S(ta.AROON(h,l,25)[0])-S(ta.AROON(h,l,25)[1]),0),
       'Vortex VI− > VI+':(pt.vortex(H,L,C).iloc[:,1]-pt.vortex(H,L,C).iloc[:,0],0),'Supertrend 매도 쪽':(below(st),0),
       '일목 전환선 < 기준선':((ich.iloc[:,3]-ich.iloc[:,2])/C,0),'일목 구름 아래':(below(np.minimum(ich.iloc[:,0],ich.iloc[:,1])),0),
       'SMA(20) 아래':(below(pt.sma(C,20)),0),'SMA(50) 아래':(below(pt.sma(C,50)),0),'SMA(200) 아래':(below(pt.sma(C,200)),0),
       'CMF(20) 0 아래':(-pt.cmf(H,L,C,V,length=20),0),'Chaikin Oscillator 0 아래':(-S(ta.ADOSC(h,l,c,v))/sd(ad),0),
       'A/D Line 20일 평균 아래':((ad.rolling(20).mean()-ad)/sd(ad),0),'Ease of Movement 0 아래':(-pt.eom(H,L,C,V)/pt.eom(H,L,C,V).rolling(60).std(),0),
       'OBV 20일 평균 아래':((obv.rolling(20).mean()-obv)/sd(obv),0),'ROC(12) 0 아래':(-S(ta.ROC(c,12)),0),
       'Force Index(13) 0 아래':(-pt.efi(C,V,13)/pt.efi(C,V,13).rolling(60).std(),0),'MACD 히스토그램 0 아래':(-S(mh)/C,0),
       'WMA(20) 아래':(below(pt.wma(C,20)),0),'파라볼릭 SAR 가격 위(매도 쪽)':(below(ta.SAR(h,l)),0),
       'CCI(20) −100 이하':(-S(ta.CCI(h,l,c,20)),100),'스토캐스틱 슬로 %K 20 이하':(-S(ta.STOCH(h,l,c,14,3,0,3,0)[0]),-20),
       '켈트너 하단 아래':(below(pt.kc(H,L,C).iloc[:,0]),0),'ATR 밴드 하단 아래':(below(pt.sma(C,20)-2*pt.atr(H,L,C,14)),0),
       'TSI −25 이하':(-pt.tsi(C).iloc[:,0],25),'Klinger 시그널 아래':((kv.iloc[:,1]-kv.iloc[:,0])/kv.iloc[:,0].rolling(60).std(),0),
       '이동평균 엔벨로프(20, 5%) 하단 아래':(below(C.rolling(20).mean()*0.95),0),'스토캐스틱 패스트 %K 20 이하':(-S(ta.STOCHF(h,l,c,14,3,0)[0]),-20),
       '돈치안 채널 하단 터치':((pt.donchian(H,L).iloc[:,0].shift()-L)/C,0),'DPO 0 아래':(-pt.dpo(C,centered=False)/C,0),
       'Inertia 50 아래':(50-pt.inertia(C,H,L),0),'KAMA(20) 아래':(below(pt.kama(C,20)),0),'VIDYA(20) 아래':(below(pt.vidya(C,20)),0),
       'PVI 255일 EMA 아래':((pt.ema(pt.pvi(C,V),255)-pt.pvi(C,V))/pt.pvi(C,V),0),'Williams A/D 20일 평균 아래':((wad.rolling(20).mean()-wad)/sd(wad),0),
       'Qstick 0 아래':(-pt.qstick(S(o),C)/C,0),'CTI −0.5 이하':(-pt.cti(C),0.5),'DEMA(20) 아래':(below(pt.dema(C,20)),0),
       'HMA(20) 아래':(below(pt.hma(C,20)),0),'Time Series Forecast 아래':(below(ta.TSF(c,14)),0),'RVGI 0 아래':(-pt.rvgi(S(o),H,L,C).iloc[:,0],0),
       'BOP(14일 평균) 0 아래':(-S(ta.BOP(o,h,l,c)).rolling(14).mean(),0),'TEMA(20) 아래':(below(pt.tema(C,20)),0),
       'Fisher Transform −1.5 이하':(-pt.fisher(H,L).iloc[:,0],1.5),'Laguerre RSI 0.2 이하':(-pt.lrsi(C),-0.2),'KDJ J 0 이하':(-pt.kdj(H,L,C).iloc[:,2],0)}
    return {k:(S(a).astype(float),b) for k,(a,b) in D.items()}


def allv(d,Znames):
    """지표마다 바닥 쪽으로 클수록 큰 값. deep → val(이름 앞부분) → 아래 보충."""
    G={k:v[0] for k,v in deep(d).items()};V=vals(d)[0];C=d.c;H=d.h;L=d.l;Vo=d.v;ix=d.index
    S=lambda a: a if isinstance(a,pd.Series) else pd.Series(np.asarray(a,float),index=ix)
    below=lambda line:(S(line)-C)/C
    c=C.values.astype(float);h=H.values.astype(float);l=L.values.astype(float);v=Vo.values.astype(float)
    def g(f):
        try: return f()
        except Exception: return None
    X={'Gann HiLo 매도 쪽':lambda:below(pt.hilo(H,L,C).iloc[:,0]),'볼린저 하단 아래':lambda:below(ta.BBANDS(c,20,2,2)[2]),
       'Acceleration Bands 하단 아래':lambda:below(pt.accbands(H,L,C).iloc[:,0]),'선형회귀 채널 하단 아래':lambda:below(S(ta.LINEARREG(c,20))-2*S(ta.STDDEV(c,20))),
       'EMA(20) 아래':lambda:below(ta.EMA(c,20)),'T3(20) 아래':lambda:below(ta.T3(c,20)),'ZLMA(20) 아래':lambda:below(pt.zlma(C,20)),
       'ALMA(20) 아래':lambda:below(pt.alma(C,20)),'TRIMA(20) 아래':lambda:below(ta.TRIMA(c,20)),'McGinley(20) 아래':lambda:below(pt.mcgd(C,20)),
       'SMA 50 < 200':lambda:(S(ta.SMA(c,200))-S(ta.SMA(c,50)))/C,'MESA MAMA < FAMA':lambda:(S(ta.MAMA(c)[1])-S(ta.MAMA(c)[0]))/C,
       'Hilbert 추세선 아래':lambda:below(ta.HT_TRENDLINE(c)),'NVI 255일 EMA 아래':lambda:(pt.ema(pt.nvi(C,Vo),255)-pt.nvi(C,Vo))/pt.nvi(C,Vo),
       'PVT 20일 평균 아래':lambda:(pt.pvt(C,Vo).rolling(20).mean()-pt.pvt(C,Vo))/pt.pvt(C,Vo).diff().rolling(60).std(),'VWMA(20) 아래':lambda:below(pt.vwma(C,Vo,20))}
    out={}
    for k in Znames:
        if k in G: out[k]=G[k];continue
        m=[x for x in V if k.startswith(x)]
        if m: out[k]=S(V[max(m,key=len)]).astype(float);continue
        if k in X:
            r=g(X[k])
            if r is not None: out[k]=S(r).astype(float)
    return out
