import ctypes
import sys
import json
from contextlib import closing
from library_osu import detect, songs_path, scan, validate, import_complete, read_beatmap_id
import gzip
import io
from functools import lru_cache
from http.client import HTTPException
import os
import sqlite3
import subprocess
import threading
import zipfile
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
MIN_START_INTERVAL = 2.5
paused = threading.Event()
stopping = threading.Event()
progress = {}
started_at = {}
completed_sizes = []
queue_lock = threading.Lock()
active_cancel = None
quick_jobs = {}
quick_cancel = None
installed = set()
library_ready = threading.Event()
game = None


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
        db.execute("CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, title TEXT, artist TEXT, imported INTEGER, difficulties INTEGER)")
        db.execute("INSERT OR IGNORE INTO history SELECT id,title,artist,0,0 FROM jobs WHERE state='done'")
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


def refresh_library(root):
    global installed, game
    library_ready.clear()
    folder = songs_path(root)
    if not folder.is_dir() or not (root / "osu!.exe").is_file():
        raise ValueError("Укажите папку osu!stable с osu!.exe и Songs")
    with closing(connect()) as db, db:
        cache = {p:(stamp,size,key) for p,stamp,size,key in db.execute("SELECT * FROM files")}
        imports = {key:set() for key, in db.execute("SELECT id FROM jobs WHERE state='sent'")}
        found, changes = scan(folder,cache,stopping,imports)
        db.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?,?)", changes)
        awaiting = db.execute("SELECT id FROM jobs WHERE state IN ('wait','error')").fetchall()
        db.executemany("UPDATE jobs SET state='done',reason='' WHERE id=? AND state IN ('wait','error')",
                       [row for row in awaiting if row[0] in found])
        for key,folders in imports.items():
            if not folders or stopping.is_set():
                continue
            record = db.execute("""SELECT imports.stamp, imports.size, choices.ids, choices.video FROM jobs
                                  LEFT JOIN imports USING(id) LEFT JOIN choices USING(id)
                                  WHERE id=? AND state='sent'""", (key,)).fetchone()
            if record is None:
                continue
            state, reason = finish_import(key,folders,record[:2] if record[0] is not None else None,
                                          json.loads(record[2]) if record[2] else None, bool(record[3]))
            db.execute("UPDATE jobs SET state=?,reason=? WHERE id=?", (state,reason,key))
            if state=="done":
                db.execute("DELETE FROM imports WHERE id=?", (key,))
                db.execute("""INSERT OR REPLACE INTO history
                    SELECT jobs.id,title,artist,?,COALESCE(json_array_length(choices.ids),0)
                    FROM jobs LEFT JOIN choices USING(id) WHERE jobs.id=?""",(int(time.time()),key))
        db.execute("DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY imported DESC,id DESC LIMIT 5000)")
    game = root
    installed = found
    library_ready.set()
    return folder, len(found)


def check_cancel(cancel):
    paused_batch = paused.is_set() and (cancel is None or cancel is not quick_cancel)
    if stopping.is_set() or paused_batch or (cancel and cancel.is_set()):
        raise InterruptedError()


def deliver(key, choices=None, cancel=None, video=False):
    if key in installed:
        return "done"
    if not library_ready.is_set() or not game:
        raise InterruptedError()
    download(key,choices,cancel,video)
    path = archive_path(key, choices,video)
    validate(path,key,choices)
    if key in installed:
        return "done"
    check_cancel(cancel)
    if not library_ready.is_set():
        raise InterruptedError()
    info = path.stat()
    with closing(connect()) as db, db:
        db.execute("INSERT OR REPLACE INTO imports VALUES (?,?,?)", (key,info.st_mtime_ns,info.st_size))
    frozen = getattr(sys,"frozen",False)
    if frozen:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        with queue_lock:
            check_cancel(cancel)
            subprocess.Popen([str(game / "osu!.exe"), str(path)], cwd=game)
            with closing(connect()) as db, db:
                db.execute("UPDATE jobs SET state='sent' WHERE id=? AND state='active'",(key,))
    finally:
        if frozen:
            ctypes.windll.kernel32.SetDllDirectoryW(str(ROOT))
    return "sent"



def connect():
    return sqlite3.connect(DATA / "queue.sqlite", timeout=15)


