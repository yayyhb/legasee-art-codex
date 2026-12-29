"""Verify a legasee-portable/1 self-authored text ZIP and rebuild its offline viewer."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory
from uuid import UUID
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as CompressionError

from portable_text import digest, viewer
from restore_text_workspace import restore_workspace


KINDS = ("memories", "perspectives", "authors", "provenance")
MIB = 1024 * 1024


@dataclass
class VerifiedArchive:
    source: bytes
    title: str
    locale: str
    export_id: str
    created_at: str
    items: list


def require(condition):
    if not condition:
        raise ValueError("Invalid text archive")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def document(raw):
    def reject_constant(_):
        raise ValueError("Invalid JSON number")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)


def utc_stamp(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z", value))
    datetime.fromisoformat(value[:-1] + "+00:00")


def text_field(value, limit):
    require(isinstance(value, str) and 1 <= len(value) <= limit)
    value.encode("utf-8", errors="strict")


def indexed(rows, key):
    require(isinstance(rows, list) and len(rows) <= 256)
    result = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get(key), str) and row[key] not in result)
        result[row[key]] = row
    return result


def recollections(manifest, records):
    memories = indexed(records["memories"], "id")
    perspectives = indexed(records["perspectives"], "memoryId")
    sources = indexed(records["provenance"], "perspectiveId")
    relationships = indexed(manifest["relationships"], "source")
    author = [{"id": "author-1", "role": "exporting_author"}] if memories else []
    require(records["authors"] == author and memories.keys() == relationships.keys() == perspectives.keys())
    items = []
    for mid, memory in memories.items():
        require(re.fullmatch(r"memory-[1-9][0-9]*", mid) and memory["archiveId"] == "archive-1")
        text_field(memory["title"], 200)
        start, end = memory["occurredStart"], memory["occurredEnd"]
        if memory["datePrecision"] == "unknown":
            require(start is None and end is None)
        else:
            require(memory["datePrecision"] == "year" and isinstance(start, str)
                    and re.fullmatch(r"[0-9]{4}-01-01", start) and start[:4] != "0000"
                    and end == start[:4] + "-12-31")
        p = perspectives[mid]
        pid = p["id"]
        require(isinstance(pid, str) and re.fullmatch(r"perspective-[1-9][0-9]*", pid))
        require(relationships[mid] == {"source": mid, "target": pid, "type": "has_perspective"})
        require(p["authorId"] == "author-1" and p["claimType"] == "recollection" and p["language"] in ("de", "en"))
        text_field(p["body"], 2000)
        source = sources.pop(pid)
        require(source["acquisition"] == "manual_entry" and digest(p["body"].encode("utf-8")) == source["bodySha256"])
        utc_stamp(source["recordedAt"])
        items.append(dict(id=mid, title=memory["title"], archiveId=memory["archiveId"],
                          datePrecision=memory["datePrecision"], occurredStart=start, occurredEnd=end,
                          perspectiveId=pid, authorId=p["authorId"], claimType=p["claimType"],
                          body=p["body"], language=p["language"], acquisition=source["acquisition"],
                          recordedAt=source["recordedAt"], bodySha256=source["bodySha256"]))
        if "questionPrompt" in p:
            question = p["questionPrompt"]
            require(isinstance(question, dict) and question.keys() == {"id", "de", "en"})
            require(isinstance(question["id"], str) and re.fullmatch(r"[a-z][a-z0-9-]{0,63}", question["id"]))
            for lang in ("de", "en"):
                text_field(question[lang], 200)
                require(question[lang].strip() and not any(ord(ch) < 32 for ch in question[lang]))
            items[-1]["questionPrompt"] = question
    require(not sources)
    return items


class DownloadChecksumError(ValueError):
    pass


def verify_download_checksum(source, checksum):
    try:
        with checksum.open("rb") as stream:
            line = stream.read(128)
    except OSError as exc:
        raise DownloadChecksumError from exc
    match = re.fullmatch(rb"([0-9a-fA-F]{64})  legasee-texts\.zip(?:\r?\n)?", line)
    if not match or digest(source) != match[1].decode("ascii").lower():
        raise DownloadChecksumError


def load_archive(path, checksum=None):
    with path.open("rb") as stream:
        require(0 < os.fstat(stream.fileno()).st_size <= 12 * MIB)
        source = stream.read(12 * MIB + 1)
    require(len(source) <= 12 * MIB)
    if checksum is not None:
        verify_download_checksum(source, checksum)
    with ZipFile(BytesIO(source)) as archive:
        entries = archive.infolist()
        require(len(entries) == 10 and sum(e.file_size for e in entries) <= 16 * MIB)
        payload = {}
        for entry in entries:
            # Read as bounded bytes. Archive paths and permission bits are never used on disk.
            name = entry.orig_filename
            require(name == entry.filename and name not in payload and entry.file_size <= 5 * MIB
                    and entry.compress_type in (ZIP_DEFLATED, ZIP_STORED) and not entry.flag_bits & 1)
            with archive.open(entry) as member:
                payload[name] = member.read(entry.file_size + 1)
            require(len(payload[name]) == entry.file_size)

    m = document(payload["manifest.json"])
    require(isinstance(m, dict) and m.keys() == {"format", "schemaVersion", "exportId", "createdAt", "scope",
            "locale", "timezones", "entities", "files", "relationships", "omissions", "viewer", "producer", "integrity"})
    require(m["format"] == "legasee-portable" and m["schemaVersion"] == "1"
            and isinstance(m["scope"], dict) and m["scope"].keys() == {"archiveId", "selection", "label"}
            and m["scope"]["selection"] == "self_authored_texts" and m["scope"]["archiveId"] == "archive-1")
    locale, title = m["locale"], m["scope"]["label"]
    require(locale in ("de", "en") and m["timezones"] == ["UTC"])
    text_field(title, 200)
    require(isinstance(m["exportId"], str))
    UUID(m["exportId"])
    utc_stamp(m["createdAt"])
    require(m["viewer"] == {"entryPoint": "viewer/index.html", "offline": True, "playbackFormats": []}
            and m["integrity"] == {"algorithm": "SHA-256", "checksums": "checksums.sha256"}
            and m["omissions"] == [{"category": "other_archive_content", "reason": "outside_selected_scope"}])
    require(isinstance(m["producer"], dict) and m["producer"].keys() == {"application", "version", "schemaVersion", "mediaRecipes"}
            and m["producer"]["application"] == "legasee.art" and m["producer"]["schemaVersion"] == "1"
            and isinstance(m["producer"]["version"], str) and m["producer"]["mediaRecipes"] == [])
    other = "en" if locale == "de" else "de"
    roles = {f"data/{kind}.json": "data" for kind in KINDS}
    roles.update({"viewer/index.html": "viewer", f"viewer/{other}.html": "viewer",
                  "README.txt": "instructions", "schema/manifest.schema.json": "schema", "checksums.sha256": "checksums"})
    require(payload.keys() == roles.keys() | {"manifest.json"})
    inventory = indexed(m["files"], "path")
    require(inventory.keys() == roles.keys())
    hashes = {}
    for name, role in roles.items():
        blob = payload[name]
        sha = digest(blob)
        require(type(inventory[name]["bytes"]) is int and
                inventory[name] == {"path": name, "bytes": len(blob), "sha256": sha, "role": role})
        if name != "checksums.sha256":
            hashes[name] = sha
    lines = payload["checksums.sha256"].decode("ascii").splitlines()
    require(len(lines) == len(hashes) and set(lines) == {sha + "  " + name for name, sha in hashes.items()})

    records = {}
    require(isinstance(m["entities"], dict) and m["entities"].keys() == set(KINDS))
    for kind in KINDS:
        name = f"data/{kind}.json"
        value = document(payload[name])
        entity = m["entities"][kind]
        require(isinstance(value, list) and len(value) <= 256 and type(entity["count"]) is int and
                entity == {"path": name, "count": len(value), "sha256": hashes[name]})
        records[kind] = value
    return VerifiedArchive(source, title, locale, m["exportId"], m["createdAt"], recollections(m, records))


def read_archive(path):
    archive = load_archive(path)
    return archive.title, archive.items, archive.locale


@contextmanager
def new_output(directory):
    # Stage on the destination volume. A failed operation publishes no partial result.
    if os.path.lexists(directory):
        raise FileExistsError
    with TemporaryDirectory(dir=directory.parent) as temp:
        staging = Path(temp) / "output"
        staging.mkdir(mode=0o700)
        yield staging
        staging.rename(directory)


def main():
    parser = argparse.ArgumentParser(description="Textarchiv offline prüfen / Verify an offline text archive")
    parser.add_argument("zip", type=Path)
    parser.add_argument("--checksum", type=Path, help="Separate SHA-256-Prüfsummendatei / Separate download checksum file")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--viewer", type=Path, help="Neuer Ordner für die Leseansicht / New directory for rebuilt pages")
    output.add_argument("--restore", type=Path, help="Neuer lokaler Arbeitsordner / New offline recovery workspace")
    parser.add_argument("--lang", choices=("de", "en"), default="de")
    args = parser.parse_args()
    german = args.lang == "de"
    try:
        archive = load_archive(args.zip, args.checksum)
    except DownloadChecksumError:
        print("Die ZIP-Prüfsumme konnte mit der angegebenen Datei nicht bestätigt werden." if german else
              "Could not verify the ZIP against the supplied checksum file.", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, RecursionError, BadZipFile, CompressionError, EOFError, NotImplementedError):
        print("Textarchiv fehlt, ist beschädigt oder wird nicht unterstützt." if german else
              "Text archive missing, damaged or unsupported.", file=sys.stderr)
        return 1
    if args.restore or args.viewer:
        try:
            with new_output(args.restore or args.viewer) as staging:
                items = archive.items
                pages = staging
                if args.restore:
                    items = restore_workspace(staging, archive)
                    pages = staging / "viewer"
                    pages.mkdir()
                other = "en" if archive.locale == "de" else "de"
                (pages/"index.html").write_bytes(viewer(archive.title, items, archive.locale, other + ".html"))
                (pages/(other+".html")).write_bytes(viewer(archive.title, items, other, "index.html"))
        except (OSError, sqlite3.Error, ValueError):
            if args.restore:
                print("Wiederherstellung fehlgeschlagen. Wähle einen neuen Ordner in einem beschreibbaren Verzeichnis."
                      if german else "Restore failed. Choose a new folder in a writable directory.", file=sys.stderr)
                return 1
            print("Für die Leseansicht wird ein neuer Ordner in einem beschreibbaren Verzeichnis benötigt." if german else
                  "The viewer needs a new folder in a writable directory.", file=sys.stderr)
            return 1
    print("Integrität des Textarchivs bestätigt." if german else "Text archive integrity verified.")
    if args.checksum:
        print("ZIP stimmt mit der separaten Prüfsumme überein." if german else "ZIP matches the separate checksum.")
    if args.viewer is not None:
        print("Leseansicht erstellt. Öffne index.html im Zielordner." if german else
              "Viewer rebuilt. Open index.html in the destination folder.")
    if args.restore:
        print("Texte lokal wiederhergestellt. Öffne viewer/index.html im Zielordner." if german else
              "Texts restored locally. Open viewer/index.html in the destination folder.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
