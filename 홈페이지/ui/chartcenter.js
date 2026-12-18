// 차트 센터 종목 보고서 화면 (대표님 12/16 21:51)
// 자료: 홈페이지/ChartCenter.py가 만든 J = {reps:[종목 50], rrg:{미국:{}, 한국:{}}}
// 판정·사실 문장은 코드가 계산한 숫자만 넣는다. 의견은 의견/티커.md 가 있을 때만 '의견'으로.
// 그래프: TradingView Lightweight Charts 4.2.3 + Plotly(첫 화면이 싣는 것). 색: 오름 빨강 #e0313b, 내림 파랑 #1f5fd6.
window.chartCenterDraw = function (root, J) {
  const UP = '#e0313b', DN = '#1f5fd6', INK = '#111', GRID = 'rgba(128,128,128,.15)';
  const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const sg = (x, d = 1) => x == null ? '—' : (x > 0 ? '+' : '') + x.toFixed(d);
  const pc = (x, d = 1) => x == null ? '—' : sg(x, d) + '%';
  const nm = r => r.m === '미국' ? r.t : r.n;
  const fx = (r, x) => x == null ? '—' : (r.m === '한국' ? Math.round(x).toLocaleString() : (+x).toFixed(2));
  const list = root.querySelector('.rlist'), box = root.querySelector('.rbody');
  const STG = {1: '1단계', 2: '2단계', 3: '3단계', 4: '4단계'};
  const groups = [['미국 기업', r => r.m === '미국' && !r.e], ['미국 ETF', r => r.m === '미국' && r.e], ['한국 기업', r => r.m === '한국' && !r.e], ['한국 ETF', r => r.m === '한국' && r.e]];
  // 목록 (대표님 12/15 05:03): 안내 글·작은 그래프 없음, 각진 상자, 등락은 올해 들어(YTD)
  const ytd = r => { const D = r.daily || {}, t = D.t || [], c = D.c || []; if (!t.length) return null;
    const y = String(t[t.length - 1]).slice(0, 4); let i = t.findIndex(x => String(x).slice(0, 4) === y);
    if (i < 1 || c[i - 1] == null || c[c.length - 1] == null) return null; return (c[c.length - 1] / c[i - 1] - 1) * 100; };
  const item = r => { const k = ytd(r); return `<button data-t="${esc(r.t)}" class="${r.none ? 'x' : ''}"><span class="un">${esc(nm(r))}</span><span class="uk ${k == null ? '' : k >= 0 ? 'pos' : 'neg'}">${k == null ? '' : pc(k)}</span></button>`; };
  list.innerHTML = `<div class="uni"><div class="unih"><b>Universe</b><span>YTD</span></div><div class="unig">${groups.map(([g, f]) => { const rs = J.reps.filter(f);
      return `<div class="ugc ${rs.length > 14 ? 'wide' : ''}"><div class="ugh">${g}<i>${rs.length}</i></div><div class="ugl">${rs.map(item).join('')}</div></div>`; }).join('')}</div></div>`;
  list.addEventListener('click', e => { const b = e.target.closest('button[data-t]'); if (b && !b.classList.contains('x')) show(b.dataset.t); });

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
  // 읽기 쉽게 (대표님 12/15 05:00): 문장마다 줄바꿈, 고유명사(종목·지수·선·지표 이름·가격)는 굵게
  const NMS = [...new Set(J.reps.flatMap(z => [z.t, z.n]).filter(z => z && z.length > 1))].sort((a, b) => b.length - a.length);
  const reEsc = z => z.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const TERMS = ['나스닥100', '코스피200', 'S&P500', '\\d+주선', '\\d+일선', '\\d+개월선', '구름대', '전환선', '기준선', '일목균형표', 'MACD', '정배열', '역배열',
    '지지선', '저항선', '볼린저 밴드', '스토캐스틱', 'OBV', 'ADX', '%K', '%D', '1년 최고가', '예전 최고점', '[\\d,.]+(?:달러|원)'];
  const BOLD = new RegExp('(' + NMS.map(reEsc).concat(TERMS).join('|') + ')', 'g');
  // 신호 기록부 결론 (대표님 12/16 04:16): 신호가 나온 날만 세지 않고 반대 신호 전까지를 구간으로, "사라는 신호가 몇 배·몇 % 많다" 한 줄
  const zoneHead = r => {
    const Z = r.zone; if (!Z) return '';
    const n = Z.now.filter(x => x.kind === '지표'), b = n.filter(x => x.s > 0).length, s = n.filter(x => x.s < 0).length, H = Z.hist;
    const big = b === s ? `사라는 신호와 팔라는 신호가 <b>${b}개씩 같습니다</b>.`
      : b > s ? (s ? `사라는 신호가 팔라는 신호보다 <b>${(b / s).toFixed(1)}배</b>(${Math.round((b / s - 1) * 100)}% 더) 많습니다.` : `사라는 신호만 <b>${b}개</b>이고 팔라는 신호는 없습니다.`)
      : (b ? `팔라는 신호가 사라는 신호보다 <b>${(s / b).toFixed(1)}배</b>(${Math.round((s / b - 1) * 100)}% 더) 많습니다.` : `팔라는 신호만 <b>${s}개</b>이고 사라는 신호는 없습니다.`);
    const h = H && H.n ? `<br>지난 10년 이 종목에서 매수 구간 비율이 지금(${H.share}%)과 비슷했던 날 <b>${H.n}일</b> 가운데, 6개월 뒤 오른 날은 <b>${H.up}%</b>였습니다(평균 ${pc(H.avg)}).` : '';
    return `<p class="zhd">${big}</p><p class="zsb">보조지표 ${n.length}개 가운데 매수 구간 <b>${b}개</b> · 매도 구간 <b>${s}개</b>. 매수 신호가 나오면 반대 신호가 나올 때까지를 매수 구간으로 셉니다.${h}</p>`;
  };
  const fmt = t => String(t || '').replace(BOLD, '<b>$1</b>').replace(/(다\.)\s+/g, '$1<br>');
  // 큰 그래프: 일봉 1년 / 주봉 3년, 이동평균·거래량·MACD, 마우스를 올리면 그날 값
  function bigChart(r, q) {
    const el = q('.cBig'); if (!el) return;
    const us = r.m === '미국', nd = us ? 2 : 0, pf = {priceFormat: {type: 'price', precision: nd, minMove: nd ? 0.01 : 1}};
    const KEY = {
      d: [['ma20', '#0b5a35', '20일선', 1.5], ['ma60', '#dc2626', '60일선', 1.5], ['ma150', '#f59e0b', '150일선', 2.2], ['ma200', '#6b7280', '200일선', 2.2]],
      w: [['w10', '#0b5a35', '10주선', 1.5], ['w30', '#111', '30주선', 2.4]]};
    const draw = mode => {
      ['.cBig', '.cBv', '.cBm'].forEach(s => { const e = q(s); e.innerHTML = ''; });
      const o = mode === 'd' ? r.daily : r.weekly, t = o.t;
      const eB = q('.cBig'), eV = q('.cBv'), eM = q('.cBm');
      eV.style.display = o.v ? '' : 'none';   // 주봉은 거래량 칸 없이
      const cB = base(eB, 430, {timeScale: {visible: false}}), cV = base(eV, 80, {timeScale: {visible: false}}), cM = base(eM, 110);
      charts.push([cB, eB], [cV, eV], [cM, eM]);
      const k = cB.addCandlestickSeries(Object.assign({}, cs, pf)); k.setData(ohlc(o));
      KEY[mode].forEach(([n, c, , w]) => o[n] && cB.addLineSeries({color: c, lineWidth: w, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false}).setData(pts(t, o[n])));
      if (o.v) cV.addHistogramSeries({priceFormat: {type: 'volume'}, priceLineVisible: false, lastValueVisible: false}).setData(t.map((x, i) => ({time: x, value: o.v[i] || 0, color: o.c[i] >= o.o[i] ? 'rgba(224,49,59,.55)' : 'rgba(31,95,214,.55)'})));

      const m = o.m, sg = mode === 'd' ? o.ms : o.s, hs = mode === 'd' ? o.mh : (m || []).map((x, i) => x == null || sg[i] == null ? null : x - sg[i]);
      cM.addHistogramSeries({priceLineVisible: false, lastValueVisible: false}).setData(t.map((x, i) => hs[i] == null ? null : {time: x, value: hs[i], color: hs[i] >= 0 ? 'rgba(11,90,53,.55)' : 'rgba(190,24,93,.55)'}).filter(Boolean));
      cM.addLineSeries({color: '#0b5a35', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false}).setData(pts(t, m));
      cM.addLineSeries({color: '#be185d', lineWidth: 1.2, priceLineVisible: false, lastValueVisible: false}).setData(pts(t, sg));
      sync(cB, cV); sync(cB, cM);
      const n = t.length, pad = Math.round(n * 0.06) + 2;
      [cB, cV, cM].forEach(c => c.timeScale().setVisibleLogicalRange({from: 0, to: n - 1 + pad}));
      const lg = q('.vlg'), last = n - 1;
      const show = i => { if (i == null || i < 0 || i >= n) i = last;
        lg.innerHTML = `<em>${t[i]}</em> 시 ${fx(r, o.o[i])} · 고 ${fx(r, o.h[i])} · 저 ${fx(r, o.l[i])} · 종 <b class="${o.c[i] >= o.o[i] ? 'pos' : 'neg'}">${fx(r, o.c[i])}</b>`; };
      show(last);
      cB.subscribeCrosshairMove(p => show(p && p.time ? t.indexOf(p.time) : null));
      q('.vkey').innerHTML = (mode === 'd' ? '일봉 1년' : '주봉 3년') + ' · ' + KEY[mode].map(([, c, l]) => `<i style="background:${c}"></i>${l}`).join(' ')
        + (o.v ? ' · 가운데 거래량' : '') + ' · 아래 MACD(초록)·시그널(분홍)·오실레이터 막대';
    };
    const vb = q('.vb'); vb.innerHTML = '<button data-m="d" class="on">일봉</button><button data-m="w">주봉</button>';
    vb.onclick = e => { const m = e.target.dataset.m; if (!m) return; vb.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === e.target)); draw(m); };
    draw('d');
  }
  function summ(r) {
    const S = r.S; if (!S) return '<p class="rmsg">자료가 짧아 요약을 만들지 않았습니다.</p>';
    return '<div class="sg">' + S.p.map((x, i) => `<div class="sk"><div class="skt">${x[0]}</div><div class="skg sg${i}" style="height:190px"></div><p>${fmt(x[2])}</p></div>`).join('') + '</div>'
      + `<div class="sw"><div class="skt">지켜볼 것</div><p>${fmt(S.watch)}</p></div>`;
  }
  function summDraw(r, q) {
    const S = r.S; if (!S || !window.Plotly) return; const g = S.g, w = g.w, I = g.i, m = g.m, CF = {displayModeBar: false, responsive: true};
    const ax = {gridcolor: 'rgba(0,0,0,.05)', zeroline: false, tickfont: {size: 9, color: '#9aa0a8'}, fixedrange: true, linecolor: '#e5e7eb'};
    const cand = o => ({type: 'candlestick', x: o.t, open: o.o, high: o.h, low: o.l, close: o.c, increasing: {line: {color: UP, width: 1}, fillcolor: UP}, decreasing: {line: {color: DN, width: 1}, fillcolor: DN}, hoverinfo: 'skip'});
    const L = (x, y, c, wd, dash) => ({type: 'scatter', mode: 'lines', x, y, line: {color: c, width: wd || 1.2, dash}, hoverinfo: 'skip'});
    const H = (y, c, d) => ({type: 'line', xref: 'paper', x0: 0, x1: 1, y0: y, y1: y, line: {color: c || '#c4c8ce', width: 1, dash: d || 'dot'}});
    const bars = (x, y) => ({type: 'bar', x, y, marker: {color: y.map(v => v >= 0 ? '#0b5a4a' : '#e0313b')}, hoverinfo: 'skip'});
    const draw = (i, tr, ly) => Plotly.newPlot(q('.sg' + i), tr, Object.assign({margin: {l: 4, r: 38, t: 4, b: 18}, paper_bgcolor: '#fff', plot_bgcolor: '#fff', showlegend: false, hovermode: false,
      font: {family: 'Noto Sans KR, sans-serif', size: 9}, xaxis: Object.assign({}, ax, {rangeslider: {visible: false}, showgrid: false}), yaxis: Object.assign({}, ax, {side: 'right'})}, ly || {}), CF);
    const cloud = () => { const out = []; let seg = null;
      w.ta.forEach((t, k) => { const a = w.A[k], b = w.B[k]; if (a == null || b == null) { seg = null; return; } const up = a >= b;
        if (!seg || seg.k !== up) { seg = {k: up, t: [], a: [], b: []}; out.push(seg); } seg.t.push(t); seg.a.push(a); seg.b.push(b); });
      return out.flatMap(z => [L(z.t, z.a, 'rgba(0,0,0,0)', 0), Object.assign(L(z.t, z.b, 'rgba(0,0,0,0)', 0), {fill: 'tonexty', fillcolor: z.k ? 'rgba(80,200,220,.30)' : 'rgba(240,150,150,.30)'})]); };
    const wx = [w.t[0], w.ta[w.ta.length - 1]];
    // 선마다 이름표 (대표님 12/15 21:46 "어느 선이 뭐인지 색깔도 애매")
    const N = (tr, n) => Object.assign(tr, {name: n});
    const LG = (o) => Object.assign({showlegend: true, legend: {orientation: 'h', x: 0, y: 1.14, font: {size: 9}}, margin: {l: 4, r: 38, t: 20, b: 18}}, o || {});
    const DX = () => Object.assign({}, ax, {showgrid: false, rangebreaks: [{bounds: ['sat', 'mon']}]});
    S.p.forEach((x, i) => { const k = x[1];
      if (k === 'd200' && S.g.d200) { const z = S.g.d200; draw(i, [L(z.t, z.c, '#374151', 1.2), L(z.t, z.m150, '#9aa0a8', 1, 'dot'), L(z.t, z.m, '#111', 2.2)], {xaxis: Object.assign({}, ax, {showgrid: false, rangebreaks: [{bounds: ['sat', 'mon']}]})}); }
      else if (k === 'w130' && S.g.w130) { const z = S.g.w130; draw(i, [cand(z), L(z.t, z.m30, '#9aa0a8', 1), L(z.t, z.m, '#111', 2.2)]); }
      else if (k === 'w30') draw(i, [cand(w), L(w.t, w.w30, '#111', 2)]);
      else if (k === 'lv') draw(i, [L(w.t, w.c, '#374151', 1.4)], {shapes: w.lv ? [H(w.lv, '#111', 'dash')] : []});
      else if (k === 'ic') draw(i, [...cloud().map(z => Object.assign(z, {showlegend: false})), N(cand(w), '주봉'), N(L(w.t, w.cv, '#0b5a4a', 1.2), '전환선'), N(L(w.t, w.bs, '#e0313b', 1.2), '기준선')], LG({xaxis: Object.assign({}, ax, {range: wx, rangeslider: {visible: false}, showgrid: false})}));
      else if (k === 'wm') draw(i, [N(bars(w.t, w.hs), '오실레이터'), N(L(w.t, w.m, '#0b5a4a', 1.3), 'MACD'), N(L(w.t, w.s, '#e0313b', 1.3), '시그널')], LG({shapes: [H(0, '#c4c8ce', 'solid')]}));
      else if (k === 'cmp') { const C = ['#111', '#e0313b', '#1f5fd6', '#9ca3af'];
        draw(i, g.c.s.map((z, n) => Object.assign(L(z[0], z[1], C[n % 4], n ? 1.2 : 2.2), {name: g.c.n[n]})), {showlegend: true, legend: {orientation: 'h', x: 0, y: 1.12, font: {size: 9}}, margin: {l: 4, r: 38, t: 18, b: 18}}); }
      else if (k === 'mon') draw(i, [N(cand(m), '월봉'), N(L(m.t, m.m5, '#f07f1a', 1.4), '5개월선'), N(L(m.t, m.m20, '#0b5a35', 1.4), '20개월선'), N(L(m.t, m.m60, '#e0313b', 1.4), '60개월선')], LG());
      else if (k === 'dmc') draw(i, [N(bars(I.t, I.dh), '오실레이터'), N(L(I.t, I.dm, '#0b5a4a', 1.2), 'MACD'), N(L(I.t, I.ds, '#e0313b', 1.2), '시그널')], LG({shapes: [H(0, '#c4c8ce', 'solid')], xaxis: DX()}));
      else if (k === 'bb') draw(i, [N(L(I.t, I.bu, '#e0313b', 1), '상단'), N(L(I.t, I.bm, '#9ca3af', 1, 'dot'), '20일선'), N(L(I.t, I.bl, '#1f5fd6', 1), '하단'), N(L(I.t, I.c, '#111', 1.5), '종가')], LG({xaxis: DX()}));
      else if (k === 'st') draw(i, [N(L(I.t, I.k, '#0b5a4a', 1.3), '%K'), N(L(I.t, I.d, '#e0313b', 1.1), '%D')], LG({yaxis: Object.assign({}, ax, {side: 'right', range: [0, 100]}), shapes: [H(20), H(80)], xaxis: DX()}));
      else if (k === 'dm') draw(i, [N(L(I.t, I.pdi, '#e0313b', 1.3), '+DI 오르는 힘'), N(L(I.t, I.mdi, '#1f5fd6', 1.3), '−DI 내리는 힘'), N(L(I.t, I.adx, '#111', 2), 'ADX 추세의 세기')], LG({shapes: [H(20)], xaxis: DX()}));
      else if (k === 'ob') draw(i, [N(L(I.t, I.obv, '#0b5a4a', 1.4), 'OBV'), N(L(I.t, I.obm, '#e0313b', 1, 'dot'), 'OBV 20일 평균')], LG({xaxis: DX()}));
    });
  }
  function show(t, quiet) {
    box.dataset.t = t;
    list.querySelectorAll('.uni button').forEach(b => b.classList.toggle('on', b.dataset.t === t));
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
      <div class="rnav"><div class="rnh">Contents</div><ol>${[['Signal Record','신호 기록부'],['Relative Rotation','상대 회전'],['Price Structure','가격 구조'],['Trend Stage','추세 단계'],['Momentum','모멘텀'],['Historical Analogs','닮은 과거 장면'],['Risk / Reward','위험과 보상'],['Limits','한계'],["Chart Center View",'차트 센터의 해석']].map(([e, k], i) => `<li><a data-i="${i}"><em>${i < 8 ? i + 1 : '·'}</em>${e}<small>${k}</small></a></li>`).join('')}</ol></div>
      <section><h3><span class="no">1</span>Signal Record<small>신호 기록부</small></h3>${zoneHead(r)}
        <div class="g2e"><div class="rc"><div class="ct">지금 매수 구간과 매도 구간</div><div class="zbar" style="height:170px"></div></div>
          <div class="rc"><div class="ct">지난 1년 · 보조지표 매수 구간 수와 매도 구간 수 <small style="font-weight:400;color:#94a3b8">10거래일 평균</small></div><div class="zln" style="height:220px"></div></div></div>
        <div class="zls"></div></section>
      <section><h3><span class="no">2</span>Relative Rotation<small>상대 회전</small></h3><p class="sub">${esc(r.m)} 유니버스 · ${esc(r.ixn)} 대비 · 최근 8주 궤적</p>
        <div class="g2e"><div class="rc"><div class="ct">${esc(r.ixn)} 대비</div><div class="rrg" style="height:430px"></div></div>${r.m === '미국' ? '<div class="rc"><div class="ct">S&amp;P500 대비</div><div class="rrg2" style="height:430px"></div></div>' : ''}</div><div class="g2"><div class="rc" style="display:none"><div class="cn">가로축: 상대 강도 수준(100 위 = 지수보다 강함). 세로축: 상대 강도의 가속(100 위 = 강해지는 중). 오른쪽 위 Leading, 왼쪽 위 Improving, 왼쪽 아래 Lagging, 오른쪽 아래 Weakening. 빨간 선이 ${esc(nm(r))}, 회색 점은 같은 시장 다른 종목입니다.</div></div>
          <div><p>상대 회전 그래프(Relative Rotation Graph, Julius de Kempenaer)는 여러 종목이 지수 대비 어디에 있고 어느 쪽으로 움직이는지를 한 장에 보여 줍니다. 원 공식은 공개되지 않아 널리 쓰이는 공개 근사식으로 계산했습니다.</p><p class="rrgt"></p></div></div></section>
      <section><h3><span class="no">3</span>Price Structure<small>가격 구조</small></h3><p class="intro">지금 가격이 어느 선과 가격대 사이에 끼어 있는지 보는 절입니다. 왼쪽은 <b>위로 막힐 수 있는 곳(저항)</b>과 <b>아래로 받칠 수 있는 곳(지지)</b>을 이동평균선·예전 고점과 저점·피보나치로 보여 주고, 오른쪽은 지난 1년 동안 <b>거래가 많이 쌓인 가격</b>을 보여 줍니다. 거래가 많이 쌓인 가격은 다시 지지나 저항이 되기 쉽습니다.</p><p class="sub">일봉 · 이동평균 20/60/150/200일 · 일목 선행스팬 · 가까운 가격대 · 가격대별 거래량(1년)</p>
        <div class="g2"><div class="rc"><div class="btns pb"></div><div class="cD" style="height:420px"></div><div class="cV" style="height:100px"></div>
          <div class="cn">빨강 양봉·파랑 음봉. 녹색 20일·빨강 60일·주황 150일·회색 200일선. 회색 점선 두 줄은 일목 선행스팬 A·B(구름 경계). 가로 점선은 위아래 가까운 가격대입니다.</div><div class="cn lvn"></div></div>
          <div class="rc"><div class="ct">Volume by Price · 최근 1년</div><div class="vp" style="height:520px"></div><div class="cn">${r.vp ? `거래가 가장 많이 쌓인 가격(POC) ${fx(r, r.vp.poc)}, 거래의 70%가 일어난 구간 ${fx(r, r.vp.val)}~${fx(r, r.vp.vah)}.` : '결측: 거래량 자료가 없습니다.'}</div></div></div></section>
      <section><h3><span class="no">4</span>Trend Stage<small>추세 단계</small></h3><p class="sub">주봉 3년 · Weinstein 30주선 · 주봉 MACD · ${esc(r.ixn)} 대비 상대 강도 / 월봉 10년</p>
        <div class="g2e"><div class="rc"><div class="ct">Weekly · 30주선과 단계</div><div class="cW" style="height:280px"></div><div class="cWm" style="height:110px"></div><div class="cWr" style="height:100px"></div>
          <div class="cn">위: 주봉과 30주선(검정)·10주선(녹색). 가운데: MACD(청록)·시그널(빨강)·히스토그램. 아래: Mansfield 상대 강도(0 위 = 지수보다 강함).</div></div>
          <div class="rc"><div class="ct">Monthly · 5/10/20개월선 (로그 눈금)</div><div class="cM" style="height:518px"></div><div class="cn">녹색 5개월·빨강 10개월·주황 20개월선.</div></div></div></section>
      <section><h3><span class="no">5</span>Momentum<small>모멘텀</small></h3><p class="sub">일봉 RSI(14) · MACD(12, 26, 9)</p>
        <div class="rc"><div class="btns mb"></div><div class="cR" style="height:140px"></div><div class="cMa" style="height:150px"></div><div class="cn">RSI 30·70 기준선. MACD 청록·시그널 빨강, 히스토그램 0 위 청록·아래 빨강.</div></div></section>
      <section><h3><span class="no">6</span>Historical Analogs<small>닮은 과거 장면</small></h3><p class="sub">50종목 10년에서 지금 주봉 상태와 가장 닮은 장면 ${cone ? cone.n : 0}개 · 그 뒤 26주</p>${cone ? `
        <div class="g2"><div class="rc"><div class="cone" style="height:400px"></div><div class="cn">기준일 = 100. 진한 띠 25~75%, 옅은 띠 10~90%, 검정 선 중앙값. 왼쪽 빨간 점선은 지금 ${esc(nm(r))}의 지난 26주.</div></div>
          <div class="rc"><div class="ct">장면의 연도</div><div class="yrs" style="height:180px"></div><div class="ct" style="margin-top:8px">6개월 뒤 결과 (작은 것부터)</div><div class="a6" style="height:180px"></div></div></div>
        <p class="ant"></p><div class="scroll"><table class="atab"></table></div>` : '<p class="rmsg">결측: 닮은 장면을 찾을 자료가 부족합니다.</p>'}</section>

      <section><h3><span class="no">7</span>Risk / Reward<small>위험과 보상</small></h3><p class="sub">종가 ${fx(r, c0)} 기준 · 위아래 가까운 가격대까지 거리</p>
        <div class="rc"><div class="rr" style="height:340px"></div><div class="cn">빨강 = 위쪽 가격대(저항), 파랑 = 아래쪽 가격대(지지). 스윙 고점·저점(앞뒤 10거래일), 이동평균, 피보나치(2년 저점→고점), POC, 메우지 않은 갭.</div></div>
        <p class="rrp"></p></section>
      <section><h3><span class="no">8</span>Limits<small>한계</small></h3><div class="lims"></div></section>
      <section class="sum view"><h3><span class="no">·</span>Chart Center View<small>차트 센터의 해석</small></h3>
        <div class="vw"><div class="vtx">${summ(r)}</div>
        <div class="vch"><div class="vhd"><b>${esc(nm(r))}</b><span class="vlg"></span><span class="btns vb"></span></div><div class="cBig" style="height:430px"></div><div class="cBv" style="height:80px"></div><div class="cBm" style="height:110px"></div><div class="cn vkey"></div></div></div></section>`;

    // ---- 그리기
    const q = s => box.querySelector(s);
    summDraw(r, q);
    bigChart(r, q);   // 해석을 읽으며 확인하는 큰 그래프 (대표님 12/15 22:03 "설명 때 확인해볼 수 있도록, 더 좋은 그래프로")
    box.querySelectorAll('.rnav a').forEach(a => a.onclick = () => box.querySelectorAll('section')[+a.dataset.i].scrollIntoView({behavior: 'smooth', block: 'start'}));
    const d = r.daily, nd = r.m === '한국' ? 0 : 2, pf = {priceFormat: {type: 'price', precision: nd, minMove: nd ? 0.01 : 1}};
    const eD = q('.cD'), eV = q('.cV'), cD = base(eD, 420, {timeScale: {visible: false}}), cV = base(eV, 100);
    charts.push([cD, eD], [cV, eV]);
    const k = cD.addCandlestickSeries(Object.assign({}, cs, pf)); k.setData(ohlc(d));
    [['ma20', '#0b5a35'], ['ma60', '#dc2626'], ['ma150', '#f59e0b'], ['ma200', '#6b7280']].forEach(([n, c]) => cD.addLineSeries({color: c, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false}).setData(pts(d.t, d[n])));
    ['sa', 'sb'].forEach(n => cD.addLineSeries({color: '#9ca3af', lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false}).setData(pts(d.t, d[n])));
    // 가격대 이름표가 끝부분 캔들을 덮지 않게: 그림 안 글자는 빼고 오른쪽 눈금에 값만, 이름은 그림 아래 줄로 (대표님 12/15 21:48 "끝부분이 어떤지 하나도 안 보임")
    const LV = [...r.levels.up.slice(0, 3), ...r.levels.dn.slice(0, 3)];
    LV.forEach(([p]) => k.createPriceLine({price: p, color: 'rgba(17,17,17,.45)', lineWidth: 1, lineStyle: 3, axisLabelVisible: true, axisLabelColor: '#6b7280', title: ''}));
    const lvn = q('.lvn'); if (lvn) lvn.innerHTML = '가로 점선 (위에서 아래로): ' + LV.slice().sort((a, b) => b[0] - a[0]).map(([p, t]) => `<b>${esc(t)}</b> ${fx(r, p)}`).join(' · ');
    cV.addHistogramSeries({priceFormat: {type: 'volume'}, priceLineVisible: false, lastValueVisible: false}).setData(d.t.map((x, i) => ({time: x, value: d.v[i] || 0, color: d.c[i] >= d.o[i] ? 'rgba(224,49,59,.6)' : 'rgba(31,95,214,.6)'})));
    sync(cD, cV);
    const setR = (cc, m) => { const n = d.t.length, dt = new Date(d.t[n - 1]); dt.setMonth(dt.getMonth() - m);   // 오른쪽에 빈칸을 두어 마지막 캔들이 잘 보이게
      const from = d.t.findIndex(x => x >= dt.toISOString().slice(0, 10)), pad = Math.round((n - from) * 0.08) + 2;
      cc.forEach(c => c.timeScale().setVisibleLogicalRange({from, to: n - 1 + pad})); };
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
      annotations: [['Leading', xr[1] - 3, yr[1] - 2], ['Improving', xr[0] + 3, yr[1] - 2], ['Lagging', xr[0] + 3, yr[0] + 2], ['Weakening', xr[1] - 3, yr[0] + 2]].map(([t, x, y]) => ({x, y, text: t, showarrow: false, font: {size: 13, color: '#888'}}))});
    if (me && out) { const qd = (x, y) => x >= 100 && y >= 100 ? 'Leading' : x >= 100 ? 'Weakening' : y >= 100 ? 'Improving' : 'Lagging';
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
    // 기록부 = 구간 (대표님 12/16 04:16)
    const cdl = s => s.k.startsWith('캔들') ? 1 : 0;
    const Z = r.zone;
    if (Z) {
      const cnt = k => { const n = Z.now.filter(x => x.kind === k); return [n.filter(x => x.s > 0).length, n.filter(x => x.s < 0).length]; };
      const [ib, is] = cnt('지표'), [cb, cs_] = cnt('캔들');
      PL(q('.zbar'), [{type: 'bar', orientation: 'h', y: ['캔들 모양', '보조지표'], x: [cb, ib], name: '매수 구간', marker: {color: UP}, text: [cb, ib], textposition: 'inside', insidetextfont: {color: '#fff', size: 13}, hovertemplate: '매수 구간 %{x}개<extra></extra>'},
        {type: 'bar', orientation: 'h', y: ['캔들 모양', '보조지표'], x: [cs_, is], name: '매도 구간', marker: {color: DN}, text: [cs_, is], textposition: 'inside', insidetextfont: {color: '#fff', size: 13}, hovertemplate: '매도 구간 %{x}개<extra></extra>'}],
        {barmode: 'stack', showlegend: true, legend: {orientation: 'h', y: -0.22, x: 0, traceorder: 'normal'}, margin: {l: 70, r: 10, t: 6, b: 30}, xaxis: {fixedrange: true, gridcolor: GRID}, yaxis: {fixedrange: true}});
      const D = Z['지표'], ma = a => a.map((_, i) => i < 9 ? null : a.slice(i - 9, i + 1).reduce((p, x) => p + x, 0) / 10);   // 날마다 흔들림이 커서 10거래일 평균
      PL(q('.zln'), [{x: D.t, y: ma(D.b), mode: 'lines', name: '매수 구간', line: {color: UP, width: 2}, hovertemplate: '%{x} 매수 구간 %{y:.1f}개<extra></extra>'},
        {x: D.t, y: ma(D.s), mode: 'lines', name: '매도 구간', line: {color: DN, width: 2}, hovertemplate: '%{x} 매도 구간 %{y:.1f}개<extra></extra>'}],
        {showlegend: true, legend: {orientation: 'h', y: -0.2, x: 0}, margin: {l: 36, r: 10, t: 6, b: 40}, xaxis: {type: 'date', fixedrange: true, gridcolor: GRID}, yaxis: {fixedrange: true, gridcolor: GRID, rangemode: 'tozero'}});
      const li = (x) => `<li><b>${esc(x.k)}</b><small>${esc(x.since.slice(2).replace(/-/g, '.'))}부터</small></li>`;
      const n = Z.now.filter(x => x.kind === '지표').sort((a, b) => b.since.localeCompare(a.since));
      q('.zls').innerHTML = `<div class="zcol up"><div class="zt">매수 구간 · 보조지표</div><ul>${n.filter(x => x.s > 0).map(li).join('')}</ul></div>`
        + `<div class="zcol dn"><div class="zt">매도 구간 · 보조지표</div><ul>${n.filter(x => x.s < 0).map(li).join('')}</ul></div>`;
    }
    // 위험 대비 보상
    const lv = [...r.levels.dn.slice().reverse(), ...r.levels.up];   // 아래(먼 것) → 위(먼 것): 그림 위쪽이 저항
    PL(q('.rr'), [{type: 'bar', orientation: 'h', y: lv.map(x => `${x[1]} ${fx(r, x[0])}`), x: lv.map(x => x[2]), marker: {color: lv.map(x => x[2] > 0 ? UP : DN)}, text: lv.map(x => pc(x[2])), textposition: 'outside', hovertemplate: '%{y}: %{x:.1f}%<extra></extra>'}],
      {margin: {l: 170, r: 40, t: 10, b: 40}, xaxis: {ticksuffix: '%', fixedrange: true, gridcolor: GRID, zeroline: true, zerolinecolor: '#111'}, yaxis: {fixedrange: true, automargin: true}});
    const u1 = r.levels.up[0], d1 = r.levels.dn[0];
    q('.rrp').textContent = (u1 ? `위로 가장 가까운 가격대는 ${u1[1]} ${fx(r, u1[0])}(${pc(u1[2])})입니다. ` : '위쪽 가격대가 없습니다(52주 신고가 부근). ')
      + (d1 ? `아래로 가장 가까운 가격대는 ${d1[1]} ${fx(r, d1[0])}(${pc(d1[2])})입니다. ` : '')
      + (u1 && d1 ? `가장 가까운 위아래 거리의 비는 ${(Math.abs(u1[2]) / Math.abs(d1[2])).toFixed(2)}입니다(1보다 크면 위쪽 거리가 더 깁니다).` : '');
    // 한계
    // 한계: 지금 켜진 신호의 지난 사례를 막대로 (대표님 12/15 04:25 "날짜·숫자 나열 하지 말자")
    const fl = on.filter(s => s.all && s.all.length >= 5).sort((a, b) => cdl(a) - cdl(b) || b.n - a.n).slice(0, 6);
    q('.lims').innerHTML = (fl.length ? '<p class="intro">신호가 늘 맞지는 않습니다. 이 칸은 지금 이 종목에 켜져 있는 신호들이 <b>과거에 켜졌을 때, 그 뒤 6개월 동안 실제로 어떻게 됐는지</b>를 보여 줍니다. 막대 하나가 과거의 한 번이고, 빨간 막대는 신호대로 간 경우, <b>파란 막대는 신호와 반대로 간 경우</b>입니다.</p><div class="sg">'
      + fl.map((s, i) => { const bad = s.all.filter(f => (f[1] < 0) === (s.side === '매수')).length;
        return `<div class="sk"><div class="skt">${esc(s.k)}</div><div class="lm${i}" style="height:150px"></div><p>${s.all.length}번 중 ${bad}번은 6개월 뒤 반대로 갔습니다.</p></div>`; }).join('') + '</div>' : '<p class="intro">지금 켜진 신호 가운데 과거 사례가 5번 넘는 것이 없습니다.</p>')
      + '<p class="cn">기록부는 이 종목 한 곳의 10년 표본이고, 닮은 장면은 가격 모양만으로 쟀습니다. 실적·뉴스·금리는 들어 있지 않습니다.</p>';
    fl.forEach((s, i) => { const good = f => (f[1] >= 0) === (s.side === '매수');
      PL(q('.lm' + i), [{type: 'bar', x: s.all.map(f => f[0]), y: s.all.map(f => f[1]), marker: {color: s.all.map(f => good(f) ? UP : DN)}, hovertemplate: '%{x} %{y:+.1f}%<extra></extra>'}],
        {margin: {l: 36, r: 8, t: 4, b: 22}, xaxis: {type: 'date', fixedrange: true, gridcolor: GRID, tickfont: {size: 9}}, yaxis: {fixedrange: true, gridcolor: GRID, ticksuffix: '%', tickfont: {size: 9}}, bargap: .15}); });
    if (!quiet) box.scrollIntoView({behavior: 'smooth', block: 'start'});
  }
  // 첫 화면 Portfolio 판에서 누른 종목(#c4-티커)이 있으면 그 종목을 먼저
  const want = window.__ccWant && J.reps.find(x => String(x.t) === String(window.__ccWant) && !x.none);
  const first = want || J.reps.find(x => x.op && !x.none) || J.reps.find(x => !x.none && !x.short);
  if (first) show(first.t, !want);
};
