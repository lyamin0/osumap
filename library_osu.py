from pathlib import Path
import os
import re
import winreg
import zipfile

SET_ID = re.compile(rb"(?im)^\s*BeatmapSetID\s*:\s*([1-9]\d*)\s*$")
BEATMAP_ID = re.compile(rb"(?im)^[ \t]*BeatmapID[ \t]*:[ \t]*([1-9]\d*)[ \t]*\r?$")


def detect():
    programs = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.osz\UserChoice") as key:
            programs.append(winreg.QueryValueEx(key, "ProgId")[0])
    except OSError:
        pass
    programs.extend(["osustable.File.osz", "osu!File.osz", "osu"])
    roots = []
    for program in programs:
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, program + r"\shell\open\command") as key:
                command = os.path.expandvars(winreg.QueryValueEx(key, "")[0])
            match = re.match(r'^"?(.+?\\osu!\.exe)"?(?:\s|$)', command, re.I)
            if match:
                roots.append(Path(match[1]).parent)
        except OSError:
            continue
    roots.append(Path(os.environ["LOCALAPPDATA"]) / "osu!")
    roots.extend(Path(drive) / "osu!" for drive in os.listdrives())
    for root in roots:
        if (root / "osu!.exe").is_file() and (root / "osu!.db").is_file():
            return root


def songs_path(root):
    configs = sorted(root.glob("osu!*.cfg"), key=lambda p:p.stat().st_mtime, reverse=True)
    for config in configs:
        for line in config.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            field, _, value = line.partition("=")
            if field.strip() == "BeatmapDirectory" and value.strip():
                return (root / os.path.expandvars(value.strip().strip('"'))).resolve()
    return (root / "Songs").resolve()


def read_id(stream):
    match = SET_ID.search(stream.read(65536))
    return int(match[1]) if match else None


def read_beatmap_id(stream):
    matches = BEATMAP_ID.findall(stream.read(65536))
    return int(matches[0]) if len(matches)==1 else None


def map_files(folder):
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False) and not os.path.isjunction(entry.path):
                yield from map_files(entry.path)
            elif entry.name.lower().endswith(".osu"):
                yield entry


def scan(folder, cache, stopping, imports=None, legacy=None):
    found = set()
    identified = set()
    guesses = {}
    updates = []
    for entry in map_files(folder):
        if stopping.is_set():
            raise InterruptedError()
        try:
            info = entry.stat()
            stamp = (info.st_mtime_ns, info.st_size)
            previous = cache.get(entry.path)
            if previous and previous[:2] == stamp:
                key = previous[2]
            else:
                with open(entry.path, "rb") as stream:
                    key = read_id(stream)
                updates.append((entry.path, *stamp, key))
            if key:
                found.add(key)
                if legacy and key in legacy:
                    legacy[key].append(Path(entry.path))
                identified.add(os.path.dirname(entry.path))
                if imports is not None and key in imports:
                    imports[key].add(Path(entry.path).parent)
            else:
                parent = os.path.dirname(entry.path)
                match = re.match(r"^([1-9]\d*) .+ - .+", os.path.basename(parent))
                if match:
                    guesses[parent] = int(match[1])
        except FileNotFoundError:
            continue
    for parent,key in guesses.items():
        if parent not in identified:
            found.add(key)
    return found, updates


def import_complete(archive, key, folders, choices=None):
    """Confirm extraction in one Songs folder, including all difficulties and audio."""
    with zipfile.ZipFile(archive) as source:
        files = [entry for entry in source.infolist() if not entry.is_dir()]
        maps = [entry for entry in files if entry.filename.lower().endswith(".osu")]
        if not maps:
            return False
        for folder in folders:
            try:
                for entry in files:
                    path = folder / entry.filename
                    if not path.is_file() or path.stat().st_size != entry.file_size:
                        break
                else:
                    found = set()
                    for entry in maps:
                        with (folder / entry.filename).open("rb") as installed_map:
                            if read_id(installed_map) != key:
                                break
                            if choices:
                                installed_map.seek(0)
                                found.add(read_beatmap_id(installed_map))
                    else:
                        if not choices or found==set(choices):
                            return True
            except FileNotFoundError:
                continue
    return False


def archive_maps(archive, key):
    """Check paths and set IDs before copying. The caller must also verify CRCs."""
    if sum(f.file_size for f in archive.infolist()) > 3 * 1024**3:
        raise ValueError("Слишком большой архив")
    ids = set()
    maps = {}
    for entry in archive.infolist():
        parts = entry.filename.replace("\\", "/").split("/")
        if not parts[0] or ".." in parts or ":" in entry.filename:
            raise ValueError("Недопустимый путь в архиве")
        if entry.filename.lower().endswith(".osu"):
            with archive.open(entry) as stream:
                header = stream.read(65536)
            match = SET_ID.search(header)
            ids.add(int(match[1]) if match else None)
            matches = BEATMAP_ID.findall(header)
            maps[entry] = int(matches[0]) if len(matches)==1 else None
    if ids - {None} != {key}:
        raise ValueError("Не совпадает ID набора или повреждён архив")
    return maps, ids == {key}


def validate(path, key, choices=None):
    with zipfile.ZipFile(path) as archive:
        maps, exact = archive_maps(archive,key)
        if choices and (not exact or set(maps.values())!=set(choices) or len(maps)!=len(set(choices))):
            raise ValueError("Сложности в архиве не совпадают с выбором. Импорт остановлен.")
        if archive.testzip():
            raise ValueError("Не совпадает ID набора или повреждён архив")
