// 잠근 묶음(content.enc.json)에 함께 실려 오는 화면 동작. 잠금 화면(site/index.html)을 다시 잠그지 않고 고칠 수 있음.
// 12/3 의장: 첫 화면에서 여는 모든 센터·Meeting Room·RedBricks·News Room은 각각 새 창(새 탭)으로.
(function () {
  if (window.__tsui) return;
  window.__tsui = 1;
  const EN = {1: "Market Center", 2: "Value Center", 3: "Chart Center", 4: "Quant Center"};   // 수급 센터는 마켓 센터에 합침 (12/20)
  const onHome = () => document.getElementById("home").classList.contains("on");
  const win = (h, name) => { const w = window.open(location.pathname + h, name); if (w) w.focus(); };
  const oCenter = openCenter, oMeet = openMeet, oHome = home;
  const title = () => {
    const h = location.hash;
    document.title = /^#c\d(-.+)?$/.test(h) ? `${EN[+h[2]] || "Center"} · Studio Tom & Soo`
      : /^#m\d$|^#meet$/.test(h) ? "Meeting Room · Studio Tom & Soo" : "Studio Tom & Soo";
    // 위·아래 '닫기 (첫 화면으로)' 글자를 화살표 그림 + Back으로 (대표님 12/26)
    document.querySelectorAll("button.close").forEach(b => { b.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M13 8H3.5M7.5 3.8 3.3 8l4.2 4.2"/></svg>Back'; });
  };
  // Chart Center 그래프: 센터를 열 때 그래프 라이브러리를 한 번 싣고 그림 (12/14)
  const charts = () => {
    if (!document.querySelector("#cc,.lw") || !D.ui.lwc) return;
    if (!window.LightweightCharts) { const s = document.createElement("script"); s.textContent = D.ui.lwc; document.head.appendChild(s); }
    if (!window.ccDraw) new Function(D.ui.chart)();
    const cc = document.getElementById("cc"), dd = document.getElementById("ccdata");
    if (cc && dd && !cc.dataset.on) { cc.dataset.on = 1; window.ccDraw(cc, JSON.parse(dd.textContent)); }
    if (window.lwDraw) document.querySelectorAll(".lw:not([data-on])").forEach(el => { el.dataset.on = 1; window.lwDraw(el); });
  };
  // 차트 센터 종목 보고서: 그래프 라이브러리를 실은 뒤 ui/chartcenter.js로 그림
  const chartCenter = n => {
    // 센터 머리 번호를 새 순서로 (시장 → 기업 가치 → 차트 → 퀀트, 수급은 12/20 마켓에 합침). 첫 화면 틀은 옛 이름을 갖고 있어 여기서 덮어씀
    const h = document.querySelector("#center h3"); if (h && EN[n]) h.textContent = `${n}. ${EN[n]}`;
    if (n != 3) return;   // 차트 센터(3번)에서만
    const el = document.getElementById("chartcenter"), dd = document.getElementById("chartcenterdata");
    if (!el || !dd || el.dataset.on || !D.ui.lwc || !D.ui.chartcenter) return;
    if (!window.LightweightCharts) { const s = document.createElement("script"); s.textContent = D.ui.lwc; document.head.appendChild(s); }
    if (!window.chartCenterDraw) new Function(D.ui.chartcenter)();
    el.dataset.on = 1; window.chartCenterDraw(el, JSON.parse(dd.textContent));
  };
  // 예즈추 부장 산업분석 보고: 그래프는 ui/industry.js (대표님 12/26)
  const industry = () => {
    const el = document.querySelector("#center .yz"); if (!el || el.dataset.on) return;
    if (!window.industryDraw) new Function(D.ui.industry)();
    el.dataset.on = 1; window.industryDraw(el);
  };
  // 표 정렬 (대표님 12/15 15:45 "솔팅이 되어야지"): 머리 칸을 누르면 큰 값부터, 한 번 더 누르면 작은 값부터. 빈 칸(—)은 늘 맨 아래
  const sortable = () => document.querySelectorAll("table.t:not([data-s])").forEach(t => {
    t.dataset.s = 1;
    const ths = t.querySelectorAll("thead th"), tb = t.tBodies[0]; if (!tb) return;
    ths.forEach((th, i) => th.onclick = () => {
      const asc = th.classList.contains("s") && !th.classList.contains("a");
      ths.forEach(h => h.classList.remove("s", "a")); th.classList.add("s"); if (asc) th.classList.add("a");
      const key = r => { const c = r.cells[i]; return c && c.dataset.v !== undefined ? +c.dataset.v : (c && !c.querySelector(".na") ? c.textContent.trim() : null); };
      const rows = [...tb.rows].filter(r => !r.classList.contains("dt"));   // 펼친 표 줄은 제 기업 줄을 따라감
      const sub = new Map(rows.map(r => [r, r.nextElementSibling && r.nextElementSibling.classList.contains("dt") ? r.nextElementSibling : null]));
      rows.sort((x, y) => { const a = key(x), b = key(y);
        if (a === null) return 1; if (b === null) return -1;
        const d = typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b), "ko");
        return asc ? d : -d; }).forEach(r => { tb.appendChild(r); if (sub.get(r)) tb.appendChild(sub.get(r)); });
    });
    tb.querySelectorAll(":scope > tr.rw").forEach(r => r.onclick = () => {   // 기업을 누르면 모든 값 표 (대표님 12/15 21:44)
      const d = r.nextElementSibling; if (!d || !d.classList.contains("dt")) return;
      d.hidden = !d.hidden; r.classList.toggle("op", !d.hidden);
    });
  });
  // 밸류 센터: 대화로 종목을 고르면 가치 평가를 보여 줌 (대표님 12/26). 답은 ValueCenter.py가 미리 만든 조각(A), 종목 목록은 U
  const valueChat = () => {
    const root = document.querySelector("#center .vc"); if (!root || root.dataset.on) return;
    root.dataset.on = 1;
    const {A, U} = JSON.parse(root.querySelector(".vcd").textContent), log = root.querySelector(".log");
    const el = (c, h, tag) => { const e = document.createElement(tag || "div"); e.className = c; if (h !== undefined) e.innerHTML = h; return e; };
    const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
    const down = e => e.scrollIntoView({block: "start", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth"});
    const me = t => { const r = el("row me"); r.append(el("tx", esc(t))); log.append(r); return r; };
    const say = html => { const r = el("row"), b = el("say"); b.append(el("nm", "Value Center"), el("tx", html)); r.append(el("av", "V"), b); log.append(r); return b; };
    const pick = (box, x) => { box.querySelectorAll(".on").forEach(z => z.classList.remove("on")); x.classList.add("on"); };
    const board = b => {                    // 미국/한국 → 주식/ETF
      const o = el("bd"), t = el("tree");
      for (const [m, w] of [["US", "미국"], ["KR", "한국"]]) {
        const d = el("sd", w), g = el("kk");
        for (const [k, kw] of [["S", "주식"], ["E", "ETF"]]) {
          const x = el("", kw, "button");
          x.onclick = () => { pick(t, x); names(U.filter(u => u.m == m && u.k == k), `${w} ${kw}${k == "S" ? "을" : "를"} 선택하셨습니다.<br>아래 종목 가운데 선택해주세요.`, me(`${w} ${kw}`)); };
          g.append(x);
        }
        d.append(el("br"), g); t.append(d);
      }
      o.append(t); b.append(o);
    };
    const names = (us, msg, from) => {      // 종목 고르기
      const b = say(msg), o = el("bd open"), out = el("out"); b.classList.add("wide");
      us.forEach(u => { const y = el("", `${esc(u.n)} <i>(${u.t})</i>`, "button"); y.onclick = () => { pick(out, y); answer(u, me(`${u.n} (${u.t})`)); }; out.append(y); });
      o.append(out); b.append(o); down(from);
    };
    const answer = (u, from) => {
      const [head, red, html, note] = A[u.t], b = say(`${esc(u.n)} (${u.t}) 분석 결과입니다.`); b.classList.add("wide", "ans");
      b.insertAdjacentHTML("beforeend", `<div class="hd"><b>${esc(u.n)}<small>${u.t}</small></b><p>${head}${red ? '<br><span class="red">붉은 글씨: 이 기업에서 먼저 볼 지표</span>' : ""}</p></div>${html}<p class="foot">${note}</p>`);
      board(say("다른 종목도 보시겠습니까?")); down(from);
    };
    const nz = s => s.toLowerCase().replace(/\s+/g, ""), keys = u => [u.t, u.n, ...u.a];
    const find = t => {                     // 쓴 글에서 종목 찾기: 이름·티커·다른 이름, 가장 길게 맞는 것
      const z = nz(t), w = t.toLowerCase().split(/[^a-z0-9]+/), hit = [];
      for (const u of U) for (const k of keys(u)) { const n = nz(k); if (/^[a-z0-9]+$/.test(n) ? w.includes(n) : z.includes(n)) hit.push([u, n]); }
      const best = [...new Set(hit.filter(([, n]) => !hit.some(([, o]) => o !== n && o.includes(n))).map(x => x[0]))];
      if (best.length) return best;
      const s = z.replace(/(어때|분석|전망|해줘|은|는|\?)+$/, "");
      return s.length > 1 ? U.filter(u => keys(u).some(k => nz(k).includes(s))) : [];
    };
    const f = el("", '<input autocomplete="off" aria-label="종목 이름" placeholder="종목 이름이나 티커 (예: 브로드컴, AVGO)"><button>보내기</button>', "form");
    f.onsubmit = e => {
      e.preventDefault();
      const q = f.querySelector("input"), t = q.value.trim(); if (!t) return;
      q.value = ""; const m = me(t), r = find(t);
      if (r.length == 1) answer(r[0], m);
      else if (r.length) names(r, "이 가운데 어느 종목입니까?", m);
      else { board(say("우리 유니버스에서 찾지 못했습니다. 아래에서 골라 주시겠습니까?")); down(m); }
    };
    root.append(f);
    board(say("어느 종목을 분석해드릴까요?"));
  };
  openCenter = function (n) {             // 첫 화면에서 누르면 새 창, 그 창 안에서는 그대로
    if (onHome()) return win("#c" + n, "tomsoo_c" + n);
    oCenter(n); title(); charts(); chartCenter(n); sortable(); valueChat(); industry();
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
  // 첫 화면 Portfolio 판에서 종목을 누르면 #c3-티커 로 열림 → 차트 센터가 그 종목 보고서를 먼저 보여 줌 (대표님 12/18)
  const hc = h.match(/^#c(\d)-(.+)$/);
  if (hc) { window.__ccWant = decodeURIComponent(hc[2]); oCenter(+hc[1]); charts(); chartCenter(+hc[1]); sortable(); valueChat(); industry(); }
  else if (/^#c\d$/.test(h)) { oCenter(+h[2]); charts(); chartCenter(+h[2]); sortable(); valueChat(); industry(); }
  else if (/^#m\d$/.test(h)) { oMeet(+h[2]); script(); }
  else if (h === "#meet") { oMeet(0); script(); }
  title();
  // 첫 화면 Portfolio 판: 단추로 포트폴리오 바꾸기, 종목 이름 누르면 새 창으로 차트 센터 그 종목
  document.addEventListener("click", e => {
    const b = e.target.closest("#home .pf .pft button[data-pf]");
    if (b) { const pf = b.closest(".pf"); pf.querySelectorAll("[data-pf]").forEach(x => x.classList.toggle("on", x.dataset.pf === b.dataset.pf)); return; }
    const t = e.target.closest("#home .pf li[data-t]");
    if (t && !t.classList.contains("x")) win("#c3-" + encodeURIComponent(t.dataset.t), "tomsoo_c3_" + t.dataset.t);
  });
  // 첫 화면 짜임은 page.home()이 다 만든다. 잠금 화면 뼈대가 따로 붙이는 'Meeting Room' 단추 줄(.links)은 첫 화면 판 안 Enter와 겹치므로 지움 (12/16).
  document.querySelectorAll(".links").forEach(x => x.remove());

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
      + "<div style='overflow-x:auto'><table class='qt'><tr><th>모델</th><th>판정</th><th>근거</th><th>승률(2019년 이후)</th><th>뜻</th></tr>"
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

  // ---- 마켓 센터 그래프: 커서(휴대폰은 손가락)를 대면 세로선과 날짜·값·옅은 선 지수 값 (대표님 12/22 01:06) ----
  const mcd = sv => {
    if (sv._d) return sv._d;
    const t0 = new Date(sv.dataset.t0 + "T00:00:00Z"), dd = sv.dataset.dd.split(","), d = [];
    let t = t0.getTime();
    dd.forEach(x => { t += (+x) * 864e5; d.push(new Date(t).toISOString().slice(0, 10)); });
    return (sv._d = {d, v: sv.dataset.v.split(","), m: sv.dataset.m ? sv.dataset.m.split(",") : null, o: sv.dataset.o ? sv.dataset.o.split(",") : null});
  };
  const mcf = (v, k, sg) => { const n = +v; return (sg && n > 0 ? "+" : "") + n.toLocaleString("en-US", {minimumFractionDigits: k, maximumFractionDigits: k}); };
  const mcmove = e => {
    const gr = e.target.closest && e.target.closest(".mc .gr"), sv = gr && gr.querySelector("svg[data-v]");
    if (!sv) return;
    const D = mcd(sv), r = sv.getBoundingClientRect(), n = D.v.length;
    const i = Math.max(0, Math.min(n - 1, Math.round((e.clientX - r.left) / r.width * (n - 1))));
    let vl = gr.querySelector(".vl"), tip = gr.querySelector(".tip");
    if (!vl) { vl = document.createElement("div"); vl.className = "vl"; tip = document.createElement("div"); tip.className = "tip"; gr.append(vl, tip); }
    const x = i / Math.max(n - 1, 1) * r.width, ds = sv.dataset;
    let s = D.d[i] + " · " + esc(ds.n) + " " + mcf(D.v[i], +ds.k, ds.s) + esc(ds.u);
    if (D.m && D.m[i] !== "") s += " · " + esc(ds.mn) + " " + mcf(D.m[i], +ds.k);
    if (D.o && D.o[i] !== "") s += " · " + esc(ds.on) + " " + mcf(D.o[i], 0);
    tip.innerHTML = s; vl.style.display = tip.style.display = "block"; vl.style.left = x + "px";
    tip.style.left = Math.max(0, Math.min(r.width - tip.offsetWidth, x + 10 + tip.offsetWidth > r.width ? x - tip.offsetWidth - 10 : x + 10)) + "px";
  };
  document.addEventListener("pointermove", mcmove);
  document.addEventListener("pointerdown", mcmove);
  document.addEventListener("pointerout", e => {
    const gr = e.target.closest && e.target.closest(".mc .gr");
    if (gr && !gr.contains(e.relatedTarget)) gr.querySelectorAll(".vl,.tip").forEach(x => { x.style.display = "none"; });
  });
})();
