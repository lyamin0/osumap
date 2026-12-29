import ctypes
import osu_collections
import sys
import json
from contextlib import closing, contextmanager
from concurrent.futures import ThreadPoolExecutor
import ssl
import urllib3
from urllib.request import getproxies
from urllib.parse import urljoin
from library_osu import detect, songs_path, scan, validate, import_complete, archive_maps
import gzip
import io
from functools import lru_cache
from http.client import HTTPException
import os
import sqlite3
import subprocess
import threading
import zipfile
import zlib
import hashlib
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).parent
DATA = Path(os.environ["LOCALAPPDATA"]) / "osumap"
OUTPUT = Path.home() / "Downloads" / "osumap"
HEADERS = {"User-Agent": "osumap/1.0 (Windows)"}
POLL_INTERVAL = 0.5
DOWNLOAD_SLOTS = 3
slot_wakeups = [threading.Event() for _ in range(DOWNLOAD_SLOTS)]
paused = threading.Event()
stopping = threading.Event()
progress = {}
started_at = {}
completed_sizes = []
queue_lock = threading.Lock()
active_jobs = {}
quick_jobs = {}
quick_tokens = set()
installed = set()
library_ready = threading.Event()
game = None
collection_status = ''
collection_root = None


def initialize():
    DATA.mkdir(exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER UNIQUE,title TEXT,artist TEXT,state TEXT,reason TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY,stamp INTEGER,size INTEGER,mapid INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS imports(id INTEGER PRIMARY KEY, stamp INTEGER, size INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS choices(id INTEGER PRIMARY KEY, ids TEXT, video INTEGER DEFAULT 0)")
        if "video" not in {row[1] for row in db.execute("PRAGMA table_info(choices)")}:
            db.execute("ALTER TABLE choices ADD COLUMN video INTEGER DEFAULT 0")
        if "targets" not in {row[1] for row in db.execute("PRAGMA table_info(choices)")}:
            db.execute("ALTER TABLE choices ADD COLUMN targets TEXT")
        db.execute("""CREATE TABLE IF NOT EXISTS pending_collections(
            root TEXT, name TEXT, hash TEXT, PRIMARY KEY(root,name,hash))""")
        db.execute("CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, title TEXT, artist TEXT, imported INTEGER, difficulties INTEGER)")
        if "sources" not in {row[1] for row in db.execute("PRAGMA table_info(choices)")}:
            db.execute("ALTER TABLE choices ADD COLUMN sources TEXT")
            db.execute("UPDATE choices SET sources=targets WHERE targets IS NOT NULL")
        if "sources" not in {row[1] for row in db.execute("PRAGMA table_info(history)")}:
            db.execute("ALTER TABLE history ADD COLUMN sources TEXT")
            db.execute("""INSERT OR IGNORE INTO history(id,title,artist,imported,difficulties)
                          SELECT id,title,artist,0,0 FROM jobs WHERE state='done'""")
        db.execute("UPDATE jobs SET state='wait' WHERE state='active'")
        if db.execute("SELECT 1 FROM jobs WHERE state='wait'").fetchone():
            paused.set()


def archive_path(key, choices, video=False):
    if not choices:
        return OUTPUT / f"{key}.osz"
    suffix = hashlib.sha256(json.dumps([sorted(choices), video]).encode()).hexdigest()[:12]
    return OUTPUT / f"{key}-{suffix}.osz"


def finish_import(key, folders, expected, choices, video):
    archive = archive_path(key, choices, video)
    try:
        info = archive.stat()
        if expected and expected != (info.st_mtime_ns,info.st_size):
            return "done", "Архив изменился после передачи игре и сохранён."
        if not import_complete(archive,key,folders,choices):
            return "sent", "Ожидается завершение импорта в Songs."
        if archive.stat() != info:
            return "sent", "Архив занят. Повторим проверку."
        archive.unlink()
    except FileNotFoundError:
        # osu! may have consumed the archive itself.
        return "done", ""
    except (OSError, zipfile.BadZipFile):
        return "sent", "Не удалось удалить архив. Повторим при проверке библиотеки."
    return "done", ""


def refresh_library(root, collections=True):
    global installed, game
    library_ready.clear()
    folder = songs_path(root)
    if not folder.is_dir() or not (root / "osu!.exe").is_file():
        raise ValueError("Укажите папку osu!stable с osu!.exe и Songs")
    with closing(connect()) as db, db:
        cache = {p:(stamp,size,key) for p,stamp,size,key in db.execute("SELECT * FROM files")}
        imports = {key:set() for key, in db.execute("SELECT id FROM jobs WHERE state='sent'")}
        # NULL identifies history from builds that did not persist difficulty sources.
        legacy = {}
        if collections:
            for key,ids in db.execute("""SELECT history.id, choices.ids FROM history
                    LEFT JOIN choices USING(id) LEFT JOIN jobs USING(id)
                    WHERE history.sources IS NULL AND (jobs.state IS NULL OR jobs.state='done')"""):
                legacy[key] = set(json.loads(ids)) if ids else None
        paths = {key:[] for key in legacy}
        found, changes = scan(folder,cache,stopping,imports,paths)
        recovered = osu_collections.recover(paths,legacy,stopping)
        for key, entries in recovered.items():
            # Persist the marker and queued hashes together, even if osu! is open.
            if db.execute("UPDATE history SET sources=? WHERE id=? AND sources IS NULL",
                          (json.dumps({bid:"osu-maps" for bid in entries}),key)).rowcount:
                db.executemany("INSERT OR IGNORE INTO pending_collections VALUES (?,?,?)",
                               [(str(root),"osu-maps",digest) for digest in entries.values()])
        db.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?,?)", changes)
        awaiting = db.execute("SELECT id FROM jobs WHERE state IN ('wait','error')").fetchall()
        db.executemany("UPDATE jobs SET state='done',reason='' WHERE id=? AND state IN ('wait','error')",
                       [row for row in awaiting if row[0] in found])
        for key,folders in imports.items():
            if not folders or stopping.is_set():
                continue
            record = db.execute("""SELECT imports.stamp, imports.size, choices.ids, choices.video, choices.targets, choices.sources FROM jobs
                                  LEFT JOIN imports USING(id) LEFT JOIN choices USING(id)
                                  WHERE id=? AND state='sent'""", (key,)).fetchone()
            if record is None:
                continue
            state, reason = finish_import(key,folders,record[:2] if record[0] is not None else None,
                                          json.loads(record[2]) if record[2] else None, bool(record[3]))
            sources = record[5]
            targets = record[4]
            if sources is None and record[2]:
                sources = json.dumps({bid:"osu-maps" for bid in json.loads(record[2])})
                targets = sources if collections else None
            if state=="done" and targets and not reason:
                if not osu_collections.collect(db,root,key,folders,json.loads(targets)):
                    state, reason = "sent", "Ожидается завершение импорта в Songs."
            db.execute("UPDATE jobs SET state=?,reason=? WHERE id=?", (state,reason,key))
            if state=="done":
                db.execute("DELETE FROM imports WHERE id=?", (key,))
                db.execute("""INSERT OR REPLACE INTO history(id,title,artist,imported,difficulties,sources)
                    SELECT jobs.id,title,artist,?,COALESCE(json_array_length(choices.ids),0),?
                    FROM jobs LEFT JOIN choices USING(id) WHERE jobs.id=?""",(int(time.time()),sources,key))
        db.execute("DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY imported DESC,id DESC LIMIT 5000)")
    game = root
    installed = found
    library_ready.set()
    wake_downloads()
    return folder, len(found)


def check_cancel(cancel):
    paused_batch = paused.is_set() and (cancel is None or cancel not in quick_tokens)
    if stopping.is_set() or paused_batch or (cancel and cancel.is_set()):
        raise InterruptedError()


def deliver(key, choices=None, cancel=None, video=False):
    if key in installed:
        return "done"
    if not library_ready.is_set() or not game:
        raise InterruptedError()
    download(key,choices,cancel,video)
    path = archive_path(key, choices,video)
    if key in installed:
        return "done"
    check_cancel(cancel)
    if not library_ready.is_set():
        raise InterruptedError()
    info = path.stat()
    with closing(connect()) as db, db:
        db.execute("INSERT OR REPLACE INTO imports VALUES (?,?,?)", (key,info.st_mtime_ns,info.st_size))
    with queue_lock:
        check_cancel(cancel)
        frozen = getattr(sys,"frozen",False)
        if frozen:
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        try:
            subprocess.Popen([str(game / "osu!.exe"), str(path)], cwd=game)
            with closing(connect()) as db, db:
                db.execute("UPDATE jobs SET state='sent' WHERE id=? AND state='active'",(key,))
        finally:
            if frozen:
                ctypes.windll.kernel32.SetDllDirectoryW(str(ROOT))
    return "sent"



def connect():
    return sqlite3.connect(DATA / "queue.sqlite", timeout=15)


SMALL_PAGE = 2
LOCAL = 3
SAYOBOT = 4
CATALOGS = {0:"https://osu.direct/api", 1:"https://catboy.best/api/v2", SAYOBOT:"https://api.sayobot.cn"}
PAGE_SIZE = 100
SMALL_SIZE = 5
LOCAL_SIZE = 500
CATALOG_ERROR = "Каталоги недоступны. Проверьте соединение и повторите поиск."


def catalog_json(url,timeout):
    request = Request(url,headers={**HEADERS,"Accept-Encoding":"gzip"})
    limit = 16*1024**2
    with urlopen(request,timeout=timeout) as response:
        raw = response.read(limit+1)
        if response.headers.get("Content-Encoding","").lower()=="gzip":
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(limit+1)
        if len(raw)>limit:
            raise ValueError("Каталог вернул неожиданный ответ")
        return json.loads(raw)


def catalog_request(path,parse,preferred=0,search=False):
    order = [0,SAYOBOT,1,SMALL_PAGE] if search else [0,1,SAYOBOT]
    if preferred in order:
        order.remove(preferred)
        order.insert(0,preferred)
    failures = []
    for index in order:
        host = CATALOGS[0 if index==SMALL_PAGE else index]
        try:
            data = catalog_json(host+path(index),4 if search else 6)
            return parse(data,index),index
        except (OSError,HTTPException,EOFError,ValueError,TypeError,KeyError) as error:
            cause = getattr(error,"reason",error)
            reason = f"HTTP {error.code}" if isinstance(error,HTTPError) else type(cause).__name__
            failures.append(f"{host.split('/')[2]}: {reason}")
    raise ConnectionError(" · ".join(failures))


catalog_lock = threading.Lock()


@lru_cache(maxsize=1)
def read_catalog():
    # Set ID -> [status, mode bits, plays, favourites, date, casefolded search text, JSON].
    with gzip.open(ROOT/"assets"/"catalog.json.gz","rb") as file:
        return json.load(file)


def local_catalog():
    # Preview and offline fallback may start together on the first search.
    with catalog_lock:
        return read_catalog()


def local_item(row):
    # Only decode difficulties and details for the requested page.
    item = json.loads(row[-1])
    item["details"] = {int(k):v for k,v in item["details"].items()}
    return item


@lru_cache(maxsize=2)
def local_matches(words,mode,statuses,sort):
    mask = 1 << mode if mode is not None else 0
    result = []
    for row in local_catalog().values():
        status,modes,_,_,_,text,_ = row
        if (statuses and status not in statuses) or (mask and not modes & mask):
            continue
        if not words or all(word in text for word in words):
            result.append(row)
    if sort:
        field,_,direction = sort.partition(":")
        column = {"play_count":2,"favourite_count":3,"submitted_date":4}[field]
        result.sort(key=lambda row:row[column],reverse=direction=="desc")
    return result


def local_search(query,offset=0,mode=None,statuses=None,sort=None):
    words = tuple(query[:200].casefold().split())
    rows = local_matches(words,mode,tuple(statuses or ()),sort)
    return [local_item(row) for row in rows[offset:offset+LOCAL_SIZE]]


def sayobot_path(params,cursor,size=PAGE_SIZE):
    # Sayobot groups Ranked/Approved and Pending/WIP. The UI filters exact statuses.
    flags = {-2:16,-1:8,0:8,1:1,2:1,3:2,4:4}
    statuses = sum({flags[s] for s in params.get("statuses") or ()}) or 31
    mode = params.get("mode")
    query = params["query"][:200]
    # Unranked sets generally need a separate details request for each result.
    if not statuses & 7:
        size = SMALL_SIZE
    options = {0:size,1:cursor,2:4 if query else 1,3:query,5:15 if mode is None else 1<<mode,6:statuses}
    return "/beatmaplist?"+urlencode(options)


def sayobot_set(data,key):
    row = data["data"]
    if data["status"]!=0 or int(row["sid"])!=key:
        raise ValueError("Каталог вернул неожиданный ответ")
    children = [d for d in row["bid_data"] if int(d["bid"])>0]
    diffs = [(int(d["mode"]),float(d["star"]),float(row["bpm"]),int(d["length"]),
              int(d["bid"]),d["version"]) for d in children]
    details = {int(d["bid"]):(d.get("AR"),d.get("OD"),d.get("CS"),d.get("maxcombo"))
               for d in children}
    return dict(id=key, artist=row["artist"], title=row["title"], author=row["creator"],
                status=row["approved"], diffs=diffs, details=details,
                plays=sum(d["playcount"] for d in children), favourites=row.get("favourite_count"), submitted="")


def sayobot_results(data,params,cursor):
    if not isinstance(data,dict) or data.get("status")!=0 or not data.get("data"):
        raise ValueError("Каталог вернул неожиданный ответ")
    # The list contains only set summaries. Reuse indexed difficulties when possible.
    catalog = local_catalog()
    items = {}
    missing = []
    for row in data["data"]:
        key = int(row["sid"])
        cached = catalog.get(str(key))
        if cached:
            items[key] = local_item(cached)
        else:
            missing.append(key)
    if len(missing)>SMALL_SIZE:
        # Ask the server for a smaller page so its cursor still points to the next set.
        url = CATALOGS[SAYOBOT]+sayobot_path(params,cursor,SMALL_SIZE)
        small = catalog_json(url,4)
        if not isinstance(small,dict) or len(small.get("data") or [])>SMALL_SIZE:
            raise ValueError("Каталог вернул неожиданный ответ")
        return sayobot_results(small,params,cursor)
    if missing:
        def details(key):
            url = CATALOGS[SAYOBOT]+f"/v2/beatmapinfo?K={key}"
            return sayobot_set(catalog_json(url,4),key)
        with ThreadPoolExecutor(max_workers=3) as pool:
            items.update(zip(missing,pool.map(details,missing)))
    rows = [dict(items[int(r["sid"])],status=r["approved"],plays=r["play_count"],
                 favourites=r["favourite_count"]) for r in data["data"]]
    next_cursor = int(data["endid"])
    return rows,next_cursor if next_cursor>cursor else 0


def search_page(params,preferred=0,cursor=0):
    if preferred==LOCAL:
        return local_search(**params),LOCAL,0
    options = {"q": params["query"][:200], "offset": int(params["offset"]), "amount": PAGE_SIZE}
    if params.get("sort"):
        options["sort"] = params["sort"]
    if params.get("statuses"):
        options["status"] = ",".join(map(str, params["statuses"]))
    if params.get("mode") is not None:
        options["mode"] = params["mode"]
    def path(index):
        if index==SAYOBOT:
            return sayobot_path(params,cursor)
        opts = options.copy()
        if index==SMALL_PAGE:
            opts["amount"] = SMALL_SIZE
        elif index==1:
            # Mino ignores osu.direct sorting and takes only one status.
            opts.pop("sort",None)
            if len(params.get("statuses") or ())>1:
                opts.pop("status",None)
        return "/search?"+urlencode(opts)
    def parse(rows,index):
        if index==SAYOBOT:
            return sayobot_results(rows,params,cursor)
        if not isinstance(rows,list):
            raise ValueError("Каталог вернул неожиданный ответ")
        return [parse_set(row) for row in rows],0
    (rows,next_cursor),index = catalog_request(path,parse,preferred,search=True)
    return rows,index,next_cursor


def search(params):
    return search_page(params)[0]


def get_set(key,preferred=0):
    if preferred==LOCAL:
        row = local_catalog().get(str(key))
        if row:
            return local_item(row)
    def parse(row,index):
        if index==SAYOBOT:
            return sayobot_set(row,key)
        item = parse_set(row)
        if item["id"]!=key:
            raise ValueError("Каталог вернул неожиданный ответ")
        return item
    def path(index):
        return f"/v2/beatmapinfo?K={int(key)}" if index==SAYOBOT else f"/s/{int(key)}"
    return catalog_request(path,parse,preferred)[0]


def parse_set(row):
    # Mino's legacy endpoint reports mode 0 even for taiko, catch and mania.
    if "beatmaps" in row:
        return parse_mino_set(row)
    key = int(row["SetID"])
    children = row.get("ChildrenBeatmaps") or []
    diffs = [(int(d["Mode"]),float(d["DifficultyRating"]),float(d["BPM"]),int(d["TotalLength"]),
              int(d["BeatmapID"]),d["DiffName"]) for d in children if d.get("DifficultyRating") is not None
             and int(d.get("ParentSetID",key))==key and int(d["BeatmapID"])>0]
    details = {int(d["BeatmapID"]): (d.get("AR"), d.get("OD"), d.get("CS"), d.get("MaxCombo"))
               for d in children}
    plays = [d.get("Playcount") for d in children]
    return dict(id=key, artist=row["Artist"], title=row["Title"], author=row["Creator"],
                status=row["RankedStatus"], diffs=diffs, details=details,
                plays=sum(plays) if plays and None not in plays else None,
                favourites=row.get("Favourites"), submitted=(row.get("SubmittedDate") or "")[:10])


def parse_mino_set(row):
    key = int(row["id"])
    children = [d for d in row["beatmaps"] if not d.get("convert") and d.get("difficulty_rating") is not None
                and int(d.get("beatmapset_id",key))==key and int(d["id"])>0]
    diffs = [(int(d["mode_int"]),float(d["difficulty_rating"]),float(d["bpm"]),int(d["total_length"]),
              int(d["id"]),d["version"]) for d in children]
    details = {int(d["id"]):(d.get("ar"),d.get("accuracy"),d.get("cs"),d.get("max_combo"))
               for d in children}
    return dict(id=key, artist=row["artist"], title=row["title"], author=row["creator"],
                status=row["ranked"], diffs=diffs, details=details, plays=row.get("play_count"),
                favourites=row.get("favourite_count"), submitted=(row.get("submitted_date") or "")[:10])


VIDEO_EXTENSIONS = (".avi",".mp4",".mkv",".flv",".wmv",".webm",".mov",".mpg",".mpeg")


def prepare_archive(source, subset, key, choices, cancel, video, reuse=True):
    wanted = set(choices)
    with zipfile.ZipFile(source) as src:
        maps, exact = archive_maps(src,key)
        selected = [bid for bid in maps.values() if bid in wanted]
        if set(selected)!=wanted or len(selected)!=len(wanted):
            raise ValueError("Выбранной сложности нет в архиве.")
        skip = {entry for entry,bid in maps.items() if bid not in wanted}
        if not video:
            skip.update(entry for entry in src.infolist() if entry.filename.lower().endswith(VIDEO_EXTENSIONS))
        if reuse and not skip and exact:
            if src.testzip():
                raise ValueError("Повреждён архив")
            return source
        # Reading to EOF checks the original CRC, including for discarded entries.
        with zipfile.ZipFile(subset,"w",compression=zipfile.ZIP_STORED) as dst:
            for entry in src.infolist():
                check_cancel(cancel)
                with src.open(entry) as reader:
                    if entry in skip:
                        while reader.read(262144):
                            check_cancel(cancel)
                        continue
                    with dst.open(entry.filename,"w") as writer:
                        while data := reader.read(262144):
                            check_cancel(cancel)
                            writer.write(data)
    validate(subset,key,choices)
    return subset


def download(key,choices=None,cancel=None,video=False):
    target = archive_path(key, choices,video)
    temp = target.with_suffix(".part")
    subset = target.with_suffix(".subset")
    if target.exists():
        validate(target,key,choices)
        return
    original = archive_path(key,None)
    if choices and original.exists():
        try:
            prepare_archive(original,subset,key,choices,cancel,video,reuse=False)
            check_cancel(cancel)
            subset.rename(target)
        finally:
            subset.unlink(missing_ok=True)
        return
    try:
        fetch_archive(key, choices, video, cancel, temp, subset, target)
    finally:
        subset.unlink(missing_ok=True)
        temp.unlink(missing_ok=True)
        progress.pop(key, None)
        started_at.pop(key, None)


mirror_lock = threading.Lock()
mirror_probe = threading.Lock()
mirror_rates = {}
mirror_busy = {}
mirror_retry = {}


def mirrors(key, video):
    variant = "full" if video else "novideo"
    # Break cold-start ties in favour of the CDN with byte ranges and strong ETags.
    return {
        "Sayobot": f"https://dl.sayobot.cn/beatmaps/download/{variant}/{key}",
        "Nerinyan": f"https://api.nerinyan.moe/d/{key}" + ("" if video else "?noVideo=true"),
        "osu.direct": f"https://osu.direct/d/{key}",
    }


def reserve_mirror(options, video, preferred_name=None):
    with mirror_lock:
        now = time.monotonic()
        available = [m for m in options if mirror_retry.get(m,0)<=now]
        if not available:
            return None
        def rank(m):
            count = mirror_busy.get(m,0)
            rate,stamp = mirror_rates.get(m,(0,0))
            if not rate or now-stamp>600:
                return 1024**2 if not count else 0
            return rate/(1+count)
        # osu.direct supplies full archives. Prefer native no-video endpoints.
        preferred = [m for m in available if video or m!="osu.direct"]
        name = preferred_name if preferred_name in available else max(preferred or available,key=rank)
        mirror_busy[name] = mirror_busy.get(name,0)+1
        return name


def faster_mirror(options, video, current, received, total, started):
    # Only restart if the measured saving covers a new connection.
    elapsed = time.monotonic() - started
    if elapsed < 1 or received < 64*1024 or received*3 > total or received > 1024**2:
        return None
    rate = received/elapsed
    remaining = (total-received)/rate
    if remaining < 8:
        return None
    with mirror_lock:
        now = time.monotonic()
        best, best_time = None, remaining
        for name in options:
            if (not video and name=="osu.direct") or mirror_retry.get(name,0)>now:
                continue
            speed, stamp = mirror_rates.get(name,(0,0))
            if not speed or now-stamp>120:
                continue
            estimate = 2 + total*(1+mirror_busy.get(name,0))/speed
            if speed >= rate*3 and estimate < min(best_time, remaining*.65):
                best, best_time = name, estimate
        if best:
            mirror_rates[current] = (rate,now)
        return best


# Share TCP/TLS sessions across workers, including the mirror's CDN redirects.
@lru_cache(maxsize=1)
def archive_pool():
    return urllib3.PoolManager(num_pools=12, maxsize=DOWNLOAD_SLOTS,
                               ssl_context=ssl.create_default_context())


@contextmanager
def archive_response(url, segment=None):
    headers = {**HEADERS, "Accept-Encoding":"identity"}
    if segment:
        start,end,etag = segment
        headers.update({"Range":f"bytes={start}-{end-1}", "If-Range":etag})
    timeout = 5 if segment else 12
    # Preserve Windows proxy settings when a system proxy is configured.
    if getproxies().get("https"):
        with urlopen(Request(url,headers=headers),timeout=timeout) as response:
            yield response,response.geturl()
        return
    with mirror_lock:
        pool = archive_pool()
    for _ in range(6):
        response = pool.request(
            "GET",url,headers=headers,preload_content=False,redirect=False,
            retries=False if segment else urllib3.Retry(total=1,connect=0,read=1,status=0),
            timeout=urllib3.Timeout(connect=min(6,timeout),read=timeout))
        try:
            location = response.get_redirect_location()
            if location:
                url = urljoin(url,location)
                if not url.startswith("https://"):
                    raise ValueError("HTTPS required")
                if response.length_remaining is not None and response.length_remaining <= 16384:
                    response.read()
                continue
            if response.status != (206 if segment else 200):
                raise HTTPError(url,response.status,response.reason,response.headers,None)
            yield response,url
            return
        finally:
            response.close()
            response.release_conn()
    raise ValueError("Too many redirects")


def retry_after(exc):
    wait = exc.headers.get("Retry-After","") if exc.headers else ""
    return max(60,int(wait)) if wait.isdecimal() else 60


def sample_mirror(options,video,cancel):
    # Keep the original stream moving while testing one idle, unmeasured mirror.
    now = time.monotonic()
    with mirror_lock:
        if sum(mirror_busy.values())!=1:
            return None
        name = next((m for m in options if (video or m!="osu.direct")
                     and mirror_retry.get(m,0)<=now and not mirror_busy.get(m)
                     and (m not in mirror_rates or now-mirror_rates[m][1]>120)),None)
        if not name or not mirror_probe.acquire(blocking=False):
            return None
        url = options[name]

    def measure():
        try:
            check_cancel(cancel)
            with archive_response(url) as (source,_):
                check_cancel(cancel)
                start = time.monotonic()
                sample = source.read(128*1024)
                elapsed = time.monotonic()-start
                if len(sample)==128*1024 and sample.startswith(b"PK"):
                    with mirror_lock:
                        mirror_rates[name] = (len(sample)/max(.1,elapsed),time.monotonic())
        except HTTPError as exc:
            if exc.code==429:
                with mirror_lock:
                    mirror_retry[name] = max(mirror_retry.get(name,0),time.monotonic()+retry_after(exc))
            exc.close()
        except (OSError,HTTPException,urllib3.exceptions.HTTPError,ValueError):
            pass
        finally:
            mirror_probe.release()

    thread = threading.Thread(target=measure,daemon=True)
    thread.start()
    return thread


def parallel_tail(key, cancel, name, url, response, file, total, rate):
    # Keep the original stream open for recovery. Give it a head start of one
    # second's worth of bytes while two new connections negotiate TLS.
    start = file.tell()
    part = (total-start-int(rate))//3
    bounds = (start,total-2*part,total-part,total)
    etag = response.headers["ETag"]
    received = [0,0,0]
    lock = threading.Lock()
    failed = threading.Event()
    file.flush()

    def copy_part(index,source,dest):
        while dest.tell()<bounds[index+1] and not failed.is_set():
            check_cancel(cancel)
            chunk = source.read(min(65536,bounds[index+1]-dest.tell()))
            if not chunk:
                raise ValueError("Загрузка прервалась")
            dest.write(chunk)
            with lock:
                received[index] += len(chunk)
                progress[key] = (start+sum(received),total)

    def tail(index):
        left,right = bounds[index:index+2]
        if failed.is_set():
            return
        try:
            check_cancel(cancel)
            with archive_response(url,(left,right,etag)) as (source,_):
                if (source.status!=206 or source.headers.get("ETag")!=etag
                        or source.headers.get("Content-Range")!=f"bytes {left}-{right-1}/{total}"
                        or source.headers.get("Content-Encoding","identity")!="identity"):
                    failed.set()
                    return
                with open(file.name,"r+b") as dest:
                    dest.seek(left)
                    copy_part(index,source,dest)
        except InterruptedError:
            raise
        except HTTPError as exc:
            failed.set()
            if exc.code==429:
                with mirror_lock:
                    mirror_retry[name] = max(mirror_retry.get(name,0),time.monotonic()+retry_after(exc))
            exc.close()
        except (OSError,HTTPException,urllib3.exceptions.HTTPError,ValueError):
            failed.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        parts = [pool.submit(tail,i) for i in (1,2)]
        copy_part(0,response,file)
        for job in parts:
            job.result()
    if failed.is_set():
        # Keep all contiguous bytes already received on the original connection.
        file.truncate()
        progress[key] = (file.tell(),total)
        return False
    file.seek(total)
    return True


def fetch_archive(key, choices, video, cancel, temp, subset, target):
    options = mirrors(key, video)
    if not video and not choices:
        options.pop("osu.direct",None)
    last_error = preferred_name = fallback = None
    switched = False
    while options or fallback:
        check_cancel(cancel)
        if not options:
            options, fallback = fallback, None
        name = reserve_mirror(options,video,preferred_name)
        preferred_name = None
        if not name:
            if fallback:
                options.clear()
                continue
            break
        url = options.pop(name)
        try:
            start = time.monotonic()
            with archive_response(url) as (response,source_url), temp.open("wb") as file:
                total = int(response.headers.get("Content-Length",0))
                if total>1024**3:
                    raise ValueError("Архив превышает 1 ГБ")
                etag = response.headers.get("ETag","")
                can_split = (source_url.startswith("https://")
                             and response.headers.get("Accept-Ranges","").lower()=="bytes"
                             and response.headers.get("Content-Encoding","identity")=="identity"
                             and etag.startswith('"') and etag.endswith('"'))
                started_at[key] = time.monotonic()
                probe = None
                sampled = False
                while chunk := response.read(65536):
                    check_cancel(cancel)
                    if not file.tell() and not chunk.startswith(b"PK"):
                        raise ValueError("Invalid archive")
                    file.write(chunk)
                    progress[key] = (file.tell(),total)
                    if file.tell()>1024**3:
                        raise ValueError("Архив превышает 1 ГБ")
                    if not switched and options and total:
                        preferred_name = faster_mirror(options,video,name,file.tell(),total,started_at[key])
                        if preferred_name:
                            # Keep the original as a last resort if the faster source fails.
                            fallback = {name:url}
                            switched = True
                            break
                    elapsed = time.monotonic()-started_at[key]
                    remaining = total-file.tell()
                    if elapsed<.6 or remaining<768*1024:
                        continue
                    rate = file.tell()/elapsed
                    if (not sampled and not switched and options and rate<256*1024
                            and remaining>15*rate and file.tell()*5<total):
                        sampled = True
                        probe = sample_mirror(options,video,cancel)
                        probe_started = time.monotonic()
                    if probe and probe.is_alive() and time.monotonic()-probe_started<3.5:
                        continue
                    # The time left matters more than archive size on slow links.
                    if can_split and file.tell()>=128*1024 and remaining>=7*rate:
                        with mirror_lock:
                            alone = sum(mirror_busy.values())==1
                        if alone:
                            can_split = False
                            if parallel_tail(key,cancel,name,source_url,response,file,total,rate):
                                break
                if preferred_name:
                    continue
                size = file.tell()
                if total and size!=total:
                    raise ValueError("Загрузка прервалась")
            rate = size/max(.01,time.monotonic()-start)
            check_cancel(cancel)
            if choices:
                prepared = prepare_archive(temp,subset,key,choices,cancel,video)
            else:
                validate(temp,key)
                prepared = temp
            check_cancel(cancel)
            prepared.rename(target)
            with mirror_lock:
                old = mirror_rates.get(name,(rate,0))[0]
                mirror_rates[name] = (.7*rate+.3*old,time.monotonic())
                completed_sizes.append(size)
                del completed_sizes[:-20]
            return
        except InterruptedError:
            raise
        except (OSError,HTTPException,urllib3.exceptions.HTTPError,ValueError,zipfile.BadZipFile,zlib.error) as exc:
            if isinstance(exc,(PermissionError,FileExistsError)) or getattr(exc,"errno",None)==28:
                raise
            last_error = exc
            cooldown = 20
            if isinstance(exc,HTTPError):
                if exc.code==429:
                    cooldown = retry_after(exc)
                elif exc.code==404:
                    cooldown = 0
                exc.close()
            with mirror_lock:
                mirror_retry[name] = max(mirror_retry.get(name,0),time.monotonic()+cooldown)
        finally:
            with mirror_lock:
                mirror_busy[name] -= 1
            progress.pop(key,None)
            started_at.pop(key,None)
    if last_error:
        raise last_error
    raise HTTPError("",429,"Mirrors cooling down",{},None)


def network_failure(reason):
    text = (reason or "").lower()
    return text.startswith(("http 403","http 408","http 451","http 5","<urlopen error",
                            "загрузка прервалась","incompleteread","remote end closed")) or any(
        word in text for word in ("timed out","winerror 10054","winerror 10060","connection reset"))


def sync_collections(db, root):
    global collection_status
    try:
        result = osu_collections.flush(db, root)
        if result == "saved":
            collection_status = "saved"
        elif result == "waiting":
            collection_status = "waiting"
        elif collection_status != "saved":
            collection_status = ""
    except (OSError,ValueError,sqlite3.Error):
        collection_status = "error"


def collection_worker():
    # Keep watching even while the transfer worker is blocked on a download.
    with closing(connect()) as db:
        while not stopping.is_set():
            if collection_root:
                sync_collections(db, collection_root)
            stopping.wait(5 if collection_status == "error" else 0.5)
        if collection_root:
            sync_collections(db, collection_root)


def wake_downloads():
    for event in slot_wakeups:
        event.set()


def worker():
    threads = [threading.Thread(target=download_worker,args=(event,),daemon=True) for event in slot_wakeups]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def download_worker(wakeup):
    with closing(connect()) as db:
        delay = 0
        while not stopping.is_set():
            if delay == POLL_INTERVAL:
                wakeup.wait(delay)
            elif delay:
                stopping.wait(delay)
            wakeup.clear()
            # Poll only while idle. A free slot can take the next job immediately.
            delay = POLL_INTERVAL
            with queue_lock, db:
                if not library_ready.is_set() or stopping.is_set():
                    continue
                # One-click imports go first without resuming a paused batch.
                quick = next(iter(quick_jobs),None)
                if quick is None and paused.is_set():
                    continue
                query = """SELECT jobs.id,choices.ids,choices.video FROM jobs LEFT JOIN choices USING(id)
                           WHERE state='wait' """
                if quick is not None:
                    quick_jobs.pop(quick)
                    row = db.execute(query+"AND jobs.id=?", (quick,)).fetchone()
                else:
                    row = db.execute(query+"ORDER BY jobs.rowid LIMIT 1").fetchone()
                if not row:
                    continue
                key, raw, video = row
                if key in active_jobs:
                    if quick is not None:
                        quick_jobs[key] = None
                    continue
                if not db.execute("UPDATE jobs SET state='active' WHERE id=? AND state='wait'", (key,)).rowcount:
                    continue
                active_jobs[key] = cancel = threading.Event()
                if quick is not None:
                    quick_tokens.add(cancel)
            state, reason, delay = "done", "", 0
            try:
                state = deliver(key,json.loads(raw) if raw else None,cancel,bool(video))
            except InterruptedError:
                state = "wait"
            except HTTPError as exc:
                state, reason = "error", f"HTTP {exc.code}"
                if exc.code == 429:
                    state, delay = "wait", 2
            except Exception as exc:
                state, reason = "error", str(exc)[:160]
            with queue_lock, db:
                if not cancel.is_set():
                    db.execute("UPDATE jobs SET state=?,reason=? WHERE id=? AND state='active'", (state,reason,key))
                if quick is not None and state=="wait" and not cancel.is_set() and cancel in quick_tokens:
                    quick_jobs[key] = None
                active_jobs.pop(key,None)
                quick_tokens.discard(cancel)



def cancel_all():
    with queue_lock, closing(connect()) as db, db:
        quick_jobs.clear()
        for cancel in active_jobs.values():
            cancel.set()
        db.execute("DELETE FROM jobs WHERE state IN ('wait','active','error')")
        db.execute("DELETE FROM choices WHERE id NOT IN (SELECT id FROM jobs)")
        db.execute("DELETE FROM imports WHERE id NOT IN (SELECT id FROM jobs)")
        paused.clear()


def transfer_stats(counts):
    waiting = counts.get("wait",0)
    active = counts.get("active",0)
    finished = counts.get("sent",0) + counts.get("done",0)
    total = waiting + active + finished + counts.get("error",0)
    fraction = speed = 0
    eta = None
    remaining_bytes = 0
    sizes = completed_sizes[:]
    now = time.monotonic()
    measured = 0
    for key,(received,size) in progress.copy().items():
        start = started_at.get(key)
        if not active or not start:
            continue
        speed += received / max(.1,now-start)
        if size:
            fraction += min(1,received/size)
            remaining_bytes += max(0,size-received)
            sizes.append(size)
            measured += 1
    if speed and sizes:
        remaining_bytes += (waiting+max(0,active-measured))*sum(sizes)/len(sizes)
        eta = round(remaining_bytes/speed)
    return dict(total=total,finished=finished,percent=round(100*(finished+fraction)/max(1,total)),
                speed=speed,eta=eta)


def api(action, data):
    if action=="quick":
        with queue_lock:
            result = api("add",data)
            for item in data:
                quick_jobs[item["id"]] = None
            return result
    if action=="pause":
        with queue_lock:
            quick_jobs.clear()
            quick_tokens.clear()
            paused.set()
    if action=="cancel":
        cancel_all()
        return {}
    if action == "search":
        return search(data)
    if action == "open":
        os.startfile(OUTPUT)
        return {}
    with closing(connect()) as db, db:
        if action == "add":
            if not db.execute("SELECT 1 FROM jobs WHERE state IN ('wait','active','sent','error')").fetchone():
                db.execute("DELETE FROM jobs WHERE state='done'")
                completed_sizes.clear()
            for m in data:
                key,title,artist = int(m["id"]),str(m["title"])[:300],str(m["artist"])[:300]
                if key <= 0:
                    raise ValueError("Некорректный ID")
                if key in installed:
                    continue
                db.execute("DELETE FROM jobs WHERE id=? AND state IN ('done','error')", (key,))
                inserted = db.execute("INSERT OR IGNORE INTO jobs VALUES (?,?,?,'wait','')", (key,title,artist))
                if inserted.rowcount:
                    db.execute("DELETE FROM choices WHERE id=?", (key,))
                    if m.get("chosen"):
                        farm = m.get("farm_ids", ())
                        sources = json.dumps({bid:"farm-osu-maps" if bid in farm else "osu-maps"
                                              for bid in m["chosen"]})
                        targets = sources if m.get("collections") else None
                        db.execute("INSERT INTO choices(id,ids,video,targets,sources) VALUES (?,?,?,?,?)",
                                   (key,json.dumps(sorted(m["chosen"])),int(m.get("video",False)),targets,sources))
        elif action=="history":
            return db.execute("SELECT id,title,artist,imported,difficulties FROM history ORDER BY imported DESC,id DESC").fetchall()
        elif action == "resume":
            paused.clear()
        elif action == "resend":
            if int(data) not in installed:
                db.execute("UPDATE jobs SET state='wait' WHERE state='sent' AND id=?", (int(data),))
        elif action == "retry":
            db.execute("UPDATE jobs SET state='wait',reason='' WHERE state='error'")
        elif action == "clear":
            db.execute("DELETE FROM jobs WHERE state='done'")
        elif action == "remove":
            db.execute("DELETE FROM jobs WHERE id=? AND state!='active'", (int(data),))
        if action in ("clear","remove","add"):
            db.execute("DELETE FROM imports WHERE id NOT IN (SELECT id FROM jobs)")
            db.execute("DELETE FROM choices WHERE id NOT IN (SELECT id FROM jobs)")
        counts = dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
        result = dict(counts=counts, paused=paused.is_set(), path=str(OUTPUT), progress=progress.copy())
        if action == "jobs":
            result["transfer"] = transfer_stats(counts)
            result["jobs"] = db.execute("SELECT * FROM jobs ORDER BY CASE state WHEN 'active' THEN 0 WHEN 'error' THEN 1 WHEN 'wait' THEN 2 ELSE 3 END,rowid").fetchall()
    if action in ("add","resume","retry","resend"):
        wake_downloads()
    return result
