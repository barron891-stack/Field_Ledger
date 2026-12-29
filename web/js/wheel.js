(function () {
  const TABS = [
    { view: "dashboard", label: "DASHBOARD", color: "#1f8f56", icon: "dash" },
    { view: "logs", label: "LOG", color: "#8a6a22", icon: "log" },
    { view: "items", label: "ITEMS", color: "#245a8a", icon: "items" },
    { view: "skills", label: "SKILLS", color: "#6a4a9a", icon: "skills" },
    { view: "crafting", label: "CRAFTING", color: "#1f8f56", icon: "craft" },
    { view: "pokemon", label: "POKÉMON", color: "#1a7a62", icon: "pokemon" },
    { view: "shunting", label: "SHUNTING", color: "#8a6a22", icon: "shunt" },
    { view: "moves", label: "MOVES", color: "#245a8a", icon: "moves" },
    { view: "abilities", label: "ABILITIES", color: "#6a4a9a", icon: "abilities" },
    { view: "off", label: "OFF", color: "#8a3030", icon: "off", off: true },
  ];

  const ICONS = {
    dash: "M4 10.5 12 4l8 6.5V20H4z",
    log: "M6 5h12v14H6zM9 9h6M9 12h6M9 15h4",
    items: "M5 8h14v11H5zM8 8V6h8v2",
    skills: "M12 3.5 14.2 9H20l-4.6 3.4 1.8 5.6L12 14.8 6.8 18l1.8-5.6L4 9h5.8z",
    craft: "M7 17 17 7M14 7h3v3M8 14l-2 6 6-2",
    pokemon: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zm0 5.2a2.8 2.8 0 1 1 0 5.6 2.8 2.8 0 0 1 0-5.6zM4.4 12h4.2M15.4 12h4.2",
    shunt: "M12 4v4M12 16v4M4 12h4M16 12h4M7 7l2.2 2.2M14.8 14.8 17 17M17 7l-2.2 2.2M9.2 14.8 7 17",
    moves: "M5 7h14M5 12h10M5 17h14",
    abilities: "M12 4c3 3 6 4.2 6 8a6 6 0 1 1-12 0c0-3.8 3-5 6-8z",
    off: "M12 4v8M8.2 6.4a7 7 0 1 0 7.6 0",
  };

  function polar(cx, cy, radius, angle) {
    const rad = ((angle - 90) * Math.PI) / 180;
    return [cx + radius * Math.cos(rad), cy + radius * Math.sin(rad)];
  }

  function slicePath(cx, cy, inner, outer, start, end) {
    const large = end - start > 180 ? 1 : 0;
    const [x1, y1] = polar(cx, cy, outer, start);
    const [x2, y2] = polar(cx, cy, outer, end);
    const [x3, y3] = polar(cx, cy, inner, end);
    const [x4, y4] = polar(cx, cy, inner, start);
    return `M ${x1} ${y1} A ${outer} ${outer} 0 ${large} 1 ${x2} ${y2} L ${x3} ${y3} A ${inner} ${inner} 0 ${large} 0 ${x4} ${y4} Z`;
  }

  function visibleTabs() {
    return TABS.slice();
  }

  function confirmOffMarkup() {
    return `
      <g class="wheel-confirm-off" data-wheel-confirm-off="1" tabindex="0" role="button" aria-label="Confirm Off">
        <rect x="154" y="198" width="192" height="104" rx="22"></rect>
        <text x="250" y="242">Confirm</text>
        <text x="250" y="280">Off</text>
      </g>
    `;
  }

  function render(host) {
    const tabs = visibleTabs();
    const confirmOff = host.dataset.confirmOff === "1";
    const cx = 250;
    const cy = 250;
    const outer = 232;
    const inner = 96;
    const step = 360 / tabs.length;
    const slices = tabs.map((tab, index) => {
      const start = index * step;
      const end = start + step;
      const mid = start + step / 2;
      const [tx, ty] = polar(cx, cy, 176, mid);
      const [ix, iy] = polar(cx, cy, 158, mid);
      const [dx, dy] = polar(cx, cy, outer - 2, end);
      const attrs = tab.off
        ? `data-wheel-off="1" aria-label="Off"`
        : `data-wheel-view="${tab.view}" aria-label="${tab.label}"`;
      return `
        <g class="wheel-slice${tab.off ? " wheel-off" : ""}${tab.off && confirmOff ? " wheel-off-armed" : ""}" ${attrs} tabindex="0" role="button">
          <path d="${slicePath(cx, cy, inner, outer, start, end)}" fill="${tab.color}"></path>
          <g transform="translate(${ix - 12} ${iy - 12}) scale(1.15)" style="color:#e8eef7">
            <path class="wheel-icon" d="${ICONS[tab.icon]}"></path>
          </g>
          <text x="${tx}" y="${ty + 16}">${tab.label}</text>
        </g>
        <circle class="wheel-dot" cx="${dx}" cy="${dy}" r="4.5" fill="${index % 2 ? "#e0b44a" : "#5aa7ff"}"></circle>
      `;
    }).join("");
    host.innerHTML = `
      <div class="compact-wheel${confirmOff ? " wheel-hot" : ""}">
        <svg viewBox="0 0 500 500" aria-label="Compact Wheel">
          <circle cx="250" cy="250" r="246" fill="#0b1422"></circle>
          ${slices}
          <circle cx="250" cy="250" r="104" fill="#070d16" stroke="#e0b44a" stroke-width="4"></circle>
          <circle cx="250" cy="250" r="90" fill="#101a2b" stroke="#3ddc84" stroke-width="3"></circle>
          <g class="wheel-center" data-wheel-center="1" tabindex="0" role="button" aria-label="Field Ledger">
            <circle cx="250" cy="250" r="78" fill="#14172b"></circle>
            <image href="logo.png" x="196" y="196" width="108" height="108"></image>
          </g>
          ${confirmOff ? confirmOffMarkup() : ""}
        </svg>
      </div>
    `;
  }

  function setConfirmOff(host, on) {
    host.dataset.confirmOff = on ? "1" : "0";
  }

  function bind(host, options) {
    const wheel = host.querySelector(".compact-wheel");
    if (wheel) {
      wheel.onmouseenter = () => wheel.classList.add("wheel-hot");
      wheel.onmouseleave = () => {
        if (host.dataset.confirmOff !== "1") wheel.classList.remove("wheel-hot");
      };
    }
    const redraw = () => {
      render(host);
      bind(host, options);
    };
    const choose = (event) => {
      if (event.target.closest("[data-wheel-confirm-off]")) {
        setConfirmOff(host, false);
        if (options.onOff) options.onOff();
        return true;
      }
      if (event.target.closest("[data-wheel-off]")) {
        setConfirmOff(host, true);
        redraw();
        return true;
      }
      const tab = event.target.closest("[data-wheel-view]");
      if (tab) {
        if (host.dataset.confirmOff === "1") {
          setConfirmOff(host, false);
          redraw();
        }
        options.onTab(tab.dataset.wheelView);
        return true;
      }
      if (event.target.closest("[data-wheel-center]")) {
        if (host.dataset.confirmOff === "1") {
          setConfirmOff(host, false);
          redraw();
          return true;
        }
        options.onCenter();
        return true;
      }
      return false;
    };
    let drag = null;
    let suppressClick = false;
    host.onmousedown = (event) => {
      if (event.button !== 0) return;
      if (!event.target.closest("[data-wheel-center]")) return;
      if (host.dataset.confirmOff === "1") return;
      drag = { x: event.screenX, y: event.screenY, moved: false };
    };
    host.onmousemove = (event) => {
      if (!drag) return;
      const dx = event.screenX - drag.x;
      const dy = event.screenY - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) < 4) return;
      drag.moved = true;
      drag.x = event.screenX;
      drag.y = event.screenY;
      if (options.onDrag) options.onDrag(dx, dy);
    };
    const endDrag = () => {
      if (drag && drag.moved) suppressClick = true;
      drag = null;
    };
    host.onmouseup = endDrag;
    host.onmouseleave = () => {
      endDrag();
      if (wheel && host.dataset.confirmOff !== "1") wheel.classList.remove("wheel-hot");
    };
    host.onclick = (event) => {
      if (suppressClick) {
        suppressClick = false;
        return;
      }
      choose(event);
    };
    host.onkeydown = (event) => {
      if (event.key === "Escape" && host.dataset.confirmOff === "1") {
        event.preventDefault();
        setConfirmOff(host, false);
        redraw();
        return;
      }
      if (event.key !== "Enter" && event.key !== " ") return;
      if (choose(event)) event.preventDefault();
    };
  }

  async function mount(host, options) {
    if (!host) return;
    const draw = async () => {
      render(host);
      bind(host, options);
    };
    await draw();
  }

  window.FieldLedgerWheel = { mount, render, visibleTabs };
})();
