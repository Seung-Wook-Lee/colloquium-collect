// 예즈추 부장 산업분석 보고의 그래프 (대표님 12/26). 숫자는 페르소나/산업분석/예즈추/보고.py가 넘김. 커서를 대면 날짜와 값이 그래프 위 한 줄에 나옴
window.industryDraw = function (root) {
  const D = JSON.parse(root.querySelector(".yzd").textContent), C = ["#2b2c28", "#a9aaa3"], GRID = "#e4e4df";
  const T = s => new Date(s).getTime();
  const el = (p, t, a, x) => { const e = document.createElementNS("http://www.w3.org/2000/svg", t); for (const k in a) e.setAttribute(k, a[k]); if (x != null) e.textContent = x; p.appendChild(e); return e; };
  const frame = (box, H) => {
    box.innerHTML = "<div class='rd'></div>";
    const W = box.clientWidth || 400;
    return [box.firstChild, el(box, "svg", {viewBox: `0 0 ${W} ${H}`, height: H}), W];
  };
  const date = (s, m) => { const [y, a, b] = s.split("-"); return `${y}년 ${+a}월` + (m ? "" : ` ${+b}일`); };
  const num = (v, u) => u ? v.toFixed(1) + u : v >= 1000 ? Math.round(v).toLocaleString("en-US") : v.toFixed(v < 100 ? 1 : 0);

  function line(box, o) {
    const H = o.h, L = 40, R = o.end ? 46 : 8, B = 20, U = 16, S = o.s, [rd, s, W] = frame(box, H);
    const all = S.flatMap(z => z.d.map(p => p[1])), x0 = T(S[0].d[0][0]), x1 = T(S[0].d.at(-1)[0]), f = o.log ? Math.log : v => v;
    let lo = Math.min(...all), hi = Math.max(...all) * 1.08;
    lo = o.log ? lo * .95 : Math.min(0, lo);
    const X = d => L + (T(d) - x0) / (x1 - x0) * (W - L - R), Y = v => H - B - (f(v) - f(lo)) / (f(hi) - f(lo)) * (H - B - U);
    let tk = [50, 100, 200, 400, 800, 1600, 3200].filter(v => v >= lo && v <= hi);
    if (!o.log) {
      const r = (hi - lo) / 4, m = 10 ** Math.floor(Math.log10(r)), q = [1, 2, 5, 10].find(k => k * m >= r) * m;
      tk = []; for (let v = Math.ceil(lo / q) * q; v <= hi; v += q) tk.push(+v.toFixed(6));
    }
    tk.forEach(v => { el(s, "line", {x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: GRID}); el(s, "text", {x: L - 6, y: Y(v) + 4, "text-anchor": "end"}, v.toLocaleString("en-US") + (o.u || "")); });
    const y0 = +S[0].d[0][0].slice(0, 4), y1 = +S[0].d.at(-1)[0].slice(0, 4), step = y1 - y0 > 8 ? 5 : 1;   // 날짜 칸: 길면 5년, 짧으면 반년마다
    for (let y = y0; y <= y1; y++) for (const m of step > 1 ? ["01"] : ["01", "07"]) {
      const d = `${y}-${m}-01`; if (y % step || (y1 - y0 > 2 && m == "07") || T(d) < x0 || T(d) > x1 || X(d) > W - R - 14) continue;
      el(s, "text", {x: X(d), y: H - 4, "text-anchor": "middle"}, `${String(y).slice(2)}.${+m}`);
    }
    S.slice().reverse().forEach(z => el(s, "path", {d: "M" + z.d.map(p => X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("L"), fill: "none", stroke: C[z.c], "stroke-width": 1.8, "stroke-linejoin": "round"}));
    (o.marks || []).forEach(([i, d, t, a]) => {
      const p = S[i].d.find(z => z[0] >= d); if (!p) return;
      el(s, "circle", {cx: X(p[0]), cy: Y(p[1]), r: 4, fill: C[S[i].c], stroke: "#fff", "stroke-width": 2});
      if (H > 180) el(s, "text", {x: X(p[0]), y: Y(p[1]) - 9, "text-anchor": a || "middle"}, t || `${+d.slice(5, 7)}월 ${+d.slice(8)}일`);
    });
    if (o.end) { const p = S[0].d.at(-1); el(s, "circle", {cx: X(p[0]), cy: Y(p[1]), r: 4, fill: C[0], stroke: "#fff", "stroke-width": 2}); el(s, "text", {x: X(p[0]) + 8, y: Y(p[1]) + 4}, (p[1] > 0 ? "+" : "") + p[1].toFixed(Math.abs(p[1]) < 30 ? 1 : 0) + "%"); }
    const v = el(s, "line", {y1: U, y2: H - B, stroke: C[1], opacity: 0}), dots = S.map(z => el(s, "circle", {r: 3.5, fill: C[z.c], stroke: "#fff", "stroke-width": 1.5, opacity: 0}));
    const show = (d, on) => {
      rd.innerHTML = date(d, o.mon) + S.map((z, i) => {
        const p = z.d.find(k => k[0] === d);
        if (p) { dots[i].setAttribute("cx", X(d)); dots[i].setAttribute("cy", Y(p[1])); }
        dots[i].setAttribute("opacity", on && p ? 1 : 0);
        return `<span>${z.n}<b>${p ? num(p[1], o.u) : "-"}</b></span>`;
      }).join("");
      v.setAttribute("x1", X(d)); v.setAttribute("x2", X(d)); v.setAttribute("opacity", on);
    };
    const last = S[0].d.at(-1)[0]; show(last, 0);
    s.onpointermove = e => {
      const t = x0 + (e.clientX - s.getBoundingClientRect().left - L) / (W - L - R) * (x1 - x0);
      show(S[0].d.reduce((a, p) => Math.abs(T(p[0]) - t) < Math.abs(T(a) - t) ? p[0] : a, last), 1);
    };
    s.onpointerleave = () => show(last, 0);
  }

  function bar(box, o) {
    const H = o.h, B = 20, U = 18, d = o.s[0].d, n = d.length, [rd, s, W] = frame(box, H), hi = Math.max(...d.map(p => p[1])), w = W / n;
    const q = p => [p[0].slice(0, 4), o.mon ? +p[0].slice(5, 7) : Math.ceil(+p[0].slice(5, 7) / 3)], show = p => { const [y, k] = q(p); rd.innerHTML = `${y}년 ${k}${o.mon ? "월" : "분기"}<span><b>${num(p[1])}</b></span>`; };   // mon: 달마다 막대
    show(d[n - 1]);
    d.forEach((p, i) => {
      const h = p[1] / hi * (H - B - U), b = Math.min(24, w - 4), x = i * w + (w - b) / 2, y = H - B - h, [yy, k] = q(p), t = o.mon ? k == 1 || i == n - 1 : (n - 1 - i) % 4 == 0;
      el(s, "path", {d: `M${x} ${H - B}V${y + 4}Q${x} ${y} ${x + 4} ${y}H${x + b - 4}Q${x + b} ${y} ${x + b} ${y + 4}V${H - B}Z`, fill: C[i == n - 1 ? 0 : 1]});
      if (t && (!o.mon || i == n - 1)) el(s, "text", {x: x + b / 2, y: y - 6, "text-anchor": "middle"}, Math.round(p[1]).toLocaleString("en-US"));
      if (t && (!o.mon || k == 1)) el(s, "text", {x: x + b / 2, y: H - 4, "text-anchor": "middle"}, o.mon ? yy : `${yy.slice(2)}.${k}Q`);
      const r = el(s, "rect", {x: i * w, y: 0, width: w, height: H, fill: "transparent"}); r.onpointerenter = () => show(p); r.onpointerleave = () => show(d[n - 1]);
    });
  }

  // 대화형 (대표님 12/26 23:42 "기업 보고서들을 모두 올려, 클릭하면 대화형"): 기업을 고르면 그 보고가 대화 안에 펼쳐짐
  const pages = [...root.querySelectorAll(".pg")], {face, items} = JSON.parse(root.querySelector(".yzl").textContent), log = root.querySelector(".log");
  const shown = [];   // 대화에 펼친 보고 [상자, 보고 번호] (창 크기가 바뀌면 다시 그림)
  const drawPg = (pg, i) => pg.querySelectorAll(".ch").forEach(b => { const o = D[i][+b.dataset.c]; (o.k == "bar" ? bar : line)(b, o); });
  const mk = (c, h, tag) => { const e = document.createElement(tag || "div"); if (c) e.className = c; if (h !== undefined) e.innerHTML = h; return e; };
  const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const down = e => e.scrollIntoView({block: "start", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth"});
  const me = t => { const r = mk("row me"); r.append(mk("tx", esc(t))); log.append(r); return r; };
  const say = html => {
    const r = mk("row"), b = mk("say"), av = mk("av");
    if (face) { const im = mk("", undefined, "img"); im.src = face; im.alt = ""; av.append(im); } else av.textContent = "葉";
    b.append(mk("nm", "예즈추(葉知秋) 부장"), mk("tx", html)); r.append(av, b); log.append(r); return b;
  };
  const board = b => {                    // 기업 버튼
    const o = mk("bd"), out = mk("out"); b.classList.add("wide");
    items.forEach(u => { const y = mk("", `${esc(u.n)} <i>${esc(u.t)}</i>`, "button"); y.onclick = () => { out.querySelectorAll(".on").forEach(z => z.classList.remove("on")); y.classList.add("on"); answer(u, me(u.n)); }; out.append(y); });
    o.append(out); b.append(o);
  };
  const answer = (u, from) => {
    const b = say(`${esc(u.n)} 산업 보고입니다.`); b.classList.add("wide");
    const box = mk("rp"); b.append(box);
    if (u.p !== undefined) {              // 표·그래프가 Run workflow 때마다 새로워지는 보고
      const pg = pages[u.p].cloneNode(true); pg.hidden = false; box.append(pg); shown.push([pg, u.p]); drawPg(pg, u.p);
    } else {                              // 시안 보고: 액자 안에 그대로 (글씨·그래프가 홈페이지 모양과 섞이지 않게)
      const f = mk("", undefined, "iframe"); f.title = `${u.n} 산업 보고`; f.srcdoc = u.h; f.loading = "lazy";
      const fit = () => { try { f.style.height = f.contentDocument.documentElement.scrollHeight + "px"; } catch (e) { f.style.height = "1600px"; } };
      f.onload = () => { fit(); setTimeout(fit, 400); new ResizeObserver(fit).observe(f.contentDocument.body); };
      box.append(f);
    }
    board(say("다른 기업도 보시겠습니까?")); down(from);
  };
  const nz = s => s.toLowerCase().replace(/\s+/g, "");
  const find = t => { const z = nz(t); return items.filter(u => [u.n, u.t, ...u.a].some(k => z.includes(nz(k)) || nz(k).includes(z))); };
  const f = mk("", '<input autocomplete="off" aria-label="기업 이름" placeholder="기업 이름이나 티커 (예: 테슬라, TSLA)"><button>보내기</button>', "form");
  f.onsubmit = e => {
    e.preventDefault();
    const q = f.querySelector("input"), t = q.value.trim(); if (!t) return;
    q.value = ""; const m = me(t), r = t.length > 1 ? find(t) : [];
    if (r.length == 1) answer(r[0], m);
    else { board(say(r.length ? "이 가운데 어느 기업입니까?" : "아직 보고가 없는 기업입니다. 아래에서 골라 주시겠습니까?")); down(m); }
  };
  root.append(f);
  board(say("어느 기업의 산업 보고를 보시겠습니까?"));
  let tm; window.addEventListener("resize", () => { clearTimeout(tm); tm = setTimeout(() => shown.forEach(([pg, i]) => drawPg(pg, i)), 150); });
};
