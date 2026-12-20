# PokéForce wiki grabber

Reads your own PokéForce client and turns play into local notes you can hand to an editor. The grabber does not publish wiki edits. Confirmed logs can be sent to the wiki admin.

It uses files the game already writes:

- `logs\*.log` — each time the client loads a map, and a count of capture rooms versus other battle rooms
- `encounter_tracker_*.json` — the in-game shiny tracker (species, encounter counts, chain, shinies)

While the window is open it can also read the game window: area names, skill XP banners, loot popups, failed-harvest sentences, the left combat log, item tooltips, and the selected shop item during an item scan. A shop scan saves that store and the buy cost charged there. Crafting recipes and extra shop notes can still be added by hand. The default client folder is `%APPDATA%\Godot\app_userdata\game-client` for the Windows account that is signed in.

## Install

Download [PokeForceWikiGrabberSetup.exe](https://github.com/barron891-stack/PokeForce_Grabber/raw/master/release/PokeForceWikiGrabberSetup.exe) from this repository, or from the [latest GitHub release](https://github.com/barron891-stack/PokeForce_Grabber/releases/latest). On another Windows computer, run that installer. It does not need Python. It installs for the current user, adds a Start menu shortcut, and can add a desktop shortcut. Open **PokeForce Wiki Grabber** from the Start menu or the desktop. Windows 10 or later is required, because the grabber uses Windows OCR and the Godot client folder.

The installed app keeps its database, pictures, and exports in `%LOCALAPPDATA%\PokeForce Wiki Grabber\`. Uninstalling the app leaves that folder in place.

When the window opens, the grabber checks GitHub for a newer installer. If one is there, it shows a notice and can open the download. **File → Check for updates** runs that check again. The grabber does not install the new copy by itself. Download `PokeForceWikiGrabberSetup.exe` and run it.

The first time the installed app opens on an empty database, it loads a starter pack of Pokémon and items that have already been found. Those samples fill the Pokémon and Items tabs. They do not add log rows, encounter counts, or pictures from someone else's play. After that, your own finds are added on top.

To rebuild the installer from this folder, install PyInstaller and Inno Setup 6, then run `packaging\build.ps1`. That rebuild also refreshes the starter pack from the local database when `data\grabber.sqlite` is present, and writes `release\version.json` from the grabber version. Bump that version before a rebuild you want other people to notice.

## Run

```powershell
python grabber.py
python grabber.py scan
python grabber.py pages
python grabber.py export
python grabber.py send
python grabber.py watch
```

`python grabber.py` opens the review window. `scan` reads the logs and the shiny tracker from the start, tags each species tracker row with the route it was found at, and removes tracker rows whose only place is a Johto map load. `pages` downloads the wiki page list. `export` writes the markdown packs and the harvest spreadsheet. `send` packs confirmed rows and opens an email to the wiki admin at `BarronDevWorks@gmail.com`. `watch` keeps reading new log lines, the tracker, and the game window until you stop it with Ctrl+C.

Optional flags: `--client` for the game-client folder, `--db` for the SQLite file, and `--out` for the export folder. `send` also accepts `--name` for the name on the email.

## Review window

The window has a **Log** tab, an **Items** tab, and a **Pokémon** tab.

**Watch while playing** starts checked each time the window opens. Leave the window open. New map loads, area names, tracker changes, skill XP, loot, failed harvests, and combat-log lines show up on their own. Opening the window reads new log lines, fills missing harvest and tracker locations, and removes tracker rows whose only place is a Johto map load. Use **Rescan client files** to read the older logs and the tracker again from the start. That rescan also fills tracker locations and removes those Johto-only tracker rows.

**Read on-screen XP** starts checked, and the choice is remembered. Turn it off to stop reading skill banners, loot, and the combat log. Area names still record while **Watch while playing** is on. If another window is actually on top of part of the game, that covered part is skipped until the game is visible again. The grabber can sit behind the game. Editing a row does not create a new combat-log entry from the edit window.

**Status** can show raw, User, confirmed, rejected, or all rows. The first time the window opens, it shows raw rows when any are waiting, otherwise all rows. Later choices are remembered. **Filter** can show one kind, such as XP or location, or one skill, such as Foraging or Mining. **Search** narrows the list by status, kind, wiki page, and summary. **Hide locations** keeps location rows out of the list. They are still recorded. Choosing **location** in Filter shows them again. The hide choice is remembered.

**Confirm**, **Reject**, **Mark raw**, and **Mark user** change the selected rows. You can select more than one row. Right-click a row to open its picture, edit it, confirm it, or delete it. A harvest row can have a banner picture, an action picture, and a loot picture. The Delete key also deletes the selected rows, after a confirmation.

**File → Open data folder** opens `data\`. **File → Open spreadsheet** and **Open spreadsheet** rewrite the harvest workbook, then open it. **Send confirmed logs** and **File → Send confirmed logs** open the send window for the wiki admin. **File → Check for updates** asks GitHub whether a newer installer is published.

## What gets recorded while you play

Location rows are confirmed automatically. A banner picture used to read the area name is discarded after the row is saved. If you want a picture of a place later, take one yourself with the screenshot key.

`Client loaded Azalea Market` means that map was opened. The first named area in a session is stored as `In Violet City`. A later change is stored as `Entered Violet City`. That name is matched to the wiki's town, route, and location pages. A named map such as Union Cave also writes `Entered Union Cave` when the cave does not show an area banner. A map load can still say Johto overworld for outdoor routes. These lines record where you went. They do not list items for sale or what spawns there.

The shiny tracker records species, lifetime encounters, session encounters, chain, and shinies. Shiny-log lines are stored too. Tracker rows are confirmed automatically, and no picture is kept. Each species tracker row is tagged with the place from the previous area line, such as `Entered Route 32` or `Entered Union Cave`. A Johto map load does not name a route. A species tracker row whose only place is that Johto line is removed. The in-game encounter tracker remains the source to check if a logged count looks wrong. Battle rows, session counts, and notes start as raw.

**Read on-screen XP** records every skill popup, whatever the skill and whatever the amount. The top popup names the skill and the XP. The bottom-right popup names the item. Every loot line from the same action is kept, such as "You mined 1 Tumblestone." and "You mined 1 Stone." Missing spaces are restored, so `You gather3xNomel Berry.` is stored as `You gather 3 x Nomel Berry.` One harvest makes one row while that banner is up. A loot popup left over from the previous harvest is not attached to the next one. Loot with no XP gain is left out.

A failed harvest can show a sentence where the loot popup usually appears. A readable sentence is saved with the XP. A box that starts with `Tip:` is skipped. Garbled text from a faded popup is skipped as well. If the XP banner is read and the loot popup is missed, the XP row can still be saved. Check that row before you confirm it.

The left combat log can record a catch, the Exp. Points a Pokémon gained, and an item taken in that fight. Those lines are not in the client log file. A battle row can keep a picture of the full left combat log while the row is raw. A battle XP row with a matching shiny-tracker update is a wild battle. A battle XP row with no tracker update is a trainer battle. One fight can name more than one wild Pokémon. A horde line such as `A wild horde appeared!` is not treated as a species. Each Exp. Points line is kept, even when the same Pokémon gains the same amount twice. While that combat log is still open, the battle row and its picture are updated as later lines appear. Items show in that same combat log, such as `Ursaring stole Spinarak's Silk!` Ability lines such as `Ekans's Intimidate!` and stat lines such as `Ursaring's Speed fell!` are not items. A combat-log picture that is actually the grabber window is left out, so editing a row does not add a gibberish item. Each battle summary also names the zone, such as `Ursaring gained 589 Exp. Points. Wild battle: Butterfree. Union Cave.` Opening the window, rescanning, and watching while you play fill that zone from the place you were in.

## Review and pictures

New harvest, battle, session, and note rows start as raw. Location and tracker rows are confirmed when they are saved. Review a raw row before you treat it as ready. Confirming a row marks it ready and removes that row's automatic pictures to save space. Hotkey screenshots stay saved, including after that row is confirmed.

A screenshot you take with the screenshot key is saved as **User**. Those rows stay out of the raw list, and their pictures are kept. Use **Mark user** if you want another row filed the same way.

Right-click **Edit** to change the wiki page and summary. A harvest row can also change XP, level, the failure note, and the loot lines. A battle row edits the wiki page and summary. The spreadsheet updates when you save, confirm, or delete.

## Items

The **Items** tab reads raw and confirmed harvests, so a newly logged harvest item appears before you confirm it. Battle loot appears there only after that battle row is confirmed. A starter pack can also list items that were already found, with their pictures, notes, and places. The top of the tab shows how many items have been seen. A category or missing-info filter also shows how many of those items are listed. Choose an item from the dropdown, or from the list. The list shows category, sell value, buy cost, stores, harvest count, average XP, whether a thumbnail and description are saved, and the wiki page. Drag a column edge to change that column's width. The width stays until you change it again, and a horizontal scrollbar appears when the columns are wider than the list. Click a column heading to sort by that column, and click it again to reverse the sort. The Category dropdown shows every item in the chosen category, including items that list that category with another one, such as Farming, Cooking. The Buy column shows the shop price when every scanned store matches, or `varies` when the stores charge different prices. The Stores column lists each scanned store with the buy cost from that store, such as `Silph Co Department Store (200)`. Drag the border between the item list and the selected item to give either side more room. That split is remembered the next time the window opens. The selected-item panel scrolls, so the text stays readable when the window is not fullscreen. Drag the bar under Description, Sold at, Locations found, Harvest XP, or Log entries to make that box taller or shorter. Those heights are remembered the next time the window opens. **Show only items missing a thumbnail or description** hides items that already have both. The harvest spreadsheet still lists confirmed XP only.

For the selected item the tab shows:

- the thumbnail, category, sell value, and description saved for that item
- the wiki page, such as Woodcutting for Rowan Log
- **Sold at**, with every store the item was scanned at and the buy cost from that store
- every location the item was found at
- each raw or confirmed harvest, with XP, quantity, location, and time
- total XP and average XP
- the log rows that recorded that item

**Item name** and **Rename** change a saved item name. Use that when a scan cut off part of the name, such as `lnc` for Zinc. If the new name is already on the Items tab, Rename asks before it merges the two. Rename also updates the harvest and battle rows that used the old name. **Delete** removes the selected item after asking if you are sure. If that item has connected harvest or battle rows, those log entries are deleted too. **Log entries** lists those harvest and battle rows. **Show in log** and **Edit entry** sit at the top of the selected item, next to **Set picture** and **Clear picture**. **Show in log** opens the Log tab on those rows. **Edit entry**, or a double-click on a log entry or harvest, opens that row so you can correct it. An item saved only from an item scan has no log row.

Sell value is the tooltip `Value`. Buy cost is the shop price, and it can differ by store. Poke Ball can be 200 at Silph Co Department Store and 100 at another shop. Each store keeps its own price.

When a harvest loot picture is saved, the grabber crops the item sprite from that popup. The first loot of an item becomes its thumbnail if the item does not already have one. That icon is saved in `data\item_thumbs\` and stays after the harvest row is confirmed and its loot picture is removed. You can replace that picture later with **Set picture**. A picture you set yourself is kept. **Clear picture** removes it. **Save description** stores the category, sell value, description, and wiki page. Harvest locations come from the place you were in, such as `Entered Route 32` or a Union Cave map load. That location is also written onto the harvest row.

**Item scan** starts only when you click it on the Items tab. While it is on, mouse over an item in the bank or inventory. The grabber finds that tooltip wherever the bank or inventory window is on screen, then saves the thumbnail, description, category, and sell value, and adds the item to the tab if it was not listed yet. An empty description, category, or sell value is filled from the tooltip. A picture you set yourself is kept.

With a shop open, click one item so its picture, buy cost, and description are showing. The scan finds the shop window wherever it is on screen and reads that selected item only, including a row below the first item. It does not read the rest of the shop list. The scan saves that store and the buy cost charged there. Scanning the same item at another store adds that store and keeps the earlier ones, even when the prices differ. Scanning the same store again updates that store's price. The Violet Silph shop is saved as Silph Co Department Store, Azalea Market is saved as Azalea Farmers Market, and Violet Market is saved under that wiki store name. The shop scan reads short item names such as HP Up, and a shop title that is not a known store is left unsaved so the scan can try again. A shop picture is saved only when the item has no thumbnail yet. If a shop read misses, leave that item selected and the scan tries again. Click **Stop item scan** to turn it off.

Confirmed harvests no longer keep their loot pictures, so an item that was confirmed earlier gets its thumbnail from the next harvest that still has a loot picture. Opening the window also fills missing thumbnails from loot pictures that are still saved. Confirming or deleting a harvest does not delete the item icon.

## Pokémon

The **Pokémon** tab reads raw and confirmed species rows from the shiny tracker. A starter pack can also list Pokémon and routes that were already found, with encounter counts left at 0 until you meet them yourself. The top of the tab shows how many Pokémon have been seen. Choose a Pokémon from the dropdown, or from the list. The list shows the Pokémon, its lifetime encounters, and the routes it was found at. Tracker rows with no encounters yet, shiny-log lines, and tracker rows with no named route stay off this tab.

For the selected Pokémon the tab shows:

- the lifetime encounter count and how many routes it was found at
- every named route it was found at
- each tracker update, with route, lifetime encounters, chain, shinies, and time
- wild battles tied to that Pokémon, with your Pokémon, Exp. Points, the wild opponents, route, and time
- items stolen or dropped by that Pokémon in battle
- the log rows that recorded that Pokémon

**Show in log** and **Edit entry** sit under the selected Pokémon summary. **Show in log** opens the Log tab on those tracker and battle rows. **Edit entry**, or a double-click on a log entry, tracker update, wild battle, or battle item, opens that row so you can correct the zone or delete a bad entry. A starter-pack Pokémon with no log rows of your own has nothing to open.

Drag the bar under Routes found, Tracker updates, Wild battles, Battle items, or Log entries to make that box taller or shorter. Those heights are remembered the next time the window opens. The selected Pokémon panel scrolls, so a taller box stays reachable.

Routes come from the place you were in, such as `Entered Route 32` or `Entered Union Cave`. That route is saved on the tracker row. Opening the window, scanning, rescanning, and watching while you play fill any missing tracker routes. A tracker row whose only place is a Johto map load is removed, so a Pokémon that was only logged on that Johto line leaves this tab. Confirmed battle items also appear on the Items tab. This tab does not keep thumbnails, loot pictures, or banner pictures.

## Notes and wiki pages

**Update wiki pages** downloads the current page titles and categories from the wiki into `data\grabber.sqlite`. The first time you open the window it does this on its own if the list is empty. After that, use the button when new articles have been created. It also points automatic log rows at a matching wiki title. The wiki itself is unchanged.

**Category** and **Wiki page** are dropdowns of those articles. Type in the page box to narrow the list. You can still type a title that does not exist yet. The line under the form says whether that page is on the wiki. Click a logged fact and the page box fills with the matching article. The **On wiki** column shows the same thing for every row.

**Add a note** for anything the screen read does not record, such as a shop price or a recipe. Pick the kind and page, put the fact in **Summary**, and the price, quantity, or recipe in **Detail**. New notes start as raw.

## Screenshots

Harvest rows keep a banner crop, an action crop, and a loot crop while the row is raw. The loot crop is also used to fill a missing item thumbnail. Battle rows can keep a picture of the full left combat log. Those automatic pictures are the ones removed when you confirm the row. The item icon saved from that loot crop stays in `data\item_thumbs\`. Location and tracker rows do not keep pictures.

**Save a screenshot with this note** takes a game-window picture for the note you are adding. The auto-screenshot boxes for encounter, loot, craft, XP, shop, and note apply when you add a note of that kind. The Location and Shiny tracker boxes are still on the form. Those rows do not keep pictures. Pictures go in `data\screenshots\`.

**Screenshot key** takes a picture from anywhere, including while the game is in front. The default is `Shift+~` (Shift plus the key that types ~). The row is filed as a User note. If a wiki page is filled in, the picture is attached to that page. Otherwise the page title is Screenshot. Change the shortcut in the box and click **Apply key**. Clear the box and apply to turn the key off.

## Send confirmed logs

Other players can send their confirmed rows to the wiki admin at `BarronDevWorks@gmail.com`.

**Send confirmed logs** opens a window that asks for a name. **Copy email** copies the wiki admin address, so the player can send the zip from another mail app. **Send** writes `out\confirmed-logs-YYYYMMDD-HHMMSS.zip` and opens an email draft. The follow-up window also has **Copy email**.

The zip contains:

- `manifest.json` — sender name, row count, and a note that macros are off
- `confirmed-events.json` — the confirmed rows
- `harvests.xlsx` — the LibreOffice Calc harvest workbook
- `harvests.csv`, `harvest-items.csv`, `harvest-averages.csv`, and `harvests.sqlite`

Pictures are left out of the zip. Raw, rejected, and User rows stay on that player's computer. Spreadsheet files in the zip have macros turned off.

If Outlook is installed, the zip is attached to the draft. Otherwise the mail draft opens and File Explorer selects the zip so it can be attached before sending. `python grabber.py send --name YourName` packs the same zip and opens the draft from the command line.

## Export

**Export packs** writes local files for drafting. Confirmed rows and User screenshots are included. Raw and rejected rows stay in the database until you confirm or reject them.

- `out\places-visited.md` — maps and named areas grouped by town, route, or dungeon
- `out\packs\` — one file per wiki page, for drafting
- `out\session-notes.md` — capture and battle room counts. These counts have no species or XP.
- `out\index.md` — a list of those files
- `out\harvests.xlsx` — LibreOffice Calc workbook

The harvest workbook is rebuilt from confirmed XP rows. A harvest marked User stays in the pack export and stays out of this workbook until it is confirmed. The Averages sheet lists every item, the harvest count, average XP, lowest XP, highest XP, and total quantity. Each item then has its own sheet, with the average at the top and every XP gain below it. Quality stays part of the item name, so Leppa Berry, Bronze Leppa Berry, and Silver Leppa Berry each get their own sheet. A harvest that gave two items lists the same XP on both item sheets. Harvests with no item go on a **No item** sheet. The **Failures** sheet lists rows that have failure text.

The grabber also writes `harvests.csv`, `harvest-items.csv`, `harvest-averages.csv`, and `harvests.sqlite` beside the workbook.

The grabber rewrites `out\harvests.xlsx` when the window opens, when a harvest is recorded, and when you save, confirm, or delete a row. The workbook itself still lists confirmed XP only. If Calc already has the file open, the grabber writes `out\harvests-new.xlsx` instead. Close the workbook and open it again to see the new rows.

## Files

When the grabber is started with Python, the database is `data\grabber.sqlite`. Screenshots go in `data\screenshots\`. Item thumbnails go in `data\item_thumbs\`. Exports go in `out\`. Confirmed-log zips for email also go in `out\`.

The installed app uses the same layout under `%LOCALAPPDATA%\PokeForce Wiki Grabber\`. **File → Open data folder** opens that data folder.
