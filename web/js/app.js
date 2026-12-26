(function () {
  const SETUP_GROUPS = {
    file: [
      {
        id: "data",
        label: "Open data folder",
        note: "Opens the grabber data folder on this computer.\n\nThat folder holds the local database, saved screenshots, and item thumbnails. Use it when you need to find a picture, copy the database, or check what the grabber has stored.",
      },
      {
        id: "sheet",
        label: "Open spreadsheet",
        note: "Rebuilds the harvest spreadsheet from the current database, then opens it.\n\nThe sheet is written to the export folder. It is a local file for reviewing harvests. Opening it does not publish anything to the wiki.",
      },
      {
        id: "readme",
        label: "Open readme",
        note: "Opens README.txt for this grabber install.\n\nThe readme covers first-time setup, watch and loot-popup timing, scans, wiki login, and the Log, Items, Skills, Pokémon, Move Sets, and Drafts tabs.",
      },
      {
        id: "updates",
        label: "Check for updates",
        note: "Looks up the latest grabber release on GitHub and compares it with the version running now.\n\nIf a newer release is available, the grabber tells you. This check does not install the update by itself.",
      },
      {
        id: "restart",
        label: "Restart tool",
        note: "Closes the grabber and starts it again.\n\nUse this after an update, or when the window needs a clean start. Watch, scans, and unsaved dialogs stop when the tool restarts.",
      },
    ],
    view: [
      {
        id: "mode",
        label: "Editor Mode",
        note: "Editor Mode keeps Confirm, Reject, Drafts, and Publish wiki changes. New harvest, battle, and note rows start as raw so they can be reviewed.\n\nUse Switch to when you want those review tools. The choice is remembered.",
      },
      {
        id: "player",
        label: "Player mode",
        note: "Switch to Player mode to use Journal Mode or Wiki Mode. Player mode keeps new log rows raw, hides confirm and draft tools, and removes log pictures after the keep time. Harvest items, battle loot, and Pokémon still show from those raw rows.\n\nJournal Mode shows only items, Pokémon, and moves you have encountered. Starter-pack samples stay hidden until you meet them. Skills stay visible. Wiki Mode can show starter, pack, and wiki data you have never seen. Journal Mode keeps Hide Spoilers on.",
      },
      {
        id: "spoilers",
        label: "Hide Spoilers",
        note: "Hide Spoilers starts on. It hides items, Pokémon, and moves you have not encountered yet. Skills stay visible because the in-game Skill Book and the official site already list them.\n\nAfter you meet one in game, it can stay visible. Turn this off in Wiki Mode or Editor mode if you want to browse imported data you have not seen.",
      },
      {
        id: "retention",
        label: "Keep pictures",
        note: "In Player mode, log pictures are removed after the keep time chosen here: 1 hour, 1 day, or 3 days.\n\nItem thumbnails stay after those log pictures are removed. Editor mode does not use this keep time.",
      },
      {
        id: "preserve",
        label: "Preserve editor photos",
        note: "Preserve editor photos starts checked. In Player mode, pictures that were saved while Editor mode was on stay in place.\n\nUncheck it only if Player mode should also clear those older editor pictures after the keep time.",
      },
    ],
    client: [
      {
        id: "watch",
        label: "Watch while playing",
        note: "Leave this on and keep the grabber window open while you play.\n\nThe grabber records map loads, area names, tracker changes, skill XP, loot, failed harvests, combat-log lines, and post-battle loot. It starts on each time the window opens.",
      },
      {
        id: "xp",
        label: "Read on-screen XP",
        note: "Reads skill banners, loot popups, and the left combat log. When a battle ends, it also pictures the loot log so post-fight shards can be saved.\n\nBefore the first watch, open Settings in the game, choose Gameplay, and set Loot popup duration to about 1.7 seconds. The game default is 9.2 seconds.",
      },
      {
        id: "rescan",
        label: "Rescan client files",
        note: "Reads the game logs and shiny tracker from the start, then stores new or updated facts.\n\nIt also fills tracker locations, removes tracker rows whose only place is a Johto map load, refreshes battles, and rejects tracker or battle rows that put a Pokémon in a city, town, or shop.",
      },
      {
        id: "export",
        label: "Export packs",
        note: "Writes the current markdown packs to the export folder.\n\nUse this when you want a local copy of the grabber catalogs. Exporting does not publish those pages to the wiki.",
      },
      {
        id: "tour",
        label: "Start tour",
        note: "Starts the grabber tour.\n\nClick Next or Previous to move through the tips. Auto advance moves on a timer, Pause holds the current tip, and Close or Escape leaves the tour. The guided overlay is still being moved into this window.",
      },
    ],
    wiki: [
      {
        id: "pages",
        label: "Update wiki pages",
        note: "Downloads the current wiki page titles and caches them locally.\n\nIt also checks item, Pokémon, and move pages against the wiki, fills empty item wiki-page names, and updates notes to those titles.",
      },
      {
        id: "import",
        label: "Import from Wiki",
        note: "Pulls wiki records into the grabber for Items, Pokémon, Skills, and Move Sets. You choose which of those catalogs to import. The installer does not ship those catalogs, sprites, or game text.\n\nItem and skill imports also download a missing icon from the wiki. Imported items, Pokémon, and moves stay hidden until you encounter them if Hide Spoilers or Journal Mode is on. Skills stay visible.",
      },
      {
        id: "publish",
        label: "Publish wiki changes",
        note: "Editor mode only. Lists ready item, shop, location, Pokémon, skill, and move pages in category boxes.\n\nCheck a category, or open Show pages to pick individual pages. Hold back spoilers starts checked, so unseen imported or starter pages stay unchecked unless you select them. Then publish the checked pages as the signed-in editor.",
      },
      {
        id: "send",
        label: "Send confirmed logs",
        note: "Packs confirmed log rows into a zip in the export folder and opens a mail draft to the wiki admin.\n\nIf Outlook does not attach the file for you, attach that zip before you send it. Player mode hides this action.",
      },
      {
        id: "login",
        label: "Wiki login",
        note: "Saves a Fandom bot password on this computer so the grabber can publish as you.\n\nSign in on the wiki with Google first, then create a bot password named Grabber. The username looks like YourName@Grabber. A Google password or your normal wiki password will not work here. Edits still show under your wiki name.",
      },
      {
        id: "logout",
        label: "Wiki logout",
        note: "Clears the saved wiki login on this computer.\n\nAfter logout, Publish wiki changes asks you to sign in again. This does not sign you out of the wiki in the browser.",
      },
    ],
    hotkeys: [
      {
        id: "screenshot",
        label: "Screenshot",
        note: "Takes a picture of the game window from anywhere, including while the game is in front.\n\nThe default is Shift+~. Open Hotkeys, choose Screenshot, then Rebind to set a new shortcut. Clear the binding to turn the key off. Auto screenshot boxes on the Log tab can also save a picture when that kind of row is recorded.",
      },
      {
        id: "item_scan",
        label: "Item scan",
        note: "Starts or stops item scan. The default is Alt+1.\n\nPress the key, or click Item scan, then mouse over an item in the bank or inventory. With a shop open, select one item so the scan can save that store and the buy cost charged there. Press the key again when you are done.",
      },
      {
        id: "pokedex_scan",
        label: "Pokédex scan",
        note: "Starts or stops Pokédex scan. The default is Alt+2.\n\nPress the key, or click Pokédex scan, open a Pokémon's details in the game, and switch Stats & Abilities, Moveset, and Evolution. The scan saves those fields. Edit Pokédex later if a field was missed or misread.",
      },
    ],
  };

  const filterDefaults = {
    items: {
      itemCategory: "All categories", itemSort: "item", itemMissing: false, itemReview: false, itemWiki: false,
    },
    pokemon: {
      pokemonRoute: "All routes", pokemonSort: "dex", pokemonReview: false, pokemonWiki: false,
      pokemonType1: "All types", pokemonType2: "All types", pokemonLoot: "All Pokémon",
    },
  };

  const state = {
    view: "dashboard",
    status: null,
    settings: null,
    watchSeq: null,
    statusDoneAt: null,
    logStatus: "all",
    logKind: "all",
    logSort: "newest",
    hideLocations: null,
    hideSessions: null,
    logFilterChoices: { kinds: [], skills: [] },
    tabSearch: "",
    ...filterDefaults.items,
    skillCategory: "All categories",
    skillSort: "skill",
    ...filterDefaults.pokemon,
    moveType: "All types",
    moveCategory: "All categories",
    moveSort: "name",
    moveReview: false,
    moveWiki: false,
    draftKind: "All drafts",
    draftSort: "title",
    setupGroup: "view",
    setupItem: null,
    rows: [],
    catalog: [],
    catalogView: null,
    browseRequest: 0,
    browseRevision: null,
    detailRequest: 0,
    selected: null,
    selectedLogId: null,
    skillEditing: false,
    skillDetail: null,
    pokemonDetail: null,
    itemDetail: null,
    recentLogKey: "",
    setupStatusKey: "",
    draftTitle: "",
    draftKindName: "",
    busy: false,
    publish: null,
  };

  const ACTION_BUSY = {
    download_wiki_pages: "Downloading the wiki page list...",
    import_wiki: "Importing from the wiki...",
    check_updates: "Checking GitHub for a new version...",
    rescan_client: "Rescanning client files...",
    clean_up_battles: "Cleaning up battles...",
    publish_selected: "Publishing wiki changes...",
    export_local_packs: "Writing local packs...",
  };

  const els = {
    nav: document.getElementById("nav"),
    browseTitle: document.getElementById("browse-title"),
    browseMeta: document.getElementById("browse-meta"),
    browseFilters: document.getElementById("browse-filters"),
    browseBody: document.getElementById("browse-body"),
    browseGrid: document.getElementById("browse-grid"),
    browseDetail: document.getElementById("browse-detail"),
    railLogs: document.getElementById("rail-logs"),
    setupList: document.getElementById("setup-list"),
    setupDetail: document.getElementById("setup-detail"),
  };

  async function showView(name, options) {
    state.browseRequest++;
    state.view = name;
    document.querySelectorAll(".view").forEach((node) => node.classList.remove("active"));
    document.querySelectorAll("#nav button").forEach((node) => {
      node.classList.toggle("active", node.dataset.view === name);
    });
    document.querySelector(".app").classList.toggle("no-rail", name === "logs");
    if (name === "dashboard") {
      document.getElementById("view-dashboard").classList.add("active");
      await loadSetup();
      return;
    }
    if (!(options && options.keepSearch)) state.tabSearch = "";
    document.getElementById("view-browse").classList.add("active");
    await loadBrowse(name);
  }

  function openLogs(status, kind) {
    state.logStatus = status || "all";
    state.logKind = kind || "all";
    state.selectedLogId = null;
    showView("logs");
  }

  function footerStatusText() {
    if (!state.status) return "Ready.";
    if (!state.status.live) return "Preview";
    const message = state.status.watch_message || "Ready.";
    if (state.statusDoneAt == null) return message;
    const elapsed = Math.floor((Date.now() - state.statusDoneAt) / 1000);
    if (elapsed > 15) return message;
    return `${message}  ·  ${elapsed}s ago`;
  }

  function noteTaskDone(status) {
    if (status.watch_seq == null) return;
    if (state.watchSeq == null) {
      state.watchSeq = status.watch_seq;
      return;
    }
    if (status.watch_seq === state.watchSeq) return;
    state.watchSeq = status.watch_seq;
    state.statusDoneAt = Date.now();
  }

  function renderFooterStatus(force) {
    if (state.busy || !state.status) return;
    const node = document.getElementById("footer-status");
    if (!node) return;
    const base = state.status.live ? (state.status.watch_message || "Ready.") : "Preview";
    const current = node.textContent || "";
    if (!force && current && current !== base && !current.startsWith(`${base}  ·  `) && current !== "Preview") return;
    node.textContent = footerStatusText();
  }

  function setText(id, value) {
    const node = document.getElementById(id);
    if (node) node.textContent = value;
  }

  function pill(text) {
    return `<span class="pill">${escapeHtml(text)}</span>`;
  }

  function itemXpRate(detail) {
    const rate = detail.average_xp_hour;
    return `Average XP/hr: ${typeof rate === "number" ? rate.toLocaleString() : "n/a"}`;
  }

  function shown(value) {
    const text = String(value ?? "").trim();
    return text || "—";
  }

  function shortWhen(value) {
    return String(value || "")
      .replace("T", " ")
      .replace(/\.\d+/, "")
      .replace(/\+00:00$/, "")
      .replace(/Z$/, "");
  }

  function detailTable(headings, rows, rowAttr) {
    if (!rows.length) return `<p class="muted">—</p>`;
    return `<table class="detail-table"><thead><tr>${headings.map((heading) => `<th>${escapeHtml(heading)}</th>`).join("")}</tr></thead><tbody>${
      rows.map((row) => {
        const attr = rowAttr ? rowAttr(row) : "";
        return `<tr ${attr}>${row.cells.map((cell) => `<td>${escapeHtml(shown(cell))}</td>`).join("")}</tr>`;
      }).join("")
    }</tbody></table>`;
  }

  function dexField(label, value) {
    return `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(shown(value))}</dd>`;
  }

  function renderSkillDetail(detail) {
    const editor = !(state.status && state.status.player_mode);
    const editing = Boolean(editor && state.skillEditing);
    const unlocks = detail.unlocks || [];
    const unlockList = unlocks.length
      ? `<table class="detail-table"><thead><tr><th>Level</th><th>Unlock</th><th>Kind</th></tr></thead><tbody>${
          unlocks.map((row) => `<tr data-open-unlock-item="${escapeHtml(row.item)}"><td>${escapeHtml(shown(row.level))}</td><td>${escapeHtml(row.item)}</td><td>${escapeHtml(shown(row.kind))}</td></tr>`).join("")
        }</tbody></table>`
      : `<p class="muted">No unlocks saved.</p>`;
    const unlockEdit = unlocks.map((row) => `
      <div class="form-grid" data-unlock="${escapeHtml(row.item)}">
        <label>Unlock<input class="unlock-item" value="${escapeHtml(row.item)}"></label>
        <label>Level<input class="unlock-level" value="${escapeHtml(row.level ?? "")}"></label>
        <label>Kind<input class="unlock-kind" value="${escapeHtml(row.kind || "")}"></label>
        <label>Description<textarea class="unlock-description">${escapeHtml(row.description || "")}</textarea></label>
        <div class="action-row">
          <button type="button" data-save-unlock="${escapeHtml(detail.skill)}" data-old-item="${escapeHtml(row.item)}">Save unlock</button>
          <button type="button" data-delete-unlock="${escapeHtml(detail.skill)}" data-item="${escapeHtml(row.item)}">Delete unlock</button>
        </div>
      </div>`).join("");
    els.browseDetail.innerHTML = `
      ${detail.thumbnail_url ? `<img src="${escapeHtml(detail.thumbnail_url)}" alt="">` : ""}
      <h2>${escapeHtml(detail.skill)}</h2>
      <p class="muted">${escapeHtml(detail.category || "No category saved yet")} · ${unlocks.length} unlock${unlocks.length === 1 ? "" : "s"}</p>
      ${editing ? `
        <div class="form-grid">
          <label>Skill<input id="skill-name" value="${escapeHtml(detail.skill)}"></label>
          <label>Category<input id="skill-category-edit" value="${escapeHtml(detail.category || "")}"></label>
          <label>General info<textarea id="skill-info">${escapeHtml(detail.general_info || "")}</textarea></label>
        </div>
        <div class="action-row">
          <button class="primary" type="button" data-save-skill="${escapeHtml(detail.skill)}">Save skill</button>
          <button type="button" data-done-skill="1">Done</button>
          <button type="button" data-delete-skill="${escapeHtml(detail.skill)}">Delete skill</button>
        </div>
      ` : `
        <h3>General info</h3>
        <p class="body">${escapeHtml(detail.general_info || "No general info saved yet.")}</p>
        <div class="action-row">
          ${editor ? `<button type="button" data-edit-skill="1">Edit</button>` : ""}
          ${editor ? `<button type="button" data-delete-skill="${escapeHtml(detail.skill)}">Delete skill</button>` : ""}
        </div>
      `}
      <h3>Unlocks</h3>
      ${editing ? `
        ${unlockEdit || `<p class="muted">No unlocks saved.</p>`}
        <div class="form-grid">
          <label>New unlock<input id="new-unlock-item"></label>
          <label>Level<input id="new-unlock-level"></label>
          <label>Kind<input id="new-unlock-kind"></label>
          <label>Description<textarea id="new-unlock-description"></textarea></label>
        </div>
        <div class="action-row"><button type="button" data-add-unlock="${escapeHtml(detail.skill)}">Add unlock</button></div>
      ` : unlockList}
    `;
  }

  function renderPokemonDetail(detail) {
    const editor = !(state.status && state.status.player_mode);
    const encounters = Number(detail.encounters || 0);
    const routes = detail.routes || [];
    const review = (detail.review_flags || []).length ? ` Needs review: ${(detail.review_flags || []).join("; ")}.` : "";
    const moves = detail.moves || {};
    const levelMoves = (moves.level_up || []).filter((row) => row && String(row.move || "").trim()).map((row) => ({
      cells: [row.level, row.move, row.power, row.accuracy, row.pp],
    }));
    const tmMoves = (moves.tm || []).filter((row) => row && String(row.move || "").trim()).map((row) => ({
      cells: [row.tm, row.move, row.power, row.accuracy, row.pp],
    }));
    const evolution = (detail.evolution || []).filter((row) => row && (String(row.to || "").trim() || String(row.from || "").trim())).map((row) => ({
      cells: [row.from, row.condition, row.to],
    }));
    const items = uniqueBattleItems(detail.items || []).map((row) => ({
      cells: [row.item, row.method, row.location],
    }));
    els.browseDetail.innerHTML = `
      <h2>#${escapeHtml(detail.dex_number || "?")} ${escapeHtml(detail.species)}</h2>
      <p class="muted">${escapeHtml(detail.species)}: ${encounters} lifetime encounter${encounters === 1 ? "" : "s"}, found at ${routes.length} route${routes.length === 1 ? "" : "s"}.${escapeHtml(review)}</p>
      <h3>Pokédex</h3>
      ${detail.has_pokedex ? `
        <dl class="dex-grid">
          ${dexField("Pokémon", detail.species)}
          ${dexField("Pokédex number", detail.dex_number)}
          ${dexField("Type", detail.types)}
          ${dexField("Category", detail.category)}
          ${dexField("Height", detail.height)}
          ${dexField("Weight", detail.weight)}
          ${dexField("Male %", detail.gender_male)}
          ${dexField("Female %", detail.gender_female)}
          ${dexField("HP", detail.hp)}
          ${dexField("Attack", detail.attack)}
          ${dexField("Defense", detail.defense)}
          ${dexField("Sp. Atk", detail.spatk)}
          ${dexField("Sp. Def", detail.spdef)}
          ${dexField("Speed", detail.speed)}
          ${dexField("Total", detail.stat_total)}
          ${dexField("Ability", detail.ability)}
          ${dexField("Ability 2", detail.ability2)}
          ${dexField("Hidden ability", detail.hidden_ability)}
          ${dexField("EV yield", detail.ev_yield)}
          ${dexField("Catch rate", detail.catch_rate)}
          ${dexField("Description", detail.description)}
        </dl>
        <h3>Level-up moves</h3>
        ${detailTable(["Level", "Move", "Power", "Accuracy", "PP"], levelMoves)}
        <h3>TM / HM moves</h3>
        ${detailTable(["TM", "Move", "Power", "Accuracy", "PP"], tmMoves)}
        <h3>Evolution</h3>
        ${detailTable(["From", "Condition", "To"], evolution)}
      ` : `<p class="muted">No Pokédex scan saved yet.</p>`}
      <div class="action-row">
        ${editor ? `<button type="button" data-edit-pokedex="${escapeHtml(detail.species)}">Edit Pokédex</button>` : ""}
        ${editor ? `<button type="button" data-delete-pokemon="${escapeHtml(detail.species)}">Delete</button>` : ""}
      </div>
      <h3>Routes found</h3>
      ${(routes.length ? routes : ["No area entry was logged before these tracker updates."]).map((place) => `<div class="list-row"><span>${escapeHtml(place)}</span></div>`).join("")}
      <div class="action-row">
        <button type="button" data-pokemon-tracker="1">Tracker updates (${(detail.sightings || []).length})</button>
        <button type="button" data-pokemon-battles="1">Wild battles (${(detail.battles || []).length})</button>
        <button type="button" data-pokemon-logs="1">Log entries (${(detail.log_entries || []).length})</button>
      </div>
      <h3>Battle items</h3>
      ${items.length ? detailTable(["Item", "How", "Route"], items) : `<p class="muted">No battle items logged yet.</p>`}
    `;
  }

  function openPokemonTracker() {
    const detail = state.pokemonDetail;
    if (!detail) return;
    const rows = (detail.sightings || []).map((row) => ({
      id: row.id,
      cells: [row.location, row.lifetime, row.chain, row.shinies, shortWhen(row.logged_at)],
    }));
    showModal(`
      <h2>Tracker updates: ${escapeHtml(detail.species)}</h2>
      ${rows.length ? detailTable(["Route", "Lifetime", "Chain", "Shinies", "Logged at"], rows, (row) => `data-open-log="${escapeHtml(row.id)}"`) : `<p class="muted">No tracker updates saved.</p>`}
      <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>
    `);
  }

  function uniqueBattleItems(rows) {
    const seen = new Set();
    const unique = [];
    (rows || []).forEach((row) => {
      const key = String(row.item || "").trim().toLocaleLowerCase();
      if (!key || seen.has(key)) return;
      seen.add(key);
      unique.push(row);
    });
    return unique;
  }

  function openPokemonBattles() {
    const detail = state.pokemonDetail;
    if (!detail) return;
    const rows = (detail.battles || []).map((row) => ({
      id: row.id,
      cells: [row.ally, row.amount, (row.opponents || []).join(", "), row.location, shortWhen(row.logged_at)],
    }));
    showModal(`
      <h2>Wild battles: ${escapeHtml(detail.species)}</h2>
      ${rows.length ? detailTable(["Your Pokémon", "Exp.", "Wild Pokémon", "Route", "Logged at"], rows, (row) => row.id ? `data-open-log="${escapeHtml(row.id)}"` : "") : `<p class="muted">No wild battles logged yet.</p>`}
      <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>
    `);
  }

  function openPokemonLogs() {
    const detail = state.pokemonDetail;
    if (!detail) return;
    const rows = (detail.log_entries || []).map((row) => ({
      id: row.event_id,
      cells: [row.status === "user" ? "User" : row.status, row.kind, row.summary],
    }));
    showModal(`
      <h2>Log entries: ${escapeHtml(detail.species)}</h2>
      ${rows.length ? detailTable(["Status", "Kind", "Summary"], rows, (row) => `data-open-log="${escapeHtml(row.id)}"`) : `<p class="muted">No log row recorded this Pokémon.</p>`}
      <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>
    `);
  }

  async function openLoggedEvent(id) {
    hideModal();
    state.logStatus = "all";
    state.logKind = "all";
    state.tabSearch = "";
    state.selectedLogId = id;
    await showView("logs", { keepSearch: true });
    const row = (state.rows || []).find((item) => String(item.id) === String(id));
    if (row) await openDetail("log", "", row.id);
    else setText("footer-status", "That log entry is not in the current log list.");
  }

  async function showItemInLog(item, eventId) {
    hideModal();
    state.logStatus = "all";
    state.logKind = "all";
    state.tabSearch = item || "";
    state.selectedLogId = eventId || null;
    await showView("logs", { keepSearch: true });
    const row = eventId
      ? (state.rows || []).find((entry) => String(entry.id) === String(eventId))
      : (state.rows || [])[0];
    if (row) await openDetail("log", "", row.id);
    else setText("footer-status", item ? `${item} has no log row in the current list.` : "That log entry is not in the current log list.");
  }

  function openItemLogs() {
    const detail = state.itemDetail;
    if (!detail) return;
    const rows = (detail.log_entries || []).map((row) => ({
      id: row.event_id,
      cells: [row.status === "user" ? "User" : row.status, row.kind, row.summary],
    }));
    showModal(`
      <h2>Log entries: ${escapeHtml(detail.item)}</h2>
      ${rows.length ? detailTable(["Status", "Kind", "Summary"], rows, (row) => `data-open-log="${escapeHtml(row.id)}"`) : `<p class="muted">No log row recorded this item. It was saved from an item scan.</p>`}
      <div class="action-row">
        ${rows.length ? `<button type="button" data-item-show-log="${escapeHtml(detail.item)}">Show in log</button>` : ""}
        <button type="button" data-close-modal="1">Close</button>
      </div>
    `);
  }

  async function openUnlockItem(name) {
    await showView("items");
    const card = document.querySelector(`#browse-grid .card[data-name="${CSS.escape(name)}"]`);
    if (card) {
      document.querySelectorAll(".card").forEach((node) => node.classList.remove("active"));
      card.classList.add("active");
      els.browseBody.classList.add("has-selection");
      card.scrollIntoView({ block: "nearest" });
    } else {
      els.browseBody.classList.add("has-selection");
    }
    await openDetail("item", name);
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function onOff(value) {
    return value ? "On" : "Off";
  }

  function retentionLabel(key) {
    return { "1h": "1 hour", "1d": "1 day", "3d": "3 days" }[key] || key || "1 day";
  }

  function hotkeyLabel(value) {
    return (value || "").trim() || "Off";
  }

  function folderLabel(path, fallback) {
    const text = String(path || "").trim();
    if (!text) return fallback;
    const parts = text.split(/[\\/]/).filter(Boolean);
    return parts[parts.length - 1] || text;
  }

  function setupValue(group, id, settings) {
    if (!settings) return "—";
    if (group === "file") {
      if (id === "data") return folderLabel(settings.data_dir, "—");
      if (id === "sheet") return folderLabel(settings.out_dir, "—");
      if (id === "readme") return settings.readme ? "Ready" : "Missing";
      if (id === "updates") return `v${settings.version}`;
      if (id === "restart") return "Close and reopen";
    }
    if (group === "view") {
      if (id === "mode") return settings.app_mode === settings.player_mode_name ? "Off" : "On";
      if (id === "player") {
        if (settings.app_mode !== settings.player_mode_name) return "Off";
        return settings.player_view === "wiki" ? "Wiki Mode" : "Journal Mode";
      }
      if (id === "spoilers") return onOff(settings.hide_spoilers);
      if (id === "retention") return retentionLabel(settings.picture_retention);
      if (id === "preserve") return onOff(settings.preserve_editor_photos);
    }
    if (group === "client") {
      if (id === "watch") return onOff(settings.watching);
      if (id === "xp") return onOff(settings.watch_xp);
      if (id === "rescan" || id === "pokedex" || id === "items" || id === "moves") {
        return settings.client ? "Client folder set" : "Client folder not set";
      }
      if (id === "export") return folderLabel(settings.out_dir, "—");
      if (id === "tour") return "Guided walkthrough";
    }
    if (group === "wiki") {
      if (id === "pages") return state.status ? `${state.status.wiki_pages} pages` : "—";
      if (id === "import") return "Items, Pokémon, Skills, Move Sets";
      if (id === "publish") return settings.wiki_login_saved ? "Ready" : "Login needed";
      if (id === "send") return "Confirmed logs";
      if (id === "login") return settings.wiki_login_saved ? settings.wiki_username : "Not saved";
      if (id === "logout") return settings.wiki_login_saved ? "Login saved" : "No saved login";
    }
    if (group === "hotkeys") {
      if (id === "screenshot") return hotkeyLabel(settings.screenshot_hotkey);
      if (id === "item_scan") return hotkeyLabel(settings.item_scan_hotkey);
      if (id === "pokedex_scan") return hotkeyLabel(settings.pokedex_scan_hotkey);
    }
    return "—";
  }

  function setupDetailPath(group, id, settings) {
    if (!settings) return "";
    if (group === "file" && id === "data") return settings.data_dir || "";
    if (group === "file" && id === "sheet") return settings.out_dir || "";
    if (group === "file" && id === "readme") return settings.readme || "";
    if (group === "client" && ["rescan", "pokedex", "items", "moves"].includes(id)) return settings.client || "";
    if (group === "client" && id === "export") return settings.out_dir || "";
    return "";
  }

  function renderSetup() {
    document.querySelectorAll("#setup-pills button").forEach((node) => {
      node.classList.toggle("active", node.dataset.setup === state.setupGroup);
    });
    const items = SETUP_GROUPS[state.setupGroup] || [];
    if (!state.setupItem || !items.some((item) => item.id === state.setupItem)) {
      state.setupItem = items[0] ? items[0].id : null;
    }
    els.setupList.innerHTML = items.map((item) => `
      <button class="setup-item${item.id === state.setupItem ? " active" : ""}" type="button" data-setup-item="${item.id}">
        <strong>${escapeHtml(item.label)}</strong>
        <span>${escapeHtml(setupValue(state.setupGroup, item.id, state.settings))}</span>
      </button>
    `).join("");
    const selected = items.find((item) => item.id === state.setupItem);
    if (!selected) {
      els.setupDetail.innerHTML = `<p class="muted">Select a setting to see what it does in the grabber.</p>`;
      return;
    }
    const extra = setupDetailPath(state.setupGroup, selected.id, state.settings);
    els.setupDetail.innerHTML = `
      <h2>${escapeHtml(selected.label)}</h2>
      <div class="meta">${pill(setupValue(state.setupGroup, selected.id, state.settings))}</div>
      <p class="body">${escapeHtml(selected.note)}</p>
      ${extra ? `<p class="muted">${escapeHtml(extra)}</p>` : ""}
      ${setupAction(state.setupGroup, selected.id, state.settings)}
    `;
  }

  async function loadSetup() {
    state.settings = await GrabberApi.call("get_settings");
    renderSetup();
  }

  function renderStatus(status) {
    state.status = status;
    setText("wiki-label", status.wiki_online ? "Wiki cache ready" : "Wiki cache empty");
    setText("wiki-meta", `Last cache ${status.wiki_updated}`);
    setText("side-pages", String(status.wiki_pages));
    setText("side-updated", status.wiki_updated);
    setText("mode-pill", status.player_mode ? "Player" : "Editor");
    const spoilerPill = document.getElementById("spoiler-pill");
    if (spoilerPill) spoilerPill.textContent = status.hide_spoilers ? "Hide Spoilers on" : "Hide Spoilers off";
    const publishPill = document.getElementById("publish-pill");
    if (publishPill) publishPill.hidden = Boolean(status.player_mode);
    const draftsNav = document.querySelector('#nav button[data-view="drafts"]');
    if (draftsNav) draftsNav.hidden = Boolean(status.player_mode);
    const watchPill = document.getElementById("watch-pill");
    if (watchPill) {
      watchPill.textContent = status.live ? (status.watching ? "Watching" : "Watch off") : "Preview";
      watchPill.classList.toggle("live", Boolean(status.watching));
      watchPill.disabled = !status.live;
    }
    noteTaskDone(status);
    if (state.busy && status.watch_message) {
      setText("footer-status", status.watch_message);
    } else if (!state.busy) {
      renderFooterStatus(true);
    }
    setText("footer-db", `Database ${status.db_size_label}`);
    setText("footer-cache", `Cache ${status.wiki_pages} pages`);
    setText("footer-version", `v${status.version}`);
    const recentKey = JSON.stringify((status.recent_logs || []).map((row) => [row.id, row.status, row.summary]));
    if (recentKey !== state.recentLogKey) {
      state.recentLogKey = recentKey;
      renderLogs(status.recent_logs || [], els.railLogs, true);
    }
    const progress = status.progress || {};
    const total = Math.round(((progress.pokemon || 0) + (progress.skills || 0) + (progress.items || 0)) / 3);
    setText("progress-total", `${total}%`);
    document.getElementById("progress-ring").style.background =
      `conic-gradient(var(--green) 0 ${total}%, #1b2a40 ${total}% 100%)`;
    document.getElementById("progress-list").innerHTML = [
      ["Pokémon", progress.pokemon || 0],
      ["Skills", progress.skills || 0],
      ["Items", progress.items || 0],
    ].map(([label, value]) => `<li><span>${label}</span><strong>${value}%</strong></li>`).join("");
    if (state.view === "dashboard" && state.settings) {
      const setupKey = [status.watching, status.hide_spoilers, status.player_mode, status.wiki_pages, status.app_mode].join("|");
      if (setupKey !== state.setupStatusKey) {
        state.setupStatusKey = setupKey;
        renderSetup();
      }
    }
  }

  function renderLogs(rows, target, compact) {
    if (!rows.length) {
      target.innerHTML = `<p class="muted">No matching log rows.</p>`;
      return;
    }
    target.innerHTML = rows.map((row) => `
      <article class="${compact ? "feed-card" : "card"}${String(row.id) === String(state.selectedLogId) ? " active" : ""}" data-kind="log" data-id="${row.id}">
        <div>
          <h3>${escapeHtml(row.subject || row.kind)}</h3>
          <p>${escapeHtml(row.summary)}</p>
          <div class="meta">${pill(row.kind)}${pill(row.status)}${row.location ? pill(row.location) : ""}</div>
        </div>
        <span class="muted">${escapeHtml(row.ago)}</span>
      </article>
    `).join("");
  }

  function pictureButtons(rowId, pictures) {
    if (!pictures.length) return `<button type="button" data-log-picture="${rowId}">Open picture</button>`;
    if (pictures.length === 1) {
      return `<button type="button" data-open-picture="${escapeHtml(pictures[0].path)}">Open picture</button>`;
    }
    return `<div class="picture-choices">${pictures.map((picture) => `<button type="button" data-open-picture="${escapeHtml(picture.path)}">${escapeHtml(picture.label)}</button>`).join("")}</div>`;
  }

  async function showLogDetail(row) {
    if (!row) {
      els.browseDetail.innerHTML = `<p class="muted">Select a log to see the saved details.</p>`;
      return;
    }
    state.selectedLogId = row.id;
    const editor = !(state.status && state.status.player_mode);
    const detail = await GrabberApi.call("get_event", { id: row.id });
    if (state.view !== "logs" || state.selectedLogId !== row.id) return;
    const pictures = (detail && detail.pictures) || [];
    els.browseDetail.innerHTML = `
      <h2>${escapeHtml(row.subject || row.kind)}</h2>
      <div class="meta">${pill(row.kind)}${pill(row.status)}${pill(row.ago)}</div>
      <p class="body">${escapeHtml(row.summary)}</p>
      <p class="muted">${escapeHtml(row.location || "")} ${escapeHtml(row.skill || "")}</p>
      <div class="action-row">
        ${editor ? `<button type="button" data-mark="confirmed">Confirm</button>
        <button type="button" data-mark="rejected">Reject</button>
        <button type="button" data-mark="raw">Mark raw</button>
        <button type="button" data-mark="user">Mark user</button>` : ""}
        <button type="button" data-log-edit="${row.id}">Edit</button>
        <button type="button" data-log-delete="${row.id}">Delete</button>
        ${pictureButtons(row.id, pictures)}
      </div>
    `;
  }

  function openSelectedLog(rows) {
    const selected = rows.find((row) => String(row.id) === String(state.selectedLogId)) || rows[0] || null;
    showLogDetail(selected);
    renderLogs(rows, els.browseGrid, false);
  }

  function pokemonTypes(row) {
    return String(row.types || "").split(/[\s/,|&+]+/).filter(Boolean)
      .map((type) => type[0].toUpperCase() + type.slice(1).toLowerCase());
  }

  function cardHtml(view, row) {
    if (view === "items") {
      return `<article class="card" data-kind="item" data-name="${escapeHtml(row.item)}">
        ${row.thumbnail_url ? `<img src="${escapeHtml(row.thumbnail_url)}" alt="">` : `<div class="skill-icon"></div>`}
        <h3>${escapeHtml(row.item)}</h3>
        <p>${escapeHtml(row.category || "No category yet")}</p>
        <div class="meta">${row.sell_value != null ? pill("$" + row.sell_value + " value") : ""}${row.has_description ? pill("Described") : pill("Needs text")}${row.needs_review ? pill("Needs review") : ""}${row.wiki_status && row.wiki_status !== "matches" ? pill(row.wiki_status) : ""}</div>
      </article>`;
    }
    if (view === "skills") {
      return `<article class="card" data-kind="skill" data-name="${escapeHtml(row.skill)}">
        ${row.thumbnail_url ? `<img src="${escapeHtml(row.thumbnail_url)}" alt="">` : `<div class="skill-icon"></div>`}
        <h3>${escapeHtml(row.skill)}</h3>
        <p>${escapeHtml(row.category || "Skill")}</p>
        <div class="meta">${pill(row.unlocks + " unlocks")}</div>
      </article>`;
    }
    if (view === "pokemon") {
      return `<article class="card" data-kind="pokemon" data-name="${escapeHtml(row.species)}">
        <div class="pokemon-heading">
          <span class="muted">#${escapeHtml(row.dex_number || "?")}</span>
          <div class="pokemon-types">${pokemonTypes(row).map(pill).join("") || pill("Unknown")}</div>
        </div>
        <h3>${escapeHtml(row.species)}</h3>
        <p>${escapeHtml(row.category || "Pokémon")}</p>
        <div class="meta">${row.encounters ? pill(row.encounters + " encounters") : ""}${(row.routes || []).slice(0, 2).map(pill).join("")}</div>
      </article>`;
    }
    if (view === "moves") {
      return `<article class="card" data-kind="move" data-name="${escapeHtml(row.identifier || row.name)}">
        <h3>${escapeHtml(row.name)}</h3>
        <p>${escapeHtml(row.description || "No description saved")}</p>
        <div class="meta">${pill(row.type || "Unknown")}${pill(row.category || "Move")}${row.power != null ? pill("Pow " + row.power) : ""}</div>
      </article>`;
    }
    return `<article class="card" data-kind="draft" data-name="${escapeHtml(row.title)}" data-draft-kind="${escapeHtml(row.kind || "")}">
      <h3>${escapeHtml(row.title)}</h3>
      <p>${escapeHtml(row.detail || "")}</p>
      <div class="meta">${pill(row.kind)}</div>
    </article>`;
  }

  async function loadBrowse(view, live = false) {
    const request = ++state.browseRequest;
    const revision = state.status?.revision;
    const titles = {
      logs: ["Log", "Saved play notes from the local database"],
      items: ["Items", "Visible items from the grabber catalog"],
      skills: ["Skills", "Saved skills stay visible"],
      pokemon: ["Pokémon", "Species saved in the local Pokédex"],
      moves: ["Move Sets", "Saved moves from the game pack and edits"],
      drafts: ["Drafts", "Pages the grabber can already name"],
    };
    const [title, meta] = titles[view] || ["Browse", ""];
    els.browseTitle.textContent = title;
    if (!live) els.browseMeta.textContent = meta;
    els.browseBody.classList.toggle("logs-layout", view === "logs");
    if (!live) {
      state.detailRequest++;
      state.browseRevision = null;
      els.browseBody.classList.toggle("has-selection", view === "logs");
      els.browseDetail.innerHTML = `<p class="muted">Select a card to see the saved details.</p>`;
    }
    if (view === "logs") {
      if (state.hideLocations == null) state.hideLocations = Boolean(state.status && state.status.hide_locations);
      if (state.hideSessions == null) state.hideSessions = Boolean(state.status && state.status.hide_sessions);
      const choices = await GrabberApi.call("list_log_filters");
      if (request !== state.browseRequest) return;
      state.logFilterChoices = choices;
      updateFilters(view, live);
      const rows = await GrabberApi.call("list_logs", {
        status: state.logStatus,
        kind: state.logKind,
        search: state.tabSearch,
        limit: 250,
        respect_hidden: state.logKind === "all",
        hide_locations: state.hideLocations,
        hide_sessions: state.hideSessions,
        event_id: state.selectedLogId || "",
      });
      if (request !== state.browseRequest) return;
      state.browseRevision = revision;
      const ordered = state.logSort === "oldest" ? rows.slice().reverse() : rows;
      state.rows = ordered;
      els.browseMeta.textContent = `${ordered.length} shown · Saved play notes from the local database`;
      openSelectedLog(ordered);
      return;
    }
    const method = {
      items: "list_items",
      skills: "list_skills",
      pokemon: "list_pokemon",
      moves: "list_moves",
      drafts: "list_drafts",
    }[view];
    const catalog = await GrabberApi.call(method, { search: "" });
    if (request !== state.browseRequest) return;
    if (live) {
      const active = els.browseGrid.querySelector(".card.active");
      if (active?.dataset.kind === "pokemon") {
        await openDetail("pokemon", active.dataset.name);
      } else if (active && ["item", "move"].includes(active.dataset.kind)) {
        const detail = await GrabberApi.call(`get_${active.dataset.kind}`, { name: active.dataset.name });
        if (request !== state.browseRequest) return;
        const stillSelected = active.matches(".active") && active.isConnected;
        if (stillSelected && detail?.item && document.getElementById("item-locations")) {
          // Only update read-only data: the form may contain unsaved edits.
          state.itemDetail = detail;
          setText("item-xp-rate", itemXpRate(detail));
          setText("item-log-count", `Log entries (${detail.log_entries.length})`);
          document.getElementById("item-locations").innerHTML = itemLocations(detail);
        } else if (stillSelected && detail?.learners && document.getElementById("move-learners")) {
          document.getElementById("move-learners").innerHTML = moveLearners(detail);
        }
      }
      if (request !== state.browseRequest) return;
    }
    state.browseRevision = revision;
    if (live && state.catalogView === view && JSON.stringify(catalog) === JSON.stringify(state.catalog)) {
      return;
    }
    state.catalog = catalog;
    state.catalogView = view;
    updateFilters(view, live);
    renderCatalogRows(view);
  }

  function catalogCount(rows, catalog) {
    return rows.length === catalog.length
      ? `${catalog.length} shown`
      : `${rows.length} shown · ${catalog.length} saved`;
  }

  function renderCatalogRows(view) {
    const catalog = state.catalog || [];
    const rows = applyBrowseFilters(view, catalog);
    state.rows = rows;
    els.browseMeta.textContent = catalogCount(rows, catalog);
    const active = els.browseGrid.querySelector(".card.active")?.dataset;
    els.browseGrid.innerHTML = rows.length
      ? rows.map((row) => cardHtml(view, row)).join("")
      : `<p class="muted">Nothing visible for this filter.</p>`;
    if (active) {
      const match = Array.from(els.browseGrid.children).find(({ dataset }) =>
        dataset.kind === active.kind && dataset.name === active.name && dataset.draftKind === active.draftKind);
      match?.classList.add("active");
    }
  }

  function uniqueSorted(values) {
    const seen = new Set();
    const unique = [];
    [...new Set(values.filter(Boolean))]
      .sort((a, b) => String(a).localeCompare(String(b), undefined, { sensitivity: "base" }))
      .forEach((value) => {
        const key = String(value).toLocaleLowerCase();
        if (seen.has(key)) return;
        seen.add(key);
        unique.push(value);
      });
    return unique;
  }

  function matchesSearch(row, fields) {
    const needle = (state.tabSearch || "").trim().toLocaleLowerCase();
    if (!needle) return true;
    return fields.map((field) => String(row[field] || "")).join(" ").toLocaleLowerCase().includes(needle);
  }

  function compareText(a, b) {
    return String(a || "").localeCompare(String(b || ""), undefined, { sensitivity: "base" });
  }

  function applyBrowseFilters(view, catalog) {
    let rows = catalog.slice();
    if (view === "items") {
      rows = rows.filter((row) => {
        const parts = String(row.category || "").split(",").map((part) => part.trim()).filter(Boolean);
        const categoryOk = state.itemCategory === "All categories"
          || (state.itemCategory === "New" && row.is_new)
          || (state.itemCategory === "(No category)" && !parts.length)
          || parts.some((part) => part.toLocaleLowerCase() === state.itemCategory.toLocaleLowerCase());
        return categoryOk
          && (!state.itemMissing || !row.has_thumbnail || !row.has_description)
          && (!state.itemReview || row.needs_review)
          && (!state.itemWiki || row.wiki_status === "differs" || row.wiki_status === "missing")
          && matchesSearch(row, ["item", "category", "description", "wiki_page", "wiki_status"]);
      });
      rows.sort((a, b) => {
        if (state.itemSort === "category") return compareText(a.category, b.category) || compareText(a.item, b.item);
        if (state.itemSort === "value") return ((b.sell_value ?? -1) - (a.sell_value ?? -1)) || compareText(a.item, b.item);
        if (state.itemSort === "description") return Number(b.has_description) - Number(a.has_description) || compareText(a.item, b.item);
        if (state.itemSort === "thumbnail") return Number(b.has_thumbnail) - Number(a.has_thumbnail) || compareText(a.item, b.item);
        if (state.itemSort === "review") return Number(b.needs_review) - Number(a.needs_review) || compareText(a.item, b.item);
        if (state.itemSort === "wiki") return compareText(a.wiki_status, b.wiki_status) || compareText(a.item, b.item);
        return compareText(a.item, b.item);
      });
    }
    if (view === "skills") {
      rows = rows.filter((row) => (
        (state.skillCategory === "All categories" || (row.category || "") === state.skillCategory)
        && matchesSearch(row, ["skill", "category", "general_info"])
      ));
      rows.sort((a, b) => {
        if (state.skillSort === "category") return compareText(a.category, b.category) || compareText(a.skill, b.skill);
        if (state.skillSort === "unlocks") return (b.unlocks || 0) - (a.unlocks || 0) || compareText(a.skill, b.skill);
        return compareText(a.skill, b.skill);
      });
    }
    if (view === "pokemon") {
      const selectedTypes = [state.pokemonType1, state.pokemonType2].filter((type) => type !== "All types");
      rows = rows.filter((row) => (
        (state.pokemonRoute === "All routes" || (row.routes || []).some((route) => route.toLocaleLowerCase() === state.pokemonRoute.toLocaleLowerCase()))
        && selectedTypes.every((type) => pokemonTypes(row).includes(type))
        && (state.pokemonLoot === "All Pokémon" || (state.pokemonLoot === "Stolen items" && row.has_stolen))
        && (!state.pokemonReview || row.needs_review)
        && (!state.pokemonWiki || row.wiki_status === "differs" || row.wiki_status === "missing")
        && matchesSearch(row, ["species", "dex_number", "types", "category", "description"])
      ));
      rows.sort((a, b) => {
        if (state.pokemonSort === "species") return compareText(a.species, b.species);
        if (state.pokemonSort === "type") return compareText(a.types, b.types) || compareText(a.species, b.species);
        if (state.pokemonSort === "encounters") return (b.encounters || 0) - (a.encounters || 0) || compareText(a.species, b.species);
        if (state.pokemonSort === "routes") return compareText((a.routes || []).join(", "), (b.routes || []).join(", ")) || compareText(a.species, b.species);
        if (state.pokemonSort === "review") return Number(b.needs_review) - Number(a.needs_review) || compareText(a.species, b.species);
        if (state.pokemonSort === "wiki") return compareText(a.wiki_status, b.wiki_status) || compareText(a.species, b.species);
        const left = Number.parseInt(String(a.dex_number || "").replace(/\D/g, ""), 10);
        const right = Number.parseInt(String(b.dex_number || "").replace(/\D/g, ""), 10);
        return ((Number.isFinite(left) ? left : 9999) - (Number.isFinite(right) ? right : 9999)) || compareText(a.species, b.species);
      });
    }
    if (view === "moves") {
      rows = rows.filter((row) => (
        (state.moveType === "All types" || (row.type || "") === state.moveType)
        && (state.moveCategory === "All categories" || (row.category || "") === state.moveCategory)
        && (!state.moveReview || row.needs_review)
        && (!state.moveWiki || row.wiki_status === "differs" || row.wiki_status === "missing")
        && matchesSearch(row, ["name", "type", "category", "description"])
      ));
      rows.sort((a, b) => {
        if (state.moveSort === "type") return compareText(a.type, b.type) || compareText(a.name, b.name);
        if (state.moveSort === "category") return compareText(a.category, b.category) || compareText(a.name, b.name);
        if (state.moveSort === "power") return ((b.power ?? -1) - (a.power ?? -1)) || compareText(a.name, b.name);
        if (state.moveSort === "accuracy") return ((b.accuracy ?? -1) - (a.accuracy ?? -1)) || compareText(a.name, b.name);
        if (state.moveSort === "pp") return ((b.pp ?? -1) - (a.pp ?? -1)) || compareText(a.name, b.name);
        if (state.moveSort === "priority") return ((b.priority ?? -99) - (a.priority ?? -99)) || compareText(a.name, b.name);
        if (state.moveSort === "review") return Number(b.needs_review) - Number(a.needs_review) || compareText(a.name, b.name);
        if (state.moveSort === "wiki") return compareText(a.wiki_status, b.wiki_status) || compareText(a.name, b.name);
        return compareText(a.name, b.name);
      });
    }
    if (view === "drafts") {
      rows = rows.filter((row) => (
        (state.draftKind === "All drafts" || row.kind === state.draftKind)
        && matchesSearch(row, ["title", "kind", "detail"])
      ));
      rows.sort((a, b) => {
        if (state.draftSort === "kind") return compareText(a.kind, b.kind) || compareText(a.title, b.title);
        return compareText(a.title, b.title);
      });
    }
    return rows;
  }

  function optionList(values, selected) {
    const labels = {
      all: "All",
      newest: "Newest first",
      oldest: "Oldest first",
      item: "Item",
      category: "Category",
      value: "Value",
      thumbnail: "Thumbnail",
      description: "Description",
      review: "Needs review",
      wiki: "Wiki status",
      skill: "Skill",
      unlocks: "Unlocks",
      dex: "No.",
      species: "Pokémon",
      encounters: "Encounters",
      routes: "Routes found",
      name: "Move",
      type: "Type",
      power: "Power",
      accuracy: "Accuracy",
      pp: "PP",
      priority: "Priority",
      title: "Page",
      kind: "Kind",
    };
    return values.map((value) => {
      const label = labels[value] || value;
      return `<option value="${escapeHtml(value)}"${value === selected ? " selected" : ""}>${escapeHtml(label)}</option>`;
    }).join("");
  }

  function searchField() {
    return `
      <label class="filter-field">
        <span>Search</span>
        <input id="tab-search" type="search" value="${escapeHtml(state.tabSearch)}" placeholder="Search this tab">
      </label>
    `;
  }

  function checkField(id, label, checked) {
    return `<label class="filter-check"><input id="${id}" type="checkbox"${checked ? " checked" : ""}> ${escapeHtml(label)}</label>`;
  }

  function updateFilters(view, live) {
    if (!live) return renderFilters(view);
    // Update new routes/categories without replacing the search field while typing.
    const next = document.createElement("div");
    renderFilters(view, next);
    next.querySelectorAll("select").forEach((select) => {
      const current = els.browseFilters.querySelector(`#${select.id}`);
      if (current && current.innerHTML !== select.innerHTML) current.innerHTML = select.innerHTML;
    });
  }

  function renderFilters(view, target = els.browseFilters) {
    if (view === "logs") {
      const statuses = ["all", "raw", "confirmed", "user", "rejected"];
      const kinds = ["all", ...(state.logFilterChoices.kinds || []), ...(state.logFilterChoices.skills || [])];
      target.innerHTML = `
        <label class="filter-field">
          <span>Status</span>
          <select id="log-status">${optionList(statuses, state.logStatus)}</select>
        </label>
        <label class="filter-field">
          <span>Filter</span>
          <select id="log-kind">${optionList(kinds, state.logKind)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="log-sort">${optionList(["newest", "oldest"], state.logSort)}</select>
        </label>
        ${searchField()}
        ${checkField("log-hide-locations", "Hide locations", state.hideLocations)}
        ${checkField("log-hide-sessions", "Hide sessions", state.hideSessions)}
        <button type="button" data-run="clean_up_battles">Clean up battles</button>
        <button type="button" data-open-note="1">Add note</button>
      `;
      return;
    }
    if (view === "items") {
      const categories = ["All categories", "New", ...uniqueSorted((state.catalog || []).flatMap((row) => String(row.category || "").split(",").map((part) => part.trim())))];
      if ((state.catalog || []).some((row) => !String(row.category || "").trim())) categories.push("(No category)");
      target.innerHTML = `
        <label class="filter-field">
          <span>Category</span>
          <select id="item-category">${optionList(categories, state.itemCategory)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="item-sort">${optionList(["item", "category", "value", "thumbnail", "description", "review", "wiki"], state.itemSort)}</select>
        </label>
        ${searchField()}
        ${checkField("item-missing", "Missing thumbnail or description", state.itemMissing)}
        ${checkField("item-review", "Needs review", state.itemReview)}
        ${checkField("item-wiki", "Wiki differs", state.itemWiki)}
        <button type="button" data-clear-filters>Clear filters</button>
        <button type="button" data-scan="item">${state.status && state.status.item_scan ? "Stop item scan" : "Item scan"}</button>
      `;
      return;
    }
    if (view === "skills") {
      const categories = ["All categories", ...uniqueSorted((state.catalog || []).map((row) => row.category))];
      target.innerHTML = `
        <label class="filter-field">
          <span>Category</span>
          <select id="skill-category">${optionList(categories, state.skillCategory)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="skill-sort">${optionList(["skill", "category", "unlocks"], state.skillSort)}</select>
        </label>
        ${searchField()}
        <button type="button" data-scan="skill">${state.status && state.status.skill_scan ? "Stop skill scan" : "Skill scan"}</button>
      `;
      return;
    }
    if (view === "pokemon") {
      const routes = ["All routes", ...uniqueSorted((state.catalog || []).flatMap((row) => row.routes || []))];
      const types = ["All types", ...uniqueSorted(state.catalog.flatMap(pokemonTypes))];
      target.innerHTML = `
        <label class="filter-field">
          <span>Route</span>
          <select id="pokemon-route">${optionList(routes, state.pokemonRoute)}</select>
        </label>
        <label class="filter-field">
          <span>Type 1</span>
          <select id="pokemon-type-1">${optionList(types, state.pokemonType1)}</select>
        </label>
        <label class="filter-field">
          <span>Type 2</span>
          <select id="pokemon-type-2">${optionList(types, state.pokemonType2)}</select>
        </label>
        <label class="filter-field">
          <span>Loot</span>
          <select id="pokemon-loot">${optionList(["All Pokémon", "Stolen items"], state.pokemonLoot)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="pokemon-sort">${optionList(["dex", "species", "type", "encounters", "routes", "review", "wiki"], state.pokemonSort)}</select>
        </label>
        ${searchField()}
        ${checkField("pokemon-review", "Needs review", state.pokemonReview)}
        ${checkField("pokemon-wiki", "Wiki differs", state.pokemonWiki)}
        <button type="button" data-clear-filters>Clear filters</button>
        <button type="button" data-scan="pokedex">${state.status && state.status.pokedex_scan ? "Stop Pokédex scan" : "Pokédex scan"}</button>
      `;
      return;
    }
    if (view === "moves") {
      const types = ["All types", ...uniqueSorted((state.catalog || []).map((row) => row.type))];
      const categories = ["All categories", ...uniqueSorted((state.catalog || []).map((row) => row.category))];
      target.innerHTML = `
        <label class="filter-field">
          <span>Type</span>
          <select id="move-type">${optionList(types, state.moveType)}</select>
        </label>
        <label class="filter-field">
          <span>Category</span>
          <select id="move-category">${optionList(categories, state.moveCategory)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="move-sort">${optionList(["name", "type", "category", "power", "accuracy", "pp", "priority", "review", "wiki"], state.moveSort)}</select>
        </label>
        ${searchField()}
        ${checkField("move-review", "Needs review", state.moveReview)}
        ${checkField("move-wiki", "Wiki differs", state.moveWiki)}
      `;
      return;
    }
    if (view === "drafts") {
      target.innerHTML = `
        <label class="filter-field">
          <span>Kind</span>
          <select id="draft-kind">${optionList(["All drafts", "Item", "Shop", "Pokémon", "Skill", "Move", "Location"], state.draftKind)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="draft-sort">${optionList(["title", "kind"], state.draftSort)}</select>
        </label>
        ${searchField()}
      `;
      return;
    }
    target.innerHTML = "";
  }

  function itemLocations(detail) {
    return (detail.locations || []).map((line) => `<div class="list-row"><span>${escapeHtml(line)}</span></div>`).join("")
      || `<p class="muted">No harvest location logged yet.</p>`;
  }

  function moveLearners(detail) {
    const rows = (detail.learners || []).map(({ species, method }) => ({ cells: [species, method] }));
    return `<h3>Pokémon that can learn this move (${rows.length})</h3>` +
      (rows.length ? detailTable(["Pokémon", "How to learn"], rows)
        : `<p class="muted">No matching Pokémon in the visible Pokédex.</p>`);
  }

  async function openDetail(kind, name, id) {
    const request = ++state.detailRequest;
    const view = state.view;
    if (kind === "log") {
      const row = (state.rows || []).find((item) => String(item.id) === String(id))
        || (state.status.recent_logs || []).find((item) => String(item.id) === String(id));
      if (!row) return;
      state.selectedLogId = row.id;
      if (state.view === "dashboard") {
        showView("logs");
        return;
      }
      showLogDetail(row);
      document.querySelectorAll("#browse-grid .card").forEach((node) => {
        node.classList.toggle("active", String(node.dataset.id) === String(row.id));
      });
      return;
    }
    const getters = {
      item: "get_item",
      skill: "get_skill",
      pokemon: "get_pokemon",
      move: "get_move",
    };
    if (kind === "draft") {
      const activeDraft = document.querySelector("#browse-grid .card.active");
      const draftKind = (activeDraft && activeDraft.dataset.draftKind) || cardKind(name);
      const draft = await GrabberApi.call("get_draft", { title: name, kind: draftKind });
      if (request !== state.detailRequest || view !== state.view) return;
      state.draftTitle = name;
      state.draftKindName = draftKind || (draft && draft.kind) || "";
      els.browseDetail.innerHTML = `
        <h2>${escapeHtml(name)}</h2>
        <div class="action-row">
          <button type="button" data-copy-draft="1">Copy draft</button>
          <button type="button" data-compare-draft="1">Compare</button>
          <button type="button" data-open-draft="${escapeHtml(name)}">Open wiki page</button>
        </div>
        <pre>${escapeHtml((draft && draft.text) || "No draft text saved.")}</pre>
      `;
      state.draftText = (draft && draft.text) || "";
      return;
    }
    const detail = await GrabberApi.call(getters[kind], { name });
    if (request !== state.detailRequest || view !== state.view) return;
    if (!detail || !Object.keys(detail).length) {
      els.browseDetail.innerHTML = `<p class="muted">That record is hidden or missing.</p>`;
      return;
    }
    if (kind === "item") {
      state.itemDetail = detail;
      const shops = (detail.shops || []).map((shop) => `<div class="action-row"><span>${escapeHtml(shop.store || "")}${shop.cost != null ? " · " + shop.cost : ""}</span><button type="button" data-remove-seller="${escapeHtml(shop.store || "")}">Remove</button></div>`).join("");
      const licenseChoices = detail.media_license_choices && detail.media_license_choices.length
        ? detail.media_license_choices
        : ["Screenshot", "Fair use", "Copyright", "CC0", "CC-BY-SA", "Wikimedia"];
      const license = detail.media_license || "Screenshot";
      const licenseOptions = licenseChoices.map((label) => {
        const selected = String(label) === String(license) ? " selected" : "";
        return `<option value="${escapeHtml(label)}"${selected}>${escapeHtml(label)}</option>`;
      }).join("");
      els.browseDetail.innerHTML = `
        ${detail.thumbnail_url ? `<img src="${escapeHtml(detail.thumbnail_url)}" alt="">` : ""}
        <h2>${escapeHtml(detail.item)}</h2>
        <p id="item-xp-rate">${escapeHtml(itemXpRate(detail))}</p>
        <div class="form-grid">
          <label>Item name<input id="item-name" value="${escapeHtml(detail.item)}"></label>
          <label>Category<input id="item-category-edit" value="${escapeHtml(detail.category || "")}"></label>
          <label>Value<input id="item-value" value="${escapeHtml(detail.sell_value ?? "")}"></label>
          <label>Wiki page<input id="item-wiki-page" value="${escapeHtml(detail.wiki_page || "")}"></label>
          <label>Media license<select id="item-license">${licenseOptions}</select></label>
          <label>Description<textarea id="item-description">${escapeHtml(detail.description || "")}</textarea></label>
        </div>
        <div class="action-row">
          <button class="primary" type="button" data-save-item="${escapeHtml(detail.item)}">Save description</button>
          <button type="button" data-rename-item="${escapeHtml(detail.item)}">Rename</button>
          <button type="button" data-delete-item="${escapeHtml(detail.item)}">Delete</button>
          <label class="filter-check">Set picture<input id="item-picture" type="file" accept="image/*"></label>
          <button type="button" data-clear-picture="${escapeHtml(detail.item)}">Clear picture</button>
          <button type="button" id="item-log-count" data-item-logs="1">Log entries (${(detail.log_entries || []).length})</button>
          <button type="button" data-item-show-log="${escapeHtml(detail.item)}">Show in log</button>
        </div>
        <h3>Locations found</h3>
        <div id="item-locations">${itemLocations(detail)}</div>
        <div class="form-grid">
          <label>Seller<input id="seller-name" placeholder="Shop or NPC"></label>
          <label>Buy cost<input id="seller-cost" placeholder="Optional"></label>
        </div>
        <div class="action-row"><button type="button" data-add-seller="${escapeHtml(detail.item)}">Add seller</button></div>
        ${shops || `<p class="muted">No sellers saved.</p>`}
      `;
      return;
    }
    if (kind === "skill") {
      state.skillDetail = detail;
      if (state.selected !== detail.skill) state.skillEditing = false;
      state.selected = detail.skill;
      renderSkillDetail(detail);
      return;
    }
    if (kind === "pokemon") {
      state.pokemonDetail = detail;
      state.selected = detail.species;
      renderPokemonDetail(detail);
      return;
    }
    els.browseDetail.innerHTML = `
      <h2>${escapeHtml(detail.name)}</h2>
      <div class="meta">${pill(detail.type || "Unknown")}${pill(detail.category || "Move")}</div>
      <p>Power ${escapeHtml(detail.power ?? "—")} · Accuracy ${escapeHtml(detail.accuracy ?? "—")} · PP ${escapeHtml(detail.pp ?? "—")}</p>
      <div class="form-grid">
        <label>Description<textarea id="move-description">${escapeHtml(detail.description || "")}</textarea></label>
      </div>
      <div class="action-row">
        <button class="primary" type="button" data-save-move="${escapeHtml(detail.identifier || detail.name)}">Save description</button>
        <button type="button" data-edit-move="${escapeHtml(detail.identifier || detail.name)}">Edit move</button>
        <button type="button" data-delete-move="${escapeHtml(detail.identifier || detail.name)}">Delete</button>
      </div>
      <div id="move-learners">${moveLearners(detail)}</div>
    `;
  }

  function cardKind(name) {
    const card = document.querySelector(`#browse-grid .card.active`);
    if (card && card.dataset.draftKind) return card.dataset.draftKind;
    return card ? (state.catalog.find((row) => row.title === name) || {}).kind || "" : "";
  }

  async function openDraftCompare(title, kind) {
    const page = title || state.draftTitle || "";
    const draftKind = kind || state.draftKindName || "";
    if (!page) {
      setText("footer-status", "Choose a draft first.");
      return;
    }
    const compared = await GrabberApi.call("compare_draft", { title: page, kind: draftKind });
    showModal(`
      <h2>Compare: ${escapeHtml(page)}</h2>
      <div class="compare-grid">
        <section>
          <h3>Grabber draft</h3>
          <pre>${escapeHtml((compared && compared.proposed) || "No draft text saved.")}</pre>
        </section>
        <section>
          <h3>Current wiki text</h3>
          <pre>${escapeHtml((compared && compared.current) || "No current wiki text to show.")}</pre>
        </section>
      </div>
      <div class="action-row">
        <button type="button" data-copy-draft="1">Copy draft</button>
        <button type="button" data-open-draft="${escapeHtml(page)}">Open wiki page</button>
        <button type="button" data-close-modal="1">Close</button>
      </div>
    `);
    if (compared && compared.proposed) state.draftText = compared.proposed;
  }

  async function refresh() {
    const status = await GrabberApi.call("get_status");
    renderStatus(status);
    if (state.view === "dashboard") {
      await loadSetup();
      return;
    }
    if (state.view !== "dashboard") {
      await loadBrowse(state.view);
    }
  }

  function setupAction(group, id, settings) {
    if (!settings) return "";
    const live = Boolean(settings.live);
    if (!live && !(group === "wiki" && id === "import") && !(group === "view" && (id === "mode" || id === "player"))) {
      return `<p class="muted">Preview can browse. Actions run in the grabber window.</p>`;
    }
    if (group === "file" && id === "data") return actionButton("open_data_folder", "Open data folder");
    if (group === "file" && id === "sheet") return actionButton("open_spreadsheet", "Open spreadsheet");
    if (group === "file" && id === "readme") return actionButton("open_readme", "Open readme");
    if (group === "file" && id === "updates") return actionButton("check_updates", "Check for updates");
    if (group === "file" && id === "restart") return actionButton("restart_tool", "Restart tool");
    if (group === "view" && id === "mode") {
      if (settings.app_mode !== settings.player_mode_name) return `<p class="muted">Editor Mode is on.</p>`;
      return `${live ? "" : `<p class="muted">Preview can browse. Actions run in the grabber window.</p>`}<button type="button" data-run="set_app_mode" data-payload="${escapeHtml(JSON.stringify({ mode: settings.editor_mode }))}"${live ? "" : " disabled"}>Switch to</button>`;
    }
    if (group === "view" && id === "player") {
      if (settings.app_mode !== settings.player_mode_name) {
        return `${live ? "" : `<p class="muted">Preview can browse. Actions run in the grabber window.</p>`}<button type="button" data-run="set_app_mode" data-payload="${escapeHtml(JSON.stringify({ mode: settings.player_mode_name, player_view: settings.player_view === "wiki" ? "wiki" : "journal" }))}"${live ? "" : " disabled"}>Switch to</button>`;
      }
      return `<div class="setup-actions">
        ${live ? "" : `<p class="muted">Preview can browse. Actions run in the grabber window.</p>`}
        <button type="button" data-run="set_app_mode" data-payload="${escapeHtml(JSON.stringify({ mode: settings.player_mode_name, player_view: "journal" }))}"${live ? "" : " disabled"}>Journal Mode</button>
        <button type="button" data-run="set_app_mode" data-payload="${escapeHtml(JSON.stringify({ mode: settings.player_mode_name, player_view: "wiki" }))}"${live ? "" : " disabled"}>Wiki Mode</button>
      </div>`;
    }
    if (group === "view" && id === "spoilers") return actionButton("set_hide_spoilers", settings.hide_spoilers ? "Turn Hide Spoilers off" : "Turn Hide Spoilers on", { enabled: !settings.hide_spoilers });
    if (group === "view" && id === "retention") {
      return `<div class="setup-actions">
        ${actionButton("set_picture_retention", "1 hour", { key: "1h" })}
        ${actionButton("set_picture_retention", "1 day", { key: "1d" })}
        ${actionButton("set_picture_retention", "3 days", { key: "3d" })}
      </div>`;
    }
    if (group === "view" && id === "preserve") return actionButton("set_preserve_photos", settings.preserve_editor_photos ? "Stop preserving editor photos" : "Preserve editor photos", { enabled: !settings.preserve_editor_photos });
    if (group === "client" && id === "watch") return `<button class="text-btn" type="button" data-toggle="watch">${settings.watching ? "Stop watching" : "Start watching"}</button>`;
    if (group === "client" && id === "xp") return `<button class="text-btn" type="button" data-toggle="xp">${settings.watch_xp ? "Turn off XP reading" : "Turn on XP reading"}</button>`;
    if (group === "client" && id === "rescan") return actionButton("rescan_client", "Rescan client files");
    if (group === "client" && id === "export") return actionButton("export_local_packs", "Export packs");
    if (group === "client" && id === "tour") return `<button type="button" data-start-tour="1">Start tour</button>`;
    if (group === "wiki" && id === "pages") return actionButton("download_wiki_pages", "Update wiki pages");
    if (group === "wiki" && id === "import") {
      return `${live ? "" : `<p class="muted">Preview can browse. Actions run in the grabber window.</p>`}<div class="setup-actions">
        <label class="filter-check"><input type="checkbox" data-wiki-kind="items" checked> Items</label>
        <label class="filter-check"><input type="checkbox" data-wiki-kind="pokemon" checked> Pokémon</label>
        <label class="filter-check"><input type="checkbox" data-wiki-kind="skills" checked> Skills</label>
        <label class="filter-check"><input type="checkbox" data-wiki-kind="moves" checked> Move Sets</label>
        <button type="button" data-import-wiki="1"${live ? "" : " disabled"}>Import from Wiki</button>
      </div>`;
    }
    if (group === "wiki" && id === "publish") return settings.player_mode ? `<p class="muted">Publish is available in Editor mode.</p>` : actionButton("publish_preview", "Publish wiki changes");
    if (group === "wiki" && id === "send") {
      return settings.player_mode ? `<p class="muted">Send confirmed logs is available in Editor mode.</p>` : `<div class="setup-actions"><label>Name on the email<input id="share-name"></label>${actionButton("send_confirmed", "Send confirmed logs")}</div>`;
    }
    if (group === "wiki" && id === "login") {
      return `<div class="setup-actions">
        <label>Bot username<input id="wiki-user" value="${escapeHtml(settings.wiki_username || "")}"></label>
        <label>Bot password<input id="wiki-pass" type="password"></label>
        <button type="button" data-wiki-login="1">Sign in</button>
      </div>`;
    }
    if (group === "wiki" && id === "logout") return actionButton("wiki_logout", "Wiki logout");
    if (group === "hotkeys") {
      const value = id === "screenshot" ? settings.screenshot_hotkey : id === "item_scan" ? settings.item_scan_hotkey : settings.pokedex_scan_hotkey;
      return `<div class="setup-actions"><label>Shortcut<input id="hotkey-binding" value="${escapeHtml(value || "")}"></label><button type="button" data-save-hotkey="${id}">Save shortcut</button></div>`;
    }
    return "";
  }

  function actionButton(method, label, payload) {
    return `<button type="button" data-run="${method}" data-payload="${escapeHtml(JSON.stringify(payload || {}))}">${escapeHtml(label)}</button>`;
  }

  async function toggleWatch() {
    if (!state.status || !state.status.live) return;
    await GrabberApi.call("set_watching", { enabled: !state.status.watching });
    await refresh();
  }

  async function toggleXp() {
    if (!state.settings || !state.settings.live) return;
    await GrabberApi.call("set_watch_xp", { enabled: !state.settings.watch_xp });
    await loadSetup();
    await refresh();
  }

  async function runAction(method, payload) {
    const busy = ACTION_BUSY[method];
    if (busy) {
      state.busy = true;
      setText("footer-status", busy);
    }
    try {
      const result = await GrabberApi.call(method, payload || {});
      if (result && result.ok === false) throw new Error(result.message || result.error || "Action failed");
      if (result && result.message) setText("footer-status", result.message);
      if (method === "publish_preview" && result && result.plan) {
        showPublishModal(result);
        return result;
      }
      if (method === "check_updates" && result && result.update) {
        showModal(`<h2>Update available</h2><p>${escapeHtml(result.update.notes || result.message)}</p><div class="action-row"><button type="button" data-run="open_update" data-payload="${escapeHtml(JSON.stringify({ url: result.update.installer || result.update.page }))}">Download</button><button type="button" data-close-modal="1">Later</button></div>`);
      }
      await refresh();
      if (result && result.message) setText("footer-status", result.message);
      return result;
    } finally {
      state.busy = false;
    }
  }

  function showModal(html) {
    const modal = document.getElementById("modal");
    document.getElementById("modal-card").innerHTML = html;
    modal.hidden = false;
  }

  function hideModal() {
    document.getElementById("modal").hidden = true;
  }

  function hideMenu() {
    document.getElementById("context-menu").hidden = true;
  }

  const PUBLISH_CATEGORIES = [
    ["Items", ["creates", "updates"]],
    ["Shops", ["shop_creates", "shop_updates"]],
    ["Locations", ["location_updates"]],
    ["Pokémon", ["pokemon_updates"]],
    ["Skills", ["skills_updates", "skill_creates", "skill_updates"]],
    ["Moves", ["move_creates", "move_updates"]],
  ];
  const PUBLISH_HEADINGS = {
    creates: "Create item pages",
    updates: "Update item pages",
    shop_creates: "Create shop pages",
    shop_updates: "Update shop pages",
    location_updates: "Update location pages",
    pokemon_updates: "Replace Pokémon pages",
    skills_updates: "Update Skills page",
    skill_creates: "Create skill pages",
    skill_updates: "Update skill pages",
    move_creates: "Create move pages",
    move_updates: "Update move pages",
  };

  function publishPageId(key, name) {
    return `${key}\n${name}`;
  }

  function isPublishSpoiler(key, name) {
    const spoilers = (state.publish && state.publish.spoilers) || {};
    return (spoilers[key] || []).some((item) => String(item).toLowerCase() === String(name).toLowerCase());
  }

  function categoryPages(keys) {
    const plan = (state.publish && state.publish.plan) || {};
    const pages = [];
    keys.forEach((key) => {
      (plan[key] || []).forEach((name) => pages.push([key, name]));
    });
    return pages;
  }

  function renderPublishModal() {
    const publish = state.publish;
    if (!publish) return;
    const hold = Boolean(publish.hold);
    showModal(`
      <h2>Publish wiki changes</h2>
      <p class="muted">Signed in as ${escapeHtml(publish.username || "")}</p>
      <label class="filter-check"><input id="hold-spoilers" type="checkbox"${hold ? " checked" : ""}> Hold back spoilers</label>
      <p class="muted">Check a category to include its pages, or open Show pages to pick individual pages. Hold back spoilers starts checked, so unseen imported or starter pages stay unchecked unless you select them.</p>
      ${PUBLISH_CATEGORIES.map(([label, keys]) => {
        const pages = categoryPages(keys);
        if (!pages.length) return "";
        const checkedCount = pages.filter(([key, name]) => publish.chosen.has(publishPageId(key, name))).length;
        const open = Boolean(publish.open[label]);
        return `
          <div class="publish-category">
            <div class="publish-category-head">
              <label class="filter-check"><input type="checkbox" data-publish-category="${escapeHtml(label)}"${checkedCount ? " checked" : ""}> ${escapeHtml(label)} (${pages.length})</label>
              <button type="button" data-publish-pages="${escapeHtml(label)}">${open ? "Hide pages" : "Show pages"}</button>
            </div>
            <div class="publish-pages"${open ? "" : " hidden"}>
              ${keys.map((key) => {
                const names = (publish.plan[key] || []);
                if (!names.length) return "";
                return `<p class="muted">${escapeHtml(PUBLISH_HEADINGS[key] || key)} (${names.length})</p>` + names.map((name) => {
                  const spoiler = isPublishSpoiler(key, name);
                  const checked = publish.chosen.has(publishPageId(key, name));
                  return `<label class="filter-check"><input type="checkbox" data-publish-page="${escapeHtml(key)}" value="${escapeHtml(name)}"${checked ? " checked" : ""}> ${escapeHtml(spoiler ? `${name} (spoiler)` : name)}</label>`;
                }).join("");
              }).join("")}
            </div>
          </div>
        `;
      }).join("")}
      <p class="muted">Skip ${ (publish.skips || []).length } page${(publish.skips || []).length === 1 ? "" : "s"}, including pages that still need review or are custom articles.</p>
      <div class="action-row">
        <button type="button" data-publish-all="1">Select all</button>
        <button type="button" data-publish-none="1">Select none</button>
        <button class="primary" type="button" data-publish-selected="1">Publish checked pages</button>
        <button type="button" data-close-modal="1">Cancel</button>
      </div>
    `);
    document.querySelectorAll("[data-publish-category]").forEach((node) => {
      const keys = (PUBLISH_CATEGORIES.find(([label]) => label === node.dataset.publishCategory) || [])[1] || [];
      const pages = categoryPages(keys);
      const checkedCount = pages.filter(([key, name]) => publish.chosen.has(publishPageId(key, name))).length;
      node.indeterminate = checkedCount > 0 && checkedCount < pages.length;
    });
  }

  function showPublishModal(result) {
    const chosen = new Set();
    const hold = Boolean(result.hold_spoilers);
    const spoilers = result.spoilers || {};
    Object.entries(result.plan || {}).forEach(([key, names]) => {
      (names || []).forEach((name) => {
        const spoiler = (spoilers[key] || []).some((item) => String(item).toLowerCase() === String(name).toLowerCase());
        if (!(hold && spoiler)) chosen.add(publishPageId(key, name));
      });
    });
    state.publish = {
      username: result.username || "",
      hold,
      plan: result.plan || {},
      spoilers,
      skips: result.skips || [],
      chosen,
      open: {},
    };
    renderPublishModal();
  }

  function setPublishCategory(label, value) {
    const keys = (PUBLISH_CATEGORIES.find(([name]) => name === label) || [])[1] || [];
    categoryPages(keys).forEach(([key, name]) => {
      const id = publishPageId(key, name);
      if (value && state.publish.hold && isPublishSpoiler(key, name)) state.publish.chosen.delete(id);
      else if (value) state.publish.chosen.add(id);
      else state.publish.chosen.delete(id);
    });
  }

  function setPublishAll(value) {
    PUBLISH_CATEGORIES.forEach(([label]) => setPublishCategory(label, value));
  }

  async function openNoteForm() {
    const meta = await GrabberApi.call("note_form_meta");
    const auto = new Set(meta.auto_on || []);
    showModal(`
      <h2>Add a note from the game</h2>
      <div class="form-grid">
        <label>Kind<select id="note-kind">${(meta.kinds || []).map((kind) => `<option value="${escapeHtml(kind)}">${escapeHtml(kind)}</option>`).join("")}</select></label>
        <label>Wiki page<input id="note-subject" list="note-pages"><datalist id="note-pages">${(meta.pages || []).map((page) => `<option value="${escapeHtml(page)}"></option>`).join("")}</datalist></label>
        <label>Summary<textarea id="note-summary"></textarea></label>
        <label>Detail<textarea id="note-detail"></textarea></label>
        <label class="filter-check"><input id="note-shot" type="checkbox"> Save a screenshot with this note</label>
      </div>
      <h3>Auto screenshot when this is recorded</h3>
      ${(meta.auto_shots || []).map((row) => `<label class="filter-check"><input type="checkbox" data-auto-shot="${escapeHtml(row.id)}"${auto.has(row.id) ? " checked" : ""}> ${escapeHtml(row.label)}</label>`).join("")}
      <div class="action-row">
        <button class="primary" type="button" data-save-note="1">Add note</button>
        <button type="button" data-save-auto="1">Save auto screenshots</button>
        <button type="button" data-close-modal="1">Close</button>
      </div>
    `);
  }

  async function openLogEditor(id) {
    const row = await GrabberApi.call("get_event", { id });
    if (!row || !row.id) return;
    if (row.kind === "location") {
      showModal(`
        <h2>Edit location</h2>
        <p>${escapeHtml(row.summary)}</p>
        <div class="form-grid"><label>Location<input id="edit-place" list="place-list" value="${escapeHtml(row.place || "")}"><datalist id="place-list">${(row.locations || []).map((place) => `<option value="${escapeHtml(place)}"></option>`).join("")}</datalist></label></div>
        <div class="action-row"><button class="primary" type="button" data-save-event="${row.id}">Save</button><button type="button" data-close-modal="1">Cancel</button></div>
      `);
      return;
    }
    const fields = row.fields || {};
    const drops = fields.drops || (fields.item ? [{ quantity: fields.quantity, item: fields.item, verb: fields.verb }] : []);
    showModal(`
      <h2>Edit event</h2>
      <div class="form-grid">
        <label>Wiki page<input id="edit-subject" value="${escapeHtml(row.subject || "")}"></label>
        <label>Summary<textarea id="edit-summary">${escapeHtml(row.summary || "")}</textarea></label>
        ${row.kind === "xp" ? `<label>XP<input id="edit-amount" value="${escapeHtml(fields.amount ?? "")}"></label>
        <label>Level<input id="edit-level" value="${escapeHtml(fields.level ?? "")}"></label>
        <label>Note<input id="edit-note" value="${escapeHtml(fields.note || "")}"></label>
        <div id="loot-lines">${drops.map((drop) => lootLine(drop)).join("")}</div>
        <button type="button" data-add-loot="1">Add loot line</button>` : ""}
      </div>
      <div class="action-row"><button class="primary" type="button" data-save-event="${row.id}" data-kind="${escapeHtml(row.kind)}">Save</button><button type="button" data-close-modal="1">Cancel</button></div>
    `);
  }

  function lootLine(drop) {
    return `<div class="loot-line"><input class="loot-qty" value="${escapeHtml(drop.quantity ?? "")}"><input class="loot-item" value="${escapeHtml(drop.item || "")}"><button type="button" data-remove-loot="1">Remove</button></div>`;
  }

  async function openPokedexEditor(species) {
    const record = await GrabberApi.call("get_pokedex_edit", { species });
    const fields = ["dex_number", "types", "category", "height", "weight", "gender_male", "gender_female", "hp", "attack", "defense", "spatk", "spdef", "speed", "ability", "ability2", "hidden_ability", "ev_yield", "catch_rate"];
    showModal(`
      <h2>Edit Pokédex: ${escapeHtml(species)}</h2>
      <div class="form-grid">
        ${fields.map((key) => `<label>${escapeHtml(key)}<input data-dex="${key}" value="${escapeHtml(record[key] || "")}"></label>`).join("")}
        <label>Description<textarea data-dex="description">${escapeHtml(record.description || "")}</textarea></label>
        <label>Level-up moves<textarea data-dex="level_up_text">${escapeHtml(record.level_up_text || "")}</textarea></label>
        <label>TM / HM moves<textarea data-dex="tm_text">${escapeHtml(record.tm_text || "")}</textarea></label>
        <label>Evolution<textarea data-dex="evolution_text">${escapeHtml(record.evolution_text || "")}</textarea></label>
      </div>
      <div class="action-row"><button class="primary" type="button" data-save-pokedex="${escapeHtml(species)}">Save</button><button type="button" data-close-modal="1">Cancel</button></div>
    `);
  }

  async function openMoveEditor(name) {
    const record = await GrabberApi.call("get_move_edit", { name });
    const fields = ["name", "type", "category", "power", "accuracy", "pp", "priority", "contact", "generation", "target", "ailment", "ailment_chance", "effect_chance", "wiki_page"];
    showModal(`
      <h2>Edit move: ${escapeHtml(record.name || name)}</h2>
      <div class="form-grid">
        ${fields.map((key) => `<label>${escapeHtml(key)}<input data-move="${key}" value="${escapeHtml(record[key] ?? "")}"></label>`).join("")}
        <label>Description<textarea data-move="description">${escapeHtml(record.description || "")}</textarea></label>
      </div>
      <div class="action-row">
        <button class="primary" type="button" data-save-move-full="${escapeHtml(record.identifier || name)}">Save</button>
        ${record.pack_values ? `<button type="button" data-restore-move="${escapeHtml(record.identifier || name)}">Use pack values</button>` : ""}
        <button type="button" data-close-modal="1">Cancel</button>
      </div>
    `);
  }

  document.body.addEventListener("click", async (event) => {
    hideMenu();
    const watchToggle = event.target.closest("#watch-pill, [data-toggle='watch']");
    if (watchToggle) {
      toggleWatch().catch((error) => setText("footer-status", error.message || "Could not change watch"));
      return;
    }
    const xpToggle = event.target.closest("[data-toggle='xp']");
    if (xpToggle) {
      toggleXp().catch((error) => setText("footer-status", error.message || "Could not change XP reading"));
      return;
    }
    if (event.target.closest("#spoiler-pill")) {
      runAction("set_hide_spoilers", { enabled: !(state.status && state.status.hide_spoilers) }).catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("#publish-pill")) {
      runAction("publish_preview").catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("[data-close-modal]")) {
      hideModal();
      return;
    }
    const run = event.target.closest("[data-run]");
    if (run) {
      let payload = {};
      try { payload = JSON.parse(run.dataset.payload || "{}"); } catch (_error) { payload = {}; }
      if (run.dataset.run === "send_confirmed") payload.name = (document.getElementById("share-name") || {}).value || "";
      runAction(run.dataset.run, payload).catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("[data-import-wiki]")) {
      const kinds = [...document.querySelectorAll("[data-wiki-kind]:checked")].map((node) => node.dataset.wikiKind);
      runAction("import_wiki", { kinds }).catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("[data-wiki-login]")) {
      runAction("wiki_login", {
        username: (document.getElementById("wiki-user") || {}).value || "",
        password: (document.getElementById("wiki-pass") || {}).value || "",
      }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const hotkey = event.target.closest("[data-save-hotkey]");
    if (hotkey) {
      runAction("save_hotkey", { which: hotkey.dataset.saveHotkey, binding: (document.getElementById("hotkey-binding") || {}).value || "" }).catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("[data-start-tour]")) {
      showModal(`<h2>Grabber tour</h2><p>Watch while playing records the game while this window stays open. Use Log to confirm, edit, or add notes. Items, Skills, Pokémon, and Move Sets hold the catalogs. Drafts shows wiki text you can copy.</p><div class="action-row"><button type="button" data-close-modal="1">Close</button></div>`);
      return;
    }
    if (event.target.closest("[data-open-note]")) {
      openNoteForm().catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("[data-save-note]")) {
      runAction("add_note", {
        kind: (document.getElementById("note-kind") || {}).value || "note",
        subject: (document.getElementById("note-subject") || {}).value || "",
        summary: (document.getElementById("note-summary") || {}).value || "",
        detail: (document.getElementById("note-detail") || {}).value || "",
        screenshot: Boolean((document.getElementById("note-shot") || {}).checked),
      }).then(() => hideModal()).catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("[data-save-auto]")) {
      const kinds = [...document.querySelectorAll("[data-auto-shot]:checked")].map((node) => node.dataset.autoShot);
      runAction("save_auto_screenshots", { kinds }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const mark = event.target.closest("[data-mark]");
    if (mark && state.selectedLogId) {
      runAction("mark_events", { ids: [state.selectedLogId], status: mark.dataset.mark }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const editLog = event.target.closest("[data-log-edit]");
    if (editLog) {
      openLogEditor(editLog.dataset.logEdit).catch((error) => setText("footer-status", error.message));
      return;
    }
    const deleteLog = event.target.closest("[data-log-delete]");
    if (deleteLog && window.confirm("Delete this event?")) {
      runAction("delete_log_events", { ids: [deleteLog.dataset.logDelete] }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const openPicture = event.target.closest("[data-open-picture]");
    if (openPicture) {
      runAction("open_picture", { path: openPicture.dataset.openPicture }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const pictureLog = event.target.closest("[data-log-picture]");
    if (pictureLog) {
      const row = await GrabberApi.call("get_event", { id: pictureLog.dataset.logPicture });
      const pictures = row.pictures || [];
      if (!pictures.length) {
        setText("footer-status", "No picture was saved for this log.");
        return;
      }
      if (pictures.length === 1) {
        runAction("open_picture", { path: pictures[0].path }).catch((error) => setText("footer-status", error.message));
        return;
      }
      showModal(`
        <h2>Open picture</h2>
        <div class="action-row picture-choices">
          ${pictures.map((picture) => `<button type="button" data-open-picture="${escapeHtml(picture.path)}">${escapeHtml(picture.label)}</button>`).join("")}
        </div>
      `);
      return;
    }
    if (event.target.closest("[data-add-loot]")) {
      document.getElementById("loot-lines").insertAdjacentHTML("beforeend", lootLine({}));
      return;
    }
    if (event.target.closest("[data-remove-loot]")) {
      event.target.closest(".loot-line").remove();
      return;
    }
    const saveEvent = event.target.closest("[data-save-event]");
    if (saveEvent) {
      const drops = [...document.querySelectorAll(".loot-line")].map((line) => ({
        quantity: line.querySelector(".loot-qty").value,
        item: line.querySelector(".loot-item").value,
      }));
      runAction("save_event", {
        id: saveEvent.dataset.saveEvent,
        subject: (document.getElementById("edit-subject") || {}).value || "",
        summary: (document.getElementById("edit-summary") || {}).value || "",
        amount: (document.getElementById("edit-amount") || {}).value || "",
        level: (document.getElementById("edit-level") || {}).value || "",
        note: (document.getElementById("edit-note") || {}).value || "",
        place: (document.getElementById("edit-place") || {}).value || "",
        drops,
      }).then(() => hideModal()).catch((error) => setText("footer-status", error.message));
      return;
    }
    const scan = event.target.closest("[data-scan]");
    if (scan) {
      runAction("toggle_scan", { kind: scan.dataset.scan }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const saveItem = event.target.closest("[data-save-item]");
    if (saveItem) {
      runAction("save_item", {
        item: saveItem.dataset.saveItem,
        category: (document.getElementById("item-category-edit") || {}).value || "",
        sell_value: (document.getElementById("item-value") || {}).value || "",
        wiki_page: (document.getElementById("item-wiki-page") || {}).value || "",
        media_license: (document.getElementById("item-license") || {}).value || "",
        description: (document.getElementById("item-description") || {}).value || "",
      }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const renameItem = event.target.closest("[data-rename-item]");
    if (renameItem) {
      runAction("rename_saved_item", { item: renameItem.dataset.renameItem, name: (document.getElementById("item-name") || {}).value || "" }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const deleteItem = event.target.closest("[data-delete-item]");
    if (deleteItem && window.confirm(`Delete ${deleteItem.dataset.deleteItem}?`)) {
      runAction("delete_saved_item", { item: deleteItem.dataset.deleteItem }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const clearPicture = event.target.closest("[data-clear-picture]");
    if (clearPicture) {
      runAction("clear_item_picture", { item: clearPicture.dataset.clearPicture }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const addSeller = event.target.closest("[data-add-seller]");
    if (addSeller) {
      runAction("add_seller", {
        item: addSeller.dataset.addSeller,
        store: (document.getElementById("seller-name") || {}).value || "",
        cost: (document.getElementById("seller-cost") || {}).value || "",
      }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const removeSeller = event.target.closest("[data-remove-seller]");
    if (removeSeller) {
      const itemName = (document.getElementById("item-name") || {}).value || "";
      runAction("remove_seller", { item: itemName, store: removeSeller.dataset.removeSeller }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const editSkill = event.target.closest("[data-edit-skill]");
    if (editSkill && state.skillDetail) {
      state.skillEditing = true;
      renderSkillDetail(state.skillDetail);
      return;
    }
    const doneSkill = event.target.closest("[data-done-skill]");
    if (doneSkill && state.skillDetail) {
      state.skillEditing = false;
      renderSkillDetail(state.skillDetail);
      return;
    }
    const unlockItem = event.target.closest("[data-open-unlock-item]");
    if (unlockItem && !state.skillEditing) {
      openUnlockItem(unlockItem.dataset.openUnlockItem).catch((error) => setText("footer-status", error.message));
      return;
    }
    const pokemonTracker = event.target.closest("[data-pokemon-tracker]");
    if (pokemonTracker) {
      openPokemonTracker();
      return;
    }
    const pokemonLogs = event.target.closest("[data-pokemon-logs]");
    if (pokemonLogs) {
      openPokemonLogs();
      return;
    }
    const itemLogs = event.target.closest("[data-item-logs]");
    if (itemLogs) {
      openItemLogs();
      return;
    }
    const itemShowLog = event.target.closest("[data-item-show-log]");
    if (itemShowLog) {
      showItemInLog(itemShowLog.dataset.itemShowLog).catch((error) => setText("footer-status", error.message));
      return;
    }
    const pokemonBattles = event.target.closest("[data-pokemon-battles]");
    if (pokemonBattles) {
      openPokemonBattles();
      return;
    }
    const openLog = event.target.closest("[data-open-log]");
    if (openLog) {
      openLoggedEvent(openLog.dataset.openLog).catch((error) => setText("footer-status", error.message));
      return;
    }
    const saveSkill = event.target.closest("[data-save-skill]");
    if (saveSkill) {
      runAction("save_skill", {
        skill: saveSkill.dataset.saveSkill,
        name: (document.getElementById("skill-name") || {}).value || "",
        category: (document.getElementById("skill-category-edit") || {}).value || "",
        general_info: (document.getElementById("skill-info") || {}).value || "",
      }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const deleteSkill = event.target.closest("[data-delete-skill]");
    if (deleteSkill && window.confirm(`Delete ${deleteSkill.dataset.deleteSkill}?`)) {
      runAction("delete_saved_skill", { skill: deleteSkill.dataset.deleteSkill }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const addUnlock = event.target.closest("[data-add-unlock]");
    if (addUnlock) {
      runAction("add_unlock", {
        skill: addUnlock.dataset.addUnlock,
        item: (document.getElementById("new-unlock-item") || {}).value || "",
        level: (document.getElementById("new-unlock-level") || {}).value || "",
        kind: (document.getElementById("new-unlock-kind") || {}).value || "",
        description: (document.getElementById("new-unlock-description") || {}).value || "",
      }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const saveUnlock = event.target.closest("[data-save-unlock]");
    if (saveUnlock) {
      const box = saveUnlock.closest("[data-unlock]");
      runAction("save_unlock", {
        skill: saveUnlock.dataset.saveUnlock,
        old_item: saveUnlock.dataset.oldItem,
        item: box.querySelector(".unlock-item").value,
        level: box.querySelector(".unlock-level").value,
        kind: box.querySelector(".unlock-kind").value,
        description: box.querySelector(".unlock-description").value,
      }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const deleteUnlock = event.target.closest("[data-delete-unlock]");
    if (deleteUnlock) {
      runAction("delete_unlocks", { skill: deleteUnlock.dataset.deleteUnlock, items: [deleteUnlock.dataset.item] }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const editDex = event.target.closest("[data-edit-pokedex]");
    if (editDex) {
      openPokedexEditor(editDex.dataset.editPokedex).catch((error) => setText("footer-status", error.message));
      return;
    }
    const saveDex = event.target.closest("[data-save-pokedex]");
    if (saveDex) {
      const payload = { species: saveDex.dataset.savePokedex };
      document.querySelectorAll("[data-dex]").forEach((node) => { payload[node.dataset.dex] = node.value; });
      runAction("save_pokedex", payload).then(() => hideModal()).catch((error) => setText("footer-status", error.message));
      return;
    }
    const deletePokemon = event.target.closest("[data-delete-pokemon]");
    if (deletePokemon && window.confirm(`Delete ${deletePokemon.dataset.deletePokemon}?`)) {
      runAction("delete_saved_pokemon", { species: deletePokemon.dataset.deletePokemon }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const saveMove = event.target.closest("[data-save-move]");
    if (saveMove) {
      runAction("save_move", { identifier: saveMove.dataset.saveMove, description: (document.getElementById("move-description") || {}).value || "" }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const editMove = event.target.closest("[data-edit-move]");
    if (editMove) {
      openMoveEditor(editMove.dataset.editMove).catch((error) => setText("footer-status", error.message));
      return;
    }
    const saveMoveFull = event.target.closest("[data-save-move-full]");
    if (saveMoveFull) {
      const payload = { identifier: saveMoveFull.dataset.saveMoveFull };
      document.querySelectorAll("[data-move]").forEach((node) => { payload[node.dataset.move] = node.value; });
      runAction("save_move", payload).then(() => hideModal()).catch((error) => setText("footer-status", error.message));
      return;
    }
    const restoreMove = event.target.closest("[data-restore-move]");
    if (restoreMove) {
      runAction("restore_pack_move", { identifier: restoreMove.dataset.restoreMove }).then(() => hideModal()).catch((error) => setText("footer-status", error.message));
      return;
    }
    const deleteMove = event.target.closest("[data-delete-move]");
    if (deleteMove && window.confirm("Delete this move?")) {
      runAction("delete_saved_move", { identifier: deleteMove.dataset.deleteMove }).catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("[data-copy-draft]")) {
      navigator.clipboard.writeText(state.draftText || "").then(() => setText("footer-status", "Copied the draft.")).catch((error) => setText("footer-status", error.message));
      return;
    }
    if (event.target.closest("[data-compare-draft]")) {
      openDraftCompare().catch((error) => setText("footer-status", error.message));
      return;
    }
    const openDraft = event.target.closest("[data-open-draft]");
    if (openDraft) {
      runAction("open_draft_page", { title: openDraft.dataset.openDraft }).catch((error) => setText("footer-status", error.message));
      return;
    }
    const publishPages = event.target.closest("[data-publish-pages]");
    if (publishPages && state.publish) {
      const label = publishPages.dataset.publishPages;
      state.publish.open[label] = !state.publish.open[label];
      renderPublishModal();
      return;
    }
    if (event.target.closest("[data-publish-all]") && state.publish) {
      setPublishAll(true);
      renderPublishModal();
      return;
    }
    if (event.target.closest("[data-publish-none]") && state.publish) {
      setPublishAll(false);
      renderPublishModal();
      return;
    }
    if (event.target.closest("[data-publish-selected]")) {
      const chosen = {};
      ((state.publish && state.publish.chosen) || []).forEach((id) => {
        const split = String(id).split("\n");
        const key = split[0];
        const name = split.slice(1).join("\n");
        chosen[key] = chosen[key] || [];
        chosen[key].push(name);
      });
      chosen.hold_spoilers = Boolean(state.publish && state.publish.hold);
      runAction("publish_selected", chosen).then(() => hideModal()).catch((error) => setText("footer-status", error.message));
      return;
    }
    const setupGroup = event.target.closest("[data-setup]");
    if (setupGroup) {
      state.setupGroup = setupGroup.dataset.setup;
      state.setupItem = null;
      renderSetup();
      return;
    }
    const setupItem = event.target.closest("[data-setup-item]");
    if (setupItem) {
      state.setupItem = setupItem.dataset.setupItem;
      renderSetup();
      return;
    }
    const viewButton = event.target.closest("[data-view]");
    if (viewButton) {
      showView(viewButton.dataset.view);
      return;
    }
    const card = event.target.closest("[data-kind]");
    if (card) {
      document.querySelectorAll(".card").forEach((node) => node.classList.remove("active"));
      card.classList.add("active");
      els.browseBody.classList.add("has-selection");
      openDetail(card.dataset.kind, card.dataset.name, card.dataset.id);
    }
  });

  document.body.addEventListener("change", async (event) => {
    if (event.target.id === "hold-spoilers" && state.publish) {
      state.publish.hold = Boolean(event.target.checked);
      if (state.publish.hold) {
        [...state.publish.chosen].forEach((id) => {
          const split = String(id).split("\n");
          if (isPublishSpoiler(split[0], split.slice(1).join("\n"))) state.publish.chosen.delete(id);
        });
      }
      renderPublishModal();
      return;
    }
    const categoryBox = event.target.closest("[data-publish-category]");
    if (categoryBox && state.publish) {
      setPublishCategory(categoryBox.dataset.publishCategory, Boolean(categoryBox.checked));
      renderPublishModal();
      return;
    }
    const pageBox = event.target.closest("[data-publish-page]");
    if (pageBox && state.publish) {
      const id = publishPageId(pageBox.dataset.publishPage, pageBox.value);
      if (pageBox.checked) state.publish.chosen.add(id);
      else state.publish.chosen.delete(id);
      renderPublishModal();
      return;
    }
    if (event.target.id !== "item-picture" || !event.target.files || !event.target.files[0]) return;
    const file = event.target.files[0];
    const buffer = await file.arrayBuffer();
    const bytes = new Uint8Array(buffer);
    let binary = "";
    bytes.forEach((value) => { binary += String.fromCharCode(value); });
    const item = (document.getElementById("item-name") || {}).value || "";
    runAction("set_item_picture", { item, filename: file.name, data: btoa(binary) }).catch((error) => setText("footer-status", error.message));
  });

  document.body.addEventListener("contextmenu", async (event) => {
    const card = event.target.closest("[data-kind]");
    if (!card) return;
    event.preventDefault();
    document.querySelectorAll(".card").forEach((node) => node.classList.remove("active"));
    card.classList.add("active");
    els.browseBody.classList.add("has-selection");
    await openDetail(card.dataset.kind, card.dataset.name, card.dataset.id);
    const menu = document.getElementById("context-menu");
    const editor = !(state.status && state.status.player_mode);
    let items = [];
    if (card.dataset.kind === "log") {
      const detail = await GrabberApi.call("get_event", { id: card.dataset.id });
      const pictures = (detail && detail.pictures) || [];
      const pictureItems = pictures.length > 1
        ? pictures.map((picture) => [`Open ${picture.label}`, `data-open-picture="${escapeHtml(picture.path)}"`])
        : pictures.length === 1
          ? [["Open picture", `data-open-picture="${escapeHtml(pictures[0].path)}"`]]
          : [["Open picture", `data-log-picture="${card.dataset.id}"`]];
      items = [
        ...pictureItems,
        ["Edit", `data-log-edit="${card.dataset.id}"`],
        ...(editor ? [["Confirm", `data-mark="confirmed"`], ["Mark raw", `data-mark="raw"`], ["Mark user", `data-mark="user"`]] : []),
        ["Delete", `data-log-delete="${card.dataset.id}"`],
      ];
      state.selectedLogId = card.dataset.id;
    } else if (card.dataset.kind === "item") {
      items = [["Delete", `data-delete-item="${card.dataset.name}"`]];
    } else if (card.dataset.kind === "pokemon") {
      items = [["Edit Pokédex", `data-edit-pokedex="${card.dataset.name}"`], ["Delete", `data-delete-pokemon="${card.dataset.name}"`]];
    } else if (card.dataset.kind === "move") {
      items = [["Edit move", `data-edit-move="${card.dataset.name}"`], ["Delete", `data-delete-move="${card.dataset.name}"`]];
    } else if (card.dataset.kind === "skill") {
      items = [["Delete skill", `data-delete-skill="${card.dataset.name}"`]];
    } else if (card.dataset.kind === "draft") {
      items = [
        ["Copy draft", `data-copy-draft="1"`],
        ["Compare", `data-compare-draft="1"`],
        ["Open wiki page", `data-open-draft="${card.dataset.name}"`],
      ];
    }
    menu.innerHTML = items.map(([label, attrs]) => `<button type="button" ${attrs}>${label}</button>`).join("");
    menu.style.left = `${event.clientX}px`;
    menu.style.top = `${event.clientY}px`;
    menu.hidden = false;
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      hideModal();
      hideMenu();
    }
    if (event.key === "Delete" && state.view === "logs" && state.selectedLogId && window.confirm("Delete this event?")) {
      runAction("delete_log_events", { ids: [state.selectedLogId] }).catch((error) => setText("footer-status", error.message));
    }
  });

  function applyFilterEvent(event) {
    const id = event.target.id;
    if (!id) return;
    if (id === "tab-search") state.tabSearch = event.target.value;
    if (id === "log-status") state.logStatus = event.target.value;
    if (id === "log-kind") state.logKind = event.target.value;
    if (id === "log-sort") state.logSort = event.target.value;
    if (id === "log-hide-locations") state.hideLocations = event.target.checked;
    if (id === "log-hide-sessions") state.hideSessions = event.target.checked;
    if (id === "item-category") state.itemCategory = event.target.value;
    if (id === "item-sort") state.itemSort = event.target.value;
    if (id === "item-missing") state.itemMissing = event.target.checked;
    if (id === "item-review") state.itemReview = event.target.checked;
    if (id === "item-wiki") state.itemWiki = event.target.checked;
    if (id === "skill-category") state.skillCategory = event.target.value;
    if (id === "skill-sort") state.skillSort = event.target.value;
    if (id === "pokemon-route") state.pokemonRoute = event.target.value;
    if (id === "pokemon-type-1") state.pokemonType1 = event.target.value;
    if (id === "pokemon-type-2") state.pokemonType2 = event.target.value;
    if (id === "pokemon-loot") state.pokemonLoot = event.target.value;
    if (id === "pokemon-sort") state.pokemonSort = event.target.value;
    if (id === "pokemon-review") state.pokemonReview = event.target.checked;
    if (id === "pokemon-wiki") state.pokemonWiki = event.target.checked;
    if (id === "move-type") state.moveType = event.target.value;
    if (id === "move-category") state.moveCategory = event.target.value;
    if (id === "move-sort") state.moveSort = event.target.value;
    if (id === "move-review") state.moveReview = event.target.checked;
    if (id === "move-wiki") state.moveWiki = event.target.checked;
    if (id === "draft-kind") state.draftKind = event.target.value;
    if (id === "draft-sort") state.draftSort = event.target.value;
    if (state.view === "dashboard") return;
    if (state.view === "logs") {
      loadBrowse(state.view);
      return;
    }
    renderCatalogRows(state.view);
  }

  els.browseFilters.addEventListener("click", (event) => {
    if (!event.target.closest("[data-clear-filters]")) return;
    Object.assign(state, filterDefaults[state.view], { tabSearch: "" });
    renderFilters(state.view);
    renderCatalogRows(state.view);
    els.browseGrid.scrollTop = 0;
  });
  els.browseFilters.addEventListener("change", applyFilterEvent);
  els.browseFilters.addEventListener("input", (event) => {
    if (event.target.id === "tab-search") applyFilterEvent(event);
  });

  GrabberApi.onReady(() => {
    refresh().catch((error) => {
      setText("footer-status", error.message || "Could not read the grabber database");
    });
    setInterval(() => {
      if (!state.status || state.statusDoneAt == null) return;
      const elapsed = Math.floor((Date.now() - state.statusDoneAt) / 1000);
      if (elapsed > 16) return;
      renderFooterStatus();
    }, 1000);
    let polling = false;
    setInterval(async () => {
      if (polling) return;
      polling = true;
      try {
        const status = await GrabberApi.call("get_status");
        renderStatus(status);
        if (!state.busy && state.view !== "dashboard" && state.browseRevision !== null && state.browseRevision !== status.revision) {
          await loadBrowse(state.view, true);
        }
      } catch (error) {
        setText("footer-status", error.message || "Could not refresh live data");
      } finally {
        polling = false;
      }
    }, 2000);
  });
})();
