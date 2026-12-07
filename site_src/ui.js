// 잠근 묶음(content.enc.json)에 함께 실려 오는 화면 동작. 잠금 화면(site/index.html)을 다시 잠그지 않고 고칠 수 있음.
// 12/3 의장: 첫 화면에서 여는 모든 센터·Meeting Room·RedBricks·News Room은 각각 새 창(새 탭)으로.
(function () {
  if (window.__tsui) return;
  window.__tsui = 1;
  const EN = {1: "Market Center", 2: "Value Center", 3: "Chart Center", 4: "Flow Analysis Center", 5: "Quant Center", 6: "RedBricks", 7: "News Room"};
  const onHome = () => document.getElementById("home").classList.contains("on");
  const win = (h, name) => { const w = window.open(location.pathname + h, name); if (w) w.focus(); };
  const oCenter = openCenter, oMeet = openMeet, oHome = home;
  const title = () => {
    const h = location.hash;
    document.title = /^#c\d$/.test(h) ? `${EN[+h[2]] || "Center"} · Studio Tom & Soo`
      : /^#m\d$|^#meet$/.test(h) ? "Meeting Room · Studio Tom & Soo" : "Studio Tom & Soo Daily Meeting";
  };
  openCenter = function (n) {             // 첫 화면에서 누르면 새 창, 그 창 안에서는 그대로
    if (onHome()) return win("#c" + n, "tomsoo_c" + n);
    oCenter(n); title();
  };
  // 회의 원고(센터별 발언·질문)를 Meeting Room의 그 센터 보고서 위에 (12/4 의장 "이건 미팅룸에 넣으시죠")
  const script = () => {
    const S = D.meeting && D.meeting.script, c = D.reports.centers[REP];
    const at = document.querySelector("#meet .pills");
    if (!S || !c || !at || !S[String(c.no)]) return;
    at.insertAdjacentHTML("afterend", S[String(c.no)]);
  };
  openMeet = function (i) {
    if (onHome()) return win("#m" + (i || 0), "tomsoo_meet");
    oMeet(i); script(); title();
  };
  home = function () {                     // 새 창에서 '닫기'는 창을 닫음
    if (window.opener && !window.opener.closed) { window.close(); return; }
    oHome(); title();
  };
  // 주소(#c3, #m0)로 바로 열린 창은 닫기 단추가 새 동작을 쓰도록 다시 그림
  const h = location.hash;
  if (/^#c\d$/.test(h)) oCenter(+h[2]);
  else if (/^#m\d$/.test(h)) { oMeet(+h[2]); script(); }
  else if (h === "#meet") { oMeet(0); script(); }
  title();

  // ---- 차트센터 가격 그래프: 작은 그래프를 누르면 큰 그래프 새 창(#g종목) (12/3 의장) ----
  document.body.addEventListener("click", e => {
    const g = e.target.closest("[data-g]");
    if (g) win("#g" + encodeURIComponent(g.dataset.g), "tomsoo_g_" + g.dataset.g);
  });
  document.body.addEventListener("keydown", e => {
    const g = e.target.closest && e.target.closest("[data-g]");
    if (g && e.key === "Enter") win("#g" + encodeURIComponent(g.dataset.g), "tomsoo_g_" + g.dataset.g);
  });
  function pxdata() {
    const doc = new DOMParser().parseFromString(D.meeting.sections["3"] || "", "text/html");
    const el = doc.getElementById("pxdata");
    return el ? JSON.parse(el.textContent) : null;
  }
  const sma = (a, n) => a.map((_, i) => {
    if (i < n - 1) return null;
    let s = 0, k = 0;
    for (let j = i - n + 1; j <= i; j++) if (a[j] != null) { s += a[j]; k++; }
    return k === n ? s / n : null;
  });
  function bigChart(t) {
    const X = pxdata(), s = X && X.s[t], c = document.getElementById("center");
    c.innerHTML = "";
    const bar = document.createElement("div"); bar.className = "bar";
    const cl = document.createElement("button"); cl.className = "close"; cl.textContent = "← 창 닫기"; cl.onclick = () => home();
    bar.append(cl);
    c.append(bar);
    if (!s) { c.insertAdjacentHTML("beforeend", "<p class='msg'>이 종목 그래프 자료가 없습니다.</p>"); show("center"); return; }
    document.title = `${s.n} · Chart Center`;
    // 빈 날(휴장) 줄을 빼고 이어 그림
    const d0 = X.dates[s.m], keep = s.c.map((v, i) => v == null ? -1 : i).filter(i => i >= 0);
    const x = keep.map(i => d0[i]), y = keep.map(i => s.c[i]);
    const [a, b] = X.ma[s.m], ma1 = sma(y, a), ma2 = sma(y, b);
    const h = document.createElement("h3"); h.textContent = `${s.n} (${t})`; h.style.margin = "4px 0 2px";
    const note = document.createElement("div"); note.className = "msg";
    note.textContent = `일봉 종가 · 마지막 ${x[x.length - 1]} · 이동평균 ${a}일선(주황) · ${b}일선(보라)` + (s.m === "kr" ? " — 한국 기준" : " — 미국 기준");
    const P = {"1년": 12, "3년": 36, "5년": 60, "10년": 120};
    let cur = "3년";
    const el = document.createElement("div"); el.style.height = "min(78vh, 760px)";
    const segw = seg(Object.keys(P), cur, o => { cur = o; draw2(); });
    c.append(h, note, segw, el);
    show("center");
    function draw2() {
      const last = Date.parse(x[x.length - 1] + "T00:00:00Z"), dd = new Date(last); dd.setUTCMonth(dd.getUTCMonth() - P[cur]);
      const from = dd.toISOString().slice(0, 10);
      const i0 = Math.max(0, x.findIndex(v => v >= from));
      const vis = [].concat(y.slice(i0), ma1.slice(i0), ma2.slice(i0)).filter(v => v != null);
      const lo = Math.min(...vis), hi = Math.max(...vis), pd = (hi - lo) * 0.05 || 1;
      const up = y[y.length - 1] >= y[i0];
      const L = (yy, nm, col, w) => ({x, y: yy, name: nm, mode: "lines", line: {color: col, width: w},
        hovertemplate: "%{x|%Y-%m-%d}  %{y:,.2f}<extra>" + nm + "</extra>"});
      Plotly.react(el, [L(ma1, `${a}일선`, "#f59e0b", 1.3), L(ma2, `${b}일선`, "#7c3aed", 1.3), L(y, "종가", up ? "#e0313b" : "#1f5fd6", 2)], {
        margin: {l: 10, r: 10, t: 10, b: 30}, paper_bgcolor: "#fff", plot_bgcolor: "#fff", hovermode: "x unified", dragmode: false,
        showlegend: true, legend: {orientation: "h", y: 1.04, x: 0, font: {size: 17}},
        font: {family: "Noto Sans KR, sans-serif", size: 17},
        xaxis: {range: [from, x[x.length - 1]], showgrid: true, gridcolor: "#eef0f3", fixedrange: true, automargin: true},
        yaxis: {range: [lo - pd, hi + pd], side: "right", showgrid: true, gridcolor: "#eef0f3", fixedrange: true, automargin: true}
      }, {displayModeBar: false, responsive: true});
    }
    draw2();
  }
  if (/^#g/.test(h)) bigChart(decodeURIComponent(h.slice(2)));
  // ---- 퀀트센터 '종목 넣기': 이름·티커를 넣으면 22개 모델 판정과 뜻이 바로 (12/4 의장) ----
  let QD = null;
  const qdata = () => {
    if (QD) return QD;
    const el = document.getElementById("qdata");
    if (el) QD = JSON.parse(el.textContent);
    return QD;
  };
  const esc = v => String(v == null ? "" : v).replace(/[&<>"']/g, ch => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[ch]));
  function qfind(q) {
    const X = qdata(), out = document.getElementById("qfind-out");
    if (!X || !out) return;
    q = q.trim();
    if (!q) { out.innerHTML = ""; return; }
    const Q = q.toUpperCase(), S = X.s, keys = Object.keys(S);
    const m = n => n.toUpperCase();
    let t = keys.find(k => m(k) === Q || m(S[k].n) === Q || S[k].k.some(c => m(c) === Q))
      || keys.find(k => m(k).split(".")[0] === Q)
      || keys.find(k => S[k].n.includes(q));
    if (!t) { out.innerHTML = "<p class='msg'>유니버스에 없는 종목입니다: " + esc(q) + "</p>"; return; }
    const s = S[t], col = s.m === "한국" ? 4 : 3;
    let nb = 0, ns = 0, nn = 0, rows = "";
    X.q.forEach(([no, name, rule, pu, pk, kind]) => {
      const p = col === 4 ? pk : pu, j = s.j[no];
      const v = j ? j[0] : "자료 없음", cls = v === "매수" ? "b" : v === "매도" ? "s" : j ? "n" : "x";
      if (v === "매수") nb++; if (v === "매도") ns++; if (v === "중립") nn++;
      rows += `<tr><td class='nm l'>${esc(name)}</td><td class='${cls}'>${esc(v)}</td><td class='l'>${esc(j ? j[1] : "")}</td>`
        + `<td><span class='${parseFloat(p) > 50 ? "pass" : "fail"}'>${esc(p)}</span></td>`
        + `<td class='l'>${esc(rule)}<br><span class='n'>${esc(kind)}</span></td></tr>`;
    });
    out.innerHTML = `<div style='font-size:1.15em;margin:6px 0'><b>${esc(s.n)}</b> (${esc(t)}, ${esc(s.m)}, 기준일 ${esc(s.d)}) — `
      + `<span class='b' style='color:#d61f2c;font-weight:700'>매수 ${nb}</span> · <span style='color:#1f5fd6;font-weight:700'>매도 ${ns}</span> · 중립 ${nn}</div>`
      + "<div id='qfind-g' style='height:min(52vh,460px);margin:6px 0 12px'></div>"
      + "<div style='overflow-x:auto'><table class='qt'><tr><th>모델</th><th>판정</th><th>근거</th><th>적중률(2019년 이후)</th><th>뜻</th></tr>"
      + rows + "</table></div>";
    qchart(t, s);
  }
  // 주가(왼쪽 축)와 EPS 최근 4분기 합(오른쪽 축) 5년을 겹쳐 그림 (12/4 의장: twinx)
  function qchart(t, s) {
    const el = document.getElementById("qfind-g"), g = (qdata().g || {})[t];
    if (!el) return;
    if (!g || !g.p.length || typeof Plotly === "undefined") { el.style.height = "auto"; el.innerHTML = "<p class='msg'>그래프 자료가 없습니다.</p>"; return; }
    const tr = [], B = g.b;
    if (B) {   // 주가 축 띠: 예측구간(넓음) → 신뢰구간(좁음) → 회귀선
      const band = (lo, hi, nm, col) => [
        {x: B.x, y: lo, mode: "lines", line: {width: 0}, showlegend: false, hoverinfo: "skip"},
        {x: B.x, y: hi, mode: "lines", line: {width: 0}, fill: "tonexty", fillcolor: col, name: nm,
         hovertemplate: "%{x|%Y-%m-%d}  %{y:,.2f}<extra>" + nm + " 위</extra>"}];
      tr.push(...band(B.pl, B.pu, "95% 예측구간", "rgba(245,158,11,0.16)"), ...band(B.cl, B.cu, "95% 신뢰구간", "rgba(245,158,11,0.42)"),
        {x: B.x, y: B.fit, name: `EPS로 본 주가(회귀선, R² ${B.r2})`, mode: "lines", line: {color: "#b45309", width: 1.5, dash: "dot"},
         hovertemplate: "%{x|%Y-%m-%d}  %{y:,.2f}<extra>회귀선</extra>"});
    }
    tr.push({x: g.p.map(r => r[0]), y: g.p.map(r => r[1]), name: "주가(주간 종가, 왼쪽)", mode: "lines",
                 line: {color: "#1f2937", width: 2}, hovertemplate: "%{x|%Y-%m-%d}  %{y:,.2f}<extra>주가</extra>"});
    if (g.e.length) tr.push({x: g.e.map(r => r[0]), y: g.e.map(r => r[1]), name: "EPS 최근 4분기 합(오른쪽)", yaxis: "y2",
                 mode: "lines+markers", line: {color: "#e0313b", width: 2.5, shape: "hv"}, marker: {size: 6},
                 hovertemplate: "%{x|%Y-%m-%d}  %{y:,.2f}<extra>EPS</extra>"});
    Plotly.react(el, tr, {
      title: {text: `${s.n} 주가와 EPS 5년` + (g.e.length ? "" : " (EPS 자료 없음)"), x: 0, font: {size: 18}},
      annotations: g.loss ? [{text: "🔥 적자 기업 🔥<br><span style='font-size:15px'>벌어야 띠를 그려 드립니다 💸</span>", xref: "paper", yref: "paper",
        x: 0.5, y: 0.55, showarrow: false, font: {size: 34, color: "#e0313b"}, bgcolor: "rgba(255,255,255,0.75)", bordercolor: "#e0313b",
        borderwidth: 2, borderpad: 10, textangle: -8}] : [],
      margin: {l: 10, r: 10, t: 44, b: 30}, paper_bgcolor: "#fff", plot_bgcolor: "#fbfbfd", hovermode: "x unified", dragmode: false,
      showlegend: true, legend: {orientation: "h", y: -0.12, x: 0, font: {size: 15}}, font: {family: "Noto Sans KR, sans-serif", size: 15},
      xaxis: {showgrid: true, gridcolor: "#eef0f3", fixedrange: true},
      yaxis: {title: {text: "주가"}, showgrid: true, gridcolor: "#eef0f3", fixedrange: true, automargin: true},
      yaxis2: {title: {text: "EPS", font: {color: "#e0313b"}}, tickfont: {color: "#e0313b"}, overlaying: "y", side: "right",
               showgrid: false, fixedrange: true, automargin: true, zeroline: true}
    }, {displayModeBar: false, responsive: true});
  }
  document.body.addEventListener("focusin", e => {
    if (e.target.id !== "qfind") return;
    const X = qdata(), dl = document.getElementById("qfind-l");
    if (X && dl && !dl.children.length)
      dl.innerHTML = Object.keys(X.s).map(k => `<option value="${esc(X.s[k].m === "한국" ? X.s[k].n : k)}">${esc(X.s[k].n)} ${esc(k)}</option>`).join("");
  });
  document.body.addEventListener("input", e => { if (e.target.id === "qfind") qfind(e.target.value); });
  document.body.addEventListener("keydown", e => { if (e.target.id === "qfind" && e.key === "Enter") qfind(e.target.value); });
  document.querySelectorAll("#home .c[data-open] .head .mini").forEach(m => { m.textContent = "Open ↗"; });
})();
