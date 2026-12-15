// Chart Center 종목 그래프 50개 (대표님 12/14). ui.js가 Chart Center를 열 때 window.ccDraw(root, D)를 부름.
// 그래프: TradingView Lightweight Charts v4.2.3 (Apache-2.0, ui/lightweight-charts.js)
window.ccDraw=function(root,D){
const g=root.querySelector('.grid');
const esc=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function fmt(x,k){return x==null?'—':(k==='kr'?Math.round(x).toLocaleString():x.toFixed(2))}
function card(s){
  const el=document.createElement('div');el.className='card';
  el.innerHTML=`<div class="hd"><b><span class="no">${s.no}</span>${s.k==='us'?s.t:s.n}</b><span class="rng"><button data-m="3">3개월</button><button data-m="12" class="on">1년</button><button data-m="36">3년</button></span></div>
  <div class="body"><div class="charts"><div class="ch"></div><div class="sub">RSI(14)</div><div class="ch2 rsi"></div><div class="sub">MACD(12·26·9)</div><div class="ch2 mac"></div></div>
  <div class="brief"></div></div><div class="tip"></div>`;
  el._s=s;return el;
}
function ema(a,n){const k=2/(n+1);let p=null;return a.map(x=>p=(p==null?x:x*k+p*(1-k)))}
function calc(s){const c=s.d.map(r=>r[4]);let up=0,dn=0;const rsi=c.map((x,i)=>{if(!i)return null;const d=x-c[i-1];up=(up*13+Math.max(d,0))/14;dn=(dn*13+Math.max(-d,0))/14;return i<14?null:100-100/(1+up/(dn||1e-9))});
 const e12=ema(c,12),e26=ema(c,26),m=c.map((_,i)=>e12[i]-e26[i]),sg=ema(m,9);return {rsi,m,sg}}
const OPT=h=>({autoSize:true,layout:{background:{color:'#fff'},textColor:'#475569',fontSize:11,attributionLogo:false},grid:{vertLines:{color:'#f1f5f9'},horzLines:{color:'#f1f5f9'}},
  rightPriceScale:{borderColor:'#e2e8f0',minimumWidth:84},timeScale:{borderColor:'#e2e8f0',visible:h},crosshair:{mode:0},handleScroll:false,handleScale:false});
function weekly(d){const w=[];let key=null;d.forEach(r=>{const t=new Date(r[0]),m=new Date(t-((t.getUTCDay()+6)%7)*864e5).toISOString().slice(0,10);if(m!==key){w.push([m,r[4]]);key=m}else w[w.length-1][1]=r[4]});
 const c=w.map(x=>x[1]),e12=ema(c,12),e26=ema(c,26);return w.map((x,i)=>[x[0],e12[i]-e26[i]])}
function brief(s,K){
  const d=s.d,n=d.length-1,c=d[n][4],f=x=>fmt(x,s.k),pct=(a,b)=>((a/b-1)*100);
  const rows=[];const add=(col,txt,k,hl)=>rows.push(`<div class="row${hl?' hl':''}"><span class="dot ${col}"></span><div>${txt}${k?`<div class="k">${k}</div>`:''}</div></div>`);
  // 1 RSI: 30 이하, 70 이상일 때만
  const q=K.rsi[n];if(q!=null&&(q<=30||q>=70))add(q<=30?'g':'r',`RSI ${q.toFixed(1)}: ${q<=30?'30 이하':'70 이상'}`,'Wilder, 1978');
  // 2 MACD 주봉 기울기
  const W=weekly(d),L=W.length-1,sl=i=>W[i][1]-W[i-1][1];
  if(L>=27){const up=sl(L)>0;let j=L;while(j>27&&(sl(j-1)>0)===up)j--;const turn=j===L;
    add(up?'g':'r',`MACD 주봉 기울기: ${up?'양(+)':'음(−)'}${turn?` — 이번 주 ${up?'상승':'하락'} 전환`:''}`,turn?`${W[L][0]} 주`:`${L-j+1}주째 · ${W[j][0]} 주부터`,turn)}
  // 3 52주 최고가·최저가 대비
  const y=d.slice(Math.max(0,n-251)),hi=Math.max(...y.map(x=>x[2])),lo=Math.min(...y.map(x=>x[3]));
  add('n',`52주 최고가 대비 ${pct(c,hi).toFixed(1)}%`,`최고가 ${f(hi)}`);
  add('n',`52주 최저가 대비 +${pct(c,lo).toFixed(1)}%`,`최저가 ${f(lo)}`);
  return `<h5>${d[n][0]} 브리핑</h5>${rows.join('')}${s.memo&&s.memo.length?`<div class="own memo">${s.memo.map(esc).join("<br>")}</div>`:'<div class="own">이 종목에 맞는 지표: 찾는 중</div>'}`;
}
function draw(el){
  if(el._done)return;el._done=1;if(!el._s.d.length){el.querySelector('.body').innerHTML='<p style="color:#94a3b8">결측: 드라이브에 이 종목 가격 자료가 없습니다.</p>';return}const s=el._s,K=calc(s),tip=el.querySelector('.tip');el.querySelector('.brief').innerHTML=brief(s,K);
  const c=LightweightCharts.createChart(el.querySelector('.ch'),OPT(false));
  const cs=c.addCandlestickSeries({priceFormat:{type:'price',precision:s.k==='kr'?0:2,minMove:s.k==='kr'?1:0.01},upColor:'#e0313b',downColor:'#1f5fd6',borderVisible:false,wickUpColor:'#e0313b',wickDownColor:'#1f5fd6'});
  cs.setData(s.d.map(r=>({time:r[0],open:r[1],high:r[2],low:r[3],close:r[4]})));
  [[6,'#0b5a35'],[7,'#dc2626'],[8,'#f59e0b']].forEach(([i,col])=>{const l=c.addLineSeries({color:col,lineWidth:1.5,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});l.setData(s.d.filter(r=>r[i]!=null).map(r=>({time:r[0],value:r[i]})))});
  const v=c.addHistogramSeries({priceFormat:{type:'volume'},priceScaleId:'v',lastValueVisible:false,priceLineVisible:false});
  c.priceScale('v').applyOptions({scaleMargins:{top:.82,bottom:0}});
  v.setData(s.d.map(r=>({time:r[0],value:r[5],color:r[4]>=r[1]?'rgba(224,49,59,.35)':'rgba(31,95,214,.35)'})));
  const r2=LightweightCharts.createChart(el.querySelector('.rsi'),OPT(false));
  const rd=s.d.map((r,i)=>K.rsi[i]==null?{time:r[0]}:{time:r[0],value:+K.rsi[i].toFixed(1)}),T='rgba(0,0,0,0)';
  [[70,'rgba(11,90,53,.55)',T],[30,T,'rgba(219,39,119,.50)']].forEach(([b,tf,bf])=>{const z=r2.addBaselineSeries({baseValue:{type:'price',price:b},topLineColor:T,bottomLineColor:T,topFillColor1:tf,topFillColor2:tf,bottomFillColor1:bf,bottomFillColor2:bf,lineWidth:1,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});z.setData(rd);z.applyOptions({autoscaleInfoProvider:()=>({priceRange:{minValue:0,maxValue:100}})})});
  const rl=r2.addLineSeries({color:'#0b5a4a',lineWidth:1.5,priceLineVisible:false,lastValueVisible:true});
  rl.setData(rd);
  rl.applyOptions({autoscaleInfoProvider:()=>({priceRange:{minValue:0,maxValue:100}})});
  [70,30].forEach(y=>rl.createPriceLine({price:y,color:'#111827',lineWidth:1,lineStyle:0,axisLabelVisible:false}));
  const m2=LightweightCharts.createChart(el.querySelector('.mac'),OPT(true));
  const sym=f=>{const r=f();if(!r||!r.priceRange)return r;const a=Math.max(Math.abs(r.priceRange.minValue),Math.abs(r.priceRange.maxValue));return {priceRange:{minValue:-a,maxValue:a}}};
  const hs=m2.addHistogramSeries({priceScaleId:'h',priceLineVisible:false,lastValueVisible:false});
  m2.priceScale('h').applyOptions({visible:false,scaleMargins:{top:0.04,bottom:0.04}});
  hs.applyOptions({autoscaleInfoProvider:sym});hs.setData(s.d.map((r,i)=>({time:r[0],value:K.m[i]-K.sg[i],color:K.m[i]-K.sg[i]>=0?'#0b5a4a':'#ef4444'})));
  const ml=m2.addLineSeries({color:'#0b5a4a',lineWidth:1,priceLineVisible:false,lastValueVisible:false});ml.applyOptions({autoscaleInfoProvider:sym});ml.setData(s.d.map((r,i)=>({time:r[0],value:K.m[i]})));
  const sl=m2.addLineSeries({color:'#ef4444',lineWidth:1,priceLineVisible:false,lastValueVisible:false});sl.applyOptions({autoscaleInfoProvider:sym});sl.setData(s.d.map((r,i)=>({time:r[0],value:K.sg[i]})));
  const all=[c,r2,m2];
  all.forEach(a=>a.timeScale().subscribeVisibleLogicalRangeChange(rg=>{if(!rg)return;all.forEach(b=>{if(b!==a)b.timeScale().setVisibleLogicalRange(rg)})}));
  const idx={};s.d.forEach((r,i)=>idx[r[0]]=i);
  const key=t=>typeof t==='string'?t:`${t.year}-${String(t.month).padStart(2,'0')}-${String(t.day).padStart(2,'0')}`;
  all.forEach(a=>a.subscribeCrosshairMove(p=>{
    if(!p.time||!p.point){tip.style.display='none';return}const i=idx[key(p.time)],r=s.d[i];if(r==null)return;
    tip.innerHTML=`<b>${r[0]}</b><br>시가 ${fmt(r[1],s.k)}<br>고가 ${fmt(r[2],s.k)}<br>저가 ${fmt(r[3],s.k)}<br><b>종가 ${fmt(r[4],s.k)}</b><br>거래량 ${r[5].toLocaleString()}<br><span style="color:#4ade80">20일선 ${fmt(r[6],s.k)}</span><br><span style="color:#f87171">60일선 ${fmt(r[7],s.k)}</span><br><span style="color:#fbbf24">150일선 ${fmt(r[8],s.k)}</span><br>RSI ${K.rsi[i]==null?'—':K.rsi[i].toFixed(1)}<br>MACD ${K.m[i].toFixed(s.k==='kr'?0:2)}<br>신호선 ${K.sg[i].toFixed(s.k==='kr'?0:2)}`;
    const box=a.chartElement().getBoundingClientRect(),cb=el.getBoundingClientRect();let x=box.left-cb.left+p.point.x+14,y=box.top-cb.top+p.point.y+10;
    tip.style.display='block';if(x+tip.offsetWidth>el.clientWidth-8)x-=tip.offsetWidth+28;tip.style.left=x+'px';tip.style.top=Math.max(4,y-tip.offsetHeight/2)+'px';
    all.forEach(b=>{if(b!==a)b.setCrosshairPosition(NaN,p.time,(b===c?cs:b===r2?rl:ml))})}));
  const setR=m=>{const end=s.d[s.d.length-1][0];const d=new Date(end);d.setMonth(d.getMonth()-m);c.timeScale().setVisibleRange({from:d.toISOString().slice(0,10),to:end})};
  setR(12);
  el.querySelectorAll('.rng button').forEach(b=>b.onclick=()=>{el.querySelectorAll('.rng button').forEach(x=>x.classList.remove('on'));b.classList.add('on');setR(+b.dataset.m)});
}
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){draw(e.target);io.unobserve(e.target)}}),{rootMargin:'300px'});
function show(f){g.innerHTML='';D.filter(s=>f==='etf'?s.e:(!s.e&&s.k===f)).forEach(s=>{const el=card(s);g.appendChild(el);io.observe(el)})}
root.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{root.querySelectorAll('.tabs button').forEach(x=>x.classList.remove('on'));b.classList.add('on');show(b.dataset.f)});
show('us');

};

