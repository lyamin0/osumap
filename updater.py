import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple
from urllib.request import Request, urlopen


class Release(NamedTuple):
    tag: str
    filename: str
    size: int
    digest: str


def installed():
    if not getattr(sys, "frozen", False):
        return False
    import winreg
    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\lyamin0.osumap_is1"
    exe = Path(sys.executable)
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_READ | view) as k:
                folder = winreg.QueryValueEx(k, "InstallLocation")[0]
                if folder and Path(folder) / "osumap.exe" == exe:
                    return True
        except OSError:
            pass
    return False


def latest(version):
    request = Request("https://api.github.com/repos/lyamin0/osumap/releases/latest",
                      headers={"User-Agent": "osumap/" + version})
    with urlopen(request, timeout=10) as response:
        release = json.loads(response.read(1024*1024))
    tag = release["tag_name"]
    if release.get("draft") or release.get("prerelease") or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        return None
    if tuple(map(int, tag[1:].split("."))) <= tuple(map(int, version.split("."))):
        return None
    filename = "osumap-Setup.exe" if installed() else "osumap.exe"
    for asset in release["assets"]:
        if asset["name"] == filename and asset["state"] == "uploaded":
            digest = asset.get("digest") or ""
            if re.fullmatch(r"sha256:[0-9a-f]{64}", digest) and asset["size"] > 0:
                return Release(tag, filename, asset["size"], digest[7:])
    raise ValueError("Missing release file or SHA-256")


def cleanup(folder):
    for name in ("osumap-updater.exe", "osumap.exe", "osumap-Setup.exe"):
        try:
            (folder / name).unlink(missing_ok=True)
        except OSError:
            return
    try:
        folder.rmdir()
    except OSError:
        pass


def download(release, data, progress):
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Run the Windows EXE to update")
    folder = Path(tempfile.mkdtemp(prefix="update-", dir=data))
    url = f"https://github.com/lyamin0/osumap/releases/download/{release.tag}/{release.filename}"
    try:
        shutil.copyfile(Path(__file__).with_name("osumap-updater.exe"), folder / "osumap-updater.exe")
        digest = hashlib.sha256()
        received, last = 0, -1
        with urlopen(url, timeout=30) as response, (folder / release.filename).open("xb") as out:
            if not response.geturl().startswith("https://"):
                raise ValueError("HTTPS required")
            while chunk := response.read(128 * 1024):
                received += len(chunk)
                if received > release.size:
                    raise ValueError("Invalid size")
                digest.update(chunk)
                out.write(chunk)
                percent = received * 100 // release.size
                if percent != last:
                    progress(percent)
                    last = percent
        if received != release.size or digest.hexdigest() != release.digest:
            raise ValueError("SHA-256 mismatch")
        return folder
    except Exception:
        cleanup(folder)
        raise


def launch(folder, release, english):
    # The restarted one-file app needs a fresh extraction directory.
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([str(folder / "osumap-updater.exe"), str(os.getpid()), sys.executable,
                      release.filename, release.digest, "en" if english else "ru"], cwd=folder, env=env)
