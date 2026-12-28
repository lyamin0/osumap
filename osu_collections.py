"""Append confirmed osu!stable difficulties without rewriting unrelated records."""
import hashlib
import io
import os
from pathlib import Path
import struct
import ctypes
import tempfile

from library_osu import read_beatmap_id, read_id


def recover(paths, wanted, stopping):
    """Match only files actually present in Songs, never stale scan cache entries."""
    recovered = {}
    for key, files in paths.items():
        entries = {}
        for path in files:
            if stopping.is_set():
                raise InterruptedError()
            try:
                with path.open("rb") as stream:
                    if read_id(stream) != key:
                        continue
                    stream.seek(0)
                    bid = read_beatmap_id(stream)
                    if not bid or (wanted[key] and bid not in wanted[key]):
                        continue
                    stream.seek(0)
                    entries[bid] = hashlib.file_digest(stream, "md5").hexdigest()
            except OSError:
                # Retry this set on the next scan if a file was locked or moved.
                break
        else:
            if entries:
                recovered[key] = entries
    return recovered


def collect(db, root, key, folders, targets):
    remaining = dict(targets)
    rows = []
    for folder in folders:
        for path in folder.glob("*.osu"):
            try:
                with path.open("rb") as stream:
                    if read_id(stream) != key:
                        continue
                    stream.seek(0)
                    bid = str(read_beatmap_id(stream))
                    if bid not in remaining:
                        continue
                    stream.seek(0)
                    # osu! uses the MD5 of the installed .osu file as its identifier.
                    digest = hashlib.file_digest(stream, "md5").hexdigest()
            except OSError:
                continue
            rows.append((str(root), remaining.pop(bid), digest))
            if not remaining:
                db.executemany("INSERT OR IGNORE INTO pending_collections VALUES (?,?,?)", rows)
                return True
    return False


def integer(n):
    return struct.pack("<I", n)


def string(value):
    # Only the two short ASCII names and 32-character hashes are written.
    return bytes((11, len(value))) + value.encode("ascii")


def merge(raw, rows):
    source = io.BytesIO(raw)
    def read(n):
        data = source.read(n)
        if len(data) != n:
            raise ValueError("Incomplete collection.db")
        return data

    def count():
        return int.from_bytes(read(4), "little")

    def text():
        marker = read(1)
        if marker == b"\0":
            return ""
        if marker != b"\x0b":
            raise ValueError("Unknown string format")
        size = 0
        for shift in range(0, 35, 7):
            part = read(1)[0]
            size |= (part & 127) << shift
            if part < 128:
                return read(size).decode("utf8")
        raise ValueError("Invalid string length")

    pending = {}
    for name, digest in rows:
        pending.setdefault(name, set()).add(digest)
    version, total = read(4), count()
    body = bytearray()
    for _ in range(total):
        start = source.tell()
        name = text()
        offset = source.tell()
        size = count()
        extra = pending.pop(name, set())
        for _ in range(size):
            extra.discard(text().lower())
        body.extend(raw[start:offset])
        body.extend(integer(size + len(extra)))
        body.extend(raw[offset+4:source.tell()])
        for digest in sorted(extra):
            body.extend(string(digest))
    if source.read(1):
        raise ValueError("Unexpected collection.db data")
    for name, hashes in pending.items():
        body.extend(string(name) + integer(len(hashes)))
        for digest in sorted(hashes):
            body.extend(string(digest))
    return version + integer(total + len(pending)) + body


class ProcessEntry(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("usage", ctypes.c_ulong),
                ("pid", ctypes.c_ulong), ("heap", ctypes.c_size_t),
                ("module", ctypes.c_ulong), ("threads", ctypes.c_ulong),
                ("parent", ctypes.c_ulong), ("priority", ctypes.c_long),
                ("flags", ctypes.c_ulong), ("name", ctypes.c_wchar * 260)]


def running():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snapshot = ctypes.c_void_p(kernel.CreateToolhelp32Snapshot(2, 0))
    if snapshot.value == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = ProcessEntry(ctypes.sizeof(ProcessEntry))
        if not kernel.Process32FirstW(snapshot, ctypes.byref(entry)):
            raise ctypes.WinError(ctypes.get_last_error())
        while True:
            if entry.name.lower() == "osu!.exe":
                return True
            if not kernel.Process32NextW(snapshot, ctypes.byref(entry)):
                if ctypes.get_last_error() != 18:  # ERROR_NO_MORE_FILES
                    raise ctypes.WinError(ctypes.get_last_error())
                return False
    finally:
        kernel.CloseHandle(snapshot)


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        except OSError:
            file.close()
            temp.unlink(missing_ok=True)
            raise
    return temp


def flush(db, root):
    rows = db.execute("SELECT name,hash FROM pending_collections WHERE root=?", (str(root),)).fetchall()
    if not rows:
        return
    if running():
        return "waiting"
    path = root / "collection.db"
    try:
        old = path.read_bytes()
    except FileNotFoundError:
        old = None
    if old is None:
        with (root / "osu!.db").open("rb") as library:
            version = library.read(4)
        if len(version) != 4:
            raise ValueError("Missing osu! version")
        raw = version + integer(0)
    else:
        raw = old
    updated = merge(raw, rows)
    if updated != raw:
        if old is not None:
            backup = atomic_write(path, old)
            try:
                backup.replace(root / "collection.db.osumap.bak")
            finally:
                backup.unlink(missing_ok=True)
        temp = atomic_write(path, updated)
        try:
            if running() or (old is not None and path.read_bytes() != old):
                return "waiting"
            if old is None:
                temp.rename(path)  # Windows refuses to overwrite a newly created file.
            else:
                temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    with db:
        db.executemany("DELETE FROM pending_collections WHERE root=? AND name=? AND hash=?",
                       [(str(root), name, digest) for name, digest in rows])
    return "saved"