// Flow Center 그래프 (12/14 대표님): 커서를 대면 해당 일자 값. kind 'band' = 선 + 기준선(위·아래 넘으면 칠함), 'regime' = 지수 선 + 국면 배경
window.lwDraw=function(el){
  const sc=el.querySelector('script');if(!sc)return;const S=JSON.parse(sc.textContent),box=el.querySelector('.lwc'),tip=el.querySelector('.tip');
  const c=LightweightCharts.createChart(box,{autoSize:true,layout:{background:{color:'#fff'},textColor:'#475569',fontSize:11,attributionLogo:false},
    grid:{vertLines:{color:'#f1f5f9'},horzLines:{color:'#f1f5f9'}},rightPriceScale:{borderColor:'#e2e8f0'},timeScale:{borderColor:'#e2e8f0'},crosshair:{mode:0},handleScroll:false,handleScale:false});
  const T='rgba(0,0,0,0)',pf={type:'price',precision:S.dec,minMove:Math.pow(10,-S.dec)},d=S.d.map(r=>({time:r[0],value:r[1]}));
  let main;
  if(S.kind==='regime'){
    // 국면 배경: 하루 막대를 촘촘히 세우면 줄무늬가 되어 촌스러움 → 이어진 면 두 장(초록·분홍), 더 짙게 (대표님 12/15 22:35)
    [[1,'rgba(11,90,53,.6)'],[0,'rgba(219,39,119,.6)']].forEach(([k,col])=>{
      const a=c.addAreaSeries({priceScaleId:'bg',autoscaleInfoProvider:()=>({priceRange:{minValue:0,maxValue:1}}),lineType:1,lineWidth:1,lineColor:T,topColor:col,bottomColor:col,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});
      a.setData(S.d.map(r=>({time:r[0],value:r[2]===k?1:0})));});   // 계단선: 1 = 그 국면(위까지 칠함), 0 = 아님(칠하지 않음)
    c.priceScale('bg').applyOptions({visible:false,scaleMargins:{top:0,bottom:0}});
  }
  (S.band||[]).forEach(([b,col,above])=>{const z=c.addBaselineSeries({baseValue:{type:'price',price:b},topLineColor:T,bottomLineColor:T,lineWidth:1,
    topFillColor1:above?col:T,topFillColor2:above?col:T,bottomFillColor1:above?T:col,bottomFillColor2:above?T:col,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});z.setData(d)});
  main=c.addLineSeries({color:'#1f2937',lineWidth:1.6,priceFormat:pf,priceLineVisible:false,lastValueVisible:true});main.setData(d);
  (S.ref||[]).forEach(y=>main.createPriceLine({price:y,color:'#111827',lineWidth:1,lineStyle:0,axisLabelVisible:false}));
  const idx={};S.d.forEach((r,i)=>idx[r[0]]=i);
  const key=t=>typeof t==='string'?t:`${t.year}-${String(t.month).padStart(2,'0')}-${String(t.day).padStart(2,'0')}`;
  c.subscribeCrosshairMove(p=>{if(!p.time||!p.point){tip.style.display='none';return}const r=S.d[idx[key(p.time)]];if(!r)return;
    tip.innerHTML=`<b>${r[0]}</b><br>${S.name} ${r[1].toFixed(S.dec)}${S.unit}`+(S.kind==='regime'?`<br>${r[2]===1?'수익이 높았던 국면':r[2]===0?'수익이 낮았던 국면':'—'}`:'');
    let x=p.point.x+14;tip.style.display='block';if(x+tip.offsetWidth>box.clientWidth-8)x-=tip.offsetWidth+28;tip.style.left=x+'px';tip.style.top=(box.offsetTop+8)+'px'});
  const end=new Date(S.d[S.d.length-1][0]);end.setFullYear(end.getFullYear()-S.years);c.timeScale().setVisibleRange({from:end.toISOString().slice(0,10),to:S.d[S.d.length-1][0]});
};
