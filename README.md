# PokéForce wiki grabber

Reads your own PokéForce client folder and turns it into notes you can hand to an editor.

It uses two files the game already writes:

- `logs\*.log` — each time the client loads a map, and a count of capture rooms versus other battle rooms
- `encounter_tracker_*.json` — the in-game shiny tracker (species, encounter counts, chain, shinies)

XP, loot, crafting, and shop prices are not in those files. Add those in the window while you play. The `roms` folder is never opened.

## Run

```powershell
python grabber.py scan
python grabber.py export
python grabber.py
```

`python grabber.py` opens the review window. **Watch while playing** starts checked. Leave the window open. New map loads and tracker changes show up on their own. **Read on-screen XP** records every skill popup, whatever the skill and whatever the amount. The top popup names the skill and the XP. Every bottom-right loot line is recorded with that XP, including more than one item from the same action, such as "You mined 1 Tumblestone." and "You mined 1 Stone."

**Update wiki pages** downloads the current page list from the wiki into `data\grabber.sqlite`. The first time you open the window it does this on its own. After that, use the button when new articles have been created.

**Category** and **Wiki page** are dropdowns of those articles. Type in the page box to narrow the list. You can still type a title that does not exist yet. The line under the form says whether that page is on the wiki. Click a logged fact and the page box fills with the matching article. The **On wiki** column shows the same thing for every row.

```powershell
python grabber.py pages
```

**Add a note** for anything the log does not record. Pick the page, put the fact in **Summary**, and the price, quantity, or recipe in **Detail**.

**Auto screenshot when this is recorded** saves the primary monitor when that kind of fact is stored. Map loads and shiny-tracker changes fire while **Watch while playing** is on. XP, loot, craft, shop, encounter, and note fire when you click **Add note** for that kind. **Save a screenshot with this note** still takes one for the note you are adding, even if that kind is not checked. Pictures go in `data\screenshots\`. The grabber window is part of the picture when it sits on the primary monitor.

**Screenshot key** takes that picture from anywhere, including while the game is in front. The default is `Shift+~` (Shift plus the key that types ~). The row is filed as a note. If a wiki page is filled in, the picture is attached to that page. Otherwise the page title is Screenshot. Change the shortcut in the box and click **Apply key**. Clear it and apply to turn the key off.

**Export packs** writes:

- `out\places-visited.md` — maps grouped by town, route, or dungeon
- `out\packs\` — one file per wiki page, for drafting
- `out\session-notes.md` — capture and battle room counts, with no species or XP

Confirm or reject a row before you treat it as a page edit. Export includes confirmed rows only. Log visits start as confirmed because they come straight from the client.

The database is `data\grabber.sqlite`. Screenshots go in `data\screenshots\`. **File → Open data folder** opens that folder.

## What a location line means

`Client loaded Azalea Market` means that map was opened. It does not list items for sale or what spawns there. Shop stock and recipes still need a note from you.
