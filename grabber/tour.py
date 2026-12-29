"""Directed tour callouts for the grabber window."""

from __future__ import annotations

from tkinter import BOTH, LEFT, RIGHT, BooleanVar, Button, Canvas, Checkbutton, Frame, Label, Toplevel, X

from grabber.store import player_mode

TOUR_STEPS = (
    {
        "title": "Tour",
        "body": (
            "This tour points at the main parts of the grabber. "
            "Click Next for the next tip, or Previous to go back. "
            "Turn on Auto advance if you want the tips to move on a timer, and Pause when you want more time. "
            "Close or Escape leaves the tour at any time."
        ),
        "tab": None,
        "target": "tour_button",
    },
    {
        "title": "Watch while playing",
        "body": (
            "Leave this checked and keep the window open. "
            "The grabber records map loads, area names, tracker changes, skill XP, loot, failed harvests, combat-log lines, and post-battle loot while you play."
        ),
        "tab": None,
        "target": "watch_check",
    },
    {
        "title": "Read on-screen XP",
        "body": (
            "This reads skill banners, loot popups, and the left combat log. When a battle ends, it also pictures the loot log so post-fight shards such as Sky Shard or Toxic Shard can be saved. "
            "Before the first watch, open Settings in the game, choose Gameplay, and set Loot popup duration to about 1.7 seconds. "
            "The game default is 9.2 seconds."
        ),
        "tab": None,
        "target": "xp_check",
    },
    {
        "title": "Menus",
        "body": (
            "File: Opens the data folder, the harvest spreadsheet, and the readme, checks for updates, and restarts the tool.\n"
            "View: Switches dark mode, Player mode with Journal Mode or Wiki Mode, and Editor mode.\n"
            "Client: Rescans the game files and exports packs.\n"
            "Wiki: Updates page titles, imports wiki records, publishes ready pages, and saves your wiki login.\n"
            "Hotkeys: Lists Screenshot, Item scan, and Pokédex scan. Open one and choose Rebind to set a new shortcut.\n"
            "The window keeps the size and place you last used."
        ),
        "player_body": (
            "File: Opens the data folder, the harvest spreadsheet, and the readme, checks for updates, and restarts the tool.\n"
            "View: Switches dark mode, Player mode with Journal Mode or Wiki Mode, Editor mode, and how long pictures are kept.\n"
            "Client: Rescans the game files and exports packs.\n"
            "Wiki: Updates the wiki page titles and imports wiki records.\n"
            "Hotkeys: Lists Screenshot, Item scan, and Pokédex scan. Open one and choose Rebind to set a new shortcut.\n"
            "The window keeps the size and place you last used."
        ),
        "tab": None,
        "target": "menu_bar",
    },
    {
        "title": "Player and Editor mode",
        "body": (
            "The Editor or Player button at the top right opens Editor Mode, Journal Mode, or Wiki Mode. View on the Dashboard has the same choice. The choice is remembered.\n"
            "Player mode: Opens Journal Mode or Wiki Mode. Keeps new log rows raw, hides confirm and draft tools, and removes log pictures after 1 hour, 1 day, or 3 days, or does not save them.\n"
            "Journal Mode: Shows only items, Pokémon, and moves you have encountered, including hiding starter-pack samples until you meet them. Skills and Crafting stay visible.\n"
            "Wiki Mode: Can show starter, pack, and wiki data you have never seen.\n"
            "Preserve editor photos starts checked, so Player mode leaves pictures saved in Editor mode.\n"
            "Editor mode: Keeps Confirm, Drafts, and Publish wiki changes.\n"
            "Harvest items, battle loot, and Pokémon still show from raw rows in Player mode."
        ),
        "tab": None,
        "target": "view_button",
    },
    {
        "title": "Hide Spoilers",
        "body": (
            "Hide Spoilers starts on. It hides items, Pokémon, and moves you have not encountered yet. Skills and Crafting stay visible. "
            "After you meet one in game, it can stay visible. Journal Mode keeps this on. "
            "Turn it off in Wiki Mode or Editor mode if you want to browse imported data you have not seen."
        ),
        "tab": None,
        "target": "spoiler_button",
    },
    {
        "title": "Publish wiki changes",
        "body": (
            "This button lists ready items, shops, locations, Pokémon, skills, and moves in category boxes. "
            "Check a category to include its pages, or open Show pages to pick individual pages. "
            "Hold back spoilers starts checked, so imported or starter pages you have not encountered stay hidden from the publish list. "
            "Uncheck any page you do not want to send, then publish the checked pages as the signed-in editor."
        ),
        "tab": None,
        "target": "publish_button",
        "editor_only": True,
    },
    {
        "title": "Log tab",
        "body": (
            "The Log tab is the play record. "
            "New harvest, battle, and note rows start as raw. "
            "Location, tracker, and session rows are confirmed when they are saved. A tracker or battle row that attributes a Pokémon to a city, town, shop, or Pokémon Center is rejected, because those places have no natural spawns. A catch name is checked against the last shiny-tracker Pokémon, so a close misspelling is saved as that tracker name. Check for Errors lists suspected log mistakes so you can auto-fix, delete, reject, or leave them unchanged."
        ),
        "player_body": (
            "The Log tab is the play record. "
            "In Player mode, new rows stay raw. "
            "Harvest items, battle loot, and Pokémon still show from those raw rows. A Pokémon row attributed to a city, town, shop, or Pokémon Center is rejected. A catch name is checked against the last shiny-tracker Pokémon, so a close misspelling is saved as that tracker name. Check for Errors lists suspected log mistakes so you can auto-fix, delete, reject, or leave them unchanged."
        ),
        "tab": "Log",
        "target": "tab:Log",
    },
    {
        "title": "Find a log row",
        "body": (
            "Status, Filter, Route, Sort, and Search narrow the list. "
            "Route shows only log rows from that place. "
            "Hide locations keeps place rows out of the list. Hide sessions keeps session rows out of the list. "
            "They are still recorded. Choose location or session in Filter to show them again."
        ),
        "tab": "Log",
        "target": "log_filters",
    },
    {
        "title": "Clean up battles",
        "body": (
            "Clean up battles fills battle zones, recovers missed battle items from saved combat-log pictures, removes bad battle-item rows, and can correct a catch name from the nearby shiny-tracker Pokémon. A later Exp. Points line from the same wild horde stays a wild battle. "
            "Opening the window leaves that cleanup for this button. Watching still cleans up a battle when a new combat-log row is saved, and Rescan client files runs the same cleanup."
        ),
        "tab": "Log",
        "target": "battle_cleanup_button",
    },
    {
        "title": "Edit a location",
        "body": (
            "Right-click a location row and choose Edit. "
            "Pick the correct place from the dropdown, then Save. "
            "The grabber also updates the matching location rows from that same stay, and the later harvest, tracker, and battle rows that took their place from it, until a newer location takes over."
        ),
        "tab": "Log",
        "target": "tree",
    },
    {
        "title": "Review log rows",
        "body": (
            "Confirm, Reject, Mark raw, and Mark user change the selected rows. "
            "You can select more than one row. "
            "Right-click a row to open its picture, edit it, confirm it, mark it raw, mark it user, or delete it. "
            "In Editor mode, a later row that matches one already confirmed is confirmed on its own, and its automatic picture is removed."
        ),
        "tab": "Log",
        "target": "log_actions",
        "editor_only": True,
    },
    {
        "title": "Add a note",
        "body": (
            "Add a note for anything the screen read does not record, such as a shop price or a recipe. "
            "Pick the kind and wiki page, put the fact in Summary, and add the price, quantity, or recipe in Detail."
        ),
        "tab": "Log",
        "target": "note_form",
    },
    {
        "title": "Screenshots",
        "body": (
            "The auto screenshot boxes save a picture when that kind of row is recorded. "
            "Screenshot key takes a picture from anywhere, including while the game is in front. "
            "The default is Shift+~. Clear the box and apply to turn the key off."
        ),
        "player_body": (
            "The auto screenshot boxes save a picture when that kind of row is recorded. "
            "In Player mode, those log pictures are removed after the keep time chosen under View. "
            "Preserve editor photos starts checked, so pictures saved in Editor mode stay. "
            "Item thumbnails stay after the log pictures are removed. "
            "Screenshot key takes a picture from anywhere. The default is Shift+~."
        ),
        "tab": "Log",
        "target": "auto_shot_frame",
    },
    {
        "title": "Items tab",
        "body": (
            "The Items tab lists harvest items, scanned shop items, and starter-pack samples. Hide Spoilers and Journal Mode keep unseen items off this list until you encounter them. "
            "Search finds an item by name, category, wiki page, or description. "
            "Each card shows the thumbnail, name, category, and pills for value, description, review, and wiki status. "
            "Choose an item to see its thumbnail, description, stores, locations, skill unlocks, and harvest XP. "
            "If a base item has no thumbnail and a bronze, silver, or other quality variant does, that picture is copied onto the base item."
        ),
        "tab": "Items",
        "target": "tab:Items",
    },
    {
        "title": "Item scan",
        "body": (
            "Click Item scan, or press Alt+1, then mouse over an item in the bank or inventory. "
            "With a shop open, select one item so the scan can save that store and the buy cost charged there. "
            "Click Stop item scan, or press Alt+1 again, when you are done."
        ),
        "tab": "Items",
        "target": "item_scan_button",
    },
    {
        "title": "Review items",
        "body": (
            "Needs review lists unfinished names or descriptions. "
            "Wiki differs lists pages that no longer match the grabber. "
            "Check for Errors looks at the selected item when you click it. If a misspelled move is found, you can accept a suggestion, decline it, or type the correct word. "
            "After you correct an item, click Save description. Preview wiki page shows the stub beside the current wiki text. "
            "Right-click an item for Add seller, Show in log, Preview wiki page, Check for errors, Check Wiki, Publish to wiki, and Delete."
        ),
        "tab": "Items",
        "target": "item_top",
    },
    {
        "title": "Skills tab",
        "body": (
            "The Skills tab lists skills saved from the in-game Skill Book and starter-pack samples. Skills stay visible because the Skill Book and the official site already list them. "
            "Choose a skill to read its thumbnail, general info, and unlocks. "
            "A Recipe, Crop, Disassemble, or Medicine unlock opens that page on the Crafting tab. Other unlocks still open Items. "
            "Edit general info can also rename the skill. Add unlock saves a Skill Book unlock by hand when a scan missed it, including Dig Sites."
        ),
        "tab": "Skills",
        "target": "tab:Skills",
    },
    {
        "title": "Skill scan",
        "body": (
            "Click Skill scan, open a skill in the game, and show General Info or scroll Unlocks. "
            "Leave the scan on while later unlock rows come into view. "
            "Click Stop skill scan before you add, edit, or delete a saved row."
        ),
        "tab": "Skills",
        "target": "skill_scan_button",
    },
    {
        "title": "Crafting tab",
        "body": (
            "The Crafting tab lists journal recipes and farm plants, plus Skill Book crafting unlocks that are not in that journal list. "
            "Crafting stays visible. Choose a card to see XP, materials, grow time, stages, and quality values. "
            "Value uses the saved Items sell value when that item is already saved. "
            "Click a material, product, or crop to open it on the Items tab."
        ),
        "tab": "Crafting",
        "target": "tab:Crafting",
    },
    {
        "title": "Pokémon tab",
        "body": (
            "The Pokémon tab lists species from the shiny tracker, with the wiki Pokédex number, encounter counts, the routes they were found at, and whether the wiki page matches the grabber. Hide Spoilers and Journal Mode keep unseen Pokémon off this list until you encounter or scan them. Search finds a Pokémon by number, name, route, or wiki page. Click a column heading to sort, including by Pokédex number. Cities, towns, shops, and Pokémon Centers are left out of Routes found. Needs review lists Pokémon with no Pokédex number, or with scanned Pokédex text that looks wrong. Check all entries for errors checks every Pokémon. Check Wiki on the list compares every listed Pokémon with the cached wiki pages and does not download. Check for Errors in the Pokémon panel checks only the selected Pokémon. Show Declined lists declined move spellings for that Pokémon so an accidental decline can be undone. Those checks look for misspelled moves and names, and a misspelled move can be accepted, declined, or typed correctly. "
            "Preview wiki draft sits on the same row as Edit Pokédex. Tracker updates and Log entries open those lists in their own windows. Edit entry sits next to Log entries, above the wild battles. Show in log sits in the Log entries window and opens those tracker and battle rows. Preview wiki draft shows the PokémonBox page the grabber would publish, including previous and next Pokédex links and Evolves from when that scan is saved. "
            "Right-click a Pokémon for Show in Log, Edit Pokédex, Check for errors, Check Wiki, Publish to wiki, and Delete. Check for errors checks only that Pokémon."
        ),
        "tab": "Pokémon",
        "target": "tab:Pokémon",
    },
    {
        "title": "Shunting tab",
        "body": (
            "The Shunting tab lists Pokémon from the shiny tracker with Lifetime, Recent, and Now counts. "
            "Recent encounters are also counted per route. Click a route to show that route's tracker increments, then click an increment to open its log entry. A shunt starts only when you click Start the shunt, then Now counts new encounters until you stop it. "
            "Stop saves that total in Recent, keeping the last 3."
        ),
        "tab": "Shunting",
        "target": "tab:Shunting",
    },
    {
        "title": "Pokédex scan",
        "body": (
            "Client → Import Pokédex from game pack fills stats, moves, and evolutions from the installed game files through #649. "
            "Client → Import items from game pack fills legitimate item names, descriptions, sell values, and sprites. "
            "Client → Import moves from game pack fills move stats and descriptions. "
            "Click Pokédex scan, or press Alt+2, open a Pokémon's details in the game, and switch Stats & Abilities, Moveset, and Evolution. "
            "The scan saves the stats, moves, and evolution. The grabber adds the six scanned base stats for the total. The Pokémon tab lists each of those fields on its own line. Edit Pokédex, or double-click the Pokédex details, to correct a missed or misread field. Check all entries for errors, or Check for Errors, can correct a misspelled move without opening the full editor."
        ),
        "tab": "Pokémon",
        "target": "pokedex_scan_button",
    },
    {
        "title": "Move Sets tab",
        "body": (
            "The Move Sets tab lists described moves imported from the game pack, with type, power, accuracy, PP, and wiki status. Moves with no description are kept in moves-without-descriptions.json. Hide Spoilers and Journal Mode show a move after you encounter a Pokémon that learns it. Wiki → Import from Wiki can fill move details from wiki pages and Pokémon learnsets. "
            "Search, type, and category filters make the list easier to sort before a wiki upload. "
            "Edit move can correct a field after a game change. Check all entries for errors checks every move. "
            "Check for Errors checks only the selected move. Preview wiki page shows the MoveInfobox draft. "
            "Right-click a move for Edit move, Preview wiki page, Check for errors, Check Wiki, Publish to wiki, and Delete."
        ),
        "tab": "Move Sets",
        "target": "tab:Move Sets",
    },
    {
        "title": "Drafts tab",
        "body": (
            "The Drafts tab lists pages the grabber can already name for items, shops, locations, Pokémon, skills, and moves. "
            "Choose a draft to build its wiki text, copy it, or open the matching wiki page. Drafts do not change the wiki by themselves."
        ),
        "tab": "Drafts",
        "target": "tab:Drafts",
        "editor_only": True,
    },
    {
        "title": "Wiki menu",
        "body": (
            "Wiki login saves your bot password on this computer. "
            "Update wiki pages downloads the current titles and checks item and Pokémon pages against the wiki. "
            "Send confirmed logs packs a zip for the wiki admin."
        ),
        "player_body": (
            "Update wiki pages downloads the current titles. "
            "Player mode hides wiki login, publishing, and sending confirmed logs."
        ),
        "tab": None,
        "target": "wiki_button",
    },
    {
        "title": "Status line",
        "body": (
            "The line at the bottom reports scans, saves, and publish progress. "
            "You can start this tour again from Tour, or from Help → Start tour."
        ),
        "player_body": (
            "The line at the bottom reports scans and saves. "
            "You can start this tour again from Tour, or from Help → Start tour."
        ),
        "tab": None,
        "target": "status_label",
    },
)

