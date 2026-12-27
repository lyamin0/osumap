import csv
import io
import time
from functools import lru_cache
from urllib.request import Request, urlopen

import rosu_pp_py as rosu

HEADERS = {"User-Agent": "osumap/1.0 (Windows)"}
MODS = {"HD":8, "HR":16, "DT":64, "FL":1024}


def read(url, limit):
    with urlopen(Request(url, headers=HEADERS), timeout=25) as response:
        data = response.read(limit+1)
    if len(data)>limit:
        raise ValueError("Invalid response size")
    return data


@lru_cache(maxsize=4096)
def pp(beatmap_id):
    raw = read(f"https://osu.ppy.sh/osu/{int(beatmap_id)}", 8*1024**2)
    beatmap = rosu.Beatmap(bytes=raw)
    if beatmap.is_suspicious():
        return None
    return round(rosu.Performance(accuracy=99, lazer=False).calculate(beatmap).pp)


def csv_rows(name):
    data = read(f"https://data.osu-pps.com/maps/osu/{name}.csv", 64*1024**2)
    return csv.DictReader(io.StringIO(data.decode("utf-8-sig")))


@lru_cache(maxsize=1)
def farm_catalog():
    songs = {int(r["s"]): (r["t"],r["art"],float(r["bpm"])) for r in csv_rows("mapsets")}
    result = []
    for r in csv_rows("diffs"):
        try:
            key = int(r["s"])
            title,artist,bpm = songs[key]
            mods = int(r["m"])
            speed = 1.5 if mods & 64 else 1
            score = float(r["x"])
            if score<=0 or not r["pp99"]:
                continue
            result.append(dict(id=key, bid=int(r["b"]), title=title, artist=artist,
                               version=r["v"], mods=mods, pp=round(float(r["pp99"])),
                               stars=float(r["d"]), bpm=round(bpm*speed),
                               sec=round(int(r["l"])/speed), score=score,
                               passes=int(r["p"]), farm=True))
        except (KeyError,ValueError,TypeError):
            continue
    if not result:
        raise ValueError("Empty farm catalog")
    result.sort(key=lambda m:m["score"],reverse=True)
    return result


def mods_text(mods):
    return "".join(name for name,bit in MODS.items() if mods & bit) or "NM"
