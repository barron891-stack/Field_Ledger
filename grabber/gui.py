"""Small review window for log facts and notes taken while playing."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from tkinter import END, BOTH, LEFT, Menu, RIGHT, VERTICAL, X, Y, StringVar, Tk, ttk, messagebox

from grabber.export import export_packs
from grabber.hotkey import DEFAULT_SCREENSHOT_HOTKEY, GlobalHotkey, parse_hotkey
from grabber.ingest import client_root, scan_logs, watch_once
from grabber.screenshot import capture, capture_for_events
from grabber.store import (
    auto_screenshot_kinds,
    connect,
    get_setting,
    counts,
    insert_event,
    list_events,
    set_auto_screenshot_kinds,
    set_setting,
    set_status,
    utc_now,
)
from grabber.xp_watch import XpWatch, attach_loot, fill_xp, store_xp
from grabber.wiki_index import (
    align_subjects,
    canonical_title,
    category_names,
    groups_for,
    load_pages,
    refresh_pages,
    title_index,
    titles_in_group,
)

KINDS = ("encounter", "loot", "craft", "xp", "shop", "note")
AUTO_SHOTS = (
    ("location", "Map load"),
    ("tracker", "Shiny tracker"),
    ("encounter", "Encounter"),
    ("loot", "Loot"),
    ("craft", "Craft"),
    ("xp", "XP"),
    ("shop", "Shop"),
    ("note", "Note"),
)


class GrabberApp:
    def __init__(self, root: Tk, db_path: Path, out_dir: Path, client: Path | None):
        self.root = root
        self.db_path = db_path
        self.out_dir = out_dir
        self.client = client_root(client)
        self.conn = connect(db_path)
        self.watching = StringVar(value="1")
        self.status_filter = StringVar(value="all")
        self.kind_var = StringVar(value="loot")
        self.category_var = StringVar(value="All pages")
        self.subject_var = StringVar()
        self.summary_var = StringVar()
        self.detail_var = StringVar()
        self.shot_var = StringVar(value="0")
        self.page_hint_var = StringVar()
        self.status_var = StringVar()
        self.pages: list[tuple[str, list[str]]] = []
        self.index: dict[str, str] = {}
        self.hotkey: GlobalHotkey | None = None
        self._shot_busy = False
        self._closing = False
        self.xp_watch = XpWatch()
        self.xp_var = StringVar(value=get_setting(self.conn, "watch_xp", "1"))

        root.title("PokéForce wiki grabber")
        root.geometry("1040x820")
        self._build()
        self._start_hotkey()
        self._load_cached_pages()
        if not self.pages:
            root.after(300, self.download_pages)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._arm_watch()

    def _build(self) -> None:
        menu = Menu(self.root)
        self.root.config(menu=menu)
        file_menu = Menu(menu, tearoff=0)
        menu.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Open data folder", command=self._open_data_folder)

        bar = ttk.Frame(self.root, padding=8)
        bar.pack(fill=X)
        ttk.Button(bar, text="Rescan client files", command=self.rescan).pack(side=LEFT)
        ttk.Checkbutton(
            bar, text="Watch while playing", variable=self.watching, onvalue="1", offvalue="0", command=self._arm_watch
        ).pack(side=LEFT, padx=8)
        ttk.Checkbutton(
            bar, text="Read on-screen XP", variable=self.xp_var, onvalue="1", offvalue="0", command=self._toggle_xp
        ).pack(side=LEFT)
        ttk.Button(bar, text="Export packs", command=self.export).pack(side=LEFT)
        ttk.Button(bar, text="Update wiki pages", command=self.download_pages).pack(side=LEFT, padx=(8, 0))
        ttk.Label(bar, text="Show").pack(side=LEFT, padx=(16, 4))
        filt = ttk.Combobox(bar, textvariable=self.status_filter, values=("all", "confirmed", "raw", "rejected"), width=12, state="readonly")
        filt.pack(side=LEFT)
        filt.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

        body = ttk.Frame(self.root, padding=(8, 0, 8, 8))
        body.pack(fill=BOTH, expand=True)
        columns = ("status", "patch", "kind", "subject", "wiki", "summary")
        self.tree = ttk.Treeview(body, columns=columns, show="headings", selectmode="extended")
        headings = {
            "status": ("Status", 80),
            "patch": ("Patch", 140),
            "kind": ("Kind", 80),
            "subject": ("Wiki page", 180),
            "wiki": ("On wiki", 70),
            "summary": ("Summary", 400),
        }
        for key, (label, width) in headings.items():
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, stretch=key == "summary")
        scroll = ttk.Scrollbar(body, orient=VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill=Y)
        self.tree.bind("<<TreeviewSelect>>", self._fill_from_selection)

        actions = ttk.Frame(self.root, padding=(8, 0, 8, 4))
        actions.pack(fill=X)
        ttk.Button(actions, text="Confirm", command=lambda: self._mark("confirmed")).pack(side=LEFT)
        ttk.Button(actions, text="Reject", command=lambda: self._mark("rejected")).pack(side=LEFT, padx=6)
        ttk.Button(actions, text="Mark raw", command=lambda: self._mark("raw")).pack(side=LEFT)

        form = ttk.LabelFrame(self.root, text="Add a note from the game", padding=8)
        form.pack(fill=X, padx=8, pady=(0, 8))
        ttk.Label(form, text="Kind").grid(row=0, column=0, sticky="w")
        kind_box = ttk.Combobox(form, textvariable=self.kind_var, values=KINDS, width=12, state="readonly")
        kind_box.grid(row=0, column=1, sticky="w")
        kind_box.bind("<<ComboboxSelected>>", self._apply_kind_category)
        ttk.Label(form, text="Category").grid(row=0, column=2, sticky="w", padx=(12, 4))
        self.category_box = ttk.Combobox(form, textvariable=self.category_var, width=24, state="readonly")
        self.category_box.grid(row=0, column=3, sticky="w")
        self.category_box.bind("<<ComboboxSelected>>", self._on_category)
        ttk.Label(form, text="Wiki page").grid(row=0, column=4, sticky="w", padx=(12, 4))
        self.page_box = ttk.Combobox(form, textvariable=self.subject_var, width=36)
        self.page_box.grid(row=0, column=5, sticky="we")
        self.page_box.bind("<KeyRelease>", self._on_page_key)
        self.page_box.bind("<<ComboboxSelected>>", lambda _event: self._update_hint())
        ttk.Label(form, text="Summary").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(form, textvariable=self.summary_var).grid(row=1, column=1, columnspan=5, sticky="we", pady=(6, 0))
        ttk.Label(form, text="Detail").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(form, textvariable=self.detail_var).grid(row=2, column=1, columnspan=5, sticky="we", pady=(6, 0))
        ttk.Checkbutton(form, text="Save a screenshot with this note", variable=self.shot_var, onvalue="1", offvalue="0").grid(
            row=3, column=1, columnspan=2, sticky="w", pady=(6, 0)
        )
        ttk.Label(form, textvariable=self.page_hint_var).grid(row=3, column=3, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Button(form, text="Add note", command=self.add_note).grid(row=3, column=5, sticky="e", pady=(6, 0))
        form.columnconfigure(5, weight=1)

        auto = ttk.LabelFrame(self.root, text="Auto screenshot when this is recorded", padding=8)
        auto.pack(fill=X, padx=8, pady=(0, 8))
        saved = auto_screenshot_kinds(self.conn)
        self.auto_vars = {}
        for kind, label in AUTO_SHOTS:
            var = StringVar(value="1" if kind in saved else "0")
            self.auto_vars[kind] = var
            ttk.Checkbutton(auto, text=label, variable=var, onvalue="1", offvalue="0", command=self._save_auto).pack(
                side=LEFT, padx=(0, 8)
            )
        hotkey_row = ttk.Frame(auto)
        hotkey_row.pack(fill=X, pady=(8, 0))
        ttk.Label(hotkey_row, text="Screenshot key").pack(side=LEFT)
        self.hotkey_var = StringVar(value=get_setting(self.conn, "screenshot_hotkey", DEFAULT_SCREENSHOT_HOTKEY))
        ttk.Entry(hotkey_row, textvariable=self.hotkey_var, width=18).pack(side=LEFT, padx=(8, 8))
        ttk.Button(hotkey_row, text="Apply key", command=self._apply_hotkey).pack(side=LEFT)
        ttk.Label(hotkey_row, text="Default is Shift+~ . Clear the box and apply to turn it off.").pack(side=LEFT, padx=(8, 0))

        ttk.Label(self.root, textvariable=self.status_var, padding=(8, 0, 8, 8)).pack(fill=X)

    def _open_data_folder(self) -> None:
        folder = self.db_path.parent
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "screenshots").mkdir(exist_ok=True)
        os.startfile(folder)

    def selected_ids(self) -> list[int]:
        return [int(item) for item in self.tree.selection()]

    def refresh(self) -> None:
        chosen = self.status_filter.get()
        rows = list_events(self.conn, None if chosen == "all" else chosen)
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            on_wiki = "yes" if row["subject"].casefold() in self.index else "no"
            self.tree.insert(
                "",
                END,
                iid=str(row["id"]),
                values=(row["status"], row["patch"], row["kind"], row["subject"], on_wiki, row["summary"]),
            )
        tally = counts(self.conn)
        self.status_var.set(
            f"{tally.get('events', 0)} stored facts  ·  client {self.client}  ·  db {self.db_path}"
        )

    def rescan(self) -> None:
        try:
            added = scan_logs(self.conn, self.client, from_start=True)
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Rescan failed", str(exc))
            return
        self.refresh()
        self.status_var.set(f"Rescan stored {added} new or updated facts.")

    def export(self) -> None:
        paths = export_packs(self.conn, self.out_dir)
        self.status_var.set(f"Wrote {len(paths)} files to {self.out_dir}")
        messagebox.showinfo("Export", f"Wrote packs to\n{self.out_dir}")

    def _mark(self, status: str) -> None:
        ids = self.selected_ids()
        if not ids:
            return
        set_status(self.conn, ids, status)
        self.conn.commit()
        self.refresh()

    def add_note(self) -> None:
        subject = canonical_title(self.subject_var.get(), self.index)
        summary = self.summary_var.get().strip()
        if not subject or not summary:
            messagebox.showwarning("Need a page and a summary", "Enter the wiki page title and what you saw.")
            return
        evidence = None
        kind = self.kind_var.get()
        if self.shot_var.get() == "1" or self.auto_vars.get(kind, StringVar(value="0")).get() == "1":
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            dest = self.db_path.parent / "screenshots" / f"{stamp}-{kind}.png"
            try:
                capture(dest)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Screenshot failed", str(exc))
                return
            evidence = str(dest)
        detail = self.detail_var.get().strip()
        fields = {"detail": detail} if detail else {}
        if evidence:
            fields["screenshot"] = evidence
        insert_event(
            self.conn,
            patch="2026-12 public test",
            session_file=None,
            kind=kind,
            subject=subject,
            summary=summary,
            fields=fields,
            evidence=evidence,
            status="confirmed",
            fingerprint=f"manual:{utc_now()}:{subject}:{summary}",
        )
        self.conn.commit()
        self.subject_var.set(subject)
        self.summary_var.set("")
        self.detail_var.set("")
        self.shot_var.set("0")
        self._update_hint()
        self.refresh()

    def _load_cached_pages(self) -> None:
        self.pages = load_pages(self.conn)
        self.index = title_index(self.conn)
        names = category_names(self.pages) if self.pages else ["All pages"]
        self.category_box["values"] = names
        if self.category_var.get() not in names:
            self.category_var.set("All pages")
        self._on_category()
        self.refresh()

    def download_pages(self) -> None:
        self.status_var.set("Downloading the wiki page list...")
        self.root.update_idletasks()
        try:
            count = refresh_pages(self.conn)
            aligned = align_subjects(self.conn)
            self.conn.commit()
        except Exception as exc:  # noqa: BLE001 - show the failure in the window
            messagebox.showerror("Wiki page list", str(exc))
            return
        self._load_cached_pages()
        self.status_var.set(f"Cached {count} wiki pages. Updated {aligned} notes to those titles.")

    def _on_category(self, _event=None) -> None:
        self.page_box["values"] = titles_in_group(self.pages, self.category_var.get())
        self._update_hint()

    def _on_page_key(self, _event=None) -> None:
        typed = self.subject_var.get().strip().casefold()
        titles = titles_in_group(self.pages, self.category_var.get())
        if typed:
            titles = [title for title in titles if typed in title.casefold()]
        self.page_box["values"] = titles
        self._update_hint()

    def _apply_kind_category(self, _event=None) -> None:
        hints = {
            "encounter": ("pokédex", "pokedex", "pokémon", "pokemon"),
            "shop": ("shop inventories", "item"),
            "loot": ("item",),
            "craft": ("item", "skill"),
            "xp": ("skill",),
        }
        names = list(self.category_box["values"])
        for hint in hints.get(self.kind_var.get(), ()):
            for name in names:
                if hint in name.casefold():
                    self.category_var.set(name)
                    self._on_category()
                    return

    def _category_for(self, title: str) -> str:
        folded = title.casefold()
        for page, categories in self.pages:
            if page.casefold() != folded:
                continue
            groups = groups_for(page, categories)
            for preferred in (
                "Shop Inventories",
                "Towns",
                "Routes",
                "Locations",
                "Gyms",
                "Game Mechanics",
                "Skills",
                "Items",
                "Pokémon and other pages",
            ):
                if preferred in groups:
                    return preferred
            return groups[0]
        return "All pages"

    def _fill_from_selection(self, _event=None) -> None:
        ids = self.selected_ids()
        if len(ids) != 1:
            return
        row = self.conn.execute("SELECT kind, subject FROM events WHERE id = ?", (ids[0],)).fetchone()
        if row is None:
            return
        self.category_var.set(self._category_for(row["subject"]))
        self._on_category()
        self.subject_var.set(self.index.get(row["subject"].casefold(), row["subject"]))
        if row["kind"] == "tracker":
            self.kind_var.set("encounter")
        elif row["kind"] in KINDS:
            self.kind_var.set(row["kind"])
        self._update_hint()

    def _update_hint(self) -> None:
        title = self.subject_var.get().strip()
        if not title:
            self.page_hint_var.set("")
            return
        if not self.index:
            self.page_hint_var.set("Wiki page list is not loaded yet.")
            return
        if title.casefold() in self.index:
            self.page_hint_var.set("This page exists on the wiki.")
        else:
            self.page_hint_var.set("No wiki page with this title yet. The note is still saved.")

    def _toggle_xp(self) -> None:
        set_setting(self.conn, "watch_xp", self.xp_var.get())
        self._sync_xp_watch()

    def _sync_xp_watch(self) -> None:
        if self.watching.get() == "1" and self.xp_var.get() == "1":
            self.xp_watch.start()
        else:
            self.xp_watch.stop()

    def _arm_watch(self) -> None:
        self._sync_xp_watch()
        if self.watching.get() == "1":
            self.root.after(1500, self._poll)

    def _poll(self) -> None:
        if self.watching.get() != "1":
            return
        try:
            new_ids = watch_once(self.conn, self.client)
            taken, error = capture_for_events(self.conn, new_ids, self.db_path.parent / "screenshots")
        except Exception as exc:  # noqa: BLE001
            self.status_var.set(f"Watch error: {exc}")
            self.root.after(4000, self._poll)
            return
        xp_notes = []
        for kind, *payload in self.xp_watch.drain():
            if kind == "error":
                xp_notes.append(f"XP read error: {payload[0]}")
                continue
            parsed, images = payload
            folder = self.db_path.parent / "screenshots"
            if kind == "xp_loot":
                stored = attach_loot(self.conn, parsed, images, folder)
            elif kind == "xp_fill":
                stored = fill_xp(self.conn, parsed, images, folder)
            else:
                stored = store_xp(self.conn, parsed, images, folder, self.index)
            if stored:
                xp_notes.append(parsed["summary"])
        if new_ids or taken or error or xp_notes:
            self.refresh()
            message = f"Watch added {len(new_ids)} facts."
            if taken:
                message += f" Saved {taken} screenshot(s)."
            if error:
                message += f" Screenshot error: {error}"
            if xp_notes:
                message = xp_notes[-1]
            self.status_var.set(message)
        self.root.after(2000, self._poll)

    def _save_auto(self) -> None:
        kinds = {kind for kind, var in self.auto_vars.items() if var.get() == "1"}
        set_auto_screenshot_kinds(self.conn, kinds)

    def _apply_hotkey(self) -> None:
        binding = self.hotkey_var.get().strip()
        try:
            parse_hotkey(binding)
        except ValueError as exc:
            messagebox.showerror("Screenshot key", str(exc))
            return
        set_setting(self.conn, "screenshot_hotkey", binding)
        self._start_hotkey()
        if binding:
            self.status_var.set(f"Screenshot key is {binding}.")
        else:
            self.status_var.set("Screenshot key is off.")

    def _start_hotkey(self) -> None:
        if self.hotkey is not None:
            self.hotkey.stop()
            self.hotkey = None
        binding = self.hotkey_var.get().strip()
        if not binding:
            return
        self.hotkey = GlobalHotkey(
            binding,
            lambda: self.root.after(0, self._hotkey_screenshot),
            lambda message: self.root.after(0, lambda: self.status_var.set(message)),
        )
        self.hotkey.start()

    def _hotkey_screenshot(self) -> None:
        if self._shot_busy or self._closing:
            return
        self._shot_busy = True
        try:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            dest = self.db_path.parent / "screenshots" / f"{stamp}-hotkey.png"
            capture(dest)
            typed = canonical_title(self.subject_var.get(), self.index).strip()
            subject = typed or "Screenshot"
            insert_event(
                self.conn,
                patch="2026-12 public test",
                session_file=None,
                kind="note",
                subject=subject,
                summary="Hotkey screenshot",
                fields={"screenshot": str(dest)},
                evidence=str(dest),
                status="confirmed",
                fingerprint=f"hotkey:{stamp}",
            )
            self.conn.commit()
            self.refresh()
            self.status_var.set(f"Saved screenshot for {subject}.")
        except Exception as exc:  # noqa: BLE001
            self.status_var.set(f"Screenshot failed: {exc}")
        finally:
            self._shot_busy = False

    def close(self) -> None:
        self._closing = True
        self.watching.set("0")
        self.xp_watch.stop()
        if self.hotkey is not None:
            self.hotkey.stop()
            self.hotkey = None
        self.conn.close()
        self.root.destroy()


def run_gui(db_path: Path, out_dir: Path, client: Path | None) -> None:
    root = Tk()
    GrabberApp(root, db_path, out_dir, client)
    root.mainloop()
