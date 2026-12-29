<h1 align="center"><img src="assets/mark.svg" width="38" height="38" align="absmiddle" alt=""> osumap</h1>

<p align="center">Pick individual difficulties or build a batch of beatmaps for osu!stable.</p>

<p align="center">
  <a href="https://github.com/lyamin0/osumap/actions/workflows/build.yml"><img src="https://github.com/lyamin0/osumap/actions/workflows/build.yml/badge.svg?branch=main" alt="Build"></a>
  <a href="https://github.com/lyamin0/osumap/releases/latest"><img src="https://img.shields.io/github/v/release/lyamin0/osumap?label=Release&amp;color=e887a0" alt="Release"></a>
  <a href="https://github.com/lyamin0/osumap/releases"><img src="https://img.shields.io/github/downloads/lyamin0/osumap/total?label=Downloads&amp;color=4588ce" alt="Downloads"></a>
  <img src="https://img.shields.io/badge/Platform-Windows%20x64-0078d4" alt="Platform Windows x64">
  <img src="https://img.shields.io/badge/Python-3.13-7254bc" alt="Python 3.13">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/lyamin0/osumap?label=License&amp;color=28a745" alt="License"></a>
</p>

<p align="center">
  <a href="https://github.com/lyamin0/osumap/releases/latest/download/osumap-Setup.exe"><img src="docs/install.svg" height="44" alt="Install for Windows"></a>&nbsp;
  <a href="README.ru.md"><img src="docs/ru.svg" height="44" alt="Русский"></a>
</p>

<p align="center"><sub>Windows x64 &nbsp; · &nbsp; <a href="https://github.com/lyamin0/osumap/releases/latest/download/osumap.exe">Portable EXE</a> &nbsp; · &nbsp; <a href="https://github.com/lyamin0/osumap/releases">All releases</a> &nbsp; · &nbsp; <a href="https://github.com/lyamin0/osumap/issues">Report an issue</a></sub></p>

![Browse with three selected sets and the import panel](docs/selection.png)

## Get started

> Search works offline. Downloading new maps requires access to at least one mirror.

1. [Download osumap-Setup.exe](https://github.com/lyamin0/osumap/releases/latest/download/osumap-Setup.exe) and choose an installation folder. The wizard offers a desktop shortcut. Python is included. You need **osu!stable** installed on Windows.
2. Let osumap scan your Songs folder. If it cannot find the game, go to **Browse → Filters → osu! folder** and select the folder containing `osu!.exe`.
3. Click **↓** beside a map to import it in the background. To pick several difficulties, select a row and click its title in **Selected**. Press **Download and import** when ready.

**Updates.** osumap checks GitHub for stable releases at startup and every six hours. Click **Updates** to check manually. Click **Update** in the banner to download and verify the file, install it and restart osumap automatically. Portable copies update in place.

**Want exactly 100 maps?** Choose **Quantity**, enter `100` and start the import. osumap keeps your picks and fills the remaining slots from matching sets. With **Most played**, it takes the most popular available sets first. Installed sets are skipped even when you turn off **Hide installed**.

## Find your next map

| In Browse | In Farm |
| --- | --- |
| [![Browse filters and most-played results](docs/browse.png)](docs/browse.png) | [![Farm with PP, stars, BPM and length filters](docs/farm.png)](docs/farm.png) |
| Filter by mode, status, stars, BPM and length. Click a star rating for AR, OD, CS and max combo. | Compare osu!standard difficulties by mods, length and estimated PP. Click **PP 99%** or **Passes** to sort. Click again to reverse the order. |

The Farm tab has its own **Hide installed** filter. It is independent from Browse and remembers its setting between launches.

Type `1 30` for `1:30`, or enter `90` seconds. Numeric filters apply automatically when you pause typing. PP values are estimates for a 99% full combo. Browse uses no mods. Farm uses the mods shown in each row.

## Automatic collections

After import, osumap adds the selected difficulties to osu!stable collections. **Browse → Filters → Collections** is on by default.

| Where you picked the difficulty | In-game collection |
| --- | --- |
| Browse | `osu-maps` |
| Farm | `farm-osu-maps` |

**To see your maps in osu!**, close the game and keep osumap open until it confirms the update. Reopen osu! and choose **Group → Collections** on the song selection screen. If you close osumap first, it saves pending changes for the next launch.

When you upgrade from 1.0.4, osumap matches your download history against `Songs` and adds older maps to `osu-maps`. If the selected difficulty IDs are missing, it includes all installed difficulties from that set. It skips duplicates and saves the previous `collection.db` as `collection.db.osumap.bak` in the same folder.

## Downloads and storage

- **Downloads** run up to three sets at a time. For a single slow download, osumap can sample 128 KiB from another mirror and switch if it is faster. When enough time remains, osumap can use three connections even for archives under 4 MiB if the mirror supports byte ranges and provides a strong ETag.
- **Farm** caches the list for 24 hours. If the server is unavailable, you can browse the last saved copy. Downloads still require an internet connection.
- **Quick import** imports only the difficulty shown on that row. For multiple difficulties, use **Download and import** in the sidebar. Farm ratings include the listed mods. Enable those mods in osu! to compare ratings.
- **Backup search** tries [Sayobot](https://osu.sayobot.cn/) and [Mino](https://catboy.best/) if [osu.direct](https://osu.direct/) fails, then retries with a smaller page. If the servers fail, search continues in a bundled snapshot with over 62,000 sets, including Ranked, Approved, Qualified and Loved. Search covers tags, titles, creators and difficulty names. Each new search tries the servers again.
- **Queue** shows progress, speed and time remaining. Pause, cancel all, or retry failed downloads. **History** stores up to 5,000 import records.
- **Video** is off by default. The mirror supplies a full set, then osumap keeps the selected difficulties and shared resources for import.
- **Local files** live in `%USERPROFILE%\Downloads\osumap` during import. osumap removes the archive once extraction into Songs is verified. Queue and history are stored in `%LOCALAPPDATA%\osumap\queue.sqlite`.

<details>
<summary><strong>Build from source</strong></summary>

Use Python 3.13 on Windows x64. Open PowerShell in the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe osumap.py
```

Close the app and run the following command to build `dist\osumap.exe`.

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm osumap.spec
```

With Inno Setup 7 installed, open `osumap.iss` in the compiler and choose **Build → Compile**. The Windows installer is written to `release\osumap-Setup.exe`.

</details>

## Credits

Catalogue · [osu.direct](https://osu.direct/) &nbsp; / &nbsp; Farm data · [osu-pps](https://github.com/grumd/osu-pps) &nbsp; / &nbsp; Beatmaps and covers · [osu!](https://osu.ppy.sh/) &nbsp; / &nbsp; Archives · [Nerinyan](https://nerinyan.moe/), [Sayobot](https://sayobot.cn/), [osu.direct](https://osu.direct/)

[Qt for Python](https://doc.qt.io/qtforpython-6/) · [rosu-pp-py](https://github.com/MaxOhn/rosu-pp-py)

An independent community project. Also by the author — [osurender](https://github.com/lyamin0/osu-render).

## License

The osumap source code is licensed under the [MIT License](LICENSE) © 2026 lyamin0.

The bundled [Inter](assets/fonts/Inter-OFL.txt) and [Manrope](assets/fonts/Manrope-OFL.txt) fonts are licensed under the SIL Open Font License 1.1.
