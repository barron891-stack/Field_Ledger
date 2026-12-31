(function () {
  const root = document.getElementById("view-training");
  const ui = { list: null, selected: "", search: "", detail: null, editing: false, error: "", request: 0, revision: null, shown: "", open: {} };

  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (value) => Number(value || 0).toLocaleString("en-US");
  const call = (method, payload) => GrabberApi.call(method, payload || {});
  const range = (low, high) => (low === high ? `Lv ${low}` : `Lv ${low}–${high}`);
  const lv = (level, guessed) => (level ? `${guessed ? "~" : ""}Lv ${level} ` : "");
  const fights = (n) => (n >= ((ui.detail.plan || {}).cap || 9999) ? "10,000+" : num(n));
  const types = (list) => (list || []).map((t) => `<span class="pill">${esc(t)}</span>`).join("");

  function link(kind, target, label) {
    if (!target) return esc(label);
    return `<button class="link-btn" type="button" data-link-kind="${kind}" data-link-name="${esc(target)}">${esc(label)}</button>`;
  }
  const linked = (kind, name) => link(kind, ((ui.detail.links || {})[kind] || {})[name], name);

  function table(head, rows, cls) {
    return `<div class="train-scroll"><table class="train-table"><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${
      rows.map((r, i) => `<tr class="${cls ? cls(i) : ""}">${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  function shell() {
    if (root.firstElementChild) return;
    root.innerHTML = `<div class="browse">
      <div class="browse-head"><div><h1>Training</h1><p>Pick a Pokémon to see its level, moves, and where to train it</p></div></div>
      <div class="train-body">
        <div class="train-side">
          <input id="train-search" type="search" placeholder="Find a Pokémon" aria-label="Find a Pokémon" autocomplete="off">
          <div id="train-list" class="train-list"></div>
        </div>
        <div id="train-main" class="train-main"><p class="muted">Loading…</p></div>
      </div></div>`;
  }
  const $ = (id) => document.getElementById(id);

  function renderList() {
    const q = ui.search.trim().toLowerCase();
    const hit = (name) => !q || name.toLowerCase().includes(q);
    const item = (name, note) => `<button type="button" class="train-item${name === ui.selected ? " active" : ""}" data-train="${esc(name)}"><span>${esc(name)}</span><small>${esc(note)}</small></button>`;
    const mine = ui.list.roster.filter((r) => hit(r.species));
    const fought = mine.filter((r) => r.fights || r.level);
    const caught = mine.filter((r) => !r.fights && !r.level);
    const others = ui.list.others.filter(hit);
    const group = (title, rows) => (rows.length ? `<h3>${title}</h3>${rows.join("")}` : "");
    $("train-list").innerHTML = [
      group("Your Pokémon", fought.map((r) => item(r.species, r.level ? lv(r.level, r.source === "inferred").trim() : "Lv ?"))),
      group("Caught", caught.map((r) => item(r.species, ""))),
      group(q || !mine.length ? "Other Pokémon" : "", q || !mine.length ? others.slice(0, 60).map((n) => item(n, "")) : []),
    ].join("") || `<p class="muted">No Pokémon match.</p>`;
    if (!q && mine.length && others.length) $("train-list").insertAdjacentHTML("beforeend", `<p class="muted train-hint">Search to train any other Pokémon.</p>`);
  }

  function levelForm(d) {
    return `<form class="train-form" data-form="level">
      <label>Current level<input name="level" type="number" min="1" max="100" required value="${d.level || ""}"></label>
      <label>To Next Lv (optional)<input name="to_next" type="number" min="1" placeholder="From the summary screen"></label>
      <button class="primary" type="submit">Save level</button>
      ${d.level ? `<button type="button" data-act="cancel">Cancel</button>` : ""}
    </form>`;
  }

  function header(d) {
    const pct = d.span ? Math.round(100 * (1 - d.to_next / d.span)) : 100;
    const evo = d.evolutions.map((e) => `${linked("pokemon", e.to)} <span class="muted">(${esc(e.condition)})</span>`).join(", ");
    return `<div class="train-head">
      <div><h2>${linked("pokemon", d.species)}</h2><div class="meta">${types(d.types)}<span class="muted">${esc(d.category)}</span></div>
      ${evo ? `<p class="train-evo">Evolves into ${evo}</p>` : ""}</div>
    </div>
    ${d.level ? `<div class="shunt-stats">
      <section><span>Level</span><strong>${d.source === "inferred" ? "~" : ""}${d.level}</strong><p>${esc(d.note)}</p>
        <div class="train-actions"><button class="small-btn" type="button" data-act="edit">Change</button>${d.manual && d.source === "manual" ? `<button class="small-btn" type="button" data-act="clear">Use automatic</button>` : ""}</div></section>
      <section><span>To next level</span><strong>${d.level < 100 ? num(d.to_next) : "Max"}</strong><div class="train-bar"><i style="width:${pct}%"></i></div><p>${esc(d.curve)} growth${d.curve_checked ? "" : " (not yet verified)"}</p></section>
      ${d.plan ? `<section><span>EXP to Lv ${d.target}</span><strong>${num(d.needed)}</strong><p>${d.target - d.level} level${d.target - d.level === 1 ? "" : "s"} to go</p></section>` : ""}
    </div>` : `<p class="train-note">${d.fights ? `There aren't enough battles yet to work out ${esc(d.species)}'s level.` : `No battles logged for ${esc(d.species)} yet.`} Enter its level to get a training plan. New battles will keep it up to date.</p>`}
    ${!d.level || ui.editing ? levelForm(d) : ""}
    ${ui.error ? `<p class="train-error" role="alert">${esc(ui.error)}</p>` : ""}`;
  }

  function advice(d) {
    const p = d.plan;
    const solo = p.solo_spots[0], swap = p.switch_spots[0];
    const cards = [];
    cards.push(`<section><span class="pill">Fight solo</span><h4>${solo ? `${esc(solo.place)} · ${range(solo.low, solo.high)}` : `Opponents around Lv ${Math.max(2, d.level - 2)}–${Math.min(100, d.level + 3)}`}</h4>
      <p>${solo ? `About ${num(solo.exp)} EXP a fight against ${esc(solo.foes.join(", "))}. ${fights(solo.fights)} fights to Lv ${d.target}.` : `None of your logged areas fit this level yet. Opponents near ${esc(d.species)}'s own level are the safest pick.`}</p></section>`);
    if (swap || p.breakeven) {
      cards.push(`<section><span class="pill gold">Power train</span><h4>${swap ? `${esc(swap.place)} · ${range(swap.low, swap.high)}` : `Opponents Lv ${p.breakeven} or higher`}</h4>
        <p>Lead with ${esc(d.species)}, then switch to a stronger Pokémon. ${swap ? `About ${num(swap.exp)} EXP a fight against ${esc(swap.foes.join(", "))}. ${fights(swap.fights)} fights to Lv ${d.target}.` : `Switching pays off from Lv ${p.breakeven} up.`}</p></section>`);
    }
    return `<div class="train-advice">${cards.join("")}</div>`;
  }

  function mult(m) {
    if (m >= 2) return `<span class="good">${m}×</span>`;
    if (m < 1) return `<span class="bad">${m}×</span>`;
    return "1×";
  }

  function planHtml(d) {
    if (d.level >= 100) return `<p class="train-note">${esc(d.species)} is at the maximum level.</p>`;
    if (!d.plan) return "";
    const p = d.plan;
    const spots = [...p.solo_spots, ...p.switch_spots];
    const spotRows = spots.map((s) => [esc(s.place), range(s.low, s.high), esc(s.foes.join(", ")), s.style, num(s.exp), fights(s.fights)]);
    const targetRows = (rows, solo) => rows.map((t) => [linked("pokemon", t.name), esc(t.place), range(t.low, t.high), num(t.exp),
      ...(solo ? [`${esc(t.move)} ${mult(t.mult)}`, t.threat >= 2 ? `<span class="bad">Hits hard</span>` : t.threat < 1 ? `<span class="good">Resisted</span>` : "Normal"] : []), esc(t.ev || "—")]);
    const ladder = p.ladder.map((r) => [`Lv ${r.level} <span class="muted">${r.gap ? (r.gap > 0 ? `+${r.gap}` : r.gap) : "even"}</span>`, num(r.solo), fights(r.solo_fights), num(r.switch), fights(r.switch_fights)]);
    return `<form class="train-form" data-form="plan">
        <label>Target level<input name="target" type="number" min="${d.level + 1}" max="100" required value="${d.target}"></label>
        <label>EXP bonus %<input name="bonus" type="number" min="0" max="300" value="${d.bonus_set ? d.bonus : ""}" placeholder="Auto (${d.bonus})"></label>
        <button type="submit">Update plan</button>
      </form>
      ${advice(d)}
      <h3>What level to fight</h3>
      ${table(["Opponent", "Solo EXP", "Solo fights", "Switch EXP", "Switch fights"], ladder, (i) => (p.ladder[i].gap === 0 ? "mark" : ""))}
      <p class="muted">Fights needed to reach Lv ${d.target}, assuming you keep the same level gap as ${esc(d.species)} grows.${p.breakeven ? ` Switching beats soloing an even-level opponent once the opponent is Lv ${p.breakeven} or higher.` : ""}</p>
      ${spotRows.length ? `<h3>Best training spots</h3>${table(["Area", "Levels", "Opponents", "Style", "EXP / fight", `Fights to ${d.target}`], spotRows)}` : `<p class="muted">Training spots appear here after a few logged battles in the same area.</p>`}
      ${p.solo_targets.length ? `<h3>Good opponents to fight solo</h3>${table(["Opponent", "Area", "Levels", "EXP", "Your best move", "Their attacks", "EVs"], targetRows(p.solo_targets, true))}` : ""}
      ${p.switch_targets.length ? `<h3>Best opponents to power train against</h3>${table(["Opponent", "Area", "Levels", "EXP", "EVs"], targetRows(p.switch_targets, false))}` : ""}
      ${spots.length ? `<p class="muted">Spots and opponents come from battles you've logged. Matchups are a rough guide based on types and base stats.</p>` : ""}`;
  }

  function infoHtml(d) {
    const top = Math.max(150, ...d.stats.map((s) => s.value));
    const stats = d.stat_total ? `<div class="train-stats">${d.stats.map((s) => `<span>${esc(s.label)}</span><b>${s.value}</b><div class="train-bar"><i style="width:${Math.round(100 * s.value / top)}%"></i></div>`).join("")}<span>Total</span><b>${d.stat_total}</b><span></span></div>` : "";
    const moveRow = (m) => [link("move", m.id, m.name), esc(m.type || "—"), esc(m.category || "—"), m.power || "—"];
    const next = d.level ? d.learnset.filter((m) => m.level > d.level) : [];
    const known = d.level ? d.learnset.filter((m) => m.level <= d.level) : [];
    const soon = next.filter((m, i) => i < 4 || m.level <= d.target);
    const all = d.learnset.map((m) => [esc(m.label), ...moveRow(m)]);
    const abilities = d.abilities.map((a) => linked("ability", a)).join(", ");
    return `<h3>Info</h3>${stats}
      <dl class="dex-grid">${abilities ? `<dt>Abilities</dt><dd>${abilities}</dd>` : ""}${d.hidden_ability ? `<dt>Hidden ability</dt><dd>${linked("ability", d.hidden_ability)}</dd>` : ""}
      ${d.fights ? `<dt>Battles logged</dt><dd>${num(d.fights)} (${num(d.earned)} EXP)</dd>` : ""}</dl>
      ${d.used.length ? `<h3>Moves used in battle</h3>${table(["Move", "Type", "Class", "Power"], d.used.map(moveRow))}` : ""}
      ${soon.length ? `<h3>Upcoming moves</h3>${table(["Lv", "Move", "Type", "Class", "Power"], soon.map((m) => [esc(m.label), ...moveRow(m)]), (i) => (soon[i].level <= d.target ? "mark" : ""))}` : ""}
      ${known.length ? `<h3>Moves learned by Lv ${d.level}</h3>${table(["Lv", "Move", "Type", "Class", "Power"], known.slice().reverse().map((m) => [esc(m.label), ...moveRow(m)]))}` : ""}
      ${!d.level && all.length ? `<h3>Level-up moves</h3>${table(["Lv", "Move", "Type", "Class", "Power"], all)}` : ""}
      ${!d.learnset.length ? `<p class="muted">No level-up moves saved for ${esc(d.species)}.</p>` : ""}
      ${d.recent.length ? `<details class="fold" data-fold="recent"${ui.open.recent ? " open" : ""}><summary>Recent battles</summary>${table(["Level", "Opponent", "EXP", "Area"], d.recent.map((r) => [
        `${lv(r.level, r.guessed) || "—"}${r.grew ? ` → ${r.grew}` : ""}`, r.foe ? `${lv(r.foe_level, r.foe_guessed)}${esc(r.foe)}` : "—",
        `${num(r.amount)}${r.share > 1 ? ` <span class="muted">shared</span>` : ""}`, esc(r.place || "—")]))}</details>` : ""}`;
  }

  function render() {
    const d = ui.detail, main = $("train-main");
    if (!d) {
      main.innerHTML = `<p class="muted">${ui.list && !ui.list.has_exp ? "The game's data files weren't found, so EXP estimates are unavailable. " : ""}Pick a Pokémon to start planning its training.</p>`;
      return;
    }
    const scroll = main.scrollTop;
    main.innerHTML = `${header(d)}<div class="train-cols"><div>${planHtml(d)}</div><div>${infoHtml(d)}</div></div>`;
    main.classList.toggle("no-plan", !d.plan);
    main.scrollTop = scroll;
  }

  async function load(quiet) {
    const request = ++ui.request;
    if (!ui.selected) { ui.detail = null; ui.shown = ""; render(); return; }
    const d = await call("get_training", { species: ui.selected });
    if (request !== ui.request) return;
    const key = JSON.stringify(d);
    if (quiet && key === ui.shown) return;
    ui.shown = key;
    ui.detail = d && d.species ? d : null;
    render();
  }

  async function open(revision) {
    shell();
    ui.revision = revision;
    ui.list = await call("list_training");
    if (!ui.selected && ui.list.roster.length) ui.selected = ui.list.roster[0].species;
    renderList();
    await load(false);
  }

  async function refresh(revision) {
    if (!ui.list || revision === ui.revision) return;
    const active = document.activeElement;
    if (ui.editing || (active && active.closest && active.closest(".train-form"))) return;
    ui.revision = revision;
    ui.list = await call("list_training");
    renderList();
    await load(true);
  }

  async function save(payload) {
    const result = await call("save_training", { species: ui.selected, ...payload });
    ui.error = result.ok ? "" : result.message || "Could not save.";
    if (!result.ok) {
      let box = root.querySelector(".train-error");
      if (!box) {
        box = document.createElement("p");
        box.className = "train-error";
        box.setAttribute("role", "alert");
        root.querySelector(".train-cols").before(box);
      }
      box.textContent = ui.error;
      return;
    }
    ui.editing = false;
    ui.list = await call("list_training");
    renderList();
    await load(false);
  }

  function select(name) {
    ui.selected = name; ui.editing = false; ui.error = "";
    renderList();
    $("train-main").scrollTop = 0;
    load(false).catch(fail);
  }
  const fail = (error) => { $("train-main").innerHTML = `<p class="train-error">${esc(error.message || "Could not load training info.")}</p>`; };

  root.addEventListener("input", (e) => { if (e.target.id === "train-search") { ui.search = e.target.value; renderList(); } });
  root.addEventListener("keydown", (e) => {
    if (e.target.id === "train-search" && e.key === "Enter") { const first = root.querySelector("[data-train]"); if (first) select(first.dataset.train); }
  });
  root.addEventListener("click", (e) => {
    const item = e.target.closest("[data-train]");
    if (item) return select(item.dataset.train);
    const act = (e.target.closest("[data-act]") || {}).dataset;
    if (!act) return;
    if (act.act === "clear") return save({ clear_level: true }).catch(fail);
    ui.editing = act.act === "edit"; ui.error = "";
    render();
    if (ui.editing) root.querySelector('[name="level"]').focus();
  });
  root.addEventListener("submit", (e) => {
    e.preventDefault();
    save(Object.fromEntries(new FormData(e.target))).catch(fail);
  });
  root.addEventListener("toggle", (e) => { if (e.target.dataset && e.target.dataset.fold) ui.open[e.target.dataset.fold] = e.target.open; }, true);

  window.FieldLedgerTraining = { open, refresh };
})();
