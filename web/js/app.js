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
        note: "Opens README.txt for this grabber install.\n\nThe readme covers first-time setup, watch and loot-popup timing, scans, wiki login, and the Log, Items, Skills, Crafting, Pokémon, Training, Map, Shunting, Move Sets, Abilities, and Drafts tabs.",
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
        note: "Editor Mode keeps Confirm, Reject, Drafts, and Publish wiki changes. New harvest, battle, and note rows start as raw so they can be reviewed.\n\nUse Switch to when you want those review tools. The Editor or Player button at the top right opens the same choice. The choice is remembered.",
      },
      {
        id: "player",
        label: "Player mode",
        note: "Switch to Player mode to use Journal Mode or Wiki Mode. The Player or Editor button at the top right opens the same choice. Player mode keeps new log rows raw, hides confirm and draft tools, and removes log pictures after the keep time. Harvest items, battle loot, and Pokémon still show from those raw rows.\n\nJournal Mode shows only items and Pokémon you have encountered. Starter-pack samples stay hidden until you meet them. Skills, Crafting, Move Sets, and Abilities stay visible. Wiki Mode can show starter, pack, and wiki data you have never seen. Journal Mode keeps Hide Spoilers on.",
      },
      {
        id: "spoilers",
        label: "Hide Spoilers",
        note: "Hide Spoilers starts on. It hides items and Pokémon you have not encountered yet on the Items and Pokémon tabs. Other tabs stay visible.\n\nAfter you meet one in game, it can stay visible. Turn this off in Wiki Mode or Editor mode if you want to browse imported data you have not seen.",
      },
      {
        id: "retention",
        label: "Keep pictures",
        note: "In Player mode, log pictures are removed after the keep time chosen here: 1 hour, 1 day, or 3 days. Do not save removes each player log picture right after the check creates the log.\n\nItem thumbnails stay after those log pictures are removed. Hotkey screenshots stay saved. Editor mode does not use this keep time.",
      },
      {
        id: "preserve",
        label: "Preserve editor photos",
        note: "Preserve editor photos starts checked. In Player mode, pictures that were saved while Editor mode was on stay in place.\n\nUncheck it only if Player mode should also clear those older editor pictures after the keep time.",
      },
      {
        id: "compact",
        label: "Compact Wheel",
        note: "Compact Wheel hides the main window and leaves a small wheel above the game.\n\nOnly the wheel is visible. It stays on top, and it fades to about 50% until the mouse is over it. The middle button is the Field Ledger icon. Each slice opens a small searchable window of that tab beside the wheel, without editing or drafting tools. The wheel stays visible. Click the same slice, or the Field Ledger icon, to close that tab window. The Compact Wheel button next to Tour turns it on. Off asks for a smaller Confirm Off before Compact Wheel turns off and the full Field Ledger window comes back. Drag the Field Ledger icon to move the wheel.",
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
        note: "Reads the game logs and shiny tracker from the start, then stores new or updated facts.\n\nTracker counts it did not watch are saved without a route. It also removes tracker rows whose only place is a Johto map load, refreshes battles, and rejects tracker or battle rows that put a Pokémon in a city, town, shop, or Pokémon Center.",
      },
      {
        id: "export",
        label: "Export packs",
        note: "Writes the current markdown packs to the export folder.\n\nUse this when you want a local copy of the grabber catalogs. Exporting does not publish those pages to the wiki.",
      },
      {
        id: "tour",
        label: "Start tour",
        note: "Starts the grabber tour. The Tour button at the top also starts it.\n\nEach tip highlights a control and explains what it does. Click Next or Previous to move through the tips. Auto advance moves on a timer, Pause holds the current tip, and Close or Escape leaves the tour. The first open shows a dismissable tour message under the top bar.",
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
        note: "Pulls wiki records into the grabber for Items, Pokémon, Skills, Move Sets, and Abilities. You choose which of those catalogs to import. You can keep browsing while it runs. The installer ships Generation 7 ability text. Item, Pokémon, skill, and move catalogs are imported from the wiki.\n\nItem and skill imports also download a missing icon from the wiki. Imported items and Pokémon stay hidden until you encounter them if Hide Spoilers or Journal Mode is on. Skills, Crafting, Move Sets, and Abilities stay visible.",
      },
      {
        id: "publish",
        label: "Publish wiki changes",
        note: "Editor mode only. Lists ready item, shop, location, Pokémon, skill, and move pages in category boxes.\n\nCheck a category, or open Show pages to pick individual pages. Hold back spoilers starts checked, so unseen imported or starter pages stay out of this list until you turn Hold back spoilers off. View checked pages shows the wiki text that would be published. Then publish the checked pages as the signed-in editor.",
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
      itemCategory: "All categories", itemSort: "item", itemSortReverse: false, itemMissing: false, itemReview: false, itemWiki: false,
    },
    pokemon: {
      pokemonRoute: "All routes", pokemonSort: "dex", pokemonSortReverse: false, pokemonReview: false, pokemonWiki: false,
      pokemonType1: "All types", pokemonType2: "All types", pokemonLoot: "All Pokémon",
    },
    shunting: {
      shuntRoute: "All routes", shuntSort: "dex", shuntActive: false,
    },
    crafting: {
      craftSkill: "All skills", craftKind: "all", craftSort: "name",
    },
    abilities: {
      abilitySort: "name",
      abilityEncounters: false,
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
    logRoute: "All routes",
    logRouteChoices: [],
    hideLocations: null,
    hideSessions: null,
    logFilterChoices: { kinds: [], skills: [] },
    tabSearch: "",
    ...filterDefaults.items,
    skillCategory: "All categories",
    skillSort: "skill",
    ...filterDefaults.pokemon,
    ...filterDefaults.shunting,
    ...filterDefaults.crafting,
    moveType: "All types",
    moveCategory: "All categories",
    moveSort: "name",
    moveSortReverse: false,
    moveReview: false,
    moveWiki: false,
    abilitySort: "name",
    abilityEncounters: false,
    draftKind: "All drafts",
    draftSort: "title",
    setupGroup: "view",
    setupItem: null,
    rows: [],
    catalog: [],
    catalogView: null,
    browseCaches: {},
    browseRequest: 0,
    browseRevision: null,
    detailRequest: 0,
    selected: null,
    selectedLogId: null,
    selectedLogIds: [],
    pinLogId: "",
    logResumeIndex: null,
    logAnchorId: null,
    lootNoticeShown: false,
    wikiSetupNoticeShown: false,
    tourNoticeDismissed: false,
    skillEditing: false,
    skillDetail: null,
    pokemonDetail: null,
    pokemonSelectedLogId: null,
    browseSortReady: false,
    playerModeApplied: false,
    itemDetail: null,
    itemLayoutReady: false,
    itemSelectedLogId: null,
    itemHistoryOpen: false,
    itemFormStart: null,
    itemColumns: {},
    itemFields: {},
    itemSplit: 0,
    itemDidDrag: false,
    shuntDetail: null,
    shuntIncrementSpecies: "",
    shuntIncrementRoute: "",
    shuntIncrementFull: false,
    previewCompactWheel: false,
    compactExpanded: false,
    recentLogKey: "",
    setupStatusKey: "",
    draftTitle: "",
    draftKindName: "",
    busy: false,
    logErrorBusy: false,
    logErrors: [],
    footerHold: "",
    footerHoldUntil: 0,
    publish: null,
    backStack: [],
    shownRecord: null,
  };

  const ACTION_BUSY = {
    download_wiki_pages: "Downloading the wiki page list...",
    import_wiki: "Importing from the wiki...",
    check_updates: "Checking GitHub for a new version...",
    rescan_client: "Rescanning client files...",
    clean_up_battles: "Cleaning up battles...",
    check_log_errors: "Checking log entries...",
    publish_preview: "Checking pages ready to publish...",
    publish_selected: "Publishing wiki item pages...",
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

  let mapReady = null;
  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = src;
      script.onload = () => resolve();
      script.onerror = () => reject(new Error("The map could not be loaded."));
      document.body.appendChild(script);
    });
  }
  function ensureMapReady() {
    if (window.FieldLedgerMap) return Promise.resolve();
    if (!mapReady) {
      mapReady = (async () => {
        const view = document.getElementById("view-map");
        if (view && !view.querySelector(".browse")) view.innerHTML = `<p class="muted">Loading map…</p>`;
        await loadScript("map/data.js");
        await loadScript("map/edits.js");
        await loadScript("map/outline.js");
        await loadScript("js/map.js");
      })().catch((error) => {
        mapReady = null;
        throw error;
      });
    }
    return mapReady;
  }

  async function showView(name, options) {
    if (compactLookup() && name === "drafts") name = "dashboard";
    if (!(options && options.keepBack)) state.backStack = [];
    paintBack();
    state.shownRecord = null;
    state.browseRequest++;
    state.view = name;
    document.querySelectorAll(".view").forEach((node) => node.classList.remove("active"));
    document.querySelectorAll("#nav button").forEach((node) => {
      node.classList.toggle("active", node.dataset.view === name);
    });
    document.querySelector(".app").classList.toggle("no-rail", name === "logs" || name === "training" || name === "map");
    if (name === "dashboard") {
      document.getElementById("view-dashboard").classList.add("active");
      await loadSetup();
      applyCompactChrome();
      return;
    }
    if (name === "training") {
      document.getElementById("view-training").classList.add("active");
      applyCompactChrome();
      await FieldLedgerTraining.open(state.status?.revision);
      return;
    }
    if (name === "map") {
      document.getElementById("view-map").classList.add("active");
      applyCompactChrome();
      await ensureMapReady();
      FieldLedgerMap.open();
      return;
    }
    if (!(options && options.keepSearch)) state.tabSearch = "";
    document.getElementById("view-browse").classList.add("active");
    await loadBrowse(name);
    applyCompactChrome();
  }

  // Navigation between linked records, with a way back.
  const RECORD_VIEWS = {
    item: ["items", "Items"], skill: ["skills", "Skills"], craft: ["crafting", "Crafting"],
    pokemon: ["pokemon", "Pokémon"], shunt: ["shunting", "Shunting"], move: ["moves", "Move Sets"],
    ability: ["abilities", "Abilities"], log: ["logs", "Log"],
  };

  function recordLink(kind, target, label) {
    if (!target) return escapeHtml(shown(label));
    return `<button class="link-btn" type="button" data-link-kind="${kind}" data-link-name="${escapeHtml(target)}" title="${escapeHtml(`Open ${label} in ${RECORD_VIEWS[kind][1]}`)}">${escapeHtml(label)}</button>`;
  }

  function linkCell(kind, target, label) {
    return target ? { html: recordLink(kind, target, label) } : label;
  }

  function currentPlace() {
    if (state.view === "training") return { view: "training", label: "Training" };
    if (state.view === "map") return { view: "map", label: "Map" };
    if (state.view === "dashboard" || !state.shownRecord || state.shownRecord.view !== state.view) return null;
    return { ...state.shownRecord, search: state.tabSearch, grid: els.browseGrid.scrollTop, detail: els.browseDetail.scrollTop };
  }

  function pushPlace(place) {
    if (place) state.backStack = [...state.backStack.slice(-30), place];
    paintBack();
  }

  function paintBack() {
    const button = document.getElementById("browse-back");
    if (!button) return;
    const last = state.backStack[state.backStack.length - 1];
    button.hidden = !last;
    button.textContent = last ? `← Back to ${last.label}` : "";
  }

  async function goBack() {
    const place = state.backStack.pop();
    paintBack();
    if (!place) return;
    if (place.view === "training") {
      await showView("training", { keepBack: true });
      return;
    }
    if (place.view === "map") {
      await showView("map", { keepBack: true });
      return;
    }
    if (place.view === "logs") {
      await openLoggedEvent(place.name, true);
      return;
    }
    state.tabSearch = place.search;
    state.selected = null;
    state.skillEditing = false;
    await showView(place.view, { keepSearch: true, keepBack: true });
    await showRecord(place.kind, place.name);
    els.browseGrid.scrollTop = place.grid;
    els.browseDetail.scrollTop = place.detail;
  }

  async function showRecord(kind, name) {
    const cards = Array.from(els.browseGrid.querySelectorAll(".card"));
    const wanted = String(name).toLocaleLowerCase();
    const card = cards.find((node) => String(node.dataset.name || "").toLocaleLowerCase() === wanted);
    document.querySelectorAll(".card").forEach((node) => node.classList.remove("active"));
    els.browseBody.classList.add("has-selection");
    if (card) {
      card.classList.add("active");
      card.scrollIntoView({ block: "nearest" });
    }
    hideMenu();
    await openDetail(kind, card ? card.dataset.name : name);
    els.browseDetail.scrollTop = 0;
  }

  async function followLink(kind, name) {
    const place = currentPlace();
    const view = RECORD_VIEWS[kind][0];
    hideModal();
    if (view !== state.view) {
      state.selected = null;
      await showView(view, { keepBack: true });
    }
    pushPlace(place);
    await showRecord(kind, name);
  }

  // Unsaved edits.
  function formValues(root, skip = "") {
    return Array.from(root.querySelectorAll("input, textarea, select"))
      .filter((node) => node.type !== "file" && !(skip && node.matches(skip)))
      .map((node) => (node.type === "checkbox" ? node.checked : node.value));
  }

  function panelEdits() {
    const { renamed, edited } = itemFormChanges();
    if (renamed || edited) return true;
    return Boolean(document.getElementById("skill-name")) && state.skillFormStart !== JSON.stringify(formValues(els.browseDetail));
  }

  function modalEdits() {
    const modal = document.getElementById("modal");
    if (!modal || modal.hidden || state.modalFormStart == null) return false;
    return state.modalFormStart !== modalValues();
  }

  function modalValues() {
    return JSON.stringify(formValues(document.getElementById("modal-card"), "[data-auto-shot]"));
  }

  function showFormModal(html) {
    showModal(html);
    state.modalFormStart = modalValues();
  }

  function discardPanelEdits() {
    state.itemFormStart = null;
    if (document.getElementById("skill-name")) state.skillFormStart = JSON.stringify(formValues(els.browseDetail));
  }

  // Asks only when the user is about to leave a form with edits.
  function leavePanel() {
    if (!confirmDiscard()) return false;
    discardPanelEdits();
    return true;
  }

  function confirmDiscard(dirty = panelEdits()) {
    return !dirty || window.confirm("You have unsaved changes. Discard them?");
  }

  function compactWheelOn() {
    return Boolean((state.settings && state.settings.compact_wheel) || (state.status && state.status.compact_wheel) || state.previewCompactWheel);
  }

  function compactTabWindow() {
    const query = new URLSearchParams(location.search).get("compact_tab");
    if (query) return query;
    const hash = String(location.hash || "").replace(/^#/, "");
    if (!hash) return "";
    return new URLSearchParams(hash).get("compact_tab") || "";
  }

  function compactLookup() {
    if (compactTabWindow() || document.body.classList.contains("compact-lookup")) return true;
    const live = Boolean(state.status && state.status.live);
    return Boolean(state.compactExpanded && compactWheelOn() && !live);
  }

  function canEditRecords() {
    return !compactLookup() && !(state.status && state.status.player_mode);
  }

  function applyCompactChrome() {
    if (compactTabWindow()) {
      document.body.classList.add("compact-tab-window", "compact-lookup");
      return;
    }
    const live = Boolean(state.status && state.status.live);
    const on = compactWheelOn() && !live;
    const expanded = Boolean(state.compactExpanded);
    const layer = document.getElementById("compact-wheel-layer");
    const pill = document.getElementById("wheel-pill");
    document.body.classList.toggle("compact-wheel-idle", Boolean(on && !expanded));
    document.body.classList.toggle("compact-wheel-open", Boolean(on && expanded));
    document.body.classList.toggle("compact-lookup", Boolean(on && expanded));
    if (layer) layer.hidden = !on;
    if (pill) pill.hidden = true;
    if (on && window.FieldLedgerWheel) {
      const host = document.getElementById("compact-wheel");
      if (host && !host.querySelector(".compact-wheel")) {
        FieldLedgerWheel.mount(host, {
          onTab(view) {
            openCompactTab(view);
          },
          onOff() {
            turnCompactWheelOff();
          },
          onDrag(dx, dy) {
            const layer = document.getElementById("compact-wheel-layer");
            if (!layer) return;
            const rect = layer.getBoundingClientRect();
            layer.style.right = "auto";
            layer.style.top = `${Math.max(0, rect.top + dy)}px`;
            layer.style.left = `${Math.max(0, rect.left + dx)}px`;
            layer.style.transform = "none";
          },
          onCenter() {
            collapseCompactWheel();
          },
        });
      }
    }
  }

  async function openCompactTab(view) {
    if (!view || view === "drafts" || view === "off") return;
    const live = Boolean(state.status && state.status.live);
    try {
      if (live) await GrabberApi.call("open_compact_tab", { view });
      if (state.compactExpanded && state.view === view) {
        state.compactExpanded = false;
        applyCompactChrome();
        return;
      }
      state.compactExpanded = true;
      if (state.status) state.status.compact_expanded = true;
      await showView(view);
    } catch (error) {
      showError(error.message);
    }
  }

  async function turnCompactWheelOff() {
    const live = Boolean(state.status && state.status.live);
    try {
      await GrabberApi.call("set_compact_wheel", { enabled: false });
      if (!live) await setPreviewCompactWheel(false);
      if (state.settings) state.settings.compact_wheel = false;
      if (state.status) state.status.compact_wheel = false;
      state.compactExpanded = false;
      applyCompactChrome();
    } catch (error) {
      showError(error.message);
    }
  }

  async function collapseCompactWheel() {
    const live = Boolean(state.status && state.status.live);
    try {
      if (live) await GrabberApi.call("collapse_compact_wheel");
    } catch (error) {
      showError(error.message);
    }
    state.compactExpanded = false;
    if (state.status) state.status.compact_expanded = false;
    applyCompactChrome();
  }

  async function setPreviewCompactWheel(enabled) {
    state.previewCompactWheel = Boolean(enabled);
    state.compactExpanded = false;
    if (state.settings) state.settings.compact_wheel = Boolean(enabled);
    applyCompactChrome();
  }

  function openLogs(status, kind) {
    state.logStatus = status || "all";
    state.logKind = kind || "all";
    setLogSelection([]);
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
    if (heldFooter()) {
      node.textContent = state.footerHold;
      return;
    }
    const base = state.status.live ? (state.status.watch_message || "Ready.") : "Preview";
    const current = node.textContent || "";
    if (!force && current && current !== base && !current.startsWith(`${base}  ·  `) && current !== "Preview") return;
    node.textContent = footerStatusText();
  }

  function setText(id, value) {
    if (id === "footer-status" && !state.logErrorBusy) state.footerHold = "";
    const node = document.getElementById(id);
    if (node) node.textContent = value;
  }

  function clearActionError() {
    document.querySelectorAll(".action-error").forEach((node) => node.remove());
  }

  // Show a failed action beside the control that caused it, and keep it in the footer.
  function showError(message) {
    const text = message || "Something went wrong.";
    setText("footer-status", text);
    if (!state.logErrorBusy) holdFooter(text);
    clearActionError();
    const source = state.actionSource && state.actionSource.isConnected ? state.actionSource : null;
    const modal = document.getElementById("modal");
    const inModal = modal && !modal.hidden;
    const panel = inModal ? document.getElementById("modal-card") : source && source.closest("#browse-detail, #browse-filters, #setup-detail");
    if (!panel || (inModal && document.getElementById("edit-event-error"))) return;
    const note = document.createElement("p");
    note.className = "log-error-status action-error";
    note.setAttribute("role", "alert");
    note.textContent = text;
    const anchor = source && panel.contains(source) ? source.closest(".action-row") || (source.closest("label, tr") ? null : source) : null;
    if (panel === els.browseFilters) panel.append(note);
    else if (anchor) anchor.before(note);
    else if (inModal) {
      const actions = [...panel.querySelectorAll(".action-row")].pop();
      if (actions) actions.before(note);
      else panel.append(note);
    }
    else panel.prepend(note);
    note.scrollIntoView({ block: "nearest" });
  }

  function placeMenu(menu, x, y) {
    menu.hidden = false;
    menu.style.left = `${Math.max(8, Math.min(x, window.innerWidth - menu.offsetWidth - 8))}px`;
    menu.style.top = `${Math.max(8, Math.min(y, window.innerHeight - menu.offsetHeight - 8))}px`;
  }

  function heldFooter() {
    if (state.footerHold && !state.logErrorBusy && Date.now() > state.footerHoldUntil) state.footerHold = "";
    return state.footerHold;
  }

  function holdFooter(message) {
    state.footerHold = message || "";
    state.footerHoldUntil = Date.now() + 15000;
    const node = document.getElementById("footer-status");
    if (node && state.footerHold) node.textContent = state.footerHold;
    const inline = document.querySelector("[data-log-error-status]");
    if (inline) {
      inline.textContent = state.footerHold;
      inline.hidden = !state.footerHold;
    }
  }

  function pill(text) {
    return `<span class="pill">${escapeHtml(text)}</span>`;
  }

  function plural(count, word, many = `${word}s`) {
    const value = Number(count) || 0;
    return `${value.toLocaleString()} ${value === 1 ? word : many}`;
  }

  // Display only; saved categories keep their stored spelling.
  function categoryLabel(value) {
    return String(value || "").split(",").map((part) => part.trim()).filter(Boolean).map((part) => {
      if (part !== part.toLocaleLowerCase()) return part;
      if (["tm", "hm"].includes(part)) return part.toUpperCase();
      return part.replace(/_/g, " ").replace(/(^|\s)(\p{L})/gu, (_all, gap, letter) => gap + letter.toLocaleUpperCase());
    }).join(", ");
  }

  function summaryText(value) {
    return String(value || "").replace(/^(Shiny tracker for .*?: lifetime (\d+), )this session \2, /, "$1");
  }

  function shown(value) {
    const text = String(value ?? "").trim();
    return text || "—";
  }

  function yen(value) {
    const text = String(value ?? "").trim();
    if (!text || text === "—" || text === "?" || text.toLocaleLowerCase() === "varies") return text;
    const bare = text.replace(/^¥/, "").replace(/,/g, "");
    if (!/^\d+$/.test(bare)) return text;
    return `¥${bare}`;
  }

  function yenShown(value) {
    const text = shown(value);
    return text === "—" ? text : (yen(text) || text);
  }

  function yenStores(value) {
    return String(value || "").replace(/\((\d[\d,]*)\)/g, "(¥$1)");
  }

  function bareMoney(value) {
    return String(value || "").replace(/[¥,\s]/g, "");
  }

  function shortWhen(value) {
    const text = String(value || "");
    if (/^\d{4}-\d\d-\d\dT[\d:.]+(Z|[+-]\d\d:?\d\d)$/.test(text)) {
      const when = new Date(text);
      if (!Number.isNaN(when.getTime())) {
        const two = (n) => String(n).padStart(2, "0");
        return `${when.getFullYear()}-${two(when.getMonth() + 1)}-${two(when.getDate())} ${two(when.getHours())}:${two(when.getMinutes())}:${two(when.getSeconds())}`;
      }
    }
    return text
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
        return `<tr ${attr}>${row.cells.map((cell) => `<td>${cell && typeof cell.html === "string" ? cell.html : escapeHtml(shown(cell))}</td>`).join("")}</tr>`;
      }).join("")
    }</tbody></table>`;
  }

  function dexHtml(label, html) {
    return `<dt>${escapeHtml(label)}</dt><dd>${html || "—"}</dd>`;
  }

  function dexField(label, value) {
    return `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(shown(value))}</dd>`;
  }

  function renderSkillDetail(detail) {
    const editor = canEditRecords();
    const editing = Boolean(editor && state.skillEditing);
    const unlocks = detail.unlocks || [];
    const unlockList = unlocks.length
      ? `<table class="detail-table"><thead><tr><th>Level</th><th>Unlock</th><th>Kind</th></tr></thead><tbody>${
          unlocks.map((row) => `<tr ${row.has_item === false && !row.craft_id ? 'data-no-item="1"' : `data-open-unlock-item="${escapeHtml(row.item)}"`} data-unlock-skill="${escapeHtml(detail.skill)}" data-unlock-item="${escapeHtml(row.item)}" data-unlock-kind="${escapeHtml(row.kind || "")}" data-craft-id="${escapeHtml(row.craft_id || "")}"><td>${escapeHtml(shown(row.level))}</td><td>${escapeHtml(row.item)}</td><td>${escapeHtml(shown(row.kind))}</td></tr>`).join("")
        }</tbody></table>`
      : `<p class="muted">No unlocks saved.</p>`;
    const unlockEdit = unlocks.length
      ? `<table class="detail-table"><thead><tr><th>Level</th><th>Unlock</th><th>Kind</th><th></th></tr></thead><tbody>${
          unlocks.map((row) => `<tr><td>${escapeHtml(shown(row.level))}</td><td>${escapeHtml(row.item)}${row.description && row.description !== row.item ? `<br><span class="muted">${escapeHtml(row.description)}</span>` : ""}</td><td>${escapeHtml(shown(row.kind))}</td><td><button class="small-btn" type="button" data-edit-unlock="${escapeHtml(row.item)}">Edit</button></td></tr>`).join("")
        }</tbody></table>`
      : "";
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
        ${editor ? `<div class="action-row"><button type="button" data-edit-skill="1">Edit</button></div>` : ""}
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
    state.skillFormStart = JSON.stringify(formValues(els.browseDetail));
  }

  function craftLink(kind, target, label, title) {
    if (!target) return escapeHtml(label || "");
    return `<button class="link-btn" type="button" data-open-craft-${kind}="${escapeHtml(target)}" title="${escapeHtml(title)}">${escapeHtml(label)}</button>`;
  }

  function renderCraftDetail(detail) {
    const plant = detail.kind === "plant";
    const materials = detail.materials || [];
    const outputs = detail.outputs || [];
    const related = detail.related || [];
    const product = detail.item || detail.name;
    const savedItems = Array.isArray(detail.saved_items) ? new Set(detail.saved_items) : null;
    const itemTarget = (name) => (!savedItems || savedItems.has(name) ? name : "");
    const itemRow = (name) => (itemTarget(name) ? `data-open-craft-item="${escapeHtml(name)}"` : "");
    const productLink = craftLink("item", itemTarget(product), detail.name, `Open ${product} in Items`);
    const skillLink = craftLink("skill", detail.skill, detail.skill, `Open ${detail.skill} in Skills`);
    const levelNote = detail.unlock_level && detail.level && String(detail.unlock_level) !== String(detail.level)
      ? `<p class="body">Skills unlocks this at Level ${escapeHtml(detail.unlock_level)}. The journal lists Level ${escapeHtml(detail.level)}.</p>`
      : "";
    const materialTable = materials.length
      ? `<table class="detail-table"><thead><tr><th>Qty</th><th>Item</th><th>Value</th></tr></thead><tbody>${
          materials.map((row) => `<tr ${itemRow(row.item)}><td>${escapeHtml(shown(row.qty))}</td><td>${escapeHtml(row.item)}</td><td>${escapeHtml(yenShown(row.value))}</td></tr>`).join("")
        }</tbody></table>`
      : `<p class="muted">${detail.journal === false ? "No journal materials saved for this unlock." : "No materials listed."}</p>`;
    const outputTable = outputs.length > 1
      ? `<h3>Outputs</h3><table class="detail-table"><thead><tr><th>Qty</th><th>Item</th></tr></thead><tbody>${
          outputs.map((row) => `<tr ${itemRow(row.item)}><td>${escapeHtml(shown(row.qty))}</td><td>${escapeHtml(row.item)}</td></tr>`).join("")
        }</tbody></table>`
      : "";
    const relatedTable = related.length
      ? `<h3>Other recipes</h3><table class="detail-table"><thead><tr><th>Recipe</th><th>Materials</th></tr></thead><tbody>${
          related.map((row) => `<tr data-open-craft="${escapeHtml(row.id)}"><td>${escapeHtml(row.name)}</td><td>${escapeHtml((row.materials || []).join(", "))}</td></tr>`).join("")
        }</tbody></table>`
      : "";
    if (plant) {
      const values = detail.values || [];
      els.browseDetail.innerHTML = `
        <h2>${productLink}</h2>
        <p class="muted">${skillLink} plant</p>
        <dl class="dex-grid">
          ${dexField("Req. Lv.", detail.level)}
          ${dexField("Difficulty", detail.difficulty)}
          ${dexField("Total growth", detail.growth)}
          ${dexField("Stage / recovery", detail.stage)}
          ${dexField("Can buy seed?", detail.seed)}
          ${dexField("Yield", detail.yield)}
          ${dexField("Exp. each", detail.xp)}
          ${detail.tracked_xp ? dexField("Tracked XP each", detail.tracked_xp) : ""}
          ${dexField("Value", yenShown(detail.value))}
          ${detail.unlock_level ? dexField("Skills level", detail.unlock_level) : ""}
        </dl>
        ${levelNote}
        <h3>Value by quality</h3>
        <table class="detail-table"><thead><tr><th>None</th><th>Bronze</th><th>Silver</th><th>Gold</th></tr></thead><tbody>
          <tr>${[0, 1, 2, 3].map((index) => `<td>${escapeHtml(yenShown(values[index]))}</td>`).join("")}</tr>
        </tbody></table>
        ${detail.skill === "Apricorn Farming" ? `<p class="body">Apricorn Farming uses the same growth stages as Berry Farming.</p>` : ""}
        <h3>Growth stages</h3>
        ${detailTable(["Stage", "Plant"], (detail.stages || []).map((row) => ({ cells: [row.stage, row.label] })))}
      `;
      return;
    }
    els.browseDetail.innerHTML = `
      <h2>${productLink}</h2>
      <p class="muted">${skillLink} ${escapeHtml((detail.unlock_kind || "recipe").toLocaleLowerCase())}</p>
      <dl class="dex-grid">
        ${dexField("Journal level", detail.level)}
        ${detail.unlock_level ? dexField("Skills level", detail.unlock_level) : ""}
        ${dexField("XP", detail.xp)}
        ${dexField("Value", yenShown(detail.value))}
        ${detail.fuel ? dexField("Fuel", detail.fuel) : ""}
        ${detail.type ? dexField("Type", detail.type) : ""}
        ${detail.handle ? dexField("Handle", detail.handle) : ""}
        ${dexField("Output", `${detail.qty || "1"} ${detail.item || detail.name}`)}
      </dl>
      ${levelNote}
      ${detail.note ? `<p class="body">${escapeHtml(detail.note)}</p>` : ""}
      <h3>Materials</h3>
      ${materialTable}
      ${outputTable}
      ${relatedTable}
    `;
  }

  function shuntRecentText(detail) {
    const recent = detail.recent || [];
    return recent.length ? recent.join(" · ") : "—";
  }

  function shuntRouteRows(rows) {
    return (rows || []).map((row) => ({ route: row.route, cells: [row.route, row.count] }));
  }

  function shuntRouteCount(row, route) {
    const match = (row.route_counts || []).find((entry) => String(entry.route || "").toLocaleLowerCase() === String(route || "").toLocaleLowerCase());
    return match ? Number(match.count) || 0 : 0;
  }

  function shuntRouteTotal(rows) {
    if (state.shuntRoute === "All routes") return 0;
    return (rows || []).reduce((sum, row) => sum + shuntRouteCount(row, state.shuntRoute), 0);
  }

  function shuntRouteTotalText(view, rows) {
    if (view !== "shunting" || state.shuntRoute === "All routes") return "";
    return ` · Total Encounters on this route: ${shuntRouteTotal(rows)}`;
  }

  function shuntSortOptions() {
    const values = ["dex", "species", "lifetime", "now"];
    if (state.shuntRoute !== "All routes") values.push("route");
    if (state.shuntSort === "route" && state.shuntRoute === "All routes") state.shuntSort = "dex";
    const shown = applyBrowseFilters("shunting", state.catalog || []);
    return values.map((value) => {
      const label = value === "route"
        ? `Total Encounters on this route: ${shuntRouteTotal(shown)}`
        : ({ dex: "No.", species: "Pokémon", lifetime: "Lifetime", now: "Now" }[value] || value);
      return `<option value="${escapeHtml(value)}"${value === state.shuntSort ? " selected" : ""}>${escapeHtml(label)}</option>`;
    }).join("");
  }

  async function keepShuntSelection(species) {
    const name = String(species || "").trim();
    if (!name || state.view !== "shunting") return;
    const card = Array.from(document.querySelectorAll("#browse-grid .card")).find((node) => node.dataset.name === name);
    if (card) {
      document.querySelectorAll(".card").forEach((node) => node.classList.remove("active"));
      card.classList.add("active");
      els.browseBody.classList.add("has-selection");
    } else if (!state.catalog.some((row) => String(row.species).toLocaleLowerCase() === name.toLocaleLowerCase())) {
      // The last hunt for a Pokémon without encounters was removed.
      state.shuntDetail = null;
      state.shownRecord = null;
      els.browseDetail.innerHTML = `<p class="muted">Select a card to see the saved details.</p>`;
      return;
    }
    await openDetail("shunt", name);
  }

  function renderShuntDetail(detail) {
    if (state.shuntIncrementSpecies !== detail.species) {
      state.shuntIncrementSpecies = detail.species || "";
      state.shuntIncrementRoute = "";
      state.shuntIncrementFull = false;
    }
    const routeFilter = state.shuntIncrementRoute || "";
    const recentRows = (detail.recent_shunts || []).map((row) => ({
      cells: [row.encounters, row.shinies, shortWhen(row.started_at), shortWhen(row.ended_at),
        { html: `<button class="small-btn" type="button" data-delete-shunt="${escapeHtml(row.id)}" data-count="${escapeHtml(row.encounters)}">Delete</button>` }],
    }));
    const incrementSource = (detail.increments || []).filter((row) => !routeFilter || String(row.location || "") === routeFilter);
    const incrementLimit = 10;
    const incrementVisible = state.shuntIncrementFull ? incrementSource : incrementSource.slice(0, incrementLimit);
    const incrementRows = incrementVisible.map((row) => ({
      id: row.id,
      cells: [row.count, row.location, row.lifetime, shortWhen(row.logged_at)],
    }));
    const incrementMore = incrementSource.length > incrementLimit
      ? `<p class="muted"><button type="button" data-shunt-increments-full="${state.shuntIncrementFull ? "0" : "1"}">${state.shuntIncrementFull ? "Show last 10" : "Show full log"}</button></p>`
      : "";
    els.browseDetail.innerHTML = `
      <h2>#${escapeHtml(detail.dex_number || "?")} ${recordLink("pokemon", (detail.pokemon_links || {})[detail.species], detail.species)}</h2>
      <div class="shunt-stats">
        <section><span>Lifetime:</span><strong>${escapeHtml(detail.lifetime || 0)}</strong><p>Total across the tracker</p></section>
        <section><span>Recent:</span><strong>${escapeHtml(shuntRecentText(detail))}</strong><p>Up to 3 previous shunt totals</p></section>
        <section><span>Now:</span><strong>${escapeHtml(detail.active ? detail.now : "—")}</strong><p>${detail.active ? "Current shunt after Start" : "Start the shunt to count"}</p></section>
      </div>
      <div class="action-row">
        ${detail.active
          ? `<button class="primary" type="button" data-stop-shunt="${escapeHtml(detail.species)}">Stop the shunt</button>`
          : `<button class="primary" type="button" data-start-shunt="${escapeHtml(detail.species)}">Start the shunt</button>`}
      </div>
      <div class="shunt-stats">
        <section><span>Current shiny odds</span><strong>${escapeHtml(detail.odds || "1 / 8192")}</strong><p>Base rate · Standard</p></section>
        <section><span>Cumulative probability</span><strong>${escapeHtml(detail.active ? detail.now_chance : detail.lifetime_chance)}</strong><p>Chance of at least 1 shiny in ${detail.active ? "Now" : "Lifetime"}</p></section>
        <section><span>Hunt pace & time</span><strong>${escapeHtml(detail.active ? detail.pace : "—")}</strong><p>${detail.active ? `Elapsed: ${escapeHtml(detail.elapsed || "")}` : "Starts after Start the shunt"}</p></section>
      </div>
      <p class="muted">Shinies: ${escapeHtml(detail.shinies || 0)} lifetime${detail.active ? ` · ${escapeHtml(detail.now_shinies || 0)} this shunt` : ""}. ${Number(detail.session || 0) !== Number(detail.lifetime || 0) ? `Tracker session ${escapeHtml(detail.session || 0)}, chain` : "Chain"} ${escapeHtml(detail.chain || 0)}.</p>
      ${detail.active ? `
        <div class="action-row">
          <span class="muted">Adjust Now:</span>
          <button type="button" data-adjust-shunt="${escapeHtml(detail.species)}" data-delta="-5">-5</button>
          <button type="button" data-adjust-shunt="${escapeHtml(detail.species)}" data-delta="-1">-1</button>
          <button type="button" data-adjust-shunt="${escapeHtml(detail.species)}" data-delta="1">+1</button>
          <button type="button" data-adjust-shunt="${escapeHtml(detail.species)}" data-delta="5">+5</button>
        </div>
      ` : ""}
      <h3>Encounters per route</h3>
      ${detailTable(["Route", "Encounters"], shuntRouteRows(detail.route_counts), (row) => `data-shunt-route="${escapeHtml(row.route)}"`)}
      ${detail.active ? `<h3>This shunt by route</h3>${detailTable(["Route", "Now"], shuntRouteRows(detail.now_routes), (row) => `data-shunt-route="${escapeHtml(row.route)}"`)}` : ""}
      <h3>Previous shunts</h3>
      ${recentRows.length ? detailTable(["Encounters", "Shinies", "Started", "Stopped", ""], recentRows) : `<p class="muted">No finished shunt saved yet.</p>`}
      <h3>Tracker increments${routeFilter ? `: ${escapeHtml(routeFilter)}` : ""}</h3>
      ${routeFilter ? `<p class="muted"><button type="button" data-shunt-route="">Show all routes</button></p>` : `<p class="muted">Click a route to show only that route. Click an increment to open its log entry.</p>`}
      ${incrementRows.length ? detailTable(["Encounters", "Route", "Lifetime", "Logged at"], incrementRows, (row) => row.id ? `data-open-log="${escapeHtml(row.id)}"` : "") : `<p class="muted">${routeFilter ? "No encounter increase saved for this route." : "No encounter increase saved yet."}</p>`}
      ${incrementMore}
    `;
  }

  function pokemonNoteRows(detail) {
    const lookup = compactLookup();
    const spawnRows = (detail.spawns || []).filter((row) => String(row.notes || "").trim()).map((row) => {
      const label = [row.location, row.method].filter(Boolean).join(" · ");
      return `
        <div class="list-row">
          <span>${escapeHtml(label)}: ${escapeHtml(row.notes)}</span>
          ${lookup ? "" : `<span class="action-row">
            <button type="button" data-edit-pokemon-spawn-note="${escapeHtml(detail.species)}" data-location="${escapeHtml(row.location || "")}" data-method="${escapeHtml(row.method || "")}" data-note="${escapeHtml(row.notes || "")}" data-spawn-key="${escapeHtml(row.spawn_key || "")}">Edit</button>
          </span>`}
        </div>`;
    });
    const freeNotes = (detail.availability_notes || []).map((row) => `
        <div class="list-row">
          <span>${escapeHtml(row.note || "")}</span>
          ${lookup ? "" : `<span class="action-row">
            <button type="button" data-edit-pokemon-note="${escapeHtml(String(row.id || ""))}" data-note="${escapeHtml(row.note || "")}">Edit</button>
          </span>`}
        </div>`);
    const rows = [...spawnRows, ...freeNotes];
    return rows.join("") || `<p class="muted">No local notes saved for this Pokémon.</p>`;
  }

  function paintPokemonChoice(name) {
    const row = (state.rows || []).find((item) => item.species === name)
      || (state.catalog || []).find((item) => item.species === name);
    if (!row) {
      els.browseDetail.innerHTML = `<h2>${escapeHtml(name)}</h2>`;
      return;
    }
    const encounters = Number(row.encounters || 0);
    const routes = row.routes || [];
    els.browseDetail.innerHTML = `
      <h2>#${escapeHtml(row.dex_number || "?")} ${escapeHtml(row.species)}</h2>
      <p class="muted">${escapeHtml(row.species)}: ${encounters} lifetime encounter${encounters === 1 ? "" : "s"}, ${routes.length ? `found at ${routes.length} route${routes.length === 1 ? "" : "s"}` : (encounters ? "No route logged" : "found at 0 routes")}.</p>
    `;
  }

  function wikiButton(kind, name, title) {
    return `<button type="button" data-wiki-review="${escapeHtml(name)}" data-wiki-kind="${kind}" data-wiki-title="${escapeHtml(title || name)}">Wiki</button>`;
  }

  function genderText(detail) {
    const part = (label, value) => {
      const text = String(value ?? "").trim();
      if (!text) return "";
      return `${label} ${/^\d+(\.\d+)?$/.test(text) ? `${text}%` : text}`;
    };
    return [part("Male", detail.gender_male), part("Female", detail.gender_female)].filter(Boolean).join(" · ");
  }

  function renderPokemonDetail(detail) {
    const editor = canEditRecords();
    const encounters = Number(detail.encounters || 0);
    const routes = detail.routes || [];
    const review = catalogReviewLine(detail);
    const moves = detail.moves || {};
    const links = detail.links || {};
    const target = (kind, name) => (links[kind] || {})[name] || "";
    const linked = (kind, name) => linkCell(kind, target(kind, name), name);
    const abilityLinks = (...names) => names.filter(Boolean).map((name) => recordLink("ability", target("ability", name), name)).join(" · ");
    const levelMoves = (moves.level_up || []).filter((row) => row && String(row.move || "").trim()).map((row) => ({
      cells: [row.level, linked("move", row.move), row.power, row.accuracy, row.pp],
    }));
    const tmMoves = (moves.tm || []).filter((row) => row && String(row.move || "").trim()).map((row) => ({
      cells: [row.tm, linked("move", row.move), row.power, row.accuracy, row.pp],
    }));
    const evolution = (detail.evolution || []).filter((row) => row && (String(row.to || "").trim() || String(row.from || "").trim())).map((row) => ({
      cells: [linked("pokemon", row.from), row.condition, linked("pokemon", row.to)],
    }));
    const items = uniqueBattleItems(detail.items || []).map((row) => ({
      cells: [linked("item", row.item), row.method, row.location],
    }));
    els.browseDetail.innerHTML = `
      <h2>#${escapeHtml(detail.dex_number || "?")} ${escapeHtml(detail.species)}</h2>
      <p class="muted">${escapeHtml(detail.species)}: ${encounters} lifetime encounter${encounters === 1 ? "" : "s"}, ${routes.length ? `found at ${routes.length} route${routes.length === 1 ? "" : "s"}` : (encounters ? "No route logged" : "found at 0 routes")}.</p>
      <div class="action-row">
        ${editor ? `<button type="button" data-edit-pokedex="${escapeHtml(detail.species)}">Edit Pokédex</button>` : ""}
        ${compactLookup() ? "" : `<button type="button" data-check-pokemon-errors="${escapeHtml(detail.species)}">Check for Errors</button>
        ${wikiButton("pokemon", detail.species)}`}
        <button type="button" data-pokemon-history="1">History (${pokemonHistoryCount(detail)})</button>
        ${editor ? `<button type="button" data-delete-pokemon="${escapeHtml(detail.species)}">Delete</button>` : ""}
      </div>
      ${compactLookup() ? "" : `<p id="pokemon-review">${escapeHtml(review)}</p>`}
      <h3>Pokédex</h3>
      ${detail.has_pokedex ? `
        <dl class="dex-grid">
          ${dexField("Type", detail.types)}
          ${dexField("Category", detail.category)}
          ${dexField("Height", detail.height)}
          ${dexField("Weight", detail.weight)}
          ${dexField("Gender", genderText(detail))}
          ${dexField("HP", detail.hp)}
          ${dexField("Attack", detail.attack)}
          ${dexField("Defense", detail.defense)}
          ${dexField("Sp. Atk", detail.spatk)}
          ${dexField("Sp. Def", detail.spdef)}
          ${dexField("Speed", detail.speed)}
          ${dexField("Total", detail.stat_total)}
          ${dexHtml(detail.ability && detail.ability2 ? "Abilities" : "Ability", abilityLinks(detail.ability, detail.ability2))}
          ${dexHtml("Hidden ability", abilityLinks(detail.hidden_ability))}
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
      <h3>Locations</h3>
      <p class="muted">${detail.availability ? `${escapeHtml(detail.availability)}. ` : ""}(AJ) is The Adventurer's Journal. (FL) is Field Ledger play logs. M is Dawn and Morning, D is Day, and N is Dusk and Night.</p>
      ${(detail.locations || []).length ? detailTable(["Location", "Method", "Time"], (detail.locations || []).map((row) => ({ cells: [row.label || row.location, row.method, row.time] }))) : `<p class="muted">No journal spawn list or logged route is saved for this Pokémon.</p>`}
      <h3>Notes</h3>
      <p class="muted">These notes stay on this computer. They are not added to wiki drafts, published, or shared.</p>
      ${pokemonNoteRows(detail)}
      ${compactLookup() ? "" : `<div class="action-row">
        <button type="button" data-add-pokemon-note="${escapeHtml(detail.species)}">Add note</button>
      </div>`}
      <h3>Battle items</h3>
      ${items.length ? detailTable(["Item", "How", "Route"], items) : `<p class="muted">No battle items logged yet.</p>`}
    `;
  }

  function pokemonHistoryCount(detail) {
    const ids = new Set([
      ...(detail.sightings || []).map((row) => `id:${row.id}`),
      ...(detail.battles || []).map((row, index) => row.id ? `id:${row.id}` : `battle:${index}`),
      ...(detail.log_entries || []).map((row) => `id:${row.event_id}`),
    ]);
    return ids.size;
  }

  function openPokemonHistory(kind) {
    const detail = state.pokemonDetail;
    if (!detail) return;
    const kinds = [
      ["logs", "Log entries", (detail.log_entries || []).length],
      ["tracker", "Tracker updates", (detail.sightings || []).length],
      ["battles", "Wild battles", (detail.battles || []).length],
    ];
    const current = kind || (kinds.find((entry) => entry[2]) || kinds[0])[0];
    let body = "";
    state.pokemonSelectedLogId = null;
    if (current === "tracker") {
      const rows = (detail.sightings || []).map((row) => ({
        id: row.id,
        cells: [row.location, row.lifetime, row.chain, row.shinies, shortWhen(row.logged_at)],
      }));
      body = rows.length ? detailTable(["Route", "Lifetime", "Chain", "Shinies", "Logged at"], rows, (row) => `data-open-log="${escapeHtml(row.id)}"`) : `<p class="muted">No tracker updates saved.</p>`;
    } else if (current === "battles") {
      const rows = (detail.battles || []).map((row) => ({
        id: row.id,
        cells: [row.ally_label || row.ally, row.amount, (row.opponent_labels || row.opponents || []).join(", "), row.location, shortWhen(row.logged_at)],
      }));
      body = rows.length ? detailTable(["Your Pokémon", "Exp.", "Wild Pokémon", "Route", "Logged at"], rows, (row) => row.id ? `data-open-log="${escapeHtml(row.id)}"` : "") : `<p class="muted">No wild battles logged yet.</p>`;
    } else {
      const rows = (detail.log_entries || []).map((row) => ({
        id: row.event_id,
        cells: [row.status === "user" ? "User" : row.status, row.kind, summaryText(row.summary)],
      }));
      if (rows.length === 1) state.pokemonSelectedLogId = String(rows[0].id);
      body = rows.length ? detailTable(["Status", "Kind", "Summary"], rows, (row) => `data-select-pokemon-log="${escapeHtml(row.id)}" class="${String(row.id) === state.pokemonSelectedLogId ? "active" : ""}"`) : `<p class="muted">No log row recorded this Pokémon.</p>`;
    }
    const canEdit = current === "logs" && !compactLookup() && (detail.log_entries || []).length > 0;
    showModal(`
      <h2>History: ${escapeHtml(detail.species)}</h2>
      <div class="action-row" role="group" aria-label="History filter">
        ${kinds.map(([key, label, count]) => `<button type="button" class="${key === current ? "primary" : ""}" aria-pressed="${key === current}" data-history-filter="${key}">${label} (${count})</button>`).join("")}
      </div>
      <div class="history-list">${body}</div>
      <div class="action-row">
        ${canEdit ? `<button type="button" data-pokemon-edit-entry="1"${state.pokemonSelectedLogId ? "" : " disabled"} title="Select a log entry to edit">Edit entry</button>` : ""}
        <button type="button" data-close-modal="1">Close</button>
      </div>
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

  async function openLoggedEvent(id, returning = false) {
    if (!returning) pushPlace(currentPlace());
    hideModal();
    pagedRows = null;
    state.logStatus = "all";
    state.logKind = "all";
    state.logRoute = "All routes";
    state.tabSearch = "";
    setLogSelection([id], id);
    state.pinLogId = String(id);
    await showView("logs", { keepSearch: true, keepBack: true });
    const row = (state.rows || []).find((item) => String(item.id) === String(id));
    if (row) {
      await openDetail("log", "", row.id);
      els.browseGrid.querySelector(".card.active")?.scrollIntoView({ block: "nearest" });
    }
    else setText("footer-status", "That log entry is not in the current log list.");
  }

  async function showItemInLog(item, eventId) {
    pushPlace(currentPlace());
    hideModal();
    pagedRows = null;
    state.logStatus = "all";
    state.logKind = "all";
    state.logRoute = "All routes";
    state.tabSearch = item || "";
    setLogSelection(eventId ? [eventId] : [], eventId || null);
    if (eventId) state.pinLogId = String(eventId);
    await showView("logs", { keepSearch: true, keepBack: true });
    const row = eventId
      ? (state.rows || []).find((entry) => String(entry.id) === String(eventId))
      : (state.rows || [])[0];
    if (row) {
      await openDetail("log", "", row.id);
      els.browseGrid.querySelector(".card.active")?.scrollIntoView({ block: "nearest" });
    }
    else setText("footer-status", item ? `${item} has no log row in the current list.` : "That log entry is not in the current log list.");
  }

  function openItemLogs() {
    const detail = state.itemDetail;
    if (!detail) return;
    const rows = (detail.log_entries || []).map((row) => ({
      id: row.event_id,
      cells: [row.status === "user" ? "User" : row.status, row.kind, summaryText(row.summary)],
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

  async function openCraft(craftId) {
    pushPlace(currentPlace());
    const already = state.view === "crafting";
    const keepSkill = state.craftSkill;
    const keepKind = state.craftKind;
    const keepSearch = state.tabSearch;
    if (!already) await showView("crafting", { keepBack: true });
    else if (state.catalogView !== "crafting") await loadBrowse("crafting");
    if (already) {
      state.craftSkill = keepSkill;
      state.craftKind = keepKind;
      state.tabSearch = keepSearch;
      renderFilters("crafting");
      renderCatalogRows("crafting");
    }
    let card = document.querySelector(`#browse-grid .card[data-name="${CSS.escape(craftId)}"]`);
    if (!card) {
      state.craftSkill = "All skills";
      state.craftKind = "all";
      state.tabSearch = "";
      renderFilters("crafting");
      renderCatalogRows("crafting");
      card = document.querySelector(`#browse-grid .card[data-name="${CSS.escape(craftId)}"]`);
    }
    if (card) {
      document.querySelectorAll(".card").forEach((node) => node.classList.remove("active"));
      card.classList.add("active");
      els.browseBody.classList.add("has-selection");
      card.scrollIntoView({ block: "nearest" });
    } else {
      els.browseBody.classList.add("has-selection");
    }
    await openDetail("craft", craftId);
  }

  async function openSkill(name) {
    await followLink("skill", name);
  }

  async function openUnlockItem(name) {
    await followLink("item", name);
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
    return { none: "Do not save", "1h": "1 hour", "1d": "1 day", "3d": "3 days" }[key] || key || "1 day";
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
      if (id === "compact") return onOff(settings.compact_wheel);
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
      if (id === "pages") return state.status ? plural(state.status.wiki_pages, "page") : "—";
      if (id === "import") return "Items, Pokémon, Skills, Move Sets, Abilities";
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
    const player = Boolean(state.settings && state.settings.player_mode);
    const items = (SETUP_GROUPS[state.setupGroup] || []).filter((item) => !(player && state.setupGroup === "wiki" && (item.id === "login" || item.id === "logout")));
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

  function applySavedBrowseSort() {
    if (state.browseSortReady || !state.settings) return;
    state.pokemonSort = state.settings.pokemon_sort || "dex";
    state.pokemonSortReverse = Boolean(state.settings.pokemon_sort_reverse);
    state.moveSort = state.settings.move_sort || "name";
    state.moveSortReverse = Boolean(state.settings.move_sort_reverse);
    state.browseSortReady = true;
  }

  function saveBrowseSort(kind) {
    const payload = kind === "pokemon"
      ? { kind: "pokemon", sort: state.pokemonSort, reverse: state.pokemonSortReverse }
      : { kind: "move", sort: state.moveSort, reverse: state.moveSortReverse };
    GrabberApi.call("save_browse_sort", payload).catch(() => {});
  }

  async function loadSetup() {
    state.settings = await GrabberApi.call("get_settings");
    applySavedBrowseSort();
    renderSetup();
  }

  function renderStatus(status) {
    state.status = status;
    const enteringPlayer = Boolean(status.player_mode) && !state.playerModeApplied;
    if (enteringPlayer) state.logStatus = "all";
    state.playerModeApplied = Boolean(status.player_mode);
    if (state.settings) {
      state.settings.player_mode = Boolean(status.player_mode);
      if (status.app_mode) state.settings.app_mode = status.app_mode;
    }
    if (enteringPlayer && state.view === "logs") {
      loadBrowse("logs").catch(() => {});
    }
    setText("wiki-label", status.wiki_online ? "Wiki cache ready" : "Wiki cache empty");
    setText("wiki-meta", `Last cache ${status.wiki_updated}`);
    setText("side-pages", String(status.wiki_pages));
    setText("side-updated", status.wiki_updated);
    const modePill = document.getElementById("mode-pill");
    if (modePill) {
      modePill.textContent = status.player_mode ? "Player" : "Editor";
      modePill.title = status.player_mode ? "Player mode. Click to change mode." : "Editor mode. Click to change mode.";
    }
    const spoilerPill = document.getElementById("spoiler-pill");
    if (spoilerPill) spoilerPill.textContent = status.hide_spoilers ? "Hide Spoilers on" : "Hide Spoilers off";
    const publishPill = document.getElementById("publish-pill");
    if (publishPill) publishPill.hidden = Boolean(status.player_mode);
    const compactPill = document.getElementById("compact-pill");
    if (compactPill) {
      compactPill.hidden = Boolean(compactTabWindow());
      compactPill.textContent = status.compact_wheel ? "Compact Wheel on" : "Compact Wheel";
      compactPill.title = status.compact_wheel ? "Turn Compact Wheel off" : "Turn Compact Wheel on";
    }
    renderTourNotice(status);
    const draftsNav = document.querySelector('#nav button[data-view="drafts"]');
    if (draftsNav) draftsNav.hidden = Boolean(status.player_mode);
    if (state.settings) {
      state.settings.compact_wheel = Boolean(status.compact_wheel);
      state.settings.compact_expanded = Boolean(status.compact_expanded);
    }
    if (!status.compact_wheel) state.compactExpanded = false;
    applyCompactChrome();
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
    setText("footer-cache", `Cache ${plural(status.wiki_pages, "page")}`);
    setText("footer-version", `v${status.version}`);
    const recentKey = JSON.stringify((status.recent_logs || []).map((row) => [row.id, row.status, row.summary]));
    if (recentKey !== state.recentLogKey) {
      state.recentLogKey = recentKey;
      renderLogs(status.recent_logs || [], els.railLogs, true);
    }
    const progress = status.progress || {};
    const total = Math.round(((progress.pokemon || 0) + (progress.skills || 0) + (progress.items || 0)) / 3);
    setText("progress-total", `${total}%`);
    const catalogs = status.catalogs || {};
    const ready = (key, what) => (status.catalogs && progress[`${key}_ready`] != null ? `${progress[`${key}_ready`]} of ${catalogs[key]} ${what}` : what);
    const progressNotes = {
      "Pokémon": ready("pokemon", "Pokémon have types saved"),
      "Skills": ready("skills", "skills have unlocks saved"),
      "Items": ready("items", "items have descriptions saved"),
    };
    const progressHost = document.querySelector(".top-progress");
    state.progressInfo = { total, notes: Object.values(progressNotes) };
    if (progressHost) progressHost.title = `Catalog completeness: the average of these three.\n${Object.values(progressNotes).join("\n")}.`;
    document.getElementById("progress-ring").style.background =
      `conic-gradient(var(--green) 0 ${total}%, #1b2a40 ${total}% 100%)`;
    document.getElementById("progress-list").innerHTML = [
      ["Pokémon", progress.pokemon || 0],
      ["Skills", progress.skills || 0],
      ["Items", progress.items || 0],
    ].map(([label, value]) => `<li title="${escapeHtml(progressNotes[label])}"><span>${label}</span><strong>${value}%</strong></li>`).join("");
    if (state.view === "dashboard" && state.settings) {
      const setupKey = [status.watching, status.hide_spoilers, status.player_mode, status.wiki_pages, status.app_mode, status.compact_wheel, status.compact_expanded].join("|");
      if (setupKey !== state.setupStatusKey) {
        state.setupStatusKey = setupKey;
        renderSetup();
      }
    }
  }

  function selectedLogIds() {
    return (state.selectedLogIds || []).map((id) => String(id));
  }

  function logIsSelected(id) {
    return selectedLogIds().includes(String(id));
  }

  function setLogSelection(ids, anchorId) {
    const unique = [];
    (ids || []).forEach((id) => {
      const key = String(id);
      if (!unique.includes(key)) unique.push(key);
    });
    state.selectedLogIds = unique;
    state.selectedLogId = unique.length ? unique[unique.length - 1] : null;
    if (anchorId != null) state.logAnchorId = anchorId;
    else if (unique.length === 1) state.logAnchorId = unique[0];
  }

  function renderLogs(rows, target, compact) {
    if (!rows.length) {
      target.innerHTML = `<p class="muted">No matching log rows.</p>`;
      return;
    }
    target.innerHTML = rows.map((row) => logCardHtml(row, compact)).join("");
  }

  function logCardHtml(row, compact) {
    return `
      <article tabindex="-1" class="${compact ? "feed-card" : "card"}${logIsSelected(row.id) || String(row.id) === String(state.selectedLogId) ? " active" : ""}${logIsSelected(row.id) && selectedLogIds().length > 1 ? " selected" : ""}" data-kind="log" data-id="${row.id}">
        <div>
          <h3>${escapeHtml(row.subject || row.kind)}</h3>
          <p>${escapeHtml(summaryText(row.summary))}</p>
          <div class="meta">${pill(row.kind)}${pill(row.status)}${row.location ? pill(row.location) : ""}</div>
        </div>
        <span class="muted">${escapeHtml(row.ago)}</span>
      </article>
    `;
  }

  // Long lists (logs, drafts) draw a page of cards at a time. state.rows stays complete.
  const PAGE_SIZE = 150;
  let pagedRows = null;
  const pageObserver = "IntersectionObserver" in window
    ? new IntersectionObserver((entries) => {
        if (entries.some((entry) => entry.isIntersecting && entry.target.isConnected)) showMoreRows(1);
      }, { rootMargin: "400px 0px" })
    : null;

  function pageButtons() {
    els.browseGrid.querySelectorAll("[data-more-rows]").forEach((node) => node.remove());
    if (pageObserver) pageObserver.disconnect();
    if (!pagedRows) return;
    const { start, end, rows } = pagedRows;
    if (start > 0) {
      els.browseGrid.insertAdjacentHTML("afterbegin", `<button class="more-rows" type="button" data-more-rows="-1">Show ${Math.min(PAGE_SIZE, start)} previous (${start} above)</button>`);
    }
    if (end < rows.length) {
      els.browseGrid.insertAdjacentHTML("beforeend", `<button class="more-rows" type="button" data-more-rows="1">Show more (${rows.length - end} left)</button>`);
      if (pageObserver) pageObserver.observe(els.browseGrid.lastElementChild);
    }
  }

  function showMoreRows(direction) {
    if (!pagedRows || pagedRows.view !== state.view || !els.browseGrid.querySelector("[data-more-rows]")) return;
    const grid = els.browseGrid;
    grid.querySelectorAll("[data-more-rows]").forEach((node) => node.remove());
    const { rows, html } = pagedRows;
    if (direction > 0) {
      const end = Math.min(rows.length, pagedRows.end + PAGE_SIZE);
      grid.insertAdjacentHTML("beforeend", rows.slice(pagedRows.end, end).map(html).join(""));
      pagedRows.end = end;
      pageButtons();
      return;
    }
    const first = grid.firstElementChild;
    const before = first.getBoundingClientRect().top;
    const start = Math.max(0, pagedRows.start - PAGE_SIZE);
    grid.insertAdjacentHTML("afterbegin", rows.slice(start, pagedRows.start).map(html).join(""));
    pagedRows.start = start;
    pageButtons();
    grid.scrollTop += first.getBoundingClientRect().top - before;
  }

  function renderPagedRows(view, key, rows, focus, html) {
    const same = pagedRows && pagedRows.view === view && pagedRows.key === key;
    // A changed filter or sort starts from the top of the list.
    if (pagedRows && pagedRows.view === view && !same) focus = -1;
    let start = same ? pagedRows.start : 0;
    let end = same ? pagedRows.end : PAGE_SIZE;
    if (focus >= 0 && (focus < start || focus >= end)) {
      start = focus < PAGE_SIZE * 2 ? 0 : focus - 30;
      end = Math.max(start + PAGE_SIZE, focus + 30);
    }
    if (start >= rows.length) {
      start = 0;
      end = PAGE_SIZE;
    }
    pagedRows = { view, key, rows, html, start, end: Math.max(PAGE_SIZE, end) };
    const grid = els.browseGrid;
    const markup = rows.slice(pagedRows.start, pagedRows.end).map(html).join("");
    const scroll = grid.scrollTop;
    grid.innerHTML = markup;
    pageButtons();
    grid.scrollTop = same ? scroll : 0;
  }

  function paintLogSelection() {
    const selected = new Set(selectedLogIds());
    const many = selected.size > 1;
    const current = state.selectedLogId == null ? "" : String(state.selectedLogId);
    els.browseGrid.querySelectorAll('[data-kind="log"]').forEach((node) => {
      const id = String(node.dataset.id);
      const on = selected.has(id) || id === current;
      node.classList.toggle("active", on);
      node.classList.toggle("selected", many && selected.has(id));
    });
  }

  function pictureButtons(pictures) {
    if (!pictures.length) return "";
    if (pictures.length === 1) {
      return `<button type="button" data-open-picture="${escapeHtml(pictures[0].path)}">Open picture</button>`;
    }
    return `<div class="picture-choices">${pictures.map((picture) => `<button type="button" data-open-picture="${escapeHtml(picture.path)}">${escapeHtml(picture.label)}</button>`).join("")}</div>`;
  }

  async function showLogDetail(row) {
    const ids = selectedLogIds();
    if (ids.length > 1) {
      const editor = canEditRecords();
      els.browseDetail.innerHTML = `
        <h2>${ids.length} log rows selected</h2>
        <p class="muted">Confirm, Reject, Mark raw, Mark user, and Delete apply to every selected row.</p>
        ${compactLookup() ? "" : `<div class="action-row">
          ${editor ? `<button type="button" data-mark="confirmed">Confirm</button>
          <button type="button" data-mark="rejected">Reject</button>
          <button type="button" data-mark="raw">Mark raw</button>
          <button type="button" data-mark="user">Mark user</button>` : ""}
          <button type="button" data-log-delete="${escapeHtml(ids.join(","))}">Delete</button>
        </div>`}
      `;
      return;
    }
    if (!row) {
      els.browseDetail.innerHTML = `<p class="muted">Select a log to see the saved details.</p>`;
      return;
    }
    setLogSelection([row.id], row.id);
    const editor = canEditRecords();
    const detail = await GrabberApi.call("get_event", { id: row.id });
    if (state.view !== "logs" || String(state.selectedLogId) !== String(row.id) || selectedLogIds().length > 1) return;
    const pictures = (detail && detail.pictures) || [];
    state.shownRecord = { view: "logs", kind: "log", name: row.id, label: "Log" };
    els.browseDetail.innerHTML = `
      <h2>${escapeHtml(row.subject || row.kind)}</h2>
      <div class="meta">${pill(row.kind)}${pill(row.status)}${pill(row.ago)}</div>
      <p class="body">${escapeHtml(summaryText(row.summary))}</p>
      ${detail && detail.note_detail ? `<h3>Detail</h3><p class="body">${escapeHtml(detail.note_detail)}</p>` : ""}
      <p class="muted">${escapeHtml(row.location || "")} ${escapeHtml(row.skill || "")}</p>
      <div class="action-row">
        ${editor ? `<button type="button" data-mark="confirmed">Confirm</button>
        <button type="button" data-mark="rejected">Reject</button>
        <button type="button" data-mark="raw">Mark raw</button>
        <button type="button" data-mark="user">Mark user</button>` : ""}
        ${compactLookup() ? "" : `<button type="button" data-log-edit="${row.id}">Edit</button>
        <button type="button" data-log-delete="${row.id}">Delete</button>`}
        ${pictureButtons(pictures)}
      </div>
    `;
  }

  function openSelectedLog(rows) {
    const visible = new Set(rows.map((row) => String(row.id)));
    const kept = selectedLogIds().filter((id) => visible.has(id));
    if (kept.length) setLogSelection(kept, state.logAnchorId);
    else if (state.logResumeIndex != null && rows.length) {
      const index = Math.max(0, Math.min(state.logResumeIndex, rows.length - 1));
      setLogSelection([rows[index].id], rows[index].id);
    } else if (rows[0]) setLogSelection([rows[0].id], rows[0].id);
    else setLogSelection([]);
    state.logResumeIndex = null;
    const selected = rows.find((row) => String(row.id) === String(state.selectedLogId)) || null;
    showLogDetail(selected);
    if (!rows.length) {
      pagedRows = null;
      renderLogs(rows, els.browseGrid, false);
      return;
    }
    const key = JSON.stringify([state.logStatus, state.logKind, state.logRoute, state.logSort, state.tabSearch, state.hideLocations, state.hideSessions]);
    renderPagedRows("logs", key, rows, rows.indexOf(selected), (row) => logCardHtml(row, false));
  }

  function chooseLogRow(id, event) {
    const rows = state.rows || [];
    const key = String(id);
    if (event && event.shiftKey && state.logAnchorId != null) {
      const start = rows.findIndex((row) => String(row.id) === String(state.logAnchorId));
      const end = rows.findIndex((row) => String(row.id) === key);
      if (start >= 0 && end >= 0) {
        const [from, to] = start < end ? [start, end] : [end, start];
        setLogSelection(rows.slice(from, to + 1).map((row) => row.id), state.logAnchorId);
        return;
      }
    }
    if (event && (event.ctrlKey || event.metaKey)) {
      const current = selectedLogIds();
      if (current.includes(key)) setLogSelection(current.filter((item) => item !== key), state.logAnchorId);
      else setLogSelection(current.concat([key]), state.logAnchorId || key);
      return;
    }
    setLogSelection([key], key);
  }

  function pokemonTypes(row) {
    return String(row.types || "").split(/[\s/,|&+]+/).filter(Boolean)
      .map((type) => type[0].toUpperCase() + type.slice(1).toLowerCase());
  }

  function itemSortPill(row) {
    const text = {
      buy: () => (row.buy_cost !== "" && row.buy_cost != null ? `Buy ${yen(row.buy_cost)}` : "No buy cost"),
      stores: () => yenStores(row.stores) || "No stores",
      harvests: () => plural(row.harvest_count, "harvest"),
      average: () => (row.average_xp === "" || row.average_xp == null ? "No average XP" : `${row.average_xp} avg XP`),
      thumbnail: () => (row.has_thumbnail ? "Thumbnail" : "No thumbnail"),
      wiki: () => `Wiki: ${row.wiki_page || "none"}`,
      wiki_status: () => (row.wiki_status === "matches" ? "matches" : ""),
    }[state.itemSort];
    const label = text ? text() : "";
    return label ? `<span class="pill sorted">${escapeHtml(label)}</span>` : "";
  }

  function cardHtml(view, row) {
    if (view === "items") {
      return `<article tabindex="-1" class="card" data-kind="item" data-name="${escapeHtml(row.item)}">
        ${row.thumbnail_url ? `<img src="${escapeHtml(row.thumbnail_url)}" alt="">` : `<div class="skill-icon"></div>`}
        <h3>${escapeHtml(row.item)}</h3>
        <p>${escapeHtml(categoryLabel(row.category) || "No category yet")}</p>
        <div class="meta">${itemSortPill(row)}${row.sell_value != null ? pill(yen(row.sell_value) + " value") : ""}${compactLookup() ? "" : `${row.has_description ? pill("Described") : pill("Needs text")}${row.needs_review ? pill("Needs review") : ""}${row.wiki_status && row.wiki_status !== "matches" ? pill(row.wiki_status) : ""}`}</div>
      </article>`;
    }
    if (view === "skills") {
      return `<article tabindex="-1" class="card" data-kind="skill" data-name="${escapeHtml(row.skill)}">
        ${row.thumbnail_url ? `<img src="${escapeHtml(row.thumbnail_url)}" alt="">` : `<div class="skill-icon"></div>`}
        <h3>${escapeHtml(row.skill)}</h3>
        <p>${escapeHtml(row.category || "Skill")}</p>
        <div class="meta">${pill(plural(row.unlocks, "unlock"))}</div>
      </article>`;
    }
    if (view === "crafting") {
      const plant = row.kind === "plant";
      return `<article tabindex="-1" class="card" data-kind="craft" data-name="${escapeHtml(row.id)}">
        <h3>${escapeHtml(row.name)}</h3>
        <p>${escapeHtml(row.skill || "Crafting")}</p>
        <div class="meta">${plant
          ? `${pill(row.growth || "Plant")}${row.xp ? pill(row.xp + " XP each") : ""}`
          : `${row.level ? pill("Lv " + row.level) : ""}${row.xp ? pill(row.xp + " XP") : ""}${row.value ? pill(yen(row.value)) : ""}`}</div>
      </article>`;
    }
    if (view === "pokemon") {
      return `<article tabindex="-1" class="card" data-kind="pokemon" data-name="${escapeHtml(row.species)}">
        <div class="pokemon-heading">
          <span class="muted">#${escapeHtml(row.dex_number || "?")}</span>
          <div class="pokemon-types">${pokemonTypes(row).map(pill).join("") || pill("Unknown")}</div>
        </div>
        <h3>${escapeHtml(row.species)}</h3>
        <p>${escapeHtml(row.category || "Pokémon")}</p>
        <div class="meta">${row.encounters ? pill(plural(row.encounters, "encounter")) : ""}${(row.routes || []).slice(0, 2).map(pill).join("")}${!compactLookup() && row.wiki_status ? pill(row.wiki_status) : ""}</div>
      </article>`;
    }
    if (view === "shunting") {
      const recent = (row.recent || []).length ? (row.recent || []).join(" · ") : "—";
      const routes = (row.route_counts || [])
        .filter((entry) => String(entry.route || "") !== "No route logged")
        .slice(0, 3)
        .map((entry) => pill(`${entry.route}: ${entry.count}`));
      return `<article tabindex="-1" class="card" data-kind="shunt" data-name="${escapeHtml(row.species)}">
        <div class="pokemon-heading">
          <span class="muted">#${escapeHtml(row.dex_number || "?")}</span>
          <div class="pokemon-types">${pokemonTypes(row).map(pill).join("") || pill("Unknown")}</div>
        </div>
        <h3>${escapeHtml(row.species)}</h3>
        <p>Lifetime: ${escapeHtml(row.lifetime || 0)} · Recent: ${escapeHtml(recent)} · Now: ${escapeHtml(row.active ? row.now : "—")}</p>
        <div class="meta">${row.active ? pill("Shunting") : ""}${routes.join("")}</div>
      </article>`;
    }
    if (view === "moves") {
      return `<article tabindex="-1" class="card" data-kind="move" data-name="${escapeHtml(row.identifier || row.name)}">
        <h3>${escapeHtml(row.name)}</h3>
        <p>${escapeHtml(row.description || "No description saved")}</p>
        <div class="meta">${pill(row.type || "Unknown")}${pill(row.category || "Move")}${row.power != null ? pill("Pow " + row.power) : ""}${row.priority != null ? pill("Pri " + row.priority) : ""}${!compactLookup() && row.wiki_status ? pill(row.wiki_status) : ""}</div>
      </article>`;
    }
    if (view === "abilities") {
      return `<article tabindex="-1" class="card" data-kind="ability" data-name="${escapeHtml(row.name)}">
        <h3>${escapeHtml(row.name)}</h3>
        <p>${escapeHtml(row.description || "No Generation 7 description found")}</p>
        <div class="meta">${pill((row.pokemon_count || 0) + " Pokémon")}</div>
      </article>`;
    }
    return `<article tabindex="-1" class="card" data-kind="draft" data-name="${escapeHtml(row.title)}" data-draft-kind="${escapeHtml(row.kind || "")}">
      <h3>${escapeHtml(row.title)}</h3>
      <p>${escapeHtml(row.detail || "")}</p>
      <div class="meta">${pill(row.kind)}</div>
    </article>`;
  }

  function lookupItemColumns() {
    if (!compactLookup()) return ITEM_COLUMNS;
    return ITEM_COLUMNS.filter(([key]) => !["review", "wiki", "wiki_status"].includes(key));
  }

  function resetLookupFilters() {
    if (!compactLookup()) return;
    state.itemReview = false;
    state.itemWiki = false;
    state.itemMissing = false;
    state.pokemonReview = false;
    state.pokemonWiki = false;
    state.moveReview = false;
    state.moveWiki = false;
    if (["review", "wiki", "wiki_status"].includes(state.itemSort)) state.itemSort = "item";
    if (state.pokemonSort === "review" || state.pokemonSort === "wiki") state.pokemonSort = "dex";
    if (state.moveSort === "review" || state.moveSort === "wiki") state.moveSort = "name";
  }

  function rememberBrowsePlace() {
    const search = document.getElementById("tab-search");
    return {
      grid: els.browseGrid ? els.browseGrid.scrollTop : 0,
      detail: els.browseDetail ? els.browseDetail.scrollTop : 0,
      focusId: document.activeElement && document.activeElement.id,
      searchStart: search && document.activeElement === search ? search.selectionStart : null,
      searchEnd: search && document.activeElement === search ? search.selectionEnd : null,
    };
  }

  function restoreBrowsePlace(place) {
    if (!place) return;
    if (els.browseGrid) els.browseGrid.scrollTop = place.grid || 0;
    if (els.browseDetail) els.browseDetail.scrollTop = place.detail || 0;
    if (place.focusId === "tab-search") {
      const search = document.getElementById("tab-search");
      if (search) {
        search.focus();
        if (place.searchStart != null) search.setSelectionRange(place.searchStart, place.searchEnd);
      }
    }
  }

  async function restoreBrowseSelection() {
    if (state.view === "logs" || state.view === "dashboard") return;
    const name = state.selected;
    if (!name) return;
    const card = Array.from(els.browseGrid.querySelectorAll(".card")).find((node) =>
      String(node.dataset.name || "") === String(name) || String(node.dataset.id || "") === String(name));
    if (!card) {
      // Keep a record opened by a link even when the current filters hide its card.
      const kept = state.shownRecord;
      if (!kept || kept.view !== state.view || String(kept.name) !== String(name) || panelEdits()) return;
      if (!state.catalog.length) return;
      els.browseBody.classList.add("has-selection");
      await openDetail(kept.kind, kept.name);
      return;
    }
    document.querySelectorAll("#browse-grid .card").forEach((node) => node.classList.remove("active"));
    card.classList.add("active");
    els.browseBody.classList.add("has-selection");
    const fresh = state.shownRecord && state.shownRecord.view === state.view && String(state.shownRecord.name) === String(name);
    if (fresh && panelEdits()) {
      await keepEditsRefresh(card.dataset.kind, card.dataset.name);
      return;
    }
    await openDetail(card.dataset.kind, card.dataset.name, card.dataset.id);
  }

  // Refresh the read-only parts of an open form and leave typed edits alone.
  async function keepEditsRefresh(kind, name) {
    const request = state.detailRequest;
    const detail = await GrabberApi.call(`get_${kind}`, { name });
    if (request !== state.detailRequest || !detail || !Object.keys(detail).length) return;
    if (kind === "item") refreshItemPanel(detail);
    if (kind === "skill") {
      const ids = ["skill-name", "skill-category-edit", "skill-info", "new-unlock-item", "new-unlock-level", "new-unlock-kind", "new-unlock-description"];
      const typed = ids.map((id) => document.getElementById(id).value);
      state.skillDetail = detail;
      renderSkillDetail(detail);
      ids.forEach((id, index) => { if (!(state.skillReload && index < 3)) document.getElementById(id).value = typed[index]; });
    }
  }

  function refreshItemPanel(detail) {
    state.itemDetail = detail;
    setText("item-stats", itemStatsLine(detail));
    setText("item-review", itemReviewLine(detail));
    document.getElementById("item-locations").innerHTML = itemLocations(detail);
    const history = document.getElementById("item-history");
    if (history) history.innerHTML = itemLogTable(detail);
    setText("item-history-count", itemHistoryLabel(detail));
    const unlocks = document.getElementById("item-unlocks");
    if (unlocks) unlocks.innerHTML = itemUnlockSection(detail);
    const sellers = document.getElementById("item-shops");
    if (sellers) sellers.innerHTML = itemShopSection(detail, itemShopRows(detail));
    const picture = els.browseDetail.querySelector("[data-picture-menu]");
    if (picture) picture.innerHTML = itemPictureInner(detail);
  }

  async function loadBrowse(view, live = false) {
    if (view === "training") return FieldLedgerTraining.open(state.status?.revision);
    if (view === "map") {
      await ensureMapReady();
      return FieldLedgerMap.open();
    }
    resetLookupFilters();
    const request = ++state.browseRequest;
    const revision = state.status?.revision;
    const place = rememberBrowsePlace();
    const keepPlace = !live && state.view === view && Boolean(state.selected || state.selectedLogId);
    const titles = {
      logs: ["Log", "Saved play notes from the local database"],
      items: ["Items", "Visible items from the grabber catalog"],
      skills: ["Skills", "Saved skills stay visible"],
      crafting: ["Crafting", "Recipes, materials, XP, and plant growth"],
      pokemon: ["Pokémon", "Species saved in the local Pokédex"],
      shunting: ["Shunting", "Shiny hunts you start yourself"],
      moves: ["Move Sets", "Saved moves and edits"],
      abilities: ["Abilities", "Ability names from the Pokédex"],
      drafts: ["Drafts", "Pages the grabber can already name"],
    };
    const [title, meta] = titles[view] || ["Browse", ""];
    els.browseTitle.textContent = title;
    if (!live) els.browseMeta.textContent = meta;
    els.browseBody.classList.toggle("logs-layout", view === "logs");
    els.browseBody.classList.toggle("items-layout", view === "items");
    if (view === "items") {
      state.settings = await GrabberApi.call("get_settings");
      applyItemLayout();
    } else {
      document.getElementById("item-split-handle")?.remove();
      els.browseBody.style.removeProperty("--item-split");
    }
    if (!live) {
      state.detailRequest++;
      state.browseRevision = null;
      els.browseBody.classList.toggle("has-selection", view === "logs" || view === "items" || view === "shunting");
      if (pagedRows && pagedRows.view !== view) pagedRows = null;
      if (!keepPlace) els.browseDetail.innerHTML = `<p class="muted">Select a card to see the saved details.</p>`;
      const cached = view === "logs" ? null : state.browseCaches[view];
      if (cached && cached.revision === revision && Array.isArray(cached.catalog)) {
        state.catalog = cached.catalog;
        state.catalogView = view;
        updateFilters(view, false);
        renderCatalogRows(view);
      } else {
        state.catalog = [];
        state.catalogView = null;
        updateFilters(view, false);
        els.browseGrid.innerHTML = `<p class="muted">Loading ${escapeHtml(title.toLocaleLowerCase())}…</p>`;
      }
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
        respect_hidden: state.logKind === "all",
        hide_locations: state.hideLocations,
        hide_sessions: state.hideSessions,
        event_id: state.pinLogId || "",
      });
      state.pinLogId = "";
      if (request !== state.browseRequest) return;
      state.browseRevision = revision;
      state.logRouteChoices = uniqueSorted(rows.map(logRoute));
      updateFilters(view, live);
      const matched = state.logRoute === "All routes"
        ? rows
        : rows.filter((row) => logRoute(row).toLocaleLowerCase() === state.logRoute.toLocaleLowerCase());
      const ordered = orderLogs(matched);
      state.rows = ordered;
      els.browseMeta.textContent = `${ordered.length} shown · Saved play notes from the local database`;
      openSelectedLog(ordered);
      if (keepPlace) restoreBrowsePlace(place);
      return;
    }
    if (!state.settings) {
      state.settings = await GrabberApi.call("get_settings");
      applySavedBrowseSort();
    }
    const method = {
      items: "list_items",
      skills: "list_skills",
      crafting: "list_crafts",
      pokemon: "list_pokemon",
      shunting: "list_shunts",
      moves: "list_moves",
      abilities: "list_abilities",
      drafts: "list_drafts",
    }[view];
    const catalog = await GrabberApi.call(method, { search: "" });
    if (request !== state.browseRequest) return;
    if (live) {
      const active = els.browseGrid.querySelector(".card.active");
      if (active?.dataset.kind === "pokemon") {
        await openDetail("pokemon", active.dataset.name);
      } else if (active?.dataset.kind === "shunt") {
        await openDetail("shunt", active.dataset.name);
      } else if (active?.dataset.kind === "craft") {
        await openDetail("craft", active.dataset.name);
      } else if (active && ["item", "move", "ability"].includes(active.dataset.kind)) {
        const detail = await GrabberApi.call(`get_${active.dataset.kind}`, { name: active.dataset.name });
        if (request !== state.browseRequest) return;
        const stillSelected = active.matches(".active") && active.isConnected;
        if (stillSelected && detail?.item && document.getElementById("item-locations")) {
          refreshItemPanel(detail);
        } else if (stillSelected && detail?.learners && document.getElementById("move-learners")) {
          document.getElementById("move-learners").innerHTML = moveLearners(detail);
        } else if (stillSelected && detail?.holders && document.getElementById("ability-holders")) {
          document.getElementById("ability-holders").innerHTML = abilityHolders(detail);
        }
      }
      if (request !== state.browseRequest) return;
    }
    state.browseRevision = revision;
    if (state.catalogView === view && JSON.stringify(catalog) === JSON.stringify(state.catalog)) {
      if (!live) {
        await restoreBrowseSelection();
        if (keepPlace) restoreBrowsePlace(place);
      }
      return;
    }
    state.catalog = catalog;
    state.catalogView = view;
    state.browseCaches[view] = { revision, catalog };
    updateFilters(view, live);
    renderCatalogRows(view);
    if (!live) {
      await restoreBrowseSelection();
      if (keepPlace) restoreBrowsePlace(place);
    }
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
    els.browseMeta.textContent = catalogCount(rows, catalog) + shuntRouteTotalText(view, rows);
    if (view === "shunting") {
      const option = document.querySelector('#shunt-sort option[value="route"]');
      if (option) option.textContent = `Total Encounters on this route: ${shuntRouteTotal(rows)}`;
    }
    const active = els.browseGrid.querySelector(".card.active")?.dataset;
    if (view === "drafts" && rows.length) {
      const wanted = active && active.kind === "draft" ? active.name : state.selected;
      const focus = wanted ? rows.findIndex((row) => row.title === wanted && (!active || !active.draftKind || active.draftKind === row.kind)) : -1;
      renderPagedRows(view, JSON.stringify([state.draftKind, state.draftSort, state.tabSearch]), rows, focus, (row) => cardHtml(view, row));
    } else els.browseGrid.innerHTML = rows.length
      ? rows.map((row) => cardHtml(view, row)).join("")
      : `<p class="muted">Nothing visible for this filter.</p>`;
    if (active) {
      const match = Array.from(els.browseGrid.querySelectorAll(".card")).find(({ dataset }) =>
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

  function logRoute(row) {
    const saved = String(row.location || "").trim();
    if (saved) return saved;
    if (row.kind === "location") return String(row.subject || "").trim();
    return "";
  }

  function orderLogs(rows) {
    return state.logSort === "oldest" ? rows.slice().reverse() : rows;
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
      rows.sort((a, b) => itemSortCompare(a, b));
      if (state.itemSortReverse) rows.reverse();
    }
    if (view === "crafting") {
      rows = rows.filter((row) => (
        (state.craftSkill === "All skills" || (row.skill || "") === state.craftSkill)
        && (state.craftKind === "all" || (row.kind || "") === state.craftKind)
        && matchesSearch(row, ["name", "skill", "kind", "growth", "materials", "handle", "unlock_kind"])
      ));
      rows.sort((a, b) => {
        if (state.craftSort === "skill") return compareText(a.skill, b.skill) || compareText(a.name, b.name);
        if (state.craftSort === "level") return (Number.parseInt(a.level, 10) || 0) - (Number.parseInt(b.level, 10) || 0) || compareText(a.name, b.name);
        if (state.craftSort === "xp") return (Number.parseInt(b.xp, 10) || 0) - (Number.parseInt(a.xp, 10) || 0) || compareText(a.name, b.name);
        return compareText(a.name, b.name);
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
    if (view === "shunting") {
      rows = rows.filter((row) => (
        (state.shuntRoute === "All routes" || (row.routes || []).some((route) => route.toLocaleLowerCase() === state.shuntRoute.toLocaleLowerCase()))
        && (!state.shuntActive || row.active)
        && matchesSearch(row, ["species", "dex_number", "types", "category", "routes"])
      ));
      rows.sort((a, b) => {
        if (state.shuntSort === "species") return compareText(a.species, b.species);
        if (state.shuntSort === "lifetime") return (b.lifetime || 0) - (a.lifetime || 0) || compareText(a.species, b.species);
        if (state.shuntSort === "now") return (b.now || 0) - (a.now || 0) || compareText(a.species, b.species);
        if (state.shuntSort === "route" && state.shuntRoute !== "All routes") {
          return (shuntRouteCount(b, state.shuntRoute) - shuntRouteCount(a, state.shuntRoute)) || compareText(a.species, b.species);
        }
        const left = Number.parseInt(String(a.dex_number || "").replace(/\D/g, ""), 10);
        const right = Number.parseInt(String(b.dex_number || "").replace(/\D/g, ""), 10);
        return ((Number.isFinite(left) ? left : 9999) - (Number.isFinite(right) ? right : 9999)) || compareText(a.species, b.species);
      });
    }
    if (view === "pokemon") {
      const selectedTypes = [state.pokemonType1, state.pokemonType2].filter((type) => type !== "All types");
      rows = rows.filter((row) => (
        (state.pokemonRoute === "All routes" || [...(row.routes || []), ...(row.availability_places || [])].some((route) => route.toLocaleLowerCase() === state.pokemonRoute.toLocaleLowerCase()))
        && selectedTypes.every((type) => pokemonTypes(row).includes(type))
        && (state.pokemonLoot === "All Pokémon" || (state.pokemonLoot === "Stolen items" && row.has_stolen))
        && (!state.pokemonReview || row.needs_review)
        && (!state.pokemonWiki || row.wiki_status === "differs" || row.wiki_status === "missing")
        && matchesSearch(row, ["species", "dex_number", "types", "category", "description", "routes", "availability_places", "availability_search", "notes_search", "wiki_status", "review_text"])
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
      if (state.pokemonSortReverse) rows.reverse();
    }
    if (view === "moves") {
      rows = rows.filter((row) => (
        (state.moveType === "All types" || (row.type || "") === state.moveType)
        && (state.moveCategory === "All categories" || (row.category || "") === state.moveCategory)
        && (!state.moveReview || row.needs_review)
        && (!state.moveWiki || row.wiki_status === "differs" || row.wiki_status === "missing")
        && matchesSearch(row, ["name", "identifier", "type", "category", "description", "wiki_page", "wiki_status", "review_text"])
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
      if (state.moveSortReverse) rows.reverse();
    }
    if (view === "abilities") {
      rows = rows.filter((row) => (
        (!state.abilityEncounters || row.boosts_encounters)
        && matchesSearch(row, ["name", "description", "effect"])
      ));
      rows.sort((a, b) => {
        if (state.abilitySort === "pokemon") return ((b.pokemon_count || 0) - (a.pokemon_count || 0)) || compareText(a.name, b.name);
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

  function optionList(values, selected, overrides = {}) {
    const labels = {
      all: "All",
      newest: "Newest first",
      oldest: "Oldest first",
      item: "Item",
      category: "Category",
      value: "Value",
      buy: "Buy",
      stores: "Stores",
      harvests: "Harvests",
      average: "Average XP",
      thumbnail: "Thumbnail",
      description: "Description",
      review: "Needs review",
      wiki: "Wiki page",
      wiki_status: "Wiki status",
      skill: "Skill",
      unlocks: "Unlocks",
      name: "Name",
      level: "Level",
      xp: "XP",
      dex: "No.",
      species: "Pokémon",
      encounters: "Encounters",
      lifetime: "Lifetime",
      now: "Now",
      routes: "Routes found",
      pokemon: "Most Pokémon",
      type: "Type",
      power: "Power",
      accuracy: "Accuracy",
      pp: "PP",
      priority: "Priority",
      title: "Page",
      kind: "Kind",
    };
    return values.map((value) => {
      const label = overrides[value] || labels[value] || value;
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
      const routes = ["All routes", ...uniqueSorted([...(state.logRouteChoices || []), state.logRoute === "All routes" ? "" : state.logRoute])];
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
          <span>Route</span>
          <select id="log-route">${optionList(routes, state.logRoute)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="log-sort">${optionList(["newest", "oldest"], state.logSort)}</select>
        </label>
        ${searchField()}
        ${checkField("log-hide-locations", "Hide locations", state.hideLocations)}
        ${checkField("log-hide-sessions", "Hide sessions", state.hideSessions)}
        ${compactLookup() ? "" : `<button type="button" data-run="clean_up_battles">Clean up battles</button>
        <button type="button" data-check-log-errors="1">Check for Errors</button>
        <button type="button" data-open-note="1">Add note</button>`}
      `;
      return;
    }
    if (view === "items") {
      const categories = ["All categories", "New", ...uniqueSorted((state.catalog || []).flatMap((row) => String(row.category || "").split(",").map((part) => part.trim())))];
      if ((state.catalog || []).some((row) => !String(row.category || "").trim())) categories.push("(No category)");
      state.itemCategory = categories.find((value) => value.toLocaleLowerCase() === String(state.itemCategory).toLocaleLowerCase()) || state.itemCategory;
      const categoryLabels = Object.fromEntries(categories.map((value) => [value, value.startsWith("(") ? value : categoryLabel(value)]));
      target.innerHTML = `
        <label class="filter-field">
          <span>Category</span>
          <select id="item-category">${optionList(categories, state.itemCategory, categoryLabels)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="item-sort">${optionList(compactLookup() ? ["item", "category", "value", "buy", "stores", "harvests", "average", "thumbnail", "description"] : ["item", "category", "value", "buy", "stores", "harvests", "average", "thumbnail", "description", "review", "wiki", "wiki_status"], state.itemSort)}</select>
        </label>
        ${checkField("item-sort-reverse", "Reverse sort", state.itemSortReverse)}
        ${searchField()}
        ${compactLookup() ? "" : `${checkField("item-missing", "Missing thumbnail or description", state.itemMissing)}
        ${checkField("item-review", "Needs review", state.itemReview)}
        ${checkField("item-wiki", "Wiki differs", state.itemWiki)}`}
        <button type="button" data-clear-filters>Clear filters</button>
        ${compactLookup() ? "" : `<button type="button" data-scan="item">${state.status && state.status.item_scan ? "Stop item scan" : "Item scan"}</button>
`}${canEditRecords() ? `<button type="button" data-add-seller-dialog="1">Add seller</button>` : ""}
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
        ${compactLookup() ? "" : `<button type="button" data-scan="skill">${state.status && state.status.skill_scan ? "Stop skill scan" : "Skill scan"}</button>`}
      `;
      return;
    }
    if (view === "crafting") {
      const skills = ["All skills", ...uniqueSorted((state.catalog || []).map((row) => row.skill))];
      target.innerHTML = `
        <label class="filter-field">
          <span>Skill</span>
          <select id="craft-skill">${optionList(skills, state.craftSkill)}</select>
        </label>
        <label class="filter-field">
          <span>Show</span>
          <select id="craft-kind">
            <option value="all"${state.craftKind === "all" ? " selected" : ""}>Recipes and plants</option>
            <option value="recipe"${state.craftKind === "recipe" ? " selected" : ""}>Recipes</option>
            <option value="plant"${state.craftKind === "plant" ? " selected" : ""}>Plants</option>
          </select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="craft-sort">
            <option value="name"${state.craftSort === "name" ? " selected" : ""}>Name</option>
            <option value="skill"${state.craftSort === "skill" ? " selected" : ""}>Skill</option>
            <option value="level"${state.craftSort === "level" ? " selected" : ""}>Level</option>
            <option value="xp"${state.craftSort === "xp" ? " selected" : ""}>XP</option>
          </select>
        </label>
        ${searchField()}
        <button type="button" data-clear-filters>Clear filters</button>
      `;
      return;
    }
    if (view === "shunting") {
      const routes = ["All routes", ...uniqueSorted((state.catalog || []).flatMap((row) => row.routes || []))];
      target.innerHTML = `
        <label class="filter-field">
          <span>Route</span>
          <select id="shunt-route">${optionList(routes, state.shuntRoute)}</select>
        </label>
        <label class="filter-field">
          <span>Sort</span>
          <select id="shunt-sort">${shuntSortOptions()}</select>
        </label>
        ${searchField()}
        ${checkField("shunt-active", "Active shunts", state.shuntActive)}
        <button type="button" data-clear-filters>Clear filters</button>
        <label class="filter-field">
          <span>Add target</span>
          <input id="shunt-target" type="text" placeholder="Pokémon name">
        </label>
        <button type="button" data-start-shunt-named="1">Start the shunt</button>
      `;
      return;
    }
    if (view === "pokemon") {
      const routes = ["All routes", ...uniqueSorted((state.catalog || []).flatMap((row) => [...(row.routes || []), ...(row.availability_places || [])]))];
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
          <select id="pokemon-sort">${optionList(compactLookup() ? ["dex", "species", "type", "encounters", "routes"] : ["dex", "species", "type", "encounters", "routes", "review", "wiki"], state.pokemonSort)}</select>
        </label>
        ${searchField()}
        ${checkField("pokemon-sort-reverse", "Reverse sort", state.pokemonSortReverse)}
        ${compactLookup() ? "" : `${checkField("pokemon-review", "Needs review", state.pokemonReview)}
        ${checkField("pokemon-wiki", "Wiki differs", state.pokemonWiki)}`}
        <button type="button" data-clear-filters>Clear filters</button>
        ${compactLookup() ? "" : `<button type="button" data-check-all-pokemon="1" title="Check every Pokémon for errors and against the cached wiki pages">Check all</button>
        <button type="button" data-scan="pokedex">${state.status && state.status.pokedex_scan ? "Stop Pokédex scan" : "Pokédex scan"}</button>`}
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
          <select id="move-sort">${optionList(compactLookup() ? ["name", "type", "category", "power", "accuracy", "pp", "priority"] : ["name", "type", "category", "power", "accuracy", "pp", "priority", "review", "wiki"], state.moveSort, { name: "Move" })}</select>
        </label>
        ${searchField()}
        ${checkField("move-sort-reverse", "Reverse sort", state.moveSortReverse)}
        ${compactLookup() ? "" : `${checkField("move-review", "Needs review", state.moveReview)}
        ${checkField("move-wiki", "Wiki differs", state.moveWiki)}
        <button type="button" data-check-all-moves="1">Check all</button>`}
      `;
      return;
    }
    if (view === "abilities") {
      target.innerHTML = `
        <label class="filter-field">
          <span>Sort</span>
          <select id="ability-sort">${optionList(["name", "pokemon"], state.abilitySort)}</select>
        </label>
        ${searchField()}
        ${checkField("ability-encounters", "Boost encounters", state.abilityEncounters)}
        <button type="button" data-clear-filters>Clear filters</button>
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
    const links = detail.pokemon_links || {};
    const names = Object.keys(links).sort((a, b) => b.length - a.length).map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$$&"));
    const pattern = names.length ? new RegExp(`(?<![\\p{L}\\d])(${names.join("|")})(?![\\p{L}\\d])`, "u") : null;
    const lineHtml = (line) => {
      const found = pattern && !String(line).startsWith("Found at ") ? String(line).match(pattern) : null;
      if (!found) return escapeHtml(line);
      return escapeHtml(line.slice(0, found.index)) + recordLink("pokemon", links[found[1]], found[1]) + escapeHtml(line.slice(found.index + found[1].length));
    };
    return (detail.locations || []).map((line) => `<div class="list-row"><span>${lineHtml(line)}</span></div>`).join("")
      || `<p class="muted">${(detail.harvests || []).length && detail.harvests.every((row) => row.crafted)
        ? "Crafted. The place it was made is not listed as a found location."
        : "No harvest location logged yet."}</p>`;
  }

  const ITEM_COLUMNS = [
    ["item", "Item", 160],
    ["category", "Category", 140],
    ["value", "Value", 72],
    ["buy", "Buy", 80],
    ["stores", "Stores", 360],
    ["harvests", "Harvests", 70],
    ["average", "Average XP", 80],
    ["thumbnail", "Thumbnail", 80],
    ["description", "Description", 90],
    ["review", "Review", 90],
    ["wiki", "Wiki page", 140],
    ["wiki_status", "Wiki status", 90],
  ];

  function itemColumnWidth(key, fallback) {
    const saved = Number((state.itemColumns || {})[key]);
    return Number.isFinite(saved) && saved >= 36 ? saved : fallback;
  }

  function itemFieldHeight(key, fallback) {
    const saved = Number((state.itemFields || {})[key]);
    return Number.isFinite(saved) && saved >= 48 ? saved : fallback;
  }

  function itemSortCompare(a, b) {
    if (state.itemSort === "category") return compareText(a.category, b.category) || compareText(a.item, b.item);
    // Numbers start with the highest.
    if (state.itemSort === "value") return ((b.sell_value ?? -1) - (a.sell_value ?? -1)) || compareText(a.item, b.item);
    if (state.itemSort === "buy") return itemBuySort(b) - itemBuySort(a) || compareText(a.item, b.item);
    if (state.itemSort === "stores") return Number(!a.stores) - Number(!b.stores) || compareText(a.stores, b.stores) || compareText(a.item, b.item);
    if (state.itemSort === "harvests") return ((b.harvest_count || 0) - (a.harvest_count || 0)) || compareText(a.item, b.item);
    if (state.itemSort === "average") {
      const average = (row) => (row.average_xp === "" || row.average_xp == null || !Number.isFinite(Number(row.average_xp)) ? -1 : Number(row.average_xp));
      return (average(b) - average(a)) || compareText(a.item, b.item);
    }
    if (state.itemSort === "description") return Number(a.has_description) - Number(b.has_description) || compareText(a.item, b.item);
    if (state.itemSort === "thumbnail") return Number(a.has_thumbnail) - Number(b.has_thumbnail) || compareText(a.item, b.item);
    if (state.itemSort === "review") return Number(b.needs_review) - Number(a.needs_review) || compareText(a.item, b.item);
    if (state.itemSort === "wiki") return compareText(a.wiki_page, b.wiki_page) || compareText(a.item, b.item);
    if (state.itemSort === "wiki_status") return compareText(a.wiki_status, b.wiki_status) || compareText(a.item, b.item);
    return compareText(a.item, b.item);
  }

  function itemBuySort(row) {
    const buy = row.buy_cost;
    if (typeof buy === "number") return buy;
    if (String(buy) === "varies") return 10 ** 9;
    if (String(buy || "").match(/^\d+$/)) return Number(buy);
    return -1;
  }

  function itemCell(row, key) {
    if (key === "item") return escapeHtml(row.item);
    if (key === "category") return escapeHtml(row.category || "");
    if (key === "value") return row.sell_value == null ? "" : escapeHtml(yen(row.sell_value));
    if (key === "buy") return escapeHtml(yen(row.buy_cost || ""));
    if (key === "stores") return escapeHtml(yenStores(row.stores || ""));
    if (key === "harvests") return escapeHtml(row.harvest_count || 0);
    if (key === "average") return escapeHtml(row.average_xp === "" || row.average_xp == null ? "" : row.average_xp);
    if (key === "thumbnail") return row.has_thumbnail ? "yes" : "no";
    if (key === "description") return row.has_description ? "yes" : "no";
    if (key === "review") return row.needs_review ? "yes" : "no";
    if (key === "wiki") return escapeHtml(row.wiki_page || "");
    if (key === "wiki_status") return escapeHtml(row.wiki_status || "unchecked");
    return "";
  }

  function itemTableHtml(rows) {
    if (!rows.length) return `<p class="muted">Nothing visible for this filter.</p>`;
    const columns = lookupItemColumns();
    const head = columns.map(([key, label, width]) => {
      const mark = state.itemSort === key ? (state.itemSortReverse ? " ▼" : " ▲") : "";
      return `<th data-item-sort="${key}" style="width:${itemColumnWidth(key, width)}px;min-width:${itemColumnWidth(key, width)}px">${escapeHtml(label + mark)}<span class="col-resize" data-item-col="${key}"></span></th>`;
    }).join("");
    const body = rows.map((row) => `<tr class="card${state.selected === row.item ? " active" : ""}" data-kind="item" data-name="${escapeHtml(row.item)}">${
      columns.map(([key]) => `<td>${itemCell(row, key)}</td>`).join("")
    }</tr>`).join("");
    return `<table class="item-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
  }

  function itemStatsLine(detail) {
    const average = detail.average_xp === "" || detail.average_xp == null ? "n/a" : detail.average_xp;
    const hourly = typeof detail.average_xp_hour === "number" ? detail.average_xp_hour.toLocaleString() : (detail.average_xp_hour || "n/a");
    return `${plural(detail.harvest_count, "harvest")}  ·  total XP ${detail.total_xp || 0}  ·  average XP ${average}  ·  skill ${detail.skill || "Scan"}  ·  Average XP/hr: ${hourly}`;
  }

  function catalogReviewLine(detail) {
    const flags = detail.review_flags || [];
    const wikiStatus = detail.wiki_status || "unchecked";
    const wikiDiff = detail.wiki_diff || [];
    const parts = [flags.length ? "Needs review: " + flags.join("; ") : "Review looks clear."];
    if (wikiStatus === "unchecked") parts.push("Wiki text has not been checked yet. Use Wiki → Update wiki pages.");
    else if (wikiStatus === "matches") parts.push("Wiki page matches the grabber.");
    else if (wikiStatus === "custom") parts.push("Wiki page is a custom article and will be left unchanged.");
    else if (wikiDiff.length) parts.push("Wiki: " + wikiDiff.join("; ").replace(/; differs in/, ". Differs in"));
    else parts.push("Wiki status: " + wikiStatus + ".");
    return parts.join(" ");
  }

  function itemReviewLine(detail) {
    const flags = detail.review_flags || [];
    const wikiStatus = detail.wiki_status || "unchecked";
    const wikiDiff = detail.wiki_diff || [];
    const parts = [flags.length ? "Needs review: " + flags.join("; ") : "Review looks clear."];
    if (wikiStatus === "unchecked") parts.push("Wiki text has not been checked yet. Use Wiki → Update wiki pages.");
    else if (wikiStatus === "matches") parts.push("Wiki page matches the grabber.");
    else if (wikiStatus === "custom") parts.push("Wiki page is a custom article and will be left unchanged.");
    else if (wikiDiff.length) parts.push("Wiki: " + wikiDiff.join("; ").replace(/; differs in/, ". Differs in"));
    else parts.push("Wiki status: " + wikiStatus + ".");
    return parts.join(" ");
  }

  function itemHistoryRows(detail) {
    // One row per harvest, joined to its log row. Log rows with no harvest stay listed.
    const logs = new Map((detail.log_entries || []).map((row) => [String(row.event_id), row]));
    const rows = [];
    const used = new Set();
    (detail.harvests || []).forEach((harvest) => {
      const id = String(harvest.event_id);
      used.add(id);
      rows.push({ ...(logs.get(id) || {}), ...harvest, id });
    });
    logs.forEach((log, id) => {
      if (!used.has(id)) rows.push({ ...log, id });
    });
    return rows.sort((a, b) => Number(a.id) - Number(b.id));
  }

  function itemHistoryLabel(detail) {
    return `Harvests and log entries (${itemHistoryRows(detail).length})`;
  }

  function itemLogTable(detail) {
    const history = itemHistoryRows(detail);
    const rows = history.map((row) => `
      <tbody data-item-log="${escapeHtml(row.id)}" class="${String(state.itemSelectedLogId) === row.id ? "active" : ""}"><tr>
        <td>${escapeHtml(row.status === "user" ? "User" : row.status || "")}</td>
        <td>${escapeHtml(row.kind || row.skill || "")}</td>
        <td>${escapeHtml(row.xp ?? "")}</td>
        <td>${escapeHtml(row.quantity ?? "")}</td>
        <td>${escapeHtml(row.crafted ? "Crafted" : row.location || "")}</td>
      </tr><tr class="summary-row"><td colspan="5">${escapeHtml([shortWhen(row.harvested_at || row.created_at), summaryText(row.summary)].filter(Boolean).join(" · "))}</td></tr></tbody>`);
    const hint = compactLookup()
      ? "Select a log entry to see it here, or use Show in log."
      : history.length
      ? "Select a log entry, then edit it or show it on the Log tab."
      : `No log row recorded this item. It was saved from an item scan.${canEditRecords() ? " Change the item name and click Save if the scan cut off the name." : ""}`;
    const table = rows.length
      ? resizeBox("history", 220, `<table class="detail-table"><thead><tr><th>Status</th><th>Kind</th><th>XP</th><th>Qty</th><th>Location</th></tr></thead>${rows.join("")}</table>`)
      : "";
    return `${table}<p class="muted">${escapeHtml(hint)}</p>`;
  }

  function itemHistorySection(detail) {
    return `<details class="fold" id="item-history-fold"${state.itemHistoryOpen ? " open" : ""}>
      <summary id="item-history-count">${escapeHtml(itemHistoryLabel(detail))}</summary>
      <div id="item-history">${itemLogTable(detail)}</div>
    </details>`;
  }

  function emptySection(label, text, extra = "") {
    return `<div class="empty-section"><span><strong>${escapeHtml(label)}:</strong> ${escapeHtml(text)}</span>${extra}</div>`;
  }

  function itemShopRows(detail) {
    return (detail.shops || []).map((shop) => !canEditRecords()
      ? `<div class="list-row"><span>${escapeHtml(shop.store || "")}${shop.cost != null ? " · " + yen(shop.cost) : ""}</span></div>`
      : `<div class="action-row"><span>${escapeHtml(shop.store || "")}${shop.cost != null ? " · " + yen(shop.cost) : ""}</span><button type="button" data-remove-seller="${escapeHtml(shop.store || "")}">Remove</button></div>`).join("");
  }

  function itemPictureInner(detail) {
    return detail.thumbnail_url ? `<img src="${escapeHtml(detail.thumbnail_url)}" alt=""><span class="picture-badge">✎</span>` : `<span class="muted">Add picture</span>`;
  }

  function itemShopSection(detail, shops) {
    const add = !canEditRecords() ? "" : `<button type="button" data-add-seller-dialog="${escapeHtml(detail.item)}">Add seller</button>`;
    if (!shops) return emptySection("Sold at", "No sellers saved.", add ? `<span class="action-row">${add}</span>` : "");
    return `<h3>Sold at</h3>${resizeBox("shops", 110, shops)}${add ? `<div class="action-row">${add}</div>` : ""}`;
  }

  function itemUnlockSection(detail) {
    if (!String(detail.unlocked_by || "").trim()) return emptySection("Unlocked by", "No skill unlock saved yet.");
    return `<h3>Unlocked by</h3>${resizeBox("skills", 64, `<p class="pre-wrap">${String(detail.unlocked_by).split("\n").map((line) => {
      const [skill, ...rest] = line.split(" — ");
      return recordLink("skill", skill, skill) + (rest.length ? escapeHtml(` — ${rest.join(" — ")}`) : "");
    }).join("\n")}</p>`)}`;
  }

  function readItemForm() {
    const value = (id) => (document.getElementById(id) || {}).value || "";
    return {
      name: value("item-name"),
      category: value("item-category-edit"),
      sell_value: bareMoney(value("item-value")),
      media_license: value("item-license"),
      description: value("item-description"),
    };
  }

  function itemFormChanges() {
    if (!state.itemFormStart || !document.getElementById("item-name")) return { renamed: false, edited: false };
    const { name, ...fields } = readItemForm();
    const start = state.itemFormStart;
    return {
      renamed: name.split(/\s+/).filter(Boolean).join(" ") !== start.name,
      edited: Object.keys(fields).some((key) => fields[key] !== start[key]),
    };
  }

  async function checkedCall(method, payload, fallback) {
    const result = await GrabberApi.call(method, payload);
    if (!result || result.ok === false) throw new Error((result && (result.message || result.error)) || fallback);
    return result;
  }

  async function saveItemForm(item) {
    const { name: typed, ...fields } = readItemForm();
    const name = typed.split(/\s+/).filter(Boolean).join(" ");
    if (!name) throw new Error("Enter the item name.");
    if (name === item) {
      await runAction("save_item", { item, ...fields });
      return;
    }
    if (fields.sell_value && !/^\d+$/.test(fields.sell_value)) throw new Error("Value needs to be a whole number.");
    if (state.itemSaving) return;
    state.itemSaving = true;
    try {
      const { edited } = itemFormChanges();
      const target = name.toLocaleLowerCase() === item.toLocaleLowerCase() ? {} : await GrabberApi.call("get_item", { name });
      if (target && target.item && !window.confirm(`${target.item} already exists. Merge ${item} into it? ${target.item} keeps its own details and only fills in blank ones.`)) return;
      // Save edits before renaming so a merge keeps the usual merge rules.
      if (edited) await checkedCall("save_item", { item, ...fields }, "Could not save that item");
      if (edited && state.itemFormStart) state.itemFormStart = { ...fields, name: item };
      const renamed = await runAction("rename_saved_item", { item, name });
      const shownName = (document.querySelector("[data-save-item]") || { dataset: {} }).dataset.saveItem;
      if (renamed && renamed.item && shownName === item && state.view === "items") await openDetail("item", renamed.item);
    } finally {
      state.itemSaving = false;
    }
  }

  function resizeBox(key, fallback, inner) {
    return `<div class="resize-box" data-item-field="${key}" style="height:${itemFieldHeight(key, fallback)}px">${inner}</div><div class="resize-bar" data-item-resize="${key}"></div>`;
  }

  function applyItemLayout() {
    const layout = (state.settings && state.settings.item_layout) || {};
    if (!state.itemLayoutReady) {
      state.itemCategory = layout.category || state.itemCategory;
      state.itemSort = layout.sort || state.itemSort;
      state.itemSortReverse = Boolean(layout.reverse);
      state.itemColumns = layout.columns || {};
      state.itemFields = layout.fields || {};
      state.itemSplit = Number(layout.split) || 0;
      state.itemLayoutReady = true;
    }
    if (state.itemSplit) {
      const available = els.browseBody.getBoundingClientRect().width;
      const maxSplit = Math.max(240, available - 288);
      els.browseBody.style.setProperty("--item-split", `${Math.min(state.itemSplit, maxSplit)}px`);
    }
    if (!document.getElementById("item-split-handle") && els.browseBody.classList.contains("items-layout")) {
      const handle = document.createElement("div");
      handle.id = "item-split-handle";
      handle.className = "item-split-handle";
      els.browseBody.insertBefore(handle, els.browseDetail);
    }
  }

  function saveItemLayout(extra) {
    const payload = {
      category: state.itemCategory,
      sort: state.itemSort,
      reverse: state.itemSortReverse,
      split: state.itemSplit,
      columns: state.itemColumns,
      fields: state.itemFields,
      ...(extra || {}),
    };
    GrabberApi.call("save_item_layout", payload).then((result) => {
      if (state.settings) state.settings.item_layout = { ...(state.settings.item_layout || {}), ...payload };
      if (result && result.ok === false) setText("footer-status", result.message || "Could not save the Items layout");
    }).catch((error) => showError(error.message));
  }

  async function copyShareEmail() {
    const email = (state.settings && state.settings.share_email) || "BarronDevWorks@gmail.com";
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(email);
      else throw new Error("clipboard");
    } catch (_error) {
      const box = document.createElement("textarea");
      box.value = email;
      document.body.appendChild(box);
      box.select();
      document.execCommand("copy");
      box.remove();
    }
    setText("footer-status", `Copied ${email}.`);
  }

  function showShareReady(result) {
    showModal(`
      <h2>Send confirmed logs</h2>
      <p>${escapeHtml(result.message || "The confirmed logs zip is ready.")}</p>
      <div class="action-row">
        <button type="button" data-copy-email="1">Copy email</button>
        <button type="button" data-close-modal="1">OK</button>
      </div>
    `);
  }

  const WIKI_KINDS = {
    item: { preview: "preview_item_wiki", key: "item", review: "item-review" },
    pokemon: { preview: "preview_pokemon_wiki", key: "species", review: "pokemon-review" },
    move: { preview: "preview_move_wiki", key: "move", review: "move-review" },
  };

  function showWikiPreview(result, title, options = {}) {
    const { kind, note, unsaved } = options;
    const publish = kind && canEditRecords()
      ? `<button class="primary" type="button" data-publish-${kind}="${escapeHtml(title)}"${unsaved ? " disabled" : ""}>Publish to wiki</button>`
      : "";
    showModal(`
      <h2>Wiki preview: ${escapeHtml(result.title || title)}</h2>
      ${kind ? `<p class="log-error-status" data-wiki-status="1" role="status">${escapeHtml(note || "")}</p>` : ""}
      <div class="compare-grid">
        <section><h3>Grabber draft</h3><pre>${escapeHtml(result.proposed || "")}</pre></section>
        <section><h3>Current wiki text</h3><pre>${escapeHtml(result.current || "")}</pre></section>
      </div>
      <div class="action-row">${publish}<button type="button" data-close-modal="1">Close</button></div>
    `);
  }

  async function openWikiReview(kind, name, title) {
    const config = WIKI_KINDS[kind];
    const editor = canEditRecords();
    const changes = kind === "item" ? itemFormChanges() : {};
    const unsaved = Boolean(changes.renamed || changes.edited);
    const marker = String(Date.now() + Math.random());
    const stillOpen = () => !document.getElementById("modal").hidden && Boolean(document.querySelector(`[data-wiki-wait="${marker}"]`));
    showModal(`<h2>Wiki: ${escapeHtml(title)}</h2><p class="muted" data-wiki-wait="${marker}">Checking the wiki...</p><div class="action-row"><button type="button" data-close-modal="1">Close</button></div>`);
    const preview = () => checkedCall(config.preview, { [config.key]: name }, "Could not preview that page");
    const notes = [];
    let checked = false;
    try {
      let page = title;
      if (kind === "move") page = (await preview()).title || title;
      if (kind !== "pokemon" || editor) {
        try {
          const result = kind === "item"
            ? await checkedCall("check_item_wiki", { item: name }, "Could not check the wiki")
            : await checkedCall("check_catalog_wiki", { title: page }, "Could not check the wiki");
          checked = true;
          setText("footer-status", result.message || "Checked the wiki.");
        } catch (error) {
          notes.push(`Could not refresh from the wiki (${error.message}). Showing saved text.`);
        }
      }
      if (!stillOpen() && (!checked || unsaved)) return;
      const [result, detail] = await Promise.all([preview(), GrabberApi.call(`get_${kind}`, { name })]);
      if (detail && Object.keys(detail).length) {
        const line = catalogReviewLine(detail);
        const host = els.browseDetail.querySelector(`#${config.review}`);
        const button = els.browseDetail.querySelector("[data-wiki-review]");
        if (host && button && button.dataset.wikiReview === name) host.textContent = line;
        if (checked || kind !== "pokemon") notes.push(line);
      }
      if (unsaved) notes.push("This item has unsaved changes. Save them before publishing.");
      if (stillOpen()) showWikiPreview(result, name, { kind, note: notes.join(" "), unsaved });
    } catch (error) {
      if (stillOpen()) showModal(`<h2>Wiki: ${escapeHtml(title)}</h2><p>${escapeHtml(error.message)}</p><div class="action-row"><button type="button" data-close-modal="1">Close</button></div>`);
    }
    if (!checked) return;
    // Don't let a background refresh discard unsaved item edits.
    const pending = kind === "item" ? itemFormChanges() : {};
    if (pending.renamed || pending.edited) return;
    refresh().catch((error) => showError(error.message));
  }

  async function publishOnePage(button, method, payload, fallback) {
    const status = button.closest("#modal-card") ? document.querySelector("[data-wiki-status]") : null;
    const say = (message) => {
      setText("footer-status", message);
      if (status) status.textContent = message;
    };
    const label = payload.item || payload.name;
    if (status) button.disabled = true;
    say(`Checking ${label} before publish...`);
    try {
      let result = await checkedCall(method, payload, fallback);
      if (result.needs_confirm) {
        if (!window.confirm(result.message)) {
          if (status) status.textContent = "Publish cancelled.";
          return;
        }
        say(`Publishing ${label}...`);
        result = await checkedCall(method, { ...payload, confirm: true }, fallback);
      }
      const message = result.message || "Published.";
      if (status && status.isConnected) hideModal();
      setText("footer-status", message);
      await refresh();
      setText("footer-status", message);
    } catch (error) {
      say(error.message);
    } finally {
      if (status) button.disabled = false;
    }
  }

  function showLogErrors(issues, message = "", keptTypes = null) {
    const rows = issues || [];
    state.logErrors = rows;
    const types = [
      ["spelling", "Spelling"],
      ["double_name", "Double name"],
      ["nonsense", "Nonsense"],
      ["missing_item", "Missing item"],
      ["wrong_item", "Wrong item"],
      ["duplicate_loot", "Duplicate loot"],
      ["large_drop", "Large drop"],
    ];
    showModal(`
      <h2>Check for Errors</h2>
      <p>Choose a mistake type, then auto-fix, delete, reject, or leave the selected rows unchanged.</p>
      <div class="log-error-types">
        ${types.map(([kind, label]) => `<label class="filter-check"><input type="checkbox" data-log-error-type="${kind}"${!keptTypes || keptTypes.has(kind) ? " checked" : ""}> ${label}</label>`).join("")}
      </div>
      <div class="action-row">
        <button type="button" data-log-error-all="1">Select shown</button>
        <button type="button" data-log-error-action="fix">Auto-fix</button>
        <button type="button" data-log-error-action="delete">Delete</button>
        <button type="button" data-log-error-action="reject">Reject</button>
        <button type="button" data-log-error-action="ignore">Do nothing</button>
      </div>
      <p class="log-error-status" data-log-error-status="1" role="status"${message ? "" : " hidden"}>${escapeHtml(message)}</p>
      <div class="log-error-list">
        ${rows.length ? rows.map((issue) => `
          <label class="log-error-row" data-log-error-kind="${escapeHtml(issue.kind)}">
            <input type="checkbox" data-log-error-id="${escapeHtml(issue.id)}">
            <span>
              <strong>${escapeHtml(issue.label)}</strong> · row ${escapeHtml(String(issue.event_id))} · ${escapeHtml(issue.status || "")}
              <br>${escapeHtml(issue.detail || "")}
              ${issue.suggestion ? `<br><span class="muted">Suggested: ${escapeHtml(issue.suggestion)}</span>` : ""}
              ${issue.kind === "large_drop" ? `<br><span class="muted">Leave it unchanged if the amount is right. Otherwise choose Reject or Delete.</span>` : issue.can_edit ? `<br><span class="muted">The right amount isn't known. Edit the entry, or choose Delete or Reject.</span> <button type="button" data-log-edit="${escapeHtml(String(issue.event_id))}">Edit entry</button>`
                : issue.can_fix === false ? `<br><span class="muted">No automatic fix. Choose Delete or Reject.</span>` : ""}
              <br><span class="muted">${escapeHtml(issue.summary || "")}</span>
            </span>
          </label>
        `).join("") : `<p>No errors found.</p>`}
      </div>
      <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>
    `);
    visibleLogErrorRows();
  }

  function enabledLogErrorTypes() {
    return new Set([...document.querySelectorAll("[data-log-error-type]:checked")].map((node) => node.dataset.logErrorType));
  }

  function visibleLogErrorRows() {
    const enabled = enabledLogErrorTypes();
    document.querySelectorAll("[data-log-error-kind]").forEach((row) => {
      row.hidden = !enabled.has(row.dataset.logErrorKind);
    });
    syncLogErrorButtons();
  }

  function selectedLogErrorIds() {
    return [...document.querySelectorAll("[data-log-error-id]:checked")]
      .filter((node) => !node.closest("[data-log-error-kind]") || !node.closest("[data-log-error-kind]").hidden)
      .map((node) => node.dataset.logErrorId)
      .filter(Boolean);
  }

  function syncLogErrorButtons() {
    const chosen = new Set(selectedLogErrorIds());
    if (chosen.size && state.footerHold === "Select at least one suspected mistake.") {
      holdFooter("");
      renderFooterStatus(true);
    }
    const fixable = chosen.size
      ? state.logErrors.filter((issue) => chosen.has(String(issue.id)) && issue.can_fix !== false).length
      : state.logErrors.filter((issue) => issue.can_fix !== false).length;
    const anyShown = Boolean(document.querySelector("[data-log-error-kind]:not([hidden])"));
    document.querySelectorAll("[data-log-error-action], [data-log-error-all]").forEach((button) => {
      const noFix = button.dataset.logErrorAction === "fix" && !fixable;
      button.disabled = state.logErrorBusy || !anyShown || noFix;
      if (button.dataset.logErrorAction === "fix") button.title = noFix ? "No automatic fix for these rows." : "";
    });
    document.querySelectorAll("[data-log-error-id], [data-log-error-type], .log-error-list [data-log-edit]").forEach((box) => {
      box.disabled = state.logErrorBusy;
    });
  }

  function logErrorsOpen() {
    const modal = document.getElementById("modal");
    return Boolean(modal && !modal.hidden && modal.querySelector(".log-error-list"));
  }

  async function checkLogErrors() {
    if (state.logErrorBusy) return;
    const view = state.view;
    state.logErrorBusy = true;
    holdFooter("Checking log entries...");
    try {
      const result = await GrabberApi.call("check_log_errors");
      if (!result || result.ok === false) throw new Error((result && result.message) || "Could not check the log");
      const message = result.message || "Log check finished.";
      const modal = document.getElementById("modal");
      if (state.view === view && (!modal || modal.hidden)) {
        showLogErrors(result.issues || [], message);
        holdFooter(message);
      } else {
        holdFooter((result.issues || []).length ? `${message} Open Check for Errors on the Log tab to see them.` : message);
      }
    } catch (error) {
      holdFooter(error.message || "Could not check the log");
    } finally {
      state.logErrorBusy = false;
      syncLogErrorButtons();
    }
  }

  async function applyLogErrors(action) {
    if (state.logErrorBusy) return;
    const ids = selectedLogErrorIds();
    if (!ids.length) {
      holdFooter("Select at least one suspected mistake.");
      return;
    }
    const types = enabledLogErrorTypes();
    if (action === "ignore") {
      const skipped = new Set(ids);
      showLogErrors(state.logErrors.filter((issue) => !skipped.has(String(issue.id))), "Left those rows unchanged.", types);
      holdFooter("Left those rows unchanged.");
      return;
    }
    state.logErrorBusy = true;
    syncLogErrorButtons();
    holdFooter({ delete: "Deleting selected rows...", reject: "Rejecting selected rows...", fix: "Fixing selected rows..." }[action]);
    let changed = false;
    try {
      const result = await GrabberApi.call("apply_log_error_choice", { action, ids });
      if (!result || result.ok === false) throw new Error((result && result.message) || "Could not update those rows");
      changed = Boolean(result.fixed || result.deleted || result.rejected);
      let remaining;
      if (Array.isArray(result.remaining)) {
        const touched = new Set((result.changed_ids || []).map(String));
        remaining = state.logErrors
          .filter((issue) => !touched.has(String(issue.event_id)))
          .concat(result.remaining)
          .sort((left, right) => right.event_id - left.event_id);
      } else {
        holdFooter(`${result.message || "Log updated."} Updating the list...`);
        const checked = await GrabberApi.call("check_log_errors");
        remaining = (checked && checked.issues) || [];
      }
      const message = result.message || "Log updated.";
      if (logErrorsOpen()) {
        showLogErrors(remaining, message, types);
        if (!changed) {
          const keep = new Set(ids);
          document.querySelectorAll("[data-log-error-id]").forEach((box) => { box.checked = keep.has(box.dataset.logErrorId); });
        }
      } else {
        state.logErrors = remaining;
      }
      holdFooter(message);
    } catch (error) {
      holdFooter(error.message || "Could not update those rows");
    } finally {
      state.logErrorBusy = false;
      syncLogErrorButtons();
    }
    if (changed) refresh().catch((error) => showError(error.message));
  }

  function showPokemonMoveFixes(result) {
    const issues = result.issues || [];
    showModal(`
      <h2>Check for Errors</h2>
      <p>${issues.length ? "Accept a suggestion, decline it, or type the correct move." : escapeHtml(result.message || "No errors found.")}</p>
      ${issues.map((issue) => `
        <div class="form-grid" data-pokemon-issue="${escapeHtml(issue.word)}">
          <p>Scanned move: ${escapeHtml(issue.word)}</p>
          <p class="muted">${(issue.suggestions || []).length ? "Suggestions: " + escapeHtml((issue.suggestions || []).join(", ")) : "No close match. Type the correct move."}</p>
          <label>Correct move<input value="${escapeHtml(issue.suggestion || issue.word || "")}"></label>
          <div class="action-row">
            <button type="button" data-accept-pokemon-fix="${escapeHtml(result.species)}">Accept</button>
            <button type="button" data-decline-pokemon-fix="${escapeHtml(result.species)}">Decline</button>
          </div>
        </div>
      `).join("")}
      <div class="action-row">
        <button type="button" data-show-declined="${escapeHtml(result.species)}">Show Declined</button>
        <button type="button" data-close-modal="1">Close</button>
      </div>
    `);
  }

  function showDeclinedMoves(result) {
    const words = result.words || [];
    showModal(`
      <h2>Show Declined</h2>
      <p>${words.length ? `Declined move spellings for ${escapeHtml(result.species)}. Undo puts that word back into Check for Errors.` : `No declined moves for ${escapeHtml(result.species)}.`}</p>
      ${words.map((word) => `<div class="action-row"><span>${escapeHtml(word)}</span><button type="button" data-undo-declined="${escapeHtml(result.species)}" data-word="${escapeHtml(word)}">Undo</button></div>`).join("")}
      <div class="action-row">
        <button type="button" data-back-to-errors="${escapeHtml(result.species)}">Back</button>
        <button type="button" data-close-modal="1">Close</button>
      </div>
    `);
  }

  function showCheckAllResults(title, results, labelKey, note = "") {
    showModal(`
      <h2>${escapeHtml(title)}</h2>
      ${note ? `<p id="check-all-note">${escapeHtml(note)}</p>` : ""}
      ${(results || []).length ? (results || []).map((row) => `
        <p><strong>${escapeHtml(row[labelKey] || row.species || row.name || "")}</strong> ${escapeHtml((row.flags || []).join("; ") || ((row.issues || []).map((issue) => issue.word).join(", ")))}</p>
      `).join("") : `<p>No errors found.</p>`}
      <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>
    `);
  }

  function openUnlockEditor(item) {
    const detail = state.skillDetail;
    const row = ((detail && detail.unlocks) || []).find((entry) => entry.item === item);
    if (!detail || !row) return;
    showFormModal(`
      <h2>Edit unlock</h2>
      <div data-unlock="${escapeHtml(row.item)}">
      <div class="form-grid">
        <label>Unlock<input class="unlock-item" value="${escapeHtml(row.item)}"></label>
        <label>Level<input class="unlock-level" value="${escapeHtml(row.level ?? "")}"></label>
        <label>Kind<input class="unlock-kind" value="${escapeHtml(row.kind || "")}"></label>
        <label>Description<textarea class="unlock-description">${escapeHtml(row.description || "")}</textarea></label>
      </div>
      <div class="action-row">
        <button class="primary" type="button" data-save-unlock="${escapeHtml(detail.skill)}" data-old-item="${escapeHtml(row.item)}">Save unlock</button>
        <button type="button" data-delete-unlock="${escapeHtml(detail.skill)}" data-item="${escapeHtml(row.item)}">Delete unlock</button>
        <button type="button" data-close-modal="1">Cancel</button>
      </div>
      </div>
    `);
  }

  function showItemMoveFixes(result) {
    const issues = result.issues || [];
    showModal(`
      <h2>Check for Errors</h2>
      <p>Accept a suggestion, decline it, or type the correct move.</p>
      ${issues.map((issue) => `
        <div class="form-grid" data-move-issue="${escapeHtml(issue.word)}">
          <p>Scanned move: ${escapeHtml(issue.word)}</p>
          <p class="muted">${(issue.suggestions || []).length ? "Suggestions: " + escapeHtml((issue.suggestions || []).join(", ")) : "No close match. Type the correct move."}</p>
          <label>Correct move<input value="${escapeHtml(issue.suggestion || issue.word || "")}"></label>
          <div class="action-row">
            <button type="button" data-accept-move-fix="${escapeHtml(result.item)}">Accept</button>
            <button type="button" data-decline-move-fix="${escapeHtml(result.item)}">Decline</button>
          </div>
        </div>
      `).join("")}
      <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>
    `);
  }

  function openSellerDialog(itemName) {
    showFormModal(`
      <h2>Add seller</h2>
      <div class="form-grid">
        <label>Item<input id="seller-item" value="${escapeHtml(itemName || "")}"></label>
        <label>Seller<input id="seller-name"></label>
        <label>Buy cost<input id="seller-cost" placeholder="¥"></label>
        <label class="filter-check"><input id="seller-service" type="checkbox"> Not an inventory item</label>
      </div>
      <p class="muted">Use this for an NPC seller that has no shop window.</p>
      <div class="action-row">
        <button class="primary" type="button" data-save-seller="1">Save</button>
        <button type="button" data-close-modal="1">Cancel</button>
      </div>
    `);
  }

  function moveLearners(detail) {
    const rows = (detail.learners || []).map(({ species, method }) => ({ cells: [linkCell("pokemon", species, species), method] }));
    return `<h3>Pokémon that can learn this move (${rows.length})</h3>` +
      (rows.length ? detailTable(["Pokémon", "How to learn"], rows)
        : `<p class="muted">No matching Pokémon in the visible Pokédex.</p>`);
  }

  function abilityHolders(detail) {
    const rows = (detail.holders || []).map(({ species, method, dex_number }) => ({
      cells: [{ html: (dex_number ? `#${escapeHtml(dex_number)} ` : "") + recordLink("pokemon", species, species) }, method || "Ability"],
    }));
    return `<h3>Pokémon with this ability (${rows.length})</h3>` +
      (rows.length ? detailTable(["Pokémon", "Slot"], rows)
        : `<p class="muted">No matching Pokémon in the visible Pokédex.</p>`);
  }

  async function openDetail(kind, name, id) {
    const request = ++state.detailRequest;
    const view = state.view;
    if (kind === "log") {
      const row = (state.rows || []).find((item) => String(item.id) === String(id))
        || (state.status.recent_logs || []).find((item) => String(item.id) === String(id));
      if (!row) return;
      setLogSelection([row.id], row.id);
      if (state.view !== "logs") {
        openLoggedEvent(row.id).catch((error) => showError(error.message));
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
      craft: "get_craft",
      pokemon: "get_pokemon",
      shunt: "get_shunt",
      move: "get_move",
      ability: "get_ability",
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
    if (kind === "pokemon" && (!state.pokemonDetail || state.pokemonDetail.species !== name)) {
      paintPokemonChoice(name);
    }
    const detail = await GrabberApi.call(getters[kind], { name });
    if (request !== state.detailRequest || view !== state.view) return;
    if (!detail || !Object.keys(detail).length) {
      state.shownRecord = null;
      els.browseDetail.innerHTML = `<p class="muted">That record is hidden or missing.</p>`;
      return;
    }
    state.shownRecord = {
      view, kind,
      name: kind === "craft" ? detail.id : kind === "move" ? (detail.identifier || detail.name) : kind === "ability" ? name : (detail.species || detail.item || detail.skill),
      label: kind === "shunt" ? `${detail.species} shunt` : kind === "craft" ? `${detail.name} recipe` : (detail.species || detail.item || detail.skill || detail.name),
    };
    if (kind === "craft" && detail.kind === "plant") state.shownRecord.label = detail.name;
    if (kind === "item") {
      state.itemDetail = detail;
      state.selected = detail.item;
      const historyRows = itemHistoryRows(detail);
      if (!historyRows.some((row) => row.id === String(state.itemSelectedLogId))) {
        state.itemSelectedLogId = (detail.log_entries || []).length === 1 ? detail.log_entries[0].event_id : null;
      }
      state.itemFormStart = null;
      const shops = itemShopRows(detail);
      const licenseChoices = detail.media_license_choices && detail.media_license_choices.length
        ? detail.media_license_choices
        : ["Screenshot", "Fair use", "Copyright", "CC0", "CC-BY-SA", "Wikimedia"];
      const license = detail.media_license || "Screenshot";
      const licenseOptions = licenseChoices.map((label) => {
        const selected = String(label) === String(license) ? " selected" : "";
        return `<option value="${escapeHtml(label)}"${selected}>${escapeHtml(label)}</option>`;
      }).join("");
      const editor = canEditRecords();
      if (!editor) {
        els.browseDetail.innerHTML = `
        ${detail.thumbnail_url ? `<img src="${escapeHtml(detail.thumbnail_url)}" alt="">` : ""}
        <h2>${escapeHtml(detail.item)}</h2>
        <p id="item-stats">${escapeHtml(itemStatsLine(detail))}</p>
        <div class="action-row">
          <button type="button" data-item-show-log="${escapeHtml(detail.item)}">Show in log</button>
          ${compactLookup() ? "" : `<button type="button" data-item-edit-entry="1">Edit entry</button>
          ${wikiButton("item", detail.item)}
          <button type="button" data-check-item-errors="${escapeHtml(detail.item)}">Check for Errors</button>`}
        </div>
        <dl class="dex-grid">
          ${dexField("Category", categoryLabel(detail.category))}
          ${dexField("Value", detail.sell_value == null ? "" : yen(detail.sell_value))}
        </dl>
        <h3>Description</h3>
        <p class="body">${escapeHtml(detail.description || "No description saved.")}</p>
        ${compactLookup() ? "" : `<p id="item-review">${escapeHtml(itemReviewLine(detail))}</p>`}
        <div id="item-shops">${itemShopSection(detail, shops)}</div>
        <h3>Locations found</h3>
        ${resizeBox("locations", 90, `<div id="item-locations">${itemLocations(detail)}</div>`)}
        <div id="item-unlocks">${itemUnlockSection(detail)}</div>
        ${itemHistorySection(detail)}
      `;
        return;
      }
      els.browseDetail.innerHTML = `
        <button class="picture-btn" type="button" data-picture-menu="${escapeHtml(detail.item)}" aria-haspopup="menu" aria-label="Picture options" title="Picture options">
          ${itemPictureInner(detail)}
        </button>
        <input id="item-picture" type="file" accept="image/*" data-item="${escapeHtml(detail.item)}" hidden>
        <h2>${escapeHtml(detail.item)}</h2>
        <p id="item-stats">${escapeHtml(itemStatsLine(detail))}</p>
        <div class="action-row">
          <button type="button" data-item-show-log="${escapeHtml(detail.item)}">Show in log</button>
          <button type="button" data-item-edit-entry="1">Edit entry</button>
          ${wikiButton("item", detail.item)}
          <button type="button" data-check-item-errors="${escapeHtml(detail.item)}">Check for Errors</button>
        </div>
        <div class="form-grid">
          <label>Item name<input id="item-name" value="${escapeHtml(detail.item)}"></label>
          <label>Category<input id="item-category-edit" value="${escapeHtml(detail.category || "")}"></label>
          <label>Value<input id="item-value" value="${escapeHtml(detail.sell_value == null ? "" : yen(detail.sell_value))}"></label>
          <label>Media license<select id="item-license">${licenseOptions}</select></label>
        </div>
        <p class="muted" id="item-wiki-hint">Wiki page: ${escapeHtml(detail.wiki_page || detail.item)}. ${escapeHtml(detail.wiki_hint || "")}</p>
        <h3>Description</h3>
        ${resizeBox("description", 96, `<textarea id="item-description">${escapeHtml(detail.description || "")}</textarea>`)}
        <p id="item-review">${escapeHtml(itemReviewLine(detail))}</p>
        <div class="action-row">
          <button class="primary" type="button" data-save-item="${escapeHtml(detail.item)}">Save</button>
          <button type="button" data-delete-item="${escapeHtml(detail.item)}">Delete</button>
        </div>
        <div id="item-shops">${itemShopSection(detail, shops)}</div>
        <h3>Locations found</h3>
        ${resizeBox("locations", 90, `<div id="item-locations">${itemLocations(detail)}</div>`)}
        <div id="item-unlocks">${itemUnlockSection(detail)}</div>
        ${itemHistorySection(detail)}
      `;
      state.itemFormStart = readItemForm();
      return;
    }
    if (kind === "craft") {
      state.craftDetail = detail;
      state.selected = detail.id;
      renderCraftDetail(detail);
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
    if (kind === "shunt") {
      state.shuntDetail = detail;
      state.selected = detail.species;
      renderShuntDetail(detail);
      return;
    }
    if (kind === "ability") {
      state.selected = name;
      els.browseDetail.innerHTML = `
        <h2>${escapeHtml(detail.name)}</h2>
        <div class="meta">${pill((detail.pokemon_count || 0) + " Pokémon")}${pill("Generation 7")}</div>
        <p>${escapeHtml(detail.description || "No Generation 7 description was found for this ability.")}</p>
        ${detail.effect ? `<p>${escapeHtml(detail.effect)}</p>` : ""}
        <div id="ability-holders">${abilityHolders(detail)}</div>
      `;
      return;
    }
    state.selected = detail.identifier || detail.name;
    const contact = detail.contact === true ? "Yes" : detail.contact === false ? "No" : "—";
    const pack = (detail.pack_diff || []).length ? ` Saved values differ: ${(detail.pack_diff || []).join(", ")}.` : "";
    if (compactLookup()) {
      els.browseDetail.innerHTML = `
      <h2>${escapeHtml(detail.name)}</h2>
      <div class="meta">${pill(detail.type || "Unknown")}${pill(detail.category || "Move")}</div>
      <p>Power ${escapeHtml(detail.power ?? "—")} · Accuracy ${escapeHtml(detail.accuracy ?? "—")} · PP ${escapeHtml(detail.pp ?? "—")} · Priority ${escapeHtml(detail.priority ?? "—")} · Contact ${escapeHtml(contact)} · Target ${escapeHtml(detail.target || "—")}</p>
      <p class="body">${escapeHtml(detail.description || "No description saved.")}</p>
      <div id="move-learners">${moveLearners(detail)}</div>
    `;
      return;
    }
    els.browseDetail.innerHTML = `
      <h2>${escapeHtml(detail.name)}</h2>
      <div class="meta">${pill(detail.type || "Unknown")}${pill(detail.category || "Move")}</div>
      <p>Power ${escapeHtml(detail.power ?? "—")} · Accuracy ${escapeHtml(detail.accuracy ?? "—")} · PP ${escapeHtml(detail.pp ?? "—")} · Priority ${escapeHtml(detail.priority ?? "—")} · Contact ${escapeHtml(contact)} · Target ${escapeHtml(detail.target || "—")}</p>
      <p class="muted">Wiki: ${escapeHtml(detail.wiki_page || detail.name)} (${escapeHtml(detail.wiki_status || "unchecked")}).${escapeHtml(pack)}</p>
      <p id="move-review">${escapeHtml(catalogReviewLine(detail))}</p>
      <p class="body">${escapeHtml(detail.description || "No description saved.")}</p>
      ${canEditRecords() ? `<div class="action-row">
        <button type="button" data-edit-move="${escapeHtml(detail.identifier || detail.name)}">Edit move</button>
        ${wikiButton("move", detail.identifier || detail.name, detail.wiki_page || detail.name)}
        <button type="button" data-check-move-errors="${escapeHtml(detail.identifier || detail.name)}">Check for Errors</button>
        <button type="button" data-delete-move="${escapeHtml(detail.identifier || detail.name)}">Delete</button>
      </div>` : ""}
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
      showError("Choose a draft first.");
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

  function maybeShowLootNotice(status) {
    if (!status || !status.live || !status.loot_notice || state.lootNoticeShown) return;
    if (document.getElementById("modal") && !document.getElementById("modal").hidden) return;
    state.lootNoticeShown = true;
    showModal(`
      <h2>Loot popup duration</h2>
      <p>Set the in-game loot popup fade time before you start watching play.</p>
      <p>Open Settings in the game, choose Gameplay, and set Loot popup duration to about 1.7 seconds. A time from 1.5 to 2 seconds lets the grabber read the loot and keeps it from being saved with the next action. The game default is 9.2 seconds.</p>
      <div class="action-row"><button class="primary" type="button" data-dismiss-loot="1">OK</button></div>
    `);
  }

  function maybeShowWikiSetupNotice(status) {
    if (!status || !status.live || !status.wiki_setup_notice || state.wikiSetupNoticeShown) return;
    if (status.loot_notice) return;
    if (document.getElementById("modal") && !document.getElementById("modal").hidden) return;
    state.wikiSetupNoticeShown = true;
    showModal(`
      <h2>Wiki catalogs</h2>
      <p>First time users should do this to get full functionality:</p>
      <p>Dashboard &gt; Wiki &gt; Update wiki pages &amp; Import from Wiki</p>
      <div class="action-row"><button class="primary" type="button" data-dismiss-wiki-setup="1">OK</button></div>
    `);
  }

  function renderTourNotice(status) {
    const notice = document.getElementById("tour-notice");
    if (!notice) return;
    const show = Boolean(status && status.tour_notice) && !state.tourNoticeDismissed;
    notice.hidden = !show;
  }

  async function dismissTourNotice() {
    state.tourNoticeDismissed = true;
    renderTourNotice(state.status);
    if (state.status) state.status.tour_notice = false;
    await GrabberApi.call("dismiss_tour_notice");
  }

  async function startTour() {
    if (!window.GrabberTour) return;
    if (state.status && state.status.tour_notice && !state.tourNoticeDismissed) {
      dismissTourNotice().catch(() => {});
    }
    await GrabberTour.start({
      playerMode: () => Boolean(state.status && state.status.player_mode),
      prepare: async (step) => {
        if (step.view && state.view !== step.view) await showView(step.view);
        else if (step.view && step.view !== "dashboard") await loadBrowse(step.view, true);
        if (step.setup) {
          if (state.view !== "dashboard") await showView("dashboard");
          state.setupGroup = step.setup;
          state.setupItem = step.setupItem || null;
          await loadSetup();
        }
      },
    });
  }

  async function refresh() {
    const status = await GrabberApi.call("get_status");
    renderStatus(status);
    maybeShowLootNotice(status);
    maybeShowWikiSetupNotice(status);
    if (state.view === "dashboard") {
      await loadSetup();
      applyCompactChrome();
      return;
    }
    if (state.view !== "dashboard") {
      await loadBrowse(state.view);
    }
  }

  function setupAction(group, id, settings) {
    if (!settings) return "";
    const live = Boolean(settings.live);
    if (!live && !(group === "wiki" && (id === "import" || id === "login" || id === "send" || id === "logout")) && !(group === "view" && (id === "mode" || id === "player" || id === "compact"))) {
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
        ${actionButton("set_picture_retention", "Do not save", { key: "none" })}
        ${actionButton("set_picture_retention", "1 hour", { key: "1h" })}
        ${actionButton("set_picture_retention", "1 day", { key: "1d" })}
        ${actionButton("set_picture_retention", "3 days", { key: "3d" })}
      </div>`;
    }
    if (group === "view" && id === "preserve") return actionButton("set_preserve_photos", settings.preserve_editor_photos ? "Stop preserving editor photos" : "Preserve editor photos", { enabled: !settings.preserve_editor_photos });
    if (group === "view" && id === "compact") {
      const on = Boolean(settings.compact_wheel || state.previewCompactWheel);
      return `<button type="button" data-compact-wheel="${on ? "0" : "1"}">${on ? "Turn Compact Wheel off" : "Turn Compact Wheel on"}</button>`;
    }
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
        <label class="filter-check"><input type="checkbox" data-wiki-kind="abilities" checked> Abilities</label>
        <button type="button" data-import-wiki="1"${live ? "" : " disabled"}>Import from Wiki</button>
      </div>`;
    }
    if (group === "wiki" && id === "publish") return settings.player_mode ? `<p class="muted">Publish is available in Editor mode.</p>` : actionButton("publish_preview", "Publish wiki changes");
    if (group === "wiki" && id === "send") {
      return settings.player_mode ? `<p class="muted">Send confirmed logs is available in Editor mode.</p>` : `<div class="setup-actions"><label>Name on the email<input id="share-name"></label>${live ? actionButton("send_confirmed", "Send confirmed logs") : `<button type="button" disabled>Send confirmed logs</button>`}<button type="button" data-copy-email="1">Copy email</button></div>`;
    }
    if (group === "wiki" && id === "login") {
      return `<div class="setup-actions">
        <label>Bot username<input id="wiki-user" value="${escapeHtml(settings.wiki_username || "")}"></label>
        <label>Bot password<input id="wiki-pass" type="password"></label>
        <button type="button" data-wiki-login="1"${live ? "" : " disabled"}>Sign in</button>
        <button type="button" data-open-bot-passwords="1">Open bot passwords</button>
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
    if (state.importing && ["import_wiki", "download_wiki_pages", "publish_preview", "publish_selected"].includes(method)) throw new Error("The wiki import is still running. Wait for it to finish.");
    const busy = ACTION_BUSY[method];
    if (method === "import_wiki") state.importing = true;
    if (busy) {
      state.busy = true;
      setText("footer-status", busy);
    }
    clearActionError();
    try {
      const result = await GrabberApi.call(method, payload || {});
      if (result && result.ok === false) throw new Error(result.message || result.error || "Action failed");
      if (result && result.message) setText("footer-status", result.message);
      if (method === "publish_preview" && result && result.plan) {
        showPublishModal(result);
        return result;
      }
      if (method === "send_confirmed" && result && result.ok !== false) {
        showShareReady(result);
      }
      if (method === "check_updates" && result && result.update) {
        showModal(`<h2>Update available</h2><p>${escapeHtml(result.update.notes || result.message)}</p><div class="action-row"><button type="button" data-run="open_update" data-payload="${escapeHtml(JSON.stringify({ url: result.update.installer || result.update.page }))}">Download</button><button type="button" data-close-modal="1">Later</button></div>`);
      }
      if (["save_item", "rename_saved_item", "delete_saved_item"].includes(method)) state.itemFormStart = null;
      const clearFields = method === "save_skill" ? ["skill-name", "skill-category-edit", "skill-info"]
        : method === "add_unlock" ? ["new-unlock-item", "new-unlock-level", "new-unlock-kind", "new-unlock-description"] : [];
      if (clearFields.length && document.getElementById("skill-name")) {
        const start = JSON.parse(state.skillFormStart);
        Array.from(els.browseDetail.querySelectorAll("input, textarea, select")).forEach((node, index) => {
          if (clearFields.includes(node.id)) start[index] = node.value;
          if (method === "add_unlock" && clearFields.includes(node.id)) { node.value = ""; start[index] = ""; }
        });
        state.skillFormStart = JSON.stringify(start);
        if (method === "save_skill") state.skillReload = true;
      }
      if (method === "delete_saved_skill") { state.skillEditing = false; discardPanelEdits(); }
      if (method === "rename_saved_item" && result && result.item) state.selected = result.item;
      if (method === "save_skill" && result && result.skill) state.selected = result.skill;
      if (method === "set_app_mode") {
        hideModal();
        state.settings = await GrabberApi.call("get_settings");
      }
      if (method === "set_compact_wheel") {
        state.settings = await GrabberApi.call("get_settings");
        state.compactExpanded = false;
        const live = Boolean(state.status && state.status.live);
        if (!live) await setPreviewCompactWheel(Boolean(payload && payload.enabled));
      }
      if (method === "import_wiki" && state.view !== "dashboard" && (panelEdits() || state.browseRevision === null)) {
        // Someone kept working during the import; do not reset their form or interrupt a load.
        renderStatus(await GrabberApi.call("get_status"));
        if (state.browseRevision !== null) await loadBrowse(state.view, true);
      } else {
        await refresh();
      }
      state.skillReload = false;
      if (method === "set_app_mode" && state.status && state.status.player_mode && state.view === "drafts") {
        await showView("dashboard");
      }
      if (result && result.message) setText("footer-status", result.message);
      return result;
    } finally {
      if (method === "import_wiki") state.importing = false;
      state.busy = Boolean(state.importing);
    }
  }

  async function confirmDelete(method, payload) {
    try {
      const preview = await checkedCall("delete_preview", payload, "Could not check what this deletes");
      if (window.confirm(preview.message)) await runAction(method, payload);
    } catch (error) {
      showError(error.message);
    }
  }

  function showModal(html) {
    const modal = document.getElementById("modal");
    document.getElementById("modal-card").innerHTML = html;
    state.modalFormStart = null;
    modal.hidden = false;
  }

  async function showModeModal() {
    if (!state.settings) state.settings = await GrabberApi.call("get_settings");
    const live = Boolean((state.status && state.status.live) || (state.settings && state.settings.live));
    const player = Boolean(state.status && state.status.player_mode);
    const wiki = (state.settings && state.settings.player_view) === "wiki";
    const disabled = live ? "" : " disabled";
    const choice = (label, note, payload, current) => `
      <button type="button" class="${current ? "primary" : ""}" data-run="set_app_mode" data-payload="${escapeHtml(JSON.stringify(payload))}"${disabled}>
        <strong>${escapeHtml(label)}</strong>
        <span class="muted">${escapeHtml(note)}</span>
      </button>`;
    showModal(`
      <h2>Player and Editor mode</h2>
      <p>The choice is remembered. Switch here without opening View on the Dashboard.</p>
      ${live ? "" : `<p class="muted">Preview can browse. Actions run in the grabber window.</p>`}
      <div class="mode-choice">
        ${choice("Editor Mode", "Confirm, Reject, Drafts, and Publish wiki changes.", { mode: "editor" }, !player)}
        ${choice("Journal Mode", "Player mode. Shows only items and Pokémon you have encountered.", { mode: "player", player_view: "journal" }, player && !wiki)}
        ${choice("Wiki Mode", "Player mode. Can show starter, pack, and wiki data you have never seen.", { mode: "player", player_view: "wiki" }, player && wiki)}
      </div>
      <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>
    `);
  }

  function hideModal() {
    state.modalFormStart = null;
    document.getElementById("modal").hidden = true;
  }

  async function reopenPokemonDetail(species) {
    hideModal();
    if (species) await openDetail("pokemon", species);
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
      (plan[key] || []).forEach((name) => {
        if (state.publish && state.publish.hold && isPublishSpoiler(key, name)) return;
        pages.push([key, name]);
      });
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
      <p class="muted">Check a category to include its pages, or open Show pages to pick individual pages. Hold back spoilers starts checked, so unseen imported or starter pages stay out of this list until you turn Hold back spoilers off.</p>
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
                const names = (publish.plan[key] || []).filter((name) => !(hold && isPublishSpoiler(key, name)));
                if (!names.length) return "";
                return `<p class="muted">${escapeHtml(PUBLISH_HEADINGS[key] || key)} (${names.length})</p>` + names.map((name) => {
                  const checked = publish.chosen.has(publishPageId(key, name));
                  return `<label class="filter-check"><input type="checkbox" data-publish-page="${escapeHtml(key)}" value="${escapeHtml(name)}"${checked ? " checked" : ""}> ${escapeHtml(name)}</label>`;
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
        <button type="button" data-publish-view="1">View checked pages</button>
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
      overrides: {},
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

  function checkedPublishPages() {
    const pages = [];
    PUBLISH_CATEGORIES.forEach(([, keys]) => {
      categoryPages(keys).forEach(([key, name]) => {
        if (state.publish && state.publish.chosen.has(publishPageId(key, name))) pages.push([key, name]);
      });
    });
    return pages;
  }

  async function showPublishPreview(index) {
    const pages = checkedPublishPages();
    if (!pages.length) {
      showError("Check at least one page to view.");
      return;
    }
    const current = Math.max(0, Math.min(index || 0, pages.length - 1));
    const [key, title] = pages[current];
    state.publish.previewIndex = current;
    state.publish.previewPage = { key, title, proposed: "", current: "", merge: [] };
    showModal(`
      <h2>About to publish</h2>
      <p class="muted">${escapeHtml(title)} · ${current + 1} of ${pages.length}</p>
      <div class="publish-preview">
        <div class="publish-preview-list">
          ${pages.map(([pageKey, name], pageIndex) => `
            <button type="button" class="publish-preview-page${pageIndex === current ? " active" : ""}" data-publish-preview-index="${pageIndex}">${escapeHtml(name)}</button>
          `).join("")}
        </div>
        <div class="compare-grid">
          <section>
            <h3>About to publish</h3>
            <textarea id="publish-preview-edit" class="publish-preview-edit">Loading page…</textarea>
          </section>
          <section>
            <h3>Current wiki text</h3>
            <pre id="publish-preview-current">Loading page…</pre>
          </section>
        </div>
      </div>
      <div id="publish-merge"></div>
      <div class="action-row">
        <button type="button" data-publish-use-grabber="1">Use grabber text</button>
        <button type="button" data-publish-use-wiki="1">Use wiki text</button>
        ${key === "creates" || key === "updates" ? `<button type="button" data-publish-merge="1">Merge sections</button>` : ""}
        <button type="button" data-publish-preview-step="-1"${current === 0 ? " disabled" : ""}>Previous</button>
        <button type="button" data-publish-preview-step="1"${current === pages.length - 1 ? " disabled" : ""}>Next</button>
        <button type="button" data-publish-back="1">Back to publish list</button>
        <button type="button" data-close-modal="1">Cancel</button>
      </div>
    `);
    const preview = await GrabberApi.call("preview_publish_page", { key, title });
    if (!state.publish || state.publish.previewIndex !== current) return;
    if (preview && preview.ok === false) throw new Error(preview.message || preview.error || "Could not load that page");
    const override = (state.publish.overrides || {})[publishPageId(key, title)];
    state.publish.previewPage = {
      key,
      title,
      proposed: (preview && preview.proposed) || "",
      current: (preview && preview.current) || "",
      merge: (preview && preview.merge) || [],
    };
    const edit = document.getElementById("publish-preview-edit");
    if (edit) edit.value = override || state.publish.previewPage.proposed || "No publish text to show.";
    setText("publish-preview-current", state.publish.previewPage.current || "No current wiki text to show.");
  }

  function savePublishPreviewText() {
    const page = state.publish && state.publish.previewPage;
    const edit = document.getElementById("publish-preview-edit");
    if (!page || !edit) return;
    state.publish.overrides = state.publish.overrides || {};
    const id = publishPageId(page.key, page.title);
    if (edit.value && edit.value !== page.proposed) state.publish.overrides[id] = edit.value;
    else delete state.publish.overrides[id];
  }

  function renderPublishMerge() {
    const page = state.publish && state.publish.previewPage;
    const box = document.getElementById("publish-merge");
    if (!page || !box) return;
    if (!(page.merge || []).length) {
      box.innerHTML = `<p class="muted">This page has no item sections to merge. Edit the publish text, or use the wiki text as it is.</p>`;
      return;
    }
    box.innerHTML = `
      <h3>Keep or remove</h3>
      ${page.merge.map((row) => {
        const preferWiki = Boolean(row.wiki) && !row.grabber;
        return `
        <div class="publish-merge-row">
          <strong>${escapeHtml(row.label)}</strong>
          <label class="filter-check"><input type="radio" name="merge-${escapeHtml(row.id)}" value="grabber"${preferWiki ? "" : " checked"}${row.grabber ? "" : " disabled"}> Grabber</label>
          <label class="filter-check"><input type="radio" name="merge-${escapeHtml(row.id)}" value="wiki"${preferWiki ? " checked" : ""}${row.wiki ? "" : " disabled"}> Wiki</label>
          <label class="filter-check"><input type="radio" name="merge-${escapeHtml(row.id)}" value="omit"> Remove</label>
          <p class="muted">Wiki: ${escapeHtml(row.wiki || "none")}</p>
          <p class="muted">Grabber: ${escapeHtml(row.grabber || "none")}</p>
        </div>
      `;
      }).join("")}
      <div class="action-row"><button type="button" data-publish-apply-merge="1">Apply merge</button></div>
    `;
  }

  async function openNoteForm() {
    const meta = await GrabberApi.call("note_form_meta");
    const auto = new Set(meta.auto_on || []);
    showFormModal(`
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
      showFormModal(`
        <h2>Edit location</h2>
        <p>${escapeHtml(summaryText(row.summary))}</p>
        <div class="form-grid"><label>Location<input id="edit-place" list="place-list" value="${escapeHtml(row.place || "")}"><datalist id="place-list">${(row.locations || []).map((place) => `<option value="${escapeHtml(place)}"></option>`).join("")}</datalist></label></div>
        <div class="action-row"><button class="primary" type="button" data-save-event="${row.id}">Save</button><button type="button" data-close-modal="1">Cancel</button></div>
      `);
      return;
    }
    const fields = row.fields || {};
    const drops = fields.drops || (fields.item ? [{ quantity: fields.quantity, item: fields.item, verb: fields.verb }] : []);
    showFormModal(`
      <h2>Edit event</h2>
      <div class="form-grid">
        <label>Wiki page<input id="edit-subject" value="${escapeHtml(row.subject || "")}"></label>
        <label>Summary<textarea id="edit-summary">${escapeHtml(row.summary || "")}</textarea></label>
        ${typeof row.note_detail === "string" ? `<label>Detail<textarea id="edit-detail">${escapeHtml(row.note_detail)}</textarea></label>` : ""}
        ${typeof row.tracker_location === "string" ? `<label>Location<input id="edit-tracker-place" list="place-list" value="${escapeHtml(row.tracker_location)}" placeholder="Leave blank for no location"><datalist id="place-list">${(row.locations || []).map((place) => `<option value="${escapeHtml(place)}"></option>`).join("")}</datalist></label>` : ""}
        <p class="log-error-status" id="edit-event-error" role="alert" hidden></p>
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
    showFormModal(`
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
    showFormModal(`
      <h2>Edit move: ${escapeHtml(record.name || name)}</h2>
      <div class="form-grid">
        ${fields.map((key) => `<label>${escapeHtml(key)}<input data-move="${key}" value="${escapeHtml(record[key] ?? "")}"></label>`).join("")}
        <label>Description<textarea data-move="description">${escapeHtml(record.description || "")}</textarea></label>
      </div>
      <div class="action-row">
        <button class="primary" type="button" data-save-move-full="${escapeHtml(record.identifier || name)}">Save</button>
        ${record.pack_values ? `<button type="button" data-restore-move="${escapeHtml(record.identifier || name)}">Use imported values</button>` : ""}
        <button type="button" data-close-modal="1">Cancel</button>
      </div>
    `);
  }

  const LEAVES_PANEL = "[data-view], [data-kind], [data-link-kind], #browse-back, [data-open-unlock-item], [data-open-craft-item], [data-open-craft-skill], [data-open-craft], [data-open-log], [data-item-show-log], [data-done-skill], [data-start-tour], #mode-pill";
  // Selecting the same card again would also redraw its form.
  function blocksLeaving(event, selector) {
    const node = event.target.closest && event.target.closest(selector);
    if (!node || node.disabled || !panelEdits()) return false;
    if (leavePanel()) return false;
    event.preventDefault();
    event.stopImmediatePropagation();
    return true;
  }
  document.body.addEventListener("click", (event) => { blocksLeaving(event, LEAVES_PANEL); }, true);
  document.body.addEventListener("contextmenu", (event) => {
    const card = event.target.closest && event.target.closest("[data-kind]");
    if (card && sameAsShown(card)) return;
    blocksLeaving(event, "[data-kind]");
  }, true);

  function sameAsShown(card) {
    return Boolean(state.shownRecord && card.dataset.name === String(state.shownRecord.name) && card.dataset.kind === state.shownRecord.kind);
  }

  // One Tab stop per card list; arrow keys move between cards and Enter or Space opens one.
  const cardLists = [els.browseGrid, els.railLogs].filter(Boolean);
  const cardKey = (card) => `${card.dataset.kind}:${card.dataset.id || card.dataset.name}`;
  function setCardStop(list, card) {
    list.querySelectorAll('[tabindex="0"]').forEach((node) => { if (node !== card) node.tabIndex = -1; });
    if (card) card.tabIndex = 0;
  }
  cardLists.forEach((list) => {
    new MutationObserver(() => {
      const cards = Array.from(list.querySelectorAll("[data-kind]"));
      if (!cards.length) { list._focusKey = ""; return; }
      const kept = list._focusKey ? cards.find((card) => cardKey(card) === list._focusKey) : null;
      if (kept) {
        setCardStop(list, kept);
        if (document.activeElement === document.body) kept.focus({ preventScroll: true });
      } else if (!list.querySelector('[tabindex="0"]')) setCardStop(list, list.querySelector(".active[data-kind]") || cards[0]);
    }).observe(list, { childList: true });
    list.addEventListener("focusin", (event) => {
      if (!event.target.matches("[data-kind]")) return;
      list._focusKey = event.target.matches(":focus-visible") ? cardKey(event.target) : "";
      setCardStop(list, event.target);
    });
    list.addEventListener("focusout", (event) => {
      if (event.relatedTarget && !list.contains(event.relatedTarget)) list._focusKey = "";
    });
  });
  document.body.addEventListener("mousedown", () => cardLists.forEach((list) => { list._focusKey = ""; }), true);

  function handleCardKey(event) {
    const card = event.target;
    if (!card.matches || !card.matches("[data-kind][tabindex]") || event.altKey || event.ctrlKey || event.metaKey) return false;
    const list = cardLists.find((node) => node.contains(card));
    if (!list) return false;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      list._focusKey = cardKey(card);
      card.click();
      return true;
    }
    const steps = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 };
    if (!steps[event.key]) return false;
    event.preventDefault();
    const cards = Array.from(list.querySelectorAll("[data-kind]"));
    let step = steps[event.key];
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      const top = cards[0].offsetTop;
      const columns = cards.findIndex((node) => node.offsetTop > top + 2);
      if (columns > 0) step *= columns;
    }
    const next = cards[cards.indexOf(card) + step];
    list._focusKey = cardKey(next || card);
    if (next) next.focus();
    return true;
  }

  async function beginShunt(species, force = false) {
    const result = await checkedCall("start_shunt", { species, force }, "Could not start that shunt");
    if (result.needs_confirm) {
      showModal(`
        <h2>Unknown Pokémon</h2>
        <p>${escapeHtml(result.message)}</p>
        <div class="action-row">
          ${result.suggestion ? `<button class="primary" type="button" data-start-shunt="${escapeHtml(result.suggestion)}">Use ${escapeHtml(result.suggestion)}</button>` : ""}
          <button type="button" data-start-shunt="${escapeHtml(species)}" data-force="1">Start ${escapeHtml(species)} anyway</button>
          <button type="button" data-close-modal="1">Cancel</button>
        </div>`);
      return;
    }
    hideModal();
    await refresh();
    await keepShuntSelection(result.species);
    setText("footer-status", result.message || "");
  }

  document.body.addEventListener("click", async (event) => {
    hideMenu();
    if (event.target.closest("[data-progress-info]") && state.progressInfo) {
      showModal(`
        <h2>Catalog completeness: ${state.progressInfo.total}%</h2>
        <p>This is the average of how complete three catalogs are. It measures filled-in details, not your progress in the game, and counts only entries visible with your current settings.</p>
        <ul>${state.progressInfo.notes.map((note) => `<li>${escapeHtml(note)}</li>`).join("")}</ul>
        <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>`);
      return;
    }
    if (event.target.closest("#browse-back")) {
      goBack().catch((error) => showError(error.message));
      return;
    }
    const link = event.target.closest("[data-link-kind]");
    if (link) {
      followLink(link.dataset.linkKind, link.dataset.linkName).catch((error) => showError(error.message));
      return;
    }
    const moreRows = event.target.closest("[data-more-rows]");
    if (moreRows) {
      showMoreRows(Number(moreRows.dataset.moreRows));
      return;
    }
    state.actionSource = event.target.closest("button");
    if (state.actionSource) clearActionError();
    const watchToggle = event.target.closest("#watch-pill, [data-toggle='watch']");
    if (watchToggle) {
      toggleWatch().catch((error) => showError(error.message || "Could not change watch"));
      return;
    }
    const xpToggle = event.target.closest("[data-toggle='xp']");
    if (xpToggle) {
      toggleXp().catch((error) => showError(error.message || "Could not change XP reading"));
      return;
    }
    if (event.target.closest("#mode-pill")) {
      showModeModal().catch((error) => showError(error.message || "Could not open mode choices"));
      return;
    }
    if (event.target.closest("#spoiler-pill")) {
      runAction("set_hide_spoilers", { enabled: !(state.status && state.status.hide_spoilers) }).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("#publish-pill")) {
      runAction("publish_preview").catch((error) => showError(error.message));
      return;
    }
    const reportBug = event.target.closest("#report-bug");
    if (reportBug) {
      event.preventDefault();
      if (window.pywebview && window.pywebview.api) {
        runAction("open_bug_report").catch((error) => showError(error.message));
      } else {
        window.open(reportBug.href, "_blank", "noopener,noreferrer");
      }
      return;
    }
    if (event.target.closest("[data-close-modal]")) {
      if (confirmDiscard(modalEdits())) hideModal();
      return;
    }
    const run = event.target.closest("[data-run]");
    if (run) {
      let payload = {};
      try { payload = JSON.parse(run.dataset.payload || "{}"); } catch (_error) { payload = {}; }
      if (run.dataset.run === "send_confirmed") payload.name = (document.getElementById("share-name") || {}).value || "";
      runAction(run.dataset.run, payload).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-import-wiki]")) {
      const kinds = [...document.querySelectorAll("[data-wiki-kind]:checked")].map((node) => node.dataset.wikiKind);
      runAction("import_wiki", { kinds }).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-copy-email]")) {
      copyShareEmail().catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-open-bot-passwords]")) {
      runAction("open_bot_passwords").catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-wiki-login]")) {
      runAction("wiki_login", {
        username: (document.getElementById("wiki-user") || {}).value || "",
        password: (document.getElementById("wiki-pass") || {}).value || "",
      }).catch((error) => showError(error.message));
      return;
    }
    const hotkey = event.target.closest("[data-save-hotkey]");
    if (hotkey) {
      runAction("save_hotkey", { which: hotkey.dataset.saveHotkey, binding: (document.getElementById("hotkey-binding") || {}).value || "" }).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-start-tour]")) {
      startTour().catch((error) => showError(error.message || "Could not start the tour"));
      return;
    }
    if (event.target.closest("[data-dismiss-tour]")) {
      dismissTourNotice().catch((error) => showError(error.message || "Could not dismiss the tour message"));
      return;
    }
    if (event.target.closest("[data-dismiss-loot]")) {
      hideModal();
      GrabberApi.call("dismiss_loot_notice").then(() => {
        if (state.status) state.status.loot_notice = false;
        maybeShowWikiSetupNotice(state.status);
      }).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-dismiss-wiki-setup]")) {
      hideModal();
      GrabberApi.call("dismiss_wiki_setup_notice").catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-open-note]")) {
      openNoteForm().catch((error) => showError(error.message));
      return;
    }
    const addPokemonNote = event.target.closest("[data-add-pokemon-note]");
    if (addPokemonNote) {
      showFormModal(`
        <h2>Add a local note</h2>
        <p class="muted">This note stays on this computer.</p>
        <label>Note<textarea id="pokemon-note-text"></textarea></label>
        <div class="action-row">
          <button class="primary" type="button" data-save-pokemon-note-new="${escapeHtml(addPokemonNote.dataset.addPokemonNote)}">Save</button>
          <button type="button" data-close-modal="1">Cancel</button>
        </div>
      `);
      return;
    }
    const editSpawnNote = event.target.closest("[data-edit-pokemon-spawn-note]");
    if (editSpawnNote) {
      showFormModal(`
        <h2>Edit local note</h2>
        <p class="muted">${escapeHtml([editSpawnNote.dataset.location, editSpawnNote.dataset.method].filter(Boolean).join(" · "))}</p>
        <label>Note<textarea id="pokemon-note-text">${escapeHtml(editSpawnNote.dataset.note || "")}</textarea></label>
        <div class="action-row">
          <button class="primary" type="button" data-save-pokemon-spawn-note="${escapeHtml(editSpawnNote.dataset.editPokemonSpawnNote)}" data-location="${escapeHtml(editSpawnNote.dataset.location || "")}" data-method="${escapeHtml(editSpawnNote.dataset.method || "")}">Save</button>
          <button type="button" data-delete-pokemon-spawn-note="${escapeHtml(editSpawnNote.dataset.editPokemonSpawnNote)}" data-spawn-key="${escapeHtml(editSpawnNote.dataset.spawnKey || "")}">Delete</button>
          <button type="button" data-close-modal="1">Cancel</button>
        </div>
      `);
      return;
    }
    const editPokemonNote = event.target.closest("[data-edit-pokemon-note]");
    if (editPokemonNote) {
      showFormModal(`
        <h2>Edit local note</h2>
        <label>Note<textarea id="pokemon-note-text">${escapeHtml(editPokemonNote.dataset.note || "")}</textarea></label>
        <div class="action-row">
          <button class="primary" type="button" data-save-pokemon-note="${escapeHtml(editPokemonNote.dataset.editPokemonNote)}">Save</button>
          <button type="button" data-delete-pokemon-note="${escapeHtml(editPokemonNote.dataset.editPokemonNote)}">Delete</button>
          <button type="button" data-close-modal="1">Cancel</button>
        </div>
      `);
      return;
    }
    const saveSpawnNote = event.target.closest("[data-save-pokemon-spawn-note]");
    if (saveSpawnNote) {
      runAction("save_pokemon_spawn_note", {
        species: saveSpawnNote.dataset.savePokemonSpawnNote,
        location: saveSpawnNote.dataset.location || "",
        method: saveSpawnNote.dataset.method || "",
        note: (document.getElementById("pokemon-note-text") || {}).value || "",
      }).then(() => reopenPokemonDetail(saveSpawnNote.dataset.savePokemonSpawnNote)).catch((error) => showError(error.message));
      return;
    }
    const saveNewPokemonNote = event.target.closest("[data-save-pokemon-note-new]");
    if (saveNewPokemonNote) {
      runAction("add_pokemon_note", {
        species: saveNewPokemonNote.dataset.savePokemonNoteNew,
        note: (document.getElementById("pokemon-note-text") || {}).value || "",
      }).then(() => reopenPokemonDetail(saveNewPokemonNote.dataset.savePokemonNoteNew)).catch((error) => showError(error.message));
      return;
    }
    const savePokemonNote = event.target.closest("[data-save-pokemon-note]");
    if (savePokemonNote) {
      const species = (els.browseGrid.querySelector(".card.active") || {}).dataset?.name || "";
      runAction("save_pokemon_note", {
        id: savePokemonNote.dataset.savePokemonNote,
        note: (document.getElementById("pokemon-note-text") || {}).value || "",
      }).then(() => reopenPokemonDetail(species)).catch((error) => showError(error.message));
      return;
    }
    const deleteSpawnNote = event.target.closest("[data-delete-pokemon-spawn-note]");
    if (deleteSpawnNote) {
      if (!window.confirm("Delete this local note?")) return;
      runAction("delete_pokemon_note", {
        species: deleteSpawnNote.dataset.deletePokemonSpawnNote,
        spawn_key: deleteSpawnNote.dataset.spawnKey || "",
      }).then(() => reopenPokemonDetail(deleteSpawnNote.dataset.deletePokemonSpawnNote)).catch((error) => showError(error.message));
      return;
    }
    const deletePokemonNote = event.target.closest("[data-delete-pokemon-note]");
    if (deletePokemonNote) {
      if (!window.confirm("Delete this local note?")) return;
      const species = (els.browseGrid.querySelector(".card.active") || {}).dataset?.name || "";
      runAction("delete_pokemon_note", { id: deletePokemonNote.dataset.deletePokemonNote }).then(() => reopenPokemonDetail(species)).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-save-note]")) {
      runAction("add_note", {
        kind: (document.getElementById("note-kind") || {}).value || "note",
        subject: (document.getElementById("note-subject") || {}).value || "",
        summary: (document.getElementById("note-summary") || {}).value || "",
        detail: (document.getElementById("note-detail") || {}).value || "",
        screenshot: Boolean((document.getElementById("note-shot") || {}).checked),
      }).then(() => hideModal()).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-save-auto]")) {
      const kinds = [...document.querySelectorAll("[data-auto-shot]:checked")].map((node) => node.dataset.autoShot);
      runAction("save_auto_screenshots", { kinds }).catch((error) => showError(error.message));
      return;
    }
    const mark = event.target.closest("[data-mark]");
    if (mark && state.selectedLogId) {
      state.logResumeIndex = (state.rows || []).findIndex((row) => String(row.id) === String(state.selectedLogId));
      runAction("mark_events", { ids: selectedLogIds(), status: mark.dataset.mark }).catch((error) => showError(error.message));
      return;
    }
    const editLog = event.target.closest("[data-log-edit]");
    if (editLog) {
      openLogEditor(editLog.dataset.logEdit).catch((error) => showError(error.message));
      return;
    }
    const deleteLog = event.target.closest("[data-log-delete]");
    if (deleteLog && window.confirm(selectedLogIds().length > 1 ? "Delete these events?" : "Delete this event?")) {
      const ids = selectedLogIds().length ? selectedLogIds() : [deleteLog.dataset.logDelete];
      runAction("delete_log_events", { ids }).catch((error) => showError(error.message));
      return;
    }
    const openPicture = event.target.closest("[data-open-picture]");
    if (openPicture) {
      runAction("open_picture", { path: openPicture.dataset.openPicture }).catch((error) => showError(error.message));
      return;
    }
    const pictureLog = event.target.closest("[data-log-picture]");
    if (pictureLog) {
      const row = await GrabberApi.call("get_event", { id: pictureLog.dataset.logPicture });
      const pictures = row.pictures || [];
      if (!pictures.length) {
        showError("No picture was saved for this log.");
        return;
      }
      if (pictures.length === 1) {
        runAction("open_picture", { path: pictures[0].path }).catch((error) => showError(error.message));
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
        ...(document.getElementById("edit-detail") ? { detail: document.getElementById("edit-detail").value } : {}),
        ...(document.getElementById("edit-tracker-place") ? { tracker_location: document.getElementById("edit-tracker-place").value } : {}),
      }).then(() => hideModal()).catch((error) => {
        showError(error.message);
        const box = document.getElementById("edit-event-error");
        if (box) {
          box.textContent = error.message;
          box.hidden = false;
        }
      });
      return;
    }
    const scan = event.target.closest("[data-scan]");
    if (scan) {
      runAction("toggle_scan", { kind: scan.dataset.scan }).catch((error) => showError(error.message));
      return;
    }
    const saveItem = event.target.closest("[data-save-item]");
    if (saveItem) {
      saveItemForm(saveItem.dataset.saveItem).catch((error) => showError(error.message));
      return;
    }
    const deleteItem = event.target.closest("[data-delete-item]");
    if (deleteItem) {
      confirmDelete("delete_saved_item", { item: deleteItem.dataset.deleteItem });
      return;
    }
    const pictureMenu = event.target.closest("[data-picture-menu]");
    if (pictureMenu) {
      const menu = document.getElementById("context-menu");
      const rect = pictureMenu.getBoundingClientRect();
      menu.innerHTML = `<button type="button" data-set-picture="1">Set picture</button>${pictureMenu.querySelector("img") ? `<button type="button" data-clear-picture="${escapeHtml(pictureMenu.dataset.pictureMenu)}">Clear picture</button>` : ""}`;
      placeMenu(menu, rect.left, rect.bottom + 4);
      menu.querySelector("button").focus();
      return;
    }
    if (event.target.closest("[data-set-picture]")) {
      document.getElementById("item-picture")?.click();
      return;
    }
    const wikiReview = event.target.closest("[data-wiki-review]");
    if (wikiReview) {
      openWikiReview(wikiReview.dataset.wikiKind, wikiReview.dataset.wikiReview, wikiReview.dataset.wikiTitle);
      return;
    }
    const clearPicture = event.target.closest("[data-clear-picture]");
    if (clearPicture) {
      runAction("clear_item_picture", { item: clearPicture.dataset.clearPicture }).catch((error) => showError(error.message));
      return;
    }
    const addSellerDialog = event.target.closest("[data-add-seller-dialog]");
    if (addSellerDialog) {
      openSellerDialog(addSellerDialog.dataset.addSellerDialog === "1" ? (state.itemDetail && state.itemDetail.item) || "" : addSellerDialog.dataset.addSellerDialog);
      return;
    }
    if (event.target.closest("[data-save-seller]")) {
      runAction("add_seller", {
        item: (document.getElementById("seller-item") || {}).value || "",
        store: (document.getElementById("seller-name") || {}).value || "",
        cost: bareMoney((document.getElementById("seller-cost") || {}).value || ""),
        service: Boolean((document.getElementById("seller-service") || {}).checked),
      }).then(() => hideModal()).catch((error) => showError(error.message));
      return;
    }
    const selectPokemonLog = event.target.closest("[data-select-pokemon-log]");
    if (selectPokemonLog) {
      state.pokemonSelectedLogId = selectPokemonLog.dataset.selectPokemonLog;
      document.querySelectorAll("[data-select-pokemon-log]").forEach((node) => node.classList.toggle("active", node === selectPokemonLog));
      const editButton = document.querySelector("[data-pokemon-edit-entry]");
      if (editButton) editButton.disabled = false;
      return;
    }
    if (event.target.closest("[data-pokemon-edit-entry]")) {
      const entries = (state.pokemonDetail && state.pokemonDetail.log_entries) || [];
      const entry = entries.find((row) => String(row.event_id) === String(state.pokemonSelectedLogId)) || (entries.length === 1 ? entries[0] : null);
      const eventId = entry && entry.event_id;
      if (!eventId) {
        showError("Choose a log entry first.");
        return;
      }
      openLogEditor(eventId).catch((error) => showError(error.message));
      return;
    }
    const previewMove = event.target.closest("[data-preview-move]");
    if (previewMove) {
      GrabberApi.call("preview_move_wiki", { move: previewMove.dataset.previewMove }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not preview that move");
        showWikiPreview(result, previewMove.dataset.previewMove);
      }).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-check-log-errors]")) {
      checkLogErrors();
      return;
    }
    if (event.target.closest("[data-log-error-type], [data-log-error-id]")) {
      visibleLogErrorRows();
      return;
    }
    if (event.target.closest("[data-log-error-all]")) {
      document.querySelectorAll("[data-log-error-kind]").forEach((row) => {
        const box = row.querySelector("[data-log-error-id]");
        if (box && !row.hidden) box.checked = true;
      });
      syncLogErrorButtons();
      return;
    }
    const logErrorAction = event.target.closest("[data-log-error-action]");
    if (logErrorAction) {
      applyLogErrors(logErrorAction.dataset.logErrorAction);
      return;
    }
    const checkPokemonErrors = event.target.closest("[data-check-pokemon-errors]");
    if (checkPokemonErrors) {
      GrabberApi.call("check_pokemon_errors", { species: checkPokemonErrors.dataset.checkPokemonErrors }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not check that Pokémon");
        setText("footer-status", result.message || "No errors found.");
        return refresh().then(() => {
          showPokemonMoveFixes({ ...result, species: result.species || checkPokemonErrors.dataset.checkPokemonErrors });
        });
      }).catch((error) => showError(error.message));
      return;
    }
    const checkMoveErrors = event.target.closest("[data-check-move-errors]");
    if (checkMoveErrors) {
      GrabberApi.call("check_move_errors", { move: checkMoveErrors.dataset.checkMoveErrors }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not check that move");
        setText("footer-status", result.message || "No errors found.");
        return refresh();
      }).catch((error) => showError(error.message));
      return;
    }
    const checkAllPokemon = event.target.closest("[data-check-all-pokemon]");
    if (checkAllPokemon) {
      checkAllPokemon.disabled = true;
      setText("footer-status", "Checking all Pokémon...");
      (async () => {
        const result = await checkedCall("check_all_pokemon_errors", {}, "Could not check Pokémon");
        let wikiNote;
        try {
          wikiNote = (await checkedCall("check_all_pokemon_wiki", {}, "Could not check Pokémon wiki pages")).message || "Checked the cached wiki pages.";
        } catch (error) {
          wikiNote = `Wiki check failed: ${error.message}`;
        }
        const message = `${result.message || "No errors found."} ${wikiNote}`;
        setText("footer-status", message);
        showCheckAllResults("Check all entries for errors", result.results || [], "species", message);
        await refresh();
        setText("footer-status", message);
      })().catch((error) => showError(error.message)).finally(() => { checkAllPokemon.disabled = false; });
      return;
    }
    if (event.target.closest("[data-check-all-moves]")) {
      GrabberApi.call("check_all_move_errors").then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not check moves");
        setText("footer-status", result.message || "No errors found.");
        showCheckAllResults("Check all entries for errors", result.results || [], "name");
        return refresh();
      }).catch((error) => showError(error.message));
      return;
    }
    const acceptPokemonFix = event.target.closest("[data-accept-pokemon-fix]");
    if (acceptPokemonFix) {
      const box = acceptPokemonFix.closest("[data-pokemon-issue]");
      GrabberApi.call("accept_pokemon_move_fix", {
        species: acceptPokemonFix.dataset.acceptPokemonFix,
        word: box && box.dataset.pokemonIssue,
        replacement: (box && box.querySelector("input") && box.querySelector("input").value) || "",
      }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not save that move");
        setText("footer-status", result.message || "Saved.");
        if ((result.issues || []).length) showPokemonMoveFixes(result);
        else hideModal();
        return refresh();
      }).catch((error) => showError(error.message));
      return;
    }
    const declinePokemonFix = event.target.closest("[data-decline-pokemon-fix]");
    if (declinePokemonFix) {
      const box = declinePokemonFix.closest("[data-pokemon-issue]");
      GrabberApi.call("decline_pokemon_move_fix", {
        species: declinePokemonFix.dataset.declinePokemonFix,
        word: box && box.dataset.pokemonIssue,
      }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not keep that spelling");
        setText("footer-status", result.message || "Kept.");
        if ((result.issues || []).length) showPokemonMoveFixes(result);
        else hideModal();
        return refresh();
      }).catch((error) => showError(error.message));
      return;
    }
    const showDeclined = event.target.closest("[data-show-declined]");
    if (showDeclined) {
      checkedCall("declined_pokemon_moves", { species: showDeclined.dataset.showDeclined }, "Could not read declined moves")
        .then(showDeclinedMoves).catch((error) => showError(error.message));
      return;
    }
    const undoDeclined = event.target.closest("[data-undo-declined]");
    if (undoDeclined) {
      checkedCall("undo_declined_pokemon_move", { species: undoDeclined.dataset.undoDeclined, word: undoDeclined.dataset.word }, "Could not undo that decline").then((result) => {
        showDeclinedMoves(result);
        return refresh();
      }).catch((error) => showError(error.message));
      return;
    }
    const backToErrors = event.target.closest("[data-back-to-errors]");
    if (backToErrors) {
      checkedCall("check_pokemon_errors", { species: backToErrors.dataset.backToErrors }, "Could not check that Pokémon")
        .then(showPokemonMoveFixes).catch((error) => showError(error.message));
      return;
    }
    const checkPokemonWiki = event.target.closest("[data-check-pokemon-wiki]");
    if (checkPokemonWiki) {
      runAction("check_catalog_wiki", { title: checkPokemonWiki.dataset.checkPokemonWiki }).catch((error) => showError(error.message));
      return;
    }
    const checkMoveWiki = event.target.closest("[data-check-move-wiki]");
    if (checkMoveWiki) {
      const title = (state.catalog || []).find((row) => row.identifier === checkMoveWiki.dataset.checkMoveWiki || row.name === checkMoveWiki.dataset.checkMoveWiki);
      runAction("check_catalog_wiki", { title: (title && title.wiki_page) || checkMoveWiki.dataset.checkMoveWiki }).catch((error) => showError(error.message));
      return;
    }
    const publishPokemon = event.target.closest("[data-publish-pokemon]");
    if (publishPokemon) {
      publishOnePage(publishPokemon, "publish_catalog_page", { kind: "pokemon", name: publishPokemon.dataset.publishPokemon }, "Could not publish that Pokémon");
      return;
    }
    const publishMove = event.target.closest("[data-publish-move]");
    if (publishMove) {
      publishOnePage(publishMove, "publish_catalog_page", { kind: "move", name: publishMove.dataset.publishMove }, "Could not publish that move");
      return;
    }
    const addUnlockMenu = event.target.closest("[data-add-unlock-menu]");
    if (addUnlockMenu && state.skillDetail) {
      state.skillEditing = true;
      if (!document.getElementById("skill-name")) renderSkillDetail(state.skillDetail);
      hideMenu();
      return;
    }
    const editUnlock = event.target.closest("[data-edit-unlock]");
    if (editUnlock) {
      openUnlockEditor(editUnlock.dataset.editUnlock);
      return;
    }
    const previewItem = event.target.closest("[data-preview-item]");
    if (previewItem) {
      GrabberApi.call("preview_item_wiki", { item: previewItem.dataset.previewItem }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not preview that item");
        showModal(`
          <h2>Wiki preview: ${escapeHtml(result.title || previewItem.dataset.previewItem)}</h2>
          <div class="compare-grid">
            <section><h3>Grabber draft</h3><pre>${escapeHtml(result.proposed || "")}</pre></section>
            <section><h3>Current wiki text</h3><pre>${escapeHtml(result.current || "")}</pre></section>
          </div>
          <div class="action-row"><button type="button" data-close-modal="1">Close</button></div>
        `);
      }).catch((error) => showError(error.message));
      return;
    }
    const checkItemErrors = event.target.closest("[data-check-item-errors]");
    if (checkItemErrors) {
      GrabberApi.call("check_item_errors", { item: checkItemErrors.dataset.checkItemErrors }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not check that item");
        setText("footer-status", result.message || "No errors found.");
        return refresh().then(() => {
          if ((result.issues || []).length) showItemMoveFixes(result);
        });
      }).catch((error) => showError(error.message));
      return;
    }
    const acceptFix = event.target.closest("[data-accept-move-fix]");
    if (acceptFix) {
      const box = acceptFix.closest("[data-move-issue]");
      GrabberApi.call("accept_item_move_fix", {
        item: acceptFix.dataset.acceptMoveFix,
        word: box && box.dataset.moveIssue,
        replacement: (box && box.querySelector("input") && box.querySelector("input").value) || "",
      }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not save that move");
        setText("footer-status", result.message || "Saved.");
        if ((result.issues || []).length) showItemMoveFixes(result);
        else hideModal();
        return refresh();
      }).catch((error) => showError(error.message));
      return;
    }
    const declineFix = event.target.closest("[data-decline-move-fix]");
    if (declineFix) {
      const box = declineFix.closest("[data-move-issue]");
      GrabberApi.call("decline_item_move_fix", {
        item: declineFix.dataset.declineMoveFix,
        word: box && box.dataset.moveIssue,
      }).then((result) => {
        if (!result || result.ok === false) throw new Error((result && result.message) || "Could not keep that spelling");
        setText("footer-status", result.message || "Kept.");
        if ((result.issues || []).length) showItemMoveFixes(result);
        else hideModal();
        return refresh();
      }).catch((error) => showError(error.message));
      return;
    }
    const checkItemWiki = event.target.closest("[data-check-item-wiki]");
    if (checkItemWiki) {
      runAction("check_item_wiki", { item: checkItemWiki.dataset.checkItemWiki }).catch((error) => showError(error.message));
      return;
    }
    const publishItem = event.target.closest("[data-publish-item]");
    if (publishItem) {
      publishOnePage(publishItem, "publish_item", { item: publishItem.dataset.publishItem }, "Could not publish that item");
      return;
    }
    if (event.target.closest("[data-item-edit-entry]")) {
      const entries = (state.itemDetail && state.itemDetail.log_entries) || [];
      const eventId = state.itemSelectedLogId || (entries.length === 1 ? entries[0].event_id : null);
      if (!eventId) {
        const fold = document.getElementById("item-history-fold");
        if (fold) {
          fold.open = true;
          fold.scrollIntoView({ block: "nearest" });
        }
        showError("Choose a log entry first.");
        return;
      }
      openLogEditor(eventId).catch((error) => showError(error.message));
      return;
    }
    const itemLogRow = event.target.closest("[data-item-log]");
    if (itemLogRow) {
      state.itemSelectedLogId = itemLogRow.dataset.itemLog;
      document.querySelectorAll("[data-item-log]").forEach((node) => node.classList.toggle("active", node === itemLogRow));
      return;
    }
    const sortHead = event.target.closest("[data-item-sort]");
    if (sortHead && !event.target.closest("[data-item-col]") && !state.itemDidDrag) {
      const column = sortHead.dataset.itemSort;
      if (state.itemSort === column) state.itemSortReverse = !state.itemSortReverse;
      else {
        state.itemSort = column;
        state.itemSortReverse = false;
      }
      saveItemLayout();
      renderFilters("items");
      renderCatalogRows("items");
      return;
    }
    const removeSeller = event.target.closest("[data-remove-seller]");
    if (removeSeller) {
      const itemName = (state.itemDetail && state.itemDetail.item) || "";
      runAction("remove_seller", { item: itemName, store: removeSeller.dataset.removeSeller }).catch((error) => showError(error.message));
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
      if (unlockItem.dataset.craftId) openCraft(unlockItem.dataset.craftId).catch((error) => showError(error.message));
      else openUnlockItem(unlockItem.dataset.openUnlockItem).catch((error) => showError(error.message));
      return;
    }
    const craftItem = event.target.closest("[data-open-craft-item]");
    if (craftItem) {
      openUnlockItem(craftItem.dataset.openCraftItem).catch((error) => showError(error.message));
      return;
    }
    const craftSkill = event.target.closest("[data-open-craft-skill]");
    if (craftSkill) {
      openSkill(craftSkill.dataset.openCraftSkill).catch((error) => showError(error.message));
      return;
    }
    const relatedCraft = event.target.closest("[data-open-craft]");
    if (relatedCraft) {
      openCraft(relatedCraft.dataset.openCraft).catch((error) => showError(error.message));
      return;
    }
    const startShunt = event.target.closest("[data-start-shunt]");
    if (startShunt) {
      beginShunt(startShunt.dataset.startShunt, true).catch((error) => showError(error.message));
      return;
    }
    const startNamed = event.target.closest("[data-start-shunt-named]");
    if (startNamed) {
      const typed = ((document.getElementById("shunt-target") || {}).value || "").trim();
      beginShunt(typed || (state.shuntDetail && state.shuntDetail.species) || "", !typed).catch((error) => showError(error.message));
      return;
    }
    const deleteShunt = event.target.closest("[data-delete-shunt]");
    if (deleteShunt) {
      if (window.confirm(`Delete this shunt (${plural(deleteShunt.dataset.count, "encounter")})? This cannot be undone.`)) {
        runAction("delete_shunt", { id: deleteShunt.dataset.deleteShunt }).then((result) => keepShuntSelection(result && result.species)).catch((error) => showError(error.message));
      }
      return;
    }
    const stopShunt = event.target.closest("[data-stop-shunt]");
    if (stopShunt) {
      runAction("stop_shunt", { species: stopShunt.dataset.stopShunt }).then((result) => keepShuntSelection(result && result.species)).catch((error) => showError(error.message));
      return;
    }
    const adjustShunt = event.target.closest("[data-adjust-shunt]");
    if (adjustShunt) {
      runAction("adjust_shunt", { species: adjustShunt.dataset.adjustShunt, delta: Number(adjustShunt.dataset.delta) || 0 }).then((result) => keepShuntSelection(result && result.species)).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-pokemon-history]")) {
      openPokemonHistory();
      return;
    }
    const historyFilter = event.target.closest("[data-history-filter]");
    if (historyFilter) {
      openPokemonHistory(historyFilter.dataset.historyFilter);
      return;
    }
    const itemLogs = event.target.closest("[data-item-logs]");
    if (itemLogs) {
      openItemLogs();
      return;
    }
    const itemShowLog = event.target.closest("[data-item-show-log]");
    if (itemShowLog) {
      showItemInLog(itemShowLog.dataset.itemShowLog).catch((error) => showError(error.message));
      return;
    }
    const shuntRoute = event.target.closest("[data-shunt-route]");
    if (shuntRoute && state.view === "shunting") {
      const route = shuntRoute.dataset.shuntRoute || "";
      state.shuntIncrementRoute = route && state.shuntIncrementRoute === route ? "" : route;
      if (state.shuntDetail) renderShuntDetail(state.shuntDetail);
      return;
    }
    const shuntIncrementsFull = event.target.closest("[data-shunt-increments-full]");
    if (shuntIncrementsFull && state.view === "shunting") {
      state.shuntIncrementFull = shuntIncrementsFull.dataset.shuntIncrementsFull === "1";
      if (state.shuntDetail) renderShuntDetail(state.shuntDetail);
      return;
    }
    const openLog = event.target.closest("[data-open-log]");
    if (openLog) {
      openLoggedEvent(openLog.dataset.openLog).catch((error) => showError(error.message));
      return;
    }
    const saveSkill = event.target.closest("[data-save-skill]");
    if (saveSkill) {
      runAction("save_skill", {
        skill: saveSkill.dataset.saveSkill,
        name: (document.getElementById("skill-name") || {}).value || "",
        category: (document.getElementById("skill-category-edit") || {}).value || "",
        general_info: (document.getElementById("skill-info") || {}).value || "",
      }).catch((error) => showError(error.message));
      return;
    }
    const deleteSkill = event.target.closest("[data-delete-skill]");
    if (deleteSkill && window.confirm(`Delete ${deleteSkill.dataset.deleteSkill}?`)) {
      runAction("delete_saved_skill", { skill: deleteSkill.dataset.deleteSkill }).catch((error) => showError(error.message));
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
      }).catch((error) => showError(error.message));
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
      }).then(() => hideModal()).catch((error) => showError(error.message));
      return;
    }
    const deleteUnlock = event.target.closest("[data-delete-unlock]");
    if (deleteUnlock) {
      const inModal = Boolean(deleteUnlock.closest("#modal-card"));
      if (inModal && !window.confirm(`Delete the unlock ${deleteUnlock.dataset.item}?`)) return;
      runAction("delete_unlocks", { skill: deleteUnlock.dataset.deleteUnlock, items: [deleteUnlock.dataset.item] }).then(() => { if (inModal) hideModal(); }).catch((error) => showError(error.message));
      return;
    }
    const editDex = event.target.closest("[data-edit-pokedex]");
    if (editDex) {
      openPokedexEditor(editDex.dataset.editPokedex).catch((error) => showError(error.message));
      return;
    }
    const saveDex = event.target.closest("[data-save-pokedex]");
    if (saveDex) {
      const payload = { species: saveDex.dataset.savePokedex };
      document.querySelectorAll("[data-dex]").forEach((node) => { payload[node.dataset.dex] = node.value; });
      runAction("save_pokedex", payload).then(() => hideModal()).catch((error) => showError(error.message));
      return;
    }
    const deletePokemon = event.target.closest("[data-delete-pokemon]");
    if (deletePokemon) {
      confirmDelete("delete_saved_pokemon", { species: deletePokemon.dataset.deletePokemon });
      return;
    }
    const editMove = event.target.closest("[data-edit-move]");
    if (editMove) {
      openMoveEditor(editMove.dataset.editMove).catch((error) => showError(error.message));
      return;
    }
    const saveMoveFull = event.target.closest("[data-save-move-full]");
    if (saveMoveFull) {
      const payload = { identifier: saveMoveFull.dataset.saveMoveFull };
      document.querySelectorAll("[data-move]").forEach((node) => { payload[node.dataset.move] = node.value; });
      runAction("save_move", payload).then(() => hideModal()).catch((error) => showError(error.message));
      return;
    }
    const restoreMove = event.target.closest("[data-restore-move]");
    if (restoreMove) {
      runAction("restore_pack_move", { identifier: restoreMove.dataset.restoreMove }).then(() => hideModal()).catch((error) => showError(error.message));
      return;
    }
    const deleteMove = event.target.closest("[data-delete-move]");
    if (deleteMove && window.confirm("Delete this move?")) {
      runAction("delete_saved_move", { identifier: deleteMove.dataset.deleteMove }).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-copy-draft]")) {
      navigator.clipboard.writeText(state.draftText || "").then(() => setText("footer-status", "Copied the draft.")).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-compare-draft]")) {
      openDraftCompare().catch((error) => showError(error.message));
      return;
    }
    const openDraft = event.target.closest("[data-open-draft]");
    if (openDraft) {
      runAction("open_draft_page", { title: openDraft.dataset.openDraft }).catch((error) => showError(error.message));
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
    if (event.target.closest("[data-publish-view]") && state.publish) {
      showPublishPreview(0).catch((error) => showError(error.message));
      return;
    }
    const previewPage = event.target.closest("[data-publish-preview-index]");
    if (previewPage && state.publish) {
      savePublishPreviewText();
      showPublishPreview(Number(previewPage.dataset.publishPreviewIndex) || 0).catch((error) => showError(error.message));
      return;
    }
    const previewStep = event.target.closest("[data-publish-preview-step]");
    if (previewStep && state.publish) {
      savePublishPreviewText();
      showPublishPreview((state.publish.previewIndex || 0) + Number(previewStep.dataset.publishPreviewStep || 0)).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-publish-use-grabber]") && state.publish && state.publish.previewPage) {
      const edit = document.getElementById("publish-preview-edit");
      if (edit) edit.value = state.publish.previewPage.proposed || "";
      return;
    }
    if (event.target.closest("[data-publish-use-wiki]") && state.publish && state.publish.previewPage) {
      const edit = document.getElementById("publish-preview-edit");
      const current = state.publish.previewPage.current || "";
      if (edit && current && !current.startsWith("No current wiki") && !current.startsWith("Wiki text has not")) edit.value = current;
      return;
    }
    if (event.target.closest("[data-publish-merge]") && state.publish) {
      renderPublishMerge();
      return;
    }
    if (event.target.closest("[data-publish-apply-merge]") && state.publish && state.publish.previewPage) {
      const page = state.publish.previewPage;
      const choices = {};
      (page.merge || []).forEach((row) => {
        const picked = document.querySelector(`input[name="merge-${CSS.escape(row.id)}"]:checked`);
        choices[row.id] = picked ? picked.value : "grabber";
      });
      GrabberApi.call("merge_publish_page", { key: page.key, title: page.title, choices }).then((result) => {
        if (result && result.ok === false) throw new Error(result.message || result.error || "Could not merge that page");
        const edit = document.getElementById("publish-preview-edit");
        if (edit) edit.value = (result && result.text) || edit.value;
        savePublishPreviewText();
      }).catch((error) => showError(error.message));
      return;
    }
    if (event.target.closest("[data-publish-back]") && state.publish) {
      savePublishPreviewText();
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
      chosen.overrides = (state.publish && state.publish.overrides) || {};
      runAction("publish_selected", chosen).then(() => hideModal()).catch((error) => showError(error.message));
      return;
    }
    const setupGroup = event.target.closest("[data-setup]");
    if (setupGroup) {
      state.setupGroup = setupGroup.dataset.setup;
      state.setupItem = null;
      renderSetup();
      return;
    }
    const compactWheel = event.target.closest("[data-compact-wheel], #compact-pill");
    if (compactWheel) {
      const enabled = compactWheel.id === "compact-pill" ? !compactWheelOn() : compactWheel.dataset.compactWheel === "1";
      const live = Boolean((state.status && state.status.live) || (state.settings && state.settings.live));
      if (live) {
        runAction("set_compact_wheel", { enabled }).catch((error) => showError(error.message));
      } else if (!enabled) {
        turnCompactWheelOff().then(async () => {
          state.settings = await GrabberApi.call("get_settings");
          renderSetup();
          setText("footer-status", "Compact Wheel is off.");
        }).catch((error) => showError(error.message));
      } else {
        GrabberApi.call("set_compact_wheel", { enabled }).then(async () => {
          await setPreviewCompactWheel(enabled);
          state.settings = await GrabberApi.call("get_settings");
          renderSetup();
          setText("footer-status", "Compact Wheel is on.");
        }).catch((error) => showError(error.message));
      }
      return;
    }
    const wheelPill = event.target.closest("#wheel-pill");
    if (wheelPill) {
      collapseCompactWheel();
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
      if (card.dataset.kind === "log" && state.view === "logs") {
        chooseLogRow(card.dataset.id, event);
        els.browseBody.classList.add("has-selection");
        paintLogSelection();
        const selected = (state.rows || []).find((row) => String(row.id) === String(state.selectedLogId)) || null;
        showLogDetail(selected);
        return;
      }
      document.querySelectorAll(".card").forEach((node) => node.classList.remove("active"));
      card.classList.add("active");
      els.browseBody.classList.add("has-selection");
      openDetail(card.dataset.kind, card.dataset.name, card.dataset.id);
    }
  });

  document.body.addEventListener("change", async (event) => {
    if (event.target.closest("[data-log-error-type], [data-log-error-id]")) {
      visibleLogErrorRows();
      return;
    }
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
    const item = event.target.dataset.item || "";
    runAction("set_item_picture", { item, filename: file.name, data: btoa(binary) }).catch((error) => showError(error.message));
  });

  document.body.addEventListener("contextmenu", async (event) => {
    const unlockRow = event.target.closest("[data-unlock-item]");
    if (unlockRow) {
      event.preventDefault();
      const menu = document.getElementById("context-menu");
      const editor = canEditRecords();
      const skill = unlockRow.dataset.unlockSkill || "";
      const item = unlockRow.dataset.unlockItem || "";
      const items = [
        ...(editor ? [["Add unlock", `data-add-unlock-menu="${escapeHtml(skill)}"`]] : []),
        ...(editor ? [["Edit", `data-edit-unlock="${escapeHtml(item)}"`]] : []),
        ...(unlockRow.dataset.noItem ? [] : [unlockRow.dataset.craftId
          ? ["Open recipe", `data-open-unlock-item="${escapeHtml(item)}" data-craft-id="${escapeHtml(unlockRow.dataset.craftId)}"`]
          : ["Open item", `data-open-unlock-item="${escapeHtml(item)}"`]]),
        ...(editor ? [["Delete", `data-delete-unlock="${escapeHtml(skill)}" data-item="${escapeHtml(item)}"`]] : []),
      ];
      if (!items.length) {
        hideMenu();
        return;
      }
      menu.innerHTML = items.map(([label, attrs]) => `<button type="button" ${attrs}>${label}</button>`).join("");
      placeMenu(menu, event.clientX, event.clientY);
      return;
    }
    const card = event.target.closest("[data-kind]");
    if (!card) return;
    event.preventDefault();
    const sameCard = sameAsShown(card) && panelEdits();
    document.querySelectorAll(".card").forEach((node) => node.classList.remove("active"));
    card.classList.add("active");
    els.browseBody.classList.add("has-selection");
    if (card.dataset.kind === "log") {
      if (!logIsSelected(card.dataset.id)) setLogSelection([card.dataset.id], card.dataset.id);
      paintLogSelection();
      const selected = (state.rows || []).find((row) => String(row.id) === String(state.selectedLogId)) || null;
      await showLogDetail(selected);
    } else if (!sameCard) {
      await openDetail(card.dataset.kind, card.dataset.name, card.dataset.id);
    }
    const menu = document.getElementById("context-menu");
    const editor = canEditRecords();
    let items = [];
    if (compactLookup()) {
      if (card.dataset.kind === "log") {
        const many = selectedLogIds().length > 1;
        const detail = many ? null : await GrabberApi.call("get_event", { id: card.dataset.id });
        const pictures = (detail && detail.pictures) || [];
        items = many ? [] : pictures.length > 1
          ? pictures.map((picture) => [`Open ${picture.label}`, `data-open-picture="${escapeHtml(picture.path)}"`])
          : pictures.length === 1
            ? [["Open picture", `data-open-picture="${escapeHtml(pictures[0].path)}"`]]
            : [];
      } else if (card.dataset.kind === "item") {
        items = [["Show in log", `data-item-show-log="${escapeHtml(card.dataset.name)}"`]];
      } else if (card.dataset.kind === "skill") {
        items = [];
      }
    } else if (card.dataset.kind === "log") {
      const many = selectedLogIds().length > 1;
      const detail = many ? null : await GrabberApi.call("get_event", { id: card.dataset.id });
      const pictures = (detail && detail.pictures) || [];
      const pictureItems = many ? [] : pictures.length > 1
        ? pictures.map((picture) => [`Open ${picture.label}`, `data-open-picture="${escapeHtml(picture.path)}"`])
        : pictures.length === 1
          ? [["Open picture", `data-open-picture="${escapeHtml(pictures[0].path)}"`]]
          : [];
      items = [
        ...pictureItems,
        ...(many ? [] : [["Edit", `data-log-edit="${card.dataset.id}"`]]),
        ...(editor ? [["Confirm", `data-mark="confirmed"`], ["Reject", `data-mark="rejected"`], ["Mark raw", `data-mark="raw"`], ["Mark user", `data-mark="user"`]] : []),
        ["Delete", `data-log-delete="${card.dataset.id}"`],
      ];
    } else if (card.dataset.kind === "item") {
      items = [
        ...(editor ? [["Add seller", `data-add-seller-dialog="${escapeHtml(card.dataset.name)}"`]] : []),
        ["Show in log", `data-item-show-log="${escapeHtml(card.dataset.name)}"`],
        ["Preview wiki page", `data-preview-item="${escapeHtml(card.dataset.name)}"`],
        ["Check for errors", `data-check-item-errors="${escapeHtml(card.dataset.name)}"`],
        ["Check Wiki", `data-check-item-wiki="${escapeHtml(card.dataset.name)}"`],
        ...(editor ? [["Publish to wiki", `data-publish-item="${escapeHtml(card.dataset.name)}"`]] : []),
        ...(editor ? [["Delete", `data-delete-item="${escapeHtml(card.dataset.name)}"`]] : []),
      ];
    } else if (card.dataset.kind === "pokemon") {
      items = [
        ...(editor ? [["Edit Pokédex", `data-edit-pokedex="${card.dataset.name}"`]] : []),
        ["Check for errors", `data-check-pokemon-errors="${card.dataset.name}"`],
        ["Check Wiki", `data-check-pokemon-wiki="${card.dataset.name}"`],
        ...(editor ? [["Publish to wiki", `data-publish-pokemon="${card.dataset.name}"`]] : []),
        ...(editor ? [["Delete", `data-delete-pokemon="${card.dataset.name}"`]] : []),
      ];
    } else if (card.dataset.kind === "move") {
      items = [
        ...(editor ? [["Edit move", `data-edit-move="${card.dataset.name}"`]] : []),
        ["Preview wiki page", `data-preview-move="${card.dataset.name}"`],
        ...(editor ? [["Check for errors", `data-check-move-errors="${card.dataset.name}"`]] : []),
        ...(editor ? [["Check Wiki", `data-check-move-wiki="${card.dataset.name}"`]] : []),
        ...(editor ? [["Publish to wiki", `data-publish-move="${card.dataset.name}"`]] : []),
        ...(editor ? [["Delete", `data-delete-move="${card.dataset.name}"`]] : []),
      ];
    } else if (card.dataset.kind === "skill") {
      items = editor ? [
        ["Edit general info", `data-edit-skill="1"`],
        ["Add unlock", `data-add-unlock-menu="${escapeHtml(card.dataset.name)}"`],
        ["Delete skill", `data-delete-skill="${card.dataset.name}"`],
      ] : [];
    } else if (card.dataset.kind === "draft") {
      items = [
        ["Copy draft", `data-copy-draft="1"`],
        ["Compare", `data-compare-draft="1"`],
        ["Open wiki page", `data-open-draft="${card.dataset.name}"`],
      ];
    }
    if (!items.length) return;
    menu.innerHTML = items.map(([label, attrs]) => `<button type="button" ${attrs}>${label}</button>`).join("");
    placeMenu(menu, event.clientX, event.clientY);
  });

  document.addEventListener("keydown", (event) => {
    if (window.GrabberTour && GrabberTour.active()) return;
    if ((event.key === "Enter" || event.key === " ") && event.target.matches && event.target.matches("[data-progress-info]")) {
      event.preventDefault();
      event.target.click();
      return;
    }
    if (handleCardKey(event)) return;
    if (event.key === "Escape") {
      const menu = document.getElementById("context-menu");
      if (!menu.hidden) hideMenu();
      else if (confirmDiscard(modalEdits())) hideModal();
      hideMenu();
    }
    if (event.key !== "Delete") return;
    if (event.target.closest && event.target.closest("input, textarea, select, [contenteditable]")) return;
    if (!document.getElementById("modal").hidden) return;
    if (!compactLookup() && state.view === "logs" && selectedLogIds().length && window.confirm(selectedLogIds().length > 1 ? "Delete these events?" : "Delete this event?")) {
      runAction("delete_log_events", { ids: selectedLogIds() }).catch((error) => showError(error.message));
    }
  });

  let logSearchTimer = 0;
  function applyFilterEvent(event) {
    const id = event.target.id;
    if (!id) return;
    if (id === "tab-search") state.tabSearch = event.target.value;
    if (id === "log-status") state.logStatus = event.target.value;
    if (id === "log-kind") state.logKind = event.target.value;
    if (id === "log-route") state.logRoute = event.target.value;
    if (id === "log-sort") state.logSort = event.target.value;
    if (id === "log-hide-locations") state.hideLocations = event.target.checked;
    if (id === "log-hide-sessions") state.hideSessions = event.target.checked;
    if (id === "item-category") state.itemCategory = event.target.value;
    if (id === "item-sort") state.itemSort = event.target.value;
    if (id === "item-sort-reverse") state.itemSortReverse = event.target.checked;
    if (id === "item-missing") state.itemMissing = event.target.checked;
    if (id === "item-review") state.itemReview = event.target.checked;
    if (id === "item-wiki") state.itemWiki = event.target.checked;
    if (id === "skill-category") state.skillCategory = event.target.value;
    if (id === "skill-sort") state.skillSort = event.target.value;
    if (id === "craft-skill") state.craftSkill = event.target.value;
    if (id === "craft-kind") state.craftKind = event.target.value;
    if (id === "craft-sort") state.craftSort = event.target.value;
    if (id === "pokemon-route") state.pokemonRoute = event.target.value;
    if (id === "pokemon-type-1") state.pokemonType1 = event.target.value;
    if (id === "pokemon-type-2") state.pokemonType2 = event.target.value;
    if (id === "pokemon-loot") state.pokemonLoot = event.target.value;
    if (id === "pokemon-sort") {
      state.pokemonSort = event.target.value;
      saveBrowseSort("pokemon");
    }
    if (id === "pokemon-sort-reverse") {
      state.pokemonSortReverse = event.target.checked;
      saveBrowseSort("pokemon");
    }
    if (id === "pokemon-review") state.pokemonReview = event.target.checked;
    if (id === "pokemon-wiki") state.pokemonWiki = event.target.checked;
    if (id === "shunt-route") {
      state.shuntRoute = event.target.value;
      if (state.shuntRoute === "All routes" && state.shuntSort === "route") state.shuntSort = "dex";
    }
    if (id === "shunt-sort") state.shuntSort = event.target.value;
    if (id === "shunt-active") state.shuntActive = event.target.checked;
    if (id === "move-type") state.moveType = event.target.value;
    if (id === "move-category") state.moveCategory = event.target.value;
    if (id === "move-sort") {
      state.moveSort = event.target.value;
      saveBrowseSort("move");
    }
    if (id === "move-sort-reverse") {
      state.moveSortReverse = event.target.checked;
      saveBrowseSort("move");
    }
    if (id === "move-review") state.moveReview = event.target.checked;
    if (id === "move-wiki") state.moveWiki = event.target.checked;
    if (id === "ability-sort") state.abilitySort = event.target.value;
    if (id === "ability-encounters") state.abilityEncounters = event.target.checked;
    if (id === "draft-kind") state.draftKind = event.target.value;
    if (id === "draft-sort") state.draftSort = event.target.value;
    if (state.view === "dashboard") return;
    if (state.view === "logs") {
      clearTimeout(logSearchTimer);
      if (id === "tab-search" && event.type === "input") {
        logSearchTimer = setTimeout(() => { if (state.view === "logs") loadBrowse("logs", true); }, 200);
        return;
      }
      loadBrowse(state.view, id === "tab-search");
      return;
    }
    if (state.view === "items" && (id === "item-category" || id === "item-sort" || id === "item-sort-reverse")) saveItemLayout();
    renderCatalogRows(state.view);
    if (state.view === "shunting" && id === "shunt-route") renderFilters("shunting");
  }

  els.browseFilters.addEventListener("click", (event) => {
    if (!event.target.closest("[data-clear-filters]")) return;
    Object.assign(state, filterDefaults[state.view], { tabSearch: "" });
    if (state.view === "items") saveItemLayout();
    if (state.view === "pokemon") saveBrowseSort("pokemon");
    if (state.view === "moves") saveBrowseSort("move");
    renderFilters(state.view);
    renderCatalogRows(state.view);
    els.browseGrid.scrollTop = 0;
  });
  els.browseFilters.addEventListener("change", applyFilterEvent);
  document.addEventListener("toggle", (event) => {
    if (event.target.id === "item-history-fold") state.itemHistoryOpen = event.target.open;
  }, true);
  document.body.addEventListener("dblclick", (event) => {
    const itemLogRow = event.target.closest("[data-item-log]");
    if (itemLogRow) openLogEditor(itemLogRow.dataset.itemLog).catch((error) => showError(error.message));
  });
  let itemDrag = null;
  document.body.addEventListener("mousedown", (event) => {
    const col = event.target.closest("[data-item-col]");
    if (col) {
      event.preventDefault();
      const key = col.dataset.itemCol;
      itemDrag = { kind: "col", key, start: event.clientX, width: itemColumnWidth(key, 80), moved: false };
      return;
    }
    if (event.target.id === "item-split-handle") {
      event.preventDefault();
      itemDrag = { kind: "split", start: event.clientX, width: els.browseGrid.getBoundingClientRect().width, moved: false };
      return;
    }
    const bar = event.target.closest("[data-item-resize]");
    if (bar) {
      event.preventDefault();
      const key = bar.dataset.itemResize;
      const box = document.querySelector(`[data-item-field="${key}"]`);
      itemDrag = { kind: "field", key, start: event.clientY, height: box ? box.getBoundingClientRect().height : 96, moved: false };
    }
  });
  document.body.addEventListener("mousemove", (event) => {
    if (!itemDrag) return;
    itemDrag.moved = true;
    if (itemDrag.kind === "col") {
      const width = Math.max(36, Math.round(itemDrag.width + event.clientX - itemDrag.start));
      state.itemColumns[itemDrag.key] = width;
      els.browseGrid.querySelectorAll(`[data-item-sort="${itemDrag.key}"]`).forEach((head) => {
        head.style.width = `${width}px`;
        head.style.minWidth = `${width}px`;
      });
    } else if (itemDrag.kind === "split") {
      const available = els.browseBody.getBoundingClientRect().width;
      const maxSplit = Math.max(240, available - 288);
      state.itemSplit = Math.max(240, Math.min(maxSplit, Math.round(itemDrag.width + event.clientX - itemDrag.start)));
      els.browseBody.style.setProperty("--item-split", `${state.itemSplit}px`);
    } else if (itemDrag.kind === "field") {
      const height = Math.max(48, Math.min(480, Math.round(itemDrag.height + event.clientY - itemDrag.start)));
      state.itemFields[itemDrag.key] = height;
      const box = document.querySelector(`[data-item-field="${itemDrag.key}"]`);
      if (box) box.style.height = `${height}px`;
    }
  });
  document.body.addEventListener("mouseup", () => {
    if (!itemDrag) return;
    state.itemDidDrag = Boolean(itemDrag.moved);
    itemDrag = null;
    saveItemLayout();
    setTimeout(() => { state.itemDidDrag = false; }, 0);
  });
  els.browseFilters.addEventListener("input", (event) => {
    if (event.target.id === "tab-search") applyFilterEvent(event);
  });

  window.FieldLedgerApp = {
    openFromWheel(view) {
      state.compactExpanded = true;
      if (state.status) state.status.compact_expanded = true;
      showView(view).catch((error) => showError(error.message));
    },
    leaveCompactWheel() {
      state.compactExpanded = false;
      if (state.status) {
        state.status.compact_wheel = false;
        state.status.compact_expanded = false;
      }
      if (state.settings) state.settings.compact_wheel = false;
      applyCompactChrome();
    },
  };

  window.FieldLedgerOpenCompactTab = (view) => {
    const name = String(view || "").trim();
    if (!name) return;
    document.body.classList.add("compact-tab-window", "compact-lookup");
    showView(name === "drafts" ? "dashboard" : name).catch((error) => {
      showError(error.message || "Could not open that tab");
    });
  };

  GrabberApi.onReady(() => {
    const tab = compactTabWindow();
    if (tab) document.body.classList.add("compact-tab-window", "compact-lookup");
    refresh().then(() => {
      if (tab) return showView(tab === "drafts" ? "dashboard" : tab);
      return null;
    }).catch((error) => {
      showError(error.message || "Could not read the grabber database");
    });
    window.addEventListener("hashchange", () => {
      const next = compactTabWindow();
      if (next) window.FieldLedgerOpenCompactTab(next);
    });
    setInterval(() => {
      if (!state.status || state.statusDoneAt == null) return;
      const elapsed = Math.floor((Date.now() - state.statusDoneAt) / 1000);
      if (elapsed > 16) return;
      renderFooterStatus();
    }, 1000);
    let polling = false;
    setInterval(() => {
      if (state.busy || state.view !== "items" || state.itemCategory !== "New") return;
      loadBrowse("items", true).catch((error) => setText("footer-status", error.message || "Could not refresh new items"));
    }, 30 * 60 * 1000);
    setInterval(async () => {
      if (polling || document.hidden) return;
      polling = true;
      try {
        const status = await GrabberApi.call("get_status");
        renderStatus(status);
        maybeShowLootNotice(status);
        maybeShowWikiSetupNotice(status);
        if (state.view === "training") await FieldLedgerTraining.refresh(status.revision);
        else if (state.view !== "map" && !state.busy && state.view !== "dashboard" && state.browseRevision !== null && state.browseRevision !== status.revision) {
          await loadBrowse(state.view, true);
        }
        if (window.GrabberTour) GrabberTour.refresh();
      } catch (error) {
        setText("footer-status", error.message || "Could not refresh live data");
      } finally {
        polling = false;
      }
    }, 2000);
  });
})();
