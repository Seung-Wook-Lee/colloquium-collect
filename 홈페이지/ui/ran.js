// Dojima Ran 화면 (대표님 12/14 19:17 '홈페이지에 따로 새 메뉴'). ui.js가 Dojima Ran을 열 때 window.ranDraw(root, J)를 부름.
// 자료: 페르소나/차트분석/도지마란/ran.py가 만든 J = {reps:[종목 50], rrg:{미국:{}, 한국:{}}}
// 판정·사실 문장은 코드가 계산한 숫자만 넣는다. 의견은 의견/티커.md 가 있을 때만 '도지마 란의 의견'으로.
// 그래프: TradingView Lightweight Charts 4.2.3 + Plotly(첫 화면이 싣는 것). 색: 오름 빨강 #e0313b, 내림 파랑 #1f5fd6.
window.ranDraw = function (root, J) {
  const UP = '#e0313b', DN = '#1f5fd6', INK = '#111', GRID = 'rgba(128,128,128,.15)';
  const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const sg = (x, d = 1) => x == null ? '—' : (x > 0 ? '+' : '') + x.toFixed(d);
  const pc = (x, d = 1) => x == null ? '—' : sg(x, d) + '%';
  const nm = r => r.m === '미국' ? r.t : r.n;
  const fx = (r, x) => x == null ? '—' : (r.m === '한국' ? Math.round(x).toLocaleString() : (+x).toFixed(2));
  const list = root.querySelector('.rlist'), box = root.querySelector('.rbody');
  const STG = {1: '1단계', 2: '2단계', 3: '3단계', 4: '4단계'};
  const groups = [['미국 기업', r => r.m === '미국' && !r.e], ['미국 ETF', r => r.m === '미국' && r.e], ['한국 기업', r => r.m === '한국' && !r.e], ['한국 ETF', r => r.m === '한국' && r.e]];
  // 목록: 시장 탭 한 줄 + 그 시장 기업 이름 한 줄 (대표님 12/15 04:23 "네 칸 목록이 안 예쁨")
  list.innerHTML = `<div class="rtabs">${groups.map(([g], i) => `<a data-g="${i}">${g}</a>`).join('')}</div><div class="rchips"></div>`;
  const chips = list.querySelector('.rchips');
  const tab = gi => { list.querySelectorAll('.rtabs a').forEach(a => a.classList.toggle('on', +a.dataset.g === gi));
    chips.innerHTML = J.reps.filter(groups[gi][1]).map(r => `<button data-t="${esc(r.t)}" class="${r.none ? 'x' : ''}">${esc(nm(r))}</button>`).join('');
    const cur = box.dataset.t; chips.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.t === cur)); };
  list.addEventListener('click', e => { const a = e.target.closest('.rtabs a'); if (a) return tab(+a.dataset.g);
    const b = e.target.closest('button[data-t]'); if (b && !b.classList.contains('x')) show(b.dataset.t); });

  const LW = window.LightweightCharts;
  const base = (el, h, extra) => LW.createChart(el, Object.assign({height: h, width: el.clientWidth, layout: {background: {color: 'transparent'}, textColor: '#333', fontFamily: 'Noto Sans KR, sans-serif', attributionLogo: false},
    grid: {vertLines: {color: GRID}, horzLines: {color: GRID}}, rightPriceScale: {borderVisible: false, minimumWidth: 70}, timeScale: {borderVisible: false}, crosshair: {mode: 0}, handleScroll: false, handleScale: false}, extra || {}));
  const pts = (t, a) => t.map((x, i) => a[i] == null ? null : {time: x, value: a[i]}).filter(Boolean);
  const ohlc = o => o.t.map((x, i) => ({time: x, open: o.o[i], high: o.h[i], low: o.l[i], close: o.c[i]})).filter(x => x.close != null);
  const cs = {upColor: UP, downColor: DN, borderUpColor: UP, borderDownColor: DN, wickUpColor: UP, wickDownColor: DN};
  const sync = (a, b) => a.timeScale().subscribeVisibleLogicalRangeChange(r => r && b.timeScale().setVisibleLogicalRange(r));
  const PL = (el, tr, ly) => window.Plotly && Plotly.newPlot(el, tr, Object.assign({margin: {l: 52, r: 16, t: 10, b: 44}, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
    font: {family: 'Noto Sans KR, sans-serif', color: '#333', size: 12}, showlegend: false, xaxis: {fixedrange: true, gridcolor: GRID, zeroline: false}, yaxis: {fixedrange: true, gridcolor: GRID, zeroline: false}}, ly), {displayModeBar: false, responsive: true});
  let charts = [], ro = null;

  function facts(r) {
    const F = r.F, c = r.close, out = {};
    const lt = r.verdict[0][1];
    out.head = `월봉 ${lt} 추세 · 주봉 ${F.stage ? STG[F.stage] : '—'}${F.stage == 2 ? '(상승)' : F.stage == 4 ? '(하락)' : F.stage == 1 ? '(바닥 다지기)' : F.stage == 3 ? '(천장 다지기)' : ''} · 주봉 MACD ${F.wturn ? '이번 주 ' + (F.wslope === '양' ? '상승' : '하락') + ' 전환' : (F.wslope === '양' ? '상승 ' : '하락 ') + F.wrun + '주째'}`;
    out.m = `월봉 종가 ${fx(r, c)}는 20개월선 ${fx(r, F.m20)} ${c > F.m20 ? '위' : '아래'}에 있습니다. 20개월선은 지난달 ${fx(r, F.m20p)}에서 ${fx(r, F.m20)}로 ${F.m20 > F.m20p ? '올랐' : '내렸'}습니다. 5·10·20개월선은 ${fx(r, F.m5)} · ${fx(r, F.m10)} · ${fx(r, F.m20)}이고, 월봉 RSI(14)는 ${F.mrsi ?? '—'}입니다.`;
    out.w = `주봉은 Weinstein ${F.stage ? STG[F.stage] : '—'}입니다. 30주선(${fx(r, F.w30)})은 5주 동안 ${pc(F.w30sl)} 움직였고, 종가는 그 ${F.w30side}에서 ${F.w30run}주째입니다. 30주선과의 거리는 8주 전 ${pc(F.pw30_8)}에서 지금 ${pc(F.pw30)}입니다. `
      + `주봉 MACD 기울기는 ${F.wslope}(${F.wslope === '양' ? '+' : '−'})이며 ${F.wturn ? '이번 주에 바뀌었습니다' : F.wrun + '주째 이어지고 있습니다'}. 히스토그램은 ${sg(F.whist[0], 2)}에서 ${sg(F.whist[1], 2)}입니다. `
      + `${r.ixn} 대비 Mansfield 상대 강도는 ${sg(F.mrs)}(13주 전 ${sg(F.mrs13)})이며, 0 위는 지수보다 강하다는 뜻입니다.`;
    const cl = F.cloud, inC = cl[0] != null && c >= cl[0] && c <= cl[1];
    out.d = `일봉 RSI(14)는 ${F.rsi}, MACD는 ${sg(F.macd, 2)}(히스토그램 ${sg(F.mh, 2)})입니다${F.mcross ? '. MACD가 당일 시그널선을 위로 교차했습니다' : ''}. `
      + `ADX는 ${F.adx}로 ${F.adx < 20 ? '방향성 추세가 없는 상태입니다(Wilder: 20 미만)' : (F.pdi > F.mdi ? '상승' : '하락') + ' 방향 추세가 있습니다(+DI ' + F.pdi + ' · −DI ' + F.mdi + ')'}. `
      + `볼린저 밴드는 ${fx(r, F.bbl)}~${fx(r, F.bbu)}, 일목 구름은 ${fx(r, cl[0])}~${fx(r, cl[1])}이며 종가는 구름 ${c > cl[1] ? '위' : inC ? '안' : '아래'}에 있습니다. `
      + `하루 평균 변동폭(ATR)은 가격의 ${F.atr}%로, 1년 전 ${F.atr1y}%${F.atr > F.atr1y ? '보다 커졌습니다' : '보다 작아졌습니다'}.`;
    out.v = `최근 50거래일 동안 오른 날 거래량은 내린 날의 ${F.udv ?? '—'}배입니다. 당일 거래량은 지난 20일 평균의 ${F.vx ?? '—'}배입니다. `
      + (F.poc ? `1년 동안 거래가 가장 많이 쌓인 가격(POC)은 ${fx(r, F.poc)}이며 종가는 그 ${c > F.poc ? '위' : '아래'}에 있습니다. ` : '')
      + `52주 최고 ${fx(r, F.hi52)}(${F.hi52d}) 대비 ${pc((c / F.hi52 - 1) * 100)}, 52주 최저 ${fx(r, F.lo52)}(${F.lo52d}) 대비 ${pc((c / F.lo52 - 1) * 100)}입니다.`;
    return out;
  }

  // ---- 요약 (대표님 12/15 04:12~04:17: 그래프와 해석, 숫자 나열 금지, 주제마다 줄바꿈, 지표 이름 색 꼬리표)
  function summ(r) {
    const S = r.S; if (!S) return '<p class="rmsg">자료가 짧아 요약을 만들지 않았습니다.</p>';
    const P = S.p, blk = (i, extra) => P[i] ? `<div class="sp"><h5>${P[i][0]}</h5><p>${P[i][1]}</p>${extra || ''}</div>` : '';
    return blk(0) + blk(1, '<div class="rc"><div class="sW" style="height:560px"></div><div class="cn">주봉 · 일목균형표(전환선 9 · 기준선 26 · 선행스팬 52, 구름은 26주 앞까지) · 30주선 · 점선 = 지지·저항선 / MACD(12·26·9) / RSI(14)·시그널(6), 30·70 기준선</div></div>')
      + blk(2, '<div class="rc"><div class="sC" style="height:260px"></div><div class="cn">최근 6개월, 6개월 전 = 100</div></div>')
      + blk(3, '<div class="rc"><div class="sM" style="height:330px"></div><div class="cn">월봉 3년 · 5개월선(주황) · 20개월선(녹색) · 60개월선(빨강)</div></div>')
      + blk(4)
      + `<div class="sp"><h5>보조지표</h5><div class="g2e">${S.ind.map((x, i) => `<div class="mi"><p><span class="tg ${x[1]}">${i + 1}) ${x[0]}</span><br>${x[2]}</p><div class="sI${i}" style="height:150px"></div></div>`).join('')}</div></div>`
      + blk(5) + '<div class="sig">— 堂島 蘭 Dojima Ran</div>';
  }
  function summDraw(r, q) {
    const S = r.S; if (!S || !window.Plotly) return; const g = S.g, w = g.w, CF = {displayModeBar: false, responsive: true};
    const ax = {gridcolor: 'rgba(0,0,0,.06)', zeroline: false, tickfont: {size: 10}, fixedrange: true};
    const cand = (o, xa, ya) => ({type: 'candlestick', x: o.t, open: o.o, high: o.h, low: o.l, close: o.c, xaxis: xa, yaxis: ya, increasing: {line: {color: UP, width: 1}, fillcolor: UP}, decreasing: {line: {color: DN, width: 1}, fillcolor: DN}, showlegend: false, hoverinfo: 'skip'});
    const L = (x, y, c, n, wd, xa, ya, dash) => ({type: 'scatter', mode: 'lines', x, y, name: n, line: {color: c, width: wd || 1.2, dash}, xaxis: xa || 'x', yaxis: ya || 'y', connectgaps: false});
    // 구름: A·B 사이를 위아래가 바뀔 때마다 나눠 칠함
    const cl = []; let seg = null;
    w.ta.forEach((t, i) => { const a = w.A[i], b = w.B[i]; if (a == null || b == null) { seg = null; return; } const k = a >= b;
      if (!seg || seg.k !== k) { seg = {k, t: [], a: [], b: []}; cl.push(seg); } seg.t.push(t); seg.a.push(a); seg.b.push(b); });
    const tr = []; cl.forEach(z => { tr.push(L(z.t, z.a, 'rgba(0,0,0,0)', '', 0)); tr.push(Object.assign(L(z.t, z.b, 'rgba(0,0,0,0)', '', 0), {fill: 'tonexty', fillcolor: z.k ? 'rgba(80,200,220,.28)' : 'rgba(240,150,150,.28)', hoverinfo: 'skip', showlegend: false})); });
    tr.forEach(x => { x.showlegend = false; x.hoverinfo = 'skip'; });
    tr.push(cand(w, 'x', 'y'), L(w.t, w.cv, '#0b5a4a', '전환선', 1.3), L(w.t, w.bs, '#e0313b', '기준선', 1.3), L(w.t, w.lag, '#8b5cf6', '후행스팬', 1), L(w.t, w.w30, '#111', '30주선', 2));
    tr.push(Object.assign({type: 'bar', x: w.t, y: w.hs, xaxis: 'x', yaxis: 'y2', marker: {color: w.hs.map(v => v >= 0 ? '#0b5a4a' : '#e0313b')}, showlegend: false, hoverinfo: 'skip'}), L(w.t, w.m, '#0b5a4a', 'MACD', 1.2, 'x', 'y2'), L(w.t, w.s, '#e0313b', 'Signal', 1.2, 'x', 'y2'));
    tr.push(L(w.t, w.r, '#0b5a4a', 'RSI', 1.2, 'x', 'y3'), L(w.t, w.rs, '#e0313b', 'RSI Signal', 1, 'x', 'y3'));
    const x0 = w.t[0], x1 = w.ta[w.ta.length - 1], hl = (y, ya, c, d) => ({type: 'line', xref: 'x', yref: ya, x0, x1, y0: y, y1: y, line: {color: c, width: 1, dash: d}});
    const sh = [hl(30, 'y3', '#999'), hl(70, 'y3', '#999'), hl(0, 'y2', '#bbb')]; if (w.lv) sh.push(hl(w.lv, 'y', '#111', 'dash'));
    Plotly.newPlot(q('.sW'), tr, {margin: {l: 8, r: 56, t: 24, b: 24}, paper_bgcolor: '#fff', plot_bgcolor: '#fff', hovermode: false, shapes: sh,
      legend: {orientation: 'h', x: 0, y: 1.06, font: {size: 10}}, font: {family: 'Pretendard, Noto Sans KR, sans-serif', size: 11},
      xaxis: Object.assign({}, ax, {range: [x0, x1], rangeslider: {visible: false}, anchor: 'y3'}), yaxis: Object.assign({}, ax, {domain: [.42, 1], side: 'right'}),
      yaxis2: Object.assign({}, ax, {domain: [.22, .39], side: 'right'}), yaxis3: Object.assign({}, ax, {domain: [0, .19], side: 'right', range: [0, 100]})}, CF);
    const C = ['#111', '#e0313b', '#1f5fd6', '#9ca3af'];
    Plotly.newPlot(q('.sC'), g.c.s.map((z, i) => L(z[0], z[1], C[i % 4], g.c.n[i], i ? 1.4 : 2.4)), {margin: {l: 8, r: 40, t: 24, b: 24}, paper_bgcolor: '#fff', plot_bgcolor: '#fff', hovermode: 'x unified',
      legend: {orientation: 'h', x: 0, y: 1.12, font: {size: 10}}, font: {family: 'Pretendard, Noto Sans KR, sans-serif', size: 11}, xaxis: Object.assign({}, ax), yaxis: Object.assign({}, ax, {side: 'right'})}, CF);
    const m = g.m;
    Plotly.newPlot(q('.sM'), [cand(m, 'x', 'y'), L(m.t, m.m5, '#f07f1a', '5개월선', 1.6), L(m.t, m.m20, '#0b5a35', '20개월선', 1.6), L(m.t, m.m60, '#e0313b', '60개월선', 1.6)],
      {margin: {l: 8, r: 56, t: 24, b: 24}, paper_bgcolor: '#fff', plot_bgcolor: '#fff', hovermode: false, legend: {orientation: 'h', x: 0, y: 1.1, font: {size: 10}}, font: {family: 'Pretendard, Noto Sans KR, sans-serif', size: 11},
       xaxis: Object.assign({}, ax, {rangeslider: {visible: false}}), yaxis: Object.assign({}, ax, {side: 'right'})}, CF);
    const I = g.i, mini = (k, tr, ly) => Plotly.newPlot(q('.sI' + k), tr, Object.assign({margin: {l: 6, r: 40, t: 6, b: 20}, paper_bgcolor: '#fff', plot_bgcolor: '#fff', showlegend: false, hovermode: false,
      font: {size: 10}, xaxis: Object.assign({}, ax, {showgrid: false}), yaxis: Object.assign({}, ax, {side: 'right'})}, ly || {}), CF);
    const H = (y, c) => ({type: 'line', xref: 'paper', x0: 0, x1: 1, y0: y, y1: y, line: {color: c || '#aaa', width: .8, dash: 'dot'}});
    mini(0, [L(I.t, I.bu, '#e0313b', '상단', 1), L(I.t, I.bm, '#999', '중심', 1, 'x', 'y', 'dot'), L(I.t, I.bl, '#1f5fd6', '하단', 1), L(I.t, I.c, '#111', '종가', 1.5)]);
    mini(1, [L(I.t, I.k, '#0b5a4a', '%K', 1.3), L(I.t, I.d, '#e0313b', '%D', 1.1)], {yaxis: Object.assign({}, ax, {side: 'right', range: [0, 100]}), shapes: [H(20), H(80)]});
    mini(2, [L(I.t, I.pdi, '#e0313b', '+DI', 1.1), L(I.t, I.mdi, '#1f5fd6', '−DI', 1.1), L(I.t, I.adx, '#111', 'ADX', 1.6)], {shapes: [H(20)]});
    mini(3, [L(I.t, I.obv, '#0b5a4a', 'OBV', 1.4), L(I.t, I.obm, '#e0313b', '20일 평균', 1, 'x', 'y', 'dot')]);
  }
  function show(t, quiet) {
    box.dataset.t = t; const r0 = J.reps.find(x => x.t === t);
    if (r0) { const gi = groups.findIndex(([, f]) => f(r0)); if (!list.querySelector(`.rtabs a.on[data-g="${gi}"]`)) tab(gi); }
    list.querySelectorAll('.rchips button').forEach(b => b.classList.toggle('on', b.dataset.t === t));
    const r = J.reps.find(x => x.t === t);
    charts = []; if (ro) ro.disconnect();
    if (!r || r.none) { box.innerHTML = `<p class="rmsg">${esc(r ? nm(r) : t)}: 드라이브에 가격 자료가 없거나 30거래일이 안 되어 보고서를 만들지 않았습니다(결측).</p>`; return; }
    const head = `<div class="rhd"><div class="k">TECHNICAL RESEARCH · ${esc(r.n)} (${esc(r.t)}) · 자료 기준 ${esc(r.date)}</div>`;
    if (r.short) {
      box.innerHTML = head + `<h2>${esc(nm(r))} ${fx(r, r.close)}</h2></div><p class="rmsg">상장 뒤 자료가 ${r.short}거래일뿐이라 주봉·월봉 판정, 기록부, 닮은 장면은 계산하지 않았습니다. 일봉만 보여 드립니다.</p>`
        + `<div class="rc"><div class="cD" style="height:420px"></div></div>`;
      const el = box.querySelector('.cD'), c = base(el, 420); c.addCandlestickSeries(cs).setData(ohlc(r.daily)); c.timeScale().fitContent(); return;
    }
    const F = r.F, X = facts(r), c0 = r.close, cone = r.cone;
    const up6 = cone ? cone.rows.filter(x => x.r6 > 0).length : null;
    const on = r.rec.filter(x => x.on);
    box.innerHTML = `<div class="rhd2"><div><div class="rh1">${esc(nm(r))} 차트 분석 <span>:</span> ${esc(r.S ? r.S.head : '')}</div><span class="rt">${esc(r.n)} · ${esc(r.t)} · ${esc(r.m)}</span></div>
      <div class="rp"><b>${fx(r, c0)}</b> <span class="${r.chg >= 0 ? 'pos' : 'neg'}">${pc(r.chg, 2)}</span><span class="rd">자료 기준 ${esc(r.date)} 종가</span></div></div>
      <div class="rnav">${['Summary', 'Price Structure', 'Trend Stage', 'Relative Rotation', 'Momentum', 'Historical Analogs', 'Signal Record', 'Risk / Reward', 'Limits'].map((s, i) => `<a data-i="${i}">${s}</a>`).join('')}</div>
      <section class="sum"><h3>Summary</h3>${summ(r)}</section>
      <section><h3>Price Structure</h3><p class="sub">일봉 · 이동평균 20/60/150/200일 · 일목 선행스팬 · 가까운 가격대 · 가격대별 거래량(1년)</p>
        <div class="g2"><div class="rc"><div class="btns pb"></div><div class="cD" style="height:420px"></div><div class="cV" style="height:100px"></div>
          <div class="cn">빨강 양봉·파랑 음봉. 녹색 20일·빨강 60일·주황 150일·회색 200일선. 회색 점선 두 줄은 일목 선행스팬 A·B(구름 경계). 가로 점선은 위아래 가까운 가격대입니다.</div></div>
          <div class="rc"><div class="ct">Volume by Price · 최근 1년</div><div class="vp" style="height:520px"></div><div class="cn">${r.vp ? `거래가 가장 많이 쌓인 가격(POC) ${fx(r, r.vp.poc)}, 거래의 70%가 일어난 구간 ${fx(r, r.vp.val)}~${fx(r, r.vp.vah)}.` : '결측: 거래량 자료가 없습니다.'}</div></div></div></section>
      <section><h3>Trend Stage</h3><p class="sub">주봉 3년 · Weinstein 30주선 · 주봉 MACD · ${esc(r.ixn)} 대비 상대 강도 / 월봉 10년</p>
        <div class="g2e"><div class="rc"><div class="ct">Weekly · 30주선과 단계</div><div class="cW" style="height:280px"></div><div class="cWm" style="height:110px"></div><div class="cWr" style="height:100px"></div>
          <div class="cn">위: 주봉과 30주선(검정)·10주선(녹색). 가운데: MACD(청록)·시그널(빨강)·히스토그램. 아래: Mansfield 상대 강도(0 위 = 지수보다 강함).</div></div>
          <div class="rc"><div class="ct">Monthly · 5/10/20개월선 (로그 눈금)</div><div class="cM" style="height:518px"></div><div class="cn">녹색 5개월·빨강 10개월·주황 20개월선.</div></div></div></section>
      <section><h3>Relative Rotation</h3><p class="sub">${esc(r.m)} 유니버스 · ${esc(r.ixn)} 대비 · 최근 8주 궤적</p>
        <div class="g2e"><div class="rc"><div class="ct">${esc(r.ixn)} 대비</div><div class="rrg" style="height:430px"></div></div>${r.m === '미국' ? '<div class="rc"><div class="ct">S&amp;P500 대비</div><div class="rrg2" style="height:430px"></div></div>' : ''}</div><div class="g2"><div class="rc" style="display:none"><div class="cn">가로축: 상대 강도 수준(100 위 = 지수보다 강함). 세로축: 상대 강도의 가속(100 위 = 강해지는 중). 오른쪽 위 '선도', 왼쪽 위 '개선', 왼쪽 아래 '부진', 오른쪽 아래 '약화'. 빨간 선이 ${esc(nm(r))}, 회색 점은 같은 시장 다른 종목입니다.</div></div>
          <div><p>상대 회전 그래프(Relative Rotation Graph, Julius de Kempenaer)는 여러 종목이 지수 대비 어디에 있고 어느 쪽으로 움직이는지를 한 장에 보여 줍니다. 원 공식은 공개되지 않아 널리 쓰이는 공개 근사식으로 계산했습니다.</p><p class="rrgt"></p></div></div></section>
      <section><h3>Momentum</h3><p class="sub">일봉 RSI(14) · MACD(12, 26, 9)</p>
        <div class="rc"><div class="btns mb"></div><div class="cR" style="height:140px"></div><div class="cMa" style="height:150px"></div><div class="cn">RSI 30·70 기준선. MACD 청록·시그널 빨강, 히스토그램 0 위 청록·아래 빨강.</div></div></section>
      <section><h3>Historical Analogs</h3><p class="sub">50종목 10년에서 지금 주봉 상태와 가장 닮은 장면 ${cone ? cone.n : 0}개 · 그 뒤 26주</p>${cone ? `
        <div class="g2"><div class="rc"><div class="cone" style="height:400px"></div><div class="cn">기준일 = 100. 진한 띠 25~75%, 옅은 띠 10~90%, 검정 선 중앙값. 왼쪽 빨간 점선은 지금 ${esc(nm(r))}의 지난 26주.</div></div>
          <div class="rc"><div class="ct">장면의 연도</div><div class="yrs" style="height:180px"></div><div class="ct" style="margin-top:8px">6개월 뒤 결과 (작은 것부터)</div><div class="a6" style="height:180px"></div></div></div>
        <p class="ant"></p><div class="scroll"><table class="atab"></table></div>` : '<p class="rmsg">결측: 닮은 장면을 찾을 자료가 부족합니다.</p>'}</section>
      <section><h3>Signal Record</h3><p class="sub">${esc(nm(r))} 2016~ · 신호 뒤 1·3·6개월 절대 수익 · 같은 신호 20거래일 안 반복은 한 번으로 셈</p>
        <div class="g2e"><div class="rc"><div class="ct">매수 쪽 신호별 6개월 뒤 상승 비율과 평균 수익</div><div class="dots" style="height:400px"></div><div class="cn">점 크기 = 발생 횟수. 빨간 점 = 최근 5거래일 안에 켜진 신호. 8번 이상 난 신호만.</div></div>
          <div><div class="ct">이 종목에서 6개월 뒤 상승 비율이 가장 높았던 매수 신호 (8번 이상)</div><div class="scroll"><table class="btab"></table></div></div></div>
        <div class="ct" style="margin-top:14px">최근 5거래일 안에 켜진 신호 ${on.length}개 (지표 먼저, 캔들은 뒤)</div><div class="scroll"><table class="stab"></table></div></section>
      <section><h3>Risk / Reward</h3><p class="sub">종가 ${fx(r, c0)} 기준 · 위아래 가까운 가격대까지 거리</p>
        <div class="rc"><div class="rr" style="height:340px"></div><div class="cn">빨강 = 위쪽 가격대(저항), 파랑 = 아래쪽 가격대(지지). 스윙 고점·저점(앞뒤 10거래일), 이동평균, 피보나치(2년 저점→고점), POC, 메우지 않은 갭.</div></div>
        <p class="rrp"></p></section>
      <section><h3>Limits</h3><div class="lims"></div></section>`;

    // ---- 그리기
    const q = s => box.querySelector(s);
    summDraw(r, q);
    box.querySelectorAll('.rnav a').forEach(a => a.onclick = () => box.querySelectorAll('section')[+a.dataset.i].scrollIntoView({behavior: 'smooth', block: 'start'}));
    const d = r.daily, nd = r.m === '한국' ? 0 : 2, pf = {priceFormat: {type: 'price', precision: nd, minMove: nd ? 0.01 : 1}};
    const eD = q('.cD'), eV = q('.cV'), cD = base(eD, 420, {timeScale: {visible: false}}), cV = base(eV, 100);
    charts.push([cD, eD], [cV, eV]);
    const k = cD.addCandlestickSeries(Object.assign({}, cs, pf)); k.setData(ohlc(d));
    [['ma20', '#0b5a35'], ['ma60', '#dc2626'], ['ma150', '#f59e0b'], ['ma200', '#6b7280']].forEach(([n, c]) => cD.addLineSeries({color: c, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false}).setData(pts(d.t, d[n])));
    ['sa', 'sb'].forEach(n => cD.addLineSeries({color: '#9ca3af', lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false}).setData(pts(d.t, d[n])));
    [...r.levels.up.slice(0, 3), ...r.levels.dn.slice(0, 3)].forEach(([p, t]) => k.createPriceLine({price: p, color: '#111', lineWidth: 1, lineStyle: 3, axisLabelVisible: true, title: t}));
    cV.addHistogramSeries({priceFormat: {type: 'volume'}, priceLineVisible: false, lastValueVisible: false}).setData(d.t.map((x, i) => ({time: x, value: d.v[i] || 0, color: d.c[i] >= d.o[i] ? 'rgba(224,49,59,.6)' : 'rgba(31,95,214,.6)'})));
    sync(cD, cV);
    const setR = (cc, m) => { const to = d.t[d.t.length - 1], dt = new Date(to); dt.setMonth(dt.getMonth() - m); cc.forEach(c => c.timeScale().setVisibleRange({from: dt.toISOString().slice(0, 10), to})); };
    const mkB = (el, cc) => { el.innerHTML = [[3, '3개월'], [6, '6개월'], [12, '1년']].map(([m, t]) => `<button data-m="${m}" ${m == 6 ? 'class="on"' : ''}>${t}</button>`).join('');
      el.onclick = e => { const m = e.target.dataset.m; if (!m) return; el.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === e.target)); setR(cc, +m); }; setTimeout(() => setR(cc, 6), 0); };
    mkB(q('.pb'), [cD, cV]);
    const w = r.weekly, eW = q('.cW'), eWm = q('.cWm'), eWr = q('.cWr');
    const cW = base(eW, 280, {timeScale: {visible: false}}), cWm = base(eWm, 110, {timeScale: {visible: false}}), cWr = base(eWr, 100);
    charts.push([cW, eW], [cWm, eWm], [cWr, eWr]);
    cW.addCandlestickSeries(Object.assign({}, cs, pf)).setData(ohlc(w));
    cW.addLineSeries({color: '#111', lineWidth: 3, priceLineVisible: false, lastValueVisible: false}).setData(pts(w.t, w.w30));
    cW.addLineSeries({color: '#0b5a35', lineWidth: 1, priceLineVisible: false, lastValueVisible: false}).setData(pts(w.t, w.w10));
    cWm.addHistogramSeries({priceLineVisible: false, lastValueVisible: false}).setData(w.t.map((x, i) => w.m[i] == null || w.s[i] == null ? null : {time: x, value: +(w.m[i] - w.s[i]).toFixed(3), color: w.m[i] >= w.s[i] ? '#0b5a4a' : '#ef4444'}).filter(Boolean));
    cWm.addLineSeries({color: '#0b5a4a', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false}).setData(pts(w.t, w.m));
    cWm.addLineSeries({color: '#ef4444', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false}).setData(pts(w.t, w.s));
    cWr.addBaselineSeries({baseValue: {type: 'price', price: 0}, topLineColor: '#0b5a35', topFillColor1: 'rgba(22,163,74,.35)', topFillColor2: 'rgba(22,163,74,.05)', bottomLineColor: '#ec4899', bottomFillColor1: 'rgba(236,72,153,.05)', bottomFillColor2: 'rgba(236,72,153,.35)', priceLineVisible: false}).setData(pts(w.t, w.rs));
    sync(cW, cWm); sync(cW, cWr); [cW, cWm, cWr].forEach(c => c.timeScale().fitContent());
    const mo = r.monthly, eM = q('.cM'), cM = base(eM, 518, {rightPriceScale: {mode: 1, borderVisible: false, minimumWidth: 70}}); charts.push([cM, eM]);
    cM.addCandlestickSeries(Object.assign({}, cs, pf)).setData(ohlc(mo));
    [['m5', '#0b5a35'], ['m10', '#dc2626'], ['m20', '#f59e0b']].forEach(([n, c]) => cM.addLineSeries({color: c, lineWidth: 2, priceLineVisible: false, lastValueVisible: false}).setData(pts(mo.t, mo[n])));
    cM.timeScale().fitContent();
    const eR = q('.cR'), eMa = q('.cMa'), cR = base(eR, 140, {timeScale: {visible: false}}), cMa = base(eMa, 150); charts.push([cR, eR], [cMa, eMa]);
    const rS = cR.addLineSeries({color: '#0b5a4a', lineWidth: 2, priceLineVisible: false}); rS.setData(pts(d.t, d.rsi));
    rS.applyOptions({autoscaleInfoProvider: () => ({priceRange: {minValue: 0, maxValue: 100}})});
    [30, 70].forEach(p => rS.createPriceLine({price: p, color: '#111', lineWidth: 1, lineStyle: 0, axisLabelVisible: false}));
    cMa.addHistogramSeries({priceLineVisible: false, lastValueVisible: false}).setData(d.t.map((x, i) => d.mh[i] == null ? null : {time: x, value: d.mh[i], color: d.mh[i] >= 0 ? '#0b5a4a' : '#ef4444'}).filter(Boolean));
    cMa.addLineSeries({color: '#0b5a4a', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false}).setData(pts(d.t, d.m));
    cMa.addLineSeries({color: '#ef4444', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false}).setData(pts(d.t, d.ms));
    sync(cR, cMa); mkB(q('.mb'), [cR, cMa]);
    ro = new ResizeObserver(() => charts.forEach(([c, e]) => c.applyOptions({width: e.clientWidth}))); charts.forEach(([c, e]) => ro.observe(e));

    // 가격대별 거래량
    if (r.vp) { const vp = r.vp;
      PL(q('.vp'), [{type: 'bar', orientation: 'h', y: vp.p, x: vp.v, marker: {color: vp.p.map(p => p >= vp.val && p <= vp.vah ? '#111' : '#c4c4c4')}, hovertemplate: '%{y}: 최대 대비 %{x:.0f}<extra></extra>'}],
        {shapes: [{type: 'line', xref: 'paper', x0: 0, x1: 1, y0: c0, y1: c0, line: {color: UP, width: 2}}, {type: 'line', xref: 'paper', x0: 0, x1: 1, y0: vp.poc, y1: vp.poc, line: {color: '#111', width: 1, dash: 'dot'}}],
         annotations: [{xref: 'paper', x: 1, y: c0, text: '종가 ' + fx(r, c0), showarrow: false, xanchor: 'right', yanchor: 'bottom', font: {color: UP}}, {xref: 'paper', x: 1, y: vp.poc, text: 'POC ' + fx(r, vp.poc), showarrow: false, xanchor: 'right', yanchor: 'top'}],
         xaxis: {title: {text: '거래량 (가장 많은 가격 = 100)'}, fixedrange: true, gridcolor: GRID}}); }
    // 상대 회전 그래프
    const rrgDraw = (el, RG, out) => { if (!el) return; const me = RG[r.t];
    const rt = Object.entries(RG).filter(([t]) => t !== r.t).map(([t, p]) => ({x: [p.x[p.x.length - 1]], y: [p.y[p.y.length - 1]], mode: 'markers+text', text: [(J.reps.find(z => z.t === t) || {}).m === '한국' ? (J.reps.find(z => z.t === t) || {}).n : t], textposition: 'top center', textfont: {size: 10, color: '#999'}, marker: {size: 7, color: 'rgba(0,0,0,.25)'}, hovertemplate: t + '<br>강도 %{x:.1f} · 가속 %{y:.1f}<extra></extra>'}));
    if (me) rt.push({x: me.x, y: me.y, mode: 'lines+markers', line: {color: UP, width: 3}, marker: {size: me.x.map((_, i) => i == me.x.length - 1 ? 14 : 5), color: UP}, text: me.w, hovertemplate: nm(r) + ' %{text}<br>강도 %{x:.1f} · 가속 %{y:.1f}<extra></extra>'});
    const all = Object.values(RG).flatMap(p => p.x), ally = Object.values(RG).flatMap(p => p.y);
    const xr = [Math.min(80, ...all) - 3, Math.max(120, ...all) + 3], yr = [Math.min(85, ...ally) - 3, Math.max(115, ...ally) + 3];
    const Q = (x0, x1, y0, y1, c) => ({type: 'rect', x0, x1, y0, y1, fillcolor: c, line: {width: 0}, layer: 'below'});
    PL(el, rt, {shapes: [Q(100, xr[1], 100, yr[1], 'rgba(11,90,53,.10)'), Q(xr[0], 100, 100, yr[1], 'rgba(37,99,235,.08)'), Q(xr[0], 100, yr[0], 100, 'rgba(236,72,153,.10)'), Q(100, xr[1], yr[0], 100, 'rgba(245,158,11,.10)')],
      xaxis: {range: xr, title: {text: '상대 강도 (RS-Ratio)'}, fixedrange: true, gridcolor: GRID}, yaxis: {range: yr, title: {text: '가속 (RS-Momentum)'}, fixedrange: true, gridcolor: GRID},
      annotations: [['선도', xr[1] - 3, yr[1] - 2], ['개선', xr[0] + 3, yr[1] - 2], ['부진', xr[0] + 3, yr[0] + 2], ['약화', xr[1] - 3, yr[0] + 2]].map(([t, x, y]) => ({x, y, text: t, showarrow: false, font: {size: 13, color: '#888'}}))});
    if (me && out) { const qd = (x, y) => x >= 100 && y >= 100 ? '선도' : x >= 100 ? '약화' : y >= 100 ? '개선' : '부진';
      out.push(`${out.length ? 'S&P500' : r.ixn} 대비로는 <b>'${qd(me.x[me.x.length - 1], me.y[me.y.length - 1])}'</b> 구간에 있고, 8주 전에는 '${qd(me.x[0], me.y[0])}' 구간이었습니다.`); } };
    const rtx = []; rrgDraw(q('.rrg'), (J.rrg || {})[r.m] || {}, rtx); rrgDraw(q('.rrg2'), (J.rrg || {})[r.m + '|^GSPC'] || {}, rtx);
    q('.rrgt').innerHTML = rtx.join('<br>');
    // 닮은 장면
    if (cone) {
      const wk = [...Array(27).keys()], pw = [...Array(27).keys()].map(i => i - 26);
      PL(q('.cone'), [{x: wk, y: cone.p90, line: {width: 0}, hoverinfo: 'skip'}, {x: wk, y: cone.p10, fill: 'tonexty', fillcolor: 'rgba(17,17,17,.08)', line: {width: 0}, hoverinfo: 'skip'},
        {x: wk, y: cone.p75, line: {width: 0}, hoverinfo: 'skip'}, {x: wk, y: cone.p25, fill: 'tonexty', fillcolor: 'rgba(17,17,17,.18)', line: {width: 0}, hoverinfo: 'skip'},
        {x: wk, y: cone.p50, line: {color: '#111', width: 3}, hovertemplate: '%{x}주 뒤 중앙값 %{y:.1f}<extra></extra>'}, {x: pw.slice(27 - cone.cur.length), y: cone.cur, line: {color: UP, width: 2, dash: 'dot'}, hovertemplate: '%{x}주: %{y:.1f}<extra></extra>'}],
        {shapes: [{type: 'line', x0: 0, x1: 0, yref: 'paper', y0: 0, y1: 1, line: {color: '#111', width: 1}}, {type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 100, y1: 100, line: {color: '#999', width: 1, dash: 'dot'}}],
         xaxis: {title: {text: '기준일부터 주'}, fixedrange: true, gridcolor: GRID}, annotations: [{x: 26, y: cone.p50[26], text: '중앙 ' + cone.p50[26], showarrow: false, xanchor: 'right', yanchor: 'bottom'}]});
      const yc = {}; cone.rows.forEach(x => yc[x.yr] = (yc[x.yr] || 0) + 1); const yk = Object.keys(yc).sort(), ymax = Math.max(...Object.values(yc));
      PL(q('.yrs'), [{type: 'bar', x: yk, y: yk.map(k => yc[k]), marker: {color: yk.map(k => yc[k] === ymax ? '#111' : '#c4c4c4')}, hovertemplate: '%{x}: %{y}개<extra></extra>'}], {xaxis: {type: 'category', fixedrange: true}, margin: {l: 30, r: 10, t: 6, b: 30}});
      const rs6 = cone.rows.map(x => x.r6).sort((a, b) => a - b);
      PL(q('.a6'), [{type: 'bar', x: rs6.map((_, i) => i + 1), y: rs6, marker: {color: rs6.map(v => v > 0 ? UP : DN)}, hovertemplate: '%{y:.1f}%<extra></extra>'}], {xaxis: {visible: false, fixedrange: true}, yaxis: {ticksuffix: '%', fixedrange: true, gridcolor: GRID}, margin: {l: 44, r: 10, t: 6, b: 10}});
      const med = rs6.length % 2 ? rs6[(rs6.length - 1) / 2] : (rs6[rs6.length / 2 - 1] + rs6[rs6.length / 2]) / 2;
      const topY = yk.filter(k => yc[k] === ymax), up3 = cone.rows.filter(x => x.r3 > 0).length;
      q('.ant').textContent = `닮음은 주봉 10개 항목으로 쟀습니다: 30주선 거리와 기울기, MACD 히스토그램과 기울기, RSI, 상대 강도, 52주 고점 대비, 13주·4주 수익률, 20개월선 거리(최근접 이웃 방식, Nakagawa 외 2018). `
        + `${cone.n}개 가운데 3개월 뒤 오른 것은 ${up3}개, 6개월 뒤 오른 것은 ${up6}개이며 6개월 중앙값은 ${pc(med)}입니다. 26주 뒤 중앙 경로는 ${cone.p50[26]}, 가운데 절반은 ${cone.p25[26]}~${cone.p75[26]}입니다. 가장 많은 연도는 ${topY.join('·')}년(${ymax}개)입니다.`;
      q('.atab').innerHTML = '<tr><th>날짜</th><th style="text-align:left">종목</th><th>1개월</th><th>3개월</th><th>6개월</th><th>6개월 안 최저</th></tr>' + cone.rows.map(x => `<tr><td>${x.d}</td><td class="l">${esc(x.n)}</td>${[x.r1, x.r3, x.r6, x.lo].map(v => `<td class="${v > 0 ? 'pos' : 'neg'}">${pc(v)}</td>`).join('')}</tr>`).join('');
    }
    // 기록부
    const B = r.rec.filter(x => x.side === '매수' && x.n >= 8 && x['6개월'][1] != null);
    PL(q('.dots'), [{x: B.map(s => s['6개월'][1]), y: B.map(s => s['6개월'][2]), mode: 'markers', marker: {size: B.map(s => 6 + Math.sqrt(s.n) * 2.2), color: B.map(s => s.on ? UP : 'rgba(17,17,17,.28)'), line: {width: 0}},
      text: B.map(s => `${s.k}<br>${s.n}번 · 6개월 뒤 상승 ${s['6개월'][1]}% · 평균 ${pc(s['6개월'][2])} · 3개월 안 최대 하락 평균 ${pc(s.dd)}`), hovertemplate: '%{text}<extra></extra>'}],
      {xaxis: {title: {text: '6개월 뒤 상승 비율'}, ticksuffix: '%', fixedrange: true, gridcolor: GRID}, yaxis: {title: {text: '6개월 평균 수익'}, ticksuffix: '%', fixedrange: true, gridcolor: GRID}});
    const row = s => `<tr><td class="l">${esc(s.k)}</td><td>${s.side}</td><td>${s.n}</td>${['1개월', '3개월', '6개월'].map(h => `<td>${s[h][1] == null ? '—' : s[h][1] + '%'}</td>`).join('')}<td class="${s['6개월'][2] > 0 ? 'pos' : 'neg'}">${pc(s['6개월'][2])}</td><td>${pc(s.dd)}</td></tr>`;
    const th = '<tr><th>신호</th><th>쪽</th><th>횟수</th><th>1개월 맞음</th><th>3개월 맞음</th><th>6개월 맞음</th><th>6개월 평균</th><th>3개월 안 최대 하락</th></tr>';
    const cdl = s => s.k.startsWith('캔들') ? 1 : 0;   // 지표 신호 먼저, 캔들은 뒤
    q('.stab').innerHTML = on.length ? th + on.sort((a, b) => cdl(a) - cdl(b) || b.n - a.n).map(row).join('') : '<tr><td>없음</td></tr>';
    q('.btab').innerHTML = th + B.slice().sort((a, b) => b['6개월'][1] - a['6개월'][1]).slice(0, 5).map(row).join('');
    // 위험 대비 보상
    const lv = [...r.levels.dn.slice().reverse(), ...r.levels.up];   // 아래(먼 것) → 위(먼 것): 그림 위쪽이 저항
    PL(q('.rr'), [{type: 'bar', orientation: 'h', y: lv.map(x => `${x[1]} ${fx(r, x[0])}`), x: lv.map(x => x[2]), marker: {color: lv.map(x => x[2] > 0 ? UP : DN)}, text: lv.map(x => pc(x[2])), textposition: 'outside', hovertemplate: '%{y}: %{x:.1f}%<extra></extra>'}],
      {margin: {l: 170, r: 40, t: 10, b: 40}, xaxis: {ticksuffix: '%', fixedrange: true, gridcolor: GRID, zeroline: true, zerolinecolor: '#111'}, yaxis: {fixedrange: true, automargin: true}});
    const u1 = r.levels.up[0], d1 = r.levels.dn[0];
    q('.rrp').textContent = (u1 ? `위로 가장 가까운 가격대는 ${u1[1]} ${fx(r, u1[0])}(${pc(u1[2])})입니다. ` : '위쪽 가격대가 없습니다(52주 신고가 부근). ')
      + (d1 ? `아래로 가장 가까운 가격대는 ${d1[1]} ${fx(r, d1[0])}(${pc(d1[2])})입니다. ` : '')
      + (u1 && d1 ? `가장 가까운 위아래 거리의 비는 ${(Math.abs(u1[2]) / Math.abs(d1[2])).toFixed(2)}입니다(1보다 크면 위쪽 거리가 더 깁니다).` : '');
    // 한계
    const L = [];
    const fl = on.filter(s => s.fail && s.fail.length).sort((a, b) => cdl(a) - cdl(b) || b.n - a.n).slice(0, 4);
    if (fl.length) L.push(['지금 켜진 신호가 반대로 간 경우', fl.map(s => `<b>${esc(s.k)}</b>: ${s.n}번 중 6개월 뒤 ${s.side === '매수' ? '내린' : '오른'} 최근 사례 ${s.fail.map(f => f[0] + ' ' + pc(f[1])).join(', ')}.`).join('<br>')]);
    if (cone) { const opp = cone.rows.filter(x => up6 * 2 >= cone.n ? x.r6 <= 0 : x.r6 > 0).sort((a, b) => Math.abs(b.r6) - Math.abs(a.r6)).slice(0, 4);
      if (opp.length) L.push(['닮은 장면이 반대로 간 경우', `${cone.n}개 중 ${up6 * 2 >= cone.n ? cone.n - up6 + '개는 6개월 뒤 내렸습니다' : up6 + '개는 6개월 뒤 올랐습니다'}: ` + opp.map(x => `${esc(x.n)}(${x.d}) ${pc(x.r6)}`).join(', ') + '. 모양이 닮아도 결과는 업종, 실적, 시장 국면에 따라 갈렸습니다.']); }
    L.push(['방법의 한계', '기록부는 이 종목 한 곳의 10년 표본이라, 그 기간이 강한 상승기였다면 매수 신호 성적이 부풀려 보입니다. 닮은 장면은 같은 시기에 몰리면 서로 독립된 사건 수가 그보다 적습니다. '
      + '닮음은 가격 모양만으로 쟀고 실적, 뉴스, 금리는 들어 있지 않습니다. 상대 회전 그래프는 원 공식이 비공개라 공개 근사식을 썼습니다. 거래량은 분할 전 옛 단위가 섞일 수 있어 최근 1년 안에서만 썼습니다. 기술적 지표는 모두 과거 가격에서 나온 것이어서 실적 발표 같은 갑작스러운 사건 앞에서는 효력이 떨어집니다.']);
    q('.lims').innerHTML = L.map(([h, t]) => `<div class="lim"><b>${h}</b><p>${t}</p></div>`).join('');
    if (!quiet) box.scrollIntoView({behavior: 'smooth', block: 'start'});
  }
  const first = J.reps.find(x => x.op && !x.none) || J.reps.find(x => !x.none && !x.short);
  if (first) show(first.t, true);
};