CATALOGS = ("https://osu.direct/api", "https://catboy.best/api")
SMALL_PAGE = 2
LOCAL = 3
PAGE_SIZE = 100
SMALL_SIZE = 5
CATALOG_ERROR = "Оба каталога недоступны. Проверьте соединение и повторите поиск."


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
    order = [0,SMALL_PAGE,1] if search else [0,1]
    if preferred in order:
        order.remove(preferred)
        order.insert(0,preferred)
    failures = []
    for index in order:
        host = CATALOGS[1 if index==1 else 0]
        try:
            data = catalog_json(host+path(index),5 if search else 9)
            return parse(data),index
        except (OSError,HTTPException,EOFError,ValueError,TypeError,KeyError) as error:
            cause = getattr(error,"reason",error)
            reason = f"HTTP {error.code}" if isinstance(error,HTTPError) else type(cause).__name__
            failures.append(f"{host.split('/')[2]}: {reason}")
    raise ConnectionError(" · ".join(failures))


@lru_cache(maxsize=1)
def local_catalog():
    with gzip.open(ROOT/"assets"/"catalog.json.gz","rt",encoding="utf8") as file:
        rows = json.load(file)
    for item in rows:
        item["details"] = {int(k):v for k,v in item["details"].items()}
    return {item["id"]:item for item in rows}


def local_search(query):
    words = query.casefold().split()
    rows = local_catalog().values()
    if not words:
        return list(rows)
    result = []
    for item in rows:
        text = " ".join((item["artist"],item["title"],item["author"],str(item["id"]),
                         *(d[5] for d in item["diffs"]))).casefold()
        if all(word in text for word in words):
            result.append(item)
    return result


def search_page(params,preferred=0):
    options = {"q": params["query"][:200], "offset": int(params["offset"]), "amount": PAGE_SIZE}
    if params.get("sort"):
        options["sort"] = params["sort"]
    if params.get("statuses"):
        options["status"] = ",".join(map(str, params["statuses"]))
    if params.get("mode") is not None:
        options["mode"] = params["mode"]
    def path(index):
        opts = options.copy()
        if index==SMALL_PAGE:
            opts["amount"] = SMALL_SIZE
        elif index==1:
            # Mino ignores osu.direct sorting and takes only one status.
            opts.pop("sort",None)
            if len(params.get("statuses") or ())>1:
                opts.pop("status",None)
        return "/search?"+urlencode(opts)
    def parse(rows):
        if not isinstance(rows,list):
            raise ValueError("Каталог вернул неожиданный ответ")
        return [parse_set(row) for row in rows]
    return catalog_request(path,parse,preferred,search=True)


def search(params):
    return search_page(params)[0]


def get_set(key,preferred=0):
    if preferred==LOCAL and key in local_catalog():
        return local_catalog()[key]
    def parse(row):
        item = parse_set(row)
        if item["id"]!=key:
            raise ValueError("Каталог вернул неожиданный ответ")
        return item
    return catalog_request(lambda _:f"/s/{int(key)}",parse,preferred)[0]


def parse_set(row):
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


def restrict_archive(source, target, choices, cancel, video=False):
    wanted = set(choices)
    found = set()
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target,"w",compression=zipfile.ZIP_STORED) as dst:
        for entry in src.infolist():
            check_cancel(cancel)
            if not video and entry.filename.lower().endswith((".avi",".mp4",".mkv",".flv",".wmv",".webm",".mov",".mpg",".mpeg")):
                continue
            if entry.filename.lower().endswith(".osu"):
                with src.open(entry) as stream:
                    bid = read_beatmap_id(stream)
                if bid not in wanted:
                    continue
                found.add(bid)
            with src.open(entry) as reader, dst.open(entry.filename,"w") as writer:
                while data := reader.read(131072):
                    check_cancel(cancel)
                    writer.write(data)
    if found != wanted:
        raise ValueError("Выбранной сложности нет в архиве.")


