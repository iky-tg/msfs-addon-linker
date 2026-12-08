# MSFS Addon Linker (Linux)

*[Version française](README.fr.md)*

A graphical tool (Python + GTK 3) to manage **Microsoft Flight Simulator 2020** mods on Linux, modelled on bad2000's *MSFS Addons Linker* (Windows).

## How it works

The tool moves mods out of the MSFS `Community` folder into a **storage folder** organised in sub-folders by category, and replaces them with **links**. Activating a mod recreates its link, deactivating it removes the link: unused mods no longer load in the simulator, without being deleted.

The type of link depends on the drive that holds `Community` (detected automatically):

- **NTFS drive** (for example a drive shared with Windows, mounted with ntfs-3g): the tool creates real **Windows junctions** from Linux. MSFS (through Proton) reads them normally, and they are also recognised by Windows and by bad2000's Linker.
- **Linux drive** (ext4, btrfs, etc.), for example MSFS installed only on Linux through Steam: the tool creates ordinary **symbolic links**.

## Features

- List of all mods with thumbnails (enlarged on double-click or hover, adjustable delay).
- Activate / deactivate a mod with a checkbox.
- Move mods to storage, leaving a link in Community.
- Put mods back from storage into Community, as real folders, without a link.
- Categories deduced from `manifest.json` files and folder contents, editable by hand (the storage folder follows).
- Filters: multi-word keyword, multiple-choice categories and statuses.
- Non-movable mods (PMDG, FlyByWire… and the user's own choices), with an at-your-own-risk override in the settings.
- PMDG liveries stored inside the `pmdg-aircraft-*-liveries` folders: managed one by one.
- Automatic detection of the Community folder of a Steam/Proton installation (regular Steam, Debian/Mint or Flatpak), in every Steam library, including when the package location was changed in MSFS. **Search** button in the Settings.
- The window reopens at its last size (maximised or not).
- **Repair links** button: after moving or renaming the storage folder, recreates the broken links in Community.
- Interface in English or French: follows the Linux language, can be changed in the Settings. Category names (storage sub-folders) follow the language, but an existing folder is never renamed.
- **Map** tab: sceneries are placed on a world map, automatically when their name contains an airport (ICAO) code or from the scenery's `.bgl` files (fictional airports, unknown codes, sceneries without an airport), otherwise by hand (click, ICAO code or coordinates). Mouse-wheel zoom, drag to move, latitude/longitude grid, country and city names and airports shown depending on the zoom level.

## Requirements

- Linux (tested on Linux Mint 22.3 Cinnamon), Python 3.12 and GTK 3:
  `sudo apt install python3-gi gir1.2-gtk-3.0`
- MSFS 2020 installed through Steam with Proton (MSFS 2024 not tested).
- On an NTFS drive: `Community` **and** the storage folder must be on the same drive, mounted with ntfs-3g (type `fuseblk`).
- On a Linux drive: the storage folder can be anywhere, but moving a mod to another drive is a copy, so it is slower.

## Running

```
git clone https://github.com/iky-tg/msfs-addon-linker.git
cd msfs-addon-linker
python3 gui.py
```

A launcher template for the Linux menu and an icon are in `extras/`.

## First setup

On first launch, the tool looks for the MSFS 2020 `Community` folder in every Steam library (`libraryfolders.vdf` file), at the location chosen in MSFS (`InstalledPackagesPath` in `UserCfg.opt`) or else at the default location. It creates a storage folder on the same drive as `Community` (at the root of that drive), or in `~/MSFS_Addons_Stock` if `Community` is on the same drive as the home folder.

To search again or change the paths, open the **Settings** tab: **Search** button, Community folder, storage folder, and (NTFS drives only) the drive letter seen by Windows, for example `E:`. Settings are saved in `~/.config/addon-linker/`.

## Test status

- NTFS drive shared with Windows: tested in MSFS 2020 under Proton, under Windows and with bad2000's Linker.
- Linux drive (ext4): creating, deactivating, activating and putting back mods tested on a fake Community folder. **Not yet tested with MSFS itself**: if you try it, your feedback is welcome.

## Data credits

- Map background: [Natural Earth](https://www.naturalearthdata.com) (public domain), reduced version in `extras/carte_monde.jpg`.
- Airports: [OurAirports](https://ourairports.com/data/) (public domain), reduced version in `extras/aeroports.csv`.
- Countries and cities: [Natural Earth](https://www.naturalearthdata.com) (public domain), reduced versions in `extras/pays.csv` and `extras/villes.csv`.

## Disclaimer

This tool moves mod folders. Use at your own risk: make a backup before moving many mods.

## Contributing

See `CONTEXT.md` (in French: architecture, technical findings, status and task list). The code and its comments are in French; interface texts are translated in `textes.py`.