AUTO_SECONDS = 15
CALLOUT_WIDTH = 520
HOLE_PAD = 6


class TourGuide:
    def __init__(self, app):
        self.app = app
        self.active = False
        self.index = 0
        self.auto = BooleanVar(value=False)
        self.paused = False
        self.remaining = AUTO_SECONDS
        self.overlay: Toplevel | None = None
        self.canvas: Canvas | None = None
        self.callout: Frame | None = None
        self._timer_id: str | None = None
        self._draw_id: str | None = None
        self._configure_id: str | None = None
        self._prev_button: Button | None = None
        self._next_button: Button | None = None
        self._pause_button: Button | None = None

    def start(self) -> None:
        if self.active:
            self.lift()
            return
        self.active = True
        self.steps = tuple(
            step for step in TOUR_STEPS if not (step.get("editor_only") and player_mode(self.app.conn))
        )
        self.index = 0
        self.paused = False
        self.remaining = AUTO_SECONDS
        self._build_overlay()
        self._configure_id = self.app.root.bind("<Configure>", self._on_root_configure, add="+")
        self.show_step(0)

    def stop(self) -> None:
        self.active = False
        self._cancel_timer()
        if self._draw_id is not None:
            try:
                self.app.root.after_cancel(self._draw_id)
            except Exception:
                pass
            self._draw_id = None
        if self._configure_id is not None:
            try:
                self.app.root.unbind("<Configure>", self._configure_id)
            except Exception:
                pass
            self._configure_id = None
        if self.overlay is not None:
            try:
                self.overlay.destroy()
            except Exception:
                pass
        self.overlay = None
        self.canvas = None
        self.callout = None
        if getattr(self.app, "tour", None) is self:
            self.app.tour = None

    def lift(self) -> None:
        if self.overlay is None:
            return
        try:
            self.overlay.lift()
            self.overlay.focus_force()
        except Exception:
            pass

    def refresh(self) -> None:
        if self.active:
            self._schedule_draw()

    def _step_body(self, step) -> str:
        if player_mode(self.app.conn) and step.get("player_body"):
            return step["player_body"]
        return step["body"]

    def show_step(self, index: int) -> None:
        if not self.active:
            return
        self.index = max(0, min(index, len(self.steps) - 1))
        step = self.steps[self.index]
        tab = step.get("tab")
        if tab:
            self.app.select_tab(tab)
        self.remaining = AUTO_SECONDS
        self._schedule_draw()
        self._restart_timer()

    def next_step(self) -> None:
        if self.index >= len(self.steps) - 1:
            self.stop()
            return
        self.show_step(self.index + 1)

    def previous_step(self) -> None:
        if self.index <= 0:
            return
        self.show_step(self.index - 1)

    def toggle_pause(self) -> None:
        if not self.auto.get():
            return
        self.paused = not self.paused
        self._update_controls()
        if self.paused:
            self._cancel_timer()
        else:
            self._restart_timer()

    def _build_overlay(self) -> None:
        colors = self._colors()
        overlay = Toplevel(self.app.root)
        overlay.withdraw()
        overlay.overrideredirect(True)
        overlay.transient(self.app.root)
        overlay.configure(bg=colors["hole"])
        try:
            overlay.attributes("-transparentcolor", colors["hole"])
        except Exception:
            overlay.configure(bg=colors["dim"])
        canvas = Canvas(overlay, highlightthickness=0, bd=0, bg=colors["hole"])
        canvas.pack(fill=BOTH, expand=True)
        callout = Frame(overlay, bg=colors["card"], highlightbackground=colors["accent"], highlightthickness=2, bd=0)
        title = Label(callout, bg=colors["card"], fg=colors["fg"], font=("Segoe UI", 12, "bold"), anchor="w", justify=LEFT)
        title.pack(fill=X, padx=14, pady=(12, 4))
        body = Label(
            callout,
            bg=colors["card"],
            fg=colors["fg"],
            font=("Segoe UI", 10),
            wraplength=CALLOUT_WIDTH - 28,
            justify=LEFT,
            anchor="w",
        )
        body.pack(fill=X, padx=(14, 18), pady=(0, 8))
        meta = Frame(callout, bg=colors["card"])
        meta.pack(fill=X, padx=14, pady=(0, 8))
        step_label = Label(meta, bg=colors["card"], fg=colors["muted"], font=("Segoe UI", 9), anchor="w")
        step_label.pack(side=LEFT)
        timer_label = Label(meta, bg=colors["card"], fg=colors["muted"], font=("Segoe UI", 9), anchor="e")
        timer_label.pack(side=RIGHT)
        auto_row = Frame(callout, bg=colors["card"])
        auto_row.pack(fill=X, padx=14, pady=(0, 8))
        Checkbutton(
            auto_row,
            text="Auto advance",
            variable=self.auto,
            command=self._on_auto_changed,
            bg=colors["card"],
            fg=colors["fg"],
            selectcolor=colors["card"],
            activebackground=colors["card"],
            activeforeground=colors["fg"],
            highlightthickness=0,
        ).pack(side=LEFT)
        buttons = Frame(callout, bg=colors["card"])
        buttons.pack(fill=X, padx=14, pady=(0, 12))
        prev_button = Button(buttons, text="Previous", command=self.previous_step, width=8)
        prev_button.pack(side=LEFT)
        next_button = Button(buttons, text="Next", command=self.next_step, width=8)
        next_button.pack(side=LEFT, padx=(6, 0))
        pause_button = Button(buttons, text="Pause", command=self.toggle_pause, width=8)
        pause_button.pack(side=LEFT, padx=(6, 0))
        close = Button(buttons, text="Close", command=self.stop, width=8)
        close.pack(side=RIGHT)
        self.overlay = overlay
        self.canvas = canvas
        self.callout = callout
        self._title_label = title
        self._body_label = body
        self._step_label = step_label
        self._timer_label = timer_label
        self._prev_button = prev_button
        self._next_button = next_button
        self._pause_button = pause_button
        self._close_button = close
        self._button_row = buttons
        self._auto_check = auto_row.winfo_children()[0]
        for widget in (overlay, canvas, callout, title, body, step_label, timer_label):
            widget.bind("<Escape>", lambda _event: self.stop())
            widget.bind("<Right>", lambda _event: self.next_step())
            widget.bind("<Left>", lambda _event: self.previous_step())
            widget.bind("<space>", lambda _event: self.toggle_pause())
        overlay.bind("<Escape>", lambda _event: self.stop())
        self._place_overlay()
        overlay.deiconify()
        overlay.lift()

    def _colors(self) -> dict[str, str]:
        if self.app.dark_mode.get():
            return {
                "hole": "#010203",
                "dim": "#000000",
                "card": "#1C1C1C",
                "fg": "#F5F5F5",
                "muted": "#C8C8C8",
                "accent": "#F0C14A",
                "button": "#2A2A2A",
            }
        return {
            "hole": "#010203",
            "dim": "#202020",
            "card": "#FFF8E8",
            "fg": "#1A1A1A",
            "muted": "#444444",
            "accent": "#C48A00",
            "button": "#F0F0F0",
        }

    def _apply_callout_theme(self) -> None:
        if self.callout is None:
            return
        colors = self._colors()
        self.callout.configure(bg=colors["card"], highlightbackground=colors["accent"])
        for widget in (
            self._title_label,
            self._body_label,
            self._step_label,
            self._timer_label,
        ):
            widget.configure(bg=colors["card"], fg=colors["fg"] if widget in {self._title_label, self._body_label} else colors["muted"])
        self._auto_check.configure(
            bg=colors["card"],
            fg=colors["fg"],
            selectcolor=colors["card"],
            activebackground=colors["card"],
            activeforeground=colors["fg"],
        )
        for child in self.callout.winfo_children():
            if isinstance(child, Frame):
                child.configure(bg=colors["card"])
        for button in self._button_row.winfo_children():
            button.configure(
                bg=colors["button"],
                fg=colors["fg"],
                activebackground=colors["accent"],
                activeforeground=colors["fg"],
            )

    def _fit_callout_text(self, call_w: int) -> int:
        if self.callout is None:
            return 160
        self.callout.place(width=call_w)
        self.callout.update_idletasks()
        label_w = self._body_label.winfo_width()
        if label_w < 40:
            label_w = max(call_w - 48, 200)
        wrap = max(label_w - 8, 160)
        self._title_label.configure(wraplength=wrap)
        self._body_label.configure(wraplength=wrap)
        self.callout.update_idletasks()
        return max(self.callout.winfo_reqheight(), 160)

    def _place_overlay(self) -> None:
        if self.overlay is None:
            return
        root = self.app.root
        root.update_idletasks()
        width = max(root.winfo_width(), 1)
        height = max(root.winfo_height(), 1)
        self.overlay.geometry(f"{width}x{height}+{root.winfo_rootx()}+{root.winfo_rooty()}")

    def _on_root_configure(self, event) -> None:
        if not self.active or event.widget is not self.app.root:
            return
        self._schedule_draw()

    def _schedule_draw(self) -> None:
        if self._draw_id is not None:
            try:
                self.app.root.after_cancel(self._draw_id)
            except Exception:
                pass
        self._draw_id = self.app.root.after(30, self._draw_step)

    def _draw_step(self) -> None:
        self._draw_id = None
        if not self.active or self.overlay is None or self.canvas is None or self.callout is None:
            return
        self._place_overlay()
        self._apply_callout_theme()
        colors = self._colors()
        step = self.steps[self.index]
        self._title_label.configure(text=step["title"])
        self._body_label.configure(text=self._step_body(step))
        self._step_label.configure(text=f"Tip {self.index + 1} of {len(self.steps)}")
        self._update_controls()
        self.overlay.update_idletasks()
        width = max(self.overlay.winfo_width(), 1)
        height = max(self.overlay.winfo_height(), 1)
        hole = self._target_box(step["target"], width, height)
        self.canvas.delete("all")
        self.canvas.configure(bg=colors["hole"], width=width, height=height)
        self._draw_dim(width, height, hole, colors)
        if hole is not None:
            x, y, w, h = hole
            self.canvas.create_rectangle(x, y, x + w, y + h, outline=colors["accent"], width=3)
        call_w = min(CALLOUT_WIDTH, max(width - 24, 280))
        call_h = self._fit_callout_text(call_w)
        call_x, call_y = self._callout_position(hole, width, height, call_w, call_h)
        self.callout.place(x=call_x, y=call_y, width=call_w, height=call_h)
        call_h = self._fit_callout_text(call_w)
        call_x, call_y = self._callout_position(hole, width, height, call_w, call_h)
        self.callout.place(x=call_x, y=call_y, width=call_w, height=call_h)
        if hole is not None:
            self._draw_arrow(hole, call_x, call_y, call_w, call_h, colors["accent"])

    def _draw_dim(self, width: int, height: int, hole, colors: dict[str, str]) -> None:
        if self.canvas is None:
            return
        if hole is None:
            self.canvas.create_rectangle(0, 0, width, height, fill=colors["dim"], stipple="gray50", outline="")
            return
        x, y, w, h = hole
        x2 = x + w
        y2 = y + h
        self.canvas.create_rectangle(0, 0, width, y, fill=colors["dim"], stipple="gray50", outline="")
        self.canvas.create_rectangle(0, y2, width, height, fill=colors["dim"], stipple="gray50", outline="")
        self.canvas.create_rectangle(0, y, x, y2, fill=colors["dim"], stipple="gray50", outline="")
        self.canvas.create_rectangle(x2, y, width, y2, fill=colors["dim"], stipple="gray50", outline="")

    def _draw_arrow(self, hole, call_x: int, call_y: int, call_w: int, call_h: int, color: str) -> None:
        if self.canvas is None:
            return
        hx, hy, hw, hh = hole
        hole_cx = hx + hw / 2
        hole_cy = hy + hh / 2
        call_cx = call_x + call_w / 2
        call_cy = call_y + call_h / 2
        if call_y >= hy + hh:
            start = (call_cx, call_y)
            end = (hole_cx, hy + hh)
        elif call_y + call_h <= hy:
            start = (call_cx, call_y + call_h)
            end = (hole_cx, hy)
        elif call_x >= hx + hw:
            start = (call_x, call_cy)
            end = (hx + hw, hole_cy)
        else:
            start = (call_x + call_w, call_cy)
            end = (hx, hole_cy)
        self.canvas.create_line(*start, *end, fill=color, width=3, arrow="last", arrowshape=(12, 14, 5))

    def _callout_position(self, hole, width: int, height: int, call_w: int, call_h: int) -> tuple[int, int]:
        margin = 12
        if hole is None:
            return max(margin, (width - call_w) // 2), max(margin, (height - call_h) // 2)
        x, y, w, h = hole
        below = y + h + 16
        above = y - call_h - 16
        if below + call_h <= height - margin:
            call_y = below
        elif above >= margin:
            call_y = above
        else:
            call_y = min(max(margin, y), max(margin, height - call_h - margin))
        call_x = x + (w // 2) - (call_w // 2)
        if call_x + call_w > width - margin and x > call_w + 16:
            call_x = x - call_w - 16
            call_y = min(max(margin, y), max(margin, height - call_h - margin))
        elif call_x < margin and x + w + call_w + 16 < width:
            call_x = x + w + 16
            call_y = min(max(margin, y), max(margin, height - call_h - margin))
        call_x = min(max(margin, call_x), max(margin, width - call_w - margin))
        call_y = min(max(margin, call_y), max(margin, height - call_h - margin))
        return call_x, call_y

    def _target_box(self, target: str, width: int, height: int):
        if target.startswith("tab:"):
            box = self._tab_box(target.split(":", 1)[1])
        else:
            widget = self.app.tour_target(target)
            box = self._widget_box(widget)
        if box is None:
            return None
        x, y, w, h = box
        x = max(0, x - HOLE_PAD)
        y = max(0, y - HOLE_PAD)
        w = min(width - x, w + HOLE_PAD * 2)
        h = min(height - y, h + HOLE_PAD * 2)
        if w < 8 or h < 8:
            return None
        return x, y, w, h

    def _widget_box(self, widget):
        if widget is None or self.overlay is None:
            return None
        try:
            if not widget.winfo_ismapped():
                return None
            widget.update_idletasks()
            x = widget.winfo_rootx() - self.overlay.winfo_rootx()
            y = widget.winfo_rooty() - self.overlay.winfo_rooty()
            return x, y, max(widget.winfo_width(), 1), max(widget.winfo_height(), 1)
        except Exception:
            return None

    def _tab_box(self, title: str):
        notebook = self.app.notebook
        if self.overlay is None:
            return None
        try:
            notebook.update_idletasks()
            found: list[int] = []
            scan_y = 8
            for x in range(2, max(notebook.winfo_width(), 2), 2):
                try:
                    index = notebook.index(f"@{x},{scan_y}")
                except Exception:
                    continue
                if notebook.tab(index, "text") == title:
                    found.append(x)
            if not found:
                return None
            left = found[0]
            right = found[-1]
            bottom = scan_y
            for y in range(1, 48):
                try:
                    index = notebook.index(f"@{left + 4},{y}")
                except Exception:
                    break
                if notebook.tab(index, "text") == title:
                    bottom = y
            x = notebook.winfo_rootx() - self.overlay.winfo_rootx() + left
            y = notebook.winfo_rooty() - self.overlay.winfo_rooty()
            return x, y, max(right - left + 2, 24), max(bottom + 2, 18)
        except Exception:
            return None

    def _update_controls(self) -> None:
        if self._prev_button is None or self._next_button is None or self._pause_button is None:
            return
        self._prev_button.configure(state="normal" if self.index > 0 else "disabled")
        last = self.index >= len(self.steps) - 1
        self._next_button.configure(text="Finish" if last else "Next")
        auto_on = bool(self.auto.get())
        self._pause_button.configure(
            state="normal" if auto_on else "disabled",
            text="Resume" if self.paused else "Pause",
        )
        if not auto_on:
            self._timer_label.configure(text="")
        elif self.paused:
            self._timer_label.configure(text="Paused")
        else:
            self._timer_label.configure(text=f"Next in {self.remaining}s")

    def _on_auto_changed(self) -> None:
        self.paused = False
        self.remaining = AUTO_SECONDS
        self._update_controls()
        if self.auto.get():
            self._restart_timer()
        else:
            self._cancel_timer()

    def _restart_timer(self) -> None:
        self._cancel_timer()
        if not self.active or not self.auto.get() or self.paused:
            self._update_controls()
            return
        self._timer_id = self.app.root.after(1000, self._tick)

    def _tick(self) -> None:
        self._timer_id = None
        if not self.active or not self.auto.get() or self.paused:
            return
        self.remaining -= 1
        if self.remaining <= 0:
            self.next_step()
            return
        self._update_controls()
        self._timer_id = self.app.root.after(1000, self._tick)

    def _cancel_timer(self) -> None:
        if self._timer_id is None:
            return
        try:
            self.app.root.after_cancel(self._timer_id)
        except Exception:
            pass
        self._timer_id = None