def download(key,choices=None,cancel=None,video=False):
    target = archive_path(key, choices,video)
    temp = target.with_suffix(".part")
    subset = target.with_suffix(".subset")
    if target.exists():
        return
    original = archive_path(key,None)
    if choices and original.exists():
        try:
            validate(original,key)
            restrict_archive(original,subset,choices,cancel,video)
            check_cancel(cancel)
            subset.rename(target)
        finally:
            subset.unlink(missing_ok=True)
        return
    variant = "full" if video else "novideo"
    url = f"https://dl.sayobot.cn/beatmaps/download/{variant}/{key}"
    try:
        with urlopen(Request(url, headers=HEADERS), timeout=35) as response, temp.open("wb") as file:
            total = int(response.headers.get("Content-Length", 0))
            started_at[key] = time.monotonic()
            while chunk := response.read(131072):
                check_cancel(cancel)
                file.write(chunk)
                progress[key] = (file.tell(), total)
                if file.tell() > 1024**3:
                    raise ValueError("Архив превышает 1 ГБ")
            if total and file.tell() != total:
                raise ValueError("Загрузка прервалась")
            completed_sizes.append(file.tell())
            del completed_sizes[:-20]
        validate(temp,key)
        if choices:
            restrict_archive(temp,subset,choices,cancel,video)
            check_cancel(cancel)
            subset.rename(target)
        else:
            check_cancel(cancel)
            temp.rename(target)
    finally:
        subset.unlink(missing_ok=True)
        temp.unlink(missing_ok=True)
        progress.pop(key, None)
        started_at.pop(key, None)


def network_failure(reason):
    text = (reason or "").lower()
    return text.startswith(("http 403","http 408","http 451","http 5","<urlopen error",
                            "загрузка прервалась","incompleteread","remote end closed")) or any(
        word in text for word in ("timed out","winerror 10054","winerror 10060","connection reset"))


def worker():
    global active_cancel,quick_cancel
    with closing(connect()) as db:
        while not stopping.wait(POLL_INTERVAL):
            with queue_lock, db:
                if not library_ready.is_set():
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
                if not db.execute("UPDATE jobs SET state='active' WHERE id=? AND state='wait'", (key,)).rowcount:
                    continue
                active_cancel = cancel = threading.Event()
                quick_cancel = cancel if quick is not None else None
            state, reason, delay = "done", "", 2
            start = time.monotonic()
            try:
                state = deliver(key,json.loads(raw) if raw else None,cancel,bool(video))
                # Count transfer time towards the interval between starts.
                delay = max(0, MIN_START_INTERVAL-POLL_INTERVAL-(time.monotonic()-start))
            except InterruptedError:
                state = "wait"
            except HTTPError as exc:
                state, reason = "error", f"HTTP {exc.code}"
                if exc.code == 429:
                    state, delay = "wait", 60
            except Exception as exc:
                state, reason = "error", str(exc)[:160]
            with queue_lock, db:
                if not cancel.is_set():
                    db.execute("UPDATE jobs SET state=?,reason=? WHERE id=? AND state='active'", (state,reason,key))
                if quick is not None and state=="wait" and not cancel.is_set() and quick_cancel is cancel:
                    quick_jobs[key] = None
                active_cancel = quick_cancel = None
            if not cancel.is_set():
                stopping.wait(delay)


def cancel_all():
    with queue_lock, closing(connect()) as db, db:
        quick_jobs.clear()
        if active_cancel:
            active_cancel.set()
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
    for key,(received,size) in progress.copy().items():
        start = started_at.get(key)
        if not active or not start or paused.is_set():
            continue
        speed = received / max(.1,time.monotonic()-start)
        fraction = min(1,received/size) if size else 0
        samples = completed_sizes[:] or ([size] if size else [])
        if speed and size and samples:
            remaining = max(0,size-received)/speed
            if waiting:
                typical = sum(samples)/len(samples)/speed
                remaining = max(remaining+POLL_INTERVAL,MIN_START_INTERVAL-(time.monotonic()-start))
                remaining += (waiting-1)*max(MIN_START_INTERVAL,typical+POLL_INTERVAL)+typical
            eta = round(remaining)
    return dict(total=total,finished=finished,percent=round(100*(finished+fraction)/max(1,total)),
                speed=speed,eta=eta)


def api(action, data):
    global quick_cancel
    if action=="quick":
        with queue_lock:
            result = api("add",data)
            for item in data:
                quick_jobs[item["id"]] = None
            return result
    if action=="pause":
        with queue_lock:
            quick_jobs.clear()
            quick_cancel = None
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
                        db.execute("INSERT INTO choices VALUES (?,?,?)", (key,json.dumps(sorted(m["chosen"])),int(m.get("video",False))))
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
        return result
