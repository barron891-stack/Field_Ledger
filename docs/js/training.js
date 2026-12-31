(function () {
  const root = document.getElementById("view-training");
  const ui = { catalog: null, selected: "", search: "", error: "", open: {} };
  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (value) => Number(value || 0).toLocaleString("en-US");
  const $ = (id) => document.getElementById(id);
  const fights = (n) => (n >= 9999 ? "10,000+" : num(n));
  const types = (list) => (list || []).map((t) => `<span class="pill">${esc(t)}</span>`).join("");

  function down(value) { return Math.floor(value + 1e-9); }
  function battleExp(base, foe, mine, share, bonus) {
    const start = down(base * foe / 5);
    const scale = ((2 * foe + 10) / (foe + mine + 10)) ** 2.5;
    const solo = down(start * scale) + 1;
    return down(down(solo / Math.max(1, share)) * (1 + (bonus || 0) / 100));
  }
  function totalExp(curve, n) {
    if (n <= 1) return 0;
    const c = n ** 3;
    if (curve === "fast") return Math.floor(4 * c / 5);
    if (curve === "slow") return Math.floor(5 * c / 4);
    if (curve === "medium_slow") return Math.max(0, Math.floor(6 * c / 5) - 15 * n * n + 100 * n - 140);
    if (curve === "erratic") {
      if (n <= 50) return Math.floor(c * (100 - n) / 50);
      if (n <= 68) return Math.floor(c * (150 - n) / 100);
      if (n <= 98) return Math.floor(c * Math.floor((1911 - 10 * n) / 3) / 500);
      return Math.floor(c * (160 - n) / 100);
    }
    if (curve === "fluctuating") {
      if (n <= 15) return Math.floor(c * (Math.floor((n + 1) / 3) + 24) / 50);
      if (n <= 36) return Math.floor(c * (n + 14) / 50);
      return Math.floor(c * (Math.floor(n / 2) + 32) / 50);
    }
    return c;
  }
  function curveTable(curve) {
    const table = [0];
    for (let n = 1; n <= 100; n += 1) table.push(totalExp(curve, n));
    return table;
  }
  function levelFor(table, exp) {
    let level = 1;
    for (let n = 1; n <= 100; n += 1) if (table[n] <= exp) level = n;
    return level;
  }
  function clamp(level) { return Math.max(2, Math.min(100, level)); }
  function typicalBase(level) { return Math.round(Math.min(170, 40 + 2.6 * level)); }
  function fightsNeeded(table, exp, target, foes, share, bonus) {
    let total = 0;
    let level = levelFor(table, exp);
    while (level < target) {
      const mix = foes(level);
      const gains = mix.map(([base, foe]) => battleExp(base, foe, level, share, bonus));
      const cycle = gains.reduce((sum, n) => sum + n, 0);
      if (cycle <= 0) return 9999;
      const need = table[level + 1] - exp;
      const whole = Math.floor((need - 1) / cycle);
      exp += whole * cycle;
      total += whole * gains.length;
      let i = 0;
      while (exp < table[level + 1]) {
        exp += gains[i % gains.length];
        total += 1;
        i += 1;
      }
      if (total >= 9999) return 9999;
      level = levelFor(table, exp);
    }
    return total;
  }

  function savedFor(name) {
    return (PfmapState.load().training || {})[name] || {};
  }
  function writeSave(name, patch) {
    const state = PfmapState.load();
    state.training[name] = { ...(state.training[name] || {}), ...patch };
    PfmapState.save(state);
  }
  function speciesByName(name) {
    return (ui.catalog.species || []).find((row) => row.name === name);
  }
  function defaultTarget(row, level) {
    const upcoming = (row.evolutions || []).map((e) => e.level).filter((n) => n > level);
    if (upcoming.length) return Math.min(...upcoming);
    return Math.min(100, Math.ceil((level + 1) / 5) * 5);
  }

  function planFor(row, save) {
    const level = Number(save.level) || 0;
    if (!(level >= 1 && level <= 100)) return null;
    const table = curveTable(row.curve);
    const target = Math.min(100, Math.max(level, Number(save.target) || defaultTarget(row, level)));
    const bonus = Math.max(0, Number(save.bonus) || 0);
    let exp = table[level];
    const toNext = Number(save.to_next);
    if (level < 100 && toNext > 0) {
      const span = table[level + 1] - table[level];
      if (toNext <= span) exp = table[level + 1] - toNext;
    }
    const needed = level >= 100 ? 0 : Math.max(0, table[target] - exp);
    const ladder = [];
    if (level < 100 && target > level) {
      for (const gap of [-5, 0, 5, 10, 15, 20, 30]) {
        if (gap > 10 && level + gap > 55) break;
        const foe = clamp(level + gap);
        if (ladder.length && ladder[ladder.length - 1].level === foe) continue;
        const base = typicalBase(foe);
        ladder.push({
          gap, level: foe,
          solo: battleExp(base, foe, level, 1, bonus),
          switch: battleExp(base, foe, level, 2, bonus),
          solo_fights: fightsNeeded(table, exp, target, (m) => [[typicalBase(clamp(m + gap)), clamp(m + gap)]], 1, bonus),
          switch_fights: fightsNeeded(table, exp, target, (m) => [[typicalBase(clamp(m + gap)), clamp(m + gap)]], 2, bonus),
        });
      }
    }
    const even = battleExp(100, level, level, 1);
    const breakeven = [...Array(101).keys()].find((l) => l >= level && battleExp(100, l, level, 2) >= even) || 0;
    return { level, exp, table, target, bonus, needed, to_next: level < 100 ? table[level + 1] - exp : 0, span: level < 100 ? table[level + 1] - table[level] : 0, ladder, breakeven };
  }

  function shell() {
    if (root.firstElementChild) return;
    root.innerHTML = `<div class="browse">
      <div class="browse-head"><div><h1>Training</h1><p>Pick a Pokémon and enter its level. Saved levels stay in this browser.</p></div></div>
      <div class="train-body">
        <div class="train-side">
          <input id="train-search" type="search" placeholder="Find a Pokémon" aria-label="Find a Pokémon" autocomplete="off">
          <div id="train-list" class="train-list"></div>
        </div>
        <div id="train-main" class="train-main"><p class="muted">Loading…</p></div>
      </div></div>`;
  }

  function renderList() {
    const q = ui.search.trim().toLowerCase();
    const rows = (ui.catalog.species || []).filter((row) => !q || row.name.toLowerCase().includes(q));
    const saved = PfmapState.load().training || {};
    $("train-list").innerHTML = rows.map((row) => {
      const level = saved[row.name] && saved[row.name].level;
      return `<button type="button" class="train-item${row.name === ui.selected ? " active" : ""}" data-train="${esc(row.name)}"><span>${esc(row.name)}</span><small>${level ? "Lv " + esc(level) : "#" + esc(row.dex || "")}</small></button>`;
    }).join("") || `<p class="muted">No Pokémon match.</p>`;
  }

  function table(head, rows) {
    return `<div class="train-scroll"><table class="train-table"><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${
      rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  function render() {
    const main = $("train-main");
    const row = speciesByName(ui.selected);
    if (!row) {
      main.innerHTML = `<p class="muted">Pick a Pokémon to start planning its training.</p>`;
      main.classList.add("no-plan");
      return;
    }
    const save = savedFor(row.name);
    const plan = planFor(row, save);
    const abilities = (row.abilities || []).map(esc).join(", ");
    const stats = row.stats || [];
    const top = Math.max(150, ...stats.map((s) => s.value));
    const evo = (row.evolutions || []).map((e) => `${esc(e.to)} <span class="muted">(${esc(e.condition)})</span>`).join(", ");
    const areas = (ui.catalog.areas || {})[row.name] || [];
    const learnset = row.learnset || [];
    const level = plan ? plan.level : 0;
    const known = level ? learnset.filter((m) => m.level <= level) : [];
    const next = level ? learnset.filter((m) => m.level > level).slice(0, 6) : [];
    const moveRow = (m) => [esc(m.label || m.level), esc(m.name), esc(m.type || "—"), esc(m.category || "—"), m.power || "—"];
    const scroll = main.scrollTop;
    main.innerHTML = `
      <div class="train-head">
        <div><h2>${esc(row.name)}</h2><div class="meta">${types(row.types)}<span class="muted">${esc(row.category || "")}</span></div>
        ${evo ? `<p class="train-evo">Evolves into ${evo}</p>` : ""}</div>
      </div>
      <form class="train-form" data-form="level">
        <label>Current level<input name="level" type="number" min="1" max="100" required value="${save.level || ""}"></label>
        <label>To Next Lv (optional)<input name="to_next" type="number" min="1" placeholder="From the summary screen" value="${save.to_next || ""}"></label>
        <label>Target level<input name="target" type="number" min="2" max="100" value="${save.target || (plan ? plan.target : "")}"></label>
        <label>EXP bonus %<input name="bonus" type="number" min="0" max="300" value="${save.bonus || ""}"></label>
        <button class="primary" type="submit">Show plan</button>
      </form>
      ${ui.error ? `<p class="train-error" role="alert">${esc(ui.error)}</p>` : ""}
      ${plan ? `<div class="shunt-stats">
        <section><span>Level</span><strong>${plan.level}</strong><p>Entered on this device</p></section>
        <section><span>To next level</span><strong>${plan.level < 100 ? num(plan.to_next) : "Max"}</strong><div class="train-bar"><i style="width:${plan.span ? Math.round(100 * (1 - plan.to_next / plan.span)) : 100}%"></i></div><p>${esc(row.curve_label || row.curve)} growth</p></section>
        ${plan.target > plan.level ? `<section><span>EXP to Lv ${plan.target}</span><strong>${num(plan.needed)}</strong><p>${plan.target - plan.level} level${plan.target - plan.level === 1 ? "" : "s"} to go</p></section>` : ""}
      </div>` : `<p class="train-note">Enter ${esc(row.name)}'s current level to get a training plan.</p>`}
      ${plan && plan.ladder.length ? `<div class="train-cols${plan ? "" : " no-plan"}"><div>
        <div class="train-advice">
          <section><span class="pill">Fight solo</span><h4>Opponents around Lv ${Math.max(2, plan.level - 2)}–${Math.min(100, plan.level + 3)}</h4>
            <p>About ${num(plan.ladder.find((r) => r.gap === 0)?.solo || 0)} EXP a fight against an even-level opponent of typical strength. ${fights(plan.ladder.find((r) => r.gap === 0)?.solo_fights || 0)} fights to Lv ${plan.target}.</p></section>
          ${plan.breakeven ? `<section><span class="pill gold">Power train</span><h4>Opponents Lv ${plan.breakeven} or higher</h4>
            <p>Lead with ${esc(row.name)}, then switch to a stronger Pokémon. Switching beats soloing an even-level opponent once the opponent is Lv ${plan.breakeven} or higher.</p></section>` : ""}
        </div>
        <h3>What level to fight</h3>
        ${table(["Opponent", "Solo EXP", "Solo fights", "Switch EXP", "Switch fights"], plan.ladder.map((r) => [`Lv ${r.level} <span class="muted">${r.gap ? (r.gap > 0 ? "+" + r.gap : r.gap) : "even"}</span>`, num(r.solo), fights(r.solo_fights), num(r.switch), fights(r.switch_fights)]))}
        <p class="muted">Fights needed to reach Lv ${plan.target}, assuming you keep the same level gap as ${esc(row.name)} grows. Opponent strength uses a typical base EXP for that level.</p>
      </div><div>` : `<div class="train-cols no-plan"><div></div><div>`}
        <h3>Info</h3>
        ${stats.length ? `<div class="train-stats">${stats.map((s) => `<span>${esc(s.label)}</span><b>${s.value}</b><div class="train-bar"><i style="width:${Math.round(100 * s.value / top)}%"></i></div>`).join("")}<span>Total</span><b>${stats.reduce((sum, s) => sum + s.value, 0)}</b><span></span></div>` : ""}
        <dl class="dex-grid">${abilities ? `<dt>Abilities</dt><dd>${abilities}</dd>` : ""}${row.hidden_ability ? `<dt>Hidden ability</dt><dd>${esc(row.hidden_ability)}</dd>` : ""}</dl>
        ${areas.length ? `<h3>Known map areas</h3><div class="map-list">${areas.map((place) => `<p>${esc(place)}</p>`).join("")}</div><p class="muted">These are places where the map records this Pokémon. Wild levels are not listed unless the map records them.</p>` : `<p class="muted">The map does not list a wild area for ${esc(row.name)}.</p>`}
        ${next.length ? `<h3>Upcoming moves</h3>${table(["Lv", "Move", "Type", "Class", "Power"], next.map(moveRow))}` : ""}
        ${known.length ? `<h3>Moves learned by Lv ${level}</h3>${table(["Lv", "Move", "Type", "Class", "Power"], known.slice().reverse().map(moveRow))}` : ""}
        ${!level && learnset.length ? `<h3>Level-up moves</h3>${table(["Lv", "Move", "Type", "Class", "Power"], learnset.map(moveRow))}` : ""}
        ${!learnset.length ? `<p class="muted">No level-up moves are saved for ${esc(row.name)}.</p>` : ""}
      </div></div>`;
    main.classList.toggle("no-plan", !(plan && plan.ladder.length));
    main.scrollTop = scroll;
  }

  root.addEventListener("input", (e) => { if (e.target.id === "train-search") { ui.search = e.target.value; renderList(); } });
  root.addEventListener("keydown", (e) => {
    if (e.target.id === "train-search" && e.key === "Enter") { const first = root.querySelector("[data-train]"); if (first) first.click(); }
  });
  root.addEventListener("click", (e) => {
    const item = e.target.closest("[data-train]");
    if (!item) return;
    ui.selected = item.dataset.train;
    ui.error = "";
    renderList();
    $("train-main").scrollTop = 0;
    render();
  });
  root.addEventListener("submit", (e) => {
    e.preventDefault();
    const row = speciesByName(ui.selected);
    if (!row) return;
    const form = Object.fromEntries(new FormData(e.target));
    const level = Number(form.level);
    if (!(level >= 1 && level <= 100)) { ui.error = "Enter a level from 1 to 100."; render(); return; }
    const table = curveTable(row.curve);
    const toNext = form.to_next ? Number(form.to_next) : "";
    if (toNext && level < 100 && toNext > table[level + 1] - table[level]) {
      ui.error = "To Next Lv is higher than this level's EXP span.";
      render();
      return;
    }
    ui.error = "";
    writeSave(row.name, { level, to_next: toNext, target: form.target ? Number(form.target) : "", bonus: form.bonus ? Number(form.bonus) : 0 });
    renderList();
    render();
  });

  shell();
  fetch("data/training.json", { cache: "no-cache" }).then((res) => {
    if (!res.ok) throw new Error("Training data is missing.");
    return res.json();
  }).then((catalog) => {
    ui.catalog = catalog;
    ui.selected = (catalog.species || [])[0] ? catalog.species[0].name : "";
    renderList();
    render();
  }).catch((err) => {
    $("train-main").innerHTML = `<p class="train-error">${esc(err.message || "Could not load the training catalog.")}</p>`;
  });
})();
