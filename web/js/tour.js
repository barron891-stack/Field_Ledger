(function () {
  const AUTO_SECONDS = 15;

  const STEPS = [
    {
      title: "Tour",
      body: "This tour points at the main parts of Field Ledger. Compact Wheel next to Tour turns the compact wheel on. Click Next for the next tip, or Previous to go back. Turn on Auto advance if you want the tips to move on a timer, and Pause when you want more time. Close or Escape leaves the tour at any time.",
      target: "#tour-pill",
    },
    {
      title: "Watch while playing",
      body: "Leave this on and keep the window open. The grabber records map loads, area names, tracker changes, skill XP, loot, failed harvests, combat-log lines, and post-battle loot while you play.",
      target: "#watch-pill",
    },
    {
      title: "Read on-screen XP",
      body: "This reads skill banners, loot popups, and the left combat log. When a battle ends, it also pictures the loot log so post-fight shards such as Sky Shard or Toxic Shard can be saved. Before the first watch, open Settings in the game, choose Gameplay, and set Loot popup duration to about 1.7 seconds. The game default is 9.2 seconds.",
      view: "dashboard",
      setup: "client",
      setupItem: "xp",
      target: "[data-setup-item='xp']",
    },
    {
      title: "Dashboard",
      body: "The Dashboard holds File, View, Client, Wiki, and Hotkeys. File opens the data folder, the harvest spreadsheet, and the readme, checks for updates, and restarts the tool. View switches Player mode with Journal Mode or Wiki Mode, Editor mode, and Compact Wheel. The Compact Wheel button next to Tour turns it on. Compact Wheel leaves a small wheel above the game. A slice opens a small searchable window of that tab beside the wheel, without editing or drafting tools, and Off asks for a smaller Confirm Off before Compact Wheel turns off and the full window comes back. Client starts the tour, rescans the client files, and exports packs. Wiki updates page titles, imports wiki records, publishes ready pages, and saves your wiki login. Hotkeys lists Screenshot, Item scan, and Pokédex scan. The window keeps the size, place, and maximized state you last used.",
      playerBody: "The Dashboard holds File, View, Client, Wiki, and Hotkeys. File opens the data folder, the harvest spreadsheet, and the readme, checks for updates, and restarts the tool. View switches Player mode with Journal Mode or Wiki Mode, Editor mode, Compact Wheel, and how long pictures are kept. The Compact Wheel button next to Tour turns it on. Compact Wheel leaves a small wheel above the game. A slice opens a small searchable window of that tab beside the wheel, without editing or drafting tools, and Off asks for a smaller Confirm Off before Compact Wheel turns off and the full window comes back. Client starts the tour, rescans the client files, and exports packs. Wiki updates the wiki page titles and imports wiki records. Hotkeys lists Screenshot, Item scan, and Pokédex scan. The window keeps the size, place, and maximized state you last used.",
      view: "dashboard",
      target: "#setup-pills",
    },
    {
      title: "Player and Editor mode",
      body: "The Editor or Player button at the top right opens a popup for Editor Mode, Journal Mode, or Wiki Mode. View on the Dashboard has the same choice. The choice is remembered. Player mode opens Journal Mode or Wiki Mode, keeps new log rows raw, hides confirm and draft tools, Wiki login, and Wiki logout, sets Log Status to all, and removes log pictures after 1 hour, 1 day, or 3 days, or does not save them. Journal Mode shows only items and Pokémon you have encountered, including hiding starter-pack samples until you meet them. Skills, Crafting, Move Sets, and Abilities stay visible. Wiki Mode can show starter, pack, and wiki data you have never seen. Preserve editor photos starts checked, so Player mode leaves pictures saved in Editor mode. Editor mode keeps Confirm, Drafts, and Publish wiki changes. Harvest items, battle loot, and Pokémon still show from raw rows in Player mode.",
      target: "#mode-pill",
    },
    {
      title: "Hide Spoilers",
      body: "Hide Spoilers starts on. It hides items and Pokémon you have not encountered yet on the Items and Pokémon tabs. Other tabs stay visible. After you meet one in game, it can stay visible. Journal Mode keeps this on. Turn it off in Wiki Mode or Editor mode if you want to browse imported data you have not seen.",
      target: "#spoiler-pill",
    },
    {
      title: "Publish wiki changes",
      body: "Publish lists ready items, shops, locations, Pokémon, skills, and moves in category boxes. Check a category to include its pages, or open Show pages to pick individual pages. Hold back spoilers starts checked, so imported or starter pages you have not encountered stay hidden from the publish list. View checked pages shows the wiki text that would be published, and you can edit or merge that text before publishing the checked pages as the signed-in editor. A custom skill article, such as Smelting, is left unchanged. The Skills list can gain saved icons and keeps the wiki status, including TBD and SPECULATED.",
      target: "#publish-pill",
      editorOnly: true,
    },
    {
      title: "Log tab",
      body: "The Log tab is the play record. New harvest, battle, and note rows start as raw. Location, tracker, and session rows are confirmed when they are saved. A tracker or battle row that attributes a Pokémon to a city, town, shop, or Pokémon Center is rejected, because those places have no natural spawns. A catch name is checked against the last shiny-tracker Pokémon, so a close misspelling is saved as that tracker name. Check for Errors lists suspected log mistakes so you can auto-fix, delete, reject, or leave them unchanged.",
      playerBody: "The Log tab is the play record. In Player mode, new rows stay raw. Harvest items, battle loot, and Pokémon still show from those raw rows. A Pokémon row attributed to a city, town, shop, or Pokémon Center is rejected. A catch name is checked against the last shiny-tracker Pokémon, so a close misspelling is saved as that tracker name. Check for Errors lists suspected log mistakes so you can auto-fix, delete, reject, or leave them unchanged.",
      view: "logs",
      target: "#nav button[data-view='logs']",
    },
    {
      title: "Find a log row",
      body: "Status, Filter, Route, Sort, and Search narrow the list. Route shows only log rows from that place. Search updates the list as you type and keeps the search box ready for the next letter. Player mode sets Status to all. Hide locations keeps place rows out of the list. Hide sessions keeps session rows out of the list. They are still recorded. Choose location or session in Filter to show them again.",
      view: "logs",
      target: "#browse-filters",
    },
    {
      title: "Clean up battles",
      body: "Clean up battles fills battle zones, recovers missed battle items from saved combat-log pictures, removes bad battle-item rows, and can correct a catch name from the nearby shiny-tracker Pokémon. Opening the window leaves that cleanup for this button. Watching still cleans up a battle when a new combat-log row is saved, and Rescan client files runs the same cleanup.",
      view: "logs",
      target: "[data-run='clean_up_battles']",
    },
    {
      title: "Edit a location",
      body: "Right-click a location row and choose Edit. Pick the correct place, then Save. The grabber also updates the matching location rows from that same stay, and the later harvest, tracker, and battle rows that took their place from it, until a newer location takes over.",
      view: "logs",
      target: "#browse-grid",
    },
    {
      title: "Review log rows",
      body: "Confirm, Reject, Mark raw, and Mark user change the selected rows. You can select more than one row with Ctrl or Shift. Right-click a row to open its picture, edit it, confirm it, reject it, mark it raw, mark it user, or delete it. In Editor mode, a later row that matches one already confirmed is confirmed on its own, and its automatic picture is removed.",
      view: "logs",
      target: "#browse-detail",
      editorOnly: true,
    },
    {
      title: "Add a note",
      body: "Add a note for anything the screen read does not record, such as a shop price or a recipe. Pick the kind and wiki page, put the fact in Summary, and add the price, quantity, or recipe in Detail.",
      view: "logs",
      target: "[data-open-note]",
    },
    {
      title: "Screenshots",
      body: "Add note also holds the auto screenshot boxes. Those boxes save a picture when that kind of row is recorded. The Screenshot hotkey takes a picture from anywhere, including while the game is in front. The default is Shift+~.",
      playerBody: "Add note also holds the auto screenshot boxes. Those boxes save a picture when that kind of row is recorded. In Player mode, those log pictures are removed after the keep time chosen under View. Preserve editor photos starts checked, so pictures saved in Editor mode stay. Item thumbnails stay after the log pictures are removed. The Screenshot hotkey takes a picture from anywhere. The default is Shift+~.",
      view: "logs",
      target: "[data-open-note]",
    },
    {
      title: "Items tab",
      body: "The Items tab lists harvest items, scanned shop items, and starter-pack samples. Hide Spoilers and Journal Mode keep unseen items off this list until you encounter them. Search finds an item by name, category, wiki page, or description. New lists items first seen in your own play in the last 6 hours. Each card shows the thumbnail, name, category, and pills for value, description, review, and wiki status. Choose an item to see its thumbnail, description, stores, and locations.",
      view: "items",
      target: "#nav button[data-view='items']",
    },
    {
      title: "Item scan",
      body: "Click Item scan, or press Alt+1, then mouse over an item in the bank or inventory. With a shop open, select one item so the scan can save that store and the buy cost charged there. Click Stop item scan, or press Alt+1 again, when you are done.",
      view: "items",
      target: "[data-scan='item']",
    },
    {
      title: "Review items",
      body: "Needs review lists unfinished names or descriptions. Wiki differs lists pages that no longer match the grabber. Check for Errors looks at the selected item. Wiki refreshes that one page and shows the draft beside the current wiki text, with Publish to wiki inside. After you correct or rename an item, click Save. Right-click an item for Add seller, Show in log, Preview wiki page, Check for errors, Check Wiki, Publish to wiki, and Delete.",
      playerBody: "Needs review lists unfinished names or descriptions. Wiki differs lists pages that no longer match the grabber. Check for Errors looks at the selected item. Wiki refreshes that one page and shows the draft beside the current wiki text. After you correct or rename an item, click Save. Right-click an item for Add seller, Show in log, Preview wiki page, Check for errors, Check Wiki, and Delete.",
      view: "items",
      target: "#browse-filters",
    },
    {
      title: "Skills tab",
      body: "The Skills tab lists skills saved from the in-game Skill Book and starter-pack samples. Skills stay visible because the Skill Book and the official site already list them. Choose a skill to read its thumbnail, general info, and unlocks. A Recipe, Crop, Disassemble, or Medicine unlock opens that page on the Crafting tab. Other unlocks still open Items. Edit can also rename the skill. Add unlock saves a Skill Book unlock by hand when a scan missed it. Right-click a skill for Edit general info, Add unlock, and Delete skill. Right-click an unlock for Add unlock, Edit, Open recipe or Open item, and Delete.",
      playerBody: "The Skills tab lists skills saved from the in-game Skill Book and starter-pack samples. Skills stay visible because the Skill Book and the official site already list them. Choose a skill to read its thumbnail, general info, and unlocks. A Recipe, Crop, Disassemble, or Medicine unlock opens Crafting. Other unlocks still open Items. Right-click an unlock to Open recipe or Open item.",
      view: "skills",
      target: "#nav button[data-view='skills']",
    },
    {
      title: "Skill scan",
      body: "Click Skill scan, open a skill in the game, and show General Info or scroll Unlocks. Leave the scan on while later unlock rows come into view. Click Stop skill scan before you add, edit, or delete a saved row.",
      view: "skills",
      target: "[data-scan='skill']",
    },
    {
      title: "Crafting tab",
      body: "The Crafting tab lists journal recipes and farm plants, plus Skill Book crafting unlocks that are not in that journal list. Crafting stays visible. Choose a card to see XP, materials, grow time, stages, and quality values. Value uses the saved Items sell value when that item is already saved. Click a material, product, or crop to open it on the Items tab. Skill, Show, and Search stay as you left them when you choose another card.",
      view: "crafting",
      target: "#nav button[data-view='crafting']",
    },
    {
      title: "Pokémon tab",
      body: "The Pokémon tab lists species from the shiny tracker, with the Pokédex number, encounter counts, routes, and wiki status. Hide Spoilers and Journal Mode keep unseen Pokémon off this list until you encounter or scan them. Search finds a Pokémon by number, name, type, category, description, route, spawn method, time, notes, review, or wiki status. Sort and Reverse sort are remembered. Cities, towns, shops, and Pokémon Centers are left out of logged routes. A Pokémon whose play route was removed keeps that missing route off the card, and opening it shows No route logged. The selected Pokémon summary shows review reasons and the wiki compare. Locations is one table of journal spawns and play routes. (AJ) marks The Adventurer's Journal. (FL) marks Field Ledger logs. Notes stay on this computer and can be added, edited, or deleted. Check all checks every Pokémon for errors and compares them with the cached wiki pages. Check for Errors (with Show Declined) and Wiki (with Publish to wiki) are at the top of the selected Pokémon. History opens Log entries, Tracker updates, and Wild battles, with Edit entry under Log entries. Right-click a Pokémon for Edit Pokédex, Check for errors, Check Wiki, Publish to wiki, and Delete.",
      playerBody: "The Pokémon tab lists species from the shiny tracker, with the Pokédex number, encounter counts, routes, and wiki status. Hide Spoilers and Journal Mode keep unseen Pokémon off this list until you encounter or scan them. Search finds a Pokémon by number, name, type, category, description, route, spawn method, time, notes, review, or wiki status. Sort and Reverse sort are remembered. Cities, towns, shops, and Pokémon Centers are left out of logged routes. A Pokémon whose play route was removed keeps that missing route off the card, and opening it shows No route logged. The selected Pokémon summary shows review reasons and the wiki compare. Locations is one table of journal spawns and play routes. (AJ) marks The Adventurer's Journal. (FL) marks Field Ledger logs. Notes stay on this computer and can be added, edited, or deleted. Check all checks every Pokémon for errors and compares them with the cached wiki pages. Check for Errors (with Show Declined) and Wiki are at the top of the selected Pokémon. History opens Log entries, Tracker updates, and Wild battles, with Edit entry under Log entries. Right-click a Pokémon for Check for errors and Check Wiki.",
      view: "pokemon",
      target: "#nav button[data-view='pokemon']",
    },
    {
      title: "Training tab",
      body: "The Training tab helps you level a Pokémon. Pick one you've battled with or caught, or search for any other. Field Ledger reads its level from the battle screen and from level-up notices in the battle log. For older battles it estimates the level from the EXP earned, marked with ~. Change lets you enter the level yourself, and later battles keep it current. Set a target level to see how many fights each opponent level takes, the best areas from your logged battles, and which opponents suit solo fighting or power training, where you lead with the trainee and switch to a stronger Pokémon. The tab also shows stats, abilities, evolutions, moves used in battle, and upcoming level-up moves.",
      view: "training",
      target: "#nav button[data-view='training']",
    },
    {
      title: "Map tab",
      body: "The Map tab shows Johto with the explored area cut out of the fog. Drag to move, scroll to zoom, and click a marker or colored encounter zone for details. Search finds an NPC, place, Pokémon, or one of your notes. Layer buttons hide marker types, and the time and blockage filters hide markers that are not available. Double-click an entrance to go inside, then use Back to return. Click a shop clerk to see that store's inventory. Add note places a marker on your map. Open it, write the Note field, and Save. Those notes stay on this computer. Add marker lets you pick a blockage, harvestable tree, or ore from the list and click the map to drop it. Those markers stay on this computer. Trace area lets you pick a place that has no zone yet and click the map to outline it. Those traces stay on this computer.",
      view: "map",
      target: "#nav button[data-view='map']",
    },
    {
      title: "Shunting tab",
      body: "The Shunting tab lists Pokémon from the shiny tracker with Lifetime, Recent, and Now counts. Recent encounters are also counted per route. Encounters with no saved route stay off the card pills and still show as No route logged when that Pokémon is opened. Click a route to show that route's tracker increments, then click an increment to open its log entry. The list keeps the last 10 increments visible, and Show full log opens the rest. A shunt starts only when you click Start the shunt, then Now counts new encounters until you stop it. Stop saves that total in Recent, keeping the last 3, unless the hunt had no encounters.",
      view: "shunting",
      target: "#nav button[data-view='shunting']",
    },
    {
      title: "Pokédex scan",
      body: "Click Pokédex scan, or press Alt+2, open a Pokémon's details in the game, and switch Stats & Abilities, Moveset, and Evolution. The scan saves the stats, moves, and evolution. Wiki → Import from Wiki can also fill Pokémon records.",
      view: "pokemon",
      target: "[data-scan='pokedex']",
    },
    {
      title: "Move Sets tab",
      body: "The Move Sets tab lists saved moves. Each card shows type, category, power, priority, and wiki status. Search matches name, identifier, type, category, description, wiki page, review, and wiki status. Sort and Reverse sort are remembered. The selected move shows Priority, Contact, Target, the wiki line, review reasons, and Saved values differ when the imported values changed. Check all is on the list. Check for Errors and Wiki are on the selected move. Wiki refreshes the comparison and holds Publish to wiki. Edit move can correct a field, and Use imported values restores the imported values. Right-click a move for Edit move, Preview wiki page, Check for errors, Check Wiki, Publish to wiki, and Delete.",
      playerBody: "The Move Sets tab lists saved moves. Each card shows type, category, power, priority, and wiki status. Search matches name, identifier, type, category, description, wiki page, review, and wiki status. Sort and Reverse sort are remembered. The selected move shows Priority, Contact, Target, the wiki line, review reasons, and Saved values differ when the imported values changed. Check all is on the list. Check for Errors and Wiki are on the selected move. Wiki refreshes the comparison. Edit move can correct a field, and Use imported values restores the imported values. Right-click a move for Edit move, Preview wiki page, Check for errors, Check Wiki, and Delete.",
      view: "moves",
      target: "#nav button[data-view='moves']",
    },
    {
      title: "Abilities tab",
      body: "The Abilities tab lists ability names from the Pokédex. Sort can order the list by name or by how many Pokémon have the ability. Search matches the ability name, description, and effect. Boost encounters keeps abilities whose Generation 7 text raises encounter rate. Choose an ability to read its Generation 7 text and the Pokémon that have it.",
      view: "abilities",
      target: "#nav button[data-view='abilities']",
    },
    {
      title: "Drafts tab",
      body: "The Drafts tab lists pages the grabber can already name for items, shops, locations, Pokémon, skills, and moves. Choose a draft to build its wiki text, copy it, compare it with the current wiki text, or open the matching wiki page. Drafts do not change the wiki by themselves.",
      view: "drafts",
      target: "#nav button[data-view='drafts']",
      editorOnly: true,
    },
    {
      title: "Wiki",
      body: "Wiki login saves your bot password on this computer. Open bot passwords opens the Fandom page where that password is created. Update wiki pages downloads the current titles and checks item, Pokémon, and move pages against the wiki. Import from Wiki fills the catalogs. Send confirmed logs packs a zip for the wiki admin. Copy email copies the wiki admin address.",
      playerBody: "Update wiki pages downloads the current titles. Import from Wiki fills the catalogs. Player mode hides wiki login, wiki logout, publishing, and sending confirmed logs.",
      view: "dashboard",
      setup: "wiki",
      target: "#setup-pills button[data-setup='wiki']",
    },
    {
      title: "Status line",
      body: "The line at the bottom reports scans, saves, and publish progress. You can start this tour again from Tour at the top, or from Client → Start tour.",
      playerBody: "The line at the bottom reports scans and saves. You can start this tour again from Tour at the top, or from Client → Start tour.",
      target: "#footer-status",
    },
  ];

  const tour = {
    active: false,
    index: 0,
    auto: false,
    paused: false,
    remaining: AUTO_SECONDS,
    steps: STEPS,
    timer: null,
    hooks: null,
  };

  function ensureOverlay() {
    let overlay = document.getElementById("tour-overlay");
    if (overlay) return overlay;
    overlay = document.createElement("div");
    overlay.id = "tour-overlay";
    overlay.hidden = true;
    overlay.innerHTML = `
      <div class="tour-dim" data-tour-dim="top"></div>
      <div class="tour-dim" data-tour-dim="left"></div>
      <div class="tour-dim" data-tour-dim="right"></div>
      <div class="tour-dim" data-tour-dim="bottom"></div>
      <div class="tour-hole" id="tour-hole"></div>
      <div class="tour-callout" id="tour-callout">
        <p class="tour-kicker" id="tour-count"></p>
        <h2 id="tour-title"></h2>
        <p class="body" id="tour-body"></p>
        <label class="filter-check"><input id="tour-auto" type="checkbox"> Auto advance</label>
        <div class="action-row">
          <button type="button" data-tour="prev">Previous</button>
          <button type="button" class="primary" data-tour="next">Next</button>
          <button type="button" data-tour="pause">Pause</button>
          <button type="button" data-tour="close">Close</button>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);
    overlay.addEventListener("click", (event) => {
      const action = event.target.closest("[data-tour]");
      if (!action) return;
      if (action.dataset.tour === "prev") previous();
      if (action.dataset.tour === "next") next();
      if (action.dataset.tour === "pause") togglePause();
      if (action.dataset.tour === "close") stop();
    });
    overlay.addEventListener("change", (event) => {
      if (event.target.id !== "tour-auto") return;
      tour.auto = Boolean(event.target.checked);
      tour.paused = false;
      tour.remaining = AUTO_SECONDS;
      schedule();
      paintControls();
    });
    return overlay;
  }

  function playerMode() {
    return Boolean(tour.hooks && tour.hooks.playerMode && tour.hooks.playerMode());
  }

  function visibleSteps() {
    return STEPS.filter((step) => !(step.editorOnly && playerMode()));
  }

  function stepBody(step) {
    if (playerMode() && step.playerBody) return step.playerBody;
    return step.body;
  }

  function clearTimer() {
    if (tour.timer) {
      clearInterval(tour.timer);
      tour.timer = null;
    }
  }

  function schedule() {
    clearTimer();
    if (!tour.active || !tour.auto || tour.paused) return;
    tour.timer = setInterval(() => {
      if (!tour.active || tour.paused) return;
      tour.remaining -= 1;
      if (tour.remaining <= 0) {
        if (tour.index >= tour.steps.length - 1) stop();
        else next();
        return;
      }
      paintControls();
    }, 1000);
  }

  function paintControls() {
    const count = document.getElementById("tour-count");
    const nextButton = document.querySelector("#tour-callout [data-tour='next']");
    const pauseButton = document.querySelector("#tour-callout [data-tour='pause']");
    const prevButton = document.querySelector("#tour-callout [data-tour='prev']");
    if (!count || !nextButton || !pauseButton || !prevButton) return;
    const last = tour.index >= tour.steps.length - 1;
    let label = `Tip ${tour.index + 1} of ${tour.steps.length}`;
    if (tour.auto && tour.paused) label += " · Paused";
    else if (tour.auto) label += ` · Next in ${tour.remaining}s`;
    count.textContent = label;
    nextButton.textContent = last ? "Finish" : "Next";
    pauseButton.textContent = tour.paused ? "Resume" : "Pause";
    pauseButton.hidden = !tour.auto;
    prevButton.disabled = tour.index === 0;
  }

  function placeOverlay(target) {
    const hole = document.getElementById("tour-hole");
    const callout = document.getElementById("tour-callout");
    const dims = {
      top: document.querySelector("[data-tour-dim='top']"),
      left: document.querySelector("[data-tour-dim='left']"),
      right: document.querySelector("[data-tour-dim='right']"),
      bottom: document.querySelector("[data-tour-dim='bottom']"),
    };
    const pad = 6;
    const rect = target
      ? target.getBoundingClientRect()
      : { top: 24, left: 24, width: 0, height: 0, right: 24, bottom: 24 };
    const top = Math.max(0, rect.top - pad);
    const left = Math.max(0, rect.left - pad);
    const right = Math.min(window.innerWidth, rect.right + pad);
    const bottom = Math.min(window.innerHeight, rect.bottom + pad);
    hole.style.top = `${top}px`;
    hole.style.left = `${left}px`;
    hole.style.width = `${Math.max(0, right - left)}px`;
    hole.style.height = `${Math.max(0, bottom - top)}px`;
    dims.top.style.cssText = `top:0;left:0;right:0;height:${top}px`;
    dims.bottom.style.cssText = `top:${bottom}px;left:0;right:0;bottom:0`;
    dims.left.style.cssText = `top:${top}px;left:0;width:${left}px;height:${Math.max(0, bottom - top)}px`;
    dims.right.style.cssText = `top:${top}px;left:${right}px;right:0;height:${Math.max(0, bottom - top)}px`;
    const calloutWidth = Math.min(520, window.innerWidth - 32);
    callout.style.width = `${calloutWidth}px`;
    let calloutTop = bottom + 12;
    if (calloutTop + callout.offsetHeight > window.innerHeight - 12) {
      calloutTop = Math.max(12, top - callout.offsetHeight - 12);
    }
    let calloutLeft = Math.min(Math.max(12, left), window.innerWidth - calloutWidth - 12);
    callout.style.top = `${calloutTop}px`;
    callout.style.left = `${calloutLeft}px`;
  }

  async function showStep(index) {
    if (!tour.active) return;
    tour.index = Math.max(0, Math.min(index, tour.steps.length - 1));
    tour.remaining = AUTO_SECONDS;
    const step = tour.steps[tour.index];
    if (tour.hooks && tour.hooks.prepare) await tour.hooks.prepare(step);
    if (!tour.active) return;
    const target = step.target ? document.querySelector(step.target) : null;
    if (target && target.scrollIntoView) target.scrollIntoView({ block: "nearest", inline: "nearest" });
    document.getElementById("tour-title").textContent = step.title;
    document.getElementById("tour-body").textContent = stepBody(step);
    const auto = document.getElementById("tour-auto");
    if (auto) auto.checked = tour.auto;
    paintControls();
    placeOverlay(target);
    schedule();
  }

  function previous() {
    if (tour.index > 0) showStep(tour.index - 1);
  }

  function next() {
    if (tour.index >= tour.steps.length - 1) {
      stop();
      return;
    }
    showStep(tour.index + 1);
  }

  function togglePause() {
    if (!tour.auto) return;
    tour.paused = !tour.paused;
    if (!tour.paused && tour.remaining <= 0) tour.remaining = AUTO_SECONDS;
    paintControls();
    schedule();
  }

  async function start(hooks) {
    tour.hooks = hooks || {};
    if (tour.active) {
      showStep(tour.index);
      return;
    }
    tour.active = true;
    tour.steps = visibleSteps();
    tour.index = 0;
    tour.paused = false;
    tour.auto = false;
    tour.remaining = AUTO_SECONDS;
    const overlay = ensureOverlay();
    overlay.hidden = false;
    await showStep(0);
  }

  function stop() {
    tour.active = false;
    clearTimer();
    const overlay = document.getElementById("tour-overlay");
    if (overlay) overlay.hidden = true;
  }

  function refresh() {
    if (!tour.active) return;
    const step = tour.steps[tour.index];
    const target = step && step.target ? document.querySelector(step.target) : null;
    placeOverlay(target);
  }

  document.addEventListener("keydown", (event) => {
    if (!tour.active) return;
    if (event.key === "Escape") {
      event.preventDefault();
      stop();
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      next();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      previous();
    } else if (event.key === " ") {
      event.preventDefault();
      togglePause();
    }
  });

  window.addEventListener("resize", refresh);

  window.GrabberTour = { start, stop, refresh, active: () => tour.active };
})();
