import csv
import gzip
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import io
import time
import zlib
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
    url = f"https://data.osu-pps.com/maps/osu/{name}.csv"
    request = Request(url,headers={**HEADERS,"Accept-Encoding":"gzip"})
    with urlopen(request,timeout=15) as response:
        stream = gzip.GzipFile(fileobj=response) if response.headers.get("Content-Encoding")=="gzip" else response
        data = stream.read(64*1024**2+1)
        if len(data)>64*1024**2:
            raise ValueError("Invalid farm catalog size")
    return csv.DictReader(io.StringIO(data.decode("utf-8-sig")))


def farm_catalog():
    path = Path(os.environ["LOCALAPPDATA"])/"osumap"/"farm-v1.json.gz"
    try:
        with gzip.open(path,"rt",encoding="utf8") as file:
            cached = json.load(file)
        if not isinstance(cached,list) or not cached:
            raise ValueError("Invalid cache")
        if time.time()-path.stat().st_mtime < 86400:
            return cached
    except (OSError,ValueError,EOFError,zlib.error):
        cached = None
    try:
        rows = fetch_farm()
    except Exception:
        if cached:
            return cached
        raise
    temp = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        with gzip.open(temp,"wt",encoding="utf8",compresslevel=2) as file:
            file.write(json.dumps(rows,ensure_ascii=False,separators=(",",":")))
        temp.replace(path)
    except OSError:
        pass
    return rows


def fetch_farm():
    with ThreadPoolExecutor(max_workers=2) as pool:
        sets,diffs = pool.map(csv_rows,("mapsets","diffs"))
    songs = {int(r["s"]): (r["t"],r["art"],float(r["bpm"])) for r in sets}
    result = []
    for r in diffs:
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
