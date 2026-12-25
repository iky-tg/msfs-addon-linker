# MSFS Addon Linker (Linux)

*[Version française](README.fr.md)*

A graphical tool (Python + GTK 3) to manage **Microsoft Flight Simulator 2020 and 2024** mods on Linux, modelled on bad2000's *MSFS Addons Linker* (Windows).

## How it works

The tool moves mods out of the MSFS `Community` folder into a **storage folder** organised in sub-folders by category, and replaces them with **links**. Activating a mod recreates its link, deactivating it removes the link: unused mods no longer load in the simulator, without being deleted.

The type of link depends on the drive that holds `Community` (detected automatically):

- **NTFS drive** (for example a drive shared with Windows, mounted with ntfs-3g): the tool creates real **Windows junctions** from Linux. MSFS (through Proton) reads them normally, and they are also recognised by Windows and by bad2000's Linker.
- **Linux drive** (ext4, btrfs, etc.), for example MSFS installed only on Linux through Steam: the tool creates ordinary **symbolic links**.

## Features

- **MSFS 2020 and MSFS 2024**: one storage folder for both simulators. Each mod has a "2020" and a "2024" checkbox: a mod can be active in either or both, without being copied. Ticking "2024" on a mod still in the MSFS 2020 Community offers to move it to storage so it can be shared. Mods already in the MSFS 2024 `Community` or `Community2024` folders are listed and managed. **"One simulator at a time"** option in the Settings: an MSFS 2020 / MSFS 2024 menu at the top of the Mods tab shows only one checkbox column.
- List of all mods with thumbnails (enlarged on double-click or hover, adjustable delay).
- Activate / deactivate a mod with a checkbox.
- Move mods to storage, leaving a link in Community.
- Put mods back from storage into Community, as real folders, without a link.
- Categories deduced from `manifest.json` files and folder contents, editable by hand (the storage folder follows).
- Filters: multi-word keyword, multiple-choice categories and statuses.
- Non-movable mods (PMDG, FlyByWire… and the user's own choices), with an at-your-own-risk override in the settings.
- PMDG liveries stored inside the `pmdg-aircraft-*-liveries` folders: managed one by one, in MSFS 2020 and MSFS 2024, and can also be put back into their package.
- Automatic detection of the Community folder of MSFS 2020 and MSFS 2024 installed with Steam/Proton (regular Steam, Debian/Mint or Flatpak), in every Steam library, including when the package location was changed in MSFS. **Search** button in the Settings for each simulator.
- **Launch MSFS 2020 / MSFS 2024** buttons (through Steam).
- The window reopens at its last size (maximised or not).
- Warning when MSFS 2020 or MSFS 2024 is running (MSFS only reads Community at startup): shown at launch, and a confirmation is asked before the first change.
- **Repair links** button: after moving or renaming the storage folder, recreates the broken links in Community.
- Interface in English or French, and other languages through translation files (see **Translating** below): follows the Linux language, can be changed in the Settings. Category names (storage sub-folders) follow the language, but an existing folder is never renamed.
- **Map** tab: sceneries are placed on a world map, automatically when their name contains an airport (ICAO) code or from the scenery's `.bgl` files (fictional airports, unknown codes, sceneries without an airport), otherwise by hand (click, ICAO code or coordinates). Mouse-wheel zoom, drag to move, latitude/longitude grid, country and city names and airports shown depending on the zoom level. Shaded relief background (more detailed when zooming in), airfields colored by elevation (field elevation shown under the mouse), your sceneries drawn with a symbol for their type (major airport, airport, airfield, military, seaplane base, heliport) and a **Type** column in the list (right-click a scenery to choose its type by hand), sceneries placed from their objects (no airfield) in blue, names of islands and overseas territories. Moving an already placed scenery asks for confirmation.
- **Help** tab: short explanations (first setup, renaming the category folders, NTFS drives, map…).

## Requirements

- Linux (tested on Linux Mint 22.3 Cinnamon), Python 3.12 and GTK 3:
  `sudo apt install python3-gi gir1.2-gtk-3.0`
- MSFS 2020 and/or MSFS 2024 installed through Steam with Proton.
- On an NTFS drive: the MSFS 2020 `Community` **and** the storage folder must be on the same drive, mounted with ntfs-3g (type `fuseblk`). The MSFS 2024 `Community` can be on another NTFS drive: the tool then creates the small `.NTFS-3G/<letter>:` link that ntfs-3g needs to follow the junction on Linux.
- On a Linux drive (btrfs, ext4…), with no Windows needed, for example on Bazzite: the storage folder can be anywhere, but moving a mod to another drive is a copy, so it is slower.

## Running

```
git clone https://github.com/iky-tg/msfs-addon-linker.git
cd msfs-addon-linker
python3 gui.py
```

After this first launch, open the **Settings** tab: **Tool shortcuts** adds the tool to the applications menu and/or the desktop (untick to remove the shortcut). If you move the tool's folder, the shortcuts follow at the next launch.

## First setup

On first launch, the tool looks for the MSFS 2020 and MSFS 2024 `Community` folders in every Steam library (`libraryfolders.vdf` file), at the location chosen in MSFS (`InstalledPackagesPath` in `UserCfg.opt`) or else at the default location. It creates a storage folder on the same drive as `Community` (at the root of that drive), or in `~/MSFS_Addons_Stock` if `Community` is on the same drive as the home folder.

If no `Community` folder is found, the tool opens the **Settings** tab: choose the MSFS 2020 or MSFS 2024 folder with **Browse…** (one is enough), then click **Save**.

To search again or change the paths, open the **Settings** tab: **Search** buttons, MSFS 2020 and MSFS 2024 Community folders, storage folder, display of the two simulators, and (NTFS drives only) the drive letter seen by Windows, for example `E:`. Settings are saved in `~/.config/addon-linker/`.

### Renaming the category folders

The tool never renames an existing folder of the storage folder: if your category folders were created in another language (for example `Aircraft` while the tool is now in German), they keep their name. To rename them:

1. Close the tool.
2. Rename the folders in the storage folder (for example `Aircraft` → `Flugzeuge`).
3. Open the tool and click **Repair links** in the **Settings** tab, so that the active mods are linked again. Don't skip this step, or the simulator won't find these mods.

## Test status

- NTFS drive shared with Windows: tested in MSFS 2020 under Proton, under Windows and with bad2000's Linker.
- MSFS 2024 under Proton: tested (MSFS 2024 Community on a different NTFS drive from the storage folder).
- MSFS 2024 under Windows (dual boot, same drives): junctions created from Linux are read by the simulator, and by bad2000's *MSFS Addons Linker 2024*. Works both ways: a mod activated by bad2000's Linker under Windows shows as active in this tool under Linux.
- Linux drive: confirmed with MSFS 2024 installed on a btrfs drive under Bazzite (thanks to Cmdr_Flight / Wackelblume): Community folder found automatically, mods moved to the storage folder, activated with links and loaded by the simulator, **Launch MSFS 2024** button working. MSFS 2020 on a Linux drive is not tested yet, but it uses the same kind of link. If you try it, your feedback is welcome.
- PMDG liveries in MSFS 2024: tested only on a fake folder tree (I don't own a PMDG aircraft for MSFS 2024). If you have one, your feedback is welcome.

## Data credits

- Map background: Natural Earth shaded relief, [Natural Earth](https://www.naturalearthdata.com) (public domain), in `extras/carte_monde.jpg` (whole world) and `extras/relief/` (detailed tiles).
- Airports (with elevation and type): [OurAirports](https://ourairports.com/data/) (public domain), reduced version in `extras/aeroports.csv`.
- Countries, islands and cities: [Natural Earth](https://www.naturalearthdata.com) (public domain), reduced versions in `extras/pays.csv`, `extras/iles.csv` and `extras/villes.csv`.

## Credits

Designed and tested by me on my own setup (Linux, NTFS dual boot, MSFS 2020 and 2024); code written with the help of Claude, Anthropic's AI assistant.

## Contributors

- **Wackelblume** (Cmdr_Flight on flightsim.to): German translation (review and correction of an AI pre-translation), first test on a Linux-only setup (Bazzite, btrfs drive, MSFS 2024), bug reports.

## License

MIT License: see the `LICENSE` file. Version 1.0.0.

## Disclaimer

This tool moves mod folders. Use at your own risk: make a backup before moving many mods.

## Contributing

See `CONTEXT.md` (in French: architecture, technical findings, status and task list). The code and its comments are in French; English interface texts are in `textes.py`.

## Translating

Each extra language is a simple table in the `langues` folder, for example `langues/de.csv` for German. No coding needed:

1. Open the file with LibreOffice Calc (character set **UTF-8**, separated by **commas**).
2. The **Translation (AI)** column may be pre-filled by an AI. For each line, write `yes` or `no` in **OK?** (in your own language if you like, for example `ja` / `nein`), and your own version in **Correction** when needed. For a new language, write the translations in **Correction**. Don't change the **Key** column.
3. Keep the `%s`, `%d` and `%.4f` marks: the tool puts a name or a number there. A translation with missing or extra marks is ignored.
4. Save in the same CSV format (UTF-8, commas). A line break inside a cell: Ctrl+Enter.

The tool uses the **Correction** when there is one, otherwise the **Translation (AI)**. A text left empty is shown in English, so a partial translation already works. The tool uses the language automatically when Linux is set to it, or choose it under **Settings → Language**.

To start a new language (here Spanish), or to add the new texts of a later version to an existing file: `python3 textes.py es`. Existing translations are kept. Country names on the map are in `extras/pays.csv` (one `nom_<code>` column per language).
