# Field Ledger

Unofficial player and wiki-editor tool for the PokeForce Fandom wiki. It reads your own PokéForce client and keeps local notes. Editors can preview drafts and publish ready pages under their own wiki account.

The public map and training calculator are in `docs/` for [pfmap.app](https://pfmap.app/). The Field Ledger page on that site matches the [Field Ledger wiki page](https://pokeforce.fandom.com/wiki/Field_Ledger). Bug reports go to the [GitHub issues page](https://github.com/barron891-stack/Field_Ledger/issues). On the PokeForce Discord, the username is Zacatecatl.

## Public site

Cloudflare Pages should publish the `docs` folder. Leave the build command empty after `docs/` is generated, and set the output directory to `docs`. Rebuild the site with `python scripts/build_pfmap.py` before publishing a map or training change.

## Install

Download [FieldLedgerSetup.exe](https://github.com/barron891-stack/Field_Ledger/releases/latest) and run it. Windows 10 or later is required. Python is not required.

The app stores its database, pictures, and exports in `%LOCALAPPDATA%\Field Ledger\`. Uninstalling leaves that folder in place.

When the window opens, it checks GitHub for a newer installer. **File → Check for updates** runs that check again. Download and run the new installer yourself.

A new install starts in Player mode, Wiki Mode, with the map and shop lists. After the loot-duration notice, Field Ledger asks first-time users to open **Dashboard → Wiki**, then **Update wiki pages** and **Import from Wiki**. Import fills item, Pokémon, skill, move, and ability catalogs, including Generation 7 ability text. **Hide Spoilers** starts on, so imported items and Pokémon stay hidden on those two tabs until you encounter them.

Before the first watch, set the game **Gameplay → Loot popup duration** to about 1.7 seconds.

To rebuild the installer from this folder, install PyInstaller and Inno Setup 6, then run `packaging\build.ps1`.

## Run from source

```powershell
python grabber.py
```

`python grabber.py web --preview` opens a local preview at `http://127.0.0.1:8765/`.

## Use

Leave Field Ledger open while you play. **Watch while playing** records map loads, area names, shiny-tracker counts, skill XP, loot, failed harvests, and combat-log lines.

**Hide Spoilers** keeps unseen items and Pokémon hidden on the Items and Pokémon tabs. Other tabs stay visible. Shop items are not spoilers.

**Editor Mode** keeps confirm, reject, drafts, and wiki publish. **Journal Mode** shows only what you have encountered. **Wiki Mode** can show imported data you have not met yet.

**Compact Wheel** hides the main window and leaves a small wheel above the game.

Tabs:

- **Dashboard** — file, view, client, wiki, and hotkey settings
- **Log** — saved play notes. Confirm or reject rows in Editor Mode
- **Items** — harvests, scans, and shop prices
- **Skills** — Skill Book scans
- **Crafting** — recipes and plants
- **Pokémon** — encounters, Pokédex details, and locations
- **Training** — level a Pokémon and see useful fights
- **Map** — Johto map, markers, encounter zones that follow the spawn tiles, shop inventories, note markers, and See objects for blockage, tree, and ore images
- **Shunting** — shiny-hunt counts
- **Move Sets** — saved moves
- **Abilities** — ability text and holders
- **Drafts** — wiki text built from saved data

On the Map tab, drag to move and scroll to zoom. Click a marker or encounter zone for details. Click a shop clerk for that store's inventory. Double-click an entrance to go inside. Add note places a marker on your map. Open it, write the Note field, and Save. Those notes stay on this computer. See objects shows the blockage, harvestable tree, and ore images with their tool and level. Choosing one does not place it on the map. Ore spawns at random in caves, so the map does not mark exact ore spots.

**Item scan** (`Alt+1`) reads an item tooltip or the selected shop item. **Pokédex scan** (`Alt+2`) reads an open Pokédex details window. **Skill scan** reads the open Skill Book page.

**Wiki → Wiki login** saves your wiki bot password on this computer. **Publish wiki changes** publishes the checked ready pages. **Report Bug** opens the GitHub issues page. The public site also has a Contact me page with that issues link and the Discord username Zacatecatl.

**File → Open data folder** opens the local data folder. **File → Open readme** opens this guide.
