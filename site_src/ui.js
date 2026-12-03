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
  openMeet = function (i) {
    if (onHome()) return win("#m" + (i || 0), "tomsoo_meet");
    oMeet(i); title();
  };
  home = function () {                     // 새 창에서 '닫기'는 창을 닫음
    if (window.opener && !window.opener.closed) { window.close(); return; }
    oHome(); title();
  };
  // 주소(#c3, #m0)로 바로 열린 창은 닫기 단추가 새 동작을 쓰도록 다시 그림
  const h = location.hash;
  if (/^#c\d$/.test(h)) oCenter(+h[2]);
  else if (/^#m\d$/.test(h)) oMeet(+h[2]);
  else if (h === "#meet") oMeet(0);
  title();
  document.querySelectorAll("#home .c[data-open] .head .mini").forEach(m => { m.textContent = "Open ↗"; });
})();
